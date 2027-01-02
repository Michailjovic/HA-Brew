"""WebSocket API used by the HA-Brew sidebar panel."""

from __future__ import annotations

import asyncio
import logging
import re
from types import MappingProxyType
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntryState, ConfigSubentry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from .catalog import Catalog, CatalogClient, CatalogError
from .const import (
    CONF_ASSET_PATTERN,
    CONF_AUTHOR_CN,
    CONF_CATALOG_KEY,
    CONF_CERT_TYPE,
    CONF_CERTIFICATE,
    CONF_EXPIRES,
    CONF_PIN,
    CONF_PLAYBACK,
    CONF_PRERELEASES,
    CONF_PRESET,
    CONF_REPO,
    CONF_SEARCH,
    CONF_SETTINGS,
    CONF_SOURCE,
    DOMAIN,
    PIN_LOCAL,
    PIN_TAG,
    PLATFORM_TIZEN,
    PLATFORM_WEBOS,
    PRESET_CUSTOM,
    SOURCE_CATALOG,
    SOURCE_GITHUB,
    SOURCE_MESSAGES,
    SUBENTRY_APP,
    SUBENTRY_CERTIFICATE,
    VERSION,
)
from .coordinator import KEEP, HabrewConfigEntry, HabrewCoordinator, get_catalog_client, get_github_client
from .drivers.tizen import UserSettingsError, validate_settings
from .github import GitHubError, NoMatchingAsset
from .platforms import SPECS, is_tv, spec_for, tv_entries
from .playback import is_youtube, playback_supported, search_supported
from .presets import preset_for_package
from .stremio import StremioError, get_account, missing, webos_entity

_LOGGER = logging.getLogger(__name__)
DATES_PATIENCE = 4  # seconds the catalog waits for the dates of its packages
CATALOG_PATIENCE = 3  # seconds the overview waits for a catalog that was never loaded
REPO_RX = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


@callback
def async_register(hass: HomeAssistant) -> None:
    for handler in (
        ws_overview,
        ws_catalog,
        ws_app_add,
        ws_app_remove,
        ws_app_install,
        ws_refresh,
        ws_app_launch,
        ws_wake,
        ws_devmode_extend,
        ws_app_uninstall,
        ws_app_update,
        ws_app_versions,
        ws_app_notes,
        ws_install_all,
        ws_messages_test,
        ws_stremio_link,
        ws_stremio_read,
        ws_stremio_disconnect,
    ):
        websocket_api.async_register_command(hass, handler)


# ---------------------------------------------------------------------- helpers


def _entry(hass: HomeAssistant, entry_id: str) -> HabrewConfigEntry:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or not is_tv(entry):
        raise HomeAssistantError(f"Unknown TV {entry_id}")
    return entry


def _coordinator(hass: HomeAssistant, entry_id: str) -> HabrewCoordinator:
    entry = _entry(hass, entry_id)
    if entry.state is not ConfigEntryState.LOADED:
        raise HomeAssistantError(f"{entry.title} is not loaded")
    return entry.runtime_data


