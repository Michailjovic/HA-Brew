"""Sensors: LG Developer Mode hours left, Samsung active app, playback, sound in an AV receiver."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .active_app import ActiveAppCoordinator
from .coordinator import HabrewConfigEntry, HabrewCoordinator
from .local_control import LocalEntity
from .platforms import is_receiver, tv_device_info
from .playback import PLAYBACK_STATES, Playback, PlaybackReceiver
from .receiver import Receiver, receiver_device_info
from .stremio import StremioWatch

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: HabrewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if is_receiver(entry):
        async_add_entities(cls(entry) for cls in (SignalSensor, SoundModeSensor, SpeakersSensor))
        return
    coordinator = entry.runtime_data
    if coordinator.is_webos:
        async_add_entities([DevModeRemainingSensor(coordinator)])
    elif coordinator.active_apps is not None:
        async_add_entities([ActiveAppSensor(coordinator.active_apps)])
    for sid, app in coordinator.playback.apps.items():
        what = (coordinator, coordinator.playback, app, sid, coordinator.app_subentries[sid].title)
        async_add_entities([PlaybackSensor(*what), LastKeySensor(*what)])
    if coordinator.local.enabled:
        async_add_entities([LocalOnScreenSensor(coordinator, "on_screen")])
    if (stremio := coordinator.stremio).enabled:
        async_add_entities([PlaybackSensor(coordinator, stremio, stremio.app, "stremio", "Stremio")])


class DevModeRemainingSensor(CoordinatorEntity[HabrewCoordinator], SensorEntity):
    """Apps installed in Developer Mode disappear when this reaches zero."""

    _attr_has_entity_name = True
    _attr_translation_key = "devmode_remaining"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_suggested_display_precision = 0
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:timer-sand"

    def __init__(self, coordinator: HabrewCoordinator) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_devmode_remaining"
        self._attr_device_info = tv_device_info(entry)

    @property
    def native_value(self) -> float | None:
        info = self.coordinator.data.devmode
        return info.remaining_hours if info else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        info = self.coordinator.data.devmode
        expires = info.expires_at if info else None
        return {
            "expires_at": expires.isoformat() if expires else None,
            "checked_at": info.checked_at if info else None,
            "last_extended": info.last_reset if info else None,
            "last_error": info.error if info else None,
        }


STATE_OFF = "off"
STATE_OTHER = "other"


class ActiveAppSensor(CoordinatorEntity[ActiveAppCoordinator], SensorEntity):
    """Which managed app is on screen: its name, "other" (something else) or "off" (TV not answering)."""

    _attr_has_entity_name = True
    _attr_translation_key = "active_app"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_icon = "mdi:application-outline"

    def __init__(self, coordinator: ActiveAppCoordinator) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.entry_id}_active_app"
        self._attr_device_info = tv_device_info(entry)
        self._titles = {sid: sub.title for sid, sub in coordinator.main.app_subentries.items()}
        self._attr_options = [STATE_OFF, STATE_OTHER, *dict.fromkeys(self._titles.values())]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.main.playback.async_add_listener(self.async_write_ha_state))
        if self.coordinator.main.local.enabled:
            self.async_on_remove(self.coordinator.main.local.async_add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> str:
        local = self.coordinator.main.local
        if local.connected and local.power is False:
            return STATE_OFF
        if visible := self.coordinator.visible:
            return self._titles.get(visible, STATE_OTHER)
        data = self.coordinator.data
        return STATE_OTHER if data is not None and data.reachable else STATE_OFF

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        running = data.running if data else []
        visible = self.coordinator.visible
        return {
            "running": [self._titles[s] for s in running if s in self._titles],
            "app_id": self.coordinator.main.app_id(visible) if visible else None,
            "active_app_key": visible,  # pairs with app_key of the app's entities (dashboard card)
        }


class LocalOnScreenSensor(LocalEntity, SensorEntity):
    """App or input on screen as the TV itself reports it (local control)."""

    _attr_icon = "mdi:television"

    @property
    def available(self) -> bool:
        return self._local.power is False or self._local.on_screen is not None

    @property
    def native_value(self) -> str | None:
        return STATE_OFF if self._local.power is False else self._local.on_screen

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self._local.state
        names = ("app_id", "content_input", "content_title", "input_source", "volume", "muted")
        return {name: getattr(state, name, None) for name in names}


class _PlaybackEntity(SensorEntity):
    """Pushed by the script HA-Brew added to the app, or found out by StremioWatch."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: HabrewCoordinator,
        receiver: PlaybackReceiver | StremioWatch,
        app: Playback,
        key: str,
        title: str,
    ) -> None:
        entry = coordinator.config_entry
        self._receiver = receiver
        self._app = app
        self._attr_unique_id = f"{entry.entry_id}_{key}_{self._attr_translation_key}"
        self._attr_translation_placeholders = {"app": title}
        self._attr_device_info = tv_device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._receiver.async_add_listener(self.async_write_ha_state))


