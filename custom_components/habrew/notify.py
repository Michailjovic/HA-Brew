"""Notify entity: a message on the screen of a Samsung TV with HA-Brew Messages."""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HabrewConfigEntry, HabrewCoordinator
from .messages import messages_subentry
from .platforms import tv_device_info

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant, entry: HabrewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if (sid := messages_subentry(entry.runtime_data)) is not None:
        async_add_entities([TvMessagesEntity(entry.runtime_data, sid)])


class TvMessagesEntity(NotifyEntity):
    """Shows the message in the TV's notification banner."""

    _attr_has_entity_name = True
    _attr_translation_key = "messages"
    _attr_icon = "mdi:message-text-outline"
    _attr_supported_features = NotifyEntityFeature.TITLE

    def __init__(self, coordinator: HabrewCoordinator, subentry_id: str) -> None:
        entry = coordinator.config_entry
        self._messages = coordinator.messages
        self._attr_unique_id = f"{entry.entry_id}_{subentry_id}_messages"
        self._attr_device_info = tv_device_info(entry)

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        await self._messages.async_send(message, title)
