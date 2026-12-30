"""Samsung: which of the managed apps is running / on screen (polled through the TV's REST API)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .const import DOMAIN
from .drivers.base import DeviceError
from .drivers.tizen.rest import TizenRest

if TYPE_CHECKING:
    from .coordinator import HabrewCoordinator

_LOGGER = logging.getLogger(__name__)
ACTIVE_APP_INTERVAL = timedelta(seconds=15)
GONE = 2  # unanswered polls after which the TV is taken for unplugged or out of the network


@dataclass
class ActiveApps:
    """Result of one poll."""

    reachable: bool = False
    visible: str | None = None  # app subentry id
    running: list[str] = field(default_factory=list)  # app subentry ids
    unanswered: int = 0  # polls in a row without any answer (in standby newer TVs answer), counted up to GONE


class ActiveAppCoordinator(DataUpdateCoordinator[ActiveApps]):
    """Polls only while an entity listens (DataUpdateCoordinator default)."""

    def __init__(self, hass: HomeAssistant, main: HabrewCoordinator) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=main.config_entry,
            name=f"{DOMAIN} {main.config_entry.title} active app",
            update_interval=ACTIVE_APP_INTERVAL,
            always_update=False,
        )
        self.main = main
        self.rest = TizenRest(async_get_clientsession(hass, verify_ssl=False), main.config_entry.data[CONF_HOST])

        self._polled_at = 0.0  # time.monotonic() when the last poll started
        self.answers = False  # whether this TV ever answered: with the REST API off its silence says nothing

    @property
    def visible(self) -> str | None:
        """App on screen. Newer TVs (seen on Tizen 9) answer visible=false for every app; there only apps
        that report playback are recognized, unless local control knows better."""
        local = self.main.local
        if local.connected and local.on_screen is not None:
            return self.main.subentry_of(local.app_id)
        reporting = self.main.playback
        if self.data is None or not self.data.reachable:
            return reporting.on_screen(self._polled_at)  # opened since the TV last did not answer
        return self.data.visible or reporting.on_screen()

    def _silence(self) -> ActiveApps:
        before = self.data.unanswered if self.data is not None else 0
        return ActiveApps(unanswered=min(before + 1, GONE))

    async def _async_update_data(self) -> ActiveApps:
        self._polled_at = started = time.monotonic()
        result = ActiveApps()
        try:
            state = await self.rest.power_state()
        except DeviceError:
            return self._silence()  # TV off or REST disabled
        self.answers = True
        if state not in (None, "on"):
            return ActiveApps()  # in standby newer TVs still answer, also about apps
        result.reachable = True
        just_turned_on = self.data is None or not self.data.reachable
        self.main.messages.async_tv_is_on(just_turned_on)
        for subentry_id in self.main.app_subentries:
            app_id = self.main.app_id(subentry_id)
            if not app_id:
                continue
            try:
                status = await self.rest.app_status(app_id)
            except DeviceError:
                return self._silence()  # turned off meanwhile
            except ValueError:
                continue
            self.main.playback.async_polled(subentry_id, status is not None and status.running, started)
            if status is None:
                continue
            if status.running:
                result.running.append(subentry_id)
            if status.visible and result.visible is None:
                result.visible = subentry_id
        return result
