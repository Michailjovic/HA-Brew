"""Stremio: signing in, which film plays on which TV, the entities."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from types import MappingProxyType, SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker, AiohttpClientMockResponse

from custom_components.habrew.artwork import BACKDROP, META
from custom_components.habrew.const import DOMAIN
from custom_components.habrew.drivers.tizen.rest import AppStatus
from custom_components.habrew.stremio import (
    API,
    LINK,
    StremioError,
    StremioWatch,
    async_setup_account,
    get_account,
    parse_item,
)

FILM, SERIES, OTHER = "tt0106697", "tt0903747", "tt0111161"
NAMES = {FILM: ("movie", "Demolition Man"), SERIES: ("series", "Breaking Bad"), OTHER: ("movie", "Shawshank")}


class FakeStremio:
    """Stremio's servers with one account."""

    def __init__(self, mock: AiohttpClientMocker) -> None:
        self.written: dict[str, datetime] = {}
        self.videos: dict[str, str] = {}
        self.places: dict[str, int] = {}
        self.confirmed = self.signed_out = False
        self.asked: list[str] = []
        mock.get(f"{LINK}create", json={"result": {"success": True, "code": "AB12", "link": "https://l.example/AB12"}})
        mock.get(f"{LINK}read", side_effect=self._read)
        mock.post(re.compile(f"^{API}"), side_effect=self._api)
        mock.get(META.format(kind="movie", imdb_id=FILM), json={"meta": {"releaseInfo": "1993"}})
        mock.get(META.format(kind="movie", imdb_id=OTHER), json={"meta": {"releaseInfo": "1994"}})
        videos = [{"season": 1, "number": 2, "name": "Cat's in the Bag..."}, {"season": 1, "episode": 3, "name": ""}]
        mock.get(META.format(kind="series", imdb_id=SERIES), json={"meta": {"videos": videos}})
        for item_id in NAMES:
            mock.get(BACKDROP.format(imdb_id=item_id))

    def write(self, item_id: str, video: str | None = None, place: int = 0) -> None:
        self.places[item_id] = place
        self.written[item_id] = dt_util.utcnow()
        self.videos[item_id] = video or item_id

    async def _read(self, method, url, data):
        result = (
            {"result": {"authKey": "secret"}}
            if self.confirmed
            else {"error": {"code": 101, "message": "Invalid token"}}
        )
        return AiohttpClientMockResponse(method, url, json=result)

    async def _api(self, method, url, data):
        self.asked.append(url.name)
        if self.signed_out or data["authKey"] != "secret":
            result = {"error": {"code": 1, "message": "Session does not exist"}}
        elif url.name == "datastoreMeta":
            result = {"result": [[i, at.timestamp() * 1000] for i, at in self.written.items()] + ["bad", [1]]}
        elif url.name == "datastoreGet":
            result = {"result": [self.item(i) for i in data["ids"]]}
        else:
            result = {"result": {"success": True}}
        return AiohttpClientMockResponse(method, url, json=result)

    def item(self, item_id: str) -> dict:
        kind, name = NAMES[item_id]
        poster = f"https://images.metahub.space/poster/small/{item_id}/img"
        state = {
            "video_id": self.videos.get(item_id),
            "timeOffset": self.places.get(item_id, 0) * 1000,
            "duration": 7_323_000,
        }
        return {"_id": item_id, "type": kind, "name": name, "poster": poster, "state": state}


@pytest.fixture
def server(aioclient_mock: AiohttpClientMocker) -> FakeStremio:
    return FakeStremio(aioclient_mock)


@pytest.fixture
async def account(hass: HomeAssistant, server: FakeStremio):
    await async_setup_account(hass)
    account = get_account(hass)
    assert not account.connected
    assert await account.async_create_link() == {"code": "AB12", "link": "https://l.example/AB12"}
    assert not await account.async_read_link("AB12")
    server.confirmed = True
    assert await account.async_read_link("AB12") and account.connected
    return account


