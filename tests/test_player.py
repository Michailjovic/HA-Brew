"""Another media player (projector): the wide picture of what it plays."""

from __future__ import annotations

import io
import re
from http import HTTPStatus

import pytest
from homeassistant.components.media_player import MediaPlayerEntity, MediaPlayerState
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant, State
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockPlatform, mock_platform
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.habrew.artwork import BACKDROP, META, SEARCH, ArtworkFinder
from custom_components.habrew.const import DOMAIN
from custom_components.habrew.diagnostics import async_get_config_entry_diagnostics
from custom_components.habrew.player import Playing

SOURCE = "media_player.projector_cast"
PICTURE = "image.projector_picture"
FILE = "Resident Evil (2026) 4K WEBRip DV HDR10  DDP5.1 CZ DABING.mkv"


def jpeg(width: int, height: int) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (width, height)).save(out, "JPEG")
    return out.getvalue()


POSTER, WIDE = jpeg(200, 300), jpeg(320, 180)


class Projector(MediaPlayerEntity):
    """Google Cast as it reports a projector."""

    _attr_should_poll = False
    _attr_unique_id = "projector"
    _attr_name = "Projector (Cast)"
    _attr_media_image_remotely_accessible = True
    content: bytes | None = POSTER
    downloads = 0

    async def async_get_media_image(self):
        self.downloads += 1
        return self.content, "image/jpeg"

    def play(self, title, picture, content, *, file="", length=None, state=MediaPlayerState.PLAYING) -> None:
        self._attr_state = state
        self._attr_media_title = title
        self._attr_media_image_url = picture
        self._attr_media_content_id = file
        self._attr_media_duration = length
        self.content = content
        self.async_write_ha_state()

    def become(self, state) -> None:
        self._attr_state = state
        self.async_write_ha_state()


@pytest.fixture
async def projector(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> Projector:
    entity = Projector()

    async def setup(hass, config, async_add_entities, discovery_info=None):
        async_add_entities([entity])

    mock_platform(hass, "cast_test.media_player", MockPlatform(async_setup_platform=setup))
    assert await async_setup_component(hass, "media_player", {"media_player": {"platform": "cast_test"}})
    await hass.async_block_till_done()
    er.async_get(hass).async_update_entity("media_player.projector_cast", new_entity_id=SOURCE)
    return entity


@pytest.fixture
async def entry(hass: HomeAssistant, projector: Projector) -> MockConfigEntry:
    source = er.async_get(hass).async_get(SOURCE).id
    entry = MockConfigEntry(domain=DOMAIN, title="Projector", data={"platform": "player", "source_entity": source})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def test_add(hass: HomeAssistant, projector: Projector) -> None:
    for expected in (FlowResultType.CREATE_ENTRY, FlowResultType.ABORT):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        assert result["type"] is FlowResultType.MENU
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "player"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"source_entity": SOURCE})
        assert result["type"] is expected
    assert result["reason"] == "player_configured"
    await hass.async_block_till_done(wait_background_tasks=True)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert entry.title == "Projector (Cast)" and entry.state is ConfigEntryState.LOADED
    assert not entry.supports_options and entry.supported_subentry_types == {}


async def test_poster_becomes_wide(
    hass: HomeAssistant, projector: Projector, entry, aioclient_mock: AiohttpClientMocker, hass_client
) -> None:
    async def settle() -> State:
        await hass.async_block_till_done(wait_background_tasks=True)
        return hass.states.get(PICTURE)

    assert hass.states.get(PICTURE).state == "unknown"
    films = [
        {"id": "tt0120804", "name": "Resident Evil", "releaseInfo": "2002"},
        {"id": "tt35538033", "name": "Resident Evil", "releaseInfo": "2026"},
    ]
    aioclient_mock.get(SEARCH.format(kind="movie", title="Resident%20Evil"), json={"metas": films})
    aioclient_mock.get(BACKDROP.format(imdb_id="tt35538033"))
    projector.play("Resident Evil", "https://image.tmdb.org/t/p/w500/a.jpg", POSTER, file=FILE, length=5630)
    state = await settle()
    shown = state.state
    assert shown != "unknown" and state.attributes["imdb_id"] == "tt35538033"
    assert state.attributes["title"] == "Resident Evil"
    entity = hass.data["entity_components"]["image"].get_entity(PICTURE)
    assert entity.image_url == BACKDROP.format(imdb_id="tt35538033")

    # the position and a pause change nothing
    calls = aioclient_mock.call_count
    projector._attr_media_position = 60
    projector.become(MediaPlayerState.PAUSED)
    assert (await settle()).state == shown
    # it ends and goes on: the same picture without asking again
    projector.become(MediaPlayerState.IDLE)
    assert (await settle()).state == "unknown"
    projector.become(MediaPlayerState.PLAYING)
    assert (await settle()).state != "unknown" and entity.image_url
    assert aioclient_mock.call_count == calls and projector.downloads == 1

    # YouTube: its own wide picture
    projector.play("A video", "https://i.ytimg.com/vi/x/hqdefault.jpg", WIDE, length=600)
    state = await settle()
    assert state.attributes["imdb_id"] is None and aioclient_mock.call_count == calls
    client = await hass_client()
    response = await client.get(state.attributes["entity_picture"])
    assert response.status == HTTPStatus.OK and await response.read() == WIDE

    # nothing found: at least the poster
    aioclient_mock.get(re.compile("^https://v3-cinemeta"), json={"metas": []})
    projector.play("Home video", "https://x/poster.jpg", POSTER, length=600)
    response = await client.get((await settle()).attributes["entity_picture"])
    assert await response.read() == POSTER

    # a failed download is tried again with the next change
    projector.play("Other", "https://x/other.jpg", None, length=600)
    assert (await settle()).state == "unknown"
    projector.content = WIDE
    projector.become(MediaPlayerState.PAUSED)
    assert (await settle()).state != "unknown"

    # turned off
    projector.become(MediaPlayerState.OFF)
    assert (await settle()).state == "unknown"


