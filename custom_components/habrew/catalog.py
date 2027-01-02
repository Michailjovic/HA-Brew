"""App catalogs: the Apps2Samsung signed snapshot (Tizen) and the webOS Homebrew repository (LG).

Tizen: https://github.com/Apps2Samsung/tizen-community-packages/blob/main/docs/catalog.md
webOS: https://repo.webosbrew.org/api/apps.json
Both list every installable file with download URL and SHA-256, so the catalogs need no GitHub
API calls. Please credit the catalog when showing it to users.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import unquote, urljoin, urlsplit

import aiohttp

_LOGGER = logging.getLogger(__name__)

CATALOG_URL = "https://apps2samsung.com/catalog/resolved.json"
WEBOSBREW_URL = "https://repo.webosbrew.org/api/apps.json"
WEBOSBREW_PROVIDER = "webosbrew"
# Apps the webOS Homebrew repository does not have; always part of the LG catalog.
WEBOS_REPOSITORIES = (
    "https://raw.githubusercontent.com/NicholasBly/youtube-webos/main/repo-webos22.json",
    "https://raw.githubusercontent.com/foxi69/youtube-webos/main/repo.json",
)
CATALOG_TTL = 30 * 60
COMMUNITY_PROVIDER = "tizen-community"
DATES_AT_ONCE = 8

# Friendly names for snapshot providers that do not carry their own catalog metadata.
PROVIDER_NAMES = {
    "jellyfin-tizen-builds": "Jellyfin",
    "jellyfin-legacy": "Jellyfin (legacy)",
    "jellyfin-avplay": "Jellyfin AVPlay",
    "jellyfin-avplay-smarthub": "Jellyfin AVPlay SmartHub",
    "moonfin": "Moonfin",
    "litefin": "Litefin",
    "tizentube": "TizenTube",
}

# Category ids of repo.webosbrew.org
WEBOS_CATEGORIES = {
    "streaming": "Streaming",
    "homemedia": "Home media",
    "multimedia": "Multimedia",
    "game": "Games",
    "launcher": "Launchers",
    "screensaver": "Screensavers",
    "amblight": "Ambient light",
    "utility": "Utilities",
    "system": "System",
    "internet": "Internet",
    "other": "Other",
}


class CatalogError(Exception):
    """Catalog could not be loaded."""


def asset_stem(name: str) -> str:
    """File name with version numbers removed, stable across releases."""
    return re.sub(r"\d+(?:[._-]\d+)*", "#", name).lower()


def variant_stem(name: str, *versions: str) -> str:
    """Like asset_stem, but keeps numbers that are not the app's own version ("tizen-5.0", "10.11.z")."""
    out = name.lower()
    for version in versions:
        if len(version) >= 3:
            out = out.replace(version.lower(), "#")
    return out


@dataclass
class CatalogEntry:
    """One installable package."""

    key: str
    provider: str
    file: str
    name: str
    description: str = ""
    category: str = "other"
    group: str | None = None
    variant: str = ""
    version: str = ""
    package_id: str = ""
    app_id: str = ""
    required_version: str = ""
    url: str = ""
    sha256: str = ""
    size: int = 0
    icon: str = ""
    repo: str = ""
    adult: bool = False
    flags: list[str] = field(default_factory=list)
    cert_level: str = ""
    preview_image: str = ""
    screenshots: list[str] = field(default_factory=list)
    added: str = ""  # ISO date the app came to the catalog
    updated: str = ""  # ISO date of this version
    downloads: int = 0
    tv_version: str = ""  # what the TV reports, when that is not ``version`` (Jellyfin builds: always 0.1.0)
    user_settings: dict[str, Any] | None = None  # values to fill in before installing
    repo_label: str = ""  # additional repository the entry comes from

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Catalog:
    """Parsed snapshot."""

    entries: dict[str, CatalogEntry]
    categories: dict[str, str]
    category_colors: dict[str, str]
    generated_at: str = ""
    aliases: dict[str, list[str]] = field(default_factory=dict)  # keys used up to 0.6.x -> current keys

    def resolve(self, key: str, *known: str, asset_name: str = "", package_id: str = "") -> CatalogEntry | None:
        """Entry of a managed app. ``known`` keys, file name and package id come from its last release.

        Up to 0.6.x several variants could share one key; the last release tells which one is meant.
        """
        for candidate in (*known, key):
            if candidate in self.entries:
                return self.entries[candidate]
        candidates = [self.entries[k] for k in self.aliases.get(key, [])]
        for match in (
            lambda e: asset_name and e.file == asset_name,
            lambda e: package_id and e.package_id == package_id,
        ):
            if found := [e for e in candidates if match(e)]:
                return found[-1]
        if candidates:
            return candidates[-1]
        provider, _, name = key.partition(":")  # the other variants are gone: the key is short again
        return self.entries.get(f"{provider}:{asset_stem(name)}")

    def by_package(self, package_id: str) -> list[CatalogEntry]:
        return [e for e in self.entries.values() if package_id and e.package_id == package_id]


