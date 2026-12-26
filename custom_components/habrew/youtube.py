"""Tells HA-Brew Messages on a Samsung TV whether YouTube is open.

The app on the TV returns to the chosen app when another one closes. It cannot see that for YouTube: Samsung's
YouTube player stays in the TV's list of running apps. The TV's DIAL server knows, but it refuses apps on the TV
itself and answers other devices, so Home Assistant asks.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import aiohttp
from homeassistant.const import CONF_HOST
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval

if TYPE_CHECKING:
    from .coordinator import HabrewCoordinator

_LOGGER = logging.getLogger(__name__)
INTERVAL = timedelta(seconds=2)
TIMEOUT = aiohttp.ClientTimeout(total=3)
DIAL_PORT = 8080
DIAL_PATHS = ("/ws/app/YouTube", "/ws/apps/YouTube")  # newer TVs, older TVs
STATE_RX = re.compile(r"<state>\s*(\w+)")


class YoutubeWatch:
    """Asks only while it is needed: the TV is on and returning to the app is turned on."""

    def __init__(self, hass: HomeAssistant, coordinator: HabrewCoordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.told: bool | None = None  # what the app on the TV knows
        self._path = DIAL_PATHS[0]
        self._busy = False

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        return async_track_time_interval(self.hass, self._async_tick, INTERVAL, cancel_on_shutdown=True)

    def _needed(self) -> bool:
        coordinator = self.coordinator
        polled = coordinator.active_apps.data if coordinator.active_apps else None
        return bool(
            coordinator.return_to_app
            and coordinator.power_on_app
            and coordinator.messages.wants_youtube
            and polled is not None
            and polled.reachable
        )

    async def _async_tick(self, _now: datetime | None = None) -> None:
        if self._busy or not self._needed():
            return
        self._busy = True
        try:
            is_open = await self.async_is_open()
            if (
                is_open is not None
                and is_open != self.told
                and await self.coordinator.messages.async_tell_youtube(is_open)
            ):
                self.told = is_open
        finally:
            self._busy = False

    async def async_is_open(self) -> bool | None:
        """None = the TV did not say."""
        host = self.coordinator.config_entry.data[CONF_HOST]
        for path in dict.fromkeys((self._path, *DIAL_PATHS)):
            try:
                async with async_get_clientsession(self.hass).get(
                    f"http://{host}:{DIAL_PORT}{path}", timeout=TIMEOUT
                ) as resp:
                    text = await resp.text()
                    status = resp.status
            except (aiohttp.ClientError, TimeoutError, UnicodeDecodeError) as err:
                _LOGGER.debug("The TV did not say whether YouTube is open: %s", err)
                return None
            if status == 200 and (state := STATE_RX.search(text)):
                self._path = path
                return state.group(1).lower() != "stopped"
        return None
