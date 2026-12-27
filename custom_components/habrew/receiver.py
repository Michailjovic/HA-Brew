"""AV receiver (Denon, Marantz): which sound really arrives in it, and the choice of the sound mode.

The receiver answers questions on its control port (telnet) and reports changes by itself. The only commands
HA-Brew sends are "next" and "previous sound mode"; it never touches the power, the volume or the input.

Meaning of the lines: SYSDA format of the signal, SYSMI sound mode, SSINFAISFSV sampling rate, SD digital input,
OPINFINS channels in the signal and OPINFASP speakers, one digit each (0 = none, 1 = silent, 2 = present),
OPSML sound modes offered for this signal: two digits of the position, 1 = selected, name.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)
PORT = 23
TIMEOUT = 5
ASK_EVERY = 60  # seconds; also finds out that the connection is dead
RETRY = (5, 15, 30, 60)  # seconds between attempts; a receiver in deep standby does not answer
SETTLE = 1.5  # one change comes as several lines, the channels about a second after the format
MAX_LINE = 1024
MODE_TIMEOUT = 6  # seconds for one step to another sound mode
MODE_ASK_EVERY = 0.4  # seconds; it reports the new mode by itself only after more than 2
NEXT_MODE, PREVIOUS_MODE = "MSRIGHT", "MSLEFT"  # go round the offered modes; names are not accepted for all

ASK_MODES = "OPSML ?"
QUESTIONS = (
    "PW?",
    "SYSDA?",
    "SYSMI?",
    "SSINFAISSIG ?",
    "SSINFAISFSV ?",
    "OPINFINS ?",
    "OPINFASP ?",
    "SD?",
    ASK_MODES,
)
KNOWN = ("PW", "SYSDA", "SYSMI", "SSINFAISSIG", "SSINFAISFSV", "OPINFINS", "OPINFASP", "SD")
CODES_SILENCE = ("12", "13")  # no signal, "PCM ZERO"

# order of the digits, verified on a Marantz CINEMA 60 and in reports of Denon X4800H and Marantz AV 20 owners
CHANNELS = ("FL", "FR", "C", "LFE", "SL", "SR", "SBL", "SBR", "SB", "FHL", "FHR", "FWL", "FWR", "EXT")
HEIGHTS = {"FHL": 1, "FHR": 1, "EXT": 2}  # EXT is one digit for a pair of channels
SPEAKERS = ("FL", "FR", "C", "SW", "SL", "SR", "SBL", "SBR")  # the order of the others is not known


def receiver_device_info(entry: ConfigEntry) -> DeviceInfo:
    return DeviceInfo(identifiers={(DOMAIN, entry.entry_id)}, name=entry.title, model=entry.data.get("model"))


def layout(channels: list[str]) -> str | None:
    """Channels as people write them: 2.0, 5.1, 7.1.4."""
    if not channels:
        return None
    heights = sum(HEIGHTS.get(name, 0) for name in channels)
    ear_level = sum(1 for name in channels if name != "LFE" and name not in HEIGHTS)
    return f"{ear_level}.{int('LFE' in channels)}" + (f".{heights}" if heights else "")


class Receiver:
    """One connection that stays open while Home Assistant runs."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self._hass = hass
        self._entry = entry
        self.lines: dict[str, str] = {}  # the last value of every known line
        self.available = False
        self.modes: list[str] = []  # sound modes offered for this signal, in the order of the receiver
        self.selected: str | None = None  # one of them; SYSMI may call the same mode differently
        self._new_modes: list[str] = []
        self._new_selected: str | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._list_received = asyncio.Event()
        self._mode_lock = asyncio.Lock()
        self._listeners: list[CALLBACK_TYPE] = []
        self._settle: CALLBACK_TYPE | None = None

    # ------------------------------------------------------------------ what it says

    @property
    def is_on(self) -> bool:
        return self.lines.get("PW", "ON") == "ON"

    @property
    def channels(self) -> list[str]:
        """Channels present in the signal."""
        return [name for name, digit in zip(CHANNELS, self.lines.get("OPINFINS", ""), strict=False) if digit == "2"]

    @property
    def has_signal(self) -> bool | None:
        """None = not known yet."""
        if "OPINFINS" not in self.lines and "SYSDA" not in self.lines:
            return None
        return self.lines.get("SSINFAISSIG") not in CODES_SILENCE and (bool(self.channels) or self.format is not None)

    @property
    def format(self) -> str | None:
        name = self.lines.get("SYSDA")
        return name if name and name not in ("Unknown", "PCM ZERO") else None

    @property
    def signal(self) -> str | None:
        """For example "PCM 2.0" or "DTS-HD MA 7.1". Atmos has objects, its channels say nothing."""
        name = self.format
        if name and "atmos" in name.casefold():
            return name
        return " ".join(part for part in (name, layout(self.channels)) if part) or None

    @property
    def sample_rate(self) -> float | None:
        """kHz; the receiver writes "48K" or "441"."""
        text = self.lines.get("SSINFAISFSV", "")
        digits = text.removesuffix("K")
        if not digits.isdecimal():
            return None
        return float(digits) if text.endswith("K") else int(digits) / 10

    @property
    def speakers(self) -> tuple[int, list[str]] | None:
        """How many of them play, and the names of those whose place is known."""
        if (digits := self.lines.get("OPINFASP")) is None:
            return None
        names = [name for name, digit in zip(SPEAKERS, digits, strict=False) if digit == "2"]
        return digits.count("2"), names

    # ------------------------------------------------------------------ connection

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        task = self._entry.async_create_background_task(self._hass, self._async_run(), f"{DOMAIN} receiver")

        @callback
        def stop() -> None:
            task.cancel()
            if self._settle is not None:
                self._settle()
                self._settle = None

        return stop

    async def _async_run(self) -> None:
        attempt = 0
        while True:
            try:
                async with connection(self._entry.data[CONF_HOST]) as (reader, writer):
                    self._writer = writer
                    async for line in answers(reader, writer):
                        attempt = 0
                        self._take(line)
            except (OSError, TimeoutError, ValueError, asyncio.IncompleteReadError) as err:
                _LOGGER.debug("Receiver %s: %s", self._entry.title, err or type(err).__name__)
            self._writer = None
            if self.available:
                self.available = False
                self.lines.clear()
                self.modes = []
                self.selected = None
                self._tell()
            await asyncio.sleep(RETRY[min(attempt, len(RETRY) - 1)])
            attempt += 1

    @callback
    def _take(self, line: str) -> None:
        if line.strip().startswith("OPSML "):
            self._take_mode(line.strip().removeprefix("OPSML "))
            return
        if (parsed := parse(line)) is None:
            return
        key, value = parsed
        if self.available and self.lines.get(key) == value:
            return
        self.lines[key] = value
        self.available = True
        if key in ("SYSDA", "SYSMI", "OPINFINS"):
            self._ask_modes()  # another signal has other modes
        self._tell_soon()

    @callback
    def _ask_modes(self) -> None:
        if self._writer is not None:
            self._writer.write(f"{ASK_MODES}\r".encode())

    @callback
    def _take_mode(self, text: str) -> None:
        """One line of the list; the last one is END."""
        if text != "END":
            if text.startswith("01"):  # a new list; the end of the previous one was lost
                self._new_modes, self._new_selected = [], None
            if text[:3].isdecimal() and (name := text[3:].strip()):
                self._new_modes.append(name)
                if text[2] == "1":
                    self._new_selected = name
            return
        modes, selected = list(dict.fromkeys(self._new_modes)), self._new_selected
        self._new_modes, self._new_selected = [], None
        if (modes, selected) != (self.modes, self.selected):
            self.modes, self.selected = modes, selected
            self._tell_soon()
        self._list_received.set()

    @callback
    def _tell_soon(self) -> None:
        if self._settle is None:
            self._settle = async_call_later(self._hass, SETTLE, self._settled)

    @callback
    def _settled(self, _now: object) -> None:
        self._settle = None
        self._tell()

    @callback
    def _tell(self) -> None:
        for listener in list(self._listeners):
            listener()

    # ------------------------------------------------------------------ sound mode

    @property
    def mode(self) -> str | None:
        return self.lines.get("SYSMI") or None

    async def async_select_mode(self, name: str) -> bool:
        """Go to the mode step by step, the shorter way round. False = the receiver did not get there."""
        async with self._mode_lock:
            for _ in range(len(self.modes)):
                if self.selected == name:
                    break
                if name not in self.modes:
                    return False
                ahead = 1  # from Direct, which is not in the list
                if self.selected in self.modes:
                    ahead = (self.modes.index(name) - self.modes.index(self.selected)) % len(self.modes)
                if not await self._async_step(NEXT_MODE if ahead <= len(self.modes) / 2 else PREVIOUS_MODE):
                    return False
            self._tell()
            return self.selected == name

    async def _async_step(self, command: str) -> bool:
        """Send the command and ask until another mode is selected."""
        before = self.selected
        if self._writer is None:
            return False
        self._writer.write(f"{command}\r".encode())
        with contextlib.suppress(TimeoutError):
            async with asyncio.timeout(MODE_TIMEOUT):
                while self.selected == before and self._writer is not None:
                    await asyncio.sleep(MODE_ASK_EVERY)
                    self._list_received.clear()
                    self._ask_modes()
                    await self._list_received.wait()
        return self.selected != before