async def test_last_film_wins(
    hass: HomeAssistant, projector: Projector, entry, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(re.compile("^https://v3-cinemeta"), json={"metas": []})
    projector.play("First", "https://x/1.jpg", POSTER, file="First 2001.mkv")
    projector.play("Second", "https://x/2.jpg", WIDE)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(PICTURE).attributes["title"] == "Second"


async def test_rename_and_removal(
    hass: HomeAssistant, projector: Projector, entry, hass_ws_client, aioclient_mock: AiohttpClientMocker
) -> None:
    er.async_get(hass).async_update_entity(SOURCE, new_entity_id="media_player.beamer")
    await hass.async_block_till_done(wait_background_tasks=True)
    projector.play("A video", "https://i.ytimg.com/vi/x/hqdefault.jpg", WIDE, length=600)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get(PICTURE).state != "unknown"

    # it is not a TV: the panel does not list it and cannot install anything on it
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "habrew/overview"})
    assert (await ws.receive_json())["result"]["tvs"] == []
    assert (await async_get_config_entry_diagnostics(hass, entry))["entry"]["data"]["platform"] == "player"

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(PICTURE) is None


@pytest.mark.parametrize(
    ("title", "artist", "file", "detail"),
    [
        ("Resident Evil", None, FILE, "2026"),
        ("Demolition Man", "1993", "", "1993"),
        ("Demolition Man", None, "Demolition.Man.1993.1920x1080.x264.mkv", "1993"),
        ("Blade Runner 2049", None, "Blade.Runner.2049.2017.2160p.mkv", "2017"),
        ("2012", None, "2012.1080p.mkv", None),
        ("Show", "S1:E2 – Pilot", "", "S1:E2 – Pilot"),
        ("Show", None, "Show.S01E02.2024.1080p.mkv", "S1:E2"),
        ("Show", None, "Show 3x07.mkv", "S3:E7"),
        ("Film", None, "", None),
    ],
)
def test_detail(title: str, artist: str | None, file: str, detail: str | None) -> None:
    attrs = {"media_title": title, "media_artist": artist, "media_content_id": file, "media_duration": -0.001}
    playing = Playing.of(State(SOURCE, "playing", attrs))
    assert playing.detail == detail and playing.minutes is None


async def test_film_by_length(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    films = [
        {"id": "tt0000001", "name": "Resident Evil: Extinction", "releaseInfo": "2007"},
        {"id": "tt0120804", "name": "Resident Evil", "releaseInfo": "2002"},
        {"id": "tt35538033", "name": "Resident Evil", "releaseInfo": "2026"},
        {"id": "tt0000002", "name": "Resident Evil", "releaseInfo": "1990"},
    ]
    aioclient_mock.get(SEARCH.format(kind="movie", title="Resident%20Evil"), json={"metas": films})
    for imdb_id, runtime in (("tt0000001", "94 min"), ("tt0120804", "1h40min"), ("tt35538033", "94 min")):
        aioclient_mock.get(META.format(kind="movie", imdb_id=imdb_id), json={"meta": {"runtime": runtime}})
        aioclient_mock.get(BACKDROP.format(imdb_id=imdb_id))
    aioclient_mock.get(META.format(kind="movie", imdb_id="tt0000002"), status=500)
    finder = ArtworkFinder(hass)

    async def find(detail: str | None, minutes: int | None) -> str | None:
        found = await finder.async_find("Resident Evil", detail, None, None, minutes)
        return found and found.imdb_id

    assert await find(None, 94) == "tt35538033"
    assert await find(None, 101) == "tt0120804"
    assert await find("1975", 94) == "tt35538033"  # a wrong year in the name of the file
    assert await find("2002", 94) == "tt0120804"  # the year decides
    assert await find(None, 30) is None  # rather nothing than another film
