"""Confirming installs, app settings, editing, versions, bulk installs, reloads and catalog robustness."""

from __future__ import annotations

import asyncio
import io
import zipfile
from datetime import timedelta
from types import MappingProxyType
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import ConfigSubentry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.habrew.catalog import (
    CatalogClient,
    CatalogEntry,
    CatalogError,
    parse_snapshot,
    parse_webosbrew,
)
from custom_components.habrew.const import DOMAIN
from custom_components.habrew.coordinator import _older
from custom_components.habrew.drivers.tizen import UserSettingsError, apply_settings, validate_settings
from custom_components.habrew.github import GitHubClient, GitHubError, NoMatchingAsset, ReleaseAsset

from .conftest import make_wgt
from .test_catalog_ws import snapshot, tv  # noqa: F401  (fixture)
from .test_update import ASSET, _enable_turn_off, setup, turn_off_calls  # noqa: F401  (fixtures)

ENTITY = "update.m70_nuvio_tv"
LATEST_ASSET = GitHubClient.latest_asset  # before the fixtures replace it
NUVIO_KEY = "tizen-community:nuviotv-official.wgt"


@pytest.fixture(autouse=True)
def fast():
    with (
        patch("custom_components.habrew.coordinator.WAKE_POLL", 0.05),
        patch("custom_components.habrew.coordinator.WAKE_SETTLE", 0),
        patch("custom_components.habrew.coordinator.CONFIRM_DELAY", 0),
    ):
        yield


@pytest.fixture
def wol(sdbd):
    def magic(mac, broadcast="255.255.255.255", port=9):
        sdbd.awake = True

    with patch("custom_components.habrew.coordinator.send_magic_packet", magic):
        yield


async def _install(hass: HomeAssistant) -> None:
    await hass.services.async_call("update", "install", {"entity_id": ENTITY}, blocking=True)


async def _ws(client, **payload) -> dict:
    await client.send_json_auto_id(payload)
    return await client.receive_json()


async def _later(hass: HomeAssistant, seconds: int = 61) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await hass.async_block_till_done()


# ---------------------------------------------------------------------- confirming an install


async def test_unchanged_version_is_not_up_to_date(hass, setup, sdbd, turn_off_calls, wol) -> None:  # noqa: F811
    """The TV claims success but keeps the old version: error, still offered, TV stays on."""
    entry, _ = setup
    await _enable_turn_off(hass, entry)
    sdbd.awake = False
    sdbd.install_version = "1.3.6"
    with pytest.raises(HomeAssistantError, match="does not report the new version"):
        await _install(hass)
    await _later(hass)
    state = hass.states.get(ENTITY)
    assert (state.state, state.attributes["installed_version"], state.attributes["latest_version"]) == (
        "on",
        "1.3.6",
        "1.4.2",
    )
    assert turn_off_calls == []
    assert entry.runtime_data.installed_releases == {}


async def test_no_answer_after_install(hass, setup, sdbd, turn_off_calls, wol) -> None:  # noqa: F811
    """The TV does not answer right after the install: nothing is assumed, the next poll settles it."""
    entry, _ = setup
    await _enable_turn_off(hass, entry)
    sdbd.awake = False
    coordinator = entry.runtime_data
    original = coordinator._install

    async def install_then_vanish(*args):
        version = await original(*args)
        sdbd.awake = False
        return version

    with patch.object(coordinator, "_install", install_then_vanish):
        await _install(hass)
    await _later(hass)
    assert hass.states.get(ENTITY).state == "on" and turn_off_calls == []
    sdbd.awake = True
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).state == "off"


async def test_uninstall_of_managed_app_turns_tv_off(hass, setup, sdbd, turn_off_calls, wol, hass_ws_client) -> None:  # noqa: F811
    """Uninstalling reloads the entry; the turn-off countdown survives that."""
    entry, _ = setup
    await _enable_turn_off(hass, entry)
    sdbd.awake = False
    client = await hass_ws_client(hass)
    res = await _ws(
        client,
        type="habrew/app/uninstall",
        entry_id=entry.entry_id,
        app_id="NuvioTV001.NuvioTV",
        subentry_id="app1",
    )
    assert res["success"], res
    await hass.async_block_till_done()
    assert "app1" not in entry.subentries
    await _later(hass)
    assert [c.data["entity_id"] for c in turn_off_calls] == ["media_player.m70"]


