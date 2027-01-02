"""Coordinator: keeps track of installed apps on the TV and the newest available packages."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import secrets
import shutil
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field, fields
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any

from awesomeversion import AwesomeVersion, AwesomeVersionException
from homeassistant.components import webhook
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import CONF_HOST
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import certificates
from .catalog import WEBOS_REPOSITORIES, WEBOSBREW_URL, CatalogClient, CatalogError, parse_webosbrew
from .const import (
    CERT_WARN_DAYS,
    CONF_ASSET_PATTERN,
    CONF_BROADCAST,
    CONF_CATALOG_KEY,
    CONF_CERT_ID,
    CONF_CERTIFICATE,
    CONF_EXPIRES,
    CONF_EXTRA_REPOS,
    CONF_MAC,
    CONF_PASSPHRASE,
    CONF_PIN,
    CONF_PLAYBACK,
    CONF_PRERELEASES,
    CONF_READY_ENTITY,
    CONF_REPO,
    CONF_SEARCH,
    CONF_SETTINGS,
    CONF_SOURCE,
    CONF_SSH_KEY,
    CONF_TURN_OFF,
    CONF_TURN_OFF_ENTITY,
    CONF_WAKE_ENTITY,
    CONF_WAKE_METHOD,
    CONF_WAKE_TIMEOUT,
    CONFIRM_ATTEMPTS,
    CONFIRM_DELAY,
    DEFAULT_WAKE_TIMEOUT,
    DEVMODE_RESET_INTERVAL,
    DEVMODE_WARN_HOURS,
    DOMAIN,
    MESSAGES_ICON_URL,
    PANEL_LINK,
    PIN_LOCAL,
    PIN_TAG,
    PLATFORM_TIZEN,
    PLATFORM_WEBOS,
    READY_DOMAINS,
    READY_STATES,
    SOURCE_CATALOG,
    SOURCE_GITHUB,
    SOURCE_MESSAGES,
    STORAGE_VERSION,
    SUBENTRY_APP,
    SUBENTRY_CERTIFICATE,
    TURN_OFF_DELAY,
    TURN_OFF_DOMAINS,
    TV_TIMEOUT,
    UPDATE_INTERVAL,
    USER_AGENT,
    WAKE_ENTITY,
    WAKE_NONE,
    WAKE_WOL,
)
from .drivers.base import (
    DeviceAuthError,
    DeviceConnectError,
    DeviceError,
    InstallError,
    LaunchError,
    UninstallError,
)
from .drivers.tizen import (
    CertificateError,
    TizenDevice,
    UserSettingsError,
    apply_settings,
    build_messages_app,
    inject_youtube,
    messages_changelog,
    missing_settings,
    resign_wgt,
)
from .drivers.webos import DevModeError, WebosDevice, check_session, inject_youtube_ipk, reset_session
from .drivers.wol import send_magic_packet
from .github import GitHubClient, GitHubError, ReleaseAsset
from .local_control import LocalControl
from .messages import TvMessages
from .platforms import PlatformSpec, spec_for, tv_entries
from .playback import PlaybackReceiver, is_youtube, playback_supported, playback_url
from .stremio import StremioWatch

_LOGGER = logging.getLogger(__name__)

WAKE_POLL = 3  # seconds between reachability checks while waking up
WAKE_SETTLE = 2  # extra wait after the TV starts answering

type HabrewConfigEntry = ConfigEntry[HabrewCoordinator]
KEEP: Any = object()  # "leave it as it is", where None means something else


@dataclass
class AppRelease:
    """Newest published package for one app subentry."""

    url: str
    tag: str
    asset_name: str
    release_url: str
    release_notes: str
    version: str
    package_id: str
    app_id: str
    name: str
    required_version: str
    sha256: str = ""
    icon: str = ""
    tv_version: str = ""  # what the TV will report, when that differs from ``version`` (Jellyfin)
    catalog_key: str = ""
    cert_level: str = ""  # "partner" = needs a Partner certificate
    user_settings: dict[str, Any] | None = None  # what the user has to fill in before installing

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppRelease:
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in names})


@dataclass
class DevModeInfo:
    """LG Developer Mode session as last seen at LG (webOS only)."""

    remaining: int | None = None  # seconds
    checked_at: str | None = None  # ISO timestamps
    last_reset: str | None = None
    error: str | None = None

    @property
    def remaining_hours(self) -> float | None:
        return round(self.remaining / 3600, 1) if self.remaining is not None else None

    @property
    def expires_at(self) -> datetime | None:
        if self.remaining is None or not self.checked_at:
            return None
        checked = dt_util.parse_datetime(self.checked_at)
        return checked + timedelta(seconds=self.remaining) if checked else None


@dataclass
class HabrewData:
    """Snapshot shared by all entities of one TV."""

    reachable: bool = False
    apps: dict[str, Any] = field(default_factory=dict)  # TizenApp | WebosApp by package id
    releases: dict[str, AppRelease] = field(default_factory=dict)  # by subentry id
    errors: dict[str, str] = field(default_factory=dict)  # by subentry id
    devmode: DevModeInfo | None = None


def _version_tuple(text: str) -> tuple[int, ...]:
    """ "6.0" → (6, 0); anything unparsable → ()."""
    parts = []
    for part in (text or "").strip().split("."):
        if not part.isdigit():
            break
        parts.append(int(part))
    return tuple(parts)


def _older(current: str, required: str) -> bool:
    """True if ``current`` is lower than ``required``; missing parts count as zero, unknown versions pass."""
    cur, req = _version_tuple(current), _version_tuple(required)
    if not cur or not req:
        return False
    size = max(len(cur), len(req))
    return cur + (0,) * (size - len(cur)) < req + (0,) * (size - len(req))


def get_github_client(hass: HomeAssistant) -> GitHubClient:
    """One client (and ETag cache) for all TVs."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if "github" not in domain_data:
        domain_data["github"] = GitHubClient(async_get_clientsession(hass), USER_AGENT)
    return domain_data["github"]


