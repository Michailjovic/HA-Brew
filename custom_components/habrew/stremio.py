"""What Stremio plays: the state from the TV, the film from the user's Stremio account.

Stremio comes from the TV's store, so nothing can be added to it. But it writes what is being watched to the
library of the account: when a film starts, every 3 minutes and when it is left. The TV says whether something
plays: on Samsung the video decoder (HA-Brew Messages), on LG the webOS integration of Home Assistant.

Several TVs may use the same account. A TV takes the film that was written after playing started there and keeps
it until playing ends, whatever else is written meanwhile. No TV takes the film of another one.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant.const import CONF_HOST, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .artwork import Artwork, ArtworkFinder
from .const import DOMAIN, PLATFORM_WEBOS, STORAGE_VERSION
from .drivers.base import DeviceError
from .messages import messages_subentry
from .platforms import spec_for, tv_entries
from .playback import STATE_OFF, Playback

if TYPE_CHECKING:
    from .coordinator import HabrewCoordinator

_LOGGER = logging.getLogger(__name__)
API = "https://api.strem.io/api/"
LINK = "https://link.stremio.com/api/v2/"
TIMEOUT = aiohttp.ClientTimeout(total=15)
CODE_PENDING = 101  # the code was not confirmed yet, or it is not valid any more
CODE_NO_SESSION = 1
ISSUE = "stremio_signed_out"

SAMSUNG_APP = "IkWsFHtOY9.Stremio"
APP_RX = re.compile(r"stremio(?!.*service)", re.IGNORECASE)
IMDB_RX = re.compile(r"tt\d{5,10}")

INTERVAL = timedelta(seconds=4)  # how often the TV is asked
CACHE = 3.0  # seconds; TVs that ask at the same time share an answer
SLACK = timedelta(seconds=20)  # playing is noticed late, and the clock of the TV may be a little off
WRITES = timedelta(seconds=240)  # Stremio writes every 180 s while it plays
SILENCE = timedelta(seconds=300)  # playing for so long without being written: it is not this film
LEFT = timedelta(seconds=30)  # Stremio writes a film once more when it is left
LAG = timedelta(seconds=2)  # how late a pause and its end are noticed on average
PAUSE_WRITE = timedelta(seconds=10)  # written so shortly before a pause: it is the position of the pause
LOADING = 8.0  # seconds without a picture before it counts as the menu
GAP = 20.0  # seconds without a picture after which it is something new
SILENT = 60.0  # seconds without an answer before the TV counts as off
ASK_NEW, ASK_LATER, ASK_KNOWN = 4.0, 15.0, 30.0  # seconds between looks into the account
NEW_FOR = 60.0

PLAYING, PAUSED, IDLE = "playing", "paused", "idle"
OPEN = "open"  # on screen, but the TV does not say whether it plays


class StremioError(Exception):
    """Stremio's servers did not do what was asked."""


class StremioAuthError(StremioError):
    """The account is not signed in any more."""


@dataclass
class LibraryItem:
    """A film or series in the library of the account."""

    id: str
    kind: str  # movie, series, channel …
    name: str
    poster: str | None
    season: int | None = None
    episode: int | None = None
    position: float | None = field(default=None, compare=False)  # seconds, when it was written
    duration: float | None = field(default=None, compare=False)

    @property
    def imdb_id(self) -> str | None:
        return self.id if IMDB_RX.fullmatch(self.id) else None


