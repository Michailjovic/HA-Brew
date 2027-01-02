"""Local control of a Samsung TV (experimental, off by default): Home Assistant in place of SmartThings.

A Samsung TV reports what is on screen, its input and its picture and sound settings only to the cloud it
belongs to. After pairing (a PIN on the TV) that cloud is Home Assistant: the TV itself keeps a TLS connection
to port 5684 and reports changes at once. The TV can have only one owner, so it leaves SmartThings meanwhile.

The protocol comes from Samstream (aiosamstream, Apache-2.0, https://github.com/Mrslimon/samstream). It is
installed only when somebody opens local control, so nobody else depends on it.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import logging
import re
import secrets
import time
import uuid
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial
from typing import TYPE_CHECKING, Any

from homeassistant.components import network
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.requirements import (
    RequirementsNotFound,
    async_clear_install_history,
    async_process_requirements,
)

from .active_app import GONE
from .const import CONF_BROADCAST, CONF_LOCAL_CONTROL, CONF_MAC, DOMAIN
from .drivers.wol import normalize_mac, send_magic_packet
from .platforms import tv_device_info

if TYPE_CHECKING:
    from .active_app import ActiveApps
    from .coordinator import HabrewCoordinator

_LOGGER = logging.getLogger(__name__)

REQUIREMENT = "aiosamstream==0.6.1"  # pinned: private functions are used as well
LIBRARY = "aiosamstream.ocf"
PORT = 5684  # the TV gets this address when it is paired
STORAGE_VERSION = 1
POST = 2  # CoAP
DATA_CLOUD = "local_cloud"
DIAL_IN_TIMEOUT = 90  # seconds a paired TV may take to connect
HOLD_TIME = 25  # seconds a new connection has to last; some TVs hang up soon after pairing and stay away
COME_BACK = 35  # seconds a TV may take to return when it hung up meanwhile
CONNECT_ATTEMPTS = 3  # times the TV gets the address again
CONNECT_WAIT = 10  # seconds after each of them
PAIR_ATTEMPTS = 2
RELOAD_GRACE = 30  # seconds the TV stays connected without its config entry (reload)
RESET_SETTLE = 5  # seconds before a TV without an owner is asked for a PIN

REACTION = 5  # seconds the TV gets to do what it was told, before it is told in another way
WAKE_TIME = 25  # seconds after Wake-on-LAN
REDIAL = 75  # seconds turning off waits for a TV that lost its connection (it calls again within a minute)
VOLUME_FRESH = 3  # seconds our own last volume counts as current (the TV does not report changes at once)
KEY_GAP = 0.25
KEY_HOLD_MAX = 10
KEY_RX = re.compile(r"KEY_[A-Z0-9_]+")
READ_BACK = (0.3, 1, 2)  # seconds between the reads after a setting was changed: the TV does not report it

# Not the resources and fields of the library: a Samsung M70 answers those and does nothing. From LocalThings (MIT).
KEYS = "/sec/tv/remotecontrol"
KEY_NAMES = {"KEY_ENTER": "KEY_OK"}  # TVs of 2021 and 2022 do nothing with KEY_ENTER
LAUNCH = "/sec/tv/launchapp"
# The TV's own keyboard: it says whether it is open and what the field holds. Found out on a Samsung M70 (Tizen 9).
KEYBOARD = "/sec/tv/ime"
SEARCH = "/sec/tv/searchonweb"
SEARCH_ENGINE = "https://www.google.com/search?q="
STILL_OPEN = 5  # seconds after our text in which the keyboard is not asked for again: that takes as long as a text
SAID_CLOSED = 3  # seconds in which a closed keyboard is an error only once: cards send every letter
TYPING = 60  # seconds after our text in which KEY_ENTER means *done*, not the letter under the cursor

# the TV's own SmartThings service and the last thing it logged
TV_LOG = "/devicelog/connectioninfo"
TV_SERVICE = "/calmconnection/command"
SERVICE_OFF = "DS01"

ISSUE = "local_control"
PROBLEM_LIBRARY = "library"
PROBLEM_PORT = "port"


class LocalControlError(HomeAssistantError):
    """``reason`` is the next step of the options flow, the text says what the TV did."""

    def __init__(self, reason: str, detail: object = "") -> None:
        super().__init__(str(detail) or reason)
        self.reason = reason


class LocalCloud:
    """The server the TVs connect to and what is needed to own them. One for all TVs."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.problem: str | None = None  # why the server does not run
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.local_control", private=True, atomic_writes=True
        )
        self._data: dict[str, Any] | None = None
        self._lib: Any = None
        self._server: Any = None  # OcfCloud
        self._identity: Any = None  # CloudIdentity the server runs with
        self._address: str | None = None  # what the running server's certificate is for
        self._listeners: dict[str, Callable[[], None]] = {}  # by config entry id
        self._leaving: dict[str, CALLBACK_TYPE] = {}  # entries being reloaded (or gone)
        self._lock = asyncio.Lock()
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self.async_stop)

    # ------------------------------------------------------------------ library and storage

    async def async_library(self) -> Any:
        """The protocol library; installed on first use."""
        if self._lib is None:
            try:
                await async_process_requirements(self.hass, DOMAIN, [REQUIREMENT], False)
                self._lib = await self.hass.async_add_executor_job(importlib.import_module, LIBRARY)
            except (RequirementsNotFound, ImportError) as err:
                async_clear_install_history(self.hass)  # otherwise only a restart of Home Assistant would try again
                raise LocalControlError(PROBLEM_LIBRARY, err) from err
        return self._lib

    async def _async_data(self) -> dict[str, Any]:
        """CA of this server, our identity as the owner, and the TVs with their keys."""
        if self._data is None:
            lib = await self.async_library()
            data = await self._store.async_load()
            if not data:
                identity = await self.hass.async_add_executor_job(lib.generate_identity)
                data = {
                    "cloud_uuid": identity.cloud_uuid,
                    "ca_cert": identity.ca_cert_pem.decode(),
                    "ca_key": identity.ca_key_pem.decode(),
                    "owner_uuid": str(uuid.uuid4()),
                    "tvs": {},
                }
                await self._store.async_save(data)
            self._data = data
        return self._data

    async def _async_save(self) -> None:
        await self._store.async_save(await self._async_data())

    async def async_is_paired(self, entry_id: str) -> bool:
        """Whether Home Assistant owns this TV (known without the library)."""
        data = self._data or await self._store.async_load() or {}
        return bool((data.get("tvs", {}).get(entry_id) or {}).get("owner_psk"))

    # ------------------------------------------------------------------ server

    async def _async_serve(self, address: str, *, move: bool = False) -> Any:
        """Start the server. One runs for all TVs; ``move`` = start it again when it has another address."""
        async with self._lock:
            if self._server is not None and (self._address == address or not move):
                return self._server
            lib, data = await self.async_library(), await self._async_data()
            await self._async_stop_server()

            def prepare() -> tuple[Any, Any]:
                identity = lib.load_identity(data["ca_cert"].encode(), data["ca_key"].encode(), data["cloud_uuid"])
                return identity, lib.server_ssl_context(*lib.issue_server_certificate(identity, address))

            identity, context = await self.hass.async_add_executor_job(prepare)
            server = lib.OcfCloud(
                context,
                cloud_uuid=identity.cloud_uuid,
                ca_der=identity.ca_der,
                cis=self._cis(address),
                listener=self._changed,
            )
            try:
                await server.start(PORT)
            except OSError as err:
                raise LocalControlError(PROBLEM_PORT, err) from err
            self._server, self._identity, self._address = server, identity, address
            for entry_id in self._listeners:  # they hold their TV of the previous server
                self.hass.config_entries.async_schedule_reload(entry_id)
            return server

    async def _async_stop_server(self) -> None:
        if self._server is not None:
            await self._server.stop()
            self._server = None

    @staticmethod
    def _cis(address: str) -> str:
        return f"coaps+tcp://{address}:{PORT}"

    @callback
    def _changed(self, device: Any) -> None:
        for entry_id, known in (self._server.devices if self._server else {}).items():
            if known is device and (listener := self._listeners.get(entry_id)):
                listener()

    def _allow(self, server: Any, entry_id: str, token: str) -> Any:
        """The TV of this config entry; one that is served already stays connected."""
        if (device := server.devices.get(entry_id)) is not None and device.token_matches(token):
            return device
        device = server.allow(entry_id, token)
        entry = self.hass.config_entries.async_get_entry(entry_id)
        # the answer to its keep-alive that only TVs of 2022 (Tizen 6.5) want makes newer ones hang up
        device.standard_only = entry is not None and _major(entry.data.get("platform_version")) >= 7
        return device

    def _set_problem(self, problem: str | None) -> None:
        self.problem = problem
        for known in (PROBLEM_LIBRARY, PROBLEM_PORT):
            if known != problem:
                ir.async_delete_issue(self.hass, DOMAIN, f"{ISSUE}_{known}")
        if problem is not None:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                f"{ISSUE}_{problem}",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=f"{ISSUE}_{problem}",
                translation_placeholders={"port": str(PORT), "library": REQUIREMENT},
            )

    async def async_attach(self, entry_id: str, listener: Callable[[], None]) -> Any | None:
        """Serve a paired TV; None = not possible now (see ``problem``)."""
        if (cancel := self._leaving.pop(entry_id, None)) is not None:
            cancel()
        try:
            tv = (await self._async_data())["tvs"].get(entry_id)
            if not tv or not tv.get("owner_psk"):
                return None
            server = await self._async_serve(tv["address"])
        except LocalControlError as err:
            _LOGGER.warning("Local control does not work: %s", err)
            self._set_problem(err.reason)
            return None
        self._set_problem(None)
        self._listeners[entry_id] = listener
        return self._allow(server, entry_id, tv["token"])

    @callback
    def async_detach(self, entry_id: str) -> None:
        """The config entry was unloaded; most often it comes back at once."""
        self._listeners.pop(entry_id, None)

        async def leave(_now: Any) -> None:
            self._leaving.pop(entry_id, None)
            await self._async_forget(entry_id)

        if entry_id not in self._leaving:
            self._leaving[entry_id] = async_call_later(self.hass, RELOAD_GRACE, leave)

    async def _async_forget(self, entry_id: str) -> None:
        async with self._lock:
            if self._server is not None:
                self._server.forget(entry_id)
                if not self._server.devices:
                    await self._async_stop_server()

    async def async_stop(self, _event: Any = None) -> None:
        """Home Assistant stops."""
        for cancel in self._leaving.values():
            cancel()
        self._leaving.clear()
        async with self._lock:
            await self._async_stop_server()

    # ------------------------------------------------------------------ pairing
    #
    # The library blocks (UDP and DTLS), so its functions run in the executor.

    async def async_check(self, host: str) -> bool:
        """Only reads: does the TV answer, and does somebody own it? Raises when it does not answer."""
        lib = await self.async_library()

        def check() -> bool:
            onboard = importlib.import_module(f"{LIBRARY}.onboard")
            lib.discover(host)
            reply = onboard._plain_request(host, onboard.DOXM, onboard.GET)
            body = onboard.cbor.loads(reply.payload) if reply and reply.payload else None
            if not isinstance(body, dict):
                raise onboard.OcfOnboardError("the TV does not say who owns it")
            owner = str(body.get("devowneruuid") or "").replace("-", "").strip("0")
            return body.get("owned") is True or bool(owner)

        return await self._async_run("silent", check)

    async def async_show_pin(self, host: str) -> tuple[int, str]:
        """The TV shows its PIN. Returns what `async_pair` needs."""
        lib = await self.async_library()

        def show() -> tuple[int, str]:
            found = lib.discover(host)
            lib.trigger_pin(host)
            return found

        return await self._async_run("silent", show)

    async def async_pair(self, entry_id: str, host: str, pin: str, found: tuple[int, str]) -> None:
        """Take the TV over and wait until it connects. A TV that does not connect is given back."""
        lib, data = await self.async_library(), await self._async_data()
        address = await network.async_get_source_ip(self.hass, target_ip=host)
        token = secrets.token_urlsafe(32)
        server = await self._async_serve(address, move=True)
        device = self._allow(server, entry_id, token)
        service = self.hass.async_create_background_task(self._async_keep_service(device), f"{DOMAIN} TV service")
        try:
            for attempt in range(PAIR_ATTEMPTS):
                try:
                    owned = await self._async_run(
                        "failed",
                        partial(
                            lib.onboard_tv,
                            host,
                            pin,
                            obt_uuid=data["owner_uuid"],
                            ca_der=self._identity.ca_der,
                            cloud_uuid=data["cloud_uuid"],
                            cis=self._cis(address),
                            access_token=token,
                            secure_port=found[0] if not attempt else None,
                            device_uuid=found[1] if not attempt else None,
                        ),
                    )
                    break
                except LocalControlError as err:
                    if attempt + 1 == PAIR_ATTEMPTS:
                        raise
                    _LOGGER.info("Pairing of the TV failed (%s), trying once more", err)
                    await asyncio.sleep(1)
            # from now on only this key can give the TV back: keep it, whatever happens next
            data["tvs"][entry_id] = {
                "token": token,
                "address": address,
                "owner_psk": owned.owner_psk_hex,
                "secure_port": owned.secure_port,
            }
            await self._async_save()
            if not await device.wait_connected(DIAL_IN_TIMEOUT):
                await self.async_release(entry_id, host)
                raise LocalControlError("not_connected")
        except BaseException:
            service.cancel()
            if entry_id not in self._listeners:
                await self._async_forget(entry_id)
            raise
        await self._async_holds(device)

    async def _async_holds(self, device: Any) -> None:
        await asyncio.sleep(HOLD_TIME)
        if not await device.wait_connected(COME_BACK):
            raise LocalControlError("unstable", device.journal[-1]["detail"] if device.journal else "")

    async def _async_keep_service(self, device: Any) -> None:
        """Turn on the SmartThings service of the TV when it is off.

        Pairing starts it even then, but only for some ten seconds: the TV hangs up, forgets our address and in the
        end its owner (Samsung M70). The code and the command were found by a user of LocalThings (issue 1186).
        """
        errors = importlib.import_module("aiosamstream.exceptions")
        onboard = importlib.import_module(f"{LIBRARY}.onboard")
        if not await device.wait_connected(DIAL_IN_TIMEOUT):
            return
        try:
            _, body = await device.request(onboard.GET, TV_LOG)
            last = str(json.loads(body["x.com.samsung.devicelog.connectioninfo"])["last_error_code"])
            if not last.startswith(SERVICE_OFF):
                device.note("SmartThings service of the TV", f"left as it is ({last})")
                return
            _, reply = await device.request(
                onboard.POST, TV_SERVICE, {"x.com.samsung.calmconnection.command": "enableThing"}
            )
            result = reply.get("result") if isinstance(reply, dict) else None
            device.note("SmartThings service of the TV", f"was off ({last}), turned on: {result or 'no answer'}")
        except (errors.SamstreamError, KeyError, TypeError, ValueError) as err:
            device.note("SmartThings service of the TV", f"not known: {type(err).__name__} {err}")
        self._changed(device)

    async def async_connect_again(self, entry_id: str, host: str) -> None:
        """A paired TV that stays away: read what it says about its cloud and give it our address again. No PIN."""
        lib, data = await self.async_library(), await self._async_data()
        tv = data["tvs"][entry_id]
        address = await network.async_get_source_ip(self.hass, target_ip=host)
        server = await self._async_serve(address, move=True)
        device = self._allow(server, entry_id, tv["token"])
        if tv["address"] != address:
            tv["address"] = address
            await self._async_save()
        said: list[str] = []
        service = self.hass.async_create_background_task(self._async_keep_service(device), f"{DOMAIN} TV service")
        try:
            await self._async_run(
                "unstable",
                partial(
                    _connect_again,
                    importlib.import_module(f"{lib.__name__}.onboard"),
                    (host, data["owner_uuid"], tv["owner_psk"], tv.get("secure_port")),
                    self._cis(address),
                    tv["token"],
                    lambda: device.connected,
                    said,
                ),
            )
        except LocalControlError:
            service.cancel()
            if not said and not await self.async_check(host):  # it refused our key: it has no owner any more
                await self.async_remove(entry_id)
                raise LocalControlError("free") from None
            raise
        finally:
            for line in said:
                device.note("the TV says", line)
                _LOGGER.info("Local control, the TV says: %s", line)
            self._changed(device)
        await self._async_holds(device)

    async def async_release(self, entry_id: str, host: str) -> None:
        """Give the TV back, so that it can be added to SmartThings again."""
        lib, data = await self.async_library(), await self._async_data()
        tv = data["tvs"].get(entry_id)
        if tv is None:
            return
        await self._async_run(
            "release_failed", partial(lib.release_tv, host, data["owner_uuid"], tv["owner_psk"], tv.get("secure_port"))
        )
        await self.async_remove(entry_id)

    async def async_remove(self, entry_id: str) -> None:
        """Forget a TV without asking it."""
        (await self._async_data())["tvs"].pop(entry_id, None)
        await self._async_save()
        self._listeners.pop(entry_id, None)
        await self._async_forget(entry_id)

    async def async_take_from_owner(self, entry_id: str, host: str) -> None:
        """The TV asks on its screen whether to drop its owner (SmartThings); somebody has to press OK."""
        lib = await self.async_library()
        await self._async_run("reset_failed", partial(lib.reset_tv, host))
        await self.async_remove(entry_id)  # a key from before does not open it any more
        await asyncio.sleep(RESET_SETTLE)

    async def _async_run[T](self, reason: str, job: Callable[[], T]) -> T:
        errors = importlib.import_module("aiosamstream.exceptions")
        try:
            return await self.hass.async_add_executor_job(job)
        except errors.OcfTvOwnedError as err:
            raise LocalControlError("owned", err) from err
        except (errors.SamstreamError, OSError, ValueError) as err:
            raise LocalControlError(reason, err) from err


