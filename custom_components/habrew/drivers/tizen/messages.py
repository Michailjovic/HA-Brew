"""Builds the package of "HA-Brew Messages", the app that shows messages from Home Assistant on the TV."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

MESSAGES_DIR = Path(__file__).parent / "messages"
MESSAGES_ICON = MESSAGES_DIR / "icon.png"
MESSAGES_PORT = 8195  # the same in service.js
_FILES = ("config.xml", "index.html", "icon.png", "service/service.js")
_VERSION_RX = re.compile(r'<widget\b[^>]*\sversion="([^"]+)"')


def messages_version() -> str:
    match = _VERSION_RX.search((MESSAGES_DIR / "config.xml").read_text(encoding="utf-8"))
    assert match is not None
    return match.group(1)


def messages_changelog() -> str:
    """What changed in the app, newest version first (Markdown)."""
    return (MESSAGES_DIR / "CHANGELOG.md").read_text(encoding="utf-8").strip()


def build_messages_app(token: str) -> bytes:
    """Unsigned package; ``token`` is what the app expects with every message."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in _FILES:
            data = (MESSAGES_DIR / name).read_bytes()
            if name.endswith(".js"):
                text = data.decode("utf-8")
                text = text.replace('"__HABREW_TOKEN__"', json.dumps(token))
                data = text.replace('"__HABREW_VERSION__"', json.dumps(messages_version())).encode("utf-8")
            zf.writestr(name, data)
    return out.getvalue()