async def test_reload_waits_for_running_install(hass, setup, sdbd) -> None:  # noqa: F811
    entry, _ = setup
    coordinator = entry.runtime_data
    gate, started = asyncio.Event(), asyncio.Event()
    original = coordinator.device.install

    async def slow(*args, **kwargs):
        started.set()
        await gate.wait()
        return await original(*args, **kwargs)

    with patch.object(coordinator.device, "install", slow):
        task = hass.async_create_task(_install(hass))
        await started.wait()
        for n in range(2):
            hass.config_entries.async_add_subentry(
                entry,
                ConfigSubentry(
                    data=MappingProxyType(dict(entry.subentries["app1"].data) | {"repo": f"a/b{n}"}),
                    subentry_type="app",
                    title=f"Second {n}",
                    unique_id=f"second{n}",
                ),
            )
        await asyncio.sleep(0.05)
        assert entry.runtime_data is coordinator and hass.states.get(ENTITY).attributes["in_progress"] is True
        gate.set()
        await task
    await hass.async_block_till_done()
    assert entry.runtime_data is not coordinator and len(entry.runtime_data.app_subentries) == 3
    assert hass.states.get(ENTITY).attributes["installed_version"] == "1.4.2"


# ---------------------------------------------------------------------- GitHub


async def test_github_timeout_keeps_entities(hass, setup) -> None:  # noqa: F811
    entry, _ = setup
    coordinator = entry.runtime_data
    with (
        patch("custom_components.habrew.github.GitHubClient.latest_asset", LATEST_ASSET),
        patch.object(coordinator.github, "_session") as session,
    ):
        session.get.side_effect = TimeoutError()
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert coordinator.last_update_success
    state = hass.states.get(ENTITY)
    assert state.state == "on" and "timeout" in state.attributes["last_error"]


def _release(tag: str, prerelease: bool = False, name: str = "a.wgt") -> dict:
    return {
        "tag_name": tag,
        "prerelease": prerelease,
        "assets": [{"name": name, "browser_download_url": f"https://x/{tag}", "digest": "sha256:ABC"}],
    }


async def test_stable_release_behind_prereleases() -> None:
    client = GitHubClient(None, "x")
    client._get_json = AsyncMock(side_effect=[[_release(f"n{i}", True) for i in range(30)], _release("1.0")])
    asset = await client.latest_asset("a/b", r"\.wgt$")
    assert (asset.tag, asset.sha256) == ("1.0", "abc")
    client._get_json = AsyncMock(return_value=[_release("1.0", name="a.zip")])
    with pytest.raises(NoMatchingAsset):
        await client.latest_asset("a/b", r"\.wgt$")


async def test_github_checksum(hass, setup) -> None:  # noqa: F811
    entry, _ = setup
    bad = ReleaseAsset(**{**ASSET.__dict__, "url": "https://x/new.wgt", "sha256": "0" * 64})
    with patch("custom_components.habrew.github.GitHubClient.latest_asset", AsyncMock(return_value=bad)):
        await entry.runtime_data.async_refresh()
    assert "checksum" in entry.runtime_data.data.errors["app1"]
    assert entry.runtime_data.data.releases["app1"].url == ASSET.url


# ---------------------------------------------------------------------- catalog


def _wgt_asset(name: str, version: str = "1.0", package: str = "Pkg0000001", **extra) -> dict:
    return {
        "name": name,
        "browser_download_url": f"https://x/{name}",
        "package_version": version,
        "package_id": package,
        "app_id": f"{package}.App",
        **extra,
    }