_TV = "x.com.samsung.tv."
_PROVISIONING = "x.com.samsung.provisioning."
_TV_LOG_RX = re.compile(r"\b(\d{9,11}) ([A-Z]{2}\d{2}(?:-\d+)?)\b")


def _connect_again(
    onboard: Any, owner: tuple[Any, ...], cis: str, token: str, connected: Callable[[], bool], said: list[str]
) -> None:
    """Blocking. Writes only while the TV is not connected: a write makes a connected TV hang up."""
    session, coap = onboard._open_owner(*owner)
    try:
        said.append(_cloud_report(onboard, coap, cis))
        for _ in range(CONNECT_ATTEMPTS):
            if connected():
                return
            # the TV drops the address unless a setup session was opened just before
            setup = {f"{_PROVISIONING}sessionid": f"habrew{int(time.time() * 10) % 1000000:06d}"}
            coap.post(onboard.PROVISIONING, setup, query="if=oic.if.a")
            coap.post(onboard.PROVISIONING, {f"{_PROVISIONING}tncagreed": True, **setup}, query="if=oic.if.a")
            coap.post(
                onboard.CLOUD_CONF,
                {
                    "apn": "samstream",
                    "cis": cis,
                    "at": token,
                    "x.com.samsung.clientid": "samstream",
                    "x.com.samsung.uid": "samstream",
                    "x.com.samsung.refreshtoken": token,
                    "x.com.samsung.iatt": 1,
                },
            )
            end = time.monotonic() + CONNECT_WAIT
            while not connected() and time.monotonic() < end:
                time.sleep(0.25)
        if not connected():
            said.append(_cloud_report(onboard, coap, cis))
    finally:
        session.close()


