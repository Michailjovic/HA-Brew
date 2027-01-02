"""Constants for HA-Brew."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "habrew"
VERSION: Final = "0.12.0b14"
USER_AGENT: Final = f"HA-Brew/{VERSION}"

PLATFORM_TIZEN: Final = "tizen"
PLATFORM_WEBOS: Final = "webos"
PLATFORM_PLAYER: Final = "player"  # another media player (projector): only a wide picture
PLATFORM_RECEIVER: Final = "receiver"  # AV receiver Denon / Marantz: what sound arrives and the sound mode
CONF_SOURCE_ENTITY: Final = "source_entity"

CONF_PLATFORM: Final = "platform"

# webOS TV (Developer Mode SSH)
CONF_SSH_KEY: Final = "ssh_key"
CONF_PASSPHRASE: Final = "passphrase"
CONF_SERIAL: Final = "serial"
DEVMODE_RESET_INTERVAL: Final = timedelta(hours=24)
DEVMODE_WARN_HOURS: Final = 7 * 24

SUBENTRY_CERTIFICATE: Final = "certificate"
SUBENTRY_APP: Final = "app"

# certificate subentry
CONF_CERT_TYPE: Final = "cert_type"
CERT_TYPE_TIZENBREW: Final = "tizenbrew"
CERT_TYPE_P12: Final = "p12"
CERT_TYPE_SAMSUNG: Final = "samsung"  # created by HA-Brew through a Samsung account
CONF_PRIVILEGE: Final = "privilege"
CONF_EXTRA_DUIDS: Final = "extra_duids"
CONF_DUIDS: Final = "duids"
CONF_CERT_ID: Final = "cert_id"
CONF_CERT_FILE: Final = "cert_file"
CONF_AUTHOR_FILE: Final = "author_file"
CONF_DISTRIBUTOR_FILE: Final = "distributor_file"
CONF_CERT_PASSWORD: Final = "password"
CONF_AUTHOR_CN: Final = "author_cn"
CONF_AUTHOR_SERIAL: Final = "author_serial"
CONF_EXPIRES: Final = "expires"

# app subentry
CONF_SOURCE: Final = "source"
SOURCE_GITHUB: Final = "github"
SOURCE_CATALOG: Final = "catalog"
SOURCE_MESSAGES: Final = "messages"  # HA-Brew Messages, the app HA-Brew brings itself (Samsung)
CONF_CATALOG_KEY: Final = "catalog_key"
CONF_PRESET: Final = "preset"
PRESET_CUSTOM: Final = "custom"
CONF_REPO: Final = "repo"
CONF_ASSET_PATTERN: Final = "asset_pattern"
CONF_CERTIFICATE: Final = "certificate"
CONF_PRERELEASES: Final = "include_prereleases"
CONF_SETTINGS: Final = "settings"  # values written into the package (server address, API key …)
CONF_PIN: Final = "pin"  # stay on one version: PIN_TAG + release tag, or PIN_LOCAL + version
PIN_TAG: Final = "tag:"  # a GitHub release
PIN_LOCAL: Final = "local:"  # the package kept from an earlier install

CONF_PLAYBACK: Final = "playback"  # add the playback reporting script to the package
PLAYBACK_PACKAGES: Final = (
    "NuvioTV001",
    "space.nuvio.webos",
)  # apps known to announce playback through navigator.mediaSession
CONF_SEARCH: Final = "search"  # add searching from Home Assistant to the package
SEARCH_PACKAGES: Final = ("tUb3Xq7Lm9", "tUb3Xq7L50")  # YouTube for Tizen (5.5 and newer, 5.0)
YOUTUBE_PACKAGES: Final = (
    *SEARCH_PACKAGES,
    "youtube.leanback.v4",  # LG: YouTube AdFree, by webosbrew or NicholasBly
    "io.github.foxi69.foxtended",  # LG: YouTube Foxtended
)
PLAYBACK_TIMEOUT: Final = 75  # seconds without a report before the app counts as closed (it reports every 25 s)

# LG options
CONF_EXTRA_REPOS: Final = "extra_repos"

# Samsung options
CONF_LOCAL_CONTROL: Final = "local_control"  # Home Assistant in place of SmartThings (experimental)

# TV options (wake-up)
CONF_WAKE_METHOD: Final = "wake_method"
WAKE_NONE: Final = "none"
WAKE_WOL: Final = "wol"
WAKE_ENTITY: Final = "entity"
CONF_MAC: Final = "mac"
CONF_BROADCAST: Final = "broadcast_address"
CONF_WAKE_ENTITY: Final = "wake_entity"
CONF_WAKE_TIMEOUT: Final = "wake_timeout"
DEFAULT_WAKE_TIMEOUT: Final = 60
CONF_READY_ENTITY: Final = "ready_entity"
READY_DOMAINS: Final = ("media_player", "binary_sensor", "switch", "remote")
READY_STATES: Final = ("on", "idle", "playing", "paused", "buffering")
CONF_TURN_OFF: Final = "turn_off_after"
CONF_TURN_OFF_ENTITY: Final = "turn_off_entity"
TURN_OFF_DOMAINS: Final = ("media_player", "switch", "remote")
TURN_OFF_DELAY: Final = 30  # seconds after the last confirmed install before the TV is turned off again

CONFIRM_ATTEMPTS: Final = 3  # how often the app list is read to confirm an install
CONFIRM_DELAY: Final = 4  # seconds between those reads
CERT_WARN_DAYS: Final = 30

UPDATE_INTERVAL: Final = timedelta(minutes=30)
TV_TIMEOUT: Final = 6

STORAGE_VERSION: Final = 1

PANEL_URL: Final = "ha-brew"
PANEL_LINK: Final = f"homeassistant://{PANEL_URL}"
PANEL_COMPONENT: Final = "ha-brew-panel"
CARD_FILES: Final = ("ha-brew-card.js", "ha-brew-sound-card.js", "ha-brew-search-card.js")
STATIC_URL: Final = "/habrew_static"
MESSAGES_ICON_URL: Final = "/habrew_static_messages.png"
