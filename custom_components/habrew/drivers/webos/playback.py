"""Adds the playback reporting script to a webOS web app. The packages are not signed."""

from __future__ import annotations

import io
import tarfile

from ..tizen.playback import SCRIPT_NAME, add_script_tag, playback_script
from .ipk import ar_entries, read_ipk_metadata

_AR_MAGIC = b"!<arch>\n"


def inject_playback_ipk(ipk: bytes, url: str) -> bytes:
    """Return the package with the script that reports playback to ``url``. ValueError = it looks different."""
    app_dir = f"usr/palm/applications/{read_ipk_metadata(ipk).app_id}"
    out = bytearray(_AR_MAGIC)
    for name, header, content in ar_entries(ipk):
        if name.startswith("data.tar"):
            content = _inject(content, app_dir, url)
            header = header[:48] + f"{len(content):<10}".encode() + header[58:]
        out += header + content + (b"\n" if len(content) % 2 else b"")
    return bytes(out)


def _inject(data_tar: bytes, app_dir: str, url: str) -> bytes:
    page_name, script_name = f"{app_dir}/index.html", f"{app_dir}/{SCRIPT_NAME}"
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
                if name == script_name:
                    continue
                if not member.isfile():
                    dst.addfile(member)
                    continue
                content = src.extractfile(member)
                if name != page_name:
                    dst.addfile(member, content)
                    continue
                found = True
                prefix = member.name.removesuffix(page_name)
                page, script = add_script_tag(content.read()), playback_script(url)
                member.size = len(page)
                dst.addfile(member, io.BytesIO(page))
                member.name, member.size = prefix + script_name, len(script)
                dst.addfile(member, io.BytesIO(script))
    except (tarfile.TarError, OSError, EOFError) as err:
        raise ValueError(f"Not a valid webOS package: {err}") from err
    if not found:
        raise ValueError("The package has no index.html")
    return out.getvalue()
