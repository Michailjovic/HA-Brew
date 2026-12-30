"""Messages on the TV screen: the package, the service on the TV, the action, the entity and the panel API."""

from __future__ import annotations

import asyncio
import io
import json
import shutil
import socket
import zipfile
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.habrew.active_app import ActiveApps
from custom_components.habrew.drivers.tizen import build_messages_app, messages_changelog, read_wgt_metadata
from custom_components.habrew.drivers.tizen.messages import MESSAGES_DIR, MESSAGES_PORT, messages_version

from .test_update import setup  # noqa: F401  (fixture)

ACTION = "ha_brew_m70"
ENTITY = "notify.m70_messages"
APP_ID = "HaBrewMsg1.Messages"


def test_package() -> None:
    package = build_messages_app('a"b')
    meta = read_wgt_metadata(package)
    assert (meta.package_id, meta.app_id, meta.version) == ("HaBrewMsg1", APP_ID, messages_version())
    with zipfile.ZipFile(io.BytesIO(package)) as zf:
        assert set(zf.namelist()) == {"config.xml", "index.html", "icon.png", "service/service.js"}
        config, page, script = (zf.read(n).decode() for n in ("config.xml", "index.html", "service/service.js"))
    assert 'var TOKEN = "a\\"b";' in script and f'var VERSION = "{meta.version}";' in script
    assert f"var PORT = {MESSAGES_PORT};" in script
    # every version says what changed
    assert messages_changelog().startswith(f"## {meta.version}\n\n- ")
    assert 'id="HaBrewMsg1.Service"' in config and '"HaBrewMsg1.Service"' in page


class FakeTv:
    """The service of the app in Node.js; it starts when the app is opened, like on the TV."""

    def __init__(self, tmp_path, port: int) -> None:
        self.file, self.port, self.mode = tmp_path / "service.js", port, ""
        self.process: asyncio.subprocess.Process | None = None

    async def start(self, token: str) -> None:
        with zipfile.ZipFile(io.BytesIO(build_messages_app(token))) as zf:
            script = zf.read("service/service.js").decode()
        self.file.write_text(script.replace(f"PORT = {MESSAGES_PORT}", f"PORT = {self.port}"))
        self.process = await asyncio.create_subprocess_exec(
            "node",
            str(MESSAGES_DIR.parents[4] / "tests" / "messages_harness.js"),
            str(self.file),
            *([self.mode] if self.mode else []),
            stdout=asyncio.subprocess.PIPE,
        )

    async def shown(self) -> dict:
        return json.loads(await asyncio.wait_for(self.process.stdout.readline(), 5))

    async def stop(self) -> None:
        if self.process:
            self.process.kill()
            await self.process.wait()
            self.process = None


@pytest.fixture
async def fake_tv(tmp_path, socket_enabled):
    if shutil.which("node") is None:
        pytest.skip("needs Node.js")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    tv = FakeTv(tmp_path, port)
    with (
        patch("custom_components.habrew.messages.MESSAGES_PORT", port),
        patch("custom_components.habrew.messages.START_DELAY", 0.25),
        patch("custom_components.habrew.messages.START_ATTEMPTS", 80),  # Node.js may start slowly
    ):
        yield tv
    await tv.stop()


async def _ws(client, **payload) -> dict:
    await client.send_json_auto_id(payload)
    return await client.receive_json()


async def _add(hass: HomeAssistant, client, entry) -> dict:
    result = await _ws(client, type="habrew/app/add", entry_id=entry.entry_id, source="messages", certificate="cert1")
    await hass.async_block_till_done()
    return result


