"""Playback reports from apps on a TV.

A TV does not tell anyone what an app is playing. For apps in ``PLAYBACK_PACKAGES`` HA-Brew
can add a small script to the package; it reports to a webhook of Home Assistant (local network only).
"""

from __future__ import annotations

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
from .const import CONF_PLAYBACK, DOMAIN, PLAYBACK_PACKAGES, PLAYBACK_TIMEOUT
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


@dataclass
class Playback:
    """What an app reported last."""

    state: str | None = None  # None = not known yet (Home Assistant or the TV entry has just started)
    title: str | None = None
    detail: str | None = None
    poster: str | None = None  # address of the picture the app shows for it
    artwork: Artwork | None = None  # found for it; None = nothing found (yet)
    last_key: datetime | None = None
    closed_by: str | None = None  # how "off" was found out: CLOSED_BY, "not_running" or "timeout"
    reported_at: float = 0.0  # time.monotonic() of the last report
    seen_running: bool = False  # the TV itself confirmed since the app was opened that it runs
    cancel_timeout: CALLBACK_TYPE | None = field(default=None, repr=False)


def _text(value: Any) -> str | None:
    return value.strip()[:MAX_TEXT] or None if isinstance(value, str) else None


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
            if not isinstance(report, dict) or report.get("state") not in PLAYBACK_STATES:
                return web.Response(status=HTTPStatus.BAD_REQUEST)
            self.async_report(sid, report)
            return web.Response(status=HTTPStatus.OK)

        return handle

    @callback
    def async_report(self, sid: str, report: dict[str, Any]) -> None:
        app = self.apps[sid]
        app.state = report["state"]
        app.reported_at = time.monotonic()
        closed_by = report.get("closed_by")
        app.closed_by = closed_by if app.state == STATE_OFF and closed_by in CLOSED_BY else None
        if app.state == STATE_OFF:
            app.seen_running = False
        before = (app.title, app.detail, app.poster)
        app.title = _text(report.get("title"))
        app.detail = _text(report.get("detail"))
        app.poster = _url(report.get("poster"))
        if (app.title, app.detail, app.poster) != before:
            app.artwork = None
            if app.title:
                self.coordinator.config_entry.async_create_background_task(
                    self.hass, self._async_find_artwork(app), f"{DOMAIN} artwork"
                )
        age = report.get("key_age")
        if isinstance(age, (int, float)) and not isinstance(age, bool) and 0 <= age <= MAX_KEY_AGE:
            app.last_key = dt_util.utcnow().replace(microsecond=0) - timedelta(seconds=int(age))
        self._start_timeout(app)
        self._notify()

    async def _async_find_artwork(self, app: Playback) -> None:
        asked = (app.title, app.detail, app.poster)
        artwork = await self._finder.async_find(app.title or "", app.detail, app.poster)
        if artwork is not None and (app.title, app.detail, app.poster) == asked:
            app.artwork = artwork
            self._notify()

    @callback
    def _closed(self, app: Playback, closed_by: str) -> None:
        app.state, app.title, app.detail, app.poster, app.artwork = STATE_OFF, None, None, None, None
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


def playback_supported(coordinator: HabrewCoordinator, subentry_id: str) -> bool:
    release = coordinator.data.releases.get(subentry_id)
    return release is not None and release.package_id in PLAYBACK_PACKAGES


def playback_url(hass: HomeAssistant, webhook_id: str) -> str:
    """Address the TV reports to."""
    try:
        return f"{base_url(hass)}{webhook.async_generate_path(webhook_id)}"
    except NoURLAvailableError as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_local_url") from err
