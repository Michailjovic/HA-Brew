"""Per-user values (server address, API key …) written into a package before it is signed.

The rules come from the catalog and are described in "User settings" of
https://github.com/Apps2Samsung/tizen-community-packages/blob/main/packages/README.md
"""

from __future__ import annotations

import io
import re
import zipfile
from collections.abc import Mapping
from typing import Any


class UserSettingsError(ValueError):
    """A value is missing or invalid, or the package does not contain the text to replace."""

    def __init__(self, message: str, key: str = "") -> None:
        super().__init__(message)
        self.key = key


def setting_fields(spec: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    return [f for f in (spec or {}).get("fields") or [] if f.get("key")]


def missing_settings(spec: Mapping[str, Any] | None, values: Mapping[str, str] | None) -> list[str]:
    """Keys of required fields without a value."""
    values = values or {}
    return [f["key"] for f in setting_fields(spec) if f.get("required", True) and not str(values.get(f["key"]) or "")]


def validate_settings(spec: Mapping[str, Any] | None, values: Mapping[str, Any]) -> dict[str, str]:
    """Check values typed by the user and return the ones to store (unknown keys are dropped)."""
    out: dict[str, str] = {}
    for f in setting_fields(spec):
        key = f["key"]
        value = str(values.get(key) or "").strip()
        label = f.get("label") or key
        if not value:
            if f.get("required", True):
                raise UserSettingsError(f"{label}: required", key)
            continue
        if any(ord(c) < 32 for c in value):
            raise UserSettingsError(f"{label}: invalid characters", key)
        if f.get("type") == "number":
            if not re.fullmatch(r"-?\d+", value):
                raise UserSettingsError(f"{label}: not a number", key)
            number = int(value)
            low, high = f.get("min"), f.get("max")
            if (low is not None and number < low) or (high is not None and number > high):
                raise UserSettingsError(f"{label}: allowed range is {low}-{high}", key)
            if number in (f.get("disallow") or []):
                raise UserSettingsError(f"{label}: {number} is not allowed", key)
        elif pattern := f.get("pattern"):
            try:
                valid = re.search(pattern, value) is not None
            except re.error:  # a JavaScript-only expression: leave the check to the app
                valid = True
            if not valid:
                raise UserSettingsError(f"{label}: invalid format", key)
        out[key] = value
    return out


def _escaped(value: str, is_number: bool) -> str:
    if is_number:
        return value
    return re.sub(r"([\\\"'`])", r"\\\1", value)


def apply_settings(wgt: bytes, spec: Mapping[str, Any] | None, values: Mapping[str, str] | None) -> bytes:
    """Return the package with the values written into its files."""
    fields = setting_fields(spec)
    if not fields:
        return wgt
    values = values or {}
    if missing := missing_settings(spec, values):
        raise UserSettingsError(f"Missing settings: {', '.join(missing)}", missing[0])
    changes: dict[str, list[tuple[str, str]]] = {}
    for f in fields:
        value = _escaped(str(values.get(f["key"]) or f.get("default") or ""), f.get("type") == "number")
        targets = f.get("targets") or [
            {"file": (spec or {}).get("file"), "find": f.get("find"), "replace": f.get("replace")}
        ]
        for target in targets:
            if not target.get("file") or not target.get("find"):
                raise UserSettingsError(f"The catalog does not say where to write {f['key']}", f["key"])
            changes.setdefault(target["file"], []).append(
                (target["find"], str(target.get("replace") or "").replace("{value}", value))
            )

    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(wgt)) as src,
        zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as dst,
    ):
        names = set(src.namelist())
        for name in changes:
            if name not in names:
                raise UserSettingsError(f"The package has no file {name}")
        for info in src.infolist():
            data = src.read(info)
            if info.filename in changes:
                text = data.decode("utf-8")
                for find, replace in changes[info.filename]:
                    if find not in text:
                        raise UserSettingsError(f"{info.filename} no longer contains the text to replace")
                    text = text.replace(find, replace)
                data = text.encode("utf-8")
            dst.writestr(info, data, compress_type=info.compress_type)
    return out.getvalue()
