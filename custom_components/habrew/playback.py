"""Playback reports from apps on a TV.

A TV does not tell anyone what an app is playing. For apps in ``PLAYBACK_PACKAGES`` HA-Brew
can add a small script to the package; it reports to a webhook of Home Assistant (local network only). While
something plays, the script also keeps a request open that is answered with a command: play, pause, go to a time.

YouTube is told apart (``is_youtube``): its video has a picture of its own, and no film is looked up by its title.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from http import HTTPStatus
from typing import TYPE_CHECKING, Any

from aiohttp import web
from homeassistant.components import webhook
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.network import NoURLAvailableError
from homeassistant.util import dt as dt_util

from .artwork import Artwork, ArtworkFinder
from .const import CONF_PLAYBACK, DOMAIN, PLAYBACK_PACKAGES, PLAYBACK_TIMEOUT, SEARCH_PACKAGES, YOUTUBE_PACKAGES
from .samsung_login import base_url

if TYPE_CHECKING:
    from .coordinator import HabrewCoordinator

_LOGGER = logging.getLogger(__name__)

STATE_OFF = "off"
PLAYBACK_STATES = [STATE_OFF, "idle", "playing", "paused"]
ON_SCREEN = ("idle", "playing", "paused")  # the script reports only while the app is on screen
CLOSED_BY = ("exit", "hidden", "pagehide")  # events the script can name
MAX_BODY = 4096
MAX_TEXT = 200
MAX_URL = 500
MAX_KEY_AGE = 24 * 3600
MAX_LENGTH = 48 * 3600  # seconds, longer films are a mistake
JITTER = 1.5  # seconds the position may be off without a new state
COMMAND_WAIT = 25  # seconds a request of the app is kept open
COMMAND_PATIENCE = 6  # seconds a command waits for the next request of the app
SEARCH_PATIENCE = 40  # seconds a search waits for an app that has just been started


@dataclass
class Playback:
    """What an app reported last."""

    state: str | None = None  # None = not known yet (Home Assistant or the TV entry has just started)
    title: str | None = None
    detail: str | None = None
    poster: str | None = None  # address of the picture the app shows for it
    artwork: Artwork | None = None  # found for it; None = nothing found (yet)
    position: float | None = None  # seconds, at ``position_at``
    duration: float | None = None
    position_at: datetime | None = None
    controls: bool = False  # the app takes commands
    searches: bool = False  # it can open its search
    last_key: datetime | None = None
    closed_by: str | None = None  # how "off" was found out: CLOSED_BY, "not_running" or "timeout"
    reported_at: float = 0.0  # time.monotonic() of the last report
    seen_running: bool = False  # the TV itself confirmed since the app was opened that it runs
    cancel_timeout: CALLBACK_TYPE | None = field(default=None, repr=False)

    def place(self, now: datetime) -> float | None:
        """Where the film is now: it goes on by itself while it plays."""
        if self.position is None or self.position_at is None:
            return None
        passed = max((now - self.position_at).total_seconds(), 0) if self.state == "playing" else 0
        return min(self.position + passed, self.duration or MAX_LENGTH)

    def move(self, position: float | None, duration: float | None, state: str | None) -> None:
        """A new position, together with the state it belongs to (set afterwards)."""
        now = dt_util.utcnow()
        expected = self.place(now)
        if (
            position is not None
            and expected is not None
            and (state, duration) == (self.state, self.duration)
            and abs(expected - position) <= JITTER
        ):
            return  # the old one is still right
        self.position, self.duration = position, duration
        self.position_at = now if position is not None else None

    def forget(self) -> None:
        """Nothing plays any more."""
        self.title = self.detail = self.poster = self.artwork = None
        self.position = self.duration = self.position_at = None


def _text(value: Any) -> str | None:
    return value.strip()[:MAX_TEXT] or None if isinstance(value, str) else None


def _seconds(value: Any) -> float | None:
    valid = isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= MAX_LENGTH
    return float(value) if valid else None


def _url(value: Any) -> str | None:
    return value if isinstance(value, str) and value.startswith("https://") and len(value) <= MAX_URL else None


class PlaybackReceiver:
    """Webhooks and last reports of the apps of one TV."""

    def __init__(self, hass: HomeAssistant, coordinator: HabrewCoordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.apps: dict[str, Playback] = {}  # by app subentry id
        self._registered: list[str] = []
        self._listeners: list[CALLBACK_TYPE] = []
        self._finder = ArtworkFinder(hass)
        self._shown: str | None = None  # app on screen as local control said last
        self._waiting: dict[str, asyncio.Future[dict[str, Any]]] = {}  # open request of the app
        self._commands: dict[str, tuple[float, dict[str, Any]]] = {}  # sent before the app asked
        self._searches: dict[str, tuple[str, asyncio.Event]] = {}  # text for an app, and that it took it

    @callback
    def async_start(self) -> None:
        for sid, subentry in self.coordinator.app_subentries.items():
            if not subentry.data.get(CONF_PLAYBACK):
                continue
            self.apps[sid] = Playback()
            webhook_id = self.coordinator.playback_webhook(sid)
            webhook.async_register(
                self.hass,
                DOMAIN,
                f"HA-Brew: {subentry.title}",
                webhook_id,
                self._handler(sid),
                local_only=True,
                allowed_methods=["POST"],
            )
            self._registered.append(webhook_id)
            self._start_timeout(self.apps[sid])

    @callback
    def async_stop(self) -> None:
        for webhook_id in self._registered:
            webhook.async_unregister(self.hass, webhook_id)
        self._registered.clear()
        self.async_release()
        for app in self.apps.values():
            if app.cancel_timeout:
                app.cancel_timeout()
                app.cancel_timeout = None

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    def _handler(self, sid: str) -> Callable[..., Any]:
        async def handle(hass: HomeAssistant, webhook_id: str, request: web.Request) -> web.Response:
            if (request.content_length or 0) > MAX_BODY:
                return web.Response(status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            try:
                report = json.loads(await request.text())
            except ValueError:
                report = None
            if isinstance(report, dict) and report.get("wait") is True:
                controls, search = report.get("controls") is not False, report.get("search") is True
                return web.json_response(await self._async_next_command(sid, controls, search))
            if not isinstance(report, dict) or report.get("state") not in PLAYBACK_STATES:
                return web.Response(status=HTTPStatus.BAD_REQUEST)
            self.async_report(sid, report)
            return web.Response(status=HTTPStatus.OK)

        return handle

    @callback
    def async_report(self, sid: str, report: dict[str, Any]) -> None:
        app = self.apps[sid]
        position, duration = _seconds(report.get("position")), _seconds(report.get("duration"))
        app.move(position if duration else None, duration if position is not None else None, report["state"])
        was_open = app.state in ON_SCREEN
        app.state = report["state"]
        app.reported_at = time.monotonic()
        closed_by = report.get("closed_by")
        app.closed_by = closed_by if app.state == STATE_OFF and closed_by in CLOSED_BY else None
        if app.state == STATE_OFF:
            app.seen_running = False
            self._no_commands(sid)
        before = (app.title, app.detail, app.poster)
        app.title = _text(report.get("title"))
        app.detail = _text(report.get("detail"))
        app.poster = _url(report.get("poster"))
        if (app.title, app.detail, app.poster) != before:
            app.artwork = None
            if app.title:
                self.coordinator.config_entry.async_create_background_task(
                    self.hass, self._async_find_artwork(app, is_youtube(self.coordinator, sid)), f"{DOMAIN} artwork"
                )
        age = report.get("key_age")
        if isinstance(age, (int, float)) and not isinstance(age, bool) and 0 <= age <= MAX_KEY_AGE:
            app.last_key = dt_util.utcnow().replace(microsecond=0) - timedelta(seconds=int(age))
        self._start_timeout(app)
        self._notify()
        if was_open and app.closed_by == "exit" and (app_id := self.coordinator.app_id(sid)):
            self.coordinator.messages.async_app_left(app_id)

    # ------------------------------------------------------------------ commands

    async def _async_next_command(self, sid: str, controls: bool = True, search: bool = False) -> dict[str, Any]:
        """Answer to an app that asks for a command; {} = none for now, ask again."""
        app = self.apps[sid]
        if app.state in (None, STATE_OFF):
            return {}
        self._answer(sid, {})  # a forgotten request of the same app
        if (controls and not app.controls) or search != app.searches:
            app.controls, app.searches = app.controls or controls, search
            self._notify()
        if search and (wanted := self._searches.pop(sid, None)) is not None:
            wanted[1].set()
            return {"command": "search", "text": wanted[0]}
        sent_at, command = self._commands.pop(sid, (0.0, {}))
        if command and time.monotonic() - sent_at < COMMAND_PATIENCE:
            return command
        waiting = self._waiting[sid] = self.hass.loop.create_future()
        try:
            return await asyncio.wait_for(waiting, COMMAND_WAIT)
        except TimeoutError:
            return {}
        finally:
            if self._waiting.get(sid) is waiting:
                del self._waiting[sid]

    @callback
    def _answer(self, sid: str, command: dict[str, Any]) -> bool:
        waiting = self._waiting.pop(sid, None)
        if waiting is None or waiting.done():
            return False
        waiting.set_result(command)
        return True

    @callback
    def _no_commands(self, sid: str) -> None:
        self.apps[sid].controls = self.apps[sid].searches = False
        self._commands.pop(sid, None)
        self._answer(sid, {})

    @callback
    def async_release(self, _event: Any = None) -> None:
        """Answer everything that waits (unload, Home Assistant stops)."""
        for sid in list(self._waiting):
            self._answer(sid, {})

    @callback
    def async_command(self, sid: str, command: str, position: float | None = None) -> None:
        """play, pause or seek (``position`` in seconds)."""
        app = self.apps[sid]
        if not app.controls:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_controls")
        data: dict[str, Any] = {"command": command}
        if position is not None:
            data["position"] = position
            app.move(min(position, app.duration or position), app.duration, app.state)  # shown at once
            self._notify()
        if not self._answer(sid, data):
            self._commands[sid] = (time.monotonic(), data)  # it asks again within a second

    async def async_search(self, sid: str, text: str, seconds: float = SEARCH_PATIENCE) -> bool:
        """Open the search of the app with this text; False = it did not take it in time (not installed with it)."""
        if self.apps[sid].searches and self._answer(sid, {"command": "search", "text": text}):
            return True
        if (older := self._searches.get(sid)) is not None:
            older[1].set()  # nobody waits for that one any more
        taken = asyncio.Event()
        self._searches[sid] = (text, taken)
        try:
            async with asyncio.timeout(seconds):
                await taken.wait()
        except TimeoutError:
            return False
        finally:
            if self._searches.get(sid) == (text, taken):
                del self._searches[sid]
        return True

    async def _async_find_artwork(self, app: Playback, youtube: bool) -> None:
        asked = (app.title, app.detail, app.poster)
        if youtube:
            artwork = await self._finder.async_youtube(app.poster)
        else:
            artwork = await self._finder.async_find(app.title or "", app.detail, app.poster)
        if artwork is not None and (app.title, app.detail, app.poster) == asked:
            app.artwork = artwork
            self._notify()

    @callback
    def _closed(self, app: Playback, closed_by: str) -> None:
        app.state = STATE_OFF
        app.forget()
        self._no_commands(next(sid for sid, other in self.apps.items() if other is app))
        app.closed_by, app.seen_running = closed_by, False
        self._start_timeout(app)
        self._notify()

    @callback
    def async_polled(self, sid: str, running: bool, started: float) -> None:
        """The TV was asked whether the app runs (``started`` = time.monotonic() before asking).

        Catches a closed app whose last report did not get through. Trusted only if the TV said "running"
        since the app was opened, and only without a report since the question.
        """
        app = self.apps.get(sid)
        if app is None or app.state not in ON_SCREEN:
            return
        if running:
            app.seen_running = True
        elif app.seen_running and app.reported_at < started:
            self._closed(app, "not_running")

    @callback
    def async_shown(self) -> None:
        """Local control said what is on screen: YouTube cannot always say itself that it was left."""
        local = self.coordinator.local
        if not local.connected and local.power is not False:
            return
        left, self._shown = self._shown, local.app_id
        if left is None or left == self._shown:
            return
        for sid, app in self.apps.items():
            if app.state in ON_SCREEN and self.coordinator.app_id(sid) == left and is_youtube(self.coordinator, sid):
                self._closed(app, "not_running")

    def on_screen(self, since: float = 0.0) -> str | None:
        """The app that reports it is on screen (last report after ``since``)."""
        active = [
            (app.reported_at, sid)
            for sid, app in self.apps.items()
            if app.state in ON_SCREEN and app.reported_at >= since
        ]
        return max(active)[1] if active else None

    @callback
    def _start_timeout(self, app: Playback) -> None:
        """Count the app as closed if it does not report in time (closed, or the TV was turned off)."""
        if app.cancel_timeout:
            app.cancel_timeout()
            app.cancel_timeout = None
        if app.state == STATE_OFF:
            return

        @callback
        def expired(_now: datetime) -> None:
            app.cancel_timeout = None
            self._closed(app, "timeout")

        app.cancel_timeout = async_call_later(self.hass, PLAYBACK_TIMEOUT, expired)


def is_youtube(coordinator: HabrewCoordinator, subentry_id: str) -> bool:
    """An app that shows YouTube's own page; playback reports are added to it in its own way."""
    release = coordinator.data.releases.get(subentry_id)
    return release is not None and release.package_id in YOUTUBE_PACKAGES


def search_supported(coordinator: HabrewCoordinator, subentry_id: str) -> bool:
    """Whether searching can be added to the app when it is installed (YouTube for Tizen)."""
    release = coordinator.data.releases.get(subentry_id)
    return release is not None and release.package_id in SEARCH_PACKAGES


def playback_supported(coordinator: HabrewCoordinator, subentry_id: str) -> bool:
    release = coordinator.data.releases.get(subentry_id)
    return release is not None and release.package_id in (*PLAYBACK_PACKAGES, *YOUTUBE_PACKAGES)


def playback_url(hass: HomeAssistant, webhook_id: str) -> str:
    """Address the TV reports to."""
    try:
        return f"{base_url(hass)}{webhook.async_generate_path(webhook_id)}"
    except NoURLAvailableError as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_local_url") from err
