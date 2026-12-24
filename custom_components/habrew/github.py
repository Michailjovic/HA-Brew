"""Small GitHub Releases client with ETag caching."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import aiohttp

_LOGGER = logging.getLogger(__name__)

API = "https://api.github.com"


class GitHubError(Exception):
    """GitHub request failed."""


class NoMatchingAsset(GitHubError):
    """The release exists but no asset matches the configured pattern."""


@dataclass(frozen=True)
class ReleaseAsset:
    """A release asset selected by the configured pattern."""

    repo: str
    tag: str
    name: str
    url: str
    size: int
    release_url: str
    release_notes: str
    prerelease: bool
    sha256: str = ""
    published: str = ""


class GitHubClient:
    """Fetches the newest release asset matching a regex."""

    def __init__(self, session: aiohttp.ClientSession, user_agent: str, token: str | None = None) -> None:
        self._session = session
        self._headers = {"Accept": "application/vnd.github+json", "User-Agent": user_agent}
        if token:
            self._headers["Authorization"] = f"Bearer {token}"
        self._etag_cache: dict[str, tuple[str, Any]] = {}

    async def _get_json(self, url: str) -> Any:
        headers = dict(self._headers)
        cached = self._etag_cache.get(url)
        if cached:
            headers["If-None-Match"] = cached[0]
        try:
            async with self._session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                if resp.status == 304 and cached:
                    return cached[1]
                if resp.status == 404:
                    raise GitHubError(f"Repository or release not found: {url}")
                if resp.status in (403, 429) and resp.headers.get("X-RateLimit-Remaining") == "0":
                    raise GitHubError("GitHub API rate limit exceeded")
                if resp.status >= 400:
                    raise GitHubError(f"GitHub returned HTTP {resp.status} for {url}")
                data = await resp.json()
                if etag := resp.headers.get("ETag"):
                    self._etag_cache[url] = (etag, data)
                return data
        except (aiohttp.ClientError, TimeoutError) as err:
            raise GitHubError(f"Cannot reach GitHub: {str(err) or 'timeout'}") from err

    @staticmethod
    def _asset(repo: str, release: dict[str, Any], rx: re.Pattern[str]) -> ReleaseAsset | None:
        for asset in release.get("assets", []):
            if rx.search(asset["name"]):
                digest = asset.get("digest") or ""
                return ReleaseAsset(
                    repo=repo,
                    tag=release.get("tag_name", ""),
                    name=asset["name"],
                    url=asset["browser_download_url"],
                    size=asset.get("size", 0),
                    release_url=release.get("html_url", ""),
                    release_notes=release.get("body") or "",
                    prerelease=bool(release.get("prerelease")),
                    sha256=digest.removeprefix("sha256:").lower() if digest.startswith("sha256:") else "",
                    published=release.get("published_at") or "",
                )
        return None

    async def assets(self, repo: str, pattern: str, include_prereleases: bool = False) -> list[ReleaseAsset]:
        """Matching assets of the last releases, newest first."""
        rx = re.compile(pattern)
        releases = await self._get_json(f"{API}/repos/{repo}/releases?per_page=30")
        if not isinstance(releases, list) or not releases:
            raise GitHubError(f"{repo} has no releases")
        if not include_prereleases and all(r.get("draft") or r.get("prerelease") for r in releases):
            # a project with many pre-releases: the stable one is further back
            releases = [await self._get_json(f"{API}/repos/{repo}/releases/latest")]
        return [
            asset
            for release in releases
            if not release.get("draft") and (include_prereleases or not release.get("prerelease"))
            if (asset := self._asset(repo, release, rx))
        ]

    async def latest_asset(self, repo: str, pattern: str, include_prereleases: bool = False) -> ReleaseAsset:
        """Return the newest release (optionally including pre-releases) with a matching asset."""
        assets = await self.assets(repo, pattern, include_prereleases)
        if not assets:
            raise NoMatchingAsset(f"No release asset in {repo} matches /{pattern}/")
        return assets[0]

    async def asset_by_tag(self, repo: str, pattern: str, tag: str) -> ReleaseAsset:
        """The matching asset of one particular release."""
        release = await self._get_json(f"{API}/repos/{repo}/releases/tags/{quote(tag, safe='')}")
        asset = self._asset(repo, release, re.compile(pattern))
        if asset is None:
            raise NoMatchingAsset(f"Release {tag} of {repo} has no asset matching /{pattern}/")
        return asset

    async def download(self, url: str, max_size: int = 200 * 1024 * 1024) -> bytes:
        headers = {"User-Agent": self._headers["User-Agent"], "Accept": "application/octet-stream"}
        try:
            async with self._session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=300)) as resp:
                if resp.status >= 400:
                    raise GitHubError(f"Download failed with HTTP {resp.status}")
                data = bytearray()
                async for chunk in resp.content.iter_chunked(256 * 1024):
                    data.extend(chunk)
                    if len(data) > max_size:
                        raise GitHubError("Asset is unexpectedly large")
                return bytes(data)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise GitHubError(f"Download failed: {str(err) or 'timeout'}") from err
