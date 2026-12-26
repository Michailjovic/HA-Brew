"""Playback reporting: the script in the package, the webhook and the sensors."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import zipfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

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


async def test_reports(hass: HomeAssistant, setup, sdbd, hass_ws_client, hass_client_no_auth) -> None:  # noqa: F811
    entry, _ = setup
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


async def test_off_by_default(hass: HomeAssistant, setup, sdbd) -> None:  # noqa: F811
    await hass.services.async_call("update", "install", {"entity_id": "update.m70_nuvio_tv"}, blocking=True)
    with zipfile.ZipFile(io.BytesIO(sdbd.pushed)) as zf:
        assert "habrew-playback.js" not in zf.namelist()


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node.js")
@pytest.mark.parametrize("mode", ["session", "no-session"])
def test_script(mode: str) -> None:
    harness = Path(__file__).with_name("playback_harness.js")
    run = subprocess.run(["node", str(harness), str(SCRIPT), mode], capture_output=True, text=True, check=True)
    out = json.loads(run.stdout)
    assert [r["state"] for r in out["start"]] == ["idle"] and "key_age" in out["start"][0]
    assert len(out["idle"]) == 2 and all("key_age" not in r for r in out["idle"])  # heartbeat only
    assert [(r["state"], r["title"], r["detail"]) for r in out["playing"]] == [("playing", "Show", "S1:E2")]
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
