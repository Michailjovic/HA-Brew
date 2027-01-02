"""Searching in the apps of the TV: the scripts added to them and what is sent to which app."""

from __future__ import annotations

import asyncio
import io
import json
import shutil
import subprocess
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.habrew import playback, search
from custom_components.habrew.artwork import Artwork
from custom_components.habrew.drivers.tizen import inject_youtube, youtube

from .test_local_control import SCREEN, TV, FakeTv, fake, pair  # noqa: F401  (fixture)
from .test_playback import _nuvio_wgt
from .test_update import setup  # noqa: F401  (fixture)

PLAYER, APP = "media_player.m70", "NuvioTV001.NuvioTV"
LAUNCH, KEYS = "/sec/tv/launchapp", "/sec/tv/remotecontrol"


@pytest.fixture
def wgt() -> bytes:
    """Nuvio, with the files of YouTube in it."""
    out = io.BytesIO(_nuvio_wgt())
    with zipfile.ZipFile(out, "a") as zf:
        for name in (youtube.SERVICE, youtube.PAGE):
            zf.writestr(name, "own();")
    return out.getvalue()


@pytest.fixture(autouse=True)
def fast():
    with patch.object(search, "POLL", 0.02), patch.object(search, "LETTERS", 0.1):
        yield


async def until(check) -> None:
    """Without waiting for Home Assistant: its actions wait for the app here."""
    async with asyncio.timeout(10):
        while not check():
            await asyncio.sleep(0.02)


async def play(hass: HomeAssistant, kind: str, text: str, **extra) -> None:
    data = {"entity_id": PLAYER, "media_content_type": kind, "media_content_id": text}
    await hass.services.async_call("media_player", "play_media", {**data, **({"extra": extra} if extra else {})}, True)


def show(fake: FakeTv, app_id: str) -> None:  # noqa: F811
    fake.report(SCREEN, {f"{TV}input": "webapp", f"{TV}title": "App", f"{TV}subtitle": app_id})


async def option(hass: HomeAssistant, client, entry, **values) -> dict:
    await client.send_json_auto_id(
        {"type": "habrew/app/update", "entry_id": entry.entry_id, "subentry_id": "app1", **values}
    )
    result = await client.receive_json()
    await hass.async_block_till_done()
    return result


def sources(hass: HomeAssistant) -> list[tuple[str, str]]:
    return [(source["name"], source["kind"]) for source in hass.states.get(PLAYER).attributes["search_sources"]]


REPORTS = "http://home.test/api/webhook/k"


def package(**what) -> tuple[str, str]:
    """(server, page) of YouTube for Tizen after the additions."""
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as zf:
        for name in (youtube.SERVICE, youtube.PAGE, "config.xml"):
            zf.writestr(name, "own();")
    with zipfile.ZipFile(io.BytesIO(inject_youtube(data.getvalue(), "k", **what))) as zf:
        assert zf.read("config.xml") == b"own();"
        service, page = (zf.read(name).decode() for name in (youtube.SERVICE, youtube.PAGE))
    assert service.startswith("own();") and page.startswith("own();")
    assert "/__habrew/k/" in service and "__HABREW" not in service + page
    return service[6:], page[6:]


def test_added_to_youtube() -> None:
    service, page = package(search=True, report_to=None)
    assert "resolveCommand" in page and "habrewSource" not in page and REPORTS not in service
    service, page = package(search=False, report_to=REPORTS)
    assert "resolveCommand" not in page and "habrewSource" in page and REPORTS in service and REPORTS not in page
    service, page = package(search=True, report_to=REPORTS)
    assert "resolveCommand" in page and '"/__habrew/k/report"' in page
    with pytest.raises(ValueError, match=r"service/dist/index\.js"):
        inject_youtube(_nuvio_wgt(), "k", search=True, report_to=None)


