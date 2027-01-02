"""Playback reporting: the script in the package, the webhook and the sensors."""

from __future__ import annotations

import asyncio
import io
import json
import re
import shutil
import subprocess
import zipfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import respx
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.habrew.artwork import BACKDROP, POSTER, SEARCH, YOUTUBE, ArtworkFinder
from custom_components.habrew.drivers.base import DeviceConnectError
from custom_components.habrew.drivers.tizen import inject_playback, playback
from custom_components.habrew.drivers.tizen.rest import AppStatus

from .conftest import make_wgt
from .test_update import setup  # noqa: F401  (fixture)

SCRIPT = Path(playback.__file__).with_name(playback.SCRIPT_NAME)
PLAYBACK = "sensor.m70_nuvio_tv_playback"
LAST_KEY = "sensor.m70_nuvio_tv_last_remote_use"


def _nuvio_wgt() -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(make_wgt())) as src, zipfile.ZipFile(out, "w") as dst:
        for name in src.namelist():
            page = '<!DOCTYPE html>\n<html>\n<head>\n  <script src="update-loader.js"></script>\n</head></html>'
            dst.writestr(name, page if name == "index.html" else src.read(name))
    return out.getvalue()


@pytest.fixture
def wgt() -> bytes:
    return _nuvio_wgt()


async def _enable(hass: HomeAssistant, client, entry, value: bool = True) -> dict:
    await client.send_json_auto_id(
        {"type": "habrew/app/update", "entry_id": entry.entry_id, "subentry_id": "app1", "playback": value}
    )
    result = await client.receive_json()
    await hass.async_block_till_done()
    return result


def test_script_is_first_and_added_once() -> None:
    package = inject_playback(_nuvio_wgt(), "http://192.168.1.2:8123/api/webhook/abc")
    package = inject_playback(package, "http://192.168.1.2:8123/api/webhook/def")
    with zipfile.ZipFile(io.BytesIO(package)) as zf:
        assert zf.namelist().count("habrew-playback.js") == 1
        page = zf.read("index.html").decode()
        script = zf.read("habrew-playback.js").decode()
    assert page.count("habrew-playback.js") == 1
    assert page.index("habrew-playback.js") < page.index("update-loader.js")
    assert 'var URL = "http://192.168.1.2:8123/api/webhook/def";' in script


def test_unknown_start_page() -> None:
    with pytest.raises(ValueError, match="<head>"):
        inject_playback(make_wgt(), "http://x")


async def test_reports(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,  # before Home Assistant opens its session
    setup,  # noqa: F811
    sdbd,
    hass_ws_client,
    hass_client_no_auth,
) -> None:
    entry, _ = setup
    aioclient_mock.get(re.compile("^https://v3-cinemeta"), json={"metas": []})
    hass.config.internal_url = "http://192.168.1.2:8123"
    assert hass.states.get(PLAYBACK) is None
    ws = await hass_ws_client(hass)
    assert (await _enable(hass, ws, entry))["success"]
    assert hass.states.get(PLAYBACK).state == "unknown"  # nothing is claimed before the first report
    assert hass.states.get(LAST_KEY).state == "unknown"
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=80))
    await hass.async_block_till_done()
    assert hass.states.get(PLAYBACK).state == "off"

    # the installed package reports to the webhook of this app
    await hass.services.async_call("update", "install", {"entity_id": "update.m70_nuvio_tv"}, blocking=True)
    webhook_id = entry.runtime_data.playback_webhook("app1")
    with zipfile.ZipFile(io.BytesIO(sdbd.pushed)) as zf:
        assert f"http://192.168.1.2:8123/api/webhook/{webhook_id}" in zf.read("habrew-playback.js").decode()
        assert "habrew-playback.js" in zf.read("author-signature.xml").decode()

    http = await hass_client_no_auth()
    path = f"/api/webhook/{webhook_id}"

    async def report(body) -> int:
        data = body if isinstance(body, str) else json.dumps(body)
        response = await http.post(path, data=data, headers={"Content-Type": "text/plain"})
        await hass.async_block_till_done()
        return response.status

    assert await report({"state": "playing", "title": "Show", "detail": "S1:E2", "key_age": 30}) == 200
    state = hass.states.get(PLAYBACK)
    assert (state.state, state.attributes["title"], state.attributes["detail"]) == ("playing", "Show", "S1:E2")
    age = dt_util.utcnow() - dt_util.parse_datetime(hass.states.get(LAST_KEY).state)
    assert timedelta(seconds=29) <= age <= timedelta(seconds=33)

    before = hass.states.get(LAST_KEY).state
    assert await report({"state": "paused", "title": "Show"}) == 200
    assert hass.states.get(PLAYBACK).state == "paused"
    assert hass.states.get(LAST_KEY).state == before  # no key pressed since

    for bad in ("nonsense", "[]", {"state": "exploded"}):
        await report(bad)
    assert hass.states.get(PLAYBACK).state == "paused"

    # the webhook stays the same after a reload; it is built into the installed app
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.playback_webhook("app1") == webhook_id
    assert hass.states.get(PLAYBACK).state == "unknown"  # not "off" while a film may be running
    assert await report({"state": "playing"}) == 200
    assert hass.states.get(PLAYBACK).state == "playing"

    # no report for longer than the timeout: closed
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=80))
    await hass.async_block_till_done()
    assert hass.states.get(PLAYBACK).state == "off"
    assert hass.states.get(PLAYBACK).attributes["closed_by"] == "timeout"

    assert (await _enable(hass, ws, entry, False))["success"]
    assert er.async_get(hass).async_get(PLAYBACK) is None
    assert er.async_get(hass).async_get("button.m70_launch_nuvio_tv") is not None