async def test_messages(hass: HomeAssistant, setup, sdbd, fake_tv, hass_ws_client) -> None:  # noqa: F811
    entry, _ = setup
    client = await hass_ws_client(hass)
    assert hass.states.get(ENTITY) is None and not hass.services.has_service("notify", ACTION)
    result = await _add(hass, client, entry)
    assert result["success"], result
    sid = result["result"]["subentry_id"]
    assert (await _add(hass, client, entry))["error"]["code"] == "already_configured"
    assert hass.states.get(ENTITY) and hass.services.has_service("notify", ACTION)

    tasks = []

    def launched(app_id: str) -> None:
        tasks.append(hass.async_create_task(fake_tv.start(entry.runtime_data.messages_token)))

    sdbd.on_launch = launched
    result = await _ws(client, type="habrew/app/install", entry_id=entry.entry_id, subentry_id=sid)
    assert result["success"], result
    assert sdbd.launched == [APP_ID]  # nothing answered, so HA-Brew opened the app
    with zipfile.ZipFile(io.BytesIO(sdbd.pushed)) as zf:
        assert entry.runtime_data.messages_token in zf.read("service/service.js").decode()
        assert "author-signature.xml" in zf.namelist()

    await hass.services.async_call(
        "notify", ACTION, {"message": "Větrat! 💨", "title": "Okno", "data": {"duration": 15}}, blocking=True
    )
    assert await fake_tv.shown() == {"title": "Okno", "message": "Větrat! 💨", "duration": 15}
    await hass.services.async_call("notify", ACTION, {"message": "x", "data": {"duration": "long"}}, blocking=True)
    assert await fake_tv.shown() == {"title": "Home Assistant", "message": "x", "duration": 10}
    await hass.services.async_call("notify", "send_message", {"entity_id": ENTITY, "message": "NT"}, blocking=True)
    assert (await fake_tv.shown())["message"] == "NT"

    result = await _ws(client, type="habrew/messages/test", entry_id=entry.entry_id, message="Test")
    assert result["result"]["health"]["count"] == 4 and (await fake_tv.shown())["title"] == "HA-Brew"

    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("notify", ACTION, {"message": "fail"}, blocking=True)
    assert err.value.translation_key == "messages_failed" and "not allowed" in str(err.value)

    # the panel shows it as an app that is part of HA-Brew
    overview = await _ws(client, type="habrew/overview")
    app = next(a for a in overview["result"]["tvs"][0]["apps"] if a["subentry_id"] == sid)
    assert (app["source"], app["installed_version"], app["update_available"]) == ("messages", messages_version(), False)
    assert (await _ws(client, type="habrew/app/versions", entry_id=entry.entry_id, subentry_id=sid))["result"] == {
        "versions": []
    }

    notes = await _ws(client, type="habrew/app/notes", entry_id=entry.entry_id, subentry_id=sid)
    assert notes["result"]["notes"] == messages_changelog()

    # the token survives a reload; a wrong one is refused
    token = entry.runtime_data.messages_token
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.messages_token == token
    entry.runtime_data._messages_token = "other"
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("notify", ACTION, {"message": "x"}, blocking=True)
    assert err.value.translation_key == "messages_rejected"

    await fake_tv.stop()  # TV off
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call("notify", ACTION, {"message": "x"}, blocking=True)
    assert err.value.translation_key == "messages_unreachable"

    hass.config_entries.async_remove_subentry(entry, sid)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY) is None and not hass.services.has_service("notify", ACTION)


@pytest.mark.parametrize(("mode", "error"), [("no-api", "messages_unsupported"), ("dead", "messages_not_started")])
async def test_app_does_not_work(hass: HomeAssistant, setup, sdbd, fake_tv, hass_ws_client, mode, error) -> None:  # noqa: F811
    entry, _ = setup
    client = await hass_ws_client(hass)
    sid = (await _add(hass, client, entry))["result"]["subentry_id"]
    tasks = []
    if mode != "dead":
        fake_tv.mode = mode
        sdbd.on_launch = lambda _app: tasks.append(hass.async_create_task(fake_tv.start("t")))
    with patch("custom_components.habrew.messages.START_ATTEMPTS", 3 if mode == "dead" else 80):
        result = await _ws(client, type="habrew/app/install", entry_id=entry.entry_id, subentry_id=sid)
    assert result["error"]["code"] == error
    assert entry.runtime_data.installed_version(sid) == messages_version()  # it is installed, though