def run_scripts(harness: str, tmp_path: Path, **what) -> dict:
    files = []
    for name, script in zip(("service.js", "page.js"), package(**what), strict=True):
        files.append(tmp_path / name)
        files[-1].write_text(script, encoding="utf-8")
    command = ["node", str(Path(__file__).with_name(harness)), *map(str, files)]
    return json.loads(subprocess.run(command, capture_output=True, text=True, check=True, timeout=60).stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_youtube_scripts(tmp_path: Path) -> None:
    out = run_scripts("search_harness.js", tmp_path, search=True, report_to=None)
    assert out["other"] == 403 and out["wrong"] == [404, 400, 404]
    assert out["early"] == [[200, '{"taken":false}'], [200, '{"taken":false}']]  # kept for a page that comes later
    assert out["starting"] == 0  # YouTube is not ready yet
    assert out["taken"] == [200, '{"taken":true}'] and out["live"] == [200, '{"taken":true}']
    assert out["found"] == ["Pelíšky", "Kolja"]


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_youtube_playback_script(tmp_path: Path) -> None:
    out = run_scripts("youtube_harness.js", tmp_path, search=True, report_to=REPORTS)

    def states(name: str) -> list[str]:
        return [report["state"] for report in out[name]]

    assert states("menu") == ["idle"] and out["menuWaits"] == 0  # a preview is no video
    assert "title" in out["menu"][0] and out["menu"][0]["title"] == "" and "position" not in out["menu"][0]
    first = out["playing"][0]
    assert (first["state"], first["title"], first["detail"], first["duration"]) == ("playing", "Video", "Channel", 600)
    assert first["path"] == "/api/webhook/k" and first["poster"] == "https://i.ytimg.com/vi/jNQXAC9IVRw/hqdefault.jpg"
    assert out["waits"] == [[True, False]]
    assert out["told"] == ["pause", [90, True], "play"]
    assert states("stuck")[-1] == "paused" and states("again")[-1] == "playing"
    assert "position" not in out["advert"][-1]
    assert states("ended") == ["idle"]
    assert states("shorts") == ["playing"]
    assert [report["state"] for report in out["old"]] == ["idle", "playing"]
    assert [(report["state"], report["closed_by"]) for report in out["hidden"]] == [("off", "hidden")]
    assert out["refused"] == 1


async def test_youtube(
    hass: HomeAssistant,
    setup,  # noqa: F811
    fake,  # noqa: F811
    sdbd,
    hass_ws_client,
    unused_tcp_port_factory,
) -> None:
    entry, _ = setup
    await pair(hass, entry, fake)
    ws = await hass_ws_client(hass)
    assert not (await option(hass, ws, entry, search=True))["success"]  # only YouTube
    assert sources(hass) == [("Internet", "browser")]

    asked, answers = [], []

    async def serve(request: web.Request) -> web.Response:
        body = await request.json() if request.method == "POST" else None
        asked.append((request.method, request.path.rsplit("/", 1)[-1], body and body["q"]))
        answer = answers.pop(0) if answers else True
        return web.json_response({"taken": answer}) if isinstance(answer, bool) else web.Response(status=answer)

    app = web.Application()
    port = unused_tcp_port_factory()
    with (
        patch.multiple(playback, YOUTUBE_PACKAGES=("NuvioTV001",), SEARCH_PACKAGES=("NuvioTV001",)),
        patch.object(youtube, "PORT", port),
    ):
        assert (await option(hass, ws, entry, search=True))["success"]
        await until(lambda: entry.runtime_data.local.connected)
        assert sources(hass) == [("Nuvio TV", "youtube"), ("Internet", "browser")]
        key = entry.runtime_data.playback_webhook("app1")
        app.router.add_route("*", f"/__habrew/{key}/{{action}}", serve)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", port)

        # installed with it
        await hass.services.async_call("update", "install", {"entity_id": "update.m70_nuvio_tv"}, blocking=True)
        with zipfile.ZipFile(io.BytesIO(sdbd.pushed)) as zf:
            assert f"/__habrew/{key}/" in zf.read("service/dist/index.js").decode()

        # another app is on screen: it is opened, and its server starts later
        fake.react[LAUNCH] = lambda body: show(fake, body[f"{TV}targetAppId"])
        fake.commands.clear()
        task = asyncio.create_task(play(hass, "search", " Pelíšky ", source="nuvio tv"))
        await until(lambda: fake.commands)
        assert fake.commands == [(LAUNCH, {f"{TV}targetAppId": APP})] and not task.done()
        answers[:] = [False, False, True]
        await site.start()
        await task
        assert asked == [("POST", "search", "Pelíšky"), ("GET", "state", None), ("GET", "state", None)]

        # it is on screen: nothing is opened; without a name the app on screen is searched
        fake.commands.clear()
        asked.clear()
        await play(hass, "search", "Kolja")
        assert asked == [("POST", "search", "Kolja")] and fake.commands == []

        # typed letter by letter: searched once, and Enter does nothing more
        asked.clear()
        async with asyncio.TaskGroup() as group:
            for text in ("K", "Ko", "Kol"):
                group.create_task(play(hass, "send_text", text))
                await asyncio.sleep(0)
        await play(hass, "send_text", " ")
        await play(hass, "send_key", "KEY_ENTER")
        assert asked == [("POST", "search", "Kol")] and fake.commands == []
        await play(hass, "send_key", "KEY_ENTER")
        assert [path for path, _ in fake.commands] == [KEYS]

        answers[:] = [403]  # installed without it
        with pytest.raises(HomeAssistantError, match="Install the app once more"):
            await play(hass, "search", "Kolja")
        await runner.cleanup()


async def test_youtube_playback(
    hass: HomeAssistant,
    setup,  # noqa: F811
    fake,  # noqa: F811
    sdbd,
    hass_ws_client,
    hass_client_no_auth,
) -> None:
    entry, _ = setup
    await pair(hass, entry, fake)
    await hass.config.async_update(internal_url="http://192.168.1.2:8123")
    with patch.multiple(playback, YOUTUBE_PACKAGES=("NuvioTV001",), SEARCH_PACKAGES=("NuvioTV001",)):
        assert (await option(hass, await hass_ws_client(hass), entry, playback=True))["success"]
        coordinator = entry.runtime_data
        assert sources(hass) == [("Internet", "browser")]  # searching is another switch
        webhook = f"/api/webhook/{coordinator.playback_webhook('app1')}"
        await hass.services.async_call("update", "install", {"entity_id": "update.m70_nuvio_tv"}, blocking=True)
        with zipfile.ZipFile(io.BytesIO(sdbd.pushed)) as zf:
            assert f"http://192.168.1.2:8123{webhook}" in zf.read(youtube.SERVICE).decode()
            assert "resolveCommand" not in zf.read(youtube.PAGE).decode()

        ws = await hass_ws_client(hass)  # what the panel shows
        await ws.send_json_auto_id({"type": "habrew/overview"})
        shown = (await ws.receive_json())["result"]["tvs"][0]
        assert (shown["player"], shown["screen"]) == (PLAYER, "sensor.m70_on_screen")
        assert (
            shown["local_control"]["enabled"] and shown["apps"][0]["playback"] and shown["apps"][0]["search_supported"]
        )

        http = await hass_client_no_auth()
        show(fake, APP)
        await until(lambda: coordinator.local.app_id == APP)
        picture = "https://i.ytimg.com/vi/jNQXAC9IVRw/hqdefault.jpg"
        video = {"state": "playing", "title": "Video", "detail": "Channel", "poster": picture}
        wide = Artwork(None, "https://i.ytimg.com/vi/jNQXAC9IVRw/hq720.jpg", None)
        finder = coordinator.playback._finder
        with (
            patch.object(finder, "async_find") as find,
            patch.object(finder, "async_youtube", AsyncMock(return_value=wide)),
        ):
            await http.post(webhook, json={**video, "position": 5, "duration": 600})
            await hass.async_block_till_done()
        find.assert_not_called()  # it is no film
        state = hass.states.get(PLAYER)
        assert (state.state, state.attributes["media_title"]) == ("playing", "Video")
        assert (state.attributes["media_content_type"], state.attributes["media_duration"]) == ("video", 600)
        sensor = "sensor.m70_nuvio_tv_playback"
        shown = hass.states.get(sensor)
        assert shown.state == "playing" and shown.attributes["poster"] == picture
        assert shown.attributes["backdrop"] == wide.backdrop and shown.attributes["imdb_id"] is None

        # left without a word from the page
        show(fake, "org.tizen.other")
        await until(lambda: hass.states.get(sensor).state == "off")
        assert hass.states.get(sensor).attributes["closed_by"] == "not_running"
        with patch.object(finder, "async_youtube", AsyncMock(return_value=wide)):
            await http.post(webhook, json=video)  # it was only covered
            await hass.async_block_till_done()
        assert hass.states.get(sensor).state == "playing"


async def test_nuvio_and_browser(
    hass: HomeAssistant,
    setup,  # noqa: F811
    fake,  # noqa: F811
    hass_ws_client,
    hass_client_no_auth,
) -> None:
    entry, _ = setup
    hass.config.internal_url = "http://192.168.1.2:8123"
    await pair(hass, entry, fake)
    assert (await option(hass, await hass_ws_client(hass), entry, playback=True))["success"]
    coordinator = entry.runtime_data
    await until(lambda: coordinator.local.connected)
    assert sources(hass) == [("Nuvio TV", "nuvio"), ("Internet", "browser")]
    http = await hass_client_no_auth()
    path = f"/api/webhook/{coordinator.playback_webhook('app1')}"

    async def post(**data) -> dict:
        response = await http.post(path, data=json.dumps(data))
        return await response.json() if data.get("wait") else {}

    asks = {"wait": True, "controls": False, "search": True}
    playback = coordinator.playback

    # Nuvio is opened and takes the text as soon as it asks
    fake.react[LAUNCH] = lambda body: show(fake, body[f"{TV}targetAppId"])
    fake.commands.clear()
    task = asyncio.create_task(play(hass, "search", "Pelíšky", source="Nuvio TV"))
    await until(lambda: playback._searches)
    assert fake.commands == [(LAUNCH, {f"{TV}targetAppId": APP})]
    await post(state="idle")
    assert await post(**asks) == {"command": "search", "text": "Pelíšky"}
    await task
    assert playback.apps["app1"].searches and not playback.apps["app1"].controls

    # it waits already
    waiting = asyncio.create_task(post(**asks))
    await until(lambda: playback._waiting)
    await play(hass, "search", "Kolja")
    assert await waiting == {"command": "search", "text": "Kolja"}

    # only the newest of two is handed over; one that is never taken is an error
    first = asyncio.create_task(play(hass, "search", "a"))
    await until(lambda: playback._searches)
    second = asyncio.create_task(play(hass, "search", "ab"))
    await first
    assert (await post(**asks))["text"] == "ab"
    await second
    await post(state="off", closed_by="exit")
    assert not playback.apps["app1"].searches
    with (
        patch.object(playback, "async_search", AsyncMock(return_value=False)),
        pytest.raises(HomeAssistantError, match="Nuvio TV did not take"),
    ):
        await play(hass, "search", "Kolja")

    # the browser
    fake.commands.clear()
    await play(hass, "search", "počasí Praha", source="browser")
    ((where, body),) = fake.commands
    assert where == "/sec/tv/searchonweb" and body[f"{TV}searchQuery"] == "počasí Praha"
    assert body[f"{TV}searchUrl"].startswith("https://www.google.com/")
    fake.answers[where] = {"controlResponse": {"result": False, "description": "no browser"}}
    with pytest.raises(HomeAssistantError, match="no browser"):
        await play(hass, "search", "x", source="Internet")

    # Stremio cannot be told what to search
    with (
        patch.object(coordinator.stremio, "enabled", True),
        pytest.raises(ServiceValidationError, match="called Stremio"),
    ):
        await play(hass, "search", "Kolja", source="Stremio")

    show(fake, "org.tizen.other")
    await until(lambda: coordinator.local.app_id == "org.tizen.other")
    for text, extra, message in (
        ("", {"source": "Nuvio TV"}, "nothing to search"),
        ("x", {"source": "Netflix"}, "no source called Netflix"),
        ("x", {"source": 5}, "Only keys"),
        ("x", {}, "one of Nuvio TV, Internet"),
    ):
        with pytest.raises(ServiceValidationError, match=message):
            await play(hass, "search", text, **extra)
