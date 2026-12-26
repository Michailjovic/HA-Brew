"""Switch: a Samsung TV with HA-Brew Messages goes back to the chosen app when another app closes."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import HabrewConfigEntry, HabrewCoordinator
from .messages import messages_subentry
from .platforms import tv_device_info

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: HabrewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if (sid := messages_subentry(entry.runtime_data)) is not None:
        async_add_entities([ReturnToAppSwitch(entry.runtime_data, sid)])


class ReturnToAppSwitch(CoordinatorEntity[HabrewCoordinator], SwitchEntity):
    """The app is the one chosen for power-on; the TV does it by itself."""

    _attr_has_entity_name = True
    _attr_translation_key = "return_to_app"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:arrow-u-left-top"

    def __init__(self, coordinator: HabrewCoordinator, messages_sid: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{messages_sid}_return_to_app"
        self._attr_device_info = tv_device_info(entry)

    @property
    def is_on(self) -> bool:
        return self.coordinator.return_to_app

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_power_on_app(return_to_app=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_power_on_app(return_to_app=False)
