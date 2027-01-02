"""Finds a wide picture (16:9) for the film or series an app plays.

The app announces a poster at most. Posters from metahub, which Nuvio and Stremio use, carry the IMDb id, and
the same server has the wide picture. Otherwise the title is looked up in Cinemeta, the public database of
Stremio; it finds many translated titles as well and needs no key.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)
TIMEOUT = aiohttp.ClientTimeout(total=10)
SEARCH = "https://v3-cinemeta.strem.io/catalog/{kind}/top/search={title}.json"
META = "https://v3-cinemeta.strem.io/meta/{kind}/{imdb_id}.json"
BACKDROP = "https://images.metahub.space/background/medium/{imdb_id}/img"
POSTER = "https://images.metahub.space/poster/medium/{imdb_id}/img"
YOUTUBE = "https://i.ytimg.com/vi/{video}/{name}.jpg"
MAX_CACHE = 100
MAX_COMPARED = 5  # films whose length is looked up when the year is not known
LENGTH_TOLERANCE = 8  # minutes; PAL versions are 4 % shorter

_YOUTUBE_RX = re.compile(r"https://i\.ytimg\.com/vi/([\w-]{11})/")
_METAHUB_RX = re.compile(r"^https://[^/]*metahub\.space/.*?/(tt\d{5,10})(?:/|$)")
_IMDB_RX = re.compile(r"tt\d{5,10}")
_EPISODE_RX = re.compile(r"S\d+:E\d+")
_YEAR_RX = re.compile(r"(?:19|20)\d\d")
_LENGTH_RX = re.compile(r"(?:(?P<hours>\d+) ?h)? ?(?:(?P<minutes>\d+) ?m)?")  # "94 min", "1h34min"


@dataclass(frozen=True)
class Artwork:
    """Pictures of one film, series or video."""

    imdb_id: str | None
    backdrop: str | None  # 16:9; rare films have only a poster
    poster: str | None


class ArtworkFinder:
    """Remembers what it found, so that every film is looked up once."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass
        self._cache: dict[tuple[str, str, str | None], Artwork | None] = {}
        self._details: dict[tuple[str, int | None, int | None], str | None] = {}

    async def async_detail(self, kind: str, imdb_id: str | None, season: int | None, episode: int | None) -> str | None:
        """The year of a film or "S1:E2 – Title" of an episode, as Nuvio reports them."""
        number = f"S{season}:E{episode}" if episode is not None else None
        if imdb_id is None or kind not in ("movie", "series"):
            return number
        key = (imdb_id, season, episode)
        if key in self._details:
            return self._details[key]
        try:
            data = await self._async_json(META.format(kind=kind, imdb_id=imdb_id))
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            _LOGGER.debug("No details of %s: %s", imdb_id, err)
            return number
        meta = data.get("meta") if isinstance(data, dict) else None
        detail = _detail(meta if isinstance(meta, dict) else {}, season, episode) or number
        while len(self._details) >= MAX_CACHE:
            self._details.pop(next(iter(self._details)))
        self._details[key] = detail
        return detail

    async def async_youtube(self, poster: str | None) -> Artwork | None:
        """The largest wide picture of a video. The one every video has is 4:3 with black bars, or small."""
        if (match := _YOUTUBE_RX.match(poster or "")) is None:
            return None
        key = ("youtube", match.group(1), None)
        if key in self._cache:
            return self._cache[key]
        session = async_get_clientsession(self._hass)
        found = YOUTUBE.format(video=match.group(1), name="mqdefault")
        try:
            for name in ("maxresdefault", "hq720"):
                url = YOUTUBE.format(video=match.group(1), name=name)
                async with session.head(url, timeout=TIMEOUT) as response:
                    if response.status == 200:
                        found = url
                        break
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.debug("No larger picture of a video: %s", err)
        return self._remember(key, Artwork(None, found, None))

    async def async_find(
        self,
        title: str,
        detail: str | None,
        poster: str | None,
        imdb_id: str | None = None,
        minutes: int | None = None,
    ) -> Artwork | None:
        """``detail`` is the year of a film or "S1:E2 – Title" of an episode. None = not found.

        With ``minutes`` a film without a year has to have about this length.
        """
        kind = "series" if detail and _EPISODE_RX.match(detail) else "movie"
        released = _YEAR_RX.match(detail) if detail and kind == "movie" else None
        year = released.group() if released else None
        if imdb_id is None and (known := _METAHUB_RX.match(poster or "")):
            imdb_id = known.group(1)
        key = (kind, imdb_id, None) if imdb_id else (kind, title, year or (f"{minutes} min" if minutes else None))
        if key in self._cache:
            return self._cache[key]
        try:
            imdb_id = imdb_id or await self._async_search(kind, title, year, minutes)
            artwork = await self._async_pictures(imdb_id) if imdb_id else None
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            _LOGGER.debug("No picture for %s: %s", title, err)
            return None  # not remembered: tried again when the film is played next time
        return self._remember(key, artwork)

    def _remember(self, key: tuple[str, str, str | None], artwork: Artwork | None) -> Artwork | None:
        if len(self._cache) >= MAX_CACHE:
            self._cache.pop(next(iter(self._cache)))
        self._cache[key] = artwork
        return artwork

    async def _async_search(self, kind: str, title: str, year: str | None, minutes: int | None) -> str | None:
        data = await self._async_json(SEARCH.format(kind=kind, title=quote(title, safe="")))
        metas = data.get("metas") if isinstance(data, dict) else None
        metas = metas if isinstance(metas, list) else []
        if kind == "series" or minutes is None:
            return _pick(metas, title, year)
        return (year and _pick(metas, title, year)) or await self._async_by_length(metas, title, minutes)

    async def _async_by_length(self, metas: list[Any], title: str, minutes: int) -> str | None:
        """Films of the same name differ in length. Without a match nothing: a wrong film is worse than none."""
        films = [m for m in metas if isinstance(m, dict) and _IMDB_RX.fullmatch(str(m.get("id")))]
        films.sort(key=lambda m: _other_title(m, title))
        films = films[:MAX_COMPARED]
        lengths = await asyncio.gather(*(self._async_length(m["id"]) for m in films))
        ranked = [
            (_other_title(film, title), away, index, film["id"])
            for index, (film, length) in enumerate(zip(films, lengths, strict=True))
            if length is not None and (away := abs(length - minutes)) <= LENGTH_TOLERANCE
        ]
        return min(ranked)[3] if ranked else None

    async def _async_length(self, imdb_id: str) -> int | None:
        try:
            data = await self._async_json(META.format(kind="movie", imdb_id=imdb_id))
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            _LOGGER.debug("No length of %s: %s", imdb_id, err)
            return None
        meta = data.get("meta") if isinstance(data, dict) else None
        length = _LENGTH_RX.match(str(meta.get("runtime") or "")) if isinstance(meta, dict) else None
        return int(length["hours"] or 0) * 60 + int(length["minutes"] or 0) or None if length else None

    async def _async_json(self, url: str) -> Any:
        async with async_get_clientsession(self._hass).get(url, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            return await resp.json(content_type=None)

    async def _async_pictures(self, imdb_id: str) -> Artwork:
        backdrop = BACKDROP.format(imdb_id=imdb_id)
        async with async_get_clientsession(self._hass).get(backdrop, timeout=TIMEOUT) as resp:
            if resp.status >= 500:
                resp.raise_for_status()
            found = resp.status == 200
        return Artwork(imdb_id, backdrop if found else None, POSTER.format(imdb_id=imdb_id))


def _detail(meta: dict[str, Any], season: int | None, episode: int | None) -> str | None:
    if episode is None:
        released = _YEAR_RX.match(str(meta.get("releaseInfo") or meta.get("year") or ""))
        return released.group() if released else None
    videos = meta.get("videos")
    for video in videos if isinstance(videos, list) else []:
        if (
            isinstance(video, dict)
            and video.get("season") == season
            and episode
            in (
                video.get("episode"),
                video.get("number"),
            )
        ):
            name = str(video.get("name") or video.get("title") or "").strip()[:150]
            return f"S{season}:E{episode}" + (f" – {name}" if name else "")
    return None


def _other_title(meta: dict[str, Any], title: str) -> bool:
    return str(meta.get("name") or "").casefold() != title.casefold()


def _pick(metas: list[Any], title: str, year: str | None) -> str | None:
    """The best match: the year decides (it may differ by one between countries), then the same title.

    Otherwise the first one is taken: the search sorts by relevance and the title may be a translation.
    """
    ranked = []
    for index, meta in enumerate(metas[:20]):
        if not isinstance(meta, dict) or not _IMDB_RX.fullmatch(str(meta.get("id"))):
            continue
        away = 0
        if year:
            released = _YEAR_RX.match(str(meta.get("releaseInfo") or ""))
            if not released or (away := abs(int(released.group()) - int(year))) > 1:
                continue
        ranked.append((away, _other_title(meta, title), index, meta["id"]))
    return min(ranked)[3] if ranked else None
