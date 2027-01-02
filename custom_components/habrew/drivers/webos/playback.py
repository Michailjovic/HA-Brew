"""Adds the playback reporting script to a webOS web app. The packages are not signed."""

from __future__ import annotations

import io
import tarfile
from collections.abc import Callable

from ..tizen.playback import SCRIPT_NAME, add_script_tag, playback_script
from ..tizen.youtube import player_script
from .ipk import ar_entries, read_ipk_metadata

_AR_MAGIC = b"!<arch>\n"
START_PAGE, USER_SCRIPT = "index.html", "webOSUserScripts/userScript.js"
# file of the app: what becomes of it, and new files next to it
type Change = Callable[[bytes], tuple[bytes, dict[str, bytes]]]


def inject_playback_ipk(ipk: bytes, url: str) -> bytes:
    """Return the package with the script that reports playback to ``url``. ValueError = it looks different."""
    return _changed(ipk, START_PAGE, lambda page: (add_script_tag(page), {SCRIPT_NAME: playback_script(url)}))


def inject_youtube_ipk(ipk: bytes, url: str) -> bytes:
    """The same for apps that open YouTube's page for TVs. The TV runs their user script in it, so it gets longer.

    The page comes over https and Home Assistant usually has no certificate; the TV lets it ask there all the same.
    """
    return _changed(
        ipk, USER_SCRIPT, lambda script: (player_script(url) + b";\n" + script, {})
    )  # an error there is theirs


def _changed(ipk: bytes, file: str, change: Change) -> bytes:
    app_dir = f"usr/palm/applications/{read_ipk_metadata(ipk).app_id}"
    out = bytearray(_AR_MAGIC)
    for name, header, content in ar_entries(ipk):
        if name.startswith("data.tar"):
            content = _changed_data(content, app_dir, file, change)
            header = header[:48] + f"{len(content):<10}".encode() + header[58:]
        out += header + content + (b"\n" if len(content) % 2 else b"")
    return bytes(out)


def _changed_data(data_tar: bytes, app_dir: str, file: str, change: Change) -> bytes:
    if data_tar[:2] != b"\x1f\x8b":
        raise ValueError("The package is compressed in an unknown way")
    out = io.BytesIO()
    found = False
    try:
        with (
            tarfile.open(fileobj=io.BytesIO(data_tar), mode="r|gz") as src,
            # the TV's installer is old: no PAX headers
            tarfile.open(fileobj=out, mode="w|gz", format=tarfile.GNU_FORMAT, compresslevel=6) as dst,
        ):
            for member in src:
                name = member.name.removeprefix("./")
                if name == f"{app_dir}/{SCRIPT_NAME}":
                    continue
                if not member.isfile():
                    dst.addfile(member)
                    continue
                content = src.extractfile(member)
                if name != f"{app_dir}/{file}":
                    dst.addfile(member, content)
                    continue
                found = True
                prefix = member.name.removesuffix(file)
                changed, added = change(content.read())
                for path, data in {file: changed, **added}.items():
                    member.name, member.size = prefix + path, len(data)
                    dst.addfile(member, io.BytesIO(data))
    except (tarfile.TarError, OSError, EOFError) as err:
        raise ValueError(f"Not a valid webOS package: {err}") from err
    if not found:
        raise ValueError(f"The package has no {file}")
    return out.getvalue()