def test_variants_keep_their_own_key() -> None:
    def parse(names: list[str]):
        apps = [{"file": n, "name": "YT", "version": "1.6.0", "repo": "a/b"} for n in names]
        return parse_snapshot(
            {
                "providers": [
                    {
                        "id": "tizen-community",
                        "releases": [
                            {"assets": [_wgt_asset(n, "1.6.0", f"Pkg{i}") for i, n in enumerate(names)]},
                        ],
                        "catalog": {"apps": apps},
                    }
                ]
            }
        )

    catalog = parse(["yt-1.6.0-tizen-5.0.wgt", "yt-1.6.0-tizen-5.5.wgt"])
    keys = ["tizen-community:yt-#-tizen-5.0.wgt", "tizen-community:yt-#-tizen-5.5.wgt"]
    assert list(catalog.entries) == keys
    old = "tizen-community:yt-#-tizen-#.wgt"  # key stored by HA-Brew 0.6.x
    assert catalog.resolve(old, asset_name="yt-1.6.0-tizen-5.0.wgt").key == keys[0]
    assert catalog.resolve(old, package_id="Pkg0").key == keys[0]
    assert catalog.resolve(old).key == keys[1]
    assert catalog.resolve(old, keys[0], asset_name="yt-1.6.0-tizen-5.5.wgt").key == keys[0]
    # one variant is dropped: the remaining one is found under the long key as well
    alone = parse(["yt-1.6.0-tizen-5.5.wgt"])
    assert list(alone.entries) == [old] and alone.resolve(keys[1]).key == old
    assert alone.resolve("tizen-community:gone.wgt") is None


def test_webosbrew_details() -> None:
    package = {
        "id": "org.app",
        "category": "game",
        "requirements": {"webosRelease": ">=5.0"},
        "stats": {"downloads": 7},
        "screenshots": [{"url": "https://x/1.png"}, {"url": "http://x/2.png"}],
        "manifestUrl": "https://host/app/manifest.json",
        "manifest": {"version": "1", "ipkUrl": "app.ipk"},
    }
    catalog = parse_webosbrew({"packages": [package]})
    entry = catalog.entries["webosbrew:org.app"]
    assert (entry.required_version, entry.downloads, entry.screenshots) == ("5.0", 7, ["https://x/1.png"])
    assert entry.url == "https://host/app/app.ipk" and catalog.categories == {"game": "Games"}
    url = "https://raw.githubusercontent.com/Someone/repo/main/apps.json"
    [extra] = parse_webosbrew({"packages": [package]}, url).entries.values()
    assert extra.key.startswith("repo-") and extra.repo_label == "Someone"


@pytest.mark.parametrize(
    ("current", "required", "older"),
    [("7", "7.0", False), ("11.2.0", "11", False), ("4.4", "5.0", True), ("9.0", "10.0", True), ("", "5", False)],
)
def test_older(current: str, required: str, older: bool) -> None:
    assert _older(current, required) is older


class _Response:
    def __init__(self, status: int, data=None) -> None:
        self.status, self._data, self.headers = status, data, {}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args) -> bool:
        return False

    async def json(self, content_type=None):
        return self._data


class _Session:
    def __init__(self, *responses) -> None:
        self.responses = list(responses)

    def get(self, *args, **kwargs):
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


async def test_catalog_falls_back_to_last_copy() -> None:
    good = _Response(200, {"providers": []})
    broken = {"providers": [{"id": "x", "releases": [{"assets": None}]}]}
    client = CatalogClient(_Session(good, _Response(503), _Response(200, broken), TimeoutError()), "x")
    first = await client.get()
    for _ in range(3):
        assert await client.get(force=True) is first
    with pytest.raises(CatalogError):
        await CatalogClient(_Session(_Response(200, broken)), "x").get()


async def test_additional_repositories() -> None:
    listing = {"packages": [{"id": "org.app", "title": "A", "manifest": {"version": "1", "ipkUrl": "https://x/a.ipk"}}]}
    session = _Session(_Response(200, listing), _Response(200, listing), _Response(500))
    client = CatalogClient(session, "x", "https://main/apps.json", parse_webosbrew)
    client.set_extra(["https://one/apps.json"])
    assert len((await client.get()).entries) == 2
    client.set_extra(["https://one/apps.json", "https://broken/apps.json"])
    assert len((await client.get()).entries) == 2  # one repository down does not hide the rest


