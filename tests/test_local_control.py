"""Local control of a Samsung TV: pairing in the options, the connection of the TV, entities, giving it back."""

from __future__ import annotations

import asyncio
import json
import ssl
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from aiosamstream import ocf
from aiosamstream.exceptions import OcfOnboardError, OcfTvOwnedError
from aiosamstream.ocf import cbor
from aiosamstream.ocf.coap_tcp import CHANGED, CONTENT, GET, OBSERVE, POST, FrameReader, Message, encode, path_options
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.requirements import RequirementsNotFound

from custom_components.habrew import local_control
from custom_components.habrew.const import DOMAIN
from custom_components.habrew.diagnostics import async_get_config_entry_diagnostics
from custom_components.habrew.drivers.base import DeviceError

from .test_update import setup  # noqa: F401  (fixture)

TV = "x.com.samsung.tv."
DEVICE_ID = "a63c3d4d-5237-a426-7130-9d7e14d09624"
FOUND = (39231, DEVICE_ID)
SWITCH, SCREEN, SOURCE = "/sec/tv/switch/binary", "/sec/tv/contentinfo", "/sec/tv/inputsource"


def modes(current: str, **choices: str) -> dict:
    return {
        f"{TV}currentMode": current,
        f"{TV}supportedModes": [{f"{TV}id": ident, f"{TV}name": name} for ident, name in choices.items()],
    }


class FakeTv:
    """Connects like a TV: signs in, answers reads and takes commands (with 4.00, as Samsung does)."""

    def __init__(self) -> None:
        self.bodies = {
            SCREEN: {f"{TV}input": "webapp", f"{TV}title": "YouTube", f"{TV}subtitle": "tUb3Xq7Lm9.Tube"},
            SOURCE: modes("dtv", dtv="TV", HDMI1="PC", HDMI2="PC"),
            "/sec/tv/audio": {"volume": 11, "mute": False},
            SWITCH: {"value": True},
        }
        self.log_code("DS00-1")
        self.commands: list[tuple[str, dict]] = []
        self.asked: list[str] = []
        self.observed: dict[str, bytes] = {}
        self.react: dict[str, Callable[[dict], None]] = {}  # what the TV does with a command
        self.answers: dict[str, dict] = {}  # what it says to a command
        self.owner: dict | None = None  # what pairing wrote to the TV
        self.writer: asyncio.StreamWriter | None = None

    def log_code(self, code: str) -> None:
        log = json.dumps({"last_error_code": code, "online_status": "online"})
        self.bodies[local_control.TV_LOG] = {"x.com.samsung.devicelog.connectioninfo": log}

    def own(self, _host: str, pin: str, **kwargs) -> SimpleNamespace:
        """Stands in for ``onboard_tv``."""
        if pin != "12345678":
            raise OcfOnboardError("no server Finished from the TV")
        self.owner = kwargs
        return SimpleNamespace(owner_psk_hex="ab" * 16, secure_port=39231, device_uuid=DEVICE_ID, obt_uuid="o")

    async def connect(self) -> None:
        address, port = self.owner["cis"].removeprefix("coaps+tcp://").split(":")
        assert address == "127.0.0.1"
        context = await asyncio.to_thread(ssl.create_default_context, cadata=self.owner["ca_der"])
        context.check_hostname = False
        reader, self.writer = await asyncio.open_connection(address, int(port), ssl=context)
        self.replies: asyncio.Queue[Message] = asyncio.Queue()
        self.task = asyncio.create_task(self._read(reader))
        for path in ("/oic/account", "/oic/account/session"):
            body = {"di": DEVICE_ID, "uid": "u", "accesstoken": self.owner["access_token"], "login": True}
            self.writer.write(encode(Message(POST, b"\x07", tuple(path_options(path)), cbor.dumps(body))))
            assert (await asyncio.wait_for(self.replies.get(), 5)).code == CHANGED

    async def _read(self, reader: asyncio.StreamReader) -> None:
        frames = FrameReader()
        while chunk := await reader.read(65536):
            for message in frames.feed(chunk):
                if message.code >= 0xE0:
                    continue
                if message.code >= 0x40:
                    self.replies.put_nowait(message)
                elif message.code == POST:
                    self.commands.append((message.path, cbor.loads(message.payload)))
                    if (react := self.react.get(message.path)) is not None:
                        react(self.commands[-1][1])
                    answer = self.answers.get(message.path)
                    self.writer.write(encode(Message(0x80, message.token, (), cbor.dumps(answer) if answer else b"")))
                elif message.code == GET:
                    self.asked.append(message.path)
                    self.observed[message.path] = message.token
                    if (body := self.bodies.get(message.path)) is None:
                        self.writer.write(encode(Message(0x84, message.token)))
                    else:
                        self._say(message.token, body)

    def _say(self, token: bytes, body: dict) -> None:
        self.writer.write(encode(Message(CONTENT, token, ((OBSERVE, b"\x01"),), cbor.dumps(body))))

    def report(self, path: str, body: dict) -> None:
        """A change, pushed by the TV."""
        self.bodies[path] = body
        self._say(self.observed[path], body)

    async def leave(self) -> None:
        if self.writer is not None:
            self.writer.close()
            self.task.cancel()
            self.writer = None


