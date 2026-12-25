"""Messages from Home Assistant on the screen of a Samsung TV.

HA-Brew installs its own small app on the TV ("HA-Brew Messages", drivers/tizen/messages). It listens on the
local network and shows what it gets in the TV's notification banner, over whatever is on screen.
"""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant.components.notify import ATTR_DATA, ATTR_MESSAGE, ATTR_TITLE
from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN
from homeassistant.components.notify.const import NOTIFY_SERVICE_SCHEMA
from homeassistant.const import CONF_HOST
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_set_service_schema
from homeassistant.util import slugify

from .const import CONF_SOURCE, DOMAIN, SOURCE_MESSAGES
from .drivers.base import DeviceError
from .drivers.tizen.messages import MESSAGES_PORT

if TYPE_CHECKING:
    from .coordinator import HabrewCoordinator

_LOGGER = logging.getLogger(__name__)

DEFAULT_DURATION = 10  # seconds
MIN_DURATION, MAX_DURATION = 3, 60
MAX_TITLE, MAX_MESSAGE = 100, 1000
TIMEOUT = aiohttp.ClientTimeout(total=5)
START_ATTEMPTS = 6  # how often the app is asked after an install whether it runs
START_DELAY = 2


def messages_subentry(coordinator: HabrewCoordinator) -> str | None:
    """Subentry id of HA-Brew Messages, if this TV has it."""
    return next(
        (sid for sid, s in coordinator.app_subentries.items() if s.data.get(CONF_SOURCE) == SOURCE_MESSAGES), None
    )


class TvMessages:
    """Talks to HA-Brew Messages on one TV."""

    def __init__(self, hass: HomeAssistant, coordinator: HabrewCoordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator

    def _url(self, path: str) -> str:
        return f"http://{self.coordinator.config_entry.data[CONF_HOST]}:{MESSAGES_PORT}{path}"

    def _error(self, key: str, error: str = "") -> HomeAssistantError:
        return HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key=key,
            translation_placeholders={"tv": self.coordinator.config_entry.title, "error": error},
        )

    async def async_health(self) -> dict[str, Any] | None:
        """What the app says about itself, None = it does not run (or the TV is off)."""
        try:
            async with async_get_clientsession(self.hass).get(self._url("/health"), timeout=TIMEOUT) as resp:
                data = await resp.json()
        except (aiohttp.ClientError, TimeoutError, ValueError):
            return None
        return data if isinstance(data, dict) and data.get("app") == "ha-brew-messages" else None

    async def async_send(self, message: str, title: str | None = None, duration: Any = None) -> None:
        try:
            seconds = int(float(duration)) if duration is not None else DEFAULT_DURATION
        except (TypeError, ValueError):
            seconds = DEFAULT_DURATION
        body = {
            "title": (title or "Home Assistant").strip()[:MAX_TITLE],
            "message": message.strip()[:MAX_MESSAGE],
            "duration": max(MIN_DURATION, min(MAX_DURATION, seconds)),
        }
        try:
            async with async_get_clientsession(self.hass).post(
                self._url("/notify"),
                json=body,
                headers={"X-HA-Brew-Token": self.coordinator.messages_token},
                timeout=TIMEOUT,
            ) as resp:
                status, text = resp.status, await resp.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise self._error("messages_unreachable", str(err) or type(err).__name__) from err
        if status == 403:
            raise self._error("messages_rejected")
        if status != 200:
            raise self._error("messages_failed", text[:200])

    async def async_ensure_running(self, version: str) -> None:
        """After an install: the TV does not start the service by itself, opening the app does."""
        for attempt in range(START_ATTEMPTS):
            if attempt:
                await asyncio.sleep(START_DELAY)
            health = await self.async_health()
            if health and health.get("version") == version:
                if not health.get("supported"):
                    raise self._error("messages_unsupported")
                return
            if attempt == 1:
                try:
                    async with self.coordinator.tv_lock:
                        await self.coordinator.device.launch(self._app_id())
                except (DeviceError, ValueError, TimeoutError, OSError) as err:
                    _LOGGER.debug("Opening HA-Brew Messages failed: %s", err)
        raise self._error("messages_not_started")

    def _app_id(self) -> str:
        sid = messages_subentry(self.coordinator)
        return (self.coordinator.app_id(sid) if sid else None) or ""


@callback
def async_register_service(hass: HomeAssistant, coordinator: HabrewCoordinator) -> CALLBACK_TYPE:
    """Classic action ``notify.ha_brew_<tv>``, next to the notify entity.

    Integrations and scripts that forward notifications often take only such an action, not an entity.
    """
    base = name = f"ha_brew_{slugify(coordinator.config_entry.title)}"
    number = 2
    while hass.services.has_service(NOTIFY_DOMAIN, name):
        name, number = f"{base}_{number}", number + 1

    async def handle(call: ServiceCall) -> None:
        data = call.data.get(ATTR_DATA) or {}
        await coordinator.messages.async_send(
            str(call.data[ATTR_MESSAGE]), call.data.get(ATTR_TITLE), data.get("duration")
        )

    hass.services.async_register(NOTIFY_DOMAIN, name, handle, schema=NOTIFY_SERVICE_SCHEMA)
    async_set_service_schema(
        hass,
        NOTIFY_DOMAIN,
        name,
        {
            "name": f"Show a message on {coordinator.config_entry.title}",
            "description": "Shows a message on the TV screen (HA-Brew Messages).",
            "fields": {
                "message": {"required": True, "selector": {"text": {"multiline": True}}},
                "title": {"selector": {"text": None}},
                "data": {"example": '{"duration": 15}', "selector": {"object": None}},
            },
        },
    )
    return lambda: hass.services.async_remove(NOTIFY_DOMAIN, name)
