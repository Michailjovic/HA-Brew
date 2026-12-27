"""Media player of a TV: what Nuvio or Stremio plays, where it is, and (Nuvio) pausing and going to another time."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.const import STATE_OFF, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from .coordinator import HabrewConfigEntry, HabrewCoordinator
from .platforms import tv_device_info
from .playback import Playback
from .stremio import webos_entity

PARALLEL_UPDATES = 0
STATES = {"playing": MediaPlayerState.PLAYING, "paused": MediaPlayerState.PAUSED, "idle": MediaPlayerState.IDLE}
EPISODE_RX = re.compile(r"S(\d+):E(\d+)(?: – (.+))?")
CONTROLS = MediaPlayerEntityFeature.PLAY | MediaPlayerEntityFeature.PAUSE


async def async_setup_entry(
    hass: HomeAssistant, entry: HabrewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    if coordinator.playback.apps or coordinator.stremio.enabled:
        async_add_entities([TvPlayer(coordinator)])


class TvPlayer(MediaPlayerEntity):
    """Shows the app that plays; the TV itself is not controlled here."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_device_class = MediaPlayerDeviceClass.TV

    def __init__(self, coordinator: HabrewCoordinator) -> None:
        entry = coordinator.config_entry
        self._coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_player"
        self._attr_device_info = tv_device_info(entry)

    async def async_added_to_hass(self) -> None:
        coordinator = self._coordinator
        self.async_on_remove(coordinator.playback.async_add_listener(self.async_write_ha_state))
        self.async_on_remove(coordinator.stremio.async_add_listener(self.async_write_ha_state))
        if coordinator.active_apps is not None:
            self.async_on_remove(coordinator.active_apps.async_add_listener(self.async_write_ha_state))
        elif tv := webos_entity(self.hass, coordinator):
            self.async_on_remove(async_track_state_change_event(self.hass, tv, self._async_tv_changed))

    @callback
    def _async_tv_changed(self, _event: Any) -> None:
        self.async_write_ha_state()

    # ------------------------------------------------------------------ which app

    def _shown(self) -> tuple[str | None, Playback | None]:
        """(app subentry id, what it plays); no id = Stremio, no Playback = nothing is open."""
        coordinator = self._coordinator
        apps: list[tuple[str | None, Playback]] = list(coordinator.playback.apps.items())
        if coordinator.stremio.enabled:
            apps.append((None, coordinator.stremio.app))
        for state in STATES:
            if found := [item for item in apps if item[1].state == state]:
                return max(found, key=lambda item: item[1].reported_at)
        return None, None

    @property
    def _app(self) -> Playback:
        """What plays, an empty one in menus."""
        app = self._shown()[1]
        return app if app is not None and app.title else Playback()

    @property
    def state(self) -> MediaPlayerState:
        app = self._shown()[1]
        if app is not None and app.state in STATES:
            return STATES[app.state]
        return MediaPlayerState.IDLE if self._tv_is_on() else MediaPlayerState.OFF

    def _tv_is_on(self) -> bool:
        coordinator = self._coordinator
        if coordinator.active_apps is not None:
            data = coordinator.active_apps.data
            return bool(data and data.reachable)
        entity_id = webos_entity(self.hass, coordinator)
        state = self.hass.states.get(entity_id) if entity_id else None
        return state is not None and state.state not in (STATE_OFF, STATE_UNAVAILABLE, STATE_UNKNOWN)

    @property
    def app_name(self) -> str | None:
        sid, app = self._shown()
        if app is None:
            return None
        return self._coordinator.app_subentries[sid].title if sid else "Stremio"

    # ------------------------------------------------------------------ what plays

    def _episode(self) -> re.Match[str] | None:
        return EPISODE_RX.fullmatch(self._app.detail or "")

    @property
    def media_content_type(self) -> MediaType | None:
        if self._app.title is None:
            return None
        return MediaType.TVSHOW if self._episode() else MediaType.MOVIE

    @property
    def media_title(self) -> str | None:
        episode = self._episode()
        return (episode.group(3) if episode else None) or self._app.title

    @property
    def media_series_title(self) -> str | None:
        return self._app.title if self._episode() else None

    @property
    def media_season(self) -> str | None:
        episode = self._episode()
        return episode.group(1) if episode else None

    @property
    def media_episode(self) -> str | None:
        episode = self._episode()
        return episode.group(2) if episode else None

    @property
    def media_image_url(self) -> str | None:
        app = self._app
        return (app.artwork and app.artwork.backdrop) or app.poster or (app.artwork.poster if app.artwork else None)

    @property
    def media_duration(self) -> int | None:
        return round(self._app.duration) if self._app.duration else None

    @property
    def media_position(self) -> int | None:
        return round(self._app.position) if self._app.position is not None else None

    @property
    def media_position_updated_at(self) -> datetime | None:
        return self._app.position_at

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        app = self._app
        return {"detail": app.detail, "imdb_id": app.artwork.imdb_id if app.artwork else None}

    # ------------------------------------------------------------------ control

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        sid, app = self._shown()
        if sid is None or app is None or not app.controls or not app.title:
            return MediaPlayerEntityFeature(0)
        return CONTROLS | (MediaPlayerEntityFeature.SEEK if app.duration else MediaPlayerEntityFeature(0))

    @callback
    def _command(self, command: str, position: float | None = None) -> None:
        if (sid := self._shown()[0]) is not None:
            self._coordinator.playback.async_command(sid, command, position)

    async def async_media_play(self) -> None:
        self._command("play")

    async def async_media_pause(self) -> None:
        self._command("pause")

    async def async_media_seek(self, position: float) -> None:
        self._command("seek", max(position, 0.0))