def _cloud_report(onboard: Any, coap: Any, cis: str) -> str:
    """What the TV knows about its cloud, without tokens, addresses and ids."""

    def read(href: str) -> dict[str, Any]:
        try:
            body = coap.get(href)
        except Exception as err:  # noqa: BLE001 - only information, whatever the TV answers
            _LOGGER.debug("The TV did not answer %s: %s", href, err)
            return {}
        return body if isinstance(body, dict) else {}

    setup, cloud, provisioning = (read(href) for href in (onboard.EASY_SETUP, onboard.CLOUD_CONF, onboard.PROVISIONING))
    address = cloud.get("cis")
    parts = [f"cloud address: {'ours' if address == cis else 'another' if address else 'none'}"]
    for body, prefix, keys in (
        (setup, "", ("ps", "lec", "x.com.samsung.tcstatus", "x.com.samsung.ncs")),
        (cloud, "", ("clec", "x.com.samsung.tcresult")),
        (provisioning, _PROVISIONING, ("tncagreed",)),
    ):
        parts += [f"{key.rpartition('.')[2]}={body[prefix + key]}" for key in keys if prefix + key in body]
    log = _TV_LOG_RX.findall(str(provisioning.get(f"{_PROVISIONING}laststatus") or ""))
    if log:
        events = (f"{datetime.fromtimestamp(int(stamp), UTC):%H:%M:%S} {code}" for stamp, code in log)
        parts.append(f"its log (UTC): {', '.join(events)}")
    return "; ".join(parts)