async def until(hass: HomeAssistant, check) -> None:
    async with asyncio.timeout(10):
        while not check():
            await asyncio.sleep(0.02)
            await hass.async_block_till_done()


@pytest.fixture
async def fake(hass: HomeAssistant, socket_enabled, unused_tcp_port_factory):
    """The TV and the blocking functions of the library that talk to it over UDP."""
    fake = FakeTv()
    lib = SimpleNamespace(
        discover=lambda _host: FOUND, trigger_pin=lambda _host: None, onboard_tv=fake.own, released=[], reset=[]
    )
    with (
        patch.object(local_control, "PORT", unused_tcp_port_factory()),
        patch.object(local_control, "DIAL_IN_TIMEOUT", 3),
        patch.object(local_control, "RESET_SETTLE", 0),
        patch.object(local_control, "HOLD_TIME", 0.2),
        patch.object(local_control, "COME_BACK", 0.3),
        patch.object(local_control, "CONNECT_WAIT", 0.5),
        patch.object(local_control.network, "async_get_source_ip", AsyncMock(return_value="127.0.0.1")),
        patch.object(ocf, "discover", lambda host: lib.discover(host)),
        patch.object(ocf, "trigger_pin", lambda host: lib.trigger_pin(host)),
        patch.object(ocf, "onboard_tv", lambda *args, **kwargs: lib.onboard_tv(*args, **kwargs)),
        patch.object(ocf, "release_tv", lambda *args: lib.released.append(args)),
        patch.object(ocf, "reset_tv", lambda host: lib.reset.append(host)),
        patch("custom_components.habrew.active_app.TizenRest.power_state", AsyncMock(return_value="on")) as power,
        patch("custom_components.habrew.active_app.TizenRest.app_status", AsyncMock(return_value=None)),
    ):
        fake.lib, fake.power = lib, power
        yield fake
        await fake.leave()
        await local_control.get_cloud(hass).async_stop()


async def start_flow(hass: HomeAssistant, entry, *steps: str) -> dict:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    for step in ("local_control", *steps):
        result = await choose(hass, result, step)
    return result


async def choose(hass: HomeAssistant, result: dict, step: str) -> dict:
    return await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": step})


async def submit(hass: HomeAssistant, result: dict, **data) -> dict:
    return await hass.config_entries.options.async_configure(result["flow_id"], data)


async def finish(hass: HomeAssistant, result: dict) -> dict:
    """Wait for the progress step."""
    async with asyncio.timeout(20):
        while result["type"] in ("progress", "progress_done"):
            await asyncio.sleep(0.05)
            result = await hass.config_entries.options.async_configure(result["flow_id"])
    return result


async def pair(hass: HomeAssistant, entry, fake: FakeTv) -> None:
    result = await submit(hass, await start_flow(hass, entry, "local_pair"))
    result = await submit(hass, result, pin="1234 5678")
    assert result["type"] == "progress"
    async with asyncio.timeout(10):
        while fake.owner is None:
            await asyncio.sleep(0.02)
    await fake.connect()
    result = await finish(hass, result)
    assert result["type"] == "create_entry", result
    await hass.async_block_till_done()