class Tv:
    """A watch whose TV says what the test wants."""

    def __init__(self, hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
        self.watch = StremioWatch(hass, SimpleNamespace(is_webos=False))
        self.watch.account.watches.append(self.watch)
        self.freezer = freezer
        self.seen: str | None = "off"
        self.watch._async_look = AsyncMock(side_effect=lambda: self.seen)

    @property
    def shows(self) -> tuple[str | None, str | None, str | None]:
        app = self.watch.app
        return app.state, app.title, app.detail


async def run(seconds: int, *tvs: Tv) -> None:
    for _ in range(0, seconds, 4):
        tvs[0].freezer.tick(4)
        for tv in tvs:
            await tv.watch._async_tick()


async def test_film(hass: HomeAssistant, account, server: FakeStremio, freezer: FrozenDateTimeFactory) -> None:
    tv = Tv(hass, freezer)
    server.write(OTHER)
    await run(8, tv)
    assert tv.shows == ("off", None, None)
    tv.seen = "idle"
    await run(60, tv)
    assert tv.shows == ("idle", None, None) and server.asked == []  # the account is not asked in the menu

    server.write(FILM)
    tv.seen = "playing"
    await run(4, tv)
    assert tv.shows == ("playing", "Demolition Man", "1993")
    assert tv.watch.app.artwork.backdrop == BACKDROP.format(imdb_id=FILM)
    asked = len(server.asked)
    await run(60, tv)
    assert len(server.asked) - asked <= 3
    tv.seen = "paused"
    await run(400, tv)
    assert tv.shows == ("paused", "Demolition Man", "1993")
    tv.seen = "idle"  # seeking, loading
    await run(8, tv)
    assert tv.shows[0] == "paused"
    tv.seen = "playing"
    await run(4, tv)
    tv.seen = None  # no answer
    await run(40, tv)
    assert tv.shows == ("playing", "Demolition Man", "1993")
    await run(40, tv)
    assert tv.shows == ("off", None, None)

    # back in the menu, then a series; what was written before does not count
    tv.seen = "idle"
    await run(40, tv)
    server.write(FILM)  # leaving the film
    await run(40, tv)
    tv.seen = "playing"
    await run(40, tv)
    assert tv.shows == ("playing", None, None)
    server.write(SERIES, f"{SERIES}:1:2")
    await run(20, tv)
    assert tv.shows == ("playing", "Breaking Bad", "S1:E2 – Cat's in the Bag...")
    server.write(SERIES, f"{SERIES}:1:3")
    await run(40, tv)
    assert tv.shows == ("playing", "Breaking Bad", "S1:E3")
    # something else is written, for example by a phone: the TV keeps its film
    server.write(OTHER)
    await run(170, tv)
    assert tv.shows[1] == "Breaking Bad"
    server.write(SERIES, f"{SERIES}:1:3")
    server.write(OTHER)
    await run(170, tv)
    assert tv.shows[1] == "Breaking Bad"
    # another film after a short look at the menu
    tv.seen = "idle"
    await run(8, tv)
    assert tv.shows[:2] == ("playing", "Breaking Bad")
    await run(4, tv)
    assert tv.shows == ("idle", None, None)
    server.write(SERIES, f"{SERIES}:1:3")  # left
    await run(4, tv)
    tv.seen = "playing"
    await run(20, tv)
    assert tv.shows[1] == "Breaking Bad"  # it may have been loading only
    server.write(FILM)
    await run(40, tv)
    assert tv.shows[:2] == ("playing", "Demolition Man")
    # another film without a gap: noticed because the old one is not written any more
    for _ in range(3):
        server.write(OTHER)
        await run(180, tv)
    assert tv.shows[1] == "Shawshank"


async def test_two_tvs(hass: HomeAssistant, account, server: FakeStremio, freezer: FrozenDateTimeFactory) -> None:
    one, two = Tv(hass, freezer), Tv(hass, freezer)
    await run(4, one, two)
    one.seen = "playing"
    await run(8, one, two)
    assert one.shows == ("playing", None, None)
    freezer.tick(60)
    two.seen = "playing"
    await run(4, one, two)
    server.write(FILM)  # just after the second TV started: it is not the film of the first one
    await run(20, one, two)
    assert (one.shows[1], two.shows[1]) == (None, "Demolition Man")
    server.write(SERIES, f"{SERIES}:1:2")
    await run(20, one, two)
    assert (one.shows[1], two.shows[1]) == ("Breaking Bad", "Demolition Man")
    for _ in range(5):  # both are written again and again
        server.write(FILM)
        await run(88, two, one)
        server.write(SERIES, f"{SERIES}:1:2")
        await run(88, two, one)
        assert (one.shows[1], two.shows[1]) == ("Breaking Bad", "Demolition Man")
    # the first TV changes the film, the second one keeps its own
    one.seen = "idle"
    server.write(SERIES, f"{SERIES}:1:2")
    await run(40, two, one)
    one.seen = "playing"
    await run(4, two, one)
    server.write(OTHER)
    await run(40, two, one)
    assert (one.shows[1], two.shows[1]) == ("Shawshank", "Demolition Man")


async def test_other_tv_stops(
    hass: HomeAssistant, account, server: FakeStremio, freezer: FrozenDateTimeFactory
) -> None:
    """What happened on two real TVs: a film is left in the bedroom while the living room plays."""
    living, bedroom = Tv(hass, freezer), Tv(hass, freezer)
    await run(4, living, bedroom)
    server.write(FILM)
    living.seen = "playing"
    await run(200, living, bedroom)
    server.write(FILM)
    await run(60, living, bedroom)
    bedroom.seen = "open"
    await run(4, living, bedroom)
    server.write(OTHER)
    bedroom.seen = "playing"
    await run(8, living, bedroom)
    assert (living.shows[1], bedroom.shows[1]) == ("Demolition Man", "Shawshank")
    server.write(OTHER)
    bedroom.seen = "off"
    for _ in range(3):
        await run(120, living, bedroom)
        assert (living.shows[1], bedroom.shows[0]) == ("Demolition Man", "off")
        server.write(FILM)
    # and a film that starts right after one was left elsewhere does not take it
    living.seen = "off"
    await run(4, living, bedroom)
    bedroom.seen = "playing"
    await run(20, living, bedroom)
    assert bedroom.shows == ("playing", None, None)
    server.write(SERIES, f"{SERIES}:1:2")
    await run(20, living, bedroom)
    assert bedroom.shows[1] == "Breaking Bad"


async def test_after_restart_and_unknown_player(
    hass: HomeAssistant, account, server: FakeStremio, freezer: FrozenDateTimeFactory
) -> None:
    server.write(FILM)
    freezer.tick(120)
    tv = Tv(hass, freezer)
    tv.seen = "playing"
    await run(4, tv)
    assert tv.shows == ("playing", "Demolition Man", "1993")

    # a TV that says only that Stremio is on screen: the account decides
    tv = Tv(hass, freezer)
    get_account(hass).watches[:] = [tv.watch]
    tv.seen = "open"
    await run(40, tv)
    assert tv.shows == ("idle", None, None)
    server.write(FILM)
    await run(20, tv)
    assert tv.shows == ("playing", "Demolition Man", "1993")
    await run(300, tv)
    assert tv.shows == ("idle", None, None)


async def test_position(hass: HomeAssistant, account, server: FakeStremio, freezer: FrozenDateTimeFactory) -> None:
    tv = Tv(hass, freezer)

    def place() -> float:
        return tv.watch.app.place(dt_util.utcnow())

    await run(4, tv)
    server.write(FILM, place=600)
    tv.seen = "playing"
    await run(8, tv)
    assert tv.watch.app.duration == 7323 and 607 <= place() <= 609
    await run(100, tv)
    assert 707 <= place() <= 709  # nothing was written meanwhile
    server.write(FILM, place=708)
    anchor = tv.watch.app.position_at
    await run(40, tv)
    assert tv.watch.app.position_at == anchor and 747 <= place() <= 749  # still right, no new state
    freezer.tick(2)
    server.write(FILM, place=750)  # paused, Stremio writes it at once
    tv.seen = "paused"
    await run(200, tv)
    assert place() == 750
    tv.seen = "playing"  # the end of the pause is not written
    await run(40, tv)
    assert 785 <= place() <= 791
    server.write(FILM, place=3000)  # somebody jumped with the remote
    await run(40, tv)
    assert 3038 <= place() <= 3041
    tv.seen = "off"
    await run(4, tv)
    assert place() is None


async def test_signed_out(
    hass: HomeAssistant, hass_storage, account, server: FakeStremio, freezer: FrozenDateTimeFactory
) -> None:
    assert hass_storage["habrew.stremio"]["data"] == {"auth_key": "secret"}
    tv = Tv(hass, freezer)
    server.signed_out = True
    await run(4, tv)
    tv.seen = "playing"
    await run(8, tv)
    assert tv.shows == ("playing", None, None)
    assert not account.connected and "habrew.stremio" not in hass_storage
    assert ir.async_get(hass).async_get_issue(DOMAIN, "stremio_signed_out") is not None
    server.signed_out = False
    assert await account.async_read_link("AB12")
    assert ir.async_get(hass).async_get_issue(DOMAIN, "stremio_signed_out") is None


async def test_errors(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    await async_setup_account(hass)
    account = get_account(hass)
    for answer in ({"text": "<html>"}, {"exc": TimeoutError()}, {"json": []}, {"json": {"result": {"code": "x"}}}):
        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{LINK}create", **answer)
        with pytest.raises(StremioError):
            await account.async_create_link()
    assert parse_item({"_id": "x"}) is None and parse_item("x") is None
    item = parse_item({"_id": "kitsu:12", "type": "series", "name": "A", "state": {"video_id": "kitsu:12:7"}})
    assert (item.season, item.episode, item.imdb_id, item.poster) == (1, 7, None, None)


async def test_samsung_look(hass: HomeAssistant, account) -> None:
    own = {"n": "NuvioTV001.NuvioTV", "h": "HavenHome1.Haven"}
    status = AsyncMock(return_value=AppStatus("x", True, False))
    messages = SimpleNamespace(
        async_health=AsyncMock(), async_tell_front=AsyncMock(), rest=SimpleNamespace(app_status=status)
    )
    coordinator = SimpleNamespace(
        is_webos=False,
        active_apps=SimpleNamespace(data=SimpleNamespace(reachable=True)),
        playback=SimpleNamespace(on_screen=lambda: None),
        messages=messages,
        app_subentries=own,
        app_id=own.get,
    )
    watch = StremioWatch(hass, coordinator)

    async def look(front: str | None, state: str | None) -> str | None:
        messages.async_health.return_value = {"power_on": {"on_screen": front, "playback": {"state": state}}}
        return await watch._async_look()

    assert await look("IkWsFHtOY9.Stremio", "playing") == "playing"
    assert await look("IkWsFHtOY9.Stremio", "none") == "idle"
    assert await look("IkWsFHtOY9.Stremio", None) == "open"  # no known decoder
    assert not messages.async_tell_front.called
    assert await look("HavenHome1.Haven", "playing") == "playing"  # opened again from the background
    messages.async_tell_front.assert_awaited_once_with("IkWsFHtOY9.Stremio")
    assert await look("HavenHome1.Haven", "none") == "off"
    assert await look(None, "none") == "idle"
    assert await look("YouTube", "playing") == "off"
    status.return_value = AppStatus("x", False, False)
    assert await look("HavenHome1.Haven", "playing") == "off"
    coordinator.playback.on_screen = lambda: "n"
    assert await look("IkWsFHtOY9.Stremio", "playing") == "off"
    coordinator.playback.on_screen = lambda: None
    messages.async_health.return_value = None
    assert await watch._async_look() is None
    coordinator.active_apps.data.reachable = False
    assert await watch._async_look() == "off"


async def test_lg_end_to_end(
    hass: HomeAssistant, server: FakeStremio, hass_ws_client, freezer: FrozenDateTimeFactory
) -> None:
    from .mock_webos import PASSPHRASE, SERIAL, make_key_pem

    webostv = MockConfigEntry(domain="webostv", data={"host": "192.168.1.53"})
    webostv.add_to_hass(hass)
    player = er.async_get(hass).async_get_or_create("media_player", "webostv", "x", config_entry=webostv).entity_id
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="LG",
        unique_id=SERIAL,
        data={
            "host": "192.168.1.53",
            "platform": "webos",
            "ssh_key": make_key_pem(),
            "passphrase": PASSPHRASE,
            "serial": SERIAL,
        },
        subentries_data=[
            ConfigSubentryData(
                subentry_id="a", subentry_type="other", title="x", unique_id="x", data=MappingProxyType({})
            )
        ],
    )
    entry.add_to_hass(hass)
    state, picture = "sensor.lg_stremio_playback", "image.lg_stremio_picture"
    with (
        patch("custom_components.habrew.coordinator.WebosDevice.get_info", side_effect=OSError),
        patch("custom_components.habrew.coordinator.WebosDevice.list_apps", side_effect=OSError, create=True),
    ):
        assert await async_setup_component(hass, DOMAIN, {})
        await hass.async_block_till_done()
        assert hass.states.get(state) is None
        ws = await hass_ws_client(hass)

        async def ask(command: str, **data) -> dict:
            await ws.send_json_auto_id({"type": f"habrew/{command}", **data})
            answer = await ws.receive_json()
            await hass.async_block_till_done()
            return answer["result"]

        overview = await ask("overview")
        assert overview["stremio"] == {"connected": False} and overview["tvs"][0]["stremio_missing"] is None
        assert (await ask("stremio/link"))["code"] == "AB12"
        assert await ask("stremio/read", code="AB12") == {"connected": False}
        server.confirmed = True
        assert await ask("stremio/read", code="AB12") == {"connected": True}
        assert (await ask("overview"))["stremio"] == {"connected": True}
        assert hass.states.get(state).state == "unknown" and hass.states.get(picture) is not None

        hass.states.async_set(player, "playing", {"source": "Netflix"})
        watch = entry.runtime_data.stremio
        await watch._async_tick()
        assert hass.states.get(state).state == "off"
        server.write(FILM)
        hass.states.async_set(player, "playing", {"source": "Stremio", "app_id": "io.strem.tv"})
        await watch._async_tick()
        shown = hass.states.get(state)
        assert (shown.state, shown.attributes["title"], shown.attributes["imdb_id"]) == (
            "playing",
            "Demolition Man",
            FILM,
        )
        assert shown.attributes["backdrop"] == BACKDROP.format(imdb_id=FILM)
        assert hass.states.get(picture).state != "unknown"
        tv = hass.states.get("media_player.lg")
        assert (tv.state, tv.attributes["media_title"], tv.attributes["media_duration"]) == (
            "playing",
            "Demolition Man",
            7323,
        )
        assert tv.attributes["app_name"] == "Stremio" and tv.attributes["supported_features"] == 0
        assert "/api/media_player_proxy/media_player.lg" in tv.attributes["entity_picture"]

        assert await ask("stremio/disconnect") == {"connected": False}
        assert "logout" in server.asked
        assert hass.states.get(state) is None and er.async_get(hass).async_get(state) is None
        assert await hass.config_entries.async_unload(entry.entry_id)
    freezer.tick(timedelta(seconds=1))
