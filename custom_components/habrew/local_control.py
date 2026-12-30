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
import logging
import secrets
import uuid
from collections.abc import Callable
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
from homeassistant.requirements import RequirementsNotFound, async_process_requirements

from .const import CONF_LOCAL_CONTROL, DOMAIN
from .platforms import tv_device_info

if TYPE_CHECKING:
    from .coordinator import HabrewCoordinator

_LOGGER = logging.getLogger(__name__)

REQUIREMENT = "aiosamstream==0.6.1"  # pinned: private functions are used as well
LIBRARY = "aiosamstream.ocf"
PORT = 5684  # the TV gets this address when it is paired
STORAGE_VERSION = 1
DATA_CLOUD = "local_cloud"
DIAL_IN_TIMEOUT = 90  # seconds a paired TV may take to connect
PAIR_ATTEMPTS = 2
RELOAD_GRACE = 30  # seconds the TV stays connected without its config entry (reload)
RESET_SETTLE = 5  # seconds before a TV without an owner is asked for a PIN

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
        # after a reload the TV is still connected
        return server.devices.get(entry_id) or server.allow(entry_id, tv["token"])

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
        device = server.allow(entry_id, token)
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
            if entry_id not in self._listeners:
                await self._async_forget(entry_id)
            raise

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

    async def async_start(self) -> None:
        entry = self.coordinator.config_entry
        cloud = get_cloud(self.hass)
        self._device = await cloud.async_attach(entry.entry_id, self._changed)
        if self._device is not None:
            # the answer to its keep-alive that only TVs of 2022 (Tizen 6.5) want makes newer ones hang up
            self._device.standard_only = _major(entry.data.get("platform_version")) >= 7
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
        self._leave_alone()

    @callback
    def _leave_alone(self) -> None:
        """Ask a TV in standby nothing: a TV asked all night did not wake up in the morning (Samstream #12)."""
        if self._device is None or self.coordinator.active_apps is None:
            return
        polled = self.coordinator.active_apps.data
        if polled is None:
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
        return self._device is not None and self._device.connected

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
        current = "dtv" if state.content_input == "dtv" else state.input_source
        return dict(state.input_sources).get(current) or state.content_title or current

    async def async_command(self, command: str, *args: Any) -> None:
        """Call a command of the library, e.g. ``select_input``."""
        errors = importlib.import_module("aiosamstream.exceptions")
        try:
            if not self.connected:
                raise errors.OcfNotConnectedError("the TV is not connected")
            await getattr(self._device, command)(*args)
        except errors.SamstreamError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="local_control_command",
                translation_placeholders={"error": str(err)},
            ) from err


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
