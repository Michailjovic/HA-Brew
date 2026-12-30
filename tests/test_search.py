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

from custom_components.habrew import search
from custom_components.habrew.drivers.tizen import inject_search, youtube
from custom_components.habrew.stremio import SAMSUNG_APP

from .test_local_control import SCREEN, TV, FakeTv, fake, pair  # noqa: F401  (fixture)
from .test_playback import _nuvio_wgt
from .test_update import setup  # noqa: F401  (fixture)

SCRIPTS = Path(youtube.__file__).parent
PLAYER, APP = "media_player.m70", "NuvioTV001.NuvioTV"
LAUNCH, IME, KEYS = "/sec/tv/launchapp", "/sec/tv/ime", "/sec/tv/remotecontrol"


@pytest.fixture
def wgt() -> bytes:
    """Nuvio, with the files of YouTube in it."""
    out = io.BytesIO(_nuvio_wgt())
    with zipfile.ZipFile(out, "a") as zf:
        for name in youtube.ADDITIONS:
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


def test_added_to_youtube() -> None:
    package = io.BytesIO()
    with zipfile.ZipFile(package, "w") as zf:
        for name in (*youtube.ADDITIONS, "config.xml"):
            zf.writestr(name, "own();")
    with zipfile.ZipFile(io.BytesIO(inject_search(package.getvalue(), "secret"))) as zf:
        assert zf.read("config.xml") == b"own();"
        for name in youtube.ADDITIONS:
            script = zf.read(name).decode()
            assert script.startswith("own();") and "/__habrew/secret/" in script and youtube.KEY not in script
    with pytest.raises(ValueError, match=r"service/dist/index\.js"):
        inject_search(_nuvio_wgt(), "secret")


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
def test_youtube_scripts() -> None:
    scripts = [str(SCRIPTS / name) for name in youtube.ADDITIONS.values()]
    harness = Path(__file__).with_name("search_harness.js")
    run = subprocess.run(["node", str(harness), *scripts], capture_output=True, text=True, check=True, timeout=30)
    out = json.loads(run.stdout)
    assert out["other"] == 403 and out["wrong"] == [404, 400, 404]
    assert out["early"] == [[200, '{"taken":false}'], [200, '{"taken":false}']]  # kept for a page that comes later
    assert out["starting"] == 0  # YouTube is not ready yet
    assert out["taken"] == [200, '{"taken":true}'] and out["live"] == [200, '{"taken":true}']
    assert out["found"] == ["Pelíšky", "Kolja"]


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
    with patch.object(search, "SEARCH_PACKAGES", ("NuvioTV001",)), patch.object(youtube, "PORT", port):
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


async def test_nuvio_browser_and_stremio(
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

    # Stremio: opened, and typed when its search field opens; a newer search ends the waiting
    with patch.object(coordinator.stremio, "enabled", True):
        event = f"{TV}keyboardEventType"
        fake.bodies[IME] = {event: "hideKeyboard"}
        fake.commands.clear()
        await play(hass, "search", "old", source="Stremio")
        await play(hass, "search", "Kolja", source="Stremio")
        assert fake.commands == [(LAUNCH, {f"{TV}targetAppId": SAMSUNG_APP})]
        fake.bodies[IME] = {event: "showKeyboard"}
        await until(lambda: len(fake.commands) > 1)
        await asyncio.sleep(0.1)
        assert fake.commands[1:] == [(IME, {f"{TV}text": "Kolja"})]

    for text, extra, message in (
        ("", {"source": "Nuvio TV"}, "nothing to search"),
        ("x", {"source": "Netflix"}, "no source called Netflix"),
        ("x", {"source": 5}, "Only keys"),
        ("x", {}, "one of Nuvio TV, Internet"),
    ):
        with pytest.raises(ServiceValidationError, match=message):
            await play(hass, "search", text, **extra)