async def test_lg_has_no_messages(hass: HomeAssistant, setup, hass_ws_client) -> None:  # noqa: F811
    entry, _ = setup
    client = await hass_ws_client(hass)
    with patch("custom_components.habrew.websocket_api.PLATFORM_TIZEN", "other"):
        assert (await _add(hass, client, entry))["error"]["code"] == "not_supported"


def _power(state: str | None):
    return patch("custom_components.habrew.messages.TizenRest.power_state", AsyncMock(return_value=state))


async def test_message_while_the_service_restarts(hass: HomeAssistant, setup, sdbd, fake_tv, hass_ws_client) -> None:  # noqa: F811
    """The TV sometimes stops the service while it is on; the message must not get lost."""
    entry, _ = setup
    await _add(hass, await hass_ws_client(hass), entry)
    token = entry.runtime_data.messages_token

    async def later() -> None:
        await asyncio.sleep(0.3)
        await fake_tv.start(token)

    with patch("custom_components.habrew.messages.RETRY_DELAYS", (0.2,) * 100):
        with _power("on"):
            start = hass.async_create_task(later())
            await hass.services.async_call("notify", ACTION, {"message": "NT"}, blocking=True)
            await start
        assert (await fake_tv.shown())["message"] == "NT"

        await fake_tv.stop()
        with _power("standby") as asked, pytest.raises(HomeAssistantError) as err:  # does not wait for a TV that is off
            await hass.services.async_call("notify", ACTION, {"message": "x"}, blocking=True)
        assert err.value.translation_key == "messages_unreachable" and asked.call_count == 1
    with (
        patch("custom_components.habrew.messages.RETRY_DELAYS", (0.01, 0.01)),
        _power("on") as asked,
        pytest.raises(HomeAssistantError),
    ):
        await hass.services.async_call("notify", ACTION, {"message": "x"}, blocking=True)
    assert asked.call_count == 2


async def test_message_sent_twice_is_shown_once(hass: HomeAssistant, setup, fake_tv, hass_ws_client) -> None:  # noqa: F811
    entry, _ = setup
    await _add(hass, await hass_ws_client(hass), entry)
    await fake_tv.start(entry.runtime_data.messages_token)
    messages = entry.runtime_data.messages
    for _ in range(200):
        if await messages.async_health():
            break
        await asyncio.sleep(0.1)
    for ident in ("a", "a", "b"):
        assert (await messages._post("/notify", {"id": ident, "message": ident}))[0] == 200
    assert [(await fake_tv.shown())["message"] for _ in range(2)] == ["a", "b"]
    assert (await messages.async_health())["count"] == 2


SELECT = "select.m70_app_opened_at_power_on"
SWITCH = "switch.m70_return_to_power_on_app"


