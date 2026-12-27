"""AV receiver Denon / Marantz: which sound arrives in it."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.habrew import receiver
from custom_components.habrew.const import DOMAIN
from custom_components.habrew.diagnostics import async_get_config_entry_diagnostics

SIGNAL = "sensor.cinema_60_input_signal"
MODE = "sensor.cinema_60_sound_mode"
SELECT = "select.cinema_60_sound_mode"
MODES = ["Stereo", "Dolby Audio - Dolby Digital", "Dolby Audio - DD + DSurr", "DTS Neural:X", "Multi Ch Stereo"]
SPEAKERS = "sensor.cinema_60_active_speakers"

# answers of a real Marantz CINEMA 60 while a projector sent stereo over eARC (serial number replaced)
STEREO = {
    "PW?": "PWON",
    "SYSDA?": "SYSDA PCM                  ",
    "SYSMI?": "SYSMI DTS Neural:X",
    "SSINFAISSIG ?": "SSINFAISSIG 02\rSYSDA PCM                  ",
    "SSINFAISFSV ?": "SSINFAISFSV 48K",
    "OPINFINS ?": "OPINFINS 22111111111111000000",
    "OPINFASP ?": "OPINFASP 22202222000000000000000000000000",
    "SD?": "SDEARC\rDCAUTO",
    "VIALL?": "VIALLCINEMA 60 N/A\rVIALLS/N.SECRET123\rVIALLMAIN:0202607010325\rVIALLMAC:000678-AABBCC\rVIALLEND:END",
}


class MockReceiver:
    """The control port of the receiver."""

    def __init__(self) -> None:
        self.answers = dict(STEREO)
        self.asked: list[str] = []
        self.modes = list(MODES)
        self.mode = "DTS Neural:X"
        self.obeys = True
        self.reports = True  # tells about a new sound mode by itself
        self.writers: list[asyncio.StreamWriter] = []
        self.port = 0
        self._server: asyncio.base_events.Server | None = None

    async def start(self) -> None:
        self._server = await asyncio.start_server(self._client, "127.0.0.1", self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        self._server.close()
        for writer in self.writers:
            writer.close()
        self.writers.clear()

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.writers.append(writer)
        try:
            while True:
                question = (await reader.readuntil(b"\r")).decode().strip()
                self.asked.append(question)
                if question in ("MSRIGHT", "MSLEFT") and self.obeys:
                    step = 1 if question == "MSRIGHT" else -1
                    self.mode = self.modes[(self.modes.index(self.mode) + step) % len(self.modes)]
                    if self.reports:
                        self.push(f"SYSMI {self.mode}")
                elif question == "OPSML ?" and self.answers:
                    lines = [f"OPSML {i:02}{int(m == self.mode)}{m}" for i, m in enumerate(self.modes, 1)]
                    self.push(*lines, "OPSML END")
                elif answer := self.answers.get(question):
                    writer.write(f"{answer}\r".encode())
        except (asyncio.IncompleteReadError, ConnectionError):
            writer.close()

    def push(self, *lines: str) -> None:
        for line in lines:
            self.writers[-1].write(f"{line}\r".encode())


@pytest.fixture
async def device(socket_enabled):
    device = MockReceiver()
    await device.start()
    with patch.object(receiver, "PORT", device.port), patch.object(receiver, "RETRY", (0.05,)):
        yield device
    await device.stop()


@pytest.fixture
async def entry(hass: HomeAssistant, device: MockReceiver) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, title="CINEMA 60", data={"platform": "receiver", "host": "127.0.0.1", "model": "CINEMA 60"}
    )
    entry.add_to_hass(hass)
    with patch.object(receiver, "SETTLE", 0.02):
        assert await hass.config_entries.async_setup(entry.entry_id)
        yield entry
        if entry.state is ConfigEntryState.LOADED:
            await hass.config_entries.async_unload(entry.entry_id)


async def until(hass: HomeAssistant, entity_id: str, state: str) -> None:
    for _ in range(150):
        if hass.states.get(entity_id).state == state:
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"{entity_id} is {hass.states.get(entity_id).state}, expected {state}")


async def test_flow(hass: HomeAssistant, device: MockReceiver) -> None:
    async def add(host: str = "127.0.0.1"):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "receiver"})
        return await hass.config_entries.flow.async_configure(result["flow_id"], {"host": host})

    with patch("custom_components.habrew.async_setup_entry", return_value=True):
        result = await add()
        assert result["type"] is FlowResultType.CREATE_ENTRY and result["title"] == "CINEMA 60"
        assert result["result"].unique_id == "receiver_000678aabbcc"
        assert "SECRET123" not in str(result["result"].as_dict())
        assert not result["result"].supports_options and result["result"].supported_subentry_types == {}
        assert (await add())["reason"] == "receiver_configured"
        with patch.object(receiver, "TIMEOUT", 0.3):
            device.answers = {"PW?": "SSH-2.0-OpenSSH"}
            assert (await add())["errors"] == {"base": "not_receiver"}
            device.answers = {"PW?": "PWON"}  # an older model does not know the rest
            result = await add()
            assert result["title"] == "AV receiver" and result["result"].unique_id == "receiver_127.0.0.1"
        await device.stop()
        assert (await add())["errors"] == {"base": "cannot_connect_receiver"}


async def test_sensors(hass: HomeAssistant, device: MockReceiver, entry: MockConfigEntry, hass_ws_client) -> None:
    await until(hass, SIGNAL, "PCM 2.0")
    await until(hass, SPEAKERS, "7")
    attributes = hass.states.get(SIGNAL).attributes
    assert attributes["channels"] == ["FL", "FR"] and attributes["sample_rate_khz"] == 48
    assert attributes["digital_input"] == "EARC" and attributes["format"] == "PCM"
    assert hass.states.get(MODE).state == "DTS Neural:X"
    assert hass.states.get(SPEAKERS).attributes["speakers"] == ["FL", "FR", "C", "SL", "SR", "SBL", "SBR"]

    # it reports a change by itself, in several lines
    device.push("SYSDA DTS-HD MA        ", "OPINFINS 22222222111111000000", "SYSMI DTS-HD MSTR", "SSINFAISFSV 441")
    await until(hass, SIGNAL, "DTS-HD MA 7.1")
    assert hass.states.get(MODE).state == "DTS-HD MSTR"
    assert hass.states.get(SIGNAL).attributes["sample_rate_khz"] == 44.1

    device.push("SSINFAISSIG 12", "SYSDA Unknown", "OPINFINS 11111111111111000000", "SSINFAISFSV NON")
    await until(hass, SIGNAL, "no_signal")
    assert hass.states.get(SIGNAL).attributes["sample_rate_khz"] is None

    device.push("SSINFAISSIG 02", "SYSDA PCM", "OPINFINS 22111111111111000000")
    await until(hass, SIGNAL, "PCM 2.0")
    device.push("SSINFAISSIG 13", "SYSDA PCM ZERO")  # silence
    await until(hass, SIGNAL, "no_signal")

    device.push("PWSTANDBY")
    await until(hass, SIGNAL, "off")
    assert hass.states.get(SPEAKERS).state == "0" and hass.states.get(MODE).state == "off"
    assert hass.states.get(SELECT).state == "unavailable"

    # HA-Brew only asks
    assert device.asked and all(question.endswith("?") for question in device.asked)

    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "habrew/overview"})
    assert (await ws.receive_json())["result"]["tvs"] == []
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["receiver"]["lines"]["PW"] == "STANDBY"


async def test_sound_mode(hass: HomeAssistant, device: MockReceiver, entry: MockConfigEntry) -> None:
    async def choose(mode: str) -> list[str]:
        device.asked.clear()
        await hass.services.async_call("select", "select_option", {"entity_id": SELECT, "option": mode}, blocking=True)
        return [command for command in device.asked if not command.endswith("?")]

    await until(hass, SELECT, "DTS Neural:X")
    assert hass.states.get(SELECT).attributes["options"] == MODES
    # the shorter way round; only these two commands are ever sent
    assert await choose("Stereo") == ["MSRIGHT", "MSRIGHT"] and device.mode == "Stereo"
    assert hass.states.get(SELECT).state == "Stereo" and hass.states.get(MODE).state == "Stereo"
    assert await choose("Multi Ch Stereo") == ["MSLEFT"] and device.mode == "Multi Ch Stereo"
    assert await choose("Multi Ch Stereo") == []
    device.reports = False  # the real one does so too late
    assert await choose("DTS Neural:X") == ["MSLEFT"] and hass.states.get(SELECT).state == "DTS Neural:X"
    device.reports = True

    # another signal has other modes
    device.modes, device.mode = ["Stereo", "DTS-HD MSTR"], "DTS-HD MSTR"
    device.push("SYSDA DTS-HD MA", "OPINFINS 22222222111111000000", "SYSMI DTS-HD MSTR")
    await until(hass, SELECT, "DTS-HD MSTR")
    assert hass.states.get(SELECT).attributes["options"] == ["Stereo", "DTS-HD MSTR"]
    with pytest.raises(ServiceValidationError):
        await choose("DTS Neural:X")

    # the CINEMA 60 calls the same mode "Dolby Atmos" and, in the list, "Dolby Atmos/DSurr"
    device.modes, device.mode = ["Stereo", "Dolby Atmos/DSurr", "Dolby Audio - DD +   + Neural:X"], "Dolby Atmos/DSurr"
    device.push("SYSDA Dolby Atmos - DD+", "SYSMI Dolby Atmos")
    await until(hass, SELECT, "Dolby Atmos/DSurr")
    assert hass.states.get(MODE).state == "Dolby Atmos"
    assert await choose("Dolby Audio - DD +   + Neural:X") == ["MSRIGHT"]
    assert await choose("Dolby Atmos/DSurr") == ["MSLEFT"]

    device.obeys = False
    with patch.object(receiver, "MODE_TIMEOUT", 0.1), pytest.raises(HomeAssistantError, match="did not switch"):
        await choose("Stereo")
    assert hass.states.get(SELECT).state == "Dolby Atmos/DSurr"


async def test_connection_lost(hass: HomeAssistant, device: MockReceiver, entry: MockConfigEntry) -> None:
    await until(hass, SIGNAL, "PCM 2.0")
    await device.stop()
    await until(hass, SIGNAL, "unavailable")
    device.answers["OPINFINS ?"] = "OPINFINS 22222211111111000000"
    await device.start()
    await until(hass, SIGNAL, "PCM 5.1")


async def test_silent_connection(hass: HomeAssistant, device: MockReceiver, entry: MockConfigEntry) -> None:
    """The receiver was unplugged: nothing closes the connection, only the answers stop."""
    with patch.object(receiver, "ASK_EVERY", 0.6):
        await hass.config_entries.async_reload(entry.entry_id)
        await until(hass, SIGNAL, "PCM 2.0")
        device.answers = {}
        await until(hass, SIGNAL, "unavailable")


@pytest.mark.parametrize(
    ("digits", "expected"),
    [
        ("22111111111111000000", "2.0"),
        ("11211111111111000000", "1.0"),
        ("22211111111111000000", "3.0"),
        ("22222211111111000000", "5.1"),
        ("22222211211111000000", "6.1"),
        ("22222222111111000000", "7.1"),
        ("22222211122111000000", "5.1.2"),
        ("22222222122112000000", "7.1.4"),
        ("11111111111111000000", None),
        ("", None),
    ],
)
def test_layout(hass: HomeAssistant, digits: str, expected: str | None) -> None:
    device = receiver.Receiver(hass, MockConfigEntry(domain=DOMAIN))
    device.lines["OPINFINS"] = digits
    assert receiver.layout(device.channels) == expected
    device.lines["SYSDA"] = "Dolby Atmos"
    assert device.signal == "Dolby Atmos"
