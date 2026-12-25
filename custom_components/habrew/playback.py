"""Playback reports from apps on a Samsung TV.

A Samsung TV does not tell anyone whether an app is playing. For apps in ``PLAYBACK_PACKAGES`` HA-Brew
can add a small script to the package; it reports to a webhook of Home Assistant (local network only).
"""

from __future__ import annotations

import json
import logging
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

from .const import CONF_PLAYBACK, DOMAIN, PLAYBACK_PACKAGES, PLAYBACK_TIMEOUT
from .samsung_login import base_url

if TYPE_CHECKING:
    from .coordinator import HabrewCoordinator

_LOGGER = logging.getLogger(__name__)

STATE_OFF = "off"
PLAYBACK_STATES = [STATE_OFF, "idle", "playing", "paused"]
MAX_BODY = 4096
MAX_TEXT = 200
MAX_KEY_AGE = 24 * 3600


@dataclass
class Playback:
    """What an app reported last."""

    state: str | None = None  # None = not known yet (Home Assistant or the TV entry has just started)
    title: str | None = None
    detail: str | None = None
    last_key: datetime | None = None
    cancel_timeout: CALLBACK_TYPE | None = field(default=None, repr=False)


def _text(value: Any) -> str | None:
    return value.strip()[:MAX_TEXT] or None if isinstance(value, str) else None


class PlaybackReceiver:
    """Webhooks and last reports of the apps of one TV."""

    def __init__(self, hass: HomeAssistant, coordinator: HabrewCoordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.apps: dict[str, Playback] = {}  # by app subentry id
        self._registered: list[str] = []
        self._listeners: list[CALLBACK_TYPE] = []

    @callback
    def async_start(self) -> None:
        for sid, subentry in self.coordinator.app_subentries.items():
            if not subentry.data.get(CONF_PLAYBACK) or self.coordinator.is_webos:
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
        app.title = _text(report.get("title"))
        app.detail = _text(report.get("detail"))
        age = report.get("key_age")
        if isinstance(age, (int, float)) and not isinstance(age, bool) and 0 <= age <= MAX_KEY_AGE:
            app.last_key = dt_util.utcnow().replace(microsecond=0) - timedelta(seconds=int(age))
        self._start_timeout(app)
        self._notify()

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
            app.state, app.title, app.detail = STATE_OFF, None, None
            self._notify()

        app.cancel_timeout = async_call_later(self.hass, PLAYBACK_TIMEOUT, expired)


def playback_supported(coordinator: HabrewCoordinator, subentry_id: str) -> bool:
    release = coordinator.data.releases.get(subentry_id)
    return not coordinator.is_webos and release is not None and release.package_id in PLAYBACK_PACKAGES


def playback_url(hass: HomeAssistant, webhook_id: str) -> str:
    """Address the TV reports to."""
    try:
        return f"{base_url(hass)}{webhook.async_generate_path(webhook_id)}"
    except NoURLAvailableError as err:
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="no_local_url") from err
