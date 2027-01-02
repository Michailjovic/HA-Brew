"""HA-Brew: install and update homebrew apps on smart TVs from Home Assistant."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components import panel_custom
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import CONF_HOST, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers import translation
from homeassistant.helpers.typing import ConfigType

from . import certificates, local_control, messages, samsung_login, stremio, websocket_api
from .active_app import ActiveAppCoordinator
from .const import (
    CARD_FILES,
    CONF_CERT_ID,
    CONF_LOCAL_CONTROL,
    CONF_PLAYBACK,
    CONF_SOURCE,
    DOMAIN,
    MESSAGES_ICON_URL,
    PANEL_COMPONENT,
    PANEL_URL,
    SOURCE_MESSAGES,
    STATIC_URL,
    SUBENTRY_APP,
    SUBENTRY_CERTIFICATE,
    VERSION,
)
from .coordinator import HabrewConfigEntry, HabrewCoordinator, update_extra_repos
from .drivers.tizen.messages import MESSAGES_ICON
from .platforms import is_player, is_receiver, is_tv, tv_device_fields
from .receiver import Receiver

_LOGGER = logging.getLogger(__name__)
PLATFORMS: list[Platform] = [
    Platform.UPDATE,
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.BUTTON,
    Platform.NOTIFY,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.IMAGE,
    Platform.MEDIA_PLAYER,
]
PLAYER_PLATFORMS: list[Platform] = [Platform.IMAGE]
RECEIVER_PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.SELECT]
# unique_id suffixes of TV-level entities (everything else is an app subentry id)
TV_ENTITY_SUFFIXES = {"devmode_remaining", "devmode_extend", "active_app"}
LOCAL_ENTITY_SUFFIXES = {
    f"local_{key}" for key in ("power", "connected", "on_screen", "input", "picture_mode", "sound_mode", "sound_output")
}
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the WebSocket API, the Samsung sign-in relay and the sidebar panel."""
    await stremio.async_setup_account(hass)
    websocket_api.async_register(hass)
    samsung_login.async_register(hass)
    await translation.async_load_integrations(hass, {DOMAIN})
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), cache_headers=False),
            StaticPathConfig(MESSAGES_ICON_URL, str(MESSAGES_ICON), cache_headers=False),
        ]
    )
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name=PANEL_COMPONENT,
        sidebar_title="HA-Brew",
        sidebar_icon="mdi:television-classic",
        module_url=f"{STATIC_URL}/ha-brew-panel.js?v={VERSION}",
        require_admin=True,
        config={},
    )
    # the dashboard cards are available in the card picker right away, without a dashboard resource
    for card in CARD_FILES:
        add_extra_js_url(hass, f"{STATIC_URL}/{card}?v={VERSION}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HabrewConfigEntry) -> bool:
    """Set up one TV, another media player or an AV receiver."""
    if is_player(entry):
        await hass.config_entries.async_forward_entry_setups(entry, PLAYER_PLATFORMS)
        return True
    if is_receiver(entry):
        entry.runtime_data = Receiver(hass, entry)
        await hass.config_entries.async_forward_entry_setups(entry, RECEIVER_PLATFORMS)
        entry.async_on_unload(entry.runtime_data.async_start())
        return True

    valid_certs = {s.data[CONF_CERT_ID] for s in entry.subentries.values() if s.subentry_type == SUBENTRY_CERTIFICATE}
    await hass.async_add_executor_job(certificates.remove_orphans, hass, entry.entry_id, valid_certs)

    _async_cleanup_registries(hass, entry)

    update_extra_repos(hass)
    coordinator = HabrewCoordinator(hass, entry)
    await coordinator.async_load()
    coordinator.cert_privileges = await hass.async_add_executor_job(
        certificates.read_privileges,
        hass,
        entry.entry_id,
        {sid: s.data[CONF_CERT_ID] for sid, s in entry.subentries.items() if s.subentry_type == SUBENTRY_CERTIFICATE},
    )
    entry.runtime_data = coordinator
    await coordinator.async_config_entry_first_refresh()
    if not coordinator.is_webos:
        coordinator.active_apps = ActiveAppCoordinator(hass, coordinator)
        await coordinator.active_apps.async_refresh()

    coordinator.playback.async_start()
    entry.async_on_unload(coordinator.playback.async_stop)
    if coordinator.local.enabled:
        entry.async_on_unload(coordinator.local.async_add_listener(coordinator.playback.async_shown))
    entry.async_on_unload(hass.bus.async_listen(EVENT_HOMEASSISTANT_STOP, coordinator.playback.async_release))
    if messages.messages_subentry(coordinator) is not None:
        entry.async_on_unload(await messages.async_setup_action(hass, coordinator))
        entry.async_on_unload(coordinator.messages.youtube.async_start())
        entry.async_on_unload(coordinator.messages.async_start())
    if stremio.stremio_wanted(hass, coordinator):
        entry.async_on_unload(coordinator.stremio.async_start())
    if coordinator.local.enabled:
        await coordinator.local.async_start()
    entry.async_on_unload(
        stremio.get_account(hass).async_add_listener(lambda: hass.async_create_task(_async_reload(hass, entry)))
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    coordinator.resume_turn_off()
    return True


def _async_cleanup_registries(hass: HomeAssistant, entry: HabrewConfigEntry) -> None:
    """Keep the TV device and app entities on the config entry itself (not on subentries).

    Apps are subentries, but they all share one device (the TV); Home Assistant does not allow a device
    to belong to several subentries. Entities of removed apps are deleted here as well.
    """
    dev_reg = dr.async_get(hass)
    ent_reg = er.async_get(hass)
    known = set(TV_ENTITY_SUFFIXES)
    if stremio.get_account(hass).connected:
        known |= {"stremio_playback", "stremio_picture", "player"}
    if entry.options.get(CONF_LOCAL_CONTROL):
        known |= LOCAL_ENTITY_SUFFIXES
    for sid, sub in entry.subentries.items():
        if sub.subentry_type == SUBENTRY_APP:
            known |= {sid, f"{sid}_launch"}
            if sub.data.get(CONF_PLAYBACK):
                known |= {f"{sid}_playback", f"{sid}_last_key", f"{sid}_picture", "player"}
            if sub.data.get(CONF_SOURCE) == SOURCE_MESSAGES:
                known |= {f"{sid}_messages", f"{sid}_power_on_app", f"{sid}_return_to_app"}
    for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
        if ent.unique_id.removeprefix(f"{entry.entry_id}_") not in known:
            ent_reg.async_remove(ent.entity_id)
        elif ent.config_subentry_id is not None:
            ent_reg.async_update_entity(ent.entity_id, config_subentry_id=None)
    device = dev_reg.async_get_or_create(config_entry_id=entry.entry_id, **tv_device_fields(entry))
    if hasattr(device, "config_subentry_id"):
        # HA 2026.x: a device has a single config entry / subentry
        if device.config_subentry_id is not None:
            dev_reg.async_update_device(device.id, new_config_subentry_id=None)
    else:  # older HA: device links several (entry, subentry) pairs
        for sub_id in device.config_entries_subentries.get(entry.entry_id, set()) - {None}:
            dev_reg.async_update_device(
                device.id, remove_config_entry_id=entry.entry_id, remove_config_subentry_id=sub_id
            )


async def _async_reload(hass: HomeAssistant, entry: HabrewConfigEntry) -> None:
    """Reload when apps or certificates are added/removed, but never in the middle of an install."""
    coordinator = entry.runtime_data
    if coordinator.reload_pending:
        return  # the waiting reload picks up this change as well
    coordinator.reload_pending = True
    await coordinator.async_wait_idle()
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: HabrewConfigEntry) -> bool:
    if is_player(entry):
        return await hass.config_entries.async_unload_platforms(entry, PLAYER_PLATFORMS)
    if is_receiver(entry):
        return await hass.config_entries.async_unload_platforms(entry, RECEIVER_PLATFORMS)
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_flush()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: HabrewConfigEntry) -> None:
    """Give the TV back, delete stored certificates, cached packages and repair issues."""
    if is_tv(entry) and await (cloud := local_control.get_cloud(hass)).async_is_paired(entry.entry_id):
        try:
            await cloud.async_release(entry.entry_id, entry.data[CONF_HOST])
        except local_control.LocalControlError as err:
            _LOGGER.warning(
                "%s could not be given back (%s). It still belongs to this Home Assistant: add it again and use "
                "Local control -> Take the TV over, or reset its network settings",
                entry.title,
                err,
            )
            if err.reason != local_control.PROBLEM_LIBRARY:
                await cloud.async_remove(entry.entry_id)
    ir.async_delete_issue(hass, DOMAIN, f"devmode_{entry.entry_id}")
    for sid in entry.subentries:
        ir.async_delete_issue(hass, DOMAIN, f"certificate_{sid}")
    await hass.async_add_executor_job(certificates.remove_entry_files, hass, entry.entry_id)