def parse(line: str) -> tuple[str, str] | None:
    """Split a line the sensors need into its name and value."""
    line = line.strip()
    name = next((known for known in KNOWN if line.startswith(known)), None)
    return (name, line[len(name) :].strip()) if name else None


@contextlib.asynccontextmanager
async def connection(host: str):
    async with asyncio.timeout(TIMEOUT):
        reader, writer = await asyncio.open_connection(host, PORT, limit=MAX_LINE)
    try:
        yield reader, writer
    finally:
        writer.close()


async def answers(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    """Lines of the receiver. Asks at the start and then every minute; no answer ends it with TimeoutError."""
    loop = asyncio.get_running_loop()
    ask_at = loop.time()
    answered = True
    while True:
        if loop.time() >= ask_at:
            if not answered:
                raise TimeoutError("no answer")
            for question in QUESTIONS:
                writer.write(f"{question}\r".encode())
                await writer.drain()
                await asyncio.sleep(0.05)  # older models lose questions that come at once
            answered, ask_at = False, loop.time() + ASK_EVERY
        try:
            async with asyncio.timeout_at(ask_at):
                line = await reader.readuntil(b"\r")
        except TimeoutError:
            continue
        except asyncio.LimitOverrunError as err:
            raise ValueError("not a receiver") from err
        answered = True
        yield line.decode("utf-8", "replace")


async def async_probe(host: str) -> tuple[str | None, str | None]:
    """Model and MAC address for the setup. Raises ValueError when something else answers there."""
    model = mac = None
    found = False
    async with connection(host) as (reader, writer):
        writer.write(b"PW?\r")
        await writer.drain()
        await asyncio.sleep(0.2)
        writer.write(b"VIALL?\r")
        await writer.drain()
        with contextlib.suppress(TimeoutError, asyncio.IncompleteReadError):
            async with asyncio.timeout(TIMEOUT):
                while True:
                    try:
                        raw = await reader.readuntil(b"\r")
                    except asyncio.LimitOverrunError as err:
                        raise ValueError("not a receiver") from err
                    line = raw.decode("utf-8", "replace").strip()
                    found = found or line in ("PWON", "PWSTANDBY")
                    if line.startswith("VIALLMAC:"):
                        mac = line.removeprefix("VIALLMAC:").replace("-", "").lower()
                    elif line.startswith("VIALL") and ":" not in line and "/" not in line.split(" N/A")[0]:
                        model = line.removeprefix("VIALL").removesuffix("N/A").strip() or None
                    elif line == "VIALLEND:END":
                        break
    if not found:
        raise ValueError("not a receiver")
    return model, mac