async def test_choose_the_app_to_open(hass: HomeAssistant, setup, fake_tv, hass_ws_client) -> None:  # noqa: F811
    entry, _ = setup
    client = await hass_ws_client(hass)
    assert hass.states.get(SELECT) is None
    sid = (await _add(hass, client, entry))["result"]["subentry_id"]
    coordinator = entry.runtime_data
    state = hass.states.get(SELECT)
    assert state.state == "none" and state.attributes["options"] == ["none", "Nuvio TV"]

    # chosen while the TV is off: kept, the TV gets it when it turns on
    await hass.services.async_call(
        "select", "select_option", {"entity_id": SELECT, "option": "Nuvio TV"}, blocking=True
    )
    state = hass.states.get(SELECT)
    assert state.state == "Nuvio TV" and state.attributes["on_tv"] is False
    await fake_tv.start(coordinator.messages_token)
    for _ in range(200):
        if await coordinator.messages.async_health():
            break
        await asyncio.sleep(0.1)
    with (
        patch("custom_components.habrew.active_app.TizenRest.power_state", AsyncMock(return_value="on")),
        patch("custom_components.habrew.active_app.TizenRest.app_status", AsyncMock(return_value=None)),
    ):
        await coordinator.active_apps.async_refresh()
        await hass.async_block_till_done(wait_background_tasks=True)
    assert (await coordinator.messages.async_health())["power_on"]["app"] == "NuvioTV001.NuvioTV"
    assert hass.states.get(SELECT).attributes["on_tv"] is True

    assert hass.states.get(SWITCH).state == "off"
    await hass.services.async_call("switch", "turn_on", {"entity_id": SWITCH}, blocking=True)
    assert hass.states.get(SWITCH).state == "on" and hass.states.get(SELECT).state == "Nuvio TV"
    assert (await coordinator.messages.async_health())["power_on"]["return_to_app"] is True

    # the panel changes the same thing, the choice survives a reload
    overview = await _ws(client, type="habrew/overview")
    app = next(a for a in overview["result"]["tvs"][0]["apps"] if a["subentry_id"] == sid)
    assert (app["power_on_app"], app["return_to_app"]) == ("app1", True)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(SELECT).state == "Nuvio TV" and hass.states.get(SWITCH).state == "on"
    update = {"type": "habrew/app/update", "entry_id": entry.entry_id}
    result = await _ws(client, **update, subentry_id=sid, power_on_app=None)
    assert result["success"], result
    assert hass.states.get(SELECT).state == "none"
    assert (await entry.runtime_data.messages.async_health())["power_on"]["app"] is None
    for target, chosen in (("app1", "app1"), (sid, sid)):
        result = await _ws(client, **update, subentry_id=target, power_on_app=chosen)
        assert result["error"]["code"] == "not_supported"

    result = await _ws(client, **update, subentry_id=sid, return_to_app=False)
    assert result["success"] and hass.states.get(SWITCH).state == "off"

    # older versions of the app on the TV
    old = {"version": "1.1.0", "power_on": {"app": None, "other_apps": ["NuvioTV001.NuvioTV"]}}
    with patch.object(entry.runtime_data.messages, "async_health", AsyncMock(return_value=old)):
        await entry.runtime_data.messages.async_sync()
        assert entry.runtime_data.messages.power_on["app"] is None
        with pytest.raises(HomeAssistantError) as err:
            await hass.services.async_call("switch", "turn_on", {"entity_id": SWITCH}, blocking=True)
    assert err.value.translation_key == "messages_outdated"
    with patch.object(entry.runtime_data.messages, "async_health", AsyncMock(return_value={"version": "1.0.0"})):
        result = await _ws(client, **update, subentry_id=sid, power_on_app="app1")
    assert result["error"]["code"] == "messages_outdated"


async def test_youtube_is_asked_by_home_assistant(hass: HomeAssistant, setup, fake_tv, hass_ws_client) -> None:  # noqa: F811
    """The TV does not tell its own apps whether YouTube is open."""
    entry, _ = setup
    client = await hass_ws_client(hass)
    sid = (await _add(hass, client, entry))["result"]["subentry_id"]
    coordinator, messages, watch = (c := entry.runtime_data), c.messages, c.messages.youtube
    dial = {"state": "running", "asked": 0}

    async def handle(request: web.Request) -> web.Response:
        dial["asked"] += 1
        if request.path != "/ws/apps/YouTube":  # an older TV
            return web.Response(status=404)
        return web.Response(text=f"<service><name>YouTube</name><state>{dial['state']}</state></service>")

    app = web.Application()
    app.router.add_get("/{path:.*}", handle)
    async with TestServer(app, host="127.0.0.1") as server:
        with patch("custom_components.habrew.youtube.DIAL_PORT", server.port):
            coordinator.active_apps.data = ActiveApps(reachable=True)
            await watch._async_tick()
            assert dial["asked"] == 0  # not wanted

            update = {"type": "habrew/app/update", "entry_id": entry.entry_id, "subentry_id": sid}
            assert (await _ws(client, **update, power_on_app="app1", return_to_app=True))["success"]
            await fake_tv.start(coordinator.messages_token)
            for _ in range(200):
                if await messages.async_health():
                    break
                await asyncio.sleep(0.1)
            await messages.async_sync()
            assert messages.wants_youtube

            async def told() -> bool | None:
                await watch._async_tick()
                return (await messages.async_health())["power_on"]["youtube_open"]

            assert await told() is True
            dial["state"] = "stopped"
            assert await told() is False
            asked = dial["asked"]
            with patch.object(messages, "_post") as post:  # nothing new, nothing sent
                await watch._async_tick()
            assert dial["asked"] == asked + 1 and not post.called

            # the TV restarted the app: it is told again
            await fake_tv.stop()
            await fake_tv.start(coordinator.messages_token)
            for _ in range(200):
                if await messages.async_health():
                    break
                await asyncio.sleep(0.1)
            await messages.async_sync()
            assert await told() is False

            coordinator.active_apps.data = ActiveApps()  # TV off
            asked = dial["asked"]
            await watch._async_tick()
            assert dial["asked"] == asked
    assert await watch.async_is_open() is None  # nothing answers


