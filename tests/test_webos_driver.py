"""LG webOS driver against the fake Developer Mode SSH server (no Home Assistant involved)."""

from __future__ import annotations

import io
import tarfile

import pytest

from custom_components.habrew.drivers.base import DeviceAuthError, DeviceConnectError, InstallError, LaunchError
from custom_components.habrew.drivers.webos import (
    WebosDevice,
    fetch_key,
    inject_playback_ipk,
    inject_youtube_ipk,
    load_key,
    parse_remaining,
    read_ipk_metadata,
)
from custom_components.habrew.drivers.webos.devmode import DevModeError
from custom_components.habrew.drivers.webos.ipk import ar_entries

from .mock_webos import PASSPHRASE, SERIAL, TOKEN, MockKeyServer, MockWebosTv, make_ipk, make_key_pem


@pytest.fixture
async def webos_tv(socket_enabled):
    tv = MockWebosTv()
    await tv.start()
    yield tv
    await tv.stop()


def _device(tv: MockWebosTv, pem: str | None = None, passphrase: str = PASSPHRASE) -> WebosDevice:
    return WebosDevice("127.0.0.1", pem or tv.key_pem, passphrase, port=tv.port)


def test_inject_playback() -> None:
    page = b'<!DOCTYPE html>\n<html><head>\n<script src="app.js"></script></head></html>'
    original = make_ipk(page=page)
    package = inject_playback_ipk(original, "http://192.168.1.2/api/webhook/abc")
    package = inject_playback_ipk(package, "http://192.168.1.2/api/webhook/def")
    assert read_ipk_metadata(package) == read_ipk_metadata(original)

    def files(ipk: bytes) -> dict[str, bytes]:
        [data] = [content for name, _, content in ar_entries(ipk) if name == "data.tar.gz"]
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            names = [m.name for m in tar.getmembers() if m.isfile()]
            assert len(names) == len(set(names))
            return {name: tar.extractfile(name).read() for name in names}

    before, after = files(original), files(package)
    app = next(name for name in before if name.endswith("index.html")).removesuffix("index.html")
    script = after.pop(f"{app}habrew-playback.js").decode()
    assert 'var URL = "http://192.168.1.2/api/webhook/def";' in script
    changed = after.pop(f"{app}index.html").decode()
    assert changed.count("habrew-playback.js") == 1
    assert changed.index("habrew-playback.js") < changed.index("app.js")
    assert before.pop(f"{app}index.html") == page and after == before
    with pytest.raises(ValueError, match="<head>"):
        inject_playback_ipk(make_ipk(), "http://x")


def test_inject_youtube() -> None:
    url = "http://192.168.1.2/api/webhook/abc"
    original = make_ipk("youtube.leanback.v4", "0.8.6", "YouTube AdFree", user_script=b"own();")
    package = inject_youtube_ipk(original, url)
    assert read_ipk_metadata(package) == read_ipk_metadata(original)
    [data] = [content for name, _, content in ar_entries(package) if name == "data.tar.gz"]
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        app = "./usr/palm/applications/youtube.leanback.v4/"
        script = tar.extractfile(f"{app}webOSUserScripts/userScript.js").read().decode()
        assert tar.extractfile(f"{app}index.html").read() == b"<html></html>"
    assert script.index("habrewSource") < script.index(f'var URL = "{url}";') < script.index("own();")
    with pytest.raises(ValueError, match=r"userScript\.js"):
        inject_youtube_ipk(make_ipk(), url)


def test_read_ipk_metadata() -> None:
    meta = read_ipk_metadata(make_ipk("youtube.leanback.v4", "0.5.3", "YouTube AdFree"))
    assert (meta.package_id, meta.app_id, meta.version, meta.name) == (
        "youtube.leanback.v4",
        "youtube.leanback.v4",
        "0.5.3",
        "YouTube AdFree",
    )
    with pytest.raises(ValueError):
        read_ipk_metadata(b"PK\x03\x04 not an ipk")


def test_parse_remaining() -> None:
    assert parse_remaining("992:14:20") == 992 * 3600 + 14 * 60 + 20
    with pytest.raises(DevModeError):
        parse_remaining("GNL")


def test_load_key() -> None:
    pem = make_key_pem()
    assert load_key(pem, PASSPHRASE).get_algorithm() == "ssh-rsa"
    with pytest.raises(DeviceAuthError):
        load_key(pem, "WRONG1")


async def test_fetch_key(socket_enabled) -> None:
    server = MockKeyServer(make_key_pem())
    await server.start()
    try:
        pem = await fetch_key("127.0.0.1", server.port)
    finally:
        await server.stop()
    assert pem.startswith("-----BEGIN RSA PRIVATE KEY-----") and "END RSA PRIVATE KEY" in pem
    with pytest.raises(DeviceConnectError):
        await fetch_key("127.0.0.1", server.port, timeout=1)


async def test_info_apps_token(webos_tv: MockWebosTv) -> None:
    device = _device(webos_tv)
    info = await device.get_info()
    assert info.serial == SERIAL and info.model == "OLED55MOCK" and info.sdk_version == "11.2.0"
    apps = {a.app_id: a for a in await device.list_apps()}
    assert apps["space.nuvio.webos"].version == "1.4.0"
    assert apps["space.nuvio.webos"].origin == "sideload"
    assert await device.session_token() == TOKEN


async def test_install(webos_tv: MockWebosTv) -> None:
    device = _device(webos_tv)
    progress: list[tuple[str, int]] = []
    await device.install(
        make_ipk(version="1.4.4"), "space.nuvio.webos", "space.nuvio.webos", lambda *p: progress.append(p)
    )
    assert webos_tv.installed == ["space.nuvio.webos"]
    assert webos_tv.apps["space.nuvio.webos"]["version"] == "1.4.4"
    assert progress[0] == ("upload", 0) and ("upload", 100) in progress and progress[-1] == ("install", 100)
    assert webos_tv.files == {}  # temporary package removed

    webos_tv.install_result = "fail"
    with pytest.raises(InstallError) as err:
        await device.install(make_ipk(), "space.nuvio.webos", "space.nuvio.webos")
    assert err.value.code == "-5"
    assert "IPK Extraction Failure" in str(err.value)

    with pytest.raises(ValueError):
        await device.install(make_ipk(), "bad id; rm -rf /", "x")


async def test_launch(webos_tv: MockWebosTv) -> None:
    device = _device(webos_tv)
    await device.launch("space.nuvio.webos")
    assert webos_tv.launched == ["space.nuvio.webos"]
    with pytest.raises(LaunchError):
        await device.launch("com.missing.app")


async def test_auth_and_connect_errors(webos_tv: MockWebosTv) -> None:
    with pytest.raises(DeviceAuthError):
        await _device(webos_tv, pem=make_key_pem()).get_info()  # key from a reinstalled Dev Mode
    with pytest.raises(DeviceAuthError):
        await _device(webos_tv, passphrase="WRONG1").get_info()
    closed = WebosDevice("127.0.0.1", webos_tv.key_pem, PASSPHRASE, port=1)
    with pytest.raises(DeviceConnectError):
        await closed.list_apps()