async def test_closed_app_and_active_app(hass: HomeAssistant, setup, hass_ws_client) -> None:  # noqa: F811
    """A TV like the M70: visible is always false, running is right."""
    entry, _ = setup
    assert (await _enable(hass, await hass_ws_client(hass), entry))["success"]
    receiver = entry.runtime_data.playback
    active = "sensor.m70_active_app"

    async def poll(running: bool | None) -> None:
        async def status(self, app_id: str) -> AppStatus:
            if running is None:
                raise DeviceConnectError("off")
            return AppStatus(app_id, running, False)

        with (
            patch("custom_components.habrew.active_app.TizenRest.power_state", AsyncMock(return_value="on")),
            patch("custom_components.habrew.active_app.TizenRest.app_status", status),
        ):
            await entry.runtime_data.active_apps.async_refresh()
            await hass.async_block_till_done()

    def states() -> tuple[str, str]:
        return hass.states.get(PLAYBACK).state, hass.states.get(active).state

    await poll(False)
    assert states() == ("unknown", "other")
    receiver.async_report("app1", {"state": "idle"})
    assert states() == ("idle", "Nuvio TV")  # at once, without a poll
    assert hass.states.get(active).attributes["active_app_key"] == "app1"

    # "not running" is not believed before the TV said "running" once
    await poll(False)
    assert states() == ("idle", "Nuvio TV")
    await poll(True)
    receiver.async_report("app1", {"state": "playing"})
    receiver.async_polled("app1", False, 0.0)  # asked before the last report
    assert states() == ("playing", "Nuvio TV")
    await poll(False)
    assert states() == ("off", "other")
    assert hass.states.get(PLAYBACK).attributes["closed_by"] == "not_running"

    # the app says itself that it is being closed
    receiver.async_report("app1", {"state": "idle"})
    receiver.async_report("app1", {"state": "off", "closed_by": "exit", "key_age": 0})
    assert (dt_util.utcnow() - dt_util.parse_datetime(hass.states.get(LAST_KEY).state)).total_seconds() < 60
    assert states() == ("off", "other")
    assert hass.states.get(PLAYBACK).attributes["closed_by"] == "exit"
    receiver.async_report("app1", {"state": "off", "closed_by": "<b>"})
    assert hass.states.get(PLAYBACK).attributes["closed_by"] is None

    # TV turned off while the app was open; then on again, the app reports before the next poll
    receiver.async_report("app1", {"state": "paused"})
    await poll(None)
    assert states() == ("paused", "off")
    receiver.async_report("app1", {"state": "idle"})
    assert states() == ("idle", "Nuvio TV")