def parse_item(data: Any) -> LibraryItem | None:
    if not isinstance(data, dict) or not isinstance(data.get("_id"), str) or not data.get("name"):
        return None
    state = data.get("state") if isinstance(data.get("state"), dict) else {}
    poster = data.get("poster")
    item = LibraryItem(
        id=data["_id"],
        kind=str(data.get("type") or "movie"),
        name=str(data["name"]).strip()[:200],
        poster=poster if isinstance(poster, str) and poster.startswith("https://") and len(poster) <= 500 else None,
    )
    offset, length = state.get("timeOffset"), state.get("duration")
    if isinstance(offset, (int, float)) and isinstance(length, (int, float)) and 0 <= offset <= length and length > 0:
        item.position, item.duration = offset / 1000, length / 1000
    video = str(state.get("video_id") or "")
    if video.startswith(f"{item.id}:"):  # tt0903747:1:2, kitsu:123:4
        numbers = video[len(item.id) + 1 :].split(":")
        if all(n.isdecimal() for n in numbers) and len(numbers) <= 2:
            item.episode = int(numbers[-1])
            item.season = int(numbers[0]) if len(numbers) == 2 else 1
    return item


class StremioAccount:
    """The one Stremio account, shared by all TVs. Only its key is stored, never a password."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.finder = ArtworkFinder(hass)
        self.watches: list[StremioWatch] = []
        self.left: dict[str, tuple[StremioWatch, datetime]] = {}  # films a TV has stopped playing, until when
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.stremio", private=True)
        self._key: str | None = None
        self._listeners: list[CALLBACK_TYPE] = []
        self._lock = asyncio.Lock()
        self._changes: dict[str, datetime] = {}
        self._changes_at = float("-inf")

    @property
    def connected(self) -> bool:
        return self._key is not None

    async def async_load(self) -> None:
        self._key = (await self._store.async_load() or {}).get("auth_key")

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> CALLBACK_TYPE:
        """Called when an account was connected or disconnected."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def _async_answer(self, method: str, url: str, **kwargs: Any) -> Any:
        try:
            async with async_get_clientsession(self.hass).request(method, url, timeout=TIMEOUT, **kwargs) as resp:
                data = await resp.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise StremioError(f"Stremio does not answer: {err or type(err).__name__}") from err
        error = data.get("error") if isinstance(data, dict) else {"message": "unexpected answer"}
        if error:
            code = error.get("code") if isinstance(error, dict) else None
            text = str(error.get("message") if isinstance(error, dict) else error)[:200]
            if code in (CODE_NO_SESSION, CODE_PENDING):
                raise StremioAuthError(text)
            raise StremioError(text)
        return data.get("result")

    # ------------------------------------------------------------------ signing in

    async def async_create_link(self) -> dict[str, str]:
        """A code the user confirms on Stremio's page, like on a TV."""
        result = await self._async_answer("GET", f"{LINK}create", params={"type": "Create"})
        code, link = (str((result or {}).get(key) or "") for key in ("code", "link"))
        if not code or not link.startswith("https://"):
            raise StremioError("Stremio did not send a code")
        return {"code": code, "link": link}

    async def async_read_link(self, code: str) -> bool:
        """Whether the user has confirmed the code; then the account is connected."""
        try:
            result = await self._async_answer("GET", f"{LINK}read", params={"type": "Read", "code": code})
        except StremioAuthError:
            return False
        key = (result or {}).get("authKey")
        if not isinstance(key, str) or not key:
            return False
        await self._async_set_key(key)
        ir.async_delete_issue(self.hass, DOMAIN, ISSUE)
        return True

    async def async_disconnect(self) -> None:
        if self._key is None:
            return
        try:
            await self._async_answer("POST", f"{API}logout", json={"authKey": self._key})
        except StremioError as err:
            _LOGGER.debug("Signing out of Stremio failed: %s", err)  # the key is forgotten anyway
        await self._async_set_key(None)

    async def _async_set_key(self, key: str | None) -> None:
        self._key = key
        self._changes_at = float("-inf")
        if key:
            await self._store.async_save({"auth_key": key})
        else:
            await self._store.async_remove()
        for listener in list(self._listeners):
            listener()

    # ------------------------------------------------------------------ library

    async def _async_library(self, command: str, **body: Any) -> Any:
        key = self._key
        if key is None:
            raise StremioAuthError("no account")
        try:
            return await self._async_answer(
                "POST", f"{API}{command}", json={"authKey": key, "collection": "libraryItem", **body}
            )
        except StremioAuthError:
            if key == self._key:  # signed out elsewhere, for example "log out on all devices"
                self._key = None  # the entities stay; connecting again brings the films back
                await self._store.async_remove()
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    ISSUE,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key=ISSUE,
                )
            raise

    async def async_changes(self) -> dict[str, datetime]:
        """When each film or series was written last."""
        async with self._lock:
            if time.monotonic() - self._changes_at >= CACHE:
                rows = await self._async_library("datastoreMeta")
                changes = {}
                for row in rows if isinstance(rows, list) else []:
                    if (
                        isinstance(row, list)
                        and len(row) == 2
                        and isinstance(row[0], str)
                        and isinstance(row[1], (int, float))
                    ):
                        changes[row[0]] = dt_util.utc_from_timestamp(row[1] / 1000)
                self._changes, self._changes_at = changes, time.monotonic()
            return self._changes

    async def async_item(self, item_id: str) -> LibraryItem | None:
        rows = await self._async_library("datastoreGet", ids=[item_id], all=False)
        return next(filter(None, map(parse_item, rows if isinstance(rows, list) else [])), None)


