"""Media player of a TV: what Nuvio, YouTube or Stremio plays, where it is, and (Nuvio, YouTube) pausing and going to another time."""

from __future__ import annotations

import re
from datetime import datetime
from typing import TYPE_CHECKING, Any

from homeassistant.components.media_player import (
    ATTR_MEDIA_EXTRA,
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.const import STATE_OFF, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN
from .coordinator import HabrewConfigEntry, HabrewCoordinator
from .local_control import KEY_RX
from .messages import messages_subentry
from .platforms import tv_device_info
from .playback import Playback, is_youtube
from .search import TvSearch
from .stremio import SAMSUNG_APP, webos_entity

if TYPE_CHECKING:
    from .local_control import LocalControl

PARALLEL_UPDATES = 0
STATES = {"playing": MediaPlayerState.PLAYING, "paused": MediaPlayerState.PAUSED, "idle": MediaPlayerState.IDLE}
EPISODE_RX = re.compile(r"S(\d+):E(\d+)(?: – (.+))?")
CONTROLS = MediaPlayerEntityFeature.PLAY | MediaPlayerEntityFeature.PAUSE
LOCAL_CONTROLS = (
    MediaPlayerEntityFeature.TURN_ON
    | MediaPlayerEntityFeature.TURN_OFF
    | MediaPlayerEntityFeature.VOLUME_SET
    | MediaPlayerEntityFeature.VOLUME_STEP
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.SELECT_SOURCE
    | MediaPlayerEntityFeature.PLAY_MEDIA
)
STREMIO = "Stremio"


async def async_setup_entry(
    hass: HomeAssistant, entry: HabrewConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    coordinator = entry.runtime_data
    if coordinator.local.enabled:
        async_add_entities([LocalTvPlayer(coordinator)])
    elif coordinator.playback.apps or coordinator.stremio.enabled:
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
        if (sid := self._shown()[0]) is not None and is_youtube(self._coordinator, sid):
            return MediaType.VIDEO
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


class LocalTvPlayer(TvPlayer):
    """With local control (Samsung) the TV itself is controlled as well."""

    _unrecorded_attributes = frozenset({"search_sources"})

    def __init__(self, coordinator: HabrewCoordinator) -> None:
        super().__init__(coordinator)
        self._search = TvSearch(coordinator, self._async_open)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """``search_sources``: where ``play_media`` with the type ``search`` can search, for the search card."""
        return {
            **(super().extra_state_attributes or {}),
            "search_sources": [
                {"name": target.name, "kind": target.kind, "picture": target.picture} for target in self._search.targets
            ],
        }

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self._local.async_add_listener(self.async_write_ha_state))

    @property
    def _local(self) -> LocalControl:
        return self._coordinator.local

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        return super().supported_features | LOCAL_CONTROLS

    @property
    def state(self) -> MediaPlayerState:
        return MediaPlayerState.OFF if self._local.power is False else super().state

    def _tv_is_on(self) -> bool:
        return self._local.power is True

    @property
    def app_name(self) -> str | None:
        return super().app_name or self.source

    @property
    def app_id(self) -> str | None:
        return self._local.app_id

    # ------------------------------------------------------------------ power and volume

    async def async_turn_on(self) -> None:
        await self._local.async_turn_on()

    async def async_turn_off(self) -> None:
        await self._local.async_turn_off()

    @property
    def volume_level(self) -> float | None:
        state = self._local.state
        return state.volume / 100 if state is not None and state.volume is not None else None

    @property
    def is_volume_muted(self) -> bool | None:
        state = self._local.state
        return state.muted if state is not None else None

    async def async_set_volume_level(self, volume: float) -> None:
        await self._local.async_set_volume(round(volume * 100))

    async def async_volume_up(self) -> None:
        await self._local.async_step_volume(1)

    async def async_volume_down(self) -> None:
        await self._local.async_step_volume(-1)

    async def async_mute_volume(self, mute: bool) -> None:
        await self._local.async_mute(mute)

    # ------------------------------------------------------------------ apps, inputs, keys

    def _apps(self) -> dict[str, str]:
        """name -> application id"""
        coordinator = self._coordinator
        hidden = messages_subentry(coordinator)
        apps = {
            sub.title: app_id
            for sid, sub in coordinator.app_subentries.items()
            if sid != hidden and (app_id := coordinator.app_id(sid))
        }
        if coordinator.stremio.enabled:
            apps.setdefault(STREMIO, SAMSUNG_APP)
        return apps

    def _inputs(self) -> dict[str, str]:
        """name -> id; a name the TV uses twice gets its id added."""
        inputs: dict[str, str] = {}
        for ident, name in getattr(self._local.state, "input_sources", ()):
            inputs[name if name not in inputs else f"{name} ({ident})"] = ident
        return inputs

    @property
    def source_list(self) -> list[str]:
        return [*self._apps(), *self._inputs()]

    @property
    def source(self) -> str | None:
        shown = self._local.app_id
        return next((name for name, app_id in self._apps().items() if app_id == shown), None) or self._local.on_screen

    async def async_select_source(self, source: str) -> None:
        if (app_id := self._apps().get(source)) is not None:
            await self._async_open(app_id)
        elif (ident := self._inputs().get(source)) is not None:
            await self._local.async_command("select_input", ident)
        else:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="unknown_source", translation_placeholders={"source": source}
            )

    async def _async_open(self, app_id: str) -> None:
        if await self._local.async_open(app_id):
            self._coordinator.messages.async_app_opened(app_id)
        else:  # the way that needs Developer Mode
            await self._coordinator.async_launch(app_id)

    async def async_play_media(self, media_type: MediaType | str, media_id: str, **kwargs: Any) -> None:
        """``send_key``: keys of the remote, e.g. KEY_HOME or KEY_DOWN+KEY_ENTER; ``app``: an application id;
        ``send_text``: the text for the field whose keyboard is open on the TV, on YouTube a search;
        ``search``: opens the app of ``extra: {source: Nuvio}`` (without it the one on screen) with the results.

        ``extra: {hold: 1}`` holds the keys for a second.
        """
        if media_type == "send_key":
            keys = [key.strip().upper() for key in re.split(r"[+,]", media_id)]
            hold = (kwargs.get(ATTR_MEDIA_EXTRA) or {}).get("hold", 0)
            if all(KEY_RX.fullmatch(key) for key in keys) and isinstance(hold, int | float) and hold >= 0:
                if keys == ["KEY_ENTER"] and self._search.entered():
                    return
                await self._local.async_send_keys(keys, hold)
                return
        elif media_type == "send_text":
            if not await self._search.async_typed(media_id):
                await self._local.async_send_text(media_id)
            return
        elif media_type == "search":
            source = (kwargs.get(ATTR_MEDIA_EXTRA) or {}).get("source")
            if source is None or isinstance(source, str):
                await self._search.async_search(media_id, source)
                return
        elif media_type == MediaType.APP:
            await self._async_open(media_id)
            return
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unsupported_media")