class _InputError(Exception):
    """Invalid input from the panel (code, message)."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _app(entry: HabrewConfigEntry, subentry_id: str) -> ConfigSubentry:
    sub = entry.subentries.get(subentry_id)
    if sub is None or sub.subentry_type != SUBENTRY_APP:
        raise _InputError("not_found", "Unknown app")
    return sub


def _checked_certificate(entry: HabrewConfigEntry, cert_id: str | None) -> str:
    cert = entry.subentries.get(cert_id or "")
    if cert is None or cert.subentry_type != SUBENTRY_CERTIFICATE:
        raise _InputError("invalid_certificate", "Unknown certificate")
    return cert.subentry_id


async def _check_github_source(hass: HomeAssistant, repo: str, pattern: str, prereleases: bool) -> str:
    """Normalized owner/name of a repository that publishes a matching file."""
    repo = repo.strip().removeprefix("https://github.com/").strip("/")
    if not REPO_RX.match(repo):
        raise _InputError("invalid_repo", "Use the form owner/name")
    try:
        re.compile(pattern)
        await get_github_client(hass).latest_asset(repo, pattern, prereleases)
    except re.error as err:
        raise _InputError("invalid_pattern", "Invalid regular expression") from err
    except NoMatchingAsset as err:
        raise _InputError("no_asset", str(err)) from err
    except GitHubError as err:
        raise _InputError("github_error", str(err)) from err
    return repo


def _checked_settings(spec: dict[str, Any] | None, values: dict[str, Any]) -> dict[str, str]:
    try:
        return validate_settings(spec, values)
    except UserSettingsError as err:
        raise _InputError("invalid_settings", str(err)) from err


def _serialize_devmode(coordinator: HabrewCoordinator | None) -> dict[str, Any] | None:
    info = coordinator.data.devmode if coordinator and coordinator.is_webos else None
    if info is None:
        return None
    expires = info.expires_at
    return {
        "remaining_hours": info.remaining_hours,
        "expires_at": expires.isoformat() if expires else None,
        "checked_at": info.checked_at,
        "last_extended": info.last_reset,
        "error": info.error,
    }


def _serialize_power(hass: HomeAssistant, coordinator: HabrewCoordinator | None) -> dict[str, Any]:
    """Whether the TV is on, and the entities that tell it live and turn it on and off."""
    if coordinator is None:
        return {"on": False, "player": None, "screen": None, "local_control": None, "turns_off": False}
    ent_reg, entry_id, local = er.async_get(hass), coordinator.config_entry.entry_id, coordinator.local
    player = screen = None
    if coordinator.is_webos:
        player = webos_entity(hass, coordinator)
    elif local.enabled:
        player = ent_reg.async_get_entity_id("media_player", DOMAIN, f"{entry_id}_player")
        screen = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{entry_id}_local_on_screen")
    else:
        screen = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{entry_id}_active_app")
    polled = coordinator.active_apps.data if coordinator.active_apps and coordinator.active_apps.answers else None
    return {
        "on": polled.reachable if polled else coordinator.data.reachable,
        "player": player,
        "screen": screen,
        "local_control": None
        if coordinator.is_webos
        else {"enabled": local.enabled, "connected": local.enabled and local.connected},
        "turns_off": coordinator.turn_off_entity is not None,
    }


def _serialize_entry(hass: HomeAssistant, entry: HabrewConfigEntry, catalog: Catalog | None) -> dict[str, Any]:
    ent_reg = er.async_get(hass)
    spec = spec_for(entry.data)
    loaded = entry.state is ConfigEntryState.LOADED
    coordinator: HabrewCoordinator | None = entry.runtime_data if loaded else None
    data = coordinator.data if coordinator else None

    certificates = [
        {
            "id": sid,
            "title": s.title,
            "author_cn": s.data.get(CONF_AUTHOR_CN),
            "expires": s.data.get(CONF_EXPIRES),
            "cert_type": s.data.get(CONF_CERT_TYPE),
            "privilege": coordinator.cert_privileges.get(sid, "") if coordinator else "",
        }
        for sid, s in entry.subentries.items()
        if s.subentry_type == SUBENTRY_CERTIFICATE
    ]
    cert_titles = {c["id"]: c["title"] for c in certificates}

    apps = []
    managed_packages: dict[str, str] = {}
    for sid, sub in entry.subentries.items():
        if sub.subentry_type != SUBENTRY_APP:
            continue
        release = data.releases.get(sid) if data else None
        installed = coordinator.installed_app(sid) if coordinator else None
        cert_id = sub.data.get(CONF_CERTIFICATE)
        privilege = coordinator.cert_privileges.get(cert_id, "") if coordinator and cert_id else ""
        settings = release.user_settings if release else None
        if release:
            managed_packages[release.package_id] = sid
        apps.append(
            {
                "subentry_id": sid,
                "title": sub.title,
                "source": sub.data.get(CONF_SOURCE, SOURCE_GITHUB),
                "repo": sub.data.get(CONF_REPO),
                "asset_pattern": sub.data.get(CONF_ASSET_PATTERN),
                "prereleases": sub.data.get(CONF_PRERELEASES, False),
                # the current key; up to 0.6.x several variants could share one
                "catalog_key": (release.catalog_key if release else "") or sub.data.get(CONF_CATALOG_KEY),
                "certificate_id": cert_id,
                "certificate": cert_titles.get(cert_id or ""),
                "entity_id": ent_reg.async_get_entity_id("update", DOMAIN, f"{entry.entry_id}_{sid}"),
                "installed_version": coordinator.installed_version(sid) if coordinator else None,
                "app_id": installed.app_id if installed else (release.app_id if release else None),
                "latest_version": coordinator.latest_version(sid) if coordinator else None,
                "update_available": bool(coordinator and coordinator.update_available(sid)),
                "missing": bool(coordinator and coordinator.is_missing(sid)),
                "pin": sub.data.get(CONF_PIN),
                "playback": bool(sub.data.get(CONF_PLAYBACK)),
                "playback_supported": bool(coordinator and playback_supported(coordinator, sid)),
                "youtube": bool(coordinator and is_youtube(coordinator, sid)),
                "search": bool(sub.data.get(CONF_SEARCH)),
                "search_supported": bool(coordinator and search_supported(coordinator, sid)),
                "power_on_app": coordinator.power_on_app
                if coordinator and sub.data.get(CONF_SOURCE) == SOURCE_MESSAGES
                else None,
                "return_to_app": bool(coordinator and coordinator.return_to_app)
                and sub.data.get(CONF_SOURCE) == SOURCE_MESSAGES,
                "settings_spec": settings,
                "settings_set": sorted(sub.data.get(CONF_SETTINGS) or {}),  # keys only, values may be secret
                "settings_missing": bool(coordinator and coordinator.settings_missing(sid)),
                # a warning only: many apps marked "partner" also run with a Public certificate
                "partner_warning": bool(release and release.cert_level == "partner" and privilege == "Public"),
                "package_id": release.package_id if release else None,
                "icon": release.icon if release else None,
                "release_url": release.release_url if release else None,
                "error": data.errors.get(sid) if data else None,
                "progress": coordinator.progress.get(sid) if coordinator else None,
            }
        )

    tv_apps = []
    if data:
        for app in sorted(data.apps.values(), key=lambda a: a.title.lower()):
            matches = catalog.by_package(app.package_id) if catalog else []
            preset = preset_for_package(spec.key, app.package_id)
            tv_apps.append(
                {
                    "preset": {"name": preset.name, "repo": preset.repo, "asset_pattern": preset.asset_pattern}
                    if preset
                    else None,
                    "package_id": app.package_id,
                    "app_id": app.app_id,
                    "title": app.title,
                    "version": app.version,
                    "origin": app.origin,
                    "managed_by": managed_packages.get(app.package_id),
                    "catalog": [
                        {
                            "key": m.key,
                            "name": m.name,
                            "group": m.group or m.name,
                            "variant": m.variant,
                            "version": m.version,
                            "user_settings": m.user_settings,
                        }
                        for m in matches
                    ],
                }
            )

    return {
        "entry_id": entry.entry_id,
        "title": entry.title,
        "platform": spec.key,
        "os_name": spec.os_name,
        "manufacturer": spec.manufacturer,
        "needs_certificate": spec.needs_certificate,
        "default_pattern": spec.default_pattern,
        "devmode": _serialize_devmode(coordinator),
        "host": entry.data.get(CONF_HOST),
        "model": entry.data.get("model"),
        "platform_version": entry.data.get("platform_version"),
        "loaded": loaded,
        "reachable": bool(data and data.reachable),
        "last_update_success": bool(coordinator and coordinator.last_update_success),
        "wake_method": coordinator.wake_method if coordinator else "none",
        "stremio_missing": missing(hass, coordinator) if coordinator else None,
        **_serialize_power(hass, coordinator),
        "certificates": certificates,
        "apps": apps,
        "tv_apps": tv_apps,
    }


async def _catalog_or_none(hass: HomeAssistant, platform: str) -> Catalog | None:
    """Catalog for the overview: what is known now, refreshed in the background if it is old."""
    client = get_catalog_client(hass, platform)
    cached = client.cached
    if cached is not None and not client.stale:
        return cached
    task = hass.async_create_background_task(_refresh_catalog(client), "habrew catalog", eager_start=True)
    if cached is not None:
        return cached
    done, _ = await asyncio.wait({task}, timeout=CATALOG_PATIENCE)
    return task.result() if done else None


async def _refresh_catalog(client: CatalogClient) -> Catalog | None:
    try:
        return await client.get()
    except CatalogError as err:
        _LOGGER.debug("Catalog unavailable: %s", err)
        return client.cached
    except Exception:  # the overview of the TVs must not depend on somebody else's file
        _LOGGER.exception("Unexpected error while loading the catalog")
        return client.cached


# ---------------------------------------------------------------------- commands


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "habrew/overview"})
@websocket_api.async_response
async def ws_overview(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    entries = tv_entries(hass)
    catalogs = {key: await _catalog_or_none(hass, key) for key in {spec_for(e.data).key for e in entries}}
    connection.send_result(
        msg["id"],
        {
            "tvs": [_serialize_entry(hass, e, catalogs[spec_for(e.data).key]) for e in entries],
            "stremio": {"connected": get_account(hass).connected},
            "version": VERSION,
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/catalog",
        vol.Optional("refresh", default=False): bool,
        vol.Optional("platform", default=PLATFORM_TIZEN): vol.In(list(SPECS)),
    }
)
@websocket_api.async_response
async def ws_catalog(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    spec = SPECS[msg["platform"]]
    client = get_catalog_client(hass, spec.key)
    try:
        catalog = await client.get(force=msg["refresh"])
    except CatalogError as err:
        connection.send_error(msg["id"], "catalog_unavailable", str(err))
        return
    pending: set[asyncio.Task[None]] = set()
    if spec.key == PLATFORM_WEBOS:  # the Samsung catalog has hundreds of packages and says when apps were added
        task = hass.async_create_background_task(client.async_dates(catalog), "habrew dates", eager_start=True)
        _, pending = await asyncio.wait({task}, timeout=DATES_PATIENCE)
    connection.send_result(
        msg["id"],
        {
            "platform": spec.key,
            "credit": spec.catalog_credit,
            "credit_url": spec.catalog_url,
            "generated_at": catalog.generated_at,
            "categories": catalog.categories,
            "category_colors": catalog.category_colors,
            "entries": [{**e.as_dict(), "updated": client.updated(e)} for e in catalog.entries.values()],
            "dates_pending": bool(pending),
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/app/add",
        vol.Required("entry_id"): str,
        vol.Optional("certificate"): str,
        vol.Required("source"): vol.In([SOURCE_CATALOG, SOURCE_GITHUB, SOURCE_MESSAGES]),
        vol.Optional("catalog_key"): str,
        vol.Optional("name"): str,
        vol.Optional("repo"): str,
        vol.Optional("asset_pattern"): str,
        vol.Optional("include_prereleases", default=False): bool,
        vol.Optional("settings", default=dict): {str: str},
    }
)
@websocket_api.async_response
async def ws_app_add(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        subentry = await _new_app(hass, _entry(hass, msg["entry_id"]), msg)
    except _InputError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    connection.send_result(msg["id"], {"subentry_id": subentry.subentry_id})


async def _new_app(hass: HomeAssistant, entry: HabrewConfigEntry, msg: dict[str, Any]) -> ConfigSubentry:
    spec = spec_for(entry.data)
    cert_id = _checked_certificate(entry, msg.get("certificate")) if spec.needs_certificate else None
    used_keys: set[str] = set()

    if msg["source"] == SOURCE_CATALOG:
        try:
            catalog = await get_catalog_client(hass, spec.key).get()
        except CatalogError as err:
            raise _InputError("catalog_unavailable", str(err)) from err
        item = catalog.entries.get(msg.get("catalog_key", ""))
        if item is None:
            raise _InputError("not_found", "App is not in the catalog")
        siblings = [e for e in catalog.entries.values() if item.group and e.group == item.group]
        title = msg.get("name") or (
            f"{item.name} ({item.variant})" if len(siblings) > 1 and item.variant else item.name
        )
        unique_id = f"catalog|{item.key}"
        if entry.state is ConfigEntryState.LOADED:
            used_keys = {r.catalog_key for r in entry.runtime_data.data.releases.values()}
        data: dict[str, Any] = {
            CONF_SOURCE: SOURCE_CATALOG,
            CONF_CATALOG_KEY: item.key,
            CONF_CERTIFICATE: cert_id,
        }
        if settings := _checked_settings(item.user_settings, msg["settings"]):
            data[CONF_SETTINGS] = settings
        if item.key in used_keys:
            raise _InputError("already_configured", "This app is already added to this TV")
    elif msg["source"] == SOURCE_MESSAGES:
        if spec.key != PLATFORM_TIZEN:
            raise _InputError("not_supported", "HA-Brew Messages is for Samsung TVs only")
        title = unique_id = "HA-Brew Messages"
        data = {CONF_SOURCE: SOURCE_MESSAGES, CONF_CERTIFICATE: cert_id}
    else:
        pattern = msg.get("asset_pattern") or spec.default_pattern
        repo = await _check_github_source(hass, msg.get("repo") or "", pattern, msg["include_prereleases"])
        title = msg.get("name") or repo.split("/")[1]
        unique_id = f"{repo.lower()}|{pattern}"
        data = {
            CONF_SOURCE: SOURCE_GITHUB,
            CONF_PRESET: PRESET_CUSTOM,
            CONF_REPO: repo,
            CONF_ASSET_PATTERN: pattern,
            CONF_CERTIFICATE: cert_id,
            CONF_PRERELEASES: msg["include_prereleases"],
        }

    if any(s.unique_id == unique_id for s in entry.subentries.values()):
        raise _InputError("already_configured", "This app is already added to this TV")
    subentry = ConfigSubentry(
        data=MappingProxyType(data),
        subentry_type=SUBENTRY_APP,
        title=title,
        unique_id=unique_id,
    )
    hass.config_entries.async_add_subentry(entry, subentry)
    return subentry


async def _other_source(
    hass: HomeAssistant, coordinator: HabrewCoordinator, sub: ConfigSubentry, data: dict[str, Any], key: str
) -> tuple[dict[str, Any], str]:
    """The same app on the TV from another place in the catalog (a fork). Entities and settings stay."""
    entry = coordinator.config_entry
    try:
        catalog = await get_catalog_client(hass, spec_for(entry.data).key).get()
    except CatalogError as err:
        raise _InputError("catalog_unavailable", str(err)) from err
    item = catalog.entries.get(key)
    if item is None:
        raise _InputError("not_found", "App is not in the catalog")
    release = coordinator.data.releases.get(sub.subentry_id)
    if (
        data.get(CONF_SOURCE) == SOURCE_MESSAGES
        or release is None
        or item.package_id != release.package_id
        or item.user_settings
    ):
        raise _InputError("not_supported", "This is another app; add it instead")
    unique_id = f"catalog|{item.key}"
    if any(s.unique_id == unique_id for s in entry.subentries.values() if s is not sub):
        raise _InputError("already_configured", "This app is already added to this TV")
    for old in (CONF_PRESET, CONF_REPO, CONF_ASSET_PATTERN, CONF_PRERELEASES, CONF_PIN, CONF_SETTINGS):
        data.pop(old, None)
    return {**data, CONF_SOURCE: SOURCE_CATALOG, CONF_CATALOG_KEY: item.key}, unique_id


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/app/update",
        vol.Required("entry_id"): str,
        vol.Required("subentry_id"): str,
        vol.Optional("name"): str,
        vol.Optional("certificate"): str,
        vol.Optional("catalog_key"): str,
        vol.Optional("repo"): str,
        vol.Optional("asset_pattern"): str,
        vol.Optional("include_prereleases"): bool,
        vol.Optional("settings"): {str: str},
        vol.Optional("pin"): vol.Any(None, str),
        vol.Optional("playback"): bool,
        vol.Optional("search"): bool,
        vol.Optional("power_on_app"): vol.Any(None, str),
        vol.Optional("return_to_app"): bool,
    }
)
@websocket_api.async_response
async def ws_app_update(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Change a managed app. Only the given fields change; an empty setting keeps its stored value."""
    try:
        entry = _entry(hass, msg["entry_id"])
        coordinator = _coordinator(hass, msg["entry_id"])
        sub = _app(entry, msg["subentry_id"])
        data = dict(sub.data)
        unique_id = sub.unique_id
        if "certificate" in msg and spec_for(entry.data).needs_certificate:
            data[CONF_CERTIFICATE] = _checked_certificate(entry, msg["certificate"])
        if "catalog_key" in msg:
            data, unique_id = await _other_source(hass, coordinator, sub, data, msg["catalog_key"])
        elif (
            data.get(CONF_SOURCE, SOURCE_GITHUB) == SOURCE_GITHUB
            and {"repo", "asset_pattern", "include_prereleases"} & msg.keys()
        ):
            pattern = msg.get("asset_pattern") or data[CONF_ASSET_PATTERN]
            prereleases = msg.get("include_prereleases", data.get(CONF_PRERELEASES, False))
            repo = await _check_github_source(hass, msg.get("repo") or data[CONF_REPO], pattern, prereleases)
            if (repo, pattern) != (data[CONF_REPO], data[CONF_ASSET_PATTERN]):
                unique_id = f"{repo.lower()}|{pattern}"
                if any(s.unique_id == unique_id for s in entry.subentries.values() if s is not sub):
                    raise _InputError("already_configured", "This app is already added to this TV")
                data.pop(CONF_PIN, None)
            data.update({CONF_REPO: repo, CONF_ASSET_PATTERN: pattern, CONF_PRERELEASES: prereleases})
        if "settings" in msg:
            release = coordinator.data.releases.get(sub.subentry_id)
            values = {**(data.get(CONF_SETTINGS) or {}), **{k: v for k, v in msg["settings"].items() if v.strip()}}
            data[CONF_SETTINGS] = _checked_settings(release.user_settings if release else None, values)
        if "playback" in msg:
            data.pop(CONF_PLAYBACK, None)
            if msg["playback"]:
                if not playback_supported(coordinator, sub.subentry_id):
                    raise _InputError("playback_unsupported", "This app cannot report playback")
                data[CONF_PLAYBACK] = True
        if "search" in msg:
            data.pop(CONF_SEARCH, None)
            if msg["search"]:
                if not search_supported(coordinator, sub.subentry_id):
                    raise _InputError("search_unsupported", "Searching cannot be added to this app")
                data[CONF_SEARCH] = True
        if {"power_on_app", "return_to_app"} & msg.keys():
            if data.get(CONF_SOURCE) != SOURCE_MESSAGES:
                raise _InputError("not_supported", "Only HA-Brew Messages can open an app")
            if msg.get("power_on_app") is not None:
                chosen = _app(entry, msg["power_on_app"])
                if chosen is sub:
                    raise _InputError("not_supported", "Choose another app")
            await coordinator.async_set_power_on_app(msg.get("power_on_app", KEEP), msg.get("return_to_app"))
        if "pin" in msg:
            pin = msg["pin"]
            if pin and pin.startswith(PIN_LOCAL):
                await coordinator.async_use_previous(sub.subentry_id)
            elif pin and (not pin.startswith(PIN_TAG) or data.get(CONF_SOURCE, SOURCE_GITHUB) != SOURCE_GITHUB):
                raise _InputError("invalid_pin", "Unknown version")
            data.pop(CONF_PIN, None)
            if pin:
                data[CONF_PIN] = pin
    except _InputError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    except HomeAssistantError as err:
        connection.send_error(msg["id"], err.translation_key or "update_failed", str(err))
        return
    if unique_id != sub.unique_id and "catalog_key" in msg:
        coordinator.change_source(
            sub.subentry_id, sub.unique_id or "", unique_id or ""
        )  # before the change, which reloads the entry right away
    changed = hass.config_entries.async_update_subentry(
        entry, sub, data=data, title=(msg.get("name") or "").strip() or sub.title, unique_id=unique_id
    )
    connection.send_result(msg["id"], {"changed": changed})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/app/versions",
        vol.Required("entry_id"): str,
        vol.Required("subentry_id"): str,
    }
)
@websocket_api.async_response
async def ws_app_versions(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Versions the app can go back to."""
    try:
        coordinator = _coordinator(hass, msg["entry_id"])
        _app(coordinator.config_entry, msg["subentry_id"])
        versions = await coordinator.async_versions(msg["subentry_id"])
    except _InputError as err:
        connection.send_error(msg["id"], err.code, str(err))
        return
    except (HomeAssistantError, GitHubError) as err:
        connection.send_error(msg["id"], "versions_failed", str(err))
        return
    connection.send_result(msg["id"], {"versions": versions})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/app/notes",
        vol.Required("entry_id"): str,
        vol.Required("subentry_id"): str,
    }
)
@callback
def ws_app_notes(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Release notes (kept out of the overview, they can be long)."""
    try:
        release = _coordinator(hass, msg["entry_id"]).data.releases.get(msg["subentry_id"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    connection.send_result(
        msg["id"],
        {
            "version": release.version if release else None,
            "notes": release.release_notes if release else "",
            "url": release.release_url if release else "",
        },
    )


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/messages/test",
        vol.Required("entry_id"): str,
        vol.Required("message"): str,
    }
)
@websocket_api.async_response
async def ws_messages_test(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Show a message on the TV and say what the app there reports about itself."""
    try:
        messages = _coordinator(hass, msg["entry_id"]).messages
        await messages.async_send(msg["message"], "HA-Brew")
    except HomeAssistantError as err:
        connection.send_error(msg["id"], err.translation_key or "messages_failed", str(err))
        return
    connection.send_result(msg["id"], {"health": await messages.async_health()})


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/install_all",
        vol.Required("entry_id"): str,
        vol.Required("mode"): vol.In(["updates", "missing"]),
    }
)
@websocket_api.async_response
async def ws_install_all(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        result = await _coordinator(hass, msg["entry_id"]).async_install_many(msg["mode"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], err.translation_key or "install_failed", str(err))
        return
    connection.send_result(msg["id"], result)


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/app/remove",
        vol.Required("entry_id"): str,
        vol.Required("subentry_id"): str,
    }
)
@websocket_api.async_response
async def ws_app_remove(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        entry = _entry(hass, msg["entry_id"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    sub = entry.subentries.get(msg["subentry_id"])
    if sub is None or sub.subentry_type != SUBENTRY_APP:
        connection.send_error(msg["id"], "not_found", "Unknown app")
        return
    hass.config_entries.async_remove_subentry(entry, sub.subentry_id)
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/app/install",
        vol.Required("entry_id"): str,
        vol.Required("subentry_id"): str,
    }
)
@websocket_api.async_response
async def ws_app_install(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        coordinator = _coordinator(hass, msg["entry_id"])
        await coordinator.async_install(msg["subentry_id"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], err.translation_key or "install_failed", str(err))
        return
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "habrew/refresh", vol.Required("entry_id"): str})
@websocket_api.async_response
async def ws_refresh(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        coordinator = _coordinator(hass, msg["entry_id"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "not_found", str(err))
        return
    await coordinator.async_refresh()
    if not coordinator.last_update_success:
        connection.send_error(msg["id"], "refresh_failed", str(coordinator.last_exception or "refresh failed"))
        return
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/app/launch",
        vol.Required("entry_id"): str,
        vol.Required("app_id"): str,
    }
)
@websocket_api.async_response
async def ws_app_launch(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        coordinator = _coordinator(hass, msg["entry_id"])
        await coordinator.async_launch(msg["app_id"])
    except HomeAssistantError as err:
        connection.send_error(msg["id"], err.translation_key or "launch_failed", str(err))
        return
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "habrew/wake", vol.Required("entry_id"): str})
@websocket_api.async_response
async def ws_wake(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        coordinator = _coordinator(hass, msg["entry_id"])
        await coordinator.async_ensure_awake()
    except HomeAssistantError as err:
        connection.send_error(msg["id"], err.translation_key or "wake_failed", str(err))
        return
    await coordinator.async_refresh_tv()
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "habrew/devmode/extend", vol.Required("entry_id"): str})
@websocket_api.async_response
async def ws_devmode_extend(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    try:
        coordinator = _coordinator(hass, msg["entry_id"])
        if not coordinator.is_webos:
            raise HomeAssistantError("Only LG webOS TVs have a Developer Mode session")
        await coordinator.async_extend_devmode()
    except HomeAssistantError as err:
        connection.send_error(msg["id"], err.translation_key or "devmode_failed", str(err))
        return
    connection.send_result(msg["id"], _serialize_devmode(coordinator))


@websocket_api.require_admin
@websocket_api.websocket_command(
    {
        vol.Required("type"): "habrew/app/uninstall",
        vol.Required("entry_id"): str,
        vol.Required("app_id"): str,
        vol.Optional("subentry_id"): str,
        vol.Optional("reinstall", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_app_uninstall(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Remove an app from the TV; optionally stop managing it, or install it again right away.

    ``reinstall`` is the way out of "Author certificate not match": the app loses its data.
    """
    try:
        entry = _entry(hass, msg["entry_id"])
        coordinator = _coordinator(hass, msg["entry_id"])
        sub = entry.subentries.get(msg.get("subentry_id", ""))
        if msg.get("subentry_id") and (sub is None or sub.subentry_type != SUBENTRY_APP):
            raise HomeAssistantError("Unknown app")
        await coordinator.async_uninstall(msg["app_id"])
        if sub is not None and msg["reinstall"]:
            await coordinator.async_install(sub.subentry_id)
        elif sub is not None:
            hass.config_entries.async_remove_subentry(entry, sub.subentry_id)
    except HomeAssistantError as err:
        connection.send_error(msg["id"], err.translation_key or "uninstall_failed", str(err))
        return
    connection.send_result(msg["id"])


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "habrew/stremio/link"})
@websocket_api.async_response
async def ws_stremio_link(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """A code to confirm on Stremio's page. No password goes through Home Assistant."""
    try:
        connection.send_result(msg["id"], await get_account(hass).async_create_link())
    except StremioError as err:
        connection.send_error(msg["id"], "stremio", str(err))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "habrew/stremio/read", vol.Required("code"): str})
@websocket_api.async_response
async def ws_stremio_read(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    try:
        connection.send_result(msg["id"], {"connected": await get_account(hass).async_read_link(msg["code"])})
    except StremioError as err:
        connection.send_error(msg["id"], "stremio", str(err))


@websocket_api.require_admin
@websocket_api.websocket_command({vol.Required("type"): "habrew/stremio/disconnect"})
@websocket_api.async_response
async def ws_stremio_disconnect(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    await get_account(hass).async_disconnect()
    connection.send_result(msg["id"], {"connected": False})
