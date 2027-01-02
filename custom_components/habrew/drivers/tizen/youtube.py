"""Adds to "YouTube for Tizen" (SushyDev/tizen-youtube), before it is signed, what Home Assistant needs from it.

The app runs in Samsung's YouTube engine, which has no text fields the TV could type into and tells nobody what it
plays. It brings a small server that passes the YouTube page on and adds its own script to it, so both get a few lines
more. The server takes a text from Home Assistant, the page opens YouTube's search with it. The page says what it plays
and the server passes that on. Nothing else changes.
"""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

from .playback import playback_script

PORT = 8099
KEY, URL = "__HABREW_KEY__", '"__HABREW_URL__"'
SERVICE, PAGE = "service/dist/index.js", "service/dist/assets/userScript.js"


def search_url(host: str, key: str, action: str) -> str:
    return f"http://{host}:{PORT}/__habrew/{key}/{action}"


def _script(name: str) -> str:
    return Path(__file__).with_name(name).read_text(encoding="utf-8")


def player_script(url: str) -> bytes:
    """Reports what YouTube's page plays to ``url``."""
    return _script("habrew-youtube-player.js").encode() + playback_script(url)


def inject_youtube(wgt: bytes, key: str, *, search: bool, report_to: str | None) -> bytes:
    """Return the package with the search and/or the playback reports. ValueError = the package looks different."""
    page = ""
    if search:
        page += _script("habrew-youtube-page.js")
    if report_to:
        page += player_script(f"/__habrew/{key}/report").decode()
    additions = {SERVICE: _script("habrew-youtube-service.js").replace(URL, json.dumps(report_to or "")), PAGE: page}
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(wgt)) as src,
        zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as dst,
    ):
        if missing := additions.keys() - set(src.namelist()):
            raise ValueError(f"The package has no {', '.join(sorted(missing))}, so nothing can be added to it")
        for info in src.infolist():
            data = src.read(info) + additions.get(info.filename, "").replace(KEY, key).encode()
            dst.writestr(info, data, compress_type=info.compress_type)
    return out.getvalue()