def update_extra_repos(hass: HomeAssistant) -> None:
    """Collect the additional LG repositories of all TVs into the shared catalog."""
    urls = [
        url
        for entry in tv_entries(hass)
        if spec_for(entry.data).key == PLATFORM_WEBOS
        for url in entry.options.get(CONF_EXTRA_REPOS) or []
    ]
    get_catalog_client(hass, PLATFORM_WEBOS).set_extra([*WEBOS_REPOSITORIES, *urls])


def get_catalog_client(hass: HomeAssistant, platform: str = PLATFORM_TIZEN) -> CatalogClient:
    """One catalog cache per platform, shared by all TVs."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    key = "catalog" if platform == PLATFORM_TIZEN else f"catalog_{platform}"
    if key not in domain_data:
        session = async_get_clientsession(hass)
        if platform == PLATFORM_WEBOS:
            domain_data[key] = CatalogClient(session, USER_AGENT, WEBOSBREW_URL, parse_webosbrew)
        else:
            domain_data[key] = CatalogClient(session, USER_AGENT)
    return domain_data[key]


class HabrewCoordinator(DataUpdateCoordinator[HabrewData]):
    """Polls one TV, GitHub and the catalog for its apps."""

    config_entry: HabrewConfigEntry

    def __init__(self, hass: HomeAssistant, entry: HabrewConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=UPDATE_INTERVAL,
        )
        self.spec: PlatformSpec = spec_for(entry.data)
        self.device = self._create_device()
        self.github = get_github_client(hass)
        self.catalog = get_catalog_client(hass, self.spec.key)
        self._devmode_token: str | None = None
        # what HA-Brew installed last, by subentry id: {"url": release url, "version": its version,
        # "tv_version": version the TV reported afterwards}
        self.installed_releases: dict[str, dict[str, str]] = {}
        # apps that come from somewhere else now -> the source of the one still on the TV, to be uninstalled first
        self.replacing: dict[str, str] = {}
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}")
        self._cache_dir = certificates.cache_dir(hass, entry.entry_id)
        self.tv_lock = asyncio.Lock()
        self.progress: dict[str, int] = {}  # subentry id -> percent while installing
        self.data = HabrewData()
        self._woken_by_us = False  # HA-Brew turned the TV on for an install; turn it off afterwards
        self._turn_off_cancel: CALLBACK_TYPE | None = None
        self.seen: set[str] = set()  # apps that were on the TV at some point (to notice when it lost them)
        self.cert_privileges: dict[str, str] = {}  # certificate subentry id -> Public | Partner
        self._jobs = 0  # running installs/uninstalls
        self._idle = asyncio.Event()
        self._idle.set()
        self.reload_pending = False
        self.active_apps: Any = None  # ActiveAppCoordinator (Samsung only), set in async_setup_entry
        self._playback_webhooks: dict[str, str] = {}  # subentry id -> webhook id built into the installed app
        self.playback = PlaybackReceiver(hass, self)
        self._messages_token = ""
        self.messages = TvMessages(hass, self)
        self.stremio = StremioWatch(hass, self)
        self.local = LocalControl(hass, self)
        self.power_on_app: str | None = None  # app subentry HA-Brew Messages opens when the TV turns on
        self.return_to_app = False  # … and when another app closes

    # ------------------------------------------------------------------ helpers

    @property
    def is_webos(self) -> bool:
        return self.spec.key == PLATFORM_WEBOS

    def _create_device(self) -> TizenDevice | WebosDevice:
        data = self.config_entry.data
        if self.is_webos:
            return WebosDevice(data[CONF_HOST], data[CONF_SSH_KEY], data[CONF_PASSPHRASE])
        return TizenDevice(data[CONF_HOST])

    @property
    def app_subentries(self) -> dict[str, ConfigSubentry]:
        return {sid: s for sid, s in self.config_entry.subentries.items() if s.subentry_type == SUBENTRY_APP}

    def installed_app(self, subentry_id: str) -> Any | None:
        release = self.data.releases.get(subentry_id)
        if release is None:
            return None
        return self.data.apps.get(release.package_id) or next(
            (a for a in self.data.apps.values() if a.app_id == release.app_id), None
        )

    def app_id(self, subentry_id: str) -> str | None:
        """Tizen/webOS application id of an app subentry (installed copy first, then the release)."""
        app = self.installed_app(subentry_id)
        if app is not None and app.app_id:
            return app.app_id
        release = self.data.releases.get(subentry_id)
        return release.app_id if release and release.app_id else None

    def subentry_of(self, app_id: str | None) -> str | None:
        """The managed app with this application id."""
        return next((sid for sid in self.app_subentries if app_id and self.app_id(sid) == app_id), None)

    def _is_done(self, subentry_id: str) -> bool:
        """HA-Brew installed exactly the current release and the TV still reports the version from then."""
        release = self.data.releases.get(subentry_id)
        app = self.installed_app(subentry_id)
        done = self.installed_releases.get(subentry_id)
        if not (release and app and done) or done.get("tv_version") != app.version:
            return False
        return done.get("url") == release.url or done.get("version") == release.version

    def installed_version(self, subentry_id: str) -> str | None:
        """Version on the TV; for packages that always report the same one, what HA-Brew installed."""
        app = self.installed_app(subentry_id)
        if app is None:
            return None
        release = self.data.releases.get(subentry_id)
        done = self.installed_releases.get(subentry_id) or {}
        if release and release.tv_version == app.version == done.get("tv_version") and done.get("version"):
            return done["version"]
        return app.version

    def latest_version(self, subentry_id: str) -> str | None:
        """Version to offer. A catalog may describe a release with another version string than the
        one the TV reports after installing it; once HA-Brew installed exactly this release and the
        TV still reports that version, the app counts as up to date."""
        release = self.data.releases.get(subentry_id)
        if release is None:
            return None
        return self.installed_version(subentry_id) if self._is_done(subentry_id) else release.version

    def change_source(self, subentry_id: str, old: str, new: str) -> None:
        """The app gets its versions from somewhere else from now on.

        Forks installed over each other were reported to misbehave, so the one on the TV goes first.
        """
        self.data.releases.pop(subentry_id, None)
        if self.replacing.get(subentry_id) == new:
            del self.replacing[subentry_id]  # back before anything was installed
        else:
            self.replacing.setdefault(subentry_id, old)
        self._save()

    def playback_webhook(self, subentry_id: str) -> str:
        """Webhook the app reports playback to; stays the same, the installed app has it built in."""
        if subentry_id not in self._playback_webhooks:
            self._playback_webhooks[subentry_id] = webhook.async_generate_id()
            self._save()
        return self._playback_webhooks[subentry_id]

    @property
    def messages_token(self) -> str:
        """What HA-Brew Messages expects with every message; stays the same, the installed app has it built in."""
        if not self._messages_token:
            self._messages_token = secrets.token_urlsafe(24)
            self._save()
        return self._messages_token

    async def async_set_power_on_app(self, subentry_id: str | None = KEEP, return_to_app: bool | None = None) -> None:
        """Choose what the TV opens when it turns on (None = nothing) and whether also when another app closes.

        The TV learns it right away if it is on.
        """
        if subentry_id is not KEEP:
            self.power_on_app = subentry_id
        if return_to_app is not None:
            self.return_to_app = return_to_app
        self._save()
        self.async_update_listeners()
        await self.messages.async_sync(raise_errors=True)

    def is_pinned(self, subentry_id: str) -> bool:
        subentry = self.config_entry.subentries.get(subentry_id)
        return bool(subentry and subentry.data.get(CONF_PIN))

    def is_missing(self, subentry_id: str) -> bool:
        """The app was on the TV before and is gone now (LG Developer Mode expired, TV reset …)."""
        return (
            subentry_id in self.seen and subentry_id in self.data.releases and self.installed_app(subentry_id) is None
        )

    def _remember_seen(self) -> None:
        self.seen.update(sid for sid in self.app_subentries if self.installed_app(sid) is not None)

    def settings_missing(self, subentry_id: str) -> list[str]:
        """Keys of required settings the user has not filled in yet."""
        release = self.data.releases.get(subentry_id)
        subentry = self.config_entry.subentries.get(subentry_id)
        if release is None or subentry is None:
            return []
        return missing_settings(release.user_settings, subentry.data.get(CONF_SETTINGS))

    def _check_platform(self, release: AppRelease) -> None:
        """Refuse before uploading when the package needs a newer Tizen/webOS than the TV runs."""
        current = self.config_entry.data.get("platform_version", "")
        if _older(current, release.required_version):
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="platform_too_old",
                translation_placeholders={
                    "os": self.spec.os_name,
                    "required": release.required_version,
                    "current": current,
                },
            )

    # ------------------------------------------------------------------ jobs

    @asynccontextmanager
    async def _job(self) -> AsyncIterator[None]:
        """Marks an install/uninstall; the entry is not reloaded while one runs."""
        self._jobs += 1
        self._idle.clear()
        try:
            yield
        finally:
            self._jobs -= 1
            if not self._jobs:
                self._idle.set()

    async def async_wait_idle(self) -> None:
        await self._idle.wait()

    def _cache_path(self, subentry_id: str) -> Path:
        return self._cache_dir / f"{subentry_id}{self.spec.suffix}"

    async def async_load(self) -> None:
        """Restore the last known state so entities have values while the TV is off."""
        stored = await self._store.async_load() or {}
        app_cls = self.spec.app_cls
        app_names = {f.name for f in fields(app_cls)}
        devmode = None
        if self.is_webos:
            dm = stored.get("devmode") or {}
            devmode = DevModeInfo(**{k: v for k, v in dm.items() if k in {f.name for f in fields(DevModeInfo)}})
            self._devmode_token = stored.get("devmode_token")
        self.installed_releases = {k: v for k, v in (stored.get("installed") or {}).items() if k in self.app_subentries}
        self.replacing = {k: v for k, v in (stored.get("replacing") or {}).items() if k in self.app_subentries}
        self._playback_webhooks = {k: v for k, v in stored.get("playback", {}).items() if k in self.app_subentries}
        self._messages_token = stored.get("messages_token") or ""
        power_on_app = stored.get("power_on_app")
        self.power_on_app = power_on_app if power_on_app in self.app_subentries else None
        self.return_to_app = bool(stored.get("return_to_app"))
        self.seen = {k for k in stored.get("seen", self.installed_releases) if k in self.app_subentries}
        await self.hass.async_add_executor_job(self._clean_cache, set(self.app_subentries))
        self.data = HabrewData(
            reachable=False,
            apps={
                k: app_cls(**{kk: vv for kk, vv in v.items() if kk in app_names})
                for k, v in stored.get("apps", {}).items()
            },
            releases={
                k: AppRelease.from_dict(v) for k, v in stored.get("releases", {}).items() if k in self.app_subentries
            },
            devmode=devmode,
        )

    def _payload(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "apps": {k: asdict(v) for k, v in self.data.apps.items()},
            "releases": {k: asdict(v) for k, v in self.data.releases.items()},
            "installed": self.installed_releases,
            "replacing": self.replacing,
            "seen": sorted(self.seen),
            "playback": self._playback_webhooks,
            "messages_token": self._messages_token,
            "power_on_app": self.power_on_app,
            "return_to_app": self.return_to_app,
        }
        if self.is_webos:
            out["devmode"] = asdict(self.data.devmode) if self.data.devmode else None
            out["devmode_token"] = self._devmode_token
        return out

    def _save(self) -> None:
        self._store.async_delay_save(self._payload, 5)

    async def async_flush(self) -> None:
        """Write pending state now (the entry reloads whenever an app is added or removed)."""
        if self._turn_off_cancel is not None:
            # the reloaded entry takes over the countdown
            self.hass.data.setdefault(DOMAIN, {}).setdefault("turn_off", {})[self.config_entry.entry_id] = (
                time.monotonic()
            )
        self._cancel_turn_off()
        await self._store.async_save(self._payload())

    def resume_turn_off(self) -> None:
        """Continue a countdown that a reload of the entry interrupted."""
        stopped = self.hass.data.setdefault(DOMAIN, {}).setdefault("turn_off", {}).pop(self.config_entry.entry_id, None)
        if stopped is not None and time.monotonic() - stopped < 4 * TURN_OFF_DELAY:
            self._woken_by_us = True
            self._schedule_turn_off()

    # ------------------------------------------------------------------ polling

    async def _async_update_data(self) -> HabrewData:
        data = HabrewData(
            reachable=self.data.reachable,
            apps=dict(self.data.apps),
            releases={k: v for k, v in self.data.releases.items() if k in self.app_subentries},
            errors={},
            devmode=self.data.devmode,
        )
        if not self.tv_lock.locked():
            await self._refresh_tv(data)
        if self.is_webos:
            await self._refresh_devmode(data)
        for subentry_id, subentry in self.app_subentries.items():
            try:
                if (subentry.data.get(CONF_PIN) or "").startswith(PIN_LOCAL):
                    await self._refresh_local_release(data, subentry_id)
                elif subentry.data.get(CONF_SOURCE) == SOURCE_CATALOG:
                    await self._refresh_catalog_release(data, subentry_id, subentry)
                elif subentry.data.get(CONF_SOURCE) == SOURCE_MESSAGES:
                    data.releases[subentry_id] = await self.hass.async_add_executor_job(self._messages_release)
                else:
                    await self._refresh_github_release(data, subentry_id, subentry)
            except (GitHubError, CatalogError, ValueError) as err:
                data.errors[subentry_id] = str(err)
                _LOGGER.warning("%s: %s", subentry.title, err)
        self.data = data
        self._remember_seen()
        self._update_certificate_issues()
        self._save()
        return data

    async def async_refresh_tv(self) -> None:
        """Re-read the app list from the TV only (used by the panel)."""
        data = HabrewData(
            reachable=self.data.reachable,
            apps=dict(self.data.apps),
            releases=self.data.releases,
            errors=self.data.errors,
            devmode=self.data.devmode,
        )
        try:
            await self._refresh_tv(data)
        except ConfigEntryAuthFailed:
            data.reachable = False
            self.config_entry.async_start_reauth(self.hass)
        self.data = data
        self._remember_seen()
        self.async_set_updated_data(data)
        self._save()

    async def _refresh_tv(self, data: HabrewData) -> None:
        try:
            async with self.tv_lock:
                apps = await asyncio.wait_for(self.device.list_apps(), TV_TIMEOUT * 5)
                if self.is_webos:
                    self._devmode_token = await asyncio.wait_for(self.device.session_token(), TV_TIMEOUT * 2)
        except DeviceAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except (DeviceConnectError, TimeoutError, OSError):
            data.reachable = False
            return
        except DeviceError as err:
            _LOGGER.debug("Reading app list failed: %s", err)
            data.reachable = False
            return
        data.reachable = True
        data.apps = {a.package_id or a.app_id: a for a in apps}

    # ------------------------------------------------------------------ webOS Developer Mode session

    async def _refresh_devmode(self, data: HabrewData, force_reset: bool = False) -> None:
        """Check the session at LG and restart it once a day (works while the TV is off)."""
        info = DevModeInfo(**asdict(data.devmode)) if data.devmode else DevModeInfo()
        data.devmode = info
        if not self._devmode_token:
            info.error = "Session token not read yet - turn the TV on once."
            self._update_devmode_issue(info)
            return
        session = async_get_clientsession(self.hass)
        now = dt_util.utcnow()
        last_reset = dt_util.parse_datetime(info.last_reset) if info.last_reset else None
        try:
            if force_reset or last_reset is None or now - last_reset >= DEVMODE_RESET_INTERVAL:
                await reset_session(session, self._devmode_token, USER_AGENT)
                info.last_reset = now.isoformat()
            info.remaining = await check_session(session, self._devmode_token, USER_AGENT)
            info.checked_at = now.isoformat()
            info.error = None
        except DevModeError as err:
            info.error = str(err)
            _LOGGER.warning("%s: Developer Mode session: %s", self.config_entry.title, err)
        self._update_devmode_issue(info)

    def _update_devmode_issue(self, info: DevModeInfo) -> None:
        issue_id = f"devmode_{self.config_entry.entry_id}"
        hours = info.remaining_hours
        if info.error and info.checked_at is None and not self._devmode_token:
            return  # nothing known yet; no point in alarming before the first contact
        if info.error or (hours is not None and hours < DEVMODE_WARN_HOURS):
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                learn_more_url=PANEL_LINK,
                severity=ir.IssueSeverity.ERROR if (hours is not None and hours < 72) else ir.IssueSeverity.WARNING,
                translation_key="devmode_expiring",
                translation_placeholders={
                    "tv": self.config_entry.title,
                    "hours": str(int(hours)) if hours is not None else "?",
                    "error": info.error or "-",
                },
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    async def async_extend_devmode(self) -> None:
        """Restart the Developer Mode session now (button / panel)."""
        if not self._devmode_token or (self.data.devmode and self.data.devmode.error):
            try:
                async with self.tv_lock:
                    self._devmode_token = await asyncio.wait_for(self.device.session_token(), TV_TIMEOUT * 2)
            except (DeviceError, TimeoutError, OSError) as err:
                if not self._devmode_token:
                    raise HomeAssistantError(
                        translation_domain=DOMAIN,
                        translation_key="tv_unreachable",
                        translation_placeholders={"error": str(err)},
                    ) from err
        data = HabrewData(
            reachable=self.data.reachable,
            apps=self.data.apps,
            releases=self.data.releases,
            errors=self.data.errors,
            devmode=self.data.devmode,
        )
        await self._refresh_devmode(data, force_reset=True)
        self.async_set_updated_data(data)
        self._save()
        if data.devmode and data.devmode.error:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="devmode_failed",
                translation_placeholders={"error": data.devmode.error},
            )

    async def _find_asset(self, subentry: ConfigSubentry) -> ReleaseAsset:
        repo, pattern = subentry.data[CONF_REPO], subentry.data[CONF_ASSET_PATTERN]
        pin = subentry.data.get(CONF_PIN) or ""
        if pin.startswith(PIN_TAG):
            return await self.github.asset_by_tag(repo, pattern, pin.removeprefix(PIN_TAG))
        return await self.github.latest_asset(repo, pattern, subentry.data.get(CONF_PRERELEASES, False))

    async def _refresh_github_release(self, data: HabrewData, subentry_id: str, subentry: ConfigSubentry) -> None:
        asset = await self._find_asset(subentry)
        current = data.releases.get(subentry_id)
        cache = self._cache_path(subentry_id)
        if current and current.url == asset.url and await self.hass.async_add_executor_job(cache.exists):
            current.release_notes = asset.release_notes
            return
        _LOGGER.debug("Downloading %s %s", asset.repo, asset.name)
        package = await self.github.download(asset.url)
        if asset.sha256 and hashlib.sha256(package).hexdigest() != asset.sha256:
            raise GitHubError(f"{asset.name}: the checksum does not match")
        meta = await self.hass.async_add_executor_job(self.spec.read_metadata, package)
        release = AppRelease(
            url=asset.url,
            tag=asset.tag,
            asset_name=asset.name,
            release_url=asset.release_url,
            release_notes=asset.release_notes,
            version=meta.version or asset.tag.lstrip("v"),
            package_id=meta.package_id,
            app_id=meta.app_id,
            name=meta.name,
            required_version=meta.required_version,
            sha256=asset.sha256,
        )
        await self.hass.async_add_executor_job(self._write_cache, cache, package, release)
        data.releases[subentry_id] = release

    async def _refresh_catalog_release(self, data: HabrewData, subentry_id: str, subentry: ConfigSubentry) -> None:
        catalog = await self.catalog.get()
        last = data.releases.get(subentry_id)
        entry = catalog.resolve(
            subentry.data[CONF_CATALOG_KEY],
            *([last.catalog_key] if last and last.catalog_key else []),
            asset_name=last.asset_name if last else "",
            package_id=last.package_id if last else "",
        )
        if entry is None:
            raise CatalogError(f"{subentry.title} is no longer in the catalog")
        data.releases[subentry_id] = AppRelease(
            url=entry.url,
            tag=entry.version,
            asset_name=entry.file,
            release_url=f"https://github.com/{entry.repo}" if entry.repo else "",
            release_notes=entry.description,
            version=entry.version,
            package_id=entry.package_id,
            app_id=entry.app_id,
            name=entry.name,
            required_version=entry.required_version,
            sha256=entry.sha256,
            icon=entry.icon,
            tv_version=entry.tv_version,
            catalog_key=entry.key,
            cert_level=entry.cert_level,
            user_settings=entry.user_settings,
        )

    def _messages_release(self) -> AppRelease:
        """HA-Brew Messages as it comes with this version of HA-Brew (executor)."""
        meta = self.spec.read_metadata(build_messages_app(""))
        return AppRelease(
            url=f"habrew:messages/{meta.version}",
            tag=meta.version,
            asset_name="",
            release_url="https://github.com/Michailjovic/HA-Brew/releases",
            release_notes=messages_changelog(),
            version=meta.version,
            package_id=meta.package_id,
            app_id=meta.app_id,
            name=meta.name,
            required_version=meta.required_version,
            icon=MESSAGES_ICON_URL,
            cert_level="partner",
        )

    async def _refresh_local_release(self, data: HabrewData, subentry_id: str) -> None:
        """Pinned to the package kept from an earlier install."""
        meta = await self.hass.async_add_executor_job(self._read_cache_meta, self._cache_path(subentry_id))
        if not meta or not meta.get("release"):
            raise CatalogError("The kept package is gone; unpin the app to get the current version")
        data.releases[subentry_id] = AppRelease.from_dict(meta["release"])

    # ------------------------------------------------------------------ package cache (executor)
    #
    # <id>.wgt            newest package, downloaded from GitHub or for the last install
    # <id>.installed.wgt  the package HA-Brew installed last
    # <id>.previous.wgt   the one before, to go back to
    # each with a .json: {"url": …, "release": AppRelease}

    @staticmethod
    def _write_cache(path: Path, package: bytes, release: AppRelease) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # replace instead of overwriting: the "installed" copy may be a hard link to the same file
        tmp = path.with_name(f"{path.name}.tmp")
        tmp.write_bytes(package)
        os.replace(tmp, path)
        meta = path.with_suffix(".json")
        tmp = meta.with_name(f"{meta.name}.tmp")
        tmp.write_text(json.dumps({"url": release.url, "release": asdict(release)}))
        os.replace(tmp, meta)

    @staticmethod
    def _read_cache_meta(path: Path) -> dict[str, Any] | None:
        try:
            meta = json.loads(path.with_suffix(".json").read_text())
        except (OSError, ValueError):
            return None
        return meta if isinstance(meta, dict) and path.exists() else None

    @classmethod
    def _read_cache(cls, path: Path, url: str) -> bytes | None:
        meta = cls._read_cache_meta(path)
        try:
            return path.read_bytes() if meta and meta.get("url") == url else None
        except OSError:
            return None

    def _kept_path(self, subentry_id: str, kind: str) -> Path:
        return self._cache_dir / f"{subentry_id}.{kind}{self.spec.suffix}"

    @staticmethod
    def _move(source: Path, target: Path) -> None:
        for suffix in (source.suffix, ".json"):
            os.replace(source.with_suffix(suffix), target.with_suffix(suffix))

    @staticmethod
    def _copy(source: Path, target: Path) -> None:
        for suffix in (source.suffix, ".json"):
            dest = target.with_suffix(suffix)
            dest.unlink(missing_ok=True)
            try:
                os.link(source.with_suffix(suffix), dest)
            except OSError:
                shutil.copyfile(source.with_suffix(suffix), dest)

    def _keep_installed(self, subentry_id: str, url: str) -> None:
        """After a confirmed install: the last installed package becomes the previous one."""
        cache = self._cache_path(subentry_id)
        installed = self._kept_path(subentry_id, "installed")
        try:
            if (self._read_cache_meta(cache) or {}).get("url") != url:
                return
            before = self._read_cache_meta(installed)
            if before and before.get("url") == url:
                return
            if before:
                self._move(installed, self._kept_path(subentry_id, "previous"))
            self._copy(cache, installed)
        except OSError as err:
            _LOGGER.debug("Keeping the installed package failed: %s", err)

    def _clean_cache(self, subentry_ids: set[str]) -> None:
        """Delete packages of apps that are no longer managed."""
        if not self._cache_dir.is_dir():
            return
        for path in self._cache_dir.iterdir():
            if path.name.split(".", 1)[0] not in subentry_ids:
                path.unlink(missing_ok=True)

    # ------------------------------------------------------------------ versions

    async def async_versions(self, subentry_id: str) -> list[dict[str, Any]]:
        """Versions the app can be pinned to: GitHub releases and the previously installed package."""
        subentry = self.config_entry.subentries[subentry_id]
        out: list[dict[str, Any]] = []
        previous = await self.hass.async_add_executor_job(
            self._read_cache_meta, self._kept_path(subentry_id, "previous")
        )
        if previous and previous.get("release"):
            version = previous["release"].get("version", "?")
            out.append({"pin": f"{PIN_LOCAL}{version}", "version": version, "published": ""})
        if subentry.data.get(CONF_SOURCE, SOURCE_GITHUB) == SOURCE_GITHUB:
            assets = await self.github.assets(
                subentry.data[CONF_REPO],
                subentry.data[CONF_ASSET_PATTERN],
                subentry.data.get(CONF_PRERELEASES, False),
            )
            out += [
                {
                    "pin": f"{PIN_TAG}{a.tag}",
                    "version": a.tag,
                    "published": a.published,
                    "prerelease": a.prerelease,
                }
                for a in assets[:15]
            ]
        return out

    async def async_use_previous(self, subentry_id: str) -> None:
        """Make the previously installed package the one to install (before pinning to it)."""
        source = self._kept_path(subentry_id, "previous")
        if await self.hass.async_add_executor_job(self._read_cache_meta, source) is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="version_unavailable")
        await self.hass.async_add_executor_job(self._copy, source, self._cache_path(subentry_id))

    # ------------------------------------------------------------------ certificates

    def _update_certificate_issues(self) -> None:
        """Repair issue for certificates in use that expire soon (Samsung)."""
        used = {s.data.get(CONF_CERTIFICATE) for s in self.app_subentries.values()}
        now = dt_util.utcnow()
        for sid, sub in self.config_entry.subentries.items():
            if sub.subentry_type != SUBENTRY_CERTIFICATE:
                continue
            issue_id = f"certificate_{sid}"
            expires = dt_util.parse_datetime(sub.data.get(CONF_EXPIRES) or "")
            days = (expires - now).days if expires else None
            if sid not in used or days is None or days >= CERT_WARN_DAYS:
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
                continue
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                learn_more_url=PANEL_LINK,
                severity=ir.IssueSeverity.ERROR if days < 0 else ir.IssueSeverity.WARNING,
                translation_key="certificate_expired" if days < 0 else "certificate_expiring",
                translation_placeholders={
                    "tv": self.config_entry.title,
                    "certificate": sub.title,
                    "days": str(days),
                    "date": expires.date().isoformat(),
                },
            )

    # ------------------------------------------------------------------ wake / launch

    @property
    def wake_method(self) -> str:
        return self.config_entry.options.get(CONF_WAKE_METHOD, WAKE_NONE)

    async def _probe(self) -> bool:
        try:
            await asyncio.wait_for(self.device.get_info(), TV_TIMEOUT * 2)
        except (DeviceError, TimeoutError, OSError):
            return False
        return True

    async def async_wake(self) -> None:
        """Send the configured wake-up (WoL packet or turn_on of an entity)."""
        opts = self.config_entry.options
        if self.wake_method == WAKE_WOL:
            await self.hass.async_add_executor_job(
                send_magic_packet,
                opts[CONF_MAC],
                opts.get(CONF_BROADCAST) or "255.255.255.255",
            )
        elif self.wake_method == WAKE_ENTITY:
            entity_id = opts[CONF_WAKE_ENTITY]
            domain = entity_id.split(".", 1)[0]
            if domain == "button":
                await self.hass.services.async_call("button", "press", {"entity_id": entity_id}, blocking=True)
            elif domain == "script":
                await self.hass.services.async_call("script", "turn_on", {"entity_id": entity_id}, blocking=True)
            else:
                await self.hass.services.async_call("homeassistant", "turn_on", {"entity_id": entity_id}, blocking=True)

    @property
    def ready_entity(self) -> str | None:
        """Entity whose "on" state tells that the TV finished booting (explicit, else a media player we use)."""
        opts = self.config_entry.options
        candidates = [opts.get(CONF_READY_ENTITY), opts.get(CONF_TURN_OFF_ENTITY)]
        if self.wake_method == WAKE_ENTITY:
            candidates.append(opts.get(CONF_WAKE_ENTITY))
        explicit = candidates[0]
        if explicit and explicit.split(".", 1)[0] in READY_DOMAINS:
            return explicit
        return next((e for e in candidates[1:] if e and e.startswith("media_player.")), None)

    def _ready_entity_on(self) -> bool:
        entity_id = self.ready_entity
        if entity_id is None:
            return True
        state = self.hass.states.get(entity_id)
        return state is not None and state.state in READY_STATES

    async def async_ensure_awake(self) -> bool:
        """Make sure the TV answers, waking it up first if configured. True if HA-Brew had to wake it."""
        if await self._probe():
            return False
        if self.wake_method == WAKE_NONE:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="tv_unreachable",
                translation_placeholders={"error": "offline"},
            )
        _LOGGER.debug("Waking up %s via %s", self.config_entry.title, self.wake_method)
        await self.async_wake()
        loop = asyncio.get_running_loop()
        timeout = self.config_entry.options.get(CONF_WAKE_TIMEOUT, DEFAULT_WAKE_TIMEOUT)
        start = loop.time()
        resent = False
        while loop.time() - start < timeout:
            await asyncio.sleep(WAKE_POLL)
            # the TV is ready once its media player reports "on" (if one is known) and it answers us
            if self._ready_entity_on() and await self._probe():
                await asyncio.sleep(WAKE_SETTLE)  # sdbd answers a moment before the app manager is ready
                return True
            if not resent and loop.time() - start > timeout / 2:
                await self.async_wake()  # a second attempt helps TVs in deep standby
                resent = True
        if await self._probe():  # answers, but the ready entity never turned on: go ahead anyway
            _LOGGER.warning("%s answers but %s did not turn on; continuing", self.config_entry.title, self.ready_entity)
            return True
        raise HomeAssistantError(translation_domain=DOMAIN, translation_key="wake_failed")

    # ------------------------------------------------------------------ turn off after updates

    @property
    def turn_off_entity(self) -> str | None:
        """Entity used to turn the TV off after an update HA-Brew woke it for (None = feature off)."""
        opts = self.config_entry.options
        if not opts.get(CONF_TURN_OFF):
            return None
        entity_id = opts.get(CONF_TURN_OFF_ENTITY)
        if not entity_id and self.wake_method == WAKE_ENTITY:
            entity_id = opts.get(CONF_WAKE_ENTITY)
        if not entity_id or entity_id.split(".", 1)[0] not in TURN_OFF_DOMAINS:
            return None
        return entity_id

    async def _async_awake_for_work(self) -> None:
        """Wake the TV for an install/uninstall; remember it so it can be turned off afterwards."""
        self._cancel_turn_off()  # another job follows: keep the TV on
        if await self.async_ensure_awake():
            self._woken_by_us = True

    def _cancel_turn_off(self) -> None:
        if self._turn_off_cancel is not None:
            self._turn_off_cancel()
            self._turn_off_cancel = None

    def _finish_job(self, ok: bool) -> None:
        """After an install/uninstall: plan the turn-off if it was confirmed, otherwise leave the TV on."""
        if ok:
            self._schedule_turn_off()
            return
        if self._woken_by_us and self.turn_off_entity is not None:
            _LOGGER.warning("%s stays on: the update could not be confirmed", self.config_entry.title)
        self._cancel_turn_off()
        self._woken_by_us = False

    def _schedule_turn_off(self) -> None:
        """Turn the TV off a while after the last job, but only if HA-Brew turned it on."""
        if self.turn_off_entity is None:
            self._woken_by_us = False
        if not self._woken_by_us:
            return
        self._cancel_turn_off()
        self._turn_off_cancel = async_call_later(self.hass, TURN_OFF_DELAY, self._async_turn_off)

    async def _async_turn_off(self, _now: Any) -> None:
        self._turn_off_cancel = None
        if self._jobs:  # an install is still running
            self._schedule_turn_off()
            return
        entity_id = self.turn_off_entity
        self._woken_by_us = False
        if entity_id is None:
            return
        _LOGGER.debug("Turning %s off again via %s", self.config_entry.title, entity_id)
        try:
            await self.hass.services.async_call("homeassistant", "turn_off", {"entity_id": entity_id}, blocking=True)
        except HomeAssistantError as err:
            _LOGGER.warning("Could not turn %s off via %s: %s", self.config_entry.title, entity_id, err)

    async def async_launch(self, app_id: str) -> None:
        # the user wants to watch something: never turn the TV off behind their back
        self._cancel_turn_off()
        self._woken_by_us = False
        await self.async_ensure_awake()
        try:
            async with self.tv_lock:
                await self.device.launch(app_id)
        except (LaunchError, ValueError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="launch_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        except (DeviceError, TimeoutError, OSError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="tv_unreachable",
                translation_placeholders={"error": str(err)},
            ) from err
        self.messages.async_app_opened(app_id)

    # ------------------------------------------------------------------ install

    def _set_progress(self, subentry_id: str, pct: int | None) -> None:
        if pct is None:
            self.progress.pop(subentry_id, None)
        elif self.progress.get(subentry_id) == pct:
            return
        else:
            self.progress[subentry_id] = pct
        self.async_update_listeners()

    async def async_install(self, subentry_id: str, progress: Callable[[int], None] | None = None) -> None:
        """Install the newest package on the TV (Tizen: signed with the app's certificate first)."""
        if subentry_id in self.progress:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="install_running")
        subentry = self.config_entry.subentries.get(subentry_id)
        if subentry is None or subentry.subentry_type != SUBENTRY_APP:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="unknown_app")
        release = self.data.releases.get(subentry_id)
        if release is None:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="no_release",
                translation_placeholders={"app": subentry.title},
            )
        self._check_platform(release)
        if self.settings_missing(subentry_id):
            # installing without them would also wipe values another tool wrote into the installed copy
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="settings_missing",
                translation_placeholders={"app": subentry.title},
            )
        cert_subentry = None
        if self.spec.needs_certificate:
            cert_subentry = self.config_entry.subentries.get(subentry.data.get(CONF_CERTIFICATE) or "")
            if cert_subentry is None:
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="certificate_missing")

        def report(pct: int) -> None:
            self._set_progress(subentry_id, pct)
            if progress:
                progress(pct)

        async with self._job():
            report(1)
            confirmed = False
            try:
                await self._async_awake_for_work()
                before = self.installed_app(subentry_id)
                version = await self._install(subentry_id, release, cert_subentry, report)
                confirmed = await self._async_confirm(subentry_id, release, version, before.version if before else None)
                if confirmed and subentry.data.get(CONF_SOURCE) == SOURCE_MESSAGES:
                    await self.messages.async_ensure_running(version)
            finally:
                self._set_progress(subentry_id, None)
                # turn the TV off only once the TV really reports the new version
                self._finish_job(ok=confirmed)

    async def _async_confirm(self, subentry_id: str, release: AppRelease, version: str, before: str | None) -> bool:
        """Read the app list until the TV reports the installed package.

        ``version`` is the one inside the package, ``before`` what the TV reported earlier. Some TVs
        spell the version differently, so any change counts as well. False = the TV did not answer.
        """
        app = None
        for attempt in range(CONFIRM_ATTEMPTS):
            if attempt:
                await asyncio.sleep(CONFIRM_DELAY)
            await self.async_refresh_tv()
            if not self.data.reachable:
                continue
            app = self.installed_app(subentry_id)
            if app is not None and (app.version == version or app.version != before):
                self.installed_releases[subentry_id] = {
                    "url": release.url,
                    "version": release.version,
                    "tv_version": app.version,
                }
                self._save()
                await self.hass.async_add_executor_job(self._keep_installed, subentry_id, release.url)
                self.async_update_listeners()
                return True
        if not self.data.reachable:
            _LOGGER.warning(
                "%s did not answer after installing %s; the version will be checked later",
                self.config_entry.title,
                release.name,
            )
            return False
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="install_unconfirmed",
            translation_placeholders={"expected": version, "reported": app.version if app else "-"},
        )

    async def async_install_many(self, mode: str) -> dict[str, Any]:
        """Install all updates ("updates") or everything the TV lost ("missing"), one after another."""
        if mode == "missing":
            wanted = [sid for sid in self.app_subentries if self.is_missing(sid)]
        else:
            wanted = [sid for sid in self.app_subentries if self.update_available(sid)]
        result: dict[str, Any] = {"installed": [], "failed": []}
        async with self._job():
            for sid in wanted:
                title = self.config_entry.subentries[sid].title
                try:
                    await self.async_install(sid)
                except HomeAssistantError as err:
                    _LOGGER.warning("%s: %s", title, err)
                    result["failed"].append(
                        {"subentry_id": sid, "title": title, "error": str(err), "code": err.translation_key}
                    )
                    if err.translation_key in ("tv_unreachable", "wake_failed", "auth_failed"):
                        break  # the others would fail the same way
                else:
                    result["installed"].append(title)
        return result

    def update_available(self, subentry_id: str) -> bool:
        """The same decision the update entity makes; for a pinned app: another version is installed."""
        installed, latest = self.installed_version(subentry_id), self.latest_version(subentry_id)
        if not installed or not latest or installed == latest:
            return False
        if self.is_pinned(subentry_id) or subentry_id in self.replacing:
            return True
        try:
            return AwesomeVersion(latest) > AwesomeVersion(installed)
        except AwesomeVersionException:
            return True

    async def async_uninstall(self, app_id: str) -> None:
        """Remove an app from the TV (and check that it is gone)."""
        async with self._job():
            try:
                await self._async_awake_for_work()
                await self._uninstall(app_id)
            except BaseException:
                self._finish_job(ok=False)
                raise
            self._finish_job(ok=True)

    async def _uninstall(self, app_id: str) -> None:
        try:
            async with self.tv_lock:
                await self.device.uninstall(app_id)
        except (UninstallError, ValueError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="uninstall_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        except DeviceAuthError as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="auth_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        except (DeviceError, TimeoutError, OSError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="tv_unreachable",
                translation_placeholders={"error": str(err)},
            ) from err
        finally:
            await self.async_refresh_tv()
        for sid in [sid for sid in self.installed_releases if self.installed_app(sid) is None]:
            self.installed_releases.pop(sid)
        self.seen = {sid for sid in self.seen if self.installed_app(sid) is not None or self.app_id(sid) != app_id}
        self._save()

    async def _install(
        self,
        subentry_id: str,
        release: AppRelease,
        cert_subentry: ConfigSubentry | None,
        report: Callable[[int], None],
    ) -> str:
        """Prepare the package and send it to the TV. Returns the version inside the package."""
        cache = self._cache_path(subentry_id)
        if self.config_entry.subentries[subentry_id].data.get(CONF_SOURCE) == SOURCE_MESSAGES:
            package = await self.hass.async_add_executor_job(build_messages_app, self.messages_token)
        else:
            package = await self.hass.async_add_executor_job(self._read_cache, cache, release.url)
        if package is None:
            try:
                package = await self.github.download(release.url)
            except GitHubError as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="download_failed",
                    translation_placeholders={"error": str(err)},
                ) from err
            if release.sha256 and hashlib.sha256(package).hexdigest() != release.sha256:
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="checksum_mismatch")
            await self.hass.async_add_executor_job(self._write_cache, cache, package, release)
        report(5)
        try:
            meta = await self.hass.async_add_executor_job(self.spec.read_metadata, package)
            if release.user_settings:
                values = dict(self.config_entry.subentries[subentry_id].data.get(CONF_SETTINGS) or {})
                package = await self.hass.async_add_executor_job(apply_settings, package, release.user_settings, values)
            options = self.config_entry.subentries[subentry_id].data
            webhook_id, url = self.playback_webhook(subentry_id), None
            if options.get(CONF_PLAYBACK) and playback_supported(self, subentry_id):
                url = playback_url(self.hass, webhook_id)
            if is_youtube(self, subentry_id) and not self.is_webos:
                if url or options.get(CONF_SEARCH):
                    add = partial(inject_youtube, search=bool(options.get(CONF_SEARCH)), report_to=url)
                    package = await self.hass.async_add_executor_job(add, package, webhook_id)
            elif url:
                inject = inject_youtube_ipk if is_youtube(self, subentry_id) else self.spec.inject_playback
                package = await self.hass.async_add_executor_job(inject, package, url)
        except UserSettingsError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="settings_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        except ValueError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="install_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        if cert_subentry is not None:
            try:
                profile = await self.hass.async_add_executor_job(
                    certificates.load_profile,
                    self.hass,
                    self.config_entry.entry_id,
                    cert_subentry.data[CONF_CERT_ID],
                )
                package = await self.hass.async_add_executor_job(resign_wgt, package, profile)
            except (CertificateError, OSError) as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="certificate_invalid",
                    translation_placeholders={"error": str(err)},
                ) from err
        report(10)
        if subentry_id in self.replacing:  # only now, with the new package ready
            await self.async_refresh_tv()
            if old := self.installed_app(subentry_id):
                await self._uninstall(old.app_id)
            if self.data.reachable:
                self.replacing.pop(subentry_id, None)
                self._save()

        def on_progress(stage: str, pct: int) -> None:
            report(10 + pct * 70 // 100 if stage == "upload" else 80 + pct * 19 // 100)

        try:
            async with self.tv_lock:
                await self.device.install(package, release.package_id, release.app_id, on_progress)
        except InstallError as err:
            key = {
                "author_mismatch": "install_author_mismatch",
                "certificate": "install_certificate",
                "platform": "install_platform",
            }.get(err.kind, "install_failed")
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=key,
                translation_placeholders={
                    "error": str(err),
                    "certificate": cert_subentry.title if cert_subentry else "",
                },
            ) from err
        except DeviceAuthError as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="auth_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        except DeviceConnectError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="tv_unreachable",
                translation_placeholders={"error": str(err)},
            ) from err
        except (DeviceError, ValueError, TimeoutError, OSError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="install_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        report(100)
        return meta.version