async def async_setup_account(hass: HomeAssistant) -> None:
    account = StremioAccount(hass)
    await account.async_load()
    hass.data.setdefault(DOMAIN, {})["stremio"] = account


def get_account(hass: HomeAssistant) -> StremioAccount:
    return hass.data[DOMAIN]["stremio"]


@dataclass
class _Session:
    """Something plays in Stremio on one TV."""

    since: datetime  # what was written earlier belongs to something else
    began: float
    active: float  # last time a picture was seen
    item: LibraryItem | None = None
    detail: str | None = None
    artwork: Artwork | None = None
    written: datetime | None = None  # when the account got ``item``
    alive: datetime | None = None  # last time ``item`` was written or could not be, because of a pause
    asked: float = float("-inf")
    paused_at: datetime | None = None  # the last pause
    played_at: datetime | None = None  # … and the end of it
    blank: bool = False  # no picture at the last look
    resumed: datetime | None = None  # there was none for a moment: another film may have started then


class StremioWatch:
    """Stremio on one TV. Looks like PlaybackReceiver to the entities."""

    def __init__(self, hass: HomeAssistant, coordinator: HabrewCoordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.account = get_account(hass)
        self.app = Playback()
        self.session: _Session | None = None
        self.enabled = False
        self._first = True
        self._answered = time.monotonic()
        self._busy = False
        self._listeners: list[CALLBACK_TYPE] = []

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        self.enabled = True
        self.account.watches.append(self)
        cancel = async_track_time_interval(self.hass, self._async_tick, INTERVAL, cancel_on_shutdown=True)

        @callback
        def stop() -> None:
            cancel()
            self.account.watches.remove(self)

        return stop

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    async def _async_tick(self, _now: datetime | None = None) -> None:
        if self._busy:
            return
        self._busy = True
        try:
            seen = await self._async_look()
            if seen is None:  # no answer
                if time.monotonic() - self._answered < SILENT:
                    return
                seen = STATE_OFF
            else:
                self._answered = time.monotonic()
            before = self._shown()
            await self._async_update(seen)
            if self._shown() != before:
                for listener in list(self._listeners):
                    listener()
        finally:
            self._busy = False

    def _shown(self) -> tuple[Any, ...]:
        app = self.app
        return app.state, app.title, app.detail, app.poster, app.artwork, app.position_at

    # ------------------------------------------------------------------ what the TV says

    async def _async_look(self) -> str | None:
        """off, open, idle, playing or paused; None = no answer."""
        return self._look_webos() if self.coordinator.is_webos else await self._async_look_tizen()

    def _look_webos(self) -> str | None:
        entity_id = webos_entity(self.hass, self.coordinator)
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None or state.state in (STATE_OFF, STATE_UNAVAILABLE, STATE_UNKNOWN):
            return STATE_OFF
        if not any(APP_RX.search(str(state.attributes.get(key) or "")) for key in ("app_id", "source")):
            return STATE_OFF
        return state.state if state.state in (PLAYING, PAUSED, IDLE) else OPEN

    async def _async_look_tizen(self) -> str | None:
        coordinator = self.coordinator
        polled = coordinator.active_apps.data if coordinator.active_apps else None
        if polled is None or not polled.reachable:
            return STATE_OFF
        if coordinator.playback.on_screen():
            return STATE_OFF  # another app says that it is on screen
        info = (await coordinator.messages.async_health() or {}).get("power_on")
        if not isinstance(info, dict):
            return None
        playback = info.get("playback") if isinstance(info.get("playback"), dict) else {}
        plays = {PLAYING: PLAYING, PAUSED: PAUSED, "none": IDLE}.get(playback.get("state") or "", OPEN)
        front = info.get("on_screen")
        if isinstance(front, str) and APP_RX.search(front):
            return plays
        # The TV names the app that started last. Stremio may have been opened again from the background.
        own = {coordinator.app_id(sid) for sid in coordinator.app_subentries}
        if front is not None and front not in own:
            return STATE_OFF
        try:
            status = await coordinator.messages.rest.app_status(SAMSUNG_APP)
        except (DeviceError, ValueError):
            return None
        if status is None or not status.running:
            return STATE_OFF
        if plays in (PLAYING, PAUSED):
            if front is not None:  # tell the TV, so that it returns to the chosen app after Stremio as well
                await coordinator.messages.async_tell_front(SAMSUNG_APP)
            return plays
        return plays if front is None else STATE_OFF

    # ------------------------------------------------------------------ what the account says

    async def _async_update(self, seen: str) -> None:
        now = time.monotonic()
        first, self._first = self._first, False
        if seen == STATE_OFF:
            return self._show(STATE_OFF)
        session = self.session
        if seen == PAUSED and session is None and not first:
            seen = IDLE  # a pause without a film: only a film that is being closed looks like that
        if seen == IDLE:
            if session is None or now - session.active > GAP:
                self._show(IDLE)
            else:
                session.blank = True
                if now - session.active > LOADING:
                    self._clear(IDLE)
            return None
        if session is None:
            # after a restart of Home Assistant the film was written up to 3 minutes ago
            session = _Session(dt_util.utcnow() - (WRITES if first and seen != OPEN else SLACK), now, now)
            self.session = session
        session.active = now
        if session.blank:
            session.blank, session.resumed = False, dt_util.utcnow()
            self._fill(session)
            self._place(session, seen)
        if {seen, self.app.state} == {PLAYING, PAUSED}:
            if seen == PAUSED:
                session.paused_at = dt_util.utcnow() - LAG
            else:
                session.played_at = dt_util.utcnow() - LAG
            self._place(session, seen)
            session.asked = now - ASK_KNOWN + ASK_NEW  # Stremio writes the exact position then
        if seen == PAUSED:
            session.alive = dt_util.utcnow()
        wait = ASK_KNOWN if session.item else ASK_NEW if now - session.began < NEW_FOR else ASK_LATER
        if now - session.asked >= wait - 0.5:
            session.asked = now
            try:
                await self._async_find(session, seen)
            except StremioError as err:
                _LOGGER.debug("Stremio library: %s", err)
        if seen == OPEN:  # only the account knows: Stremio writes while it plays
            seen = PLAYING if session.written and dt_util.utcnow() - session.written < WRITES else IDLE
            if seen == IDLE and session.item:
                self._show(IDLE)
                return None
        self.app.state = seen
        return None

    @callback
    def _place(self, session: _Session, seen: str) -> None:
        """Position now = the written one + how long it has played since then."""
        item, written = session.item, session.written
        if item is None or item.position is None or written is None:
            self.app.move(None, None, seen)
            return
        passed = timedelta()
        if session.paused_at and session.paused_at - written > PAUSE_WRITE:
            passed += session.paused_at - written
        if seen != PAUSED:
            passed += dt_util.utcnow() - max(written, session.played_at or written)
        position = item.position + max(passed.total_seconds(), 0)
        self.app.move(min(position, item.duration or position), item.duration, seen)

    @callback
    def _show(self, state: str) -> None:
        if self.session and self.session.item:
            self.account.left[self.session.item.id] = (self, dt_util.utcnow() + LEFT)
        self.session = None
        self._clear(state)

    @callback
    def _clear(self, state: str) -> None:
        self.app.state = state
        self.app.forget()

    @callback
    def _fill(self, session: _Session) -> None:
        app, item = self.app, session.item
        if item is not None:
            app.title, app.detail, app.poster, app.artwork = item.name, session.detail, item.poster, session.artwork

    def _left_elsewhere(self, item_id: str, written: datetime) -> bool:
        watch, until = self.account.left.get(item_id, (self, written))
        return watch is not self and written <= until

    def _choose(self, changes: dict[str, datetime], session: _Session) -> str | None:
        """The film this TV plays, None = not written yet."""
        others = [w.session for w in self.account.watches if w is not self and w.session]
        taken = {s.item.id for s in others if s.item}
        fresh = [
            (written, item_id)
            for item_id, written in changes.items()
            if written >= session.since
            and item_id not in taken
            and not self._left_elsewhere(item_id, written)
            # two TVs wait for their film: it belongs to the one that started just before it was written
            and not any(s.item is None and session.since < s.since <= written for s in others)
        ]
        if session.item is None:
            return max(fresh)[1] if fresh else None
        current = session.item.id
        written, newest = max(fresh) if fresh else (session.since, current)
        # noticed late, so another film may have been written a little earlier; the old one was, when it was left
        if session.resumed and written >= session.resumed - (INTERVAL * 2 if newest != current else timedelta()):
            session.resumed = None  # what plays since then has been written
            return newest
        if session.alive and dt_util.utcnow() - session.alive > SILENCE:
            return newest
        return current

    async def _async_find(self, session: _Session, seen: str) -> None:
        changes = await self.account.async_changes()
        item_id = self._choose(changes, session)
        if item_id is None:
            return
        written = changes.get(item_id)
        if session.item and session.item.id == item_id and session.written == written:
            return
        item = await self.account.async_item(item_id)
        if item is None or self.session is not session:
            return
        known = session.item
        session.item, session.written, session.alive = item, written, dt_util.utcnow()
        self._place(session, seen)
        if known == item:
            return
        finder = self.account.finder
        detail = await finder.async_detail(item.kind, item.imdb_id, item.season, item.episode)
        artwork: Artwork | None = await finder.async_find(item.name, detail, item.poster, item.imdb_id)
        session.detail, session.artwork = detail, artwork
        if self.session is session:
            self._fill(session)


def webos_entity(hass: HomeAssistant, coordinator: HabrewCoordinator) -> str | None:
    """The media player of Home Assistant's own webOS integration for this TV."""
    entries = hass.config_entries.async_entries("webostv")
    host = coordinator.config_entry.data[CONF_HOST]
    entry = next((e for e in entries if e.data.get(CONF_HOST) == host), None)
    if entry is None:  # one uses a name and the other an address; clear only with a single TV
        own = [e for e in tv_entries(hass) if spec_for(e.data).key == PLATFORM_WEBOS]
        if len(entries) != 1 or len(own) != 1:
            return None
        entry = entries[0]
    return next(
        (
            e.entity_id
            for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
            if e.domain == "media_player" and not e.disabled_by
        ),
        None,
    )


def missing(hass: HomeAssistant, coordinator: HabrewCoordinator) -> str | None:
    """What this TV lacks to say what Stremio plays: "messages", "webostv" or None = nothing."""
    if coordinator.is_webos:
        return None if webos_entity(hass, coordinator) else "webostv"
    return None if messages_subentry(coordinator) else "messages"


def stremio_wanted(hass: HomeAssistant, coordinator: HabrewCoordinator) -> bool:
    return get_account(hass).connected and missing(hass, coordinator) is None
