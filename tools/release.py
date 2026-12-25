"""Release the version the code says it is (used by .github/workflows/release.yml).

    python tools/release.py check      is this version ready to be released?
    python tools/release.py notes      print the release text (section of CHANGELOG.md)
    python tools/release.py publish    create the tag and the GitHub release (needs gh and GH_TOKEN)

Standard library only. A version with a, b or rc (0.10.0b1) becomes a pre-release.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION_RX = re.compile(r"(\d+)\.(\d+)\.(\d+)(?:(a|b|rc)(\d+))?")


class ReleaseError(Exception):
    """The version cannot be released."""


def version_key(version: str) -> tuple[int, ...]:
    """Sortable: 0.10.0b1 < 0.10.0rc1 < 0.10.0."""
    match = VERSION_RX.fullmatch(version)
    if not match:
        raise ReleaseError(f"{version} is not a version like 1.2.3 or 1.2.3b1")
    major, minor, patch, stage, number = match.groups()
    return (int(major), int(minor), int(patch), ["a", "b", "rc", None].index(stage), int(number or 0))


def is_prerelease(version: str) -> bool:
    return version_key(version)[3] < 3


def code_version(root: Path = ROOT) -> str:
    """Version from manifest.json; const.py has to say the same."""
    component = root / "custom_components" / "habrew"
    manifest = json.loads((component / "manifest.json").read_text(encoding="utf-8"))["version"]
    const = re.search(
        r'^VERSION: Final = "([^"]+)"', (component / "const.py").read_text(encoding="utf-8"), re.MULTILINE
    )
    if const is None or const.group(1) != manifest:
        raise ReleaseError(f"manifest.json says {manifest}, const.py {const.group(1) if const else 'nothing'}")
    return manifest


def release_notes(version: str, changelog: str) -> str:
    """The newest section of the changelog, which has to belong to this version."""
    sections = re.split(r"^(?=## \[)", changelog, flags=re.MULTILINE)[1:]
    if not sections or not re.match(
        rf"## \[{re.escape(version)}\] - \d{{4}}-\d\d-\d\d\s*$", sections[0].split("\n")[0]
    ):
        raise ReleaseError(f"CHANGELOG.md has to start with '## [{version}] - YYYY-MM-DD'")
    if not sections[0].partition("\n")[2].strip():
        raise ReleaseError(f"CHANGELOG.md says nothing about {version}")
    return sections[0].strip() + "\n"


def check_newer(version: str, tags: list[str]) -> None:
    """A version is released once, and never after a higher one."""
    if f"v{version}" in tags:
        raise ReleaseError(f"v{version} is already released; raise the version in manifest.json and const.py")
    released = [t[1:] for t in tags if t.startswith("v") and VERSION_RX.fullmatch(t[1:])]
    if released and version_key(version) < version_key(newest := max(released, key=version_key)):
        raise ReleaseError(f"{version} is older than the released {newest}")


def _run(*args: str) -> str:
    return subprocess.run(args, cwd=ROOT, check=True, stdout=subprocess.PIPE, text=True).stdout


def check() -> tuple[str, str]:
    version = code_version()
    notes = release_notes(version, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    refs = _run("git", "ls-remote", "--tags", "--refs", "origin").split()
    check_newer(version, [ref.removeprefix("refs/tags/") for ref in refs if ref.startswith("refs/tags/")])
    return version, notes


def publish() -> None:
    version, notes = check()
    tag, commit = f"v{version}", _run("git", "rev-parse", "HEAD").strip()
    with tempfile.TemporaryDirectory() as tmp:
        text = Path(tmp) / "notes.md"
        text.write_text(notes, encoding="utf-8")
        kind = "--prerelease" if is_prerelease(version) else "--latest"
        _run("gh", "release", "create", tag, "--target", commit, "--title", tag, "--notes-file", str(text), kind)
    # read it back: HACS installs what the tag points to
    for _ in range(5):
        tagged = _run("git", "ls-remote", "origin", f"refs/tags/{tag}").split()
        if tagged:
            break
        time.sleep(2)
    if not tagged or tagged[0] != commit:
        raise ReleaseError(f"{tag} was created, but does not point to {commit}")
    print(f"Released {tag}{' (pre-release)' if is_prerelease(version) else ''}")


def main(args: list[str]) -> int:
    try:
        if args == ["check"]:
            version, _ = check()
            print(f"{version} is ready{' (pre-release)' if is_prerelease(version) else ''}")
        elif args == ["notes"]:
            print(release_notes(code_version(), (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")), end="")
        elif args == ["publish"]:
            publish()
        else:
            print(__doc__)
            return 2
    except ReleaseError as err:
        print(f"::error::{err}" if os.environ.get("GITHUB_ACTIONS") else f"Error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
