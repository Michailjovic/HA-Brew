"""Adds the playback reporting script to a Tizen web app before it is signed (LG: see webos/playback.py)."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

SCRIPT_NAME = "habrew-playback.js"
_START_PAGE = "index.html"
_TAG = f'\n  <script src="{SCRIPT_NAME}"></script>'
_HEAD_RX = re.compile(r"<head\b[^>]*>", re.IGNORECASE)


def playback_script(url: str) -> bytes:
    script = (Path(__file__).parent / SCRIPT_NAME).read_text(encoding="utf-8")
    return script.replace('"__HABREW_URL__"', json.dumps(url)).encode()


def add_script_tag(page: bytes) -> bytes:
    """Make it the first script of the start page (once). ValueError = there is no <head>."""
    text = page.decode("utf-8")
    if SCRIPT_NAME not in text:
        text, count = _HEAD_RX.subn(lambda m: m.group(0) + _TAG, text, count=1)
        if not count:
            raise ValueError("The start page has no <head>")
    return text.encode("utf-8")


def inject_playback(wgt: bytes, url: str) -> bytes:
    """Return the package with the script that reports playback to ``url``.

    It is the first script of the start page: it has to run before the app, and before Nuvio's own
    updater points relative addresses somewhere else. ValueError = the package looks different.
    """
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(wgt)) as src,
        zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as dst,
    ):
        if _START_PAGE not in src.namelist():
            raise ValueError(f"The package has no {_START_PAGE}")
        for info in src.infolist():
            if info.filename == SCRIPT_NAME:
                continue
            data = src.read(info)
            if info.filename == _START_PAGE:
                data = add_script_tag(data)
            dst.writestr(info, data, compress_type=info.compress_type)
        dst.writestr(SCRIPT_NAME, playback_script(url))
    return out.getvalue()