def _digest(asset: dict[str, Any]) -> str:
    digest = asset.get("digest") or ""
    return digest.split(":", 1)[1] if digest.startswith("sha256:") else ""


def _with_unique_keys(found: list[CatalogEntry]) -> tuple[dict[str, CatalogEntry], dict[str, list[str]]]:
    """Give every file its own key; files that only differ in a number keep that number in the key."""
    stems: dict[str, list[CatalogEntry]] = {}
    for entry in found:
        stems.setdefault(f"{entry.provider}:{asset_stem(entry.file)}", []).append(entry)
    entries: dict[str, CatalogEntry] = {}
    aliases: dict[str, list[str]] = {}
    for stem, group in stems.items():
        for entry in group:
            if len(group) == 1:
                entry.key = stem
            else:
                name = variant_stem(entry.file, entry.version, entry.tv_version)
                entry.key = f"{entry.provider}:{name}"
                if entry.key in entries or entry.key == stem:
                    entry.key = f"{entry.provider}:{entry.file.lower()}"
                aliases.setdefault(stem, []).append(entry.key)
            entries[entry.key] = entry
    return entries, aliases


def parse_snapshot(data: dict[str, Any]) -> Catalog:
    """Turn resolved.json into catalog entries (web apps only; .tpk is not supported yet)."""
    found: list[CatalogEntry] = []
    categories: dict[str, str] = {}
    colors: dict[str, str] = {}
    for provider in data.get("providers", []):
        pid = provider.get("id", "")
        releases = provider.get("releases") or []
        if not pid or not releases:
            continue
        assets = {a["name"]: a for a in releases[0].get("assets", []) if a.get("name")}
        catalog = provider.get("catalog")
        if isinstance(catalog, dict):
            categories.update(catalog.get("categories") or {})
            colors.update(catalog.get("category_colors") or {})
            for app in catalog.get("apps", []):
                file = app.get("file", "")
                asset = assets.get(file)
                if not file.endswith(".wgt") or asset is None:
                    continue
                preview = app.get("preview_image") or ""
                found.append(
                    CatalogEntry(
                        key="",
                        provider=pid,
                        file=file,
                        name=app.get("name", file),
                        description=app.get("description", ""),
                        category=app.get("category", "other"),
                        group=app.get("group"),
                        variant=app.get("variant", ""),
                        version=app.get("version") or asset.get("package_version", ""),
                        package_id=app.get("package_id") or asset.get("package_id", ""),
                        app_id=app.get("app_id") or asset.get("app_id", ""),
                        required_version=str(app.get("required_version") or asset.get("required_version") or ""),
                        url=asset.get("browser_download_url", ""),
                        sha256=_digest(asset),
                        size=asset.get("size", 0),
                        icon=asset.get("icon", ""),
                        repo=app.get("repo", ""),
                        adult=app.get("adult") is True,
                        flags=list(app.get("flags") or []),
                        cert_level=app.get("cert_level", ""),
                        preview_image=preview,
                        screenshots=[preview] if preview.startswith("https://") else [],
                        added=str(app.get("added") or ""),
                        user_settings=app.get("user_settings") or None,
                    )
                )
        else:
            name = PROVIDER_NAMES.get(pid, pid.replace("-", " ").title())
            repo = ""
            if m := re.match(r"https://(?:api\.)?github\.com/(?:repos/)?([^/]+/[^/]+)", releases[0].get("url", "")):
                repo = m.group(1)
            for file, asset in assets.items():
                if not file.endswith(".wgt"):
                    continue
                version = asset.get("package_version", "")
                web_version = str(asset.get("web_version") or "")
                found.append(
                    CatalogEntry(
                        key="",
                        provider=pid,
                        file=file,
                        name=name,
                        category="media" if "fin" in pid else ("streaming" if pid == "tizentube" else "other"),
                        group=name,
                        variant=file.rsplit(".", 1)[0],
                        # Jellyfin builds all call themselves 0.1.0; the web client inside has the real version
                        version=web_version or version,
                        tv_version=version if web_version and web_version != version else "",
                        package_id=asset.get("package_id", ""),
                        app_id=asset.get("app_id", ""),
                        required_version=str(asset.get("required_version") or ""),
                        url=asset.get("browser_download_url", ""),
                        sha256=_digest(asset),
                        size=asset.get("size", 0),
                        icon=asset.get("icon", ""),
                        repo=repo,
                        updated=str(releases[0].get("published_at") or "")[:10],
                    )
                )
    categories.setdefault("other", "Other")
    entries, aliases = _with_unique_keys(found)
    return Catalog(
        entries=entries,
        categories=categories,
        category_colors=colors,
        generated_at=data.get("generatedAt", ""),
        aliases=aliases,
    )


