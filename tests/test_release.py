"""tools/release.py: what may be released, and with which text."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("release", ROOT / "tools" / "release.py")
release = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release)

CHANGELOG = "# Changelog\n\n## [0.10.0b1] - 2026-12-25\n\n### Added\n- New\n\n## [0.9.1] - 2026-12-24\n\n- Old\n"


def test_this_version_can_be_released() -> None:
    """manifest.json, const.py and CHANGELOG.md belong together."""
    version = release.code_version()
    assert release.release_notes(version, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))


def test_notes() -> None:
    assert release.release_notes("0.10.0b1", CHANGELOG) == "## [0.10.0b1] - 2026-12-25\n\n### Added\n- New\n"
    for version, text in (
        ("0.10.0", CHANGELOG),  # not described yet
        ("0.9.1", CHANGELOG),  # not the newest
        ("0.10.0b1", "## [0.10.0b1] - 2026-12-25\n\n## [0.9.1] - 2026-12-24\n- Old\n"),  # empty
        ("0.10.0b1", "## [0.10.0b1]\n- No date\n"),
        ("0.10.0b1", ""),
    ):
        with pytest.raises(release.ReleaseError):
            release.release_notes(version, text)


def test_order_and_prereleases() -> None:
    order = ["0.9.1", "0.10.0a1", "0.10.0b1", "0.10.0b10", "0.10.0rc1", "0.10.0", "0.10.1", "1.0.0"]
    assert sorted(set(order), key=release.version_key) == order
    assert [release.is_prerelease(v) for v in ("0.10.0b1", "0.10.0rc2", "0.10.0")] == [True, True, False]
    for bad in ("0.10", "v0.10.0", "0.10.0-beta.1", "0.10.0b"):
        with pytest.raises(release.ReleaseError):
            release.version_key(bad)


def test_released_once_and_in_order() -> None:
    tags = ["v0.9.1", "v0.10.0b1", "nightly"]
    release.check_newer("0.10.0b2", tags)
    release.check_newer("0.10.0", tags)
    release.check_newer("0.1.0", [])
    with pytest.raises(release.ReleaseError, match="already"):
        release.check_newer("0.10.0b1", tags)
    with pytest.raises(release.ReleaseError, match="older"):
        release.check_newer("0.9.2", tags)