async def test_the_tv_is_told_what_is_on_screen(hass: HomeAssistant, setup, hass_ws_client) -> None:  # noqa: F811
    """An app that comes back from the background does not start, so the TV does not notice it."""
    entry, _ = setup
    client = await hass_ws_client(hass)
    hass.config_entries.async_update_subentry(
        entry, entry.subentries["app1"], data={**entry.subentries["app1"].data, "playback": True}
    )
    await hass.async_block_till_done()
    sid = (await _add(hass, client, entry))["result"]["subentry_id"]
    messages, playback = entry.runtime_data.messages, entry.runtime_data.playback
    info = {"app": None, "return_to_app": True, "on_screen": "HavenHome1.Haven", "shown": None}
    health = AsyncMock(return_value={"version": "1.2.5", "power_on": info})
    post = AsyncMock(return_value=(200, ""))

    def told() -> list[str]:
        calls = [c.args[1]["app"] for c in post.call_args_list if c.args[0] == "/front"]
        post.reset_mock()
        return calls

    with patch.object(messages, "async_health", health), patch.object(messages, "_post", post):
        await messages.async_sync()
        playback.async_report("app1", {"state": "idle"})
        await hass.async_block_till_done(wait_background_tasks=True)
        assert told() == []  # returning is turned off

        update = {"type": "habrew/app/update", "entry_id": entry.entry_id, "subentry_id": sid}
        assert (await _ws(client, **update, power_on_app="app1", return_to_app=True))["success"]
        assert told() == ["NuvioTV001.NuvioTV"]  # the poll sees that the TV is wrong
        info["on_screen"] = "NuvioTV001.NuvioTV"
        await messages.async_sync()
        assert told() == []

        playback.async_report("app1", {"state": "off", "closed_by": "exit"})
        await hass.async_block_till_done(wait_background_tasks=True)
        assert told() == []
        for state in ("idle", "playing", "paused"):  # told once, at once
            playback.async_report("app1", {"state": state})
        await hass.async_block_till_done(wait_background_tasks=True)
        assert told() == ["NuvioTV001.NuvioTV"]

        # left with Back: told too, but only to a version that understands it
        playback.async_report("app1", {"state": "off", "closed_by": "exit"})
        await hass.async_block_till_done(wait_background_tasks=True)
        assert post.call_args_list == []
        info["exited"] = None  # 1.2.6
        info["on_screen"] = "HavenHome1.Haven"
        await messages.async_sync()
        for closed_by, expected in (("hidden", []), ("exit", [{"app": "NuvioTV001.NuvioTV", "closed": True}])):
            playback.async_report("app1", {"state": "idle"})
            await hass.async_block_till_done(wait_background_tasks=True)
            post.reset_mock()
            for _ in range(2):  # said twice, told once
                playback.async_report("app1", {"state": "off", "closed_by": closed_by})
            await hass.async_block_till_done(wait_background_tasks=True)
            assert [c.args[1] for c in post.call_args_list] == expected
        post.reset_mock()

        post.side_effect = TimeoutError
        await messages.async_tell_front("NuvioTV001.NuvioTV")  # quiet
        post.side_effect = None
        told()
        del info["shown"]  # 1.2.4 does not take it
        info["on_screen"] = "HavenHome1.Haven"
        await messages.async_sync()
        assert told() == []