# ---------------------------------------------------------------------- app settings

SPEC = {
    "file": "js/config.js",
    "fields": [
        {
            "key": "url",
            "label": "Server",
            "type": "text",
            "pattern": "^https?://\\S+$",
            "find": 'url: ""',
            "replace": 'url: "{value}"',
        },
        {
            "key": "token",
            "label": "Token",
            "type": "text",
            "required": False,
            "find": 'token: ""',
            "replace": 'token: "{value}"',
        },
    ],
}
PORT = {
    "fields": [
        {
            "key": "port",
            "label": "Port",
            "type": "number",
            "required": False,
            "default": "8099",
            "min": 1024,
            "max": 65535,
            "disallow": [8001],
            "targets": [
                {"file": "config.xml", "find": "required_version", "replace": "required_version"},
                {"file": "index.html", "find": "<html>", "replace": "<html>{value}"},
            ],
        }
    ]
}


def _with_config(text: str = 'c = {url: "", token: ""}') -> bytes:
    out = io.BytesIO(make_wgt())
    with zipfile.ZipFile(out, "a") as zf:
        zf.writestr("js/config.js", text)
    return out.getvalue()


def _read(wgt: bytes, name: str) -> str:
    with zipfile.ZipFile(io.BytesIO(wgt)) as zf:
        return zf.read(name).decode()


def test_apply_settings() -> None:
    out = apply_settings(_with_config(), SPEC, {"url": "http://ha:8123", "token": 'a"b\\'})
    assert _read(out, "js/config.js") == 'c = {url: "http://ha:8123", token: "a\\"b\\\\"}'
    assert _read(out, "js/app bundle.js") == "x" * 20000
    assert _read(apply_settings(make_wgt(), PORT, {}), "index.html") == "<html>8099</html>"
    with pytest.raises(UserSettingsError, match="Missing"):
        apply_settings(_with_config(), SPEC, {})
    with pytest.raises(UserSettingsError, match="no longer"):
        apply_settings(_with_config("changed"), SPEC, {"url": "http://x"})
    with pytest.raises(UserSettingsError, match="no file"):
        apply_settings(make_wgt(), SPEC, {"url": "http://x"})


def test_validate_settings() -> None:
    assert validate_settings(SPEC, {"url": " http://x ", "token": "", "other": "1"}) == {"url": "http://x"}
    for values in ({}, {"url": "ftp://x"}, {"url": "http://x\ny"}):
        with pytest.raises(UserSettingsError):
            validate_settings(SPEC, values)
    assert validate_settings(PORT, {"port": "9000"}) == {"port": "9000"}
    for port in ("80", "8001", "abc", "70000"):
        with pytest.raises(UserSettingsError):
            validate_settings(PORT, {"port": port})


async def test_app_with_settings(hass, tv, hass_ws_client, sdbd) -> None:  # noqa: F811
    """Values are required before installing, reach the package on the TV and never leave HA again."""
    from custom_components.habrew.diagnostics import async_get_config_entry_diagnostics

    entry, download = tv
    package = _with_config()
    download.return_value = package
    catalog = parse_snapshot(snapshot(package))
    catalog.entries[NUVIO_KEY].user_settings = SPEC
    client = await hass_ws_client(hass)
    add = {
        "type": "habrew/app/add",
        "entry_id": entry.entry_id,
        "certificate": "cert1",
        "source": "catalog",
        "catalog_key": NUVIO_KEY,
    }
    with patch("custom_components.habrew.catalog.CatalogClient.get", AsyncMock(return_value=catalog)):
        res = await _ws(client, **add)
        assert res["error"]["code"] == "invalid_settings"
        res = await _ws(client, **add, settings={"url": "http://ha:8123", "token": "s3cret-token"})
        sid = res["result"]["subentry_id"]
        await hass.async_block_till_done()
        res = await _ws(client, type="habrew/app/install", entry_id=entry.entry_id, subentry_id=sid)
        assert res["success"], res
        assert _read(sdbd.pushed, "js/config.js") == 'c = {url: "http://ha:8123", token: "s3cret-token"}'

        # an empty value keeps the stored one
        edit = {"type": "habrew/app/update", "entry_id": entry.entry_id, "subentry_id": sid}
        assert (await _ws(client, **edit, settings={"url": "http://new", "token": ""}))["success"]
        await hass.async_block_till_done()
        assert dict(entry.subentries[sid].data["settings"]) == {"url": "http://new", "token": "s3cret-token"}
        overview = await _ws(client, type="habrew/overview")
        [app] = overview["result"]["tvs"][0]["apps"]
        assert app["settings_set"] == ["token", "url"] and app["settings_missing"] is False
        assert "s3cret-token" not in str(overview)
        assert "s3cret-token" not in str(await async_get_config_entry_diagnostics(hass, entry))


