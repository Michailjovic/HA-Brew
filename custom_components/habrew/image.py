"""Image: wide picture (16:9) of what Nuvio or Stremio is playing."""

from __future__ import annotations

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import HabrewConfigEntry, HabrewCoordinator
from .platforms import is_player, tv_device_info
from .playback import Playback, PlaybackReceiver
from .player import PlayerImage
from .stremio import StremioWatch

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: HabrewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    if is_player(entry):
        async_add_entities([PlayerImage(hass, entry)])
        return
    coordinator = entry.runtime_data
    async_add_entities(
        PlaybackImage(hass, coordinator, coordinator.playback, app, sid, coordinator.app_subentries[sid].title)
        for sid, app in coordinator.playback.apps.items()
    )
    if (stremio := coordinator.stremio).enabled:
        async_add_entities([PlaybackImage(hass, coordinator, stremio, stremio.app, "stremio", "Stremio")])


class PlaybackImage(ImageEntity):
    """Home Assistant downloads the picture, so a wall tablet needs no access to the internet."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "picture"
    _attr_image_url = None

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: HabrewCoordinator,
        receiver: PlaybackReceiver | StremioWatch,
        app: Playback,
        key: str,
        title: str,
    ) -> None:
        super().__init__(hass)
        entry = coordinator.config_entry
        self._receiver = receiver
        self._app = app
        self._attr_unique_id = f"{entry.entry_id}_{key}_picture"
        self._attr_translation_placeholders = {"app": title}
        self._attr_device_info = tv_device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._receiver.async_add_listener(self._async_changed))

    @callback
    def _async_changed(self) -> None:
        artwork = self._app.artwork
        url = (artwork and artwork.backdrop) or self._app.poster or (artwork.poster if artwork else None)
        if url == self._attr_image_url:
            return
        self._attr_image_url = url
        self._cached_image = None
        self._attr_image_last_updated = dt_util.utcnow() if url else None
        self.async_write_ha_state()