def _min_release(requirement: Any) -> str:
    """ ">=5.0" → "5.0"; other expressions are not evaluated."""
    match = re.fullmatch(r"\s*>=\s*(\d+(?:\.\d+)*)\s*", str(requirement or ""))
    return match.group(1) if match else ""


def parse_webosbrew(data: dict[str, Any], base_url: str = WEBOSBREW_URL) -> Catalog:
    """Turn a webOS Homebrew repository listing (single page) into catalog entries."""
    extra = base_url != WEBOSBREW_URL
    provider = extra_provider(base_url) if extra else WEBOSBREW_PROVIDER
    entries: dict[str, CatalogEntry] = {}
    used: set[str] = set()
    for package in data.get("packages", []):
        manifest = package.get("manifest") or {}
        app_id = package.get("id") or manifest.get("id") or ""
        url = manifest.get("ipkUrl") or ""
        if url:
            url = urljoin(package.get("manifestUrl") or base_url, url)
        if not app_id or not url.startswith("https://"):
            continue
        repo = ""
        if m := re.match(r"https://github\.com/([^/]+/[^/#?]+)", manifest.get("sourceUrl") or ""):
            repo = m.group(1).removesuffix(".git")
        flags = []
        if manifest.get("rootRequired") is True:
            flags.append("root")
        if package.get("pool") == "non-free":
            flags.append("closed-source")
        category = package.get("category") or "other"
        used.add(category)
        shots = [s.get("url", "") for s in package.get("screenshots") or [] if isinstance(s, dict)]
        key = f"{provider}:{app_id}"
        file = unquote(url.rsplit("/", 1)[-1])
        required = _min_release((package.get("requirements") or {}).get("webosRelease"))
        if not required and "webos22+" in file.lower():
            required = "7.0"  # what TVs sold as webOS 22 call themselves
        entries[key] = CatalogEntry(
            key=key,
            provider=provider,
            file=file,
            name=package.get("title") or manifest.get("title") or app_id,
            description=package.get("shortDescription") or manifest.get("appDescription") or "",
            category=category,
            version=str(manifest.get("version") or ""),
            package_id=app_id,
            app_id=app_id,
            required_version=required,
            url=url,
            sha256=((manifest.get("ipkHash") or {}).get("sha256") or "").lower(),
            size=manifest.get("ipkSize") or 0,
            icon=package.get("iconUri") or "",
            repo=repo,
            flags=flags,
            screenshots=[u for u in shots if u.startswith("https://")][:4],
            downloads=int((package.get("stats") or {}).get("downloads") or 0),
            repo_label=(urlsplit(base_url).path.strip("/").split("/")[0] or urlsplit(base_url).netloc) if extra else "",
        )
    categories = {k: v for k, v in WEBOS_CATEGORIES.items() if k in used}
    categories.update({k: k.replace("-", " ").capitalize() for k in sorted(used - set(categories))})
    return Catalog(entries=entries, categories=categories, category_colors={})


def extra_provider(url: str) -> str:
    return f"repo-{hashlib.sha256(url.encode()).hexdigest()[:8]}"