async def test_picture(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    setup,  # noqa: F811
    hass_ws_client,
    hass_client,
) -> None:
    entry, _ = setup
    assert (await _enable(hass, await hass_ws_client(hass), entry))["success"]
    receiver, picture = entry.runtime_data.playback, "image.m70_nuvio_tv_picture"
    assert hass.states.get(picture).state == "unknown"
    poster = "https://images.metahub.space/poster/medium/tt0106697/img"
    wide = BACKDROP.format(imdb_id="tt0106697")
    aioclient_mock.get(wide, content=b"x")

    async def report(**body) -> dict:
        receiver.async_report("app1", {"state": "playing", **body})
        await hass.async_block_till_done(wait_background_tasks=True)
        return hass.states.get(PLAYBACK).attributes

    attrs = await report(title="Demolition Man", detail="1993", poster=poster)
    assert (attrs["poster"], attrs["backdrop"], attrs["imdb_id"]) == (poster, wide, "tt0106697")
    assert aioclient_mock.call_count == 1  # the address of the poster says which film it is
    changed = hass.states.get(picture).state
    with respx.mock:
        respx.get(wide).respond(content=b"wide", headers={"content-type": "image/jpeg"})
        response = await (await hass_client()).get(hass.states.get(picture).attributes["entity_picture"])
        assert (response.status, await response.read()) == (200, b"wide")
    await report(state="paused", title="Demolition Man", detail="1993", poster=poster)
    assert hass.states.get(picture).state == changed and aioclient_mock.call_count == 1

    # nothing found: the poster of the app
    aioclient_mock.get(SEARCH.format(kind="movie", title="Home%20video"), json={"metas": []})
    attrs = await report(title="Home video", poster="https://example.com/p.jpg")
    assert (attrs["poster"], attrs["backdrop"]) == ("https://example.com/p.jpg", None)
    attrs = await report(title="Home video", poster="http://192.168.1.1/reboot")
    assert attrs["poster"] is None  # never makes Home Assistant ask a device in the network
    receiver.async_report("app1", {"state": "off", "closed_by": "exit"})
    assert hass.states.get(picture).state == "unknown"
    assert hass.states.get(PLAYBACK).attributes["backdrop"] is None


