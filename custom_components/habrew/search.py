"""Searching on a Samsung TV: opens an app with the results of a text from Home Assistant.

Each app takes the text in another way:

* YouTube for Tizen and Nuvio have a script of HA-Brew inside, which opens their own search from any screen.
* The browser of the TV is told by the TV itself (local control).
* Stremio comes from the TV's store, so nothing can be added to it. It is opened, and the text is typed as soon as
  somebody opens the search field there.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import aiohttp
from homeassistant.const import CONF_HOST
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import CONF_SEARCH, DOMAIN, SEARCH_PACKAGES
from .drivers.tizen.youtube import search_url
from .local_control import TYPING
from .playback import SEARCH_PATIENCE
from .stremio import SAMSUNG_APP

if TYPE_CHECKING:
    from .coordinator import HabrewCoordinator

_LOGGER = logging.getLogger(__name__)
TIMEOUT = aiohttp.ClientTimeout(total=5)
POLL = 1.0  # seconds between looks whether the text was taken
LETTERS = 0.5  # seconds without another letter before a text typed on a card is searched
FIELD_PATIENCE = 90  # seconds somebody has to open the search field of Stremio
BROWSER = "Internet"  # what Samsung calls it
YOUTUBE, NUVIO, STREMIO, WEB = "youtube", "nuvio", "stremio", "browser"


def search_supported(coordinator: HabrewCoordinator, subentry_id: str) -> bool:
    """Whether searching can be added to the app when it is installed."""
    release = coordinator.data.releases.get(subentry_id)
    return release is not None and release.package_id in SEARCH_PACKAGES


@dataclass(frozen=True)
class Target:
    kind: str
    name: str
    app_id: str | None = None
    subentry_id: str = ""
    picture: str | None = None


class TvSearch:
    """Searching in the apps of one TV with local control."""

    def __init__(self, coordinator: HabrewCoordinator, open_app: Callable[[str], Awaitable[None]]) -> None:
        self._coordinator = coordinator
        self._local = coordinator.local
        self._open_app = open_app
        self._number = 0  # of the newest search; older ones give up
        self._typed_at = float("-inf")
        self._typing: asyncio.Task[None] | None = None  # waits for the search field of Stremio

    @property
    def targets(self) -> list[Target]:
        coordinator = self._coordinator
        found = []
        for sid, sub in coordinator.app_subentries.items():
            if not (app_id := coordinator.app_id(sid)):
                continue
            release = coordinator.data.releases.get(sid)
            picture = release.icon if release and release.icon else None
            if sub.data.get(CONF_SEARCH) and search_supported(coordinator, sid):
                found.append(Target(YOUTUBE, sub.title, app_id, sid, picture))
            elif sid in coordinator.playback.apps:
                found.append(Target(NUVIO, sub.title, app_id, sid, picture))
        if coordinator.stremio.enabled:
            found.append(Target(STREMIO, "Stremio", SAMSUNG_APP))
        return [*found, Target(WEB, BROWSER)]

    @property
    def on_screen(self) -> Target | None:
        """The app on screen, if it can be searched."""
        shown = self._local.app_id
        return next((target for target in self.targets if shown and target.app_id == shown), None)

    def _find(self, source: str | None) -> Target:
        if source is None:
            if (target := self.on_screen) is not None:
                return target
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="search_where",
                translation_placeholders={"sources": ", ".join(target.name for target in self.targets)},
            )
        wanted = source.strip().casefold()
        for target in self.targets:
            if wanted in (target.name.casefold(), target.kind, target.app_id and target.app_id.casefold()):
                return target
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="unknown_source", translation_placeholders={"source": source}
        )

    async def async_search(self, text: str, source: str | None = None) -> None:
        """Open the app (``source``: its name; None = the one on screen) with the results."""
        if not (text := text.strip()):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="search_empty")
        target = self._find(source)
        number = self._next()
        if target.kind == WEB:
            await self._local.async_search_web(text)
            return
        if self._local.app_id != target.app_id:
            await self._open_app(target.app_id)
        if target.kind == STREMIO:
            self._typing = self._coordinator.config_entry.async_create_background_task(
                self._coordinator.hass, self._async_type(text, number), f"{DOMAIN} search in Stremio"
            )
            return
        if target.kind == NUVIO:
            taken = await self._coordinator.playback.async_search(target.subentry_id, text)
        else:
            taken = await self._async_youtube(target, text, number)
        if not taken and number == self._number:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="search_not_taken",
                translation_placeholders={"app": target.name},
            )

    async def async_typed(self, text: str) -> bool:
        """A text for the text field: YouTube has none, so it is searched at once. False = another app is on screen."""
        target = self.on_screen
        if target is None or target.kind != YOUTUBE:
            return False
        number = self._next()
        self._typed_at = time.monotonic()
        await asyncio.sleep(LETTERS)
        if number == self._number and text.strip():
            await self.async_search(text, target.app_id)
        return True

    def entered(self) -> bool:
        """Enter after a text typed to YouTube: it is searched already, the key would press what is on screen."""
        target, typed_at = self.on_screen, self._typed_at
        self._typed_at = float("-inf")
        return target is not None and target.kind == YOUTUBE and time.monotonic() - typed_at < TYPING

    def _next(self) -> int:
        self._number += 1
        if self._typing is not None:
            self._typing.cancel()
            self._typing = None
        return self._number

    async def _async_youtube(self, target: Target, text: str, number: int) -> bool:
        host = self._coordinator.config_entry.data[CONF_HOST]
        key = self._coordinator.playback_webhook(target.subentry_id)
        session = async_get_clientsession(self._coordinator.hass)

        async def ask(method: str, action: str, **kwargs: Any) -> bool | None:
            """Whether the page took the text; None = the app has no search in it."""
            async with session.request(method, search_url(host, key, action), timeout=TIMEOUT, **kwargs) as response:
                if response.status != 200:
                    return None
                return (await response.json()).get("taken") is True

        method, action, kwargs = "POST", "search", {"json": {"q": text}}
        try:
            async with asyncio.timeout(SEARCH_PATIENCE):
                while number == self._number:
                    try:
                        if (taken := await ask(method, action, **kwargs)) is not False:
                            return taken is True
                        method, action, kwargs = "GET", "state", {}  # it has the text, the page is still starting
                    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                        _LOGGER.debug("%s does not answer yet: %s", target.name, err)
                    await asyncio.sleep(POLL)
        except TimeoutError:
            pass
        return False

    async def _async_type(self, text: str, number: int) -> None:
        """Type the text once the search field of Stremio is open."""
        try:
            async with asyncio.timeout(FIELD_PATIENCE):
                while number == self._number:
                    if self._local.app_id == SAMSUNG_APP and await self._local.async_keyboard_open():
                        await self._local.async_send_text(text)
                        return
                    await asyncio.sleep(POLL)
        except (HomeAssistantError, TimeoutError) as err:
            _LOGGER.debug("The text for Stremio was not typed: %r", err)