class PlaybackSensor(_PlaybackEntity):
    """What the app is doing: off (closed), idle (menus), playing or paused."""

    _attr_translation_key = "playback"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = PLAYBACK_STATES
    _attr_icon = "mdi:play-pause"

    @property
    def native_value(self) -> str | None:
        return self._app.state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        artwork = self._app.artwork
        return {
            "title": self._app.title,
            "detail": self._app.detail,
            "poster": self._app.poster or (artwork.poster if artwork else None),
            "backdrop": artwork.backdrop if artwork else None,
            "imdb_id": artwork.imdb_id if artwork else None,
            "closed_by": self._app.closed_by,
        }


class LastKeySensor(_PlaybackEntity):
    """When the remote was last used in the app (updated at most every 20 seconds)."""

    _attr_translation_key = "last_key"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:remote-tv"

    @property
    def native_value(self) -> datetime | None:
        return self._app.last_key


class ReceiverSensor(SensorEntity):
    """What an AV receiver says about the sound."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry: HabrewConfigEntry) -> None:
        self._receiver: Receiver = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_{self._attr_translation_key}"
        self._attr_device_info = receiver_device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._receiver.async_add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return self._receiver.available


class SignalSensor(ReceiverSensor):
    """The sound that arrives, for example "PCM 2.0" or "DTS-HD MA 7.1"."""

    _attr_translation_key = "input_signal"
    _attr_icon = "mdi:surround-sound"

    @property
    def native_value(self) -> str | None:
        if not self._receiver.is_on:
            return STATE_OFF
        return "no_signal" if self._receiver.has_signal is False else self._receiver.signal

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        receiver = self._receiver
        known = receiver.is_on and bool(receiver.has_signal)
        return {
            "format": receiver.format if known else None,
            "channels": receiver.channels if known else [],
            "sample_rate_khz": receiver.sample_rate if known else None,
            "digital_input": receiver.lines.get("SD"),
        }


class SoundModeSensor(ReceiverSensor):
    """How the receiver processes it, for example "DTS Neural:X"."""

    _attr_translation_key = "sound_mode"
    _attr_icon = "mdi:tune-vertical"

    @property
    def native_value(self) -> str | None:
        return self._receiver.mode if self._receiver.is_on else STATE_OFF


class SpeakersSensor(ReceiverSensor):
    """How many speakers play; more than channels in the signal means that the receiver adds the rest."""

    _attr_translation_key = "active_speakers"
    _attr_icon = "mdi:speaker-multiple"

    @property
    def native_value(self) -> int | None:
        if not self._receiver.is_on:
            return 0
        return self._receiver.speakers[0] if self._receiver.speakers else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        speakers = self._receiver.speakers if self._receiver.is_on else None
        return {"speakers": speakers[1] if speakers else []}