def get_cloud(hass: HomeAssistant) -> LocalCloud:
    """The one server of this Home Assistant (it starts with the first paired TV)."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if DATA_CLOUD not in domain_data:
        domain_data[DATA_CLOUD] = LocalCloud(hass)
    return domain_data[DATA_CLOUD]


def _major(version: str | None) -> int:
    head = (version or "").split(".")[0]
    return int(head) if head.isdigit() else 0


class LocalControl:
    """Local control of one TV: its state and commands."""

    def __init__(self, hass: HomeAssistant, coordinator: HabrewCoordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.enabled = bool(coordinator.config_entry.options.get(CONF_LOCAL_CONTROL)) and not coordinator.is_webos
        self._device: Any = None  # CloudDevice
        self._listeners: list[CALLBACK_TYPE] = []
        self._volume_lock = asyncio.Lock()
        self._volume_at = float("-inf")  # time.monotonic() when we set the volume
        self._text_lock = asyncio.Lock()
        self._text: str | None = None  # the newest one that waits for the TV
        self._text_at = float("-inf")  # time.monotonic() when we typed
        self._closed_at = float("-inf")  # time.monotonic() when the keyboard was closed

    async def async_start(self) -> None:
        entry = self.coordinator.config_entry
        cloud = get_cloud(self.hass)
        self._device = await cloud.async_attach(entry.entry_id, self._changed)
        entry.async_on_unload(partial(cloud.async_detach, entry.entry_id))
        if self.coordinator.active_apps is not None:
            entry.async_on_unload(self.coordinator.active_apps.async_add_listener(self._tv_polled))
        self._tv_polled()

    @callback
    def async_add_listener(self, listener: CALLBACK_TYPE) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _changed(self) -> None:
        self._leave_alone()
        for listener in list(self._listeners):
            listener()

    @callback
    def _tv_polled(self) -> None:
        self._changed()

    @property
    def _polled(self) -> ActiveApps | None:
        """What the TV's REST API said last; None = nothing yet, or it never answers on this TV."""
        polls = self.coordinator.active_apps
        return polls.data if polls is not None and polls.answers else None

    @callback
    def _leave_alone(self) -> None:
        """Ask a TV in standby nothing: a TV asked all night did not wake up in the morning (Samstream #12)."""
        if self._device is None or (polled := self._polled) is None:
            return
        if not polled.reachable:
            self._device.quiet = True
        elif self._device.connected or self._device.quiet:
            self._device.resume()  # harmless to repeat

    # ------------------------------------------------------------------ state

    @property
    def problem(self) -> str | None:
        return get_cloud(self.hass).problem

    @property
    def connected(self) -> bool:
        """A TV without power does not close its connection, so its silence elsewhere counts as well."""
        polled = self._polled
        gone = polled is not None and polled.unanswered >= GONE
        return self._device is not None and self._device.connected and not gone

    @property
    def power(self) -> bool | None:
        """From the TV itself, or whether its REST API says on while it is not connected."""
        if (state := self.state) is not None and state.power is not None:
            return state.power
        return self._polled.reachable if self._polled is not None else None

    @property
    def state(self) -> Any | None:
        """What the TV said (OcfTvState); None while it is not connected."""
        return self._device.state if self.connected else None

    @property
    def journal(self) -> list[dict[str, Any]]:
        """Connections and power changes, oldest first (UTC, no addresses)."""
        return list(self._device.journal) if self._device is not None else []

    @property
    def on_screen(self) -> str | None:
        """Name of the app or input on screen."""
        state = self.state
        if state is None or state.power is False:
            return None
        if state.content_input == "webapp":
            return state.content_title or state.app_id
        if state.content_input is None:
            return None  # just connected
        current = "dtv" if state.content_input == "dtv" else state.input_source
        return dict(state.input_sources).get(current) or state.content_title or current

    async def async_command(self, command: str, *args: Any, **kwargs: Any) -> Any:
        """Call a command of the library, e.g. ``select_input``."""
        errors = importlib.import_module("aiosamstream.exceptions")
        try:
            if not self.connected:
                raise errors.OcfNotConnectedError("the TV is not connected")
            return await getattr(self._device, command)(*args, **kwargs)
        except errors.SamstreamError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="local_control_command",
                translation_placeholders={"error": str(err)},
            ) from err

    async def _async_post(self, href: str, body: dict[str, Any]) -> str | None:
        """Tell the TV something. Returns why it refused; None = it did not."""
        _, answer = await self.async_command("request", POST, href, body)
        control = answer.get("controlResponse") if isinstance(answer, dict) else None
        if not isinstance(control, dict) or control.get("result") is not False:
            return None
        return str(control.get("description") or control.get("errorCode") or "refused")

    async def _async_until(self, check: Callable[[], bool], seconds: float) -> bool:
        """Wait until the TV reports something."""
        done = asyncio.Event()

        @callback
        def look() -> None:
            if check():
                done.set()

        remove = self.async_add_listener(look)
        try:
            look()
            async with asyncio.timeout(seconds):
                await done.wait()
        except TimeoutError:
            return False
        finally:
            remove()
        return True

    def _note(self, event: str, detail: str) -> None:
        if self._device is not None:
            self._device.note(event, detail)

    async def async_turn_off(self) -> None:
        if not await self._async_until(lambda: self.connected or self.power is False, REDIAL):
            self._note("turned off", "no, the TV is not connected")
        if self.power is False:
            return
        await self.async_command("set_power", on=False)
        if await self._async_until(lambda: self.power is False, REACTION):
            self._note("turned off", "by the switch")
            return
        await self.async_send_keys(["KEY_POWER"])
        done = await self._async_until(lambda: self.power is False, REACTION)
        self._note("turned off", "by the power key" if done else "no, neither by the switch nor by the power key")

    async def async_turn_on(self) -> None:
        """Over the connection the TV keeps in standby; Wake-on-LAN when that is not enough."""
        if self.power:
            return
        if self.connected:
            await self.async_command("set_power", on=True)
            if await self._async_until(lambda: self.power is True, REACTION):
                self._note("turned on", "by the switch")
                return
        options, polls = self.coordinator.config_entry.options, self.coordinator.active_apps
        mac = options.get(CONF_MAC) or (polls.rest.mac if polls is not None else None)
        try:
            packet = normalize_mac(mac or "")
        except ValueError:
            packet = None
        if packet is not None:
            await self.hass.async_add_executor_job(
                send_magic_packet, packet, options.get(CONF_BROADCAST) or "255.255.255.255"
            )
            if await self._async_until(lambda: self.power is True, WAKE_TIME):
                self._note("turned on", "by Wake-on-LAN")
                return
        self._note("turned on", "no")
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="local_control_wake")

    def _set_audio(self, **values: Any) -> None:
        """Show what we have set; the TV itself is asked only every 20 seconds."""
        self._device.state = replace(self._device.state, **values)
        self._changed()

    async def async_set_volume(self, level: int) -> None:
        async with self._volume_lock:
            await self._async_set_volume(level)

    async def _async_set_volume(self, level: int) -> None:
        level = max(0, min(100, level))
        await self.async_command("set_volume", level)
        self._volume_at = time.monotonic()
        self._set_audio(volume=level)

    async def async_step_volume(self, step: int) -> None:
        """From what the TV has now: somebody may have used the remote meanwhile."""
        async with self._volume_lock:
            if time.monotonic() - self._volume_at > VOLUME_FRESH:
                await self.async_command("get", "/sec/tv/audio")
            state = self.state
            if state is not None and state.volume is not None:
                await self._async_set_volume(state.volume + step)

    async def async_mute(self, muted: bool) -> None:
        await self.async_command("set_mute", muted=muted)
        self._set_audio(muted=muted)

    async def async_choose(self, command: str, href: str, ident: str, chosen: Callable[[], bool]) -> None:
        """Change a setting and read it back; otherwise the old one would stay shown for up to 20 seconds."""
        await self.async_command(command, ident)
        for wait in READ_BACK:
            await asyncio.sleep(wait)
            await self.async_command("get", href)
            if chosen():
                return

    async def async_send_keys(self, keys: list[str], hold: float = 0) -> None:
        """``hold`` = seconds each key stays pressed; 0 = a tap."""
        for number, key in enumerate(keys):
            if number:
                await asyncio.sleep(KEY_GAP)
            if key == "KEY_ENTER" and (self._text_lock.locked() or time.monotonic() - self._text_at < TYPING):
                async with self._text_lock:  # after the text that is still on its way
                    self._text_at = float("-inf")
                    if await self._async_keyboard_open():
                        await self._async_key("KEY_RETURN", "pressAndRelease")  # closes it, the text stays
                        continue
            if not hold:
                await self._async_key(key, "pressAndRelease")
                continue
            await self._async_key(key, "press")
            try:
                await asyncio.sleep(min(hold, KEY_HOLD_MAX))
            finally:
                await self._async_key(key, "release")

    async def _async_key(self, key: str, status: str) -> None:
        name = KEY_NAMES.get(key, key)
        if refused := await self._async_post(KEYS, {f"{_TV}keyvalue": name, f"{_TV}keystatus": status}):
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="local_control_command",
                translation_placeholders={"error": refused},
            )

    async def _async_keyboard_open(self) -> bool:
        body = await self.async_command("get", KEYBOARD)
        return isinstance(body, dict) and body.get(f"{_TV}keyboardEventType") == "showKeyboard"

    async def async_send_text(self, text: str) -> None:
        """Replace what is in the text field; the TV's own keyboard has to be open.

        The TV takes over half a second to answer each text, so of those that came meanwhile only the newest is sent.
        """
        self._text = text
        async with self._text_lock:
            if self._text is None:  # somebody before us took it
                return
            is_open = time.monotonic() - self._text_at < STILL_OPEN or await self._async_keyboard_open()
            text, self._text = self._text, None
            if not is_open:
                said, self._closed_at = time.monotonic() - self._closed_at < SAID_CLOSED, time.monotonic()
                if said:
                    return
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="local_control_keyboard")
            await self._async_post(KEYBOARD, {f"{_TV}text": text})
            self._text_at = time.monotonic()

    async def _async_wake(self) -> None:
        if self.power is False:
            await self.async_turn_on()
            await self._async_until(lambda: self.connected, REACTION)

    async def async_search_web(self, text: str) -> None:
        """Open the browser of the TV with the results. The TV wants a site it knows, but takes the address as well."""
        await self._async_wake()
        body = {f"{_TV}searchSite": "bing", f"{_TV}searchQuery": text, f"{_TV}searchUrl": SEARCH_ENGINE}
        if refused := await self._async_post(SEARCH, body):
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="local_control_command",
                translation_placeholders={"error": refused},
            )

    async def async_open(self, app_id: str) -> bool:
        """Open an app; False = the TV did not show it."""
        await self._async_wake()
        if (refused := await self._async_post(LAUNCH, {f"{_TV}targetAppId": app_id})) is not None:
            _LOGGER.debug("The TV did not open %s: %s", app_id, refused)
            return False
        return await self._async_until(lambda: self.app_id == app_id, REACTION)

    @property
    def app_id(self) -> str | None:
        """Of the app on screen; None = something else or not known."""
        state = self.state
        return state.app_id if state is not None and state.power and state.content_input == "webapp" else None


class LocalEntity(Entity):
    """An entity fed by local control."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, coordinator: HabrewCoordinator, key: str) -> None:
        entry = coordinator.config_entry
        self._local = coordinator.local
        self._attr_translation_key = f"local_{key}"
        self._attr_unique_id = f"{entry.entry_id}_local_{key}"
        self._attr_device_info = tv_device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._local.async_add_listener(self.async_write_ha_state))
