"""Messages from Home Assistant on the screen of a Samsung TV.

HA-Brew installs its own small app on the TV ("HA-Brew Messages", drivers/tizen/messages). It listens on the
local network and shows what it gets in the TV's notification banner, over whatever is on screen. It also opens
an app when the TV turns on; which one is chosen here and kept on the TV, so that works without Home Assistant.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable, Coroutine
from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant.components.notify import ATTR_DATA, ATTR_TITLE, BaseNotificationService
from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN
from homeassistant.const import CONF_HOST
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import slugify

from .const import CONF_SOURCE, DOMAIN, SOURCE_MESSAGES
from .drivers.base import DeviceError
from .drivers.tizen.messages import MESSAGES_PORT
from .drivers.tizen.rest import TizenRest
from .youtube import YoutubeWatch

if TYPE_CHECKING:
    from .coordinator import HabrewCoordinator

_LOGGER = logging.getLogger(__name__)

DEFAULT_DURATION = 10  # seconds
MIN_DURATION, MAX_DURATION = 3, 60
MAX_TITLE, MAX_MESSAGE = 100, 1000
TIMEOUT = aiohttp.ClientTimeout(total=5)
# The TV sometimes stops the service (it needs the memory) and starts it again a little later.
RETRY_DELAYS = (2, 3, 5, 5, 5)
START_ATTEMPTS = 6  # how often the app is asked after an install whether it runs
START_DELAY = 2


def messages_subentry(coordinator: HabrewCoordinator) -> str | None:
    """Subentry id of HA-Brew Messages, if this TV has it."""
    return next(
        (sid for sid, s in coordinator.app_subentries.items() if s.data.get(CONF_SOURCE) == SOURCE_MESSAGES), None
    )


class TvMessages:
    """Talks to HA-Brew Messages on one TV."""

    def __init__(self, hass: HomeAssistant, coordinator: HabrewCoordinator) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.rest = TizenRest(
            async_get_clientsession(hass, verify_ssl=False), coordinator.config_entry.data.get(CONF_HOST, "")
        )
        self.power_on: dict[str, Any] | None = None  # what the app on the TV says about opening an app
        self._syncing = False
        self.wants_youtube = False  # the app on the TV takes the answer (1.2.3 or newer)
        self.youtube = YoutubeWatch(hass, coordinator)
        self._takes_front = False  # 1.2.5 or newer
        self._takes_exit = False  # 1.2.6 or newer
        self._front: str | None = None  # app subentry id that reported last that it is on screen

    def _url(self, path: str) -> str:
        return f"http://{self.coordinator.config_entry.data[CONF_HOST]}:{MESSAGES_PORT}{path}"

    def _error(self, key: str, error: str = "") -> HomeAssistantError:
        return HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key=key,
            translation_placeholders={"tv": self.coordinator.config_entry.title, "error": error},
        )

    async def async_health(self) -> dict[str, Any] | None:
        """What the app says about itself, None = it does not run (or the TV is off)."""
        try:
            async with async_get_clientsession(self.hass).get(self._url("/health"), timeout=TIMEOUT) as resp:
                data = await resp.json()
        except (aiohttp.ClientError, TimeoutError, ValueError):
            return None
        return data if isinstance(data, dict) and data.get("app") == "ha-brew-messages" else None

    async def _tv_is_on(self) -> bool:
        try:
            return await self.rest.power_state() in (None, "on")
        except DeviceError:
            return False

    async def async_send(self, message: str, title: str | None = None, duration: Any = None) -> None:
        try:
            seconds = int(float(duration)) if duration is not None else DEFAULT_DURATION
        except (TypeError, ValueError):
            seconds = DEFAULT_DURATION
        body = {
            "id": uuid.uuid4().hex,  # the TV shows a message sent twice only once
            "title": (title or "Home Assistant").strip()[:MAX_TITLE],
            "message": message.strip()[:MAX_MESSAGE],
            "duration": max(MIN_DURATION, min(MAX_DURATION, seconds)),
        }
        for delay in (*RETRY_DELAYS, None):
            try:
                status, text = await self._post("/notify", body)
                break
            except (aiohttp.ClientError, TimeoutError) as err:
                if delay is None or not await self._tv_is_on():
                    raise self._error("messages_unreachable", str(err) or type(err).__name__) from err
                _LOGGER.debug("HA-Brew Messages does not answer (%s), trying again in %s s", err, delay)
            await asyncio.sleep(delay)
        if status == 403:
            raise self._error("messages_rejected")
        if status != 200:
            raise self._error("messages_failed", text[:200])

    async def _post(self, path: str, body: dict[str, Any]) -> tuple[int, str]:
        async with async_get_clientsession(self.hass).post(
            self._url(path),
            json=body,
            headers={"X-HA-Brew-Token": self.coordinator.messages_token},
            timeout=TIMEOUT,
        ) as resp:
            return resp.status, await resp.text()

    # ------------------------------------------------------------------ an app when the TV turns on

    @callback
    def async_tv_is_on(self, just_turned_on: bool) -> None:
        """Called with every poll while the TV is on."""
        if messages_subentry(self.coordinator) is None or self._syncing:
            return
        if just_turned_on or self.power_on is None or self.coordinator.power_on_app:
            self.coordinator.config_entry.async_create_background_task(
                self.hass, self.async_sync(), f"{DOMAIN} messages sync"
            )

    def _wanted(self) -> dict[str, Any]:
        """The choice as the TV gets it."""
        coordinator = self.coordinator
        own = messages_subentry(coordinator)
        chosen = coordinator.app_id(coordinator.power_on_app) if coordinator.power_on_app else None
        others = {coordinator.app_id(sid) for sid in coordinator.app_subentries if sid != own} - {None, chosen}
        return {"power_on_app": chosen, "other_apps": sorted(others), "return_to_app": coordinator.return_to_app}

    async def async_sync(self, raise_errors: bool = False) -> None:
        """Make the TV know the chosen app and read what it did last time. Quiet while the TV is off."""
        self._syncing = True
        try:
            info = await self._sync(raise_errors)
        finally:
            self._syncing = False
        if info is not None and info != self.power_on:
            self.power_on = info
            self.coordinator.async_update_listeners()

    async def _sync(self, raise_errors: bool) -> dict[str, Any] | None:
        health = await self.async_health()
        if health is None:
            return None
        info = health.get("power_on")
        if not isinstance(info, dict):  # version 1.0.0
            if raise_errors and self.coordinator.power_on_app:
                raise self._error("messages_outdated")
            return {}
        self.wants_youtube = "youtube_open" in info
        if self.wants_youtube and info["youtube_open"] != self.youtube.told:
            self.youtube.told = None  # the TV restarted the app, tell it again
        self._takes_front = "shown" in info
        self._takes_exit = "exited" in info
        front = self._reported_front()
        if front is not None and front != info.get("on_screen"):
            await self.async_tell_front(front)  # the first try got lost, or the TV restarted the app
        wanted = self._wanted()
        if "return_to_app" not in info:  # version 1.1.0
            if raise_errors and self.coordinator.return_to_app:
                raise self._error("messages_outdated")
            wanted.pop("return_to_app")
        if {key: info.get("app" if key == "power_on_app" else key) for key in wanted} != wanted:
            try:
                status, text = await self._post("/config", wanted)
            except (aiohttp.ClientError, TimeoutError) as err:
                _LOGGER.debug("The app to open could not be sent to the TV: %s", err)
                return None  # the next poll tries again
            if status != 200:
                _LOGGER.debug("The TV refused the app to open: HTTP %s %s", status, text[:200])
                if raise_errors:
                    raise self._error("messages_rejected")
                return None
            info = (await self.async_health() or {}).get("power_on") or info
        # what changes all the time would only write new states
        return {key: info.get(key) for key in ("app", "return_to_app", "saved", "tracking", "result")}

    # ------------------------------------------------------------------ which app is on screen
    #
    # The TV does not tell its apps. The one on the TV takes the app that started last for the one on screen,
    # which is wrong for an app that comes back from the background: leaving it would not return to the chosen one.

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        return self.coordinator.playback.async_add_listener(self._async_playback_changed)

    def _reported_front(self) -> str | None:
        sid = self.coordinator.playback.on_screen()
        return self.coordinator.app_id(sid) if sid else None

    @callback
    def _async_playback_changed(self) -> None:
        front = self._reported_front()
        if front == self._front:
            return
        self._front = front
        if front is not None:
            self.async_app_opened(front)

    @callback
    def async_app_opened(self, app_id: str) -> None:
        """It is on screen now, also when it only came back from the background."""
        if self._takes_front:
            self.coordinator.config_entry.async_create_background_task(
                self.hass, self.async_tell_front(app_id), f"{DOMAIN} messages front"
            )

    @callback
    def async_app_left(self, app_id: str) -> None:
        """Somebody left it with Back. The TV may have missed that it was open at all."""
        if self._takes_exit:
            self.coordinator.config_entry.async_create_background_task(
                self.hass, self.async_tell_front(app_id, closed=True), f"{DOMAIN} messages left"
            )

    async def async_tell_front(self, app_id: str, *, closed: bool = False) -> None:
        """Quiet when it fails: the next poll of the TV tries again (only for the app on screen)."""
        if not (self._takes_front and self.coordinator.return_to_app):
            return
        try:
            await self._post("/front", {"app": app_id, "closed": True} if closed else {"app": app_id})
        except (aiohttp.ClientError, TimeoutError) as err:
            _LOGGER.debug("The app on screen could not be sent to the TV: %s", err)

    async def async_tell_youtube(self, is_open: bool) -> bool:
        """Whether the app on the TV took it."""
        try:
            status, _ = await self._post("/youtube", {"open": is_open})
        except (aiohttp.ClientError, TimeoutError):
            return False
        return status == 200

    async def async_ensure_running(self, version: str) -> None:
        """After an install: the TV does not start the service by itself, opening the app does."""
        for attempt in range(START_ATTEMPTS):
            if attempt:
                await asyncio.sleep(START_DELAY)
            health = await self.async_health()
            if health and health.get("version") == version:
                if not health.get("supported"):
                    raise self._error("messages_unsupported")
                await self.async_sync()
                return
            if attempt == 1:
                try:
                    async with self.coordinator.tv_lock:
                        await self.coordinator.device.launch(self._app_id())
                except (DeviceError, ValueError, TimeoutError, OSError) as err:
                    _LOGGER.debug("Opening HA-Brew Messages failed: %s", err)
        raise self._error("messages_not_started")

    def _app_id(self) -> str:
        sid = messages_subentry(self.coordinator)
        return (self.coordinator.app_id(sid) if sid else None) or ""


class TvNotificationService(BaseNotificationService):
    """Classic action ``notify.ha_brew_<tv>``, next to the notify entity.

    Integrations and scripts that forward notifications often take only such an action, not an entity.
    """

    def __init__(self, messages: TvMessages) -> None:
        self._messages = messages

    async def async_send_message(self, message: str, **kwargs: Any) -> None:
        data = kwargs.get(ATTR_DATA) or {}
        await self._messages.async_send(str(message), kwargs.get(ATTR_TITLE), data.get("duration"))


async def async_setup_action(
    hass: HomeAssistant, coordinator: HabrewCoordinator
) -> Callable[[], Coroutine[Any, Any, None]]:
    """Register the action for this TV, returns what removes it."""
    base = name = f"ha_brew_{slugify(coordinator.config_entry.title)}"
    number = 2
    while hass.services.has_service(NOTIFY_DOMAIN, name):
        name, number = f"{base}_{number}", number + 1
    service = TvNotificationService(coordinator.messages)
    await service.async_setup(hass, name, name)
    await service.async_register_services()
    return service.async_unregister_services