class CatalogClient:
    """Fetches and caches one catalog (shared by all TVs of a platform), plus additional repositories."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        user_agent: str,
        url: str = CATALOG_URL,
        parser: Callable[[dict[str, Any]], Catalog] = parse_snapshot,
    ) -> None:
        self._session = session
        self._user_agent = user_agent
        self._url = url
        self._parser = parser
        self._catalog: Catalog | None = None
        self._fetched = 0.0
        self._etag = ""
        self._lock = asyncio.Lock()
        self.extra: dict[str, CatalogClient] = {}
        self._dates: dict[str, str] = {}  # package URL -> ISO date it was published
        self._dates_lock = asyncio.Lock()

    def set_extra(self, urls: Iterable[str]) -> None:
        """Additional repositories in the format of repo.webosbrew.org (LG)."""
        self.extra = {
            url: self.extra.get(url)
            or CatalogClient(self._session, self._user_agent, url, lambda data, u=url: parse_webosbrew(data, u))
            for url in dict.fromkeys(urls)
        }

    @property
    def cached(self) -> Catalog | None:
        return self._merged() if self._catalog else None

    @property
    def stale(self) -> bool:
        clients = (self, *self.extra.values())
        return any(c._catalog is None or time.monotonic() - c._fetched >= CATALOG_TTL for c in clients)

    def _merged(self) -> Catalog:
        assert self._catalog is not None
        extras = [c._catalog for c in self.extra.values() if c._catalog]
        if not extras:
            return self._catalog
        merged = Catalog(
            entries=dict(self._catalog.entries),
            categories=dict(self._catalog.categories),
            category_colors=self._catalog.category_colors,
            generated_at=self._catalog.generated_at,
            aliases=self._catalog.aliases,
        )
        for extra in extras:
            merged.entries.update(extra.entries)
            merged.categories = {**extra.categories, **merged.categories}
        return merged

    async def get(self, force: bool = False) -> Catalog:
        """The catalog; a failed refresh falls back to the last copy."""
        await asyncio.gather(*(self._get_extra(url, client, force) for url, client in self.extra.items()))
        async with self._lock:
            if self._catalog is None or force or time.monotonic() - self._fetched >= CATALOG_TTL:
                try:
                    await self._fetch()
                except CatalogError as err:
                    if self._catalog is None:
                        raise
                    _LOGGER.warning("Catalog refresh failed, using the last copy: %s", err)
        return self._merged()

    @staticmethod
    async def _get_extra(url: str, client: CatalogClient, force: bool) -> None:
        try:
            await client.get(force)
        except CatalogError as err:
            # nobody asked for the built-in ones, so nobody is bothered when they are gone
            level = logging.DEBUG if url in WEBOS_REPOSITORIES else logging.WARNING
            _LOGGER.log(level, "Repository %s: %s", url, err)

    async def async_dates(self, catalog: Catalog) -> None:
        """Find out when the packages were published, for a catalog that does not say so.

        The server with the package knows it, and unlike the GitHub API it has no hourly limit. A package
        never changes under the same address, so every one is asked about once.
        """
        slots = asyncio.Semaphore(DATES_AT_ONCE)

        async def ask(url: str) -> None:
            async with slots:
                try:
                    async with self._session.head(
                        url,
                        headers={"User-Agent": self._user_agent},
                        allow_redirects=True,
                        timeout=aiohttp.ClientTimeout(total=15),
                    ) as resp:
                        modified = resp.headers.get("Last-Modified", "") if resp.status < 400 else ""
                    self._dates[url] = parsedate_to_datetime(modified).date().isoformat() if modified else ""
                except (aiohttp.ClientError, TimeoutError) as err:
                    _LOGGER.debug("No date of %s: %s", url, str(err) or "timeout")  # asked again next time
                except ValueError:
                    self._dates[url] = ""

        async with self._dates_lock:
            missing = {e.url for e in catalog.entries.values() if e.url and not e.updated} - self._dates.keys()
            await asyncio.gather(*(ask(url) for url in missing))

    def updated(self, entry: CatalogEntry) -> str:
        return entry.updated or self._dates.get(entry.url, "")

    async def _fetch(self) -> None:
        headers = {"User-Agent": self._user_agent, "Accept": "application/json"}
        if self._etag and self._catalog:
            headers["If-None-Match"] = self._etag
        try:
            async with self._session.get(self._url, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                if resp.status == 304 and self._catalog:
                    self._fetched = time.monotonic()
                    return
                if resp.status >= 400:
                    raise CatalogError(f"Catalog returned HTTP {resp.status}")
                data = await resp.json(content_type=None)
                etag = resp.headers.get("ETag", "")
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CatalogError(f"Cannot load catalog: {str(err) or 'timeout'}") from err
        try:
            catalog = self._parser(data)
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise CatalogError(f"The catalog has an unexpected format: {err!r}") from err
        self._catalog, self._etag, self._fetched = catalog, etag, time.monotonic()
