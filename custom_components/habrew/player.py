"""Another media player, for example a projector: a wide picture (16:9) of what it plays.

HA-Brew does not manage its apps. It only reads the media player of another integration. Some apps, for example
Nuvio for Android TV, announce a tall poster; the wide picture is then looked up by the title and by the year from
the name of the file, or by the length. A picture that is not tall is passed on as it is.
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass

from homeassistant.components.image import Image, ImageEntity
from homeassistant.components.media_player import DATA_COMPONENT, MediaPlayerState
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, EventStateChangedData, HomeAssistant, State, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import async_track_entity_registry_updated_event, async_track_state_change_event
from homeassistant.util import dt as dt_util
from PIL import Image as Picture
from PIL import UnidentifiedImageError

from .artwork import Artwork, ArtworkFinder
from .const import CONF_SOURCE_ENTITY, DOMAIN

_LOGGER = logging.getLogger(__name__)
SHOWN = {MediaPlayerState.PLAYING, MediaPlayerState.PAUSED, MediaPlayerState.BUFFERING}
TALL = 1.1  # height to width; posters have 1.5, covers of music albums 1

_NUVIO_EPISODE_RX = re.compile(r"S\d+:E\d+")
_FILE_EPISODE_RX = re.compile(r"(?<![a-z0-9])(?:s(\d{1,2})[ ._-]?e(\d{1,3})|(\d{1,2})x(\d{2,3}))(?!\d)", re.IGNORECASE)
_YEAR_RX = re.compile(r"(?<!\d)(?:19|20)\d\d(?![\dxp])")


def source_entity(hass: HomeAssistant, entry: ConfigEntry) -> str:
    """The media player; it is stored by its registry id, so it may be renamed."""
    stored: str = entry.data[CONF_SOURCE_ENTITY]
    return er.async_resolve_entity_id(er.async_get(hass), stored) or stored


@dataclass(frozen=True)
class Playing:
    """What the media player says about the film."""

    picture: str | None
    title: str
    detail: str | None  # the year or "S1:E2", as ArtworkFinder wants it
    minutes: int | None

    @classmethod
    def of(cls, state: State) -> Playing:
        attrs = state.attributes
        title = str(attrs.get("media_series_title") or attrs.get("media_title") or "").strip()
        length = attrs.get("media_duration")
        return cls(
            picture=attrs.get("entity_picture"),
            title=title,
            detail=_detail(title, str(attrs.get("media_artist") or ""), str(attrs.get("media_content_id") or "")),
            minutes=round(length / 60) if isinstance(length, (int, float)) and length >= 60 else None,
        )


def _detail(title: str, subtitle: str, file: str) -> str | None:
    if _NUVIO_EPISODE_RX.match(subtitle) or _YEAR_RX.fullmatch(subtitle):
        return subtitle
    if number := _FILE_EPISODE_RX.search(file):
        season, episode = (int(part) for part in number.groups() if part)
        return f"S{season}:E{episode}"
    # a year in the title ("Blade Runner 2049") is not the year of the film
    in_title = set(_YEAR_RX.findall(title))
    return next((year for year in _YEAR_RX.findall(file) if year not in in_title), None)


def _inspect(content: bytes) -> tuple[bool, str | None]:
    """Is the picture tall, and its type (executor)."""
    try:
        with Picture.open(io.BytesIO(content)) as picture:
            return picture.height > picture.width * TALL, picture.get_format_mimetype()
    except (UnidentifiedImageError, OSError, ValueError, Picture.DecompressionBombError) as err:
        _LOGGER.debug("Unknown picture: %s", err)
        return False, None


class PlayerImage(ImageEntity):
    """The picture of the film; unknown while nothing plays."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = "player_picture"
    _attr_image_url = None

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass)
        self._entry = entry
        self._source = source_entity(hass, entry)
        self._finder = ArtworkFinder(hass)
        self._playing: Playing | None = None  # what the picture belongs to or is being looked up for
        self._original: tuple[str, Image, bool] | None = None  # address, picture, is it tall
        self._found: Image | str | None = None  # the picture itself or an address
        self._artwork: Artwork | None = None
        self._task = None
        self._attr_unique_id = f"{entry.entry_id}_picture"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, entry_type=DeviceEntryType.SERVICE
        )

    @property
    def extra_state_attributes(self) -> dict[str, str | None]:
        shown = self._attr_image_last_updated is not None
        return {
            "title": self._playing.title if shown and self._playing else None,
            "imdb_id": self._artwork.imdb_id if shown and self._artwork else None,
        }

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_track_state_change_event(self.hass, self._source, self._async_changed))
        self.async_on_remove(
            async_track_entity_registry_updated_event(self.hass, self._source, self._async_registry_changed)
        )
        self.async_on_remove(self._async_cancel)
        self._async_look()

    @callback
    def _async_registry_changed(self, event: Event[er.EventEntityRegistryUpdatedData]) -> None:
        if event.data["action"] == "update" and "entity_id" in event.data["changes"]:
            self.hass.config_entries.async_schedule_reload(self._entry.entry_id)

    @callback
    def _async_cancel(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None

    @callback
    def _async_changed(self, event: Event[EventStateChangedData]) -> None:
        self._async_look()

    @callback
    def _async_look(self) -> None:
        state = self.hass.states.get(self._source)
        if state is None or state.state not in SHOWN:
            self._async_show(None)
            return
        playing = Playing.of(state)
        if playing == self._playing:
            if self._task is None or self._task.done():
                self._async_show(self._found)  # it went on after a stop
            return
        self._playing = playing
        self._async_cancel()
        if playing.picture is None:
            self._found = self._artwork = None
            self._async_show(None)
            return
        self._task = self._entry.async_create_background_task(self.hass, self._async_find(playing), f"{DOMAIN} picture")

    async def _async_find(self, playing: Playing) -> None:
        """Until it is known, the previous picture stays: a poster for a second would only flicker."""
        original = await self._async_original(playing.picture or "")
        artwork = None
        if original is not None and original[1] and playing.title:
            artwork = await self._finder.async_find(
                playing.title, playing.detail, playing.picture, None, playing.minutes
            )
        self._artwork = artwork
        self._found = (artwork and artwork.backdrop) or (original[0] if original else None)
        if original is None:
            self._playing = None  # not downloaded: tried again with the next change
        state = self.hass.states.get(self._source)
        self._async_show(self._found if state and state.state in SHOWN else None)

    async def _async_original(self, address: str) -> tuple[Image, bool] | None:
        """The picture of the media player and whether it is tall."""
        if self._original is not None and self._original[0] == address:
            return self._original[1:]
        component = self.hass.data.get(DATA_COMPONENT)
        entity = component.get_entity(self._source) if component else None
        if entity is None:
            return None
        content, content_type = await entity.async_get_media_image()
        if not content:
            _LOGGER.debug("%s gave no picture", self._source)
            return None
        tall, found_type = await self.hass.async_add_executor_job(_inspect, content)
        image = Image(content_type=found_type or content_type or "image/jpeg", content=content)
        self._original = (address, image, tall)
        return image, tall

    @callback
    def _async_show(self, found: Image | str | None) -> None:
        url = found if isinstance(found, str) else None
        image = found if isinstance(found, Image) else None
        shown = self._attr_image_last_updated is not None
        if shown == (found is not None) and url == self._attr_image_url and (url or image is self._cached_image):
            return
        self._attr_image_url = url
        self._cached_image = image
        if image is not None:
            self._attr_content_type = image.content_type
        self._attr_image_last_updated = dt_util.utcnow() if found is not None else None
        self.async_write_ha_state()
