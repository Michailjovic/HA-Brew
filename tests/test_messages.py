"""Messages on the TV screen: the package, the service on the TV, the action, the entity and the panel API."""

from __future__ import annotations

import asyncio
import io
import json
import shutil
import socket
import zipfile
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from custom_components.habrew.drivers.tizen import build_messages_app, read_wgt_metadata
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
        patch("custom_components.habrew.messages.START_DELAY", 0.3),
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
    result = await _ws(client, type="habrew/app/install", entry_id=entry.entry_id, subentry_id=sid)
    assert result["error"]["code"] == error
    assert entry.runtime_data.installed_version(sid) == messages_version()  # it is installed, though


async def test_lg_has_no_messages(hass: HomeAssistant, setup, hass_ws_client) -> None:  # noqa: F811
    entry, _ = setup
    client = await hass_ws_client(hass)
    with patch("custom_components.habrew.websocket_api.PLATFORM_TIZEN", "other"):
        assert (await _add(hass, client, entry))["error"]["code"] == "not_supported"