async def test_youtube_picture(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    finder = ArtworkFinder(hass)
    sizes = {"jNQXAC9IVRw": {"maxresdefault": 404, "hq720": 200}, "aqz-KE-bpKQ": {"maxresdefault": 404, "hq720": 404}}
    for video, answers in sizes.items():
        for name, status in answers.items():
            aioclient_mock.head(YOUTUBE.format(video=video, name=name), status=status)
    for video, name in (("jNQXAC9IVRw", "hq720"), ("aqz-KE-bpKQ", "mqdefault"), ("jNQXAC9IVRw", "hq720")):
        artwork = await finder.async_youtube(f"https://i.ytimg.com/vi/{video}/hqdefault.jpg")
        assert artwork.backdrop == YOUTUBE.format(video=video, name=name)
    assert aioclient_mock.call_count == 4  # remembered
    assert await finder.async_youtube("https://example.com/x.jpg") is None


async def test_artwork_finder(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    def meta(imdb_id: str, name: str, year: str | None) -> dict:
        return {"id": imdb_id, "name": name, "releaseInfo": year}

    finder = ArtworkFinder(hass)
    films = [meta("tt4961612", "Demolition Man", "1975"), meta("kitsu:1", "Demolition Man", "1993")]
    films += [meta("tt0000001", "Other", "1993"), meta("tt0106697", "Demolition Man", "1993"), "nonsense"]
    aioclient_mock.get(SEARCH.format(kind="movie", title="Demolition%20Man"), json={"metas": films})
    aioclient_mock.get(BACKDROP.format(imdb_id="tt0106697"))
    found = await finder.async_find("Demolition Man", "1993", None)
    assert (found.imdb_id, found.backdrop) == ("tt0106697", BACKDROP.format(imdb_id="tt0106697"))
    calls = aioclient_mock.call_count
    assert await finder.async_find("Demolition Man", "1993", None) is found
    assert aioclient_mock.call_count == calls
    assert await finder.async_find("Demolition Man", "2050", None) is None

    # a translated title: the year is the only check; a year off by one is the same film
    aioclient_mock.get(
        SEARCH.format(kind="movie", title="Pel%C3%AD%C5%A1ky"), json={"metas": [meta("tt0167331", "Cosy Dens", "1999")]}
    )
    aioclient_mock.get(BACKDROP.format(imdb_id="tt0167331"), status=404)
    found = await finder.async_find("Pelíšky", "1998", None)
    assert (found.backdrop, found.poster) == (None, POSTER.format(imdb_id="tt0167331"))

    # episodes are looked up as a series; an error is not remembered
    series = SEARCH.format(kind="series", title="Show")
    aioclient_mock.get(series, status=503)
    assert await finder.async_find("Show", "S1:E2 – Pilot", None) is None
    aioclient_mock.clear_requests()
    aioclient_mock.get(series, json={"metas": [meta("tt0903747", "Show", "2008–2013")]})
    aioclient_mock.get(BACKDROP.format(imdb_id="tt0903747"))
    assert (await finder.async_find("Show", "S1:E3", None)).imdb_id == "tt0903747"


async def test_off_by_default(hass: HomeAssistant, setup, sdbd) -> None:  # noqa: F811
    await hass.services.async_call("update", "install", {"entity_id": "update.m70_nuvio_tv"}, blocking=True)
    with zipfile.ZipFile(io.BytesIO(sdbd.pushed)) as zf:
        assert "habrew-playback.js" not in zf.namelist()


async def test_player(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    setup,  # noqa: F811
    hass_ws_client,
    hass_client_no_auth,
    freezer: FrozenDateTimeFactory,
) -> None:
    entry, _ = setup
    player = "media_player.m70"
    assert hass.states.get(player) is None
    assert (await _enable(hass, await hass_ws_client(hass), entry))["success"]
    http, receiver = await hass_client_no_auth(), entry.runtime_data.playback
    path = f"/api/webhook/{entry.runtime_data.playback_webhook('app1')}"
    aioclient_mock.get(re.compile("^https://v3-cinemeta"), json={"metas": []})

    async def post(**body) -> dict | None:
        response = await http.post(path, data=json.dumps(body), headers={"Content-Type": "text/plain"})
        assert response.status == 200
        text = await response.text()
        if "wait" not in body:
            await hass.async_block_till_done()
        return json.loads(text) if text else None

    async def until(ready) -> None:  # the clock stands still, so no asyncio.sleep(0.1)
        while not ready():
            await asyncio.sleep(0)

    def shown() -> tuple:
        state = hass.states.get(player)
        return state.state, state.attributes.get("media_position"), state.attributes.get("media_duration")

    async def call(action: str, **data) -> None:
        await hass.services.async_call("media_player", action, {"entity_id": player, **data}, blocking=True)

    assert await post(wait=True) == {}  # nothing plays
    assert await post(state="idle") is None
    assert shown() == ("idle", None, None)
    film = {"title": "Show", "detail": "S1:E2 – Pilot", "duration": 7323}
    await post(state="playing", position=1321, **film)
    state = hass.states.get(player)
    assert shown() == ("playing", 1321, 7323)
    assert [state.attributes[f"media_{k}"] for k in ("title", "series_title", "season", "episode")] == [
        "Pilot",
        "Show",
        "1",
        "2",
    ]
    assert state.attributes["app_name"] == "Nuvio TV" and state.attributes["supported_features"] == 0
    with pytest.raises(HomeAssistantError):
        receiver.async_command("app1", "pause")

    # as long as the film goes on as expected, no new state is written
    before = hass.states.get(player).last_updated
    freezer.tick(25)
    await post(state="playing", position=1347, **film)
    assert hass.states.get(player).last_updated == before
    await post(state="playing", position=2000, **film)
    assert shown() == ("playing", 2000, 7323)

    # the app waits for a command
    waiting = asyncio.create_task(post(wait=True))
    await until(lambda: "app1" in receiver._waiting)
    assert hass.states.get(player).attributes["supported_features"] == 1 | 2 | 16384
    await call("media_seek", seek_position=3000)
    assert await waiting == {"command": "seek", "position": 3000}
    assert shown() == ("playing", 3000, 7323)  # at once
    await call("media_pause")
    assert await post(wait=True) == {"command": "pause"}  # sent between two requests
    await call("media_play")
    freezer.tick(10)
    first = asyncio.create_task(post(wait=True))  # the command is too old for it
    await until(lambda: "app1" in receiver._waiting)
    old = receiver._waiting["app1"]
    second = asyncio.create_task(post(wait=True))
    assert await first == {}
    await until(lambda: receiver._waiting.get("app1") not in (None, old))
    await post(state="paused", position=3012.4, **film)
    assert shown() == ("paused", 3012, 7323)
    freezer.tick(60)
    await post(state="paused", position=3012.4, **film)
    assert shown() == ("paused", 3012, 7323)

    for bad in ({"position": -1}, {"position": "x"}, {"position": True}, {"position": 5, "duration": 0}, {}):
        await post(state="playing", title="Film", detail="1993", **{"duration": 100, **bad})
        assert shown() == ("playing", None, None)
    assert hass.states.get(player).attributes["media_content_type"] == "movie"
    await post(state="off", closed_by="exit")
    assert await second == {}
    assert shown()[1:] == (None, None) and not receiver.apps["app1"].controls
    assert hass.states.get(player).attributes.get("media_title") is None


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
@pytest.mark.parametrize("kind", ["html", "avplay"])
def test_script_controls(kind: str) -> None:
    harness = Path(__file__).with_name("controls_harness.js")
    run = subprocess.run(["node", str(harness), str(SCRIPT), kind], capture_output=True, text=True, check=True)
    out = json.loads(run.stdout)

    def places(name: str) -> list[tuple[str, float]]:
        return [(r["state"], r["position"]) for r in out[name]]

    assert out["menu"]["asked"] == [False] and all("position" not in r for r in out["menu"]["reports"])
    assert out["playing"] == [True]  # the request from the menu is replaced as soon as a film plays
    assert out["start"][0]["duration"] == 7323 and 100 <= out["start"][0]["position"] <= 102
    assert len(out["steady"]) == 2  # only the heartbeat
    assert len(places("jumped")) == 1 and places("jumped")[0][1] > 700
    assert 1 <= len(out["stalled"]) <= 3  # it stands still
    assert places("asked") and all(3000 <= p <= 3004 for _, p in places("asked") + places("arrived"))
    assert places("paused")[-1][0] == "paused"
    assert [(t["name"], t.get("seekTime")) for t in out["told"]] == [("seekto", 3000), ("pause", None), ("play", None)]
    assert 2 <= out["refused"] <= 3  # an older Home Assistant is not asked all the time
    assert out["exit"]["reports"][-1]["state"] == "off" and not out["exit"]["open"]
    assert out["after"]["waits"] >= 1 and out["after"]["asked"] == [False]
    assert "seekto" in out["native"] and ("position" in out["native"]) == (kind == "html")


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
@pytest.mark.parametrize("mode", ["session", "no-session"])
def test_script(mode: str) -> None:
    harness = Path(__file__).with_name("playback_harness.js")
    run = subprocess.run(["node", str(harness), str(SCRIPT), mode], capture_output=True, text=True, check=True)
    out = json.loads(run.stdout)
    assert [r["state"] for r in out["start"]] == ["idle"] and "key_age" in out["start"][0]
    assert len(out["idle"]) == 2 and all("key_age" not in r for r in out["idle"])  # heartbeat only
    assert [(r["state"], r["title"], r["detail"]) for r in out["playing"]] == [("playing", "Show", "S1:E2")]
    assert out["playing"][0]["poster"] == "https://x/p.jpg" and out["idle"][0]["poster"] == ""
    assert 1 <= len(out["keys"]) <= 3 and "key_age" in out["keys"][0]  # many presses, few reports
    assert [r["state"] for r in out["paused"]] == ["paused"]
    assert out["offline"] == []
    assert [r["state"] for r in out["recovered"]] == ["playing"]
    assert [r["state"] for r in out["back"]] == ["playing"] and "key_age" in out["back"][0]

    def closed(name: str) -> list[tuple[str, str, str]]:
        return [(r["via"], r["state"], r["closed_by"]) for r in out[name]]

    assert closed("hidden") == [("wait", "off", "hidden")]
    assert closed("exit") == [("wait", "off", "exit")]  # once, whatever events follow
    assert out["exit"][0]["key_age"] == 0 and "key_age" not in out["hidden"][0]  # only a press not sent yet
    assert closed("unload") == [("beacon", "off", "pagehide")]
    assert closed("busy") == [("wait", "off", "exit")] and out["aborted"] == 1  # nothing arrives after "off"
    assert closed("exitOffline") == [("beacon", "off", "exit")]  # does not hold up the exit