async def test_taken_over_app_needs_settings(hass, tv, hass_ws_client, sdbd) -> None:  # noqa: F811
    """An app added by an older HA-Brew: the update is refused instead of wiping its configuration."""
    entry, _ = tv
    client = await hass_ws_client(hass)
    res = await _ws(
        client,
        type="habrew/app/add",
        entry_id=entry.entry_id,
        certificate="cert1",
        source="catalog",
        catalog_key=NUVIO_KEY,
    )
    sid = res["result"]["subentry_id"]
    await hass.async_block_till_done()
    entry.runtime_data.data.releases[sid].user_settings = SPEC
    res = await _ws(client, type="habrew/app/install", entry_id=entry.entry_id, subentry_id=sid)
    assert res["error"]["code"] == "settings_missing" and sdbd.installs == []


# ---------------------------------------------------------------------- editing, versions, bulk


async def test_edit_and_pin(hass, setup, sdbd, hass_ws_client, wgt) -> None:  # noqa: F811
    entry, download = setup
    await _install(hass)
    client = await hass_ws_client(hass)
    edit = {"type": "habrew/app/update", "entry_id": entry.entry_id, "subentry_id": "app1"}
    assert (await _ws(client, **edit, certificate="nope"))["error"]["code"] == "invalid_certificate"
    assert (await _ws(client, **edit, name="Nuvio", include_prereleases=True))["success"]
    await hass.async_block_till_done()
    assert entry.subentries["app1"].title == "Nuvio" and entry.subentries["app1"].data["include_prereleases"] is True

    # a new version is installed, the old package is kept
    newer = ReleaseAsset(**{**ASSET.__dict__, "tag": "1.5.0", "url": "https://x/b.wgt"})
    download.return_value = make_wgt("1.5.0")
    sdbd.install_version = "1.5.0"
    with patch("custom_components.habrew.github.GitHubClient.latest_asset", AsyncMock(return_value=newer)):
        await entry.runtime_data.async_refresh()
        await entry.runtime_data.async_install("app1")
        with patch("custom_components.habrew.github.GitHubClient.assets", AsyncMock(return_value=[newer, ASSET])):
            res = await _ws(client, type="habrew/app/versions", entry_id=entry.entry_id, subentry_id="app1")
        assert [v["pin"] for v in res["result"]["versions"]] == ["local:1.4.2", "tag:1.5.0", "tag:1.4.2"]

        assert (await _ws(client, **edit, pin="local:1.4.2"))["success"]
        await hass.async_block_till_done()
        overview = await _ws(client, type="habrew/overview")
        [app] = overview["result"]["tvs"][0]["apps"]
        assert (app["installed_version"], app["latest_version"], app["update_available"]) == ("1.5.0", "1.4.2", True)
        assert hass.states.get(app["entity_id"]).state == "off"  # Home Assistant does not nag about a downgrade
        sdbd.install_version = "1.4.2"
        res = await _ws(client, type="habrew/app/install", entry_id=entry.entry_id, subentry_id="app1")
        assert res["success"], res
        with patch("custom_components.habrew.github.GitHubClient.assets", AsyncMock(return_value=[])):
            versions = await entry.runtime_data.async_versions("app1")
        assert versions[0]["pin"] == "local:1.5.0"  # and forward again

        assert (await _ws(client, **edit, pin=None))["success"]
        await hass.async_block_till_done()
        assert entry.runtime_data.latest_version("app1") == "1.5.0"


