"""Adds the playback reporting script to a Tizen web app before it is signed."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

SCRIPT_NAME = "habrew-playback.js"
_START_PAGE = "index.html"
_HEAD_RX = re.compile(r"<head\b[^>]*>", re.IGNORECASE)


def inject_playback(wgt: bytes, url: str) -> bytes:
    """Return the package with the script that reports playback to ``url``.

    It is the first script of the start page: it has to run before the app, and before Nuvio's own
    updater points relative addresses somewhere else. ValueError = the package looks different.
    """
    script = (Path(__file__).parent / SCRIPT_NAME).read_text(encoding="utf-8")
    script = script.replace('"__HABREW_URL__"', json.dumps(url))
    tag = f'\n  <script src="{SCRIPT_NAME}"></script>'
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
                page = data.decode("utf-8")
                if SCRIPT_NAME not in page:
                    page, count = _HEAD_RX.subn(lambda m: m.group(0) + tag, page, count=1)
                    if not count:
                        raise ValueError(f"{_START_PAGE} has no <head>")
                data = page.encode("utf-8")
            dst.writestr(info, data, compress_type=info.compress_type)
        dst.writestr(SCRIPT_NAME, script)
    return out.getvalue()