def entity(hass: HomeAssistant, entry, key: str, domain: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_local_{key}")


async def test_nothing_happens_without_it(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    """Off by default: no library, no server, no entities."""
    entry, _ = setup
    assert not entry.runtime_data.local.enabled
    assert entity(hass, entry, "power", "binary_sensor") is None
    assert local_control.DATA_CLOUD not in hass.data[DOMAIN]
    assert "local_control" not in (await async_get_config_entry_diagnostics(hass, entry))


async def test_check_changes_nothing(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    entry, _ = setup

    def answer(**body):
        return patch(
            "aiosamstream.ocf.onboard._plain_request",
            lambda host, href, code: SimpleNamespace(payload=cbor.dumps(body)) if href.endswith("doxm") else None,
        )

    nobody = "00000000-0000-0000-0000-000000000000"
    with patch.object(ocf, "trigger_pin", side_effect=AssertionError), patch.object(ocf, "onboard_tv", None):
        for body, step in (
            ({"owned": False, "devowneruuid": nobody}, "local_free"),
            ({"owned": True, "devowneruuid": nobody}, "local_owned"),
            ({"owned": False, "devowneruuid": DEVICE_ID}, "local_owned"),
        ):
            with answer(**body):
                assert (await start_flow(hass, entry, "local_check"))["step_id"] == step
        with patch("aiosamstream.ocf.onboard._plain_request", return_value=None):
            assert (await start_flow(hass, entry, "local_check"))["step_id"] == "local_silent"
        fake.lib.discover = lambda _host: (_ for _ in ()).throw(OcfOnboardError("no answer"))
        result = await start_flow(hass, entry, "local_check")
        assert (result["step_id"], result["description_placeholders"]["error"]) == ("local_silent", "no answer")
    assert not fake.lib.released and not fake.lib.reset
    assert local_control.get_cloud(hass)._server is None


async def test_pair_and_use(hass: HomeAssistant, setup, fake, hass_storage) -> None:  # noqa: F811
    entry, _ = setup
    await pair(hass, entry, fake)
    assert entry.options == {"local_control": True}

    # the TV stayed connected while the entry was reloaded
    local = entry.runtime_data.local
    assert local.connected and local.journal[0]["event"] == "connected"
    screen = entity(hass, entry, "on_screen", "sensor")
    await until(hass, lambda: hass.states.get(screen).state == "YouTube")
    assert hass.states.get(screen).attributes["app_id"] == "tUb3Xq7Lm9.Tube"
    assert hass.states.get(screen).attributes["volume"] == 11
    assert hass.states.get(entity(hass, entry, "power", "binary_sensor")).state == "on"
    assert hass.states.get(entity(hass, entry, "connected", "binary_sensor")).state == "on"

    # an input, told apart although two have the same name
    source = entity(hass, entry, "input", "select")
    assert hass.states.get(source).attributes["options"] == ["TV", "PC", "PC (HDMI2)"]
    await hass.services.async_call("select", "select_option", {"entity_id": source, "option": "PC"}, blocking=True)
    assert fake.commands == [(SOURCE, {f"{TV}currentMode": "HDMI1"})]
    fake.report(SOURCE, modes("HDMI1", dtv="TV", HDMI1="PC", HDMI2="PC"))
    fake.report(SCREEN, {f"{TV}input": "hdmi", f"{TV}title": "HDMI 1"})
    await until(hass, lambda: hass.states.get(screen).state == "PC")
    assert hass.states.get(source).state == "PC"
    # the TV did not report its picture modes
    assert entity(hass, entry, "picture_mode", "select") is None
    fake.bodies["/sec/tv/mode/picture"] = modes("modeMovie", modeMovie="Movie", modeEco="Eco")
    fake.report("/sec/tv/mode/picture", fake.bodies["/sec/tv/mode/picture"])
    await until(hass, lambda: entity(hass, entry, "picture_mode", "select") is not None)
    picture = entity(hass, entry, "picture_mode", "select")
    assert hass.states.get(picture).state == "Movie"

    # the TV does not report a change of the mode, so it is asked
    path, asked = "/sec/tv/mode/picture", len(fake.asked)
    fake.react[path] = lambda body: fake.bodies[path].update(body)
    with patch.object(local_control, "READ_BACK", (0.01, 60)):
        option = next(name for name in hass.states.get(picture).attributes["options"] if name != "Movie")
        await hass.services.async_call(
            "select", "select_option", {"entity_id": picture, "option": option}, blocking=True
        )
    assert hass.states.get(picture).state == option and path in fake.asked[asked:]

    fake.report(SWITCH, {"value": False})
    await until(hass, lambda: hass.states.get(screen).state == "off")
    assert hass.states.get(source).state == "unavailable"

    # secrets stay in the storage
    stored = hass_storage["habrew.local_control"]["data"]
    assert stored["tvs"][entry.entry_id]["owner_psk"] == "ab" * 16
    text = json.dumps(await async_get_config_entry_diagnostics(hass, entry), default=str)
    assert '"journal"' in text
    for secret in ("ab" * 16, fake.owner["access_token"], "PRIVATE KEY", stored["owner_uuid"]):
        assert secret not in text

    await fake.leave()
    await until(hass, lambda: hass.states.get(screen).state == "unavailable")
    assert hass.states.get(entity(hass, entry, "connected", "binary_sensor")).state == "off"
    with pytest.raises(HomeAssistantError):
        await local.async_command("select_input", "dtv")
    await fake.connect()  # it comes back by itself
    await until(hass, lambda: hass.states.get(entity(hass, entry, "connected", "binary_sensor")).state == "on")


async def test_other_settings_keep_it(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    entry, _ = setup
    await pair(hass, entry, fake)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await submit(hass, await choose(hass, result, "settings"), wake_method="none", wake_timeout=60)
    await hass.async_block_till_done()
    assert entry.options["local_control"] is True and entry.options["wake_method"] == "none"
    assert entry.runtime_data.local.connected


async def test_standby_is_left_alone(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    """In standby the TV is asked nothing, also when it connects again; afterwards its state is read."""
    entry, _ = setup
    await pair(hass, entry, fake)
    local, apps = entry.runtime_data.local, entry.runtime_data.active_apps
    await until(hass, lambda: SWITCH in fake.asked)

    fake.power.return_value = "standby"
    await apps.async_refresh()
    assert local._device.quiet
    await fake.leave()
    await until(hass, lambda: not local.connected)
    fake.asked.clear()
    with patch("aiosamstream.ocf.cloud.READ_INTERVAL", 0):
        await fake.connect()
        await until(hass, lambda: local.connected)
        await asyncio.sleep(0.2)
        assert fake.asked == []

        fake.power.return_value = "on"
        await apps.async_refresh()
        await until(hass, lambda: SWITCH in fake.asked)


async def test_media_player_controls_the_tv(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    entry, _ = setup
    await pair(hass, entry, fake)
    local, player = entry.runtime_data.local, "media_player.m70"
    await until(hass, lambda: hass.states.get(player).attributes.get("volume_level") == 0.11)
    audio = "/sec/tv/audio"

    async def call(action: str, **data) -> list:
        fake.commands.clear()
        await hass.services.async_call("media_player", action, {"entity_id": player, **data}, blocking=True)
        return fake.commands

    state = hass.states.get(player)
    assert state.state == "idle" and state.attributes["is_volume_muted"] is False
    assert state.attributes["source"] == "YouTube" and state.attributes["app_id"] == "tUb3Xq7Lm9.Tube"
    assert state.attributes["source_list"] == ["Nuvio TV", "TV", "PC", "PC (HDMI2)"]

    # volume: a step counts from what the TV has now
    assert await call("volume_set", volume_level=0.2) == [(audio, {"volume": 20})]
    assert hass.states.get(player).attributes["volume_level"] == 0.2
    assert await call("volume_up") == [(audio, {"volume": 21})]
    local._volume_at = float("-inf")
    fake.bodies[audio] = {"volume": 5, "mute": False}  # by the remote
    assert await call("volume_down") == [(audio, {"volume": 4})]
    assert await call("volume_mute", is_volume_muted=True) == [(audio, {"mute": True})]
    assert hass.states.get(player).attributes["is_volume_muted"] is True

    # keys
    remote = "/sec/tv/remotecontrol"

    def tap(key: str) -> tuple:
        return remote, {f"{TV}keyvalue": key, f"{TV}keystatus": "pressAndRelease"}

    refusal = {"controlResponse": {"result": False, "errorCode": "unavailable", "description": "App is not installed"}}
    keys = {"media_content_type": "send_key", "media_content_id": "KEY_DOWN+key_enter"}
    assert await call("play_media", **keys) == [tap("KEY_DOWN"), tap("KEY_OK")]
    held = await call("play_media", **{**keys, "media_content_id": "KEY_ENTER"}, extra={"hold": 0.01})
    assert [body[f"{TV}keystatus"] for _, body in held] == ["press", "release"]
    with pytest.raises(ServiceValidationError):
        await call("play_media", **keys, extra={"hold": "long"})
    fake.answers[remote] = refusal
    with pytest.raises(HomeAssistantError, match="not installed"):
        await call("play_media", **keys)
    for wrong in (
        {"media_content_type": "send_key", "media_content_id": "HOME"},
        {**keys, "media_content_type": "url"},
    ):
        with pytest.raises(ServiceValidationError):
            await call("play_media", **wrong)

    # text: only into an open keyboard; the Enter after it closes the keyboard, any other is a key
    ime, event = "/sec/tv/ime", f"{TV}keyboardEventType"
    text = {"media_content_type": "send_text", "media_content_id": "Pelíšky"}
    fake.answers.clear()
    fake.bodies[ime] = {event: "hideKeyboard"}
    with pytest.raises(HomeAssistantError, match="not open"):
        await call("play_media", **text)
    assert fake.commands == []
    fake.bodies[ime] = {event: "showKeyboard"}
    assert await call("play_media", **text) == [(ime, {f"{TV}text": "Pelíšky"})]
    assert await call("play_media", **{**text, "media_content_id": ""}) == [(ime, {f"{TV}text": ""})]
    enter = {"media_content_type": "send_key", "media_content_id": "KEY_ENTER"}
    assert await call("play_media", **enter) == [tap("KEY_RETURN")]
    assert await call("play_media", **enter) == [tap("KEY_OK")]
    # letter by letter: what comes while the TV is busy is sent at once, before the Enter
    fake.commands.clear()
    letters = [{**text, "media_content_id": "Pelíšky"[:count]} for count in range(1, 8)]
    async with asyncio.TaskGroup() as group:
        for data in (*letters, enter):
            group.create_task(
                hass.services.async_call("media_player", "play_media", {"entity_id": player, **data}, blocking=True)
            )
            await asyncio.sleep(0)
    typed = [body[f"{TV}text"] for path, body in fake.commands if path == ime]
    assert typed[-1] == "Pelíšky" and len(typed) <= 2 and fake.commands[-1] == tap("KEY_RETURN")

    await call("play_media", **text)
    asked = fake.asked.count(ime)
    await call("play_media", **text)
    assert fake.asked.count(ime) == asked  # it was open a moment ago
    fake.bodies[ime] = {event: "hideKeyboard"}
    assert await call("play_media", **enter) == [tap("KEY_OK")]
    local._closed_at = local._text_at = float("-inf")
    with pytest.raises(HomeAssistantError, match="not open"):
        await call("play_media", **text)
    assert await call("play_media", **text) == []  # said a moment ago

    # an app: over local control, else over Developer Mode
    def show(body: dict) -> None:
        fake.report(SCREEN, {f"{TV}input": "webapp", f"{TV}title": "Nuvio", f"{TV}subtitle": body[f"{TV}targetAppId"]})

    active = "sensor.m70_active_app"
    assert hass.states.get(active).state == "other"
    with patch.object(entry.runtime_data, "async_launch", AsyncMock()) as launch:
        fake.react["/sec/tv/launchapp"] = show
        assert await call("select_source", source="Nuvio TV") == [
            ("/sec/tv/launchapp", {f"{TV}targetAppId": "NuvioTV001.NuvioTV"})
        ]
        launch.assert_not_awaited()
        await hass.async_block_till_done()
        assert hass.states.get(active).state == hass.states.get(player).attributes["source"] == "Nuvio TV"
        fake.react.clear()
        with patch.object(local_control, "REACTION", 0.1):
            await call("play_media", media_content_type="app", media_content_id="tUb3Xq7Lm9.Tube")
        launch.assert_awaited_once_with("tUb3Xq7Lm9.Tube")
        # a refusal is not waited for
        launch.reset_mock()
        fake.answers["/sec/tv/launchapp"] = refusal
        with patch.object(local_control, "REACTION", 60):
            await call("play_media", media_content_type="app", media_content_id="tUb3Xq7Lm9.Tube")
        launch.assert_awaited_once_with("tUb3Xq7Lm9.Tube")
    assert await call("select_source", source="PC") == [(SOURCE, {f"{TV}currentMode": "HDMI1"})]
    with pytest.raises(ServiceValidationError):
        await call("select_source", source="Kodi")


async def test_media_player_power(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    entry, _ = setup
    await pair(hass, entry, fake)
    local, player = entry.runtime_data.local, "media_player.m70"
    await until(hass, lambda: local.power and SWITCH in fake.observed)

    async def call(action: str) -> list:
        fake.commands.clear()
        await hass.services.async_call("media_player", action, {"entity_id": player}, blocking=True)
        await hass.async_block_till_done()
        return fake.commands

    def how() -> str:
        return local.journal[-1]["detail"]

    fake.react[SWITCH] = lambda body: fake.report(SWITCH, body)
    assert await call("turn_off") == [(SWITCH, {"value": False})]
    assert hass.states.get(player).state == hass.states.get("sensor.m70_active_app").state == "off"
    assert how() == "by the switch"
    assert await call("turn_off") == []
    assert await call("turn_on") == [(SWITCH, {"value": True})]
    assert hass.states.get(player).state == "idle" and how() == "by the switch"

    # idle is not off
    assert hass.states.get(player).state == "idle"
    assert await call("toggle") == [(SWITCH, {"value": False})]
    assert await call("toggle") == [(SWITCH, {"value": True})]

    # a TV that lost its connection is waited for
    await entry.runtime_data.active_apps.async_refresh()  # its REST API says on
    await fake.leave()
    await until(hass, lambda: not local.connected)
    with patch.object(local_control, "REDIAL", 0.1), pytest.raises(HomeAssistantError):
        await call("turn_off")
    turned_off = hass.async_create_task(call("turn_off"))
    await fake.connect()
    assert (SWITCH, {"value": False}) in await turned_off and how() == "by the switch"
    await call("turn_on")

    with patch.object(local_control, "REACTION", 0.1), patch.object(local_control, "WAKE_TIME", 0.1):
        # the switch does nothing: the power key
        fake.react = {"/sec/tv/remotecontrol": lambda _body: fake.report(SWITCH, {"value": False})}
        assert [path for path, _ in await call("turn_off")] == [SWITCH, "/sec/tv/remotecontrol"]
        assert how() == "by the power key"

        # Wake-on-LAN, with the address the TV told
        with pytest.raises(HomeAssistantError):
            await call("turn_on")
        entry.runtime_data.active_apps.rest.mac = "cc:20:ac:00:00:01"
        loop = asyncio.get_running_loop()

        def wake(mac: str, broadcast: str) -> None:
            assert (mac, broadcast) == ("CC:20:AC:00:00:01", "255.255.255.255")
            loop.call_soon_threadsafe(fake.report, SWITCH, {"value": True})

        with patch.object(local_control, "send_magic_packet", wake), patch.object(local_control, "WAKE_TIME", 5):
            await call("turn_on")
        assert hass.states.get(player).state == "idle" and how() == "by Wake-on-LAN"


async def test_unplugged_tv_is_off(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    """Without power the TV does not close its connection."""
    entry, _ = setup
    await pair(hass, entry, fake)
    local, apps = entry.runtime_data.local, entry.runtime_data.active_apps
    power, screen = entity(hass, entry, "power", "binary_sensor"), entity(hass, entry, "on_screen", "sensor")
    connected = entity(hass, entry, "connected", "binary_sensor")
    await apps.async_refresh()
    await until(hass, lambda: hass.states.get(screen).state == "YouTube")

    fake.power.side_effect = DeviceError("no answer")
    await apps.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(connected).state == "on" and hass.states.get(power).state == "on"  # may be a hiccup
    await apps.async_refresh()
    await hass.async_block_till_done()
    assert local._device.connected  # as far as the connection knows
    assert [hass.states.get(name).state for name in (connected, power, screen)] == ["off", "off", "off"]

    # plugged in again: on, before it connects, too
    await fake.leave()
    await until(hass, lambda: not local._device.connected)
    fake.power.side_effect = None
    await apps.async_refresh()
    await hass.async_block_till_done()
    assert [hass.states.get(name).state for name in (connected, power, screen)] == ["off", "on", "unavailable"]
    await fake.connect()
    await until(hass, lambda: hass.states.get(screen).state == "YouTube")


async def test_tv_without_rest_api(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    """Its silence there says nothing about local control."""
    entry, _ = setup
    fake.power.side_effect = DeviceError("no answer")
    await pair(hass, entry, fake)
    for _ in range(3):
        await entry.runtime_data.active_apps.async_refresh()
    await hass.async_block_till_done()
    assert not entry.runtime_data.local._device.quiet
    await until(hass, lambda: hass.states.get(entity(hass, entry, "on_screen", "sensor")).state == "YouTube")
    assert hass.states.get(entity(hass, entry, "power", "binary_sensor")).state == "on"


async def test_pairing_goes_wrong(hass: HomeAssistant, setup, fake, hass_storage) -> None:  # noqa: F811
    entry, _ = setup
    cloud = local_control.get_cloud(hass)
    result = await submit(hass, await start_flow(hass, entry, "local_pair"))
    result = await submit(hass, result, pin="12")
    assert result["errors"] == {"pin": "invalid_pin"}

    # a wrong PIN: nothing is kept and the server is gone
    result = await finish(hass, await submit(hass, result, pin="1111"))
    assert (result["type"], result["step_id"]) == ("menu", "local_failed")
    assert not await cloud.async_is_paired(entry.entry_id) and cloud._server is None

    # the TV takes the PIN but never connects: it is given back
    with patch.object(local_control, "DIAL_IN_TIMEOUT", 0.2):
        result = await submit(hass, await choose(hass, result, "local_pair"))
        result = await finish(hass, await submit(hass, result, pin="12345678"))
    assert result["step_id"] == "local_not_connected"
    assert [args[2] for args in fake.lib.released] == ["ab" * 16]
    assert not await cloud.async_is_paired(entry.entry_id) and cloud._server is None
    assert not entry.options


async def test_dialog_closed_while_pairing(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    """The TV may already belong to Home Assistant then: the key must not get lost."""
    entry, _ = setup
    result = await submit(hass, await start_flow(hass, entry, "local_pair"))
    result = await submit(hass, result, pin="12345678")
    hass.config_entries.options.async_abort(result["flow_id"])
    async with asyncio.timeout(10):
        while fake.owner is None:
            await asyncio.sleep(0.02)
    await fake.connect()
    cloud = local_control.get_cloud(hass)
    async with asyncio.timeout(10):
        while not await cloud.async_is_paired(entry.entry_id):
            await asyncio.sleep(0.02)
    await hass.async_block_till_done(wait_background_tasks=True)

    result = await start_flow(hass, entry)
    assert (result["step_id"], result["menu_options"]) == ("local_control_ready", ["local_done", "local_release"])
    assert (await choose(hass, result, "local_done"))["type"] == "create_entry"
    await hass.async_block_till_done()
    assert entry.runtime_data.local.connected


class OwnerSession:
    """What the TV answers to its owner."""

    def __init__(self, on_address=lambda _count: None) -> None:
        self.on_address = on_address
        self.posts: list[tuple[str, dict]] = []
        self.closed = False
        self.setup = "x.com.samsung.provisioning."

    def get(self, href: str) -> dict:
        written = [body for path, body in self.posts if path == "/CoapCloudConfResURI"]
        if href == "/EasySetupResURI":
            return {"ps": 12 if written else 0, "lec": 0, "di": DEVICE_ID}
        if href == "/CoapCloudConfResURI":
            return {"cis": written[-1]["cis"] if written else "", "at": "secret-token"}
        log = f"CE81;samstream926787;MODEL;{DEVICE_ID} 1798644429 CS01,1798644441 CE20-3"
        return {f"{self.setup}tncagreed": False, f"{self.setup}laststatus": log}

    def post(self, href: str, body: dict, query: str | None = None) -> str:
        self.posts.append((href, body))
        if href == "/CoapCloudConfResURI":
            self.on_address(sum(path == href for path, _ in self.posts))
        return "2.04"

    def close(self) -> None:
        self.closed = True

    def open(self, *_owner) -> tuple:
        return self, self


async def test_tv_hangs_up_after_pairing(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    """Pairing says so, keeps the key, and the TV can be connected again without a PIN."""
    entry, _ = setup
    result = await submit(hass, await start_flow(hass, entry, "local_pair"))
    result = await submit(hass, result, pin="12345678")
    async with asyncio.timeout(10):
        while fake.owner is None:
            await asyncio.sleep(0.02)
    cloud = local_control.get_cloud(hass)
    await fake.connect()
    await fake.leave()
    result = await finish(hass, result)
    assert result["step_id"] == "local_unstable"
    assert await cloud.async_is_paired(entry.entry_id) and not fake.lib.released

    # it connects after the second time it gets the address; it is not written again then
    loop = asyncio.get_running_loop()

    def dial(count: int) -> None:
        if count == 2:
            asyncio.run_coroutine_threadsafe(fake.connect(), loop)

    tv = OwnerSession(dial)
    with patch("aiosamstream.ocf.onboard._open_owner", tv.open):
        result = await finish(hass, await choose(hass, result, "local_connect"))
    assert result["type"] == "create_entry", result
    await hass.async_block_till_done()
    addresses = [body for path, body in tv.posts if path == "/CoapCloudConfResURI"]
    assert len(addresses) == 2 and tv.closed
    assert addresses[0]["cis"] == fake.owner["cis"] and addresses[0]["at"] == fake.owner["access_token"]
    assert entry.runtime_data.local.connected
    (said,) = [line["detail"] for line in entry.runtime_data.local.journal if line["event"] == "the TV says"]
    assert said == ("cloud address: none; ps=0; lec=0; tncagreed=False; its log (UTC): 15:27:09 CS01, 15:27:21 CE20-3")

    # connected: only read
    tv = OwnerSession()
    with patch("aiosamstream.ocf.onboard._open_owner", tv.open):
        result = await finish(hass, await start_flow(hass, entry, "local_connect"))
    assert result["type"] == "create_entry" and not tv.posts


async def test_service_of_the_tv_is_off(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    entry, _ = setup
    fake.log_code("DS01-1")
    await pair(hass, entry, fake)
    command = (local_control.TV_SERVICE, {"x.com.samsung.calmconnection.command": "enableThing"})
    assert fake.commands == [command]
    lines = [line["detail"] for line in entry.runtime_data.local.journal if "SmartThings service" in line["event"]]
    assert lines == ["was off (DS01-1), turned on: no answer"]

    # a TV whose service runs is left alone
    fake.commands.clear()
    fake.log_code("DS00-1")
    with patch("aiosamstream.ocf.onboard._open_owner", OwnerSession().open):
        result = await finish(hass, await start_flow(hass, entry, "local_connect"))
    assert result["type"] == "create_entry" and not fake.commands


async def test_tv_forgot_its_owner(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    """It refuses our key: pairing is offered again and the entities follow the new connection."""
    entry, _ = setup
    await pair(hass, entry, fake)
    await fake.leave()
    await until(hass, lambda: not entry.runtime_data.local.connected)
    cloud = local_control.get_cloud(hass)
    refused = OcfOnboardError("no HelloVerifyRequest from the TV")
    with (
        patch("aiosamstream.ocf.onboard._open_owner", side_effect=refused),
        patch.object(cloud, "async_check", AsyncMock(return_value=False)),
    ):
        result = await finish(hass, await start_flow(hass, entry, "local_connect"))
    assert (result["step_id"], result["menu_options"]) == ("local_free", ["local_pair"])
    assert not await cloud.async_is_paired(entry.entry_id)

    fake.owner = None
    result = await submit(hass, await choose(hass, result, "local_pair"))
    result = await submit(hass, result, pin="12345678")
    async with asyncio.timeout(10):
        while fake.owner is None:
            await asyncio.sleep(0.02)
    await fake.connect()
    assert (await finish(hass, result))["type"] == "create_entry"
    await hass.async_block_till_done()
    await until(hass, lambda: entry.runtime_data.local.connected)


async def test_tv_stays_away(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    entry, _ = setup
    await pair(hass, entry, fake)
    await fake.leave()
    await until(hass, lambda: not entry.runtime_data.local.connected)
    cloud = local_control.get_cloud(hass)
    with (
        patch("aiosamstream.ocf.onboard._open_owner", side_effect=OcfOnboardError("no secure port")),
        patch.object(cloud, "async_check", AsyncMock(return_value=True)),
    ):
        result = await finish(hass, await start_flow(hass, entry, "local_connect"))
    assert result["step_id"] == "local_unstable"

    tv = OwnerSession()
    with patch("aiosamstream.ocf.onboard._open_owner", tv.open):
        result = await finish(hass, await choose(hass, result, "local_connect"))
    assert result["step_id"] == "local_unstable" and tv.closed
    journal = hass.states.get(entity(hass, entry, "connected", "binary_sensor")).attributes["journal"]
    before, after = (line["detail"] for line in journal if line["event"] == "the TV says")
    assert before.startswith("cloud address: none; ps=0") and after.startswith("cloud address: ours; ps=12")
    assert "secret-token" not in str(journal) and DEVICE_ID not in str(journal)
    assert await local_control.get_cloud(hass).async_is_paired(entry.entry_id)


async def test_tv_of_somebody_else(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    entry, _ = setup

    def owned(_host: str) -> None:
        raise OcfTvOwnedError("the TV already has an owner")

    fake.lib.trigger_pin = owned
    result = await submit(hass, await start_flow(hass, entry, "local_pair"))
    assert result["step_id"] == "local_owned"
    result = await choose(hass, result, "local_reset")
    assert result["type"] == "form" and not fake.lib.reset  # asks first
    result = await finish(hass, await submit(hass, result))
    assert (result["step_id"], fake.lib.reset) == ("local_free", ["127.0.0.1"])

    with patch.object(ocf, "reset_tv", side_effect=OcfOnboardError("was OK pressed on it?")):
        fake.lib.trigger_pin = owned
        result = await submit(hass, await choose(hass, result, "local_pair"))
        result = await finish(hass, await submit(hass, await choose(hass, result, "local_reset")))
    assert result["step_id"] == "local_reset_failed"


async def test_give_back(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    entry, _ = setup
    await pair(hass, entry, fake)
    cloud = local_control.get_cloud(hass)
    with patch.object(ocf, "release_tv", side_effect=OcfOnboardError("the TV sleeps")):
        result = await submit(hass, await start_flow(hass, entry, "local_release"))
    assert result["step_id"] == "local_release_failed"
    assert await cloud.async_is_paired(entry.entry_id) and entry.options["local_control"]

    result = await submit(hass, await choose(hass, result, "local_release"))
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert "local_control" not in entry.options and len(fake.lib.released) == 1
    assert entity(hass, entry, "power", "binary_sensor") is None
    assert cloud._server is None


async def test_removed_tv_is_given_back(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    entry, _ = setup
    await pair(hass, entry, fake)
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert len(fake.lib.released) == 1
    assert not await local_control.get_cloud(hass).async_is_paired(entry.entry_id)


async def test_the_rest_works_without_local_control(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    """A taken port or a missing library: a repair issue, everything else goes on."""
    entry, _ = setup
    await pair(hass, entry, fake)
    cloud = local_control.get_cloud(hass)
    issues = ir.async_get(hass)
    await fake.leave()
    await cloud.async_stop()
    blocker = await asyncio.start_server(lambda r, w: None, None, local_control.PORT)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert issues.async_get_issue(DOMAIN, "local_control_port")
    assert hass.states.get("update.m70_nuvio_tv").state != "unavailable"
    connected = hass.states.get(entity(hass, entry, "connected", "binary_sensor"))
    assert (connected.state, connected.attributes["problem"]) == ("off", "port")
    blocker.close()
    await blocker.wait_closed()

    cloud._lib = cloud._data = None
    with patch.object(local_control, "async_process_requirements", side_effect=RequirementsNotFound(DOMAIN, ["x"])):
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert issues.async_get_issue(DOMAIN, "local_control_library")
        assert not issues.async_get_issue(DOMAIN, "local_control_port")
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert not issues.async_get_issue(DOMAIN, "local_control_library")
    await fake.connect()
    await until(hass, lambda: entry.runtime_data.local.connected)


async def test_two_addresses(hass: HomeAssistant, setup, fake) -> None:  # noqa: F811
    """Home Assistant got another address before a second TV is paired: one restart of the server, no more."""
    entry, _ = setup
    await pair(hass, entry, fake)
    cloud = local_control.get_cloud(hass)
    first = cloud._server
    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        second = await cloud._async_serve("127.0.0.2", move=True)
        reload.assert_called_once_with(entry.entry_id)
    assert second is not first
    assert await cloud._async_serve("127.0.0.1") is second


async def test_one_library_version() -> None:
    """The pinned version is the tested one."""
    pinned = (Path(__file__).parents[1] / "requirements_test.txt").read_text().splitlines()
    assert local_control.REQUIREMENT in pinned
