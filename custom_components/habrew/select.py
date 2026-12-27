"""Select: which app a Samsung TV with HA-Brew Messages opens when it turns on, sound mode of an AV receiver."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import HabrewConfigEntry, HabrewCoordinator
from .messages import messages_subentry
from .platforms import is_receiver, tv_device_info
from .receiver import Receiver, receiver_device_info

PARALLEL_UPDATES = 1
OPTION_NONE = "none"


async def async_setup_entry(
    hass: HomeAssistant, entry: HabrewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if is_receiver(entry):
        async_add_entities([SoundModeSelect(entry)])
        return
    if (sid := messages_subentry(entry.runtime_data)) is not None:
        async_add_entities([PowerOnAppSelect(entry.runtime_data, sid)])


class PowerOnAppSelect(CoordinatorEntity[HabrewCoordinator], SelectEntity):
    """The TV remembers the choice and opens the app by itself, without Home Assistant."""

    _attr_has_entity_name = True
    _attr_translation_key = "power_on_app"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:television-play"

    def __init__(self, coordinator: HabrewCoordinator, messages_sid: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_{messages_sid}_power_on_app"
        self._attr_device_info = tv_device_info(entry)
        self._apps: dict[str, str] = {}  # option -> app subentry id
        for sid, subentry in coordinator.app_subentries.items():
            if sid == messages_sid:
                continue
            option, number = subentry.title, 2
            while option in self._apps or option == OPTION_NONE:
                option, number = f"{subentry.title} ({number})", number + 1
            self._apps[option] = sid
        self._attr_options = [OPTION_NONE, *self._apps]

    @property
    def current_option(self) -> str:
        chosen = self.coordinator.power_on_app
        return next((option for option, sid in self._apps.items() if sid == chosen), OPTION_NONE)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        info = self.coordinator.messages.power_on or {}
        result = info.get("result") or {}
        chosen = self.coordinator.power_on_app
        return {
            "on_tv": bool(info) and info.get("app") == (self.coordinator.app_id(chosen) if chosen else None),
            "last_attempt": result.get("at"),
            "last_opened": result.get("opened"),
            "last_reason": result.get("reason"),
            "last_detail": result.get("detail"),
        }

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_power_on_app(self._apps.get(option))


class SoundModeSelect(SelectEntity):
    """The modes are those the receiver offers for the signal that plays now."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "sound_mode"
    _attr_icon = "mdi:surround-sound"

    def __init__(self, entry: HabrewConfigEntry) -> None:
        self._receiver: Receiver = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_select_sound_mode"
        self._attr_device_info = receiver_device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._receiver.async_add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return self._receiver.available and self._receiver.is_on and bool(self._receiver.modes)

    @property
    def options(self) -> list[str]:
        return self._receiver.modes

    @property
    def current_option(self) -> str | None:
        return self._receiver.mode if self._receiver.mode in self._receiver.modes else None

    async def async_select_option(self, option: str) -> None:
        if not await self._receiver.async_select_mode(option):
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="sound_mode_failed",
                translation_placeholders={"mode": option},
            )