async def test_restore_missing_apps(hass, setup, sdbd, hass_ws_client) -> None:  # noqa: F811
    entry, _ = setup
    client = await hass_ws_client(hass)
    sdbd.apps.clear()  # e.g. LG Developer Mode expired
    await entry.runtime_data.async_refresh()
    res = await _ws(client, type="habrew/overview")
    [app] = res["result"]["tvs"][0]["apps"]
    assert app["missing"] is True and app["installed_version"] is None
    res = await _ws(client, type="habrew/install_all", entry_id=entry.entry_id, mode="missing")
    assert res["result"] == {"installed": ["Nuvio TV"], "failed": []}
    assert not entry.runtime_data.is_missing("app1")

    # removed on purpose: not missing
    await entry.runtime_data.async_uninstall("NuvioTV001.NuvioTV")
    assert not entry.runtime_data.is_missing("app1")


async def test_update_all_reports_failures(hass, setup, sdbd, hass_ws_client) -> None:  # noqa: F811
    entry, _ = setup
    client = await hass_ws_client(hass)
    sdbd.install_result = "author_mismatch"
    res = await _ws(client, type="habrew/install_all", entry_id=entry.entry_id, mode="updates")
    [failed] = res["result"]["failed"]
    assert (failed["subentry_id"], failed["code"]) == ("app1", "install_author_mismatch")
    res = await _ws(client, type="habrew/app/notes", entry_id=entry.entry_id, subentry_id="app1")
    assert res["result"]["notes"] == "Bug fixes"


async def test_web_version(hass, setup, sdbd) -> None:  # noqa: F811
    """Jellyfin builds always report 0.1.0; the version of the web client decides."""
    entry, _ = setup
    coordinator = entry.runtime_data
    release = coordinator.data.releases["app1"]
    release.version, release.tv_version = "10.11.11", "0.1.0"
    sdbd.apps["NuvioTV001"] = ("NuvioTV001.NuvioTV", "Jellyfin", "0.1.0")
    await coordinator.async_refresh_tv()
    assert coordinator.update_available("app1")
    coordinator.installed_releases["app1"] = {"url": "old", "version": "10.11.11", "tv_version": "0.1.0"}
    assert coordinator.installed_version("app1") == "10.11.11" and not coordinator.update_available("app1")
    release.version = "10.11.12"
    assert coordinator.installed_version("app1") == "10.11.11" and coordinator.update_available("app1")


async def test_certificate_expiry_issue(hass, setup) -> None:  # noqa: F811
    entry, _ = setup
    issues = ir.async_get(hass)
    for days, key in ((10, "certificate_expiring"), (-2, "certificate_expired"), (200, None)):
        cert = entry.subentries["cert1"]
        expires = (dt_util.utcnow() + timedelta(days=days, hours=1)).isoformat()
        hass.config_entries.async_update_subentry(entry, cert, data={**cert.data, "expires": expires})
        await hass.async_block_till_done()
        issue = issues.async_get_issue(DOMAIN, "certificate_cert1")
        assert (issue.translation_key if issue else None) == key


def test_entry_defaults() -> None:
    assert CatalogEntry(key="k", provider="p", file="f", name="n").as_dict()["user_settings"] is None


async def test_github_error_message() -> None:
    client = GitHubClient(_Session(TimeoutError()), "x")
    with pytest.raises(GitHubError, match="timeout"):
        await client.download("https://x")


async def test_card_is_loaded(hass, tv) -> None:  # noqa: F811
    urls = hass.data["frontend_extra_module_url"].urls
    assert any(u.startswith("/habrew_static/ha-brew-card.js?v=") for u in urls)
