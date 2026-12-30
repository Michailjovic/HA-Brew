"""Binary sensors of local control (Samsung, experimental): is the TV on, is it connected."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HabrewConfigEntry
from .local_control import LocalEntity

PARALLEL_UPDATES = 0
JOURNAL_SHOWN = 15


async def async_setup_entry(
    hass: HomeAssistant, entry: HabrewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if entry.runtime_data.local.enabled:
        async_add_entities([LocalPower(entry.runtime_data, "power"), LocalConnected(entry.runtime_data, "connected")])


class LocalPower(LocalEntity, BinarySensorEntity):
    """What the TV itself reports; without its connection what its REST API says."""

    _attr_device_class = BinarySensorDeviceClass.POWER

    @property
    def available(self) -> bool:
        return self._local.power is not None

    @property
    def is_on(self) -> bool | None:
        return self._local.power


class LocalConnected(LocalEntity, BinarySensorEntity):
    """The connection the TV keeps to Home Assistant; the attributes say what happened with it."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _unrecorded_attributes = frozenset({"journal"})

    @property
    def is_on(self) -> bool:
        return self._local.connected

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"problem": self._local.problem, "journal": self._local.journal[-JOURNAL_SHOWN:]}
