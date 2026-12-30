"""Adds searching from Home Assistant to "YouTube for Tizen" (SushyDev/tizen-youtube) before it is signed.

The app runs in Samsung's YouTube engine, which has no text fields the TV could type into. It brings a small server
that passes the YouTube page on and adds its own script to it, so both get a few lines more: the server takes a
text from Home Assistant, the page picks it up and opens YouTube's search with it. Nothing else changes.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

PORT = 8099
KEY = "__HABREW_KEY__"
ADDITIONS = {  # file of the package: what is added at its end
    "service/dist/index.js": "habrew-youtube-service.js",
    "service/dist/assets/userScript.js": "habrew-youtube-page.js",
}


def search_url(host: str, key: str, action: str) -> str:
    return f"http://{host}:{PORT}/__habrew/{key}/{action}"


def inject_search(wgt: bytes, key: str) -> bytes:
    """Return the package with the search. ValueError = the package looks different."""
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(wgt)) as src,
        zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as dst,
    ):
        if missing := ADDITIONS.keys() - set(src.namelist()):
            raise ValueError(f"The package has no {', '.join(sorted(missing))}, so searching cannot be added")
        for info in src.infolist():
            data = src.read(info)
            if (addition := ADDITIONS.get(info.filename)) is not None:
                script = Path(__file__).with_name(addition).read_text(encoding="utf-8")
                data += script.replace(KEY, key).encode()
            dst.writestr(info, data, compress_type=info.compress_type)
    return out.getvalue()