async def test_opening_the_app_on_the_tv(tmp_path) -> None:
    """The service on a simulated TV: when it opens the app and, more importantly, when it does not."""
    if shutil.which("node") is None:
        pytest.skip("needs Node.js")
    with zipfile.ZipFile(io.BytesIO(build_messages_app("t"))) as zf:
        (tmp_path / "service.js").write_bytes(zf.read("service/service.js"))
    (tmp_path / "tv").mkdir()
    process = await asyncio.create_subprocess_exec(
        "node",
        str(MESSAGES_DIR.parents[4] / "tests" / "power_on_harness.js"),
        str(tmp_path / "service.js"),
        str(tmp_path / "tv"),
        stdout=asyncio.subprocess.PIPE,
    )
    out, _ = await asyncio.wait_for(process.communicate(), 60)
    results = json.loads(out)
    haven = "HavenHome1.Haven"
    assert {name: r["launches"] for name, r in results.items()} == {
        "chosen while watching": [],
        "restarted while watching": [],
        "standby": [haven],
        "standby without the API": [],
        "suspended": [haven],
        "suspended, service restarted": [haven],
        "standby, service restarted": [haven],
        "standby, service back much later": [],
        "started": [haven],
        "started slowly": [haven],
        "started slowly, app open": [],
        "service first run late": [],
        "refused at first": [f"rest:{haven}"],
        "only the API may open apps": [f"rest:{haven}"],
        "never opens": [],
        "turned off again": [],
        "back: chosen": [haven],  # the TV was in standby before
        "back: app closed": [haven],
        "back: app opened right after the chosen one": [haven, haven],
        "back: the app itself closed": [],
        "back: another app instead": [],
        "back: background app stopped": [],
        "back: something plays": [],
        "back: service restarted meanwhile": [haven],
        "back: YouTube": [haven],
        "back: YouTube, service restarted meanwhile": [haven],
        "back: YouTube still open": [],
        "back: from the background": [haven, haven],
        "back: from the background at once": [haven, haven],
        "back: from the background, service restarted meanwhile": [haven, haven],
        "back: from the background, not told": [haven],
        "back: from the background, then another app": [haven],
        "back: told about a closed app": [haven],
        "back: left before the first look": [haven, haven],
        "back: left before the first look, not told": [haven],
        "back: left before the first look, ends slowly": [haven, haven],
        "back: left, another app opened": [haven],
        "back: left and told": [haven, haven],
        "back: told, but still runs": [haven],
        "playing": [],
        "paused": [],
        "no video": [],
        "back: standby": [haven],
        "back: started": [haven],
        "nothing chosen": [],
    }
    assert results["back: another app instead"]["power_on"]["on_screen"] == "bbbbbbbbbb.Tv"
    assert results["back: told about a closed app"]["power_on"]["on_screen"] == haven
    assert results["back: app closed"]["power_on"]["result"]["reason"] == "closed"
    states = {name: results[name]["power_on"]["playback"]["state"] for name in ("playing", "paused", "no video")}
    assert states == {"playing": "playing", "paused": "paused", "no video": "none"}
    assert results["playing"]["power_on"]["playback"]["line"] == "sdp_ovde"
    # the choice survives a restart of the TV
    assert any("settings read from" in e for e in results["started"]["power_on"]["events"])
    info = results["chosen while watching"]["power_on"]
    assert (info["app"], info["other_apps"], info["saved"], info["tracking"]) == (
        haven,
        ["NuvioTV001.NuvioTV"],
        True,
        True,
    )
    assert "already open" in results["started slowly, app open"]["power_on"]["result"]["detail"]
    assert results["never opens"]["power_on"]["result"]["opened"] is False
