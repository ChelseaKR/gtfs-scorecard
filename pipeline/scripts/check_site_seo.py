#!/usr/bin/env python3
"""Run deterministic, network-free structural SEO checks on a rendered site."""

from __future__ import annotations

import argparse
import ipaddress
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from typing import Any, cast
from urllib.parse import unquote, urljoin, urlsplit
from xml.etree.ElementTree import Element, ParseError

from defusedxml import ElementTree as DefusedET
from defusedxml.common import DefusedXmlException

_CONFIG_KEYS = {
    "schema_version",
    "site_origin",
    "sitemap_path",
    "robots_path",
    "retained_redirects_path",
    "fragment_exempt_prefixes",
    "noindex_path_patterns",
    "conditional_noindex_path_patterns",
    "lastmod_required_path_patterns",
    "lastmod_shown_path_patterns",
    "sitemap_optional_path_patterns",
    "canonical_aliases",
    "hreflang_groups",
    "required_json_ld_types",
    "redirect_aliases",
    "title_length",
    "description_length",
    "measurement_script",
    "measurement_host",
    "measurement_ga4_host",
    "measurement_ga4_id",
}
_IGNORED_SCHEMES = {"blob", "data", "javascript", "mailto", "sms", "tel"}
_HEADING_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6")
# Elements that cannot contain a heading, so they never open a subtree here.
_VOID_ELEMENTS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
_OG_FIELDS = ("og:title", "og:description", "og:type", "og:url", "og:image")
_JSON_LD_DATE_KEYS = {
    "dateCreated",
    "dateDeleted",
    "dateModified",
    "datePosted",
    "datePublished",
    "endDate",
    "expires",
    "startDate",
    "uploadDate",
    "validFrom",
    "validThrough",
}
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$")
_REFRESH_RE = re.compile(r"^\s*0(?:\.0+)?\s*;\s*url\s*=\s*(.+?)\s*$", re.IGNORECASE)
# Mirrors scorecard_pipeline.agencies.ID_PATTERN at the public route boundary.
# A retained redirect names a scorecard, or one of the pages a scorecard links
# beside itself (its call-prep brief, board one-pager or clearance log), so
# a moved scorecard's companion URLs redirect instead of answering 404.
_AGENCY_PATH_RE = re.compile(r"^/agency/[a-z0-9][a-z0-9_-]*/(?:(?:brief|board|fixes)/)?$")
_SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"
# ADR 0074: the selected finding rides in the fragment as page state,
# ``#finding=<code>`` with an optional ``&agency=<id>`` and ``&at=<element id>``.
# The page script reads it; no element carries it as an id.
_FINDING_STATE_FRAGMENT_RE = re.compile(r"finding=[A-Za-z0-9_-]+(?:&(?:agency|at)=[A-Za-z0-9_-]+)*")
_FINDING_HANDOFF_ID = "finding-handoff"
# The site-measurement contract (docs/decisions/0055-cookieless-site-measurement
# .md): the one declared first-party script is the whole of what the site
# collects about a visit, so every page must load it exactly once, a redirect
# stub must not load it at all, and nothing else on the site may name a
# telemetry host. The hosts below serve vendor analytics loaders; the PostHog
# SDK loader is listed by its asset hosts because it is the thing that would
# bring autocapture and session recording with it. The declared measurement
# host is deliberately not on this list: the rule for it is that only the
# declared script may name it, and that the declared script names nothing else.
# Google Analytics 4 (docs/decisions/0056-google-analytics-4.md) follows the
# same rule: its loader host is declared as measurement_ga4_host, the declared
# script may name it, and nothing else on the site may name any Google
# Analytics host, so GA4 can reach a page only through the declared script.
_FORBIDDEN_TELEMETRY_HOST_SUFFIXES = (
    "google-analytics.com",
    "analytics.google.com",
    "googletagmanager.com",
    "us-assets.i.posthog.com",
    "eu-assets.i.posthog.com",
    "app.posthog.com",
)
_FORBIDDEN_TELEMETRY_MARKERS = _FORBIDDEN_TELEMETRY_HOST_SUFFIXES
_HTTPS_HOST_RE = re.compile(r"https://([a-z0-9.-]+)", re.IGNORECASE)


class ConfigError(ValueError):
    """Raised when the SEO configuration is not the strict schema-v1 shape."""


@dataclass(frozen=True)
class Config:
    """Validated site-specific expectations."""

    site_origin: str
    sitemap_path: str
    robots_path: str
    retained_redirects_path: str
    fragment_exempt_prefixes: tuple[str, ...]
    noindex_path_patterns: tuple[str, ...]
    conditional_noindex_path_patterns: tuple[str, ...]
    canonical_aliases: dict[str, str]
    hreflang_groups: tuple[dict[str, str], ...]
    required_json_ld_types: dict[str, tuple[str, ...]]
    redirect_aliases: dict[str, str]
    title_length: tuple[int, int]
    description_length: tuple[int, int]
    measurement_script: str
    measurement_host: str
    measurement_ga4_host: str
    measurement_ga4_id: str
    # Sitemap <lastmod> rules (see _validate_sitemap_lastmods). Both optional.
    lastmod_required_path_patterns: tuple[str, ...] = ()
    lastmod_shown_path_patterns: tuple[str, ...] = ()
    # Indexable pages the sitemap may leave out (ADR 0080). Optional.
    sitemap_optional_path_patterns: tuple[str, ...] = ()


#: How many findings a failed run names in its log; the report holds them all.
LOGGED_FINDINGS = 25


@dataclass(frozen=True, order=True)
class Finding:
    """One stable report finding."""

    code: str
    path: str
    message: str


@dataclass(frozen=True)
class Reference:
    """A URL-bearing HTML attribute and its source line."""

    value: str
    line: int


@dataclass(frozen=True)
class Hreflang:
    """One HTML alternate-language declaration."""

    language: str
    href: str
    line: int


@dataclass(frozen=True)
class LocalTarget:
    """A same-site URL split into the parts relevant to structural checks."""

    scheme: str
    path: str
    query: str
    fragment: str


@dataclass
class Page:
    """All SEO-relevant facts collected during one HTML parse."""

    relative_path: str
    public_path: str
    language: str = ""
    titles: list[str] = field(default_factory=list)
    descriptions: list[str] = field(default_factory=list)
    canonicals: list[str] = field(default_factory=list)
    headings: list[str] = field(default_factory=list)
    heading_levels: list[tuple[int, int]] = field(default_factory=list)
    robots: list[str] = field(default_factory=list)
    refreshes: list[Reference] = field(default_factory=list)
    links: list[Reference] = field(default_factory=list)
    assets: list[Reference] = field(default_factory=list)
    forms: list[Reference] = field(default_factory=list)
    hreflangs: list[Hreflang] = field(default_factory=list)
    json_ld: list[Reference] = field(default_factory=list)
    inline_scripts: list[Reference] = field(default_factory=list)
    misplaced_seo: list[Reference] = field(default_factory=list)
    og: dict[str, list[str]] = field(default_factory=lambda: defaultdict(list))
    ids: Counter[str] = field(default_factory=Counter)
    fragment_names: set[str] = field(default_factory=set)
    # Elements carrying data-analytics-toggle, the footer opt-out (ADR 0056).
    opt_out_controls: int = 0


class PageParser(HTMLParser):
    """Collect a page's structural facts without reparsing its HTML."""

    def __init__(self, relative_path: str, public_path: str) -> None:
        super().__init__(convert_charrefs=True)
        self.page = Page(relative_path=relative_path, public_path=public_path)
        self._title_parts: list[str] | None = None
        self._heading_parts: list[str] | None = None
        self._json_ld_parts: list[str] | None = None
        self._json_ld_line = 0
        self._inline_script_parts: list[str] | None = None
        self._inline_script_line = 0
        self._head_depth = 0
        self._head_seen = False
        self._body_seen = False
        self._open: list[str] = []
        self._hidden_at: int | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.casefold()
        values = {key.casefold(): value or "" for key, value in attrs}
        line, _ = self.getpos()
        if tag not in _VOID_ELEMENTS:
            self._open.append(tag)
            if self._hidden_at is None and (
                "hidden" in values or values.get("aria-hidden", "").strip().casefold() == "true"
            ):
                self._hidden_at = len(self._open)
        self._collect_common(tag, values)
        self._start_text_collection(tag, values, line)
        self._collect_element(tag, values, line)

    def _start_text_collection(self, tag: str, values: dict[str, str], line: int) -> None:
        if tag == "head":
            if not self._head_seen and not self._body_seen:
                self._head_seen = True
                self._head_depth = 1
        elif tag == "body":
            # HTML parsers implicitly close <head> when <body> starts, even if
            # the source omitted a literal </head>.
            self._body_seen = True
            self._head_depth = 0
        elif tag == "html" and not self.page.language:
            self.page.language = values.get("lang", "").strip()
        elif tag == "title" and self._head_depth:
            self._title_parts = []
        elif tag in _HEADING_TAGS:
            self._collect_heading(tag, line)
        elif tag == "script" and "src" not in values:
            if values.get("type", "").strip().casefold() == "application/ld+json":
                self._json_ld_parts = []
                self._json_ld_line = line
            else:
                self._inline_script_parts = []
                self._inline_script_line = line

    def _collect_heading(self, tag: str, line: int) -> None:
        """Record one heading's depth, and start collecting an h1's text.

        A heading inside a hidden subtree is not presented and not in the
        accessibility tree, so it is not part of the outline a reader gets.
        axe's heading-order rule draws the same line, and counting it here
        would contradict the axe gate that already runs over this markup."""
        if self._hidden_at is None:
            self.page.heading_levels.append((int(tag[1]), line))
        if tag == "h1":
            self._heading_parts = []

    def _collect_element(self, tag: str, values: dict[str, str], line: int) -> None:
        if tag == "meta":
            if self._head_depth:
                self._collect_meta(values, line)
            elif self._is_seo_meta(values):
                self.page.misplaced_seo.append(Reference("meta", line))
        elif tag == "link":
            self._collect_link(values, line, in_head=bool(self._head_depth))
        elif tag in {"a", "area"} and "href" in values:
            self.page.links.append(Reference(values["href"].strip(), line))
        elif tag == "form":
            self.page.forms.append(Reference(values.get("action", "").strip(), line))
        elif tag == "script":
            if "src" in values:
                self.page.assets.append(Reference(values["src"].strip(), line))
        else:
            self._collect_asset(tag, values, line)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.casefold()
        if tag not in _VOID_ELEMENTS and tag in self._open:
            del self._open[self._open.index(tag) :]
            if self._hidden_at is not None and len(self._open) < self._hidden_at:
                self._hidden_at = None
        if tag == "title" and self._title_parts is not None:
            self.page.titles.append(_normalize_text("".join(self._title_parts)))
            self._title_parts = None
        elif tag == "h1" and self._heading_parts is not None:
            self.page.headings.append(_normalize_text("".join(self._heading_parts)))
            self._heading_parts = None
        elif tag == "script" and self._json_ld_parts is not None:
            self.page.json_ld.append(
                Reference("".join(self._json_ld_parts).strip(), self._json_ld_line)
            )
            self._json_ld_parts = None
        elif tag == "script" and self._inline_script_parts is not None:
            self.page.inline_scripts.append(
                Reference("".join(self._inline_script_parts).strip(), self._inline_script_line)
            )
            self._inline_script_parts = None
        elif tag == "head" and self._head_depth:
            self._head_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._title_parts is not None:
            self._title_parts.append(data)
        if self._heading_parts is not None:
            self._heading_parts.append(data)
        if self._json_ld_parts is not None:
            self._json_ld_parts.append(data)
        if self._inline_script_parts is not None:
            self._inline_script_parts.append(data)

    def _collect_common(self, tag: str, values: dict[str, str]) -> None:
        if "data-analytics-toggle" in values:
            self.page.opt_out_controls += 1
        identifier = values.get("id", "").strip()
        if identifier:
            self.page.ids[identifier] += 1
            self.page.fragment_names.add(identifier)
        name = values.get("name", "").strip()
        if tag == "a" and name:
            self.page.fragment_names.add(name)

    def _collect_meta(self, values: dict[str, str], line: int) -> None:
        name = values.get("name", "").strip().casefold()
        property_name = values.get("property", "").strip().casefold()
        content = values.get("content", "").strip()
        if name == "description":
            self.page.descriptions.append(content)
        elif name == "robots":
            self.page.robots.append(content)
        if property_name.startswith("og:"):
            self.page.og[property_name].append(content)
        if values.get("http-equiv", "").strip().casefold() == "refresh":
            self.page.refreshes.append(Reference(content, line))

    @staticmethod
    def _is_seo_meta(values: dict[str, str]) -> bool:
        name = values.get("name", "").strip().casefold()
        property_name = values.get("property", "").strip().casefold()
        http_equiv = values.get("http-equiv", "").strip().casefold()
        return (
            name in {"description", "robots"}
            or property_name.startswith("og:")
            or http_equiv == "refresh"
        )

    def _collect_link(self, values: dict[str, str], line: int, *, in_head: bool) -> None:
        if "href" not in values:
            return
        href = values["href"].strip()
        rels = set(values.get("rel", "").casefold().split())
        is_canonical = "canonical" in rels
        is_hreflang = "alternate" in rels and bool(values.get("hreflang", "").strip())
        if in_head and is_canonical:
            self.page.canonicals.append(href)
        elif in_head and is_hreflang:
            self.page.hreflangs.append(Hreflang(values["hreflang"].strip(), href, line))
        elif not in_head and (is_canonical or is_hreflang):
            self.page.misplaced_seo.append(Reference("link", line))
        elif not is_canonical and not is_hreflang:
            self.page.assets.append(Reference(href, line))

    def _collect_asset(self, tag: str, values: dict[str, str], line: int) -> None:
        attributes: tuple[str, ...] = ()
        if tag in {"audio", "embed", "iframe", "img", "input", "source", "video"}:
            attributes = ("src",)
        elif tag == "object":
            attributes = ("data",)
        elif tag == "use":
            attributes = ("href", "xlink:href")
        for attribute in attributes:
            if attribute in values:
                self.page.assets.append(Reference(values[attribute].strip(), line))
        if tag == "video" and "poster" in values:
            self.page.assets.append(Reference(values["poster"].strip(), line))
        if tag in {"img", "source"} and "srcset" in values:
            for candidate in _srcset_urls(values["srcset"]):
                self.page.assets.append(Reference(candidate, line))


def _normalize_text(value: str) -> str:
    return " ".join(value.split())


def _srcset_urls(value: str) -> list[str]:
    """Return non-data URL tokens using the HTML srcset candidate algorithm."""
    urls: list[str] = []
    position = 0
    whitespace = " \t\n\f\r"
    while position < len(value):
        while position < len(value) and value[position] in f"{whitespace},":
            position += 1
        if position >= len(value):
            break

        start = position
        while position < len(value) and value[position] not in whitespace:
            position += 1
        url = value[start:position]

        if url.endswith(","):
            url = url.rstrip(",")
        else:
            while position < len(value) and value[position] != ",":
                position += 1
            if position < len(value):
                position += 1

        if url and not url.casefold().startswith("data:"):
            urls.append(url)
    return urls


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ConfigError(f"duplicate JSON object key: {key!r}")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> None:
    raise ConfigError(f"non-standard JSON constant is not allowed: {value}")


def _string_list(config: dict[str, Any], key: str) -> tuple[str, ...]:
    raw = config[key]
    if not isinstance(raw, list) or not raw:
        raise ConfigError(f"{key!r} must be a non-empty array")
    if any(not isinstance(value, str) or not value for value in raw):
        raise ConfigError(f"{key!r} must contain non-empty strings")
    if len(set(raw)) != len(raw):
        raise ConfigError(f"{key!r} must not contain duplicates")
    return tuple(raw)


def _safe_file_path(value: Any, key: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        raise ConfigError(f"{key!r} must be a non-empty POSIX file path")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or any(char in value for char in "*?[]#"):
        raise ConfigError(f"{key!r} must stay inside the site root")
    return value


def _public_path(value: str, key: str, *, allow_fragment: bool, allow_query: bool = False) -> None:
    try:
        parts = urlsplit(value)
    except ValueError as exc:
        raise ConfigError(f"{key!r} contains an invalid site path: {value!r}") from exc
    if (
        not value.startswith("/")
        or value.startswith("//")
        or parts.scheme
        or parts.netloc
        or (parts.query and not allow_query)
        or "\\" in value
        or ".." in PurePosixPath(parts.path).parts
    ):
        raise ConfigError(f"{key!r} contains an invalid site path: {value!r}")
    if parts.fragment and not allow_fragment:
        raise ConfigError(f"{key!r} must not contain a fragment: {value!r}")


def _path_mapping(
    config: dict[str, Any], key: str, *, allow_fragment: bool, allow_empty: bool = False
) -> dict[str, str]:
    raw = config[key]
    if not isinstance(raw, dict) or (not raw and not allow_empty):
        raise ConfigError(
            f"{key!r} must be an object" if allow_empty else f"{key!r} must be a non-empty object"
        )
    result: dict[str, str] = {}
    for source, target in raw.items():
        if not isinstance(source, str) or not isinstance(target, str):
            raise ConfigError(f"{key!r} keys and values must be strings")
        _public_path(source, key, allow_fragment=False)
        _public_path(
            target,
            key,
            allow_fragment=allow_fragment,
            allow_query=allow_fragment,
        )
        result[source] = target
    return result


def _read_config_object(path: Path) -> dict[str, Any]:
    try:
        raw = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_strict_object,
            parse_constant=_reject_json_constant,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ConfigError) as exc:
        raise ConfigError(f"could not read configuration: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("configuration must be a JSON object")
    return raw


# Keys a site may leave out. Every other key in _CONFIG_KEYS is required.
_OPTIONAL_CONFIG_KEYS = {
    "conditional_noindex_path_patterns",
    "lastmod_required_path_patterns",
    "lastmod_shown_path_patterns",
    "sitemap_optional_path_patterns",
}


def _optional_path_patterns(raw: dict[str, Any], key: str) -> tuple[str, ...]:
    """An optional list of path patterns, validated like every other pattern list."""
    if key not in raw:
        return ()
    patterns = _string_list(raw, key)
    for pattern in patterns:
        _validate_path_pattern(pattern, key)
    return patterns


def _validate_config_keys(raw: dict[str, Any]) -> None:
    missing = sorted(_CONFIG_KEYS - _OPTIONAL_CONFIG_KEYS - raw.keys())
    unknown = sorted(raw.keys() - _CONFIG_KEYS)
    if missing or unknown:
        details = []
        if missing:
            details.append(f"missing keys: {', '.join(missing)}")
        if unknown:
            details.append(f"unknown keys: {', '.join(unknown)}")
        raise ConfigError("; ".join(details))
    if (
        not isinstance(raw["schema_version"], int)
        or isinstance(raw["schema_version"], bool)
        or raw["schema_version"] != 1
    ):
        raise ConfigError("schema_version must be 1")


def _site_origin(raw: dict[str, Any]) -> str:
    origin = raw["site_origin"]
    if not isinstance(origin, str):
        raise ConfigError("'site_origin' must be a string")
    try:
        origin_parts = urlsplit(origin)
        hostname = origin_parts.hostname
        # Accessing .port performs urllib's numeric and range validation.
        _ = origin_parts.port
    except ValueError as exc:
        raise ConfigError("'site_origin' must be an HTTPS origin without a trailing slash") from exc
    if (
        origin_parts.scheme != "https"
        or not origin_parts.netloc
        or hostname is None
        or not _valid_hostname(hostname)
        or origin_parts.username is not None
        or origin_parts.password is not None
        or origin_parts.path
        or origin_parts.query
        or origin_parts.fragment
        or origin.endswith("/")
    ):
        raise ConfigError("'site_origin' must be an HTTPS origin without a trailing slash")
    return origin


def _valid_hostname(hostname: str) -> bool:
    """Accept an IP literal or a well-formed IDNA hostname."""
    try:
        ipaddress.ip_address(hostname)
        return True
    except ValueError:
        pass
    if hostname.endswith("."):
        return False
    try:
        ascii_hostname = hostname.encode("idna").decode("ascii")
    except UnicodeError:
        return False
    if len(ascii_hostname) > 253:
        return False
    return all(
        re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?", label) is not None
        for label in ascii_hostname.split(".")
    )


def _config_path_lists(
    raw: dict[str, Any],
) -> tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]:
    fragment_prefixes = _string_list(raw, "fragment_exempt_prefixes")
    noindex_patterns = _string_list(raw, "noindex_path_patterns")
    # Optional: paths whose pages decide for themselves whether they are
    # indexable (a thin clearance log is noindex; a full one is not). The
    # page's own robots meta is the signal, and the sitemap must agree with it.
    # Unlike noindex_path_patterns, an unmatched pattern here is not a finding:
    # these pages exist only where their data does (clearance logs need
    # receipts), so a render without that data would fail for no reason.
    conditional_patterns: tuple[str, ...] = ()
    if "conditional_noindex_path_patterns" in raw:
        conditional_patterns = _string_list(raw, "conditional_noindex_path_patterns")
    for value in fragment_prefixes:
        _public_path(value, "fragment_exempt_prefixes", allow_fragment=False)
        if not value.endswith("/") or "*" in value:
            raise ConfigError(
                f"'fragment_exempt_prefixes' values must be literal directory paths: {value!r}"
            )
    for pattern in noindex_patterns:
        _validate_path_pattern(pattern, "noindex_path_patterns")
    for pattern in conditional_patterns:
        _validate_path_pattern(pattern, "conditional_noindex_path_patterns")
    overlap = sorted(set(noindex_patterns) & set(conditional_patterns))
    if overlap:
        raise ConfigError(
            "a path pattern cannot be in both 'noindex_path_patterns' and "
            f"'conditional_noindex_path_patterns': {', '.join(overlap)}"
        )
    return fragment_prefixes, noindex_patterns, conditional_patterns


def _validate_path_pattern(pattern: str, key: str) -> None:
    """A pattern names a folder page (`/bundle/setup/`, `/agency/*/brief/`) or
    one HTML file at a fixed path (`/404.html`).

    The file form exists for the page the host serves at a missing address,
    which is a file at the site root and has no folder form. It is a whole
    path, never a wildcard file name: `*` still only stands for one complete
    path segment."""
    _public_path(pattern, key, allow_fragment=False)
    parts = pattern.strip("/").split("/")
    names_a_folder = pattern.endswith("/")
    names_an_html_file = not names_a_folder and parts[-1].endswith(".html")
    if (
        not (names_a_folder or names_an_html_file)
        or any(part != "*" and "*" in part for part in parts)
        or any(char in pattern for char in "[]?")
    ):
        raise ConfigError(f"invalid path pattern in {key!r}: {pattern!r}")


def _matches_path_pattern(public_path: str, pattern: str) -> bool:
    path_parts = public_path.strip("/").split("/")
    pattern_parts = pattern.strip("/").split("/")
    return len(path_parts) == len(pattern_parts) and all(
        expected == "*" or expected == actual
        for actual, expected in zip(path_parts, pattern_parts, strict=True)
    )


def _length_bounds(raw: dict[str, Any], key: str) -> tuple[int, int]:
    """Read an inclusive [min, max] character bound for a metadata field."""
    value = raw[key]
    if not isinstance(value, list) or len(value) != 2:
        raise ConfigError(f"{key!r} must be a two-element [min, max] array")
    if any(not isinstance(item, int) or isinstance(item, bool) or item < 1 for item in value):
        raise ConfigError(f"{key!r} bounds must be positive integers")
    minimum, maximum = value
    if minimum > maximum:
        raise ConfigError(f"{key!r} minimum must not exceed its maximum")
    return (minimum, maximum)


def _hreflang_groups(raw: dict[str, Any]) -> tuple[dict[str, str], ...]:
    groups = raw["hreflang_groups"]
    if not isinstance(groups, list) or not groups:
        raise ConfigError("'hreflang_groups' must be a non-empty array")
    result: list[dict[str, str]] = []
    used_paths: set[str] = set()
    for group in groups:
        if not isinstance(group, dict) or len(group) < 2:
            raise ConfigError("each hreflang group must map at least two languages")
        checked: dict[str, str] = {}
        for language, public_path in group.items():
            if (
                not isinstance(language, str)
                or not re.fullmatch(
                    r"(?:[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]+)*)|x-default",
                    language,
                )
                or not isinstance(public_path, str)
            ):
                raise ConfigError("hreflang groups must map valid language tags to paths")
            _public_path(public_path, "hreflang_groups", allow_fragment=False)
            if public_path in used_paths:
                raise ConfigError(f"hreflang path appears in multiple groups: {public_path!r}")
            used_paths.add(public_path)
            folded_language = language.casefold()
            if folded_language in checked:
                raise ConfigError(f"hreflang group contains a duplicate language tag: {language!r}")
            checked[folded_language] = public_path
        if len(checked) < 2:
            raise ConfigError("each hreflang group must map at least two distinct languages")
        if len(set(checked.values())) != len(checked):
            raise ConfigError("hreflang group paths must be unique")
        result.append(checked)
    return tuple(result)


def _required_json_ld_types(raw: dict[str, Any]) -> dict[str, tuple[str, ...]]:
    requirements = raw["required_json_ld_types"]
    if not isinstance(requirements, dict) or not requirements:
        raise ConfigError("'required_json_ld_types' must be a non-empty object")
    result: dict[str, tuple[str, ...]] = {}
    for pattern, type_names in requirements.items():
        if not isinstance(pattern, str):
            raise ConfigError("'required_json_ld_types' keys must be strings")
        _validate_path_pattern(pattern, "required_json_ld_types")
        if (
            not isinstance(type_names, list)
            or not type_names
            or any(not isinstance(item, str) or not item for item in type_names)
            or len(set(type_names)) != len(type_names)
        ):
            raise ConfigError("required JSON-LD types must be unique non-empty strings")
        result[pattern] = tuple(type_names)
    return result


def _validate_terminal_aliases(
    canonical_aliases: dict[str, str],
    redirect_aliases: dict[str, str],
    noindex_patterns: tuple[str, ...],
) -> None:
    sources = canonical_aliases.keys() | redirect_aliases.keys()
    for source, target in (*canonical_aliases.items(), *redirect_aliases.items()):
        target_path = urlsplit(target).path
        if target_path in sources:
            raise ConfigError(f"alias target must be terminal, not another alias: {source!r}")
        if any(_matches_path_pattern(target_path, pattern) for pattern in noindex_patterns):
            raise ConfigError(f"alias target must not be a configured noindex page: {source!r}")


_GA4_ID_RE = re.compile(r"^G-[A-Z0-9]{4,16}$")


def _https_origin(raw: dict[str, Any], key: str) -> str:
    """``raw[key]`` as an https origin with no path, or a ConfigError."""
    host = raw[key]
    if not isinstance(host, str):
        raise ConfigError(f"{key} must be an https origin with no path")
    parts = urlsplit(host)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or "@" in parts.netloc
        or parts.path
        or parts.query
        or parts.fragment
    ):
        raise ConfigError(f"{key} must be an https origin with no path")
    return host


def _ga4_settings(raw: dict[str, Any]) -> tuple[str, str]:
    """The GA4 loader origin the declared script may also name, and the GA4
    measurement id, empty when GA4 is off (docs/decisions/0056)."""
    ga4_id = raw["measurement_ga4_id"]
    if not isinstance(ga4_id, str) or (ga4_id and not _GA4_ID_RE.fullmatch(ga4_id)):
        raise ConfigError("measurement_ga4_id must be empty or a GA4 measurement id (G-...)")
    return _https_origin(raw, "measurement_ga4_host"), ga4_id


def _measurement_settings(raw: dict[str, Any]) -> tuple[str, str]:
    """The declared measurement script (a root-relative .js path) and the one
    https origin it may send to."""
    script = raw["measurement_script"]
    if (
        not isinstance(script, str)
        or not script.startswith("/")
        or script.startswith("//")
        or not script.endswith(".js")
        or ".." in script.split("/")
    ):
        raise ConfigError("measurement_script must be a root-relative .js path")
    return script, _https_origin(raw, "measurement_host")


def load_config(path: Path) -> Config:
    """Read and strictly validate schema-v1 configuration."""
    raw = _read_config_object(path)
    _validate_config_keys(raw)
    origin = _site_origin(raw)
    fragment_prefixes, noindex_patterns, conditional_patterns = _config_path_lists(raw)
    measurement_script, measurement_host = _measurement_settings(raw)
    measurement_ga4_host, measurement_ga4_id = _ga4_settings(raw)

    # A site may have no canonical alias at all (ADR 0080: /app/ was the only
    # one, and it now names itself), so this mapping may be empty. The key
    # stays required, so dropping it by accident is still a config error.
    canonical_aliases = _path_mapping(
        raw, "canonical_aliases", allow_fragment=False, allow_empty=True
    )
    redirect_aliases = _path_mapping(raw, "redirect_aliases", allow_fragment=True)
    overlap = sorted(canonical_aliases.keys() & redirect_aliases.keys())
    if overlap:
        raise ConfigError(f"alias source paths overlap: {', '.join(overlap)}")
    _validate_terminal_aliases(canonical_aliases, redirect_aliases, noindex_patterns)
    return Config(
        site_origin=origin,
        sitemap_path=_safe_file_path(raw["sitemap_path"], "sitemap_path"),
        robots_path=_safe_file_path(raw["robots_path"], "robots_path"),
        retained_redirects_path=_safe_file_path(
            raw["retained_redirects_path"], "retained_redirects_path"
        ),
        fragment_exempt_prefixes=fragment_prefixes,
        noindex_path_patterns=noindex_patterns,
        conditional_noindex_path_patterns=conditional_patterns,
        lastmod_required_path_patterns=_optional_path_patterns(
            raw, "lastmod_required_path_patterns"
        ),
        lastmod_shown_path_patterns=_optional_path_patterns(raw, "lastmod_shown_path_patterns"),
        sitemap_optional_path_patterns=_optional_path_patterns(
            raw, "sitemap_optional_path_patterns"
        ),
        canonical_aliases=canonical_aliases,
        hreflang_groups=_hreflang_groups(raw),
        required_json_ld_types=_required_json_ld_types(raw),
        redirect_aliases=redirect_aliases,
        title_length=_length_bounds(raw, "title_length"),
        description_length=_length_bounds(raw, "description_length"),
        measurement_script=measurement_script,
        measurement_host=measurement_host,
        measurement_ga4_host=measurement_ga4_host,
        measurement_ga4_id=measurement_ga4_id,
    )


def _public_path_for(relative_path: str) -> str:
    if relative_path == "index.html":
        return "/"
    if relative_path.endswith("/index.html"):
        return f"/{relative_path[: -len('index.html')]}"
    return f"/{relative_path}"


def _scan_pages(site_root: Path) -> tuple[dict[str, Page], set[str]]:
    files = sorted(
        path.relative_to(site_root).as_posix() for path in site_root.rglob("*") if path.is_file()
    )
    pages: dict[str, Page] = {}
    for relative_path in files:
        if not relative_path.casefold().endswith(".html"):
            continue
        path = site_root / relative_path
        parser = PageParser(relative_path, _public_path_for(relative_path))
        parser.feed(path.read_text(encoding="utf-8"))
        parser.close()
        pages[relative_path] = parser.page
    return pages, set(files)


def _is_noindex_path(public_path: str, config: Config) -> bool:
    return any(
        _matches_path_pattern(public_path, pattern) for pattern in config.noindex_path_patterns
    )


def _is_conditional_noindex_path(public_path: str, config: Config) -> bool:
    return any(
        _matches_path_pattern(public_path, pattern)
        for pattern in config.conditional_noindex_path_patterns
    )


def _page_is_noindex(page: Page, config: Config) -> bool:
    """Whether this rendered page is out of the index.

    A configured noindex path is out whatever it rendered (the noindex check
    reports a page that forgot its robots meta). A conditional path is out
    only when the page itself carries a robots meta: the renderer decides
    which pages do, and the sitemap has to follow that decision.
    """
    if _is_noindex_path(page.public_path, config):
        return True
    return _is_conditional_noindex_path(page.public_path, config) and bool(page.robots)


def _intended_canonical_path(page: Page, config: Config) -> str:
    return config.canonical_aliases.get(page.public_path, page.public_path)


def _absolute(config: Config, public_path: str) -> str:
    return f"{config.site_origin}{public_path}"


def _local_target(raw: str, page: Page, config: Config) -> LocalTarget | None:
    stripped = raw.strip()
    scheme = urlsplit(stripped).scheme.casefold()
    if scheme in _IGNORED_SCHEMES:
        return None
    joined = urlsplit(urljoin(_absolute(config, page.public_path), stripped))
    origin = urlsplit(config.site_origin)
    if joined.scheme not in {"http", "https"}:
        return None
    joined_hostname = (joined.hostname or "").casefold()
    origin_hostname = (origin.hostname or "").casefold()
    if joined_hostname != origin_hostname:
        return None
    if joined.scheme == "https":
        joined_port = joined.port or 443
        origin_port = origin.port or 443
        if joined_port != origin_port:
            return None
    elif not joined_hostname:
        return None
    return LocalTarget(
        scheme=joined.scheme.casefold(),
        path=unquote(joined.path or "/"),
        query=joined.query,
        fragment=unquote(joined.fragment),
    )


def _fragment_anchor(fragment: str) -> str:
    """The element id a fragment asks the target page to show.

    A finding-state fragment is not an anchor (ADR 0074). The page script
    selects the finding and scrolls to ``at`` when the link names one, and to
    the finding handoff otherwise, so that is the id the page must carry. Any
    other fragment is an ordinary anchor and names its own id.
    """
    if not _FINDING_STATE_FRAGMENT_RE.fullmatch(fragment):
        return fragment
    params = dict(part.split("=", 1) for part in fragment.split("&"))
    return params.get("at", _FINDING_HANDOFF_ID)


def _resolve_file(path: str, files: set[str]) -> str | None:
    if "\\" in path or not path.startswith("/"):
        return None
    relative = path.lstrip("/")
    candidates = [relative]
    if not relative:
        candidates = ["index.html"]
    elif path.endswith("/"):
        candidates = [f"{relative}index.html"]
    else:
        candidates.append(f"{relative}/index.html")
    return next((candidate for candidate in candidates if candidate in files), None)


def _single(
    page: Page,
    values: list[str],
    label: str,
    findings: list[Finding],
    *,
    prefix: str = "metadata",
) -> str | None:
    if not values:
        findings.append(
            Finding(f"{prefix}.{label}_missing", page.relative_path, f"missing {label}")
        )
        return None
    if len(values) > 1:
        findings.append(
            Finding(
                f"{prefix}.{label}_multiple",
                page.relative_path,
                f"found {len(values)} {label} values; expected one",
            )
        )
        return None
    if not values[0].strip():
        findings.append(Finding(f"{prefix}.{label}_empty", page.relative_path, f"{label} is empty"))
        return None
    return values[0].strip()


def _validate_reference(
    page: Page,
    reference: Reference,
    kind: str,
    config: Config,
    pages: dict[str, Page],
    files: set[str],
    findings: list[Finding],
) -> None:
    try:
        target = _local_target(reference.value, page, config)
    except ValueError:
        findings.append(
            Finding(
                f"{kind}.malformed_url",
                page.relative_path,
                f"line {reference.line}: malformed URL {reference.value!r}",
            )
        )
        return
    if target is None:
        return
    if target.scheme != "https":
        findings.append(
            Finding(
                f"{kind}.insecure_same_site",
                page.relative_path,
                f"line {reference.line}: same-site URL must use HTTPS: {reference.value!r}",
            )
        )
    relative = _resolve_file(target.path, files)
    if relative is None:
        findings.append(
            Finding(
                f"{kind}.missing_target",
                page.relative_path,
                f"line {reference.line}: local target does not exist: {reference.value!r}",
            )
        )
        return
    if (
        kind in {"link", "form", "redirect"}
        and target.fragment
        and relative in pages
        and not any(target.path.startswith(prefix) for prefix in config.fragment_exempt_prefixes)
        and _fragment_anchor(target.fragment) not in pages[relative].fragment_names
    ):
        anchor = _fragment_anchor(target.fragment)
        shown = (
            f"fragment #{target.fragment}"
            if anchor == target.fragment
            else f"fragment #{target.fragment} scrolls to #{anchor}, which"
        )
        findings.append(
            Finding(
                "fragment.missing",
                page.relative_path,
                f"line {reference.line}: {shown} is missing in {relative}",
            )
        )


def _is_forbidden_telemetry_reference(value: str, page: Page, config: Config) -> bool:
    try:
        resolved = urlsplit(urljoin(_absolute(config, page.public_path), value.strip()))
        hostname = (resolved.hostname or "").casefold()
    except ValueError:
        return False
    return any(
        hostname == suffix or hostname.endswith(f".{suffix}")
        for suffix in _FORBIDDEN_TELEMETRY_HOST_SUFFIXES
    )


def _names_undeclared_telemetry(value: str, measurement_host: str) -> bool:
    """Whether JavaScript outside the declared script names a telemetry host,
    the declared measurement host included: measurement comes from one file."""
    folded = value.casefold()
    if any(marker in folded for marker in _FORBIDDEN_TELEMETRY_MARKERS):
        return True
    return measurement_host in folded


def _measurement_references(page: Page, config: Config) -> list[Reference]:
    """The asset references on ``page`` that load the declared measurement script."""
    found: list[Reference] = []
    for reference in page.assets:
        target = _local_target(reference.value, page, config)
        if target is not None and target.path == config.measurement_script:
            found.append(reference)
    return found


def _validate_measurement(
    site_root: Path,
    pages: dict[str, Page],
    files: set[str],
    config: Config,
    findings: list[Finding],
) -> int:
    """Hold the site-measurement contract; return how many pages carry exactly
    one copy of the declared script.

    Four rules. Every page that is not a redirect stub loads the declared
    script exactly once, because a page without it is a page the disclosure
    on /about/#privacy does not describe, and a page with two of it reports
    every view twice. Each such page also carries the footer opt-out control
    (ADR 0056), so no page measures a reader without offering the way out.
    A redirect stub loads nothing, since it is not a page a reader is on.
    No page and no other script names a vendor analytics loader or the
    measurement host itself, so the declared script stays the whole of
    what is sent. And the declared script names no https host but the ones
    declared for it (the measurement host, and the GA4 loader host of ADR
    0056), so another destination cannot arrive inside the file the contract
    allows.
    """
    script_relative = config.measurement_script.lstrip("/")
    if script_relative not in files:
        findings.append(
            Finding(
                "measurement.script_missing",
                script_relative,
                "the declared measurement script is not in the site",
            )
        )
    measurement_host = (urlsplit(config.measurement_host).hostname or "").casefold()

    measured = 0
    for page in pages.values():
        measured += _validate_page_measurement(page, config, findings)
        _validate_page_telemetry(page, config, measurement_host, findings)
    for relative_path in sorted(files):
        if PurePosixPath(relative_path).suffix.casefold() != ".js":
            continue
        _validate_script_telemetry(
            site_root, relative_path, script_relative, config, measurement_host, findings
        )
    return measured


def _validate_page_measurement(page: Page, config: Config, findings: list[Finding]) -> int:
    """Return 1 when ``page`` loads the declared script exactly once and is not
    a redirect stub; otherwise record why and return 0."""
    loads = _measurement_references(page, config)
    if page.refreshes:
        for reference in loads:
            findings.append(
                Finding(
                    "measurement.on_redirect",
                    page.relative_path,
                    f"line {reference.line}: a redirect stub must not load the measurement script",
                )
            )
        return 0
    if not loads:
        findings.append(
            Finding(
                "measurement.missing",
                page.relative_path,
                f"page does not load the measurement script {config.measurement_script!r}",
            )
        )
        return 0
    if len(loads) > 1:
        lines = ", ".join(str(reference.line) for reference in loads)
        findings.append(
            Finding(
                "measurement.duplicate",
                page.relative_path,
                f"page loads the measurement script {len(loads)} times (lines {lines})",
            )
        )
        return 0
    if not page.opt_out_controls:
        # ADR 0056: a page that measures a reader offers the way to stop it.
        findings.append(
            Finding(
                "measurement.opt_out_missing",
                page.relative_path,
                "page loads the measurement script but has no [data-analytics-toggle] opt-out",
            )
        )
        return 0
    return 1


def _validate_page_telemetry(
    page: Page, config: Config, measurement_host: str, findings: list[Finding]
) -> None:
    for reference in page.assets:
        if _is_forbidden_telemetry_reference(reference.value, page, config):
            findings.append(
                Finding(
                    "privacy.telemetry_asset",
                    page.relative_path,
                    (
                        f"line {reference.line}: tracking/analytics asset is forbidden: "
                        f"{reference.value!r}"
                    ),
                )
            )
    for script in page.inline_scripts:
        if _names_undeclared_telemetry(script.value, measurement_host):
            findings.append(
                Finding(
                    "privacy.telemetry_script",
                    page.relative_path,
                    f"line {script.line}: an inline script names a telemetry host; "
                    f"measurement may come only from {config.measurement_script!r}",
                )
            )


def _validate_script_telemetry(
    site_root: Path,
    relative_path: str,
    script_relative: str,
    config: Config,
    measurement_host: str,
    findings: list[Finding],
) -> None:
    """One JavaScript file: the declared script may name only its declared
    host; every other file may name no telemetry host at all."""
    # A distinct name from the Reference the page loop calls `script`: reusing
    # that name for a file's text once made a strict-mode type error inside
    # the privacy gate that nothing was checking.
    script_source = (site_root / relative_path).read_text(encoding="utf-8")
    if relative_path == script_relative:
        named = {match.group(1).casefold() for match in _HTTPS_HOST_RE.finditer(script_source)}
        ga4_host = (urlsplit(config.measurement_ga4_host).hostname or "").casefold()
        declared = " and ".join(repr(host) for host in (measurement_host, ga4_host))
        for other in sorted(named - {measurement_host, ga4_host}):
            findings.append(
                Finding(
                    "measurement.undeclared_host",
                    relative_path,
                    f"the measurement script names {other!r}; only {declared} are declared for it",
                )
            )
        return
    if _names_undeclared_telemetry(script_source, measurement_host):
        findings.append(
            Finding(
                "privacy.telemetry_script",
                relative_path,
                f"JavaScript names a telemetry host; measurement may come only from "
                f"{config.measurement_script!r}",
            )
        )


def _validate_metadata(
    page: Page,
    config: Config,
    findings: list[Finding],
    *,
    require_h1: bool = True,
) -> None:
    _single(page, page.titles, "title", findings)
    _single(page, page.descriptions, "description", findings)
    canonical = _single(page, page.canonicals, "canonical", findings)
    if require_h1:
        _single(page, page.headings, "h1", findings)
    for field_name in _OG_FIELDS:
        _single(page, page.og.get(field_name, []), field_name.replace(":", "_"), findings)

    expected = _absolute(config, _intended_canonical_path(page, config))
    if canonical is not None and canonical != expected:
        findings.append(
            Finding(
                "metadata.canonical_mismatch",
                page.relative_path,
                f"canonical must be {expected!r}, found {canonical!r}",
            )
        )
    og_url = page.og.get("og:url", [])
    if len(og_url) == 1 and og_url[0] != expected:
        findings.append(
            Finding(
                "metadata.og_url_mismatch",
                page.relative_path,
                f"og:url must be {expected!r}, found {og_url[0]!r}",
            )
        )


def _validate_metadata_lengths(page: Page, config: Config, findings: list[Finding]) -> None:
    """Keep indexable titles and descriptions inside the bound search results show.

    Only indexable pages are measured. A noindex page, a canonical alias and a
    redirect stub are all excluded elsewhere from the sitemap and from the
    duplicate-metadata check, so measuring them here would report a truncation
    no search result can show. Lengths are counted on the parsed text, which
    HTMLParser has already decoded, so an escaped apostrophe counts as the one
    character a search engine renders rather than the six the file stores.
    """
    for label, values, bounds in (
        ("title", page.titles, config.title_length),
        ("description", page.descriptions, config.description_length),
    ):
        if len(values) != 1:
            continue
        text = _normalize_text(values[0])
        if not text:
            continue
        minimum, maximum = bounds
        if len(text) > maximum:
            findings.append(
                Finding(
                    f"metadata.{label}_too_long",
                    page.relative_path,
                    f"{label} is {len(text)} characters; the bound is {maximum}: {text!r}",
                )
            )
        elif len(text) < minimum:
            findings.append(
                Finding(
                    f"metadata.{label}_too_short",
                    page.relative_path,
                    f"{label} is {len(text)} characters; the bound is {minimum}: {text!r}",
                )
            )


def _validate_heading_levels(page: Page, findings: list[Finding], *, expect_h1: bool) -> None:
    """Report a heading outline that jumps a level.

    A reader moving by heading, and any tool that builds an outline from them,
    reads h1 to h6 as nesting depth. Going straight from h2 to h4 leaves a rung
    missing. The first heading is measured against h1 for the same reason, except
    on a page not required to carry one: the app shell is a canonical alias
    whose h1 is written by the client at runtime.
    """
    previous = 0
    for level, line in page.heading_levels:
        if previous and level > previous + 1:
            findings.append(
                Finding(
                    "html.heading_level_skipped",
                    page.relative_path,
                    f"line {line}: h{level} follows h{previous}, skipping h{previous + 1}",
                )
            )
        elif not previous and expect_h1 and level > 1:
            findings.append(
                Finding(
                    "html.heading_level_skipped",
                    page.relative_path,
                    f"line {line}: first heading is h{level}, expected h1",
                )
            )
        previous = level


def _refresh_target(value: str) -> str | None:
    match = _REFRESH_RE.fullmatch(value)
    if match is None:
        return None
    return match.group(1).strip().strip("\"'")


def _load_retained_redirects(
    site_root: Path, config: Config, findings: list[Finding]
) -> dict[str, str]:
    """Load the renderer-owned registry alias manifest, failing closed."""
    relative_path = config.retained_redirects_path
    path = site_root / relative_path
    try:
        payload = json.loads(
            path.read_text(encoding="utf-8"),
            object_pairs_hook=_strict_object,
            parse_constant=_reject_json_constant,
        )
    except (OSError, UnicodeError, json.JSONDecodeError, ConfigError) as exc:
        findings.append(
            Finding(
                "redirect.manifest_unreadable",
                relative_path,
                f"could not read retained redirect manifest: {exc}",
            )
        )
        return {}
    if (
        not isinstance(payload, dict)
        or set(payload) != {"schema_version", "redirects"}
        or not isinstance(payload.get("schema_version"), int)
        or isinstance(payload.get("schema_version"), bool)
        or payload.get("schema_version") != 1
        or not isinstance(payload.get("redirects"), dict)
    ):
        findings.append(
            Finding(
                "redirect.manifest_invalid",
                relative_path,
                "manifest must contain only schema_version 1 and a redirects object",
            )
        )
        return {}
    raw_redirects = payload["redirects"]
    redirects: dict[str, str] = {}
    invalid = False
    for source, target in raw_redirects.items():
        if (
            not isinstance(source, str)
            or not isinstance(target, str)
            or _AGENCY_PATH_RE.fullmatch(source) is None
            or _AGENCY_PATH_RE.fullmatch(target) is None
            or source == target
        ):
            invalid = True
            continue
        redirects[source] = target
    alias_sources = (
        config.canonical_aliases.keys() | config.redirect_aliases.keys() | redirects.keys()
    )
    if (
        invalid
        or len(redirects) != len(raw_redirects)
        or any(source in config.canonical_aliases for source in redirects)
        or any(source in config.redirect_aliases for source in redirects)
        or any(target in alias_sources for target in redirects.values())
    ):
        findings.append(
            Finding(
                "redirect.manifest_invalid",
                relative_path,
                "retained redirects must be distinct terminal agency paths without alias overlap",
            )
        )
        return {}
    return redirects


def _validate_redirect(
    page: Page,
    expected_target: str,
    config: Config,
    pages: dict[str, Page],
    files: set[str],
    findings: list[Finding],
) -> None:
    _single(page, page.titles, "title", findings, prefix="redirect")
    _single(page, page.headings, "h1", findings, prefix="redirect")
    refresh = _single(
        page,
        [item.value for item in page.refreshes],
        "refresh",
        findings,
        prefix="redirect",
    )
    if refresh is not None and _refresh_target(refresh) != expected_target:
        findings.append(
            Finding(
                "redirect.refresh_target",
                page.relative_path,
                f"refresh must keep full target {expected_target!r}",
            )
        )
    fallback = [link for link in page.links if link.value == expected_target]
    if not fallback:
        findings.append(
            Finding(
                "redirect.fallback_target",
                page.relative_path,
                f"fallback link must keep full target {expected_target!r}",
            )
        )
    expected_canonical = _absolute(config, expected_target.partition("#")[0])
    canonical = _single(page, page.canonicals, "canonical", findings, prefix="redirect")
    if canonical is not None and canonical != expected_canonical:
        findings.append(
            Finding(
                "redirect.canonical_target",
                page.relative_path,
                f"canonical must omit the redirect fragment: {expected_canonical!r}",
            )
        )
    if page.robots:
        findings.append(
            Finding(
                "redirect.unexpected_noindex",
                page.relative_path,
                "redirect alias has robots meta",
            )
        )
    if page.refreshes:
        _validate_reference(
            page,
            Reference(expected_target, page.refreshes[0].line),
            "redirect",
            config,
            pages,
            files,
            findings,
        )


def _validate_noindex(page: Page, config: Config, findings: list[Finding]) -> None:
    expected = _is_noindex_path(page.public_path, config)
    conditional = _is_conditional_noindex_path(page.public_path, config)
    if len(page.robots) > 1:
        findings.append(
            Finding(
                "noindex.multiple",
                page.relative_path,
                f"found {len(page.robots)} robots meta values; expected at most one",
            )
        )
        return
    if expected and not page.robots:
        findings.append(
            Finding("noindex.missing", page.relative_path, "configured noindex page is indexable")
        )
        return
    if not expected and not conditional and page.robots:
        findings.append(
            Finding("noindex.unexpected", page.relative_path, "unconfigured robots meta is present")
        )
        return
    if page.robots:
        directives = {item for item in re.split(r"[\s,]+", page.robots[0].casefold()) if item}
        if directives != {"follow", "noindex"}:
            findings.append(
                Finding(
                    "noindex.directives",
                    page.relative_path,
                    "configured noindex page must use exactly 'noindex,follow'",
                )
            )


def _valid_iso_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        if _DATE_RE.fullmatch(value):
            date.fromisoformat(value)
            return True
        if _DATETIME_RE.fullmatch(value):
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return parsed.tzinfo is not None
    except ValueError:
        return False
    return False


def _json_ld_dates(value: Any, location: str = "$") -> list[tuple[str, Any]]:
    dates: list[tuple[str, Any]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            child_location = f"{location}.{key}"
            if key in _JSON_LD_DATE_KEYS:
                dates.append((child_location, child))
            dates.extend(_json_ld_dates(child, child_location))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            dates.extend(_json_ld_dates(child, f"{location}[{index}]"))
    return dates


def _json_ld_nodes(value: Any) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    if isinstance(value, dict):
        nodes.append(value)
        for child in value.values():
            nodes.extend(_json_ld_nodes(child))
    elif isinstance(value, list):
        for child in value:
            nodes.extend(_json_ld_nodes(child))
    return nodes


def _validate_json_ld(
    page: Page, findings: list[Finding]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Parse every JSON-LD block, returning (all nodes, top-level nodes).

    The two lists answer two different questions and conflating them was a
    defect. *All* nodes is the right scope for a property that can legitimately
    appear at any depth -- a ``DataDownload``'s ``contentUrl``, a date. *Top
    level* is the right scope for "this page declares an entity of type X":
    only a node a block starts with is the page's own subject. A node reached
    through ``provider``, ``isRelatedTo`` or ``isBasedOn`` is a reference to
    something described elsewhere, and demanding it carry this page's canonical
    URL is asking a pointer to be its own target.
    """
    nodes: list[dict[str, Any]] = []
    top_level: list[dict[str, Any]] = []
    for block in page.json_ld:
        try:
            value = json.loads(
                block.value,
                object_pairs_hook=_strict_object,
                parse_constant=_reject_json_constant,
            )
        except (json.JSONDecodeError, ConfigError) as exc:
            message = exc.msg if isinstance(exc, json.JSONDecodeError) else str(exc)
            findings.append(
                Finding(
                    "jsonld.malformed",
                    page.relative_path,
                    f"line {block.line}: malformed JSON-LD: {message}",
                )
            )
            continue
        if not isinstance(value, (dict, list)):
            findings.append(
                Finding(
                    "jsonld.top_level",
                    page.relative_path,
                    f"line {block.line}: JSON-LD must be an object or array",
                )
            )
            continue
        nodes.extend(_json_ld_nodes(value))
        block_nodes = value if isinstance(value, list) else [value]
        top_level.extend(item for item in block_nodes if isinstance(item, dict))
        for location, date_value in _json_ld_dates(value):
            if not _valid_iso_date(date_value):
                findings.append(
                    Finding(
                        "jsonld.invalid_date",
                        page.relative_path,
                        f"line {block.line}: {location} is not a valid ISO 8601 date",
                    )
                )
    return nodes, top_level


def _validate_json_ld_distributions(
    page: Page,
    nodes: list[dict[str, Any]],
    config: Config,
    files: set[str],
    findings: list[Finding],
) -> None:
    """Every same-origin ``contentUrl`` in this page's JSON-LD must be a file
    the assembled site actually ships.

    A ``DataDownload`` is the one part of a structured-data block that makes a
    promise about something outside the page: an agency scorecard's
    ``latest.json``, a program rollup's ``.json`` and ``.csv``. Nothing else
    checks them. ``<a href>`` and ``<img src>`` are resolved against the site
    tree by ``_validate_reference``; a URL that appears only inside a
    ``<script type="application/ld+json">`` block is invisible to the parser's
    link and asset collectors, so a distribution could 404 on every page of a
    family with the whole SEO contract green.

    That is the failure worth catching here, because it is silent in both
    directions: a machine reader follows the link and gets an error page, and a
    person never sees the link at all. The public artifact tree is assembled by
    an allowlist (``scripts/assemble_public_artifacts.sh``), so a filename that
    stops crossing the deployment boundary -- exactly what that script is built
    to do -- takes the advertised download with it and changes no markup.

    Off-origin ``contentUrl`` values are left alone: this check resolves files,
    and it does not make network requests.
    """
    for node in nodes:
        raw = node.get("contentUrl")
        if not isinstance(raw, str) or not raw.strip():
            continue
        try:
            target = _local_target(raw, page, config)
        except ValueError:
            findings.append(
                Finding(
                    "jsonld.malformed_distribution",
                    page.relative_path,
                    f"malformed JSON-LD contentUrl {raw!r}",
                )
            )
            continue
        if target is None:
            continue
        if target.scheme != "https":
            findings.append(
                Finding(
                    "jsonld.insecure_distribution",
                    page.relative_path,
                    f"same-site JSON-LD contentUrl must use HTTPS: {raw!r}",
                )
            )
        if _resolve_file(target.path, files) is None:
            findings.append(
                Finding(
                    "jsonld.missing_distribution",
                    page.relative_path,
                    f"JSON-LD contentUrl does not exist in the site: {raw!r}",
                )
            )


def _node_has_type(node: dict[str, Any], type_name: str) -> bool:
    raw_type = node.get("@type")
    return raw_type == type_name or (isinstance(raw_type, list) and type_name in raw_type)


def _validate_required_json_ld(
    page: Page,
    top_level_nodes: list[dict[str, Any]],
    config: Config,
    findings: list[Finding],
) -> None:
    """A configured page family must declare each required @type as its own subject.

    Matched against top-level nodes only. A page that merely *mentions* an
    entity of the required type -- ``provider``, ``isRelatedTo``,
    ``isBasedOn`` -- has not declared it, so a nested mention no longer
    satisfies the requirement, and is no longer asked to carry this page's
    canonical URL either.
    """
    for pattern, required_types in config.required_json_ld_types.items():
        if not _matches_path_pattern(page.public_path, pattern):
            continue
        for type_name in required_types:
            matching = [node for node in top_level_nodes if _node_has_type(node, type_name)]
            if not matching:
                findings.append(
                    Finding(
                        "jsonld.required_type_missing",
                        page.relative_path,
                        f"configured page pattern requires JSON-LD @type {type_name!r}",
                    )
                )
                continue
            expected_url = _absolute(config, _intended_canonical_path(page, config))
            for node in matching:
                context = node.get("@context")
                if not isinstance(context, str) or context.rstrip("/") != "https://schema.org":
                    findings.append(
                        Finding(
                            "jsonld.required_context",
                            page.relative_path,
                            f"JSON-LD @type {type_name!r} requires schema.org @context",
                        )
                    )
                if node.get("url") != expected_url:
                    findings.append(
                        Finding(
                            "jsonld.required_url",
                            page.relative_path,
                            (f"JSON-LD @type {type_name!r} url must equal {expected_url!r}"),
                        )
                    )


def _validate_duplicate_metadata(
    pages: dict[str, Page],
    config: Config,
    redirect_aliases: dict[str, str],
    findings: list[Finding],
) -> None:
    getters: tuple[tuple[str, Callable[[Page], list[str]]], ...] = (
        ("title", lambda page: page.titles),
        ("description", lambda page: page.descriptions),
    )
    for label, getter in getters:
        groups: dict[str, list[Page]] = defaultdict(list)
        for page in pages.values():
            if (
                page.public_path in redirect_aliases
                or page.public_path in config.canonical_aliases
                or _page_is_noindex(page, config)
            ):
                continue
            values = getter(page)
            if len(values) == 1 and values[0]:
                groups[_normalize_text(values[0]).casefold()].append(page)
        for duplicates in groups.values():
            if len(duplicates) < 2:
                continue
            paths = sorted(page.relative_path for page in duplicates)
            findings.append(
                Finding(
                    f"metadata.duplicate_{label}",
                    paths[0],
                    f"duplicate {label} across: {', '.join(paths)}",
                )
            )


def _validate_alias_configuration(
    pages: dict[str, Page],
    files: set[str],
    config: Config,
    redirect_aliases: dict[str, str],
    findings: list[Finding],
) -> None:
    pages_by_public = {page.public_path: page for page in pages.values()}
    for source, target in (*config.canonical_aliases.items(), *redirect_aliases.items()):
        if source not in pages_by_public:
            findings.append(
                Finding("alias.missing_source", source, "configured alias page is missing")
            )
        target_path = urlsplit(target).path
        relative = _resolve_file(target_path, files)
        if relative not in pages:
            findings.append(
                Finding(
                    "alias.missing_target",
                    source,
                    f"configured target is missing: {target_path}",
                )
            )
            continue
        target_page = pages[relative]
        if target_page.public_path != target_path:
            findings.append(
                Finding(
                    "alias.target_noncanonical_path",
                    source,
                    (
                        f"alias target must use the rendered page's exact public path "
                        f"{target_page.public_path!r}, not {target_path!r}"
                    ),
                )
            )
        if target_page.refreshes:
            findings.append(
                Finding(
                    "alias.target_redirect",
                    source,
                    f"alias target must be terminal: {target_path}",
                )
            )
        directives = {
            item
            for value in target_page.robots
            for item in re.split(r"[\s,]+", value.casefold())
            if item
        }
        if _is_noindex_path(target_page.public_path, config) or directives & {
            "noindex",
            "none",
        }:
            findings.append(
                Finding(
                    "alias.target_noindex",
                    source,
                    f"alias target must be indexable: {target_path}",
                )
            )

    actual_refresh = {page.public_path for page in pages.values() if page.refreshes}
    configured_refresh = set(redirect_aliases)
    for source in sorted(actual_refresh - configured_refresh):
        findings.append(
            Finding("redirect.unconfigured", source, "meta-refresh alias is not configured")
        )
    for source in sorted(configured_refresh - actual_refresh):
        findings.append(
            Finding("redirect.refresh_missing", source, "configured redirect has no meta refresh")
        )


def _hreflang_map(page: Page) -> dict[str, list[Hreflang]]:
    result: dict[str, list[Hreflang]] = defaultdict(list)
    for alternate in page.hreflangs:
        result[alternate.language.casefold()].append(alternate)
    return result


def _is_exact_canonical_href(href: str, expected_path: str, config: Config) -> bool:
    return href.strip() == _absolute(config, expected_path)


def _validate_hreflang_groups(
    pages: dict[str, Page], config: Config, findings: list[Finding]
) -> None:
    pages_by_public = {page.public_path: page for page in pages.values()}
    for group in config.hreflang_groups:
        for source_language, source_path in group.items():
            page = pages_by_public.get(source_path)
            if page is None:
                findings.append(
                    Finding(
                        "hreflang.required_page_missing",
                        source_path,
                        "configured hreflang page is missing",
                    )
                )
                continue
            if source_language != "x-default" and page.language.casefold() != source_language:
                findings.append(
                    Finding(
                        "hreflang.source_language",
                        page.relative_path,
                        f"html lang must be {source_language!r}",
                    )
                )
            alternates = _hreflang_map(page)
            unexpected_languages = sorted(set(alternates) - set(group))
            for language in unexpected_languages:
                findings.append(
                    Finding(
                        "hreflang.unexpected_alternate",
                        page.relative_path,
                        f"configured hreflang group does not include {language!r}",
                    )
                )
            for target_language, target_path in group.items():
                entries = alternates.get(target_language, [])
                matches = [
                    alternate
                    for alternate in entries
                    if _is_exact_canonical_href(alternate.href, target_path, config)
                ]
                if len(entries) != 1 or len(matches) != 1:
                    findings.append(
                        Finding(
                            "hreflang.required_alternate",
                            page.relative_path,
                            (f"expected one {target_language!r} alternate to {target_path!r}"),
                        )
                    )


def _validate_hreflang(
    pages: dict[str, Page], files: set[str], config: Config, findings: list[Finding]
) -> None:
    _validate_hreflang_groups(pages, config, findings)
    for page in pages.values():
        if not page.hreflangs:
            continue
        alternates = _hreflang_map(page)
        for language, values in alternates.items():
            if len(values) > 1:
                findings.append(
                    Finding(
                        "hreflang.duplicate",
                        page.relative_path,
                        f"hreflang {language!r} appears {len(values)} times",
                    )
                )
        source_language = page.language.casefold()
        source_path = _intended_canonical_path(page, config)
        if not source_language or not any(
            _is_exact_canonical_href(item.href, source_path, config)
            for item in alternates.get(source_language, [])
        ):
            findings.append(
                Finding(
                    "hreflang.self_missing",
                    page.relative_path,
                    "alternate-language set must contain a canonical self-reference",
                )
            )
        for alternate in page.hreflangs:
            _validate_hreflang_alternate(page, alternate, pages, files, config, findings)


def _validate_hreflang_alternate(
    page: Page,
    alternate: Hreflang,
    pages: dict[str, Page],
    files: set[str],
    config: Config,
    findings: list[Finding],
) -> None:
    try:
        target = _local_target(alternate.href, page, config)
    except ValueError:
        target = None
    if target is None:
        return
    expected_href = _absolute(config, target.path)
    if target.query or target.fragment or alternate.href.strip() != expected_href:
        findings.append(
            Finding(
                "hreflang.noncanonical_url",
                page.relative_path,
                (
                    f"line {alternate.line}: hreflang URL must be the exact "
                    f"absolute HTTPS canonical {expected_href!r}"
                ),
            )
        )
        return
    relative = _resolve_file(target.path, files)
    if relative is None or relative not in pages:
        findings.append(
            Finding(
                "hreflang.missing_target",
                page.relative_path,
                f"line {alternate.line}: local hreflang target is missing",
            )
        )
        return
    target_page = pages[relative]
    if (
        alternate.language.casefold() != "x-default"
        and target_page.language.casefold() != alternate.language.casefold()
    ):
        findings.append(
            Finding(
                "hreflang.language_mismatch",
                page.relative_path,
                f"line {alternate.line}: hreflang does not match target html lang",
            )
        )
    source_language = page.language.casefold()
    source_path = _intended_canonical_path(page, config)
    reciprocal = _hreflang_map(target_page).get(source_language, [])
    if not any(_is_exact_canonical_href(item.href, source_path, config) for item in reciprocal):
        findings.append(
            Finding(
                "hreflang.not_reciprocal",
                page.relative_path,
                f"line {alternate.line}: target does not link back for {source_language!r}",
            )
        )


def _sitemap_tag(local_name: str) -> str:
    return f"{{{_SITEMAP_NAMESPACE}}}{local_name}"


def _expected_sitemap_urls(
    pages: dict[str, Page], config: Config, redirect_aliases: dict[str, str]
) -> set[str]:
    """Every indexable page's canonical URL: what the sitemap may list."""
    return {
        _absolute(config, _intended_canonical_path(page, config))
        for page in pages.values()
        if page.public_path not in redirect_aliases and not _page_is_noindex(page, config)
    }


def _required_sitemap_urls(
    pages: dict[str, Page], config: Config, redirect_aliases: dict[str, str]
) -> set[str]:
    """The indexable pages the sitemap must list.

    A page under ``sitemap_optional_path_patterns`` may be listed or left out:
    ADR 0080 lists a clearance log only once it has earned a search
    impression, while every one stays indexable. Being optional never makes a
    noindex page listable; ``_expected_sitemap_urls`` still bounds the sitemap.
    """
    return {
        _absolute(config, _intended_canonical_path(page, config))
        for page in pages.values()
        if page.public_path not in redirect_aliases
        and not _page_is_noindex(page, config)
        and not any(
            _matches_path_pattern(page.public_path, pattern)
            for pattern in config.sitemap_optional_path_patterns
        )
    }


def _parse_sitemap(path: Path, relative_path: str, findings: list[Finding]) -> Element | None:
    if not path.is_file():
        findings.append(Finding("sitemap.missing", relative_path, "sitemap file is missing"))
        return None
    try:
        root = DefusedET.parse(path).getroot()
    except (DefusedXmlException, ParseError, OSError) as exc:
        findings.append(
            Finding("sitemap.malformed", relative_path, f"could not parse sitemap: {exc}")
        )
        return None
    if root.tag != _sitemap_tag("urlset"):
        findings.append(
            Finding(
                "sitemap.root",
                relative_path,
                (
                    "sitemap root must be urlset in the sitemap protocol namespace "
                    f"{_SITEMAP_NAMESPACE!r}"
                ),
            )
        )
        return None
    return cast("Element", root)


def _sitemap_locations(
    root: Element,
    relative_path: str,
    findings: list[Finding],
    lastmods: dict[str, str] | None = None,
) -> list[str]:
    """The sitemap's URLs. When ``lastmods`` is given it is filled with each
    URL's first ``<lastmod>`` text; a URL without one is simply absent."""
    locations: list[str] = []
    for url_node in root:
        if url_node.tag != _sitemap_tag("url"):
            findings.append(
                Finding(
                    "sitemap.element",
                    relative_path,
                    "urlset contains an element outside the sitemap protocol namespace",
                )
            )
            continue
        loc_nodes = [child for child in url_node if child.tag == _sitemap_tag("loc")]
        if len(loc_nodes) != 1 or not (loc_nodes[0].text or "").strip():
            findings.append(
                Finding("sitemap.loc", relative_path, "each url must contain one non-empty loc")
            )
            continue
        location = (loc_nodes[0].text or "").strip()
        locations.append(location)
        for lastmod in (child for child in url_node if child.tag == _sitemap_tag("lastmod")):
            if lastmods is not None:
                lastmods.setdefault(location, (lastmod.text or "").strip())
            if not _valid_iso_date((lastmod.text or "").strip()):
                findings.append(
                    Finding(
                        "sitemap.invalid_lastmod",
                        relative_path,
                        f"invalid lastmod for {location!r}",
                    )
                )
    return locations


def _today_utc() -> date:
    """Today's date in UTC. Used only to reject a lastmod from the future, never
    to produce one; tests replace it."""
    return datetime.now(UTC).date()


_ISO_DATE_IN_TEXT = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_HEAD_OR_SCRIPT = re.compile(r"<(head|script|style)\b.*?</\1>", re.IGNORECASE | re.DOTALL)


def _dates_shown_in_page(site_root: Path, page: Page) -> set[str]:
    """ISO dates in a page's body text. The head and scripts are dropped so a
    date in JSON-LD or a meta tag cannot vouch for a sitemap lastmod."""
    try:
        text = (site_root / page.relative_path).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return set()
    return set(_ISO_DATE_IN_TEXT.findall(_HEAD_OR_SCRIPT.sub(" ", text)))


def _validate_sitemap_lastmods(
    site_root: Path,
    pages: dict[str, Page],
    config: Config,
    locations: list[str],
    lastmods: dict[str, str],
    findings: list[Finding],
) -> None:
    """Hold the sitemap's ``<lastmod>`` to what a crawler can verify.

    * ``sitemap.future_lastmod``: no date later than tomorrow (UTC). Google
      ignores a lastmod it cannot believe, and then ignores the field.
    * ``sitemap.missing_lastmod``: a URL in ``lastmod_required_path_patterns``
      has none. Those classes derive one from recorded data, so none means the
      derivation broke.
    * ``sitemap.lastmod_not_on_page``: for ``lastmod_shown_path_patterns`` the
      lastmod must be a date the page itself prints, which a build-clock date
      is not.
    """
    relative_path = config.sitemap_path
    origin = config.site_origin
    by_public_path = {page.public_path: page for page in pages.values()}
    latest_allowed = _today_utc().toordinal() + 1
    for location in locations:
        path = location[len(origin) :] if location.startswith(origin) else ""
        value = lastmods.get(location)
        if (
            value
            and _valid_iso_date(value)
            and date.fromisoformat(value[:10]).toordinal() > latest_allowed
        ):
            findings.append(
                Finding(
                    "sitemap.future_lastmod",
                    relative_path,
                    f"lastmod {value} for {location!r} is in the future",
                )
            )
        required = any(
            _matches_path_pattern(path, p) for p in config.lastmod_required_path_patterns
        )
        if required and not value:
            findings.append(
                Finding(
                    "sitemap.missing_lastmod",
                    relative_path,
                    f"{location!r} must carry a lastmod derived from its data",
                )
            )
        shown = any(_matches_path_pattern(path, p) for p in config.lastmod_shown_path_patterns)
        page = by_public_path.get(path)
        if (
            shown
            and value
            and page is not None
            and value[:10] not in _dates_shown_in_page(site_root, page)
        ):
            findings.append(
                Finding(
                    "sitemap.lastmod_not_on_page",
                    relative_path,
                    f"lastmod {value} for {location!r} is not a date the page shows",
                )
            )


def _validate_sitemap(
    site_root: Path,
    pages: dict[str, Page],
    config: Config,
    redirect_aliases: dict[str, str],
    findings: list[Finding],
) -> None:
    relative_path = config.sitemap_path
    root = _parse_sitemap(site_root / relative_path, relative_path, findings)
    if root is None:
        return
    lastmods: dict[str, str] = {}
    locations = _sitemap_locations(root, relative_path, findings, lastmods)
    _validate_sitemap_lastmods(site_root, pages, config, locations, lastmods, findings)
    for location, count in sorted(Counter(locations).items()):
        if count > 1:
            findings.append(
                Finding(
                    "sitemap.duplicate_url",
                    relative_path,
                    f"URL appears {count} times: {location}",
                )
            )
    actual = set(locations)
    expected = _expected_sitemap_urls(pages, config, redirect_aliases)
    required = _required_sitemap_urls(pages, config, redirect_aliases)
    for location in sorted(required - actual):
        findings.append(
            Finding("sitemap.missing_url", relative_path, f"missing canonical URL: {location}")
        )
    for location in sorted(actual - expected):
        findings.append(
            Finding("sitemap.unexpected_url", relative_path, f"unexpected URL: {location}")
        )


def _validate_robots(site_root: Path, config: Config, findings: list[Finding]) -> None:
    relative_path = config.robots_path
    path = site_root / relative_path
    if not path.is_file():
        findings.append(Finding("robots.missing", relative_path, "robots file is missing"))
        return
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        findings.append(
            Finding("robots.unreadable", relative_path, f"could not read robots file: {exc}")
        )
        return
    pointers = []
    for line in lines:
        directive, separator, value = line.partition(":")
        if separator and directive.strip().casefold() == "sitemap":
            pointers.append(value.strip())
    expected = _absolute(config, f"/{config.sitemap_path}")
    if pointers != [expected]:
        findings.append(
            Finding(
                "robots.sitemap_pointer",
                relative_path,
                f"expected exactly one sitemap pointer to {expected!r}",
            )
        )
    if _robots_blocks_site(lines):
        findings.append(
            Finding(
                "robots.disallow_all",
                relative_path,
                "robots.txt globally disallows the rendered site",
            )
        )


def _robots_blocks_site(lines: list[str]) -> bool:
    """Return whether effective wildcard-agent rules block the site root."""
    groups: list[tuple[set[str], list[tuple[bool, str]]]] = []
    agents: set[str] = set()
    rules: list[tuple[bool, str]] = []
    for raw_line in lines:
        line = raw_line.partition("#")[0].strip()
        directive, separator, value = line.partition(":")
        if not separator:
            continue
        directive = directive.strip().casefold()
        value = value.strip()
        if directive == "user-agent":
            if rules:
                groups.append((agents, rules))
                agents = set()
                rules = []
            agents.add(value.casefold())
            continue
        if directive in {"allow", "disallow"} and agents and value:
            rules.append((directive == "allow", value))
    if agents or rules:
        groups.append((agents, rules))

    wildcard_rules = [
        rule for group_agents, group_rules in groups if "*" in group_agents for rule in group_rules
    ]
    matches = [
        (_robots_rule_specificity(pattern), is_allow)
        for is_allow, pattern in wildcard_rules
        if _robots_rule_matches(pattern, "/")
    ]
    if not matches:
        return False
    most_specific = max(score for score, _ in matches)
    # At equal specificity, the less restrictive Allow rule wins.
    return not any(is_allow for score, is_allow in matches if score == most_specific)


def _robots_rule_matches(pattern: str, path: str) -> bool:
    anchored = pattern.endswith("$")
    core = pattern[:-1] if anchored else pattern
    expression = "^" + re.escape(core).replace(r"\*", ".*")
    if anchored:
        expression += "$"
    return re.search(expression, path) is not None


def _robots_rule_specificity(pattern: str) -> int:
    core = pattern[:-1] if pattern.endswith("$") else pattern
    return len(core.replace("*", ""))


def _validate_page(
    page: Page,
    pages: dict[str, Page],
    files: set[str],
    config: Config,
    redirect_aliases: dict[str, str],
    findings: list[Finding],
) -> None:
    is_redirect = page.public_path in redirect_aliases
    if is_redirect:
        _validate_redirect(
            page,
            redirect_aliases[page.public_path],
            config,
            pages,
            files,
            findings,
        )
    else:
        _validate_metadata(
            page,
            config,
            findings,
            require_h1=page.public_path not in config.canonical_aliases,
        )
        _validate_presentation(page, config, findings)
        # A redirect stub carries no robots meta even under a noindex path
        # (a moved brief, say): _validate_redirect reports one if it does.
        _validate_noindex(page, config, findings)
    json_ld_nodes, top_level_json_ld = _validate_json_ld(page, findings)
    _validate_json_ld_distributions(page, json_ld_nodes, config, files, findings)
    if not is_redirect:
        _validate_required_json_ld(page, top_level_json_ld, config, findings)
    for reference in page.misplaced_seo:
        findings.append(
            Finding(
                "html.seo_outside_head",
                page.relative_path,
                f"line {reference.line}: SEO {reference.value} element must be inside <head>",
            )
        )
    for identifier, count in sorted(page.ids.items()):
        if count > 1:
            findings.append(
                Finding(
                    "html.duplicate_id",
                    page.relative_path,
                    f"id {identifier!r} appears {count} times",
                )
            )
    for kind, references in (
        ("link", page.links),
        ("asset", page.assets),
        ("form", page.forms),
    ):
        for reference in references:
            _validate_reference(page, reference, kind, config, pages, files, findings)
    og_images = page.og.get("og:image", [])
    if len(og_images) == 1:
        _validate_reference(
            page, Reference(og_images[0], 0), "asset", config, pages, files, findings
        )


def _validate_presentation(page: Page, config: Config, findings: list[Finding]) -> None:
    """Measure what a rendered page shows: metadata length and heading outline.

    Length is a search-result concern, so a canonical alias and a noindex page
    are excluded, as they are from the sitemap and the duplicate-metadata
    check. The outline is a reading order rather than a search result, so a
    noindex page is measured; only the h1 expectation follows the alias
    exemption, because the app shell writes its h1 at runtime."""
    is_alias = page.public_path in config.canonical_aliases
    if not is_alias and not _page_is_noindex(page, config):
        _validate_metadata_lengths(page, config, findings)
    _validate_heading_levels(page, findings, expect_h1=not is_alias)


def _validate_noindex_patterns(
    pages: dict[str, Page], config: Config, findings: list[Finding]
) -> None:
    for pattern in config.noindex_path_patterns:
        if any(_matches_path_pattern(page.public_path, pattern) for page in pages.values()):
            continue
        findings.append(
            Finding(
                "noindex.pattern_unmatched",
                pattern,
                "configured noindex pattern matched no HTML pages",
            )
        )


def _validate_required_json_ld_patterns(
    pages: dict[str, Page], config: Config, findings: list[Finding]
) -> None:
    for pattern in config.required_json_ld_types:
        if any(_matches_path_pattern(page.public_path, pattern) for page in pages.values()):
            continue
        findings.append(
            Finding(
                "jsonld.pattern_unmatched",
                pattern,
                "configured required JSON-LD pattern matched no HTML pages",
            )
        )


def audit(site_root: Path, config: Config) -> tuple[list[Finding], dict[str, int]]:
    """Parse the rendered site once and return deterministic structural findings."""
    pages, files = _scan_pages(site_root)
    findings: list[Finding] = []
    if not pages:
        findings.append(Finding("site.no_html", ".", "site root contains no HTML files"))

    redirect_aliases = {
        **config.redirect_aliases,
        **_load_retained_redirects(site_root, config, findings),
    }
    _validate_alias_configuration(pages, files, config, redirect_aliases, findings)
    for page in pages.values():
        _validate_page(page, pages, files, config, redirect_aliases, findings)

    measured_pages = _validate_measurement(site_root, pages, files, config, findings)
    _validate_noindex_patterns(pages, config, findings)
    _validate_required_json_ld_patterns(pages, config, findings)
    _validate_duplicate_metadata(pages, config, redirect_aliases, findings)
    _validate_hreflang(pages, files, config, findings)
    _validate_sitemap(site_root, pages, config, redirect_aliases, findings)
    _validate_robots(site_root, config, findings)

    sorted_findings = sorted(set(findings))
    noindex_pages = sum(
        _page_is_noindex(page, config) and page.public_path not in redirect_aliases
        for page in pages.values()
    )
    canonical_aliases = sum(page.public_path in config.canonical_aliases for page in pages.values())
    redirect_alias_count = sum(page.public_path in redirect_aliases for page in pages.values())
    stats = {
        "canonical_aliases": canonical_aliases,
        "html_files": len(pages),
        "indexable_pages": (len(pages) - noindex_pages - redirect_alias_count - canonical_aliases),
        # Pages carrying exactly one measurement script, printed beside the
        # page count so the two numbers can be read off the same report: the
        # contract holds when they differ by exactly the redirect stubs.
        "measured_pages": measured_pages,
        "noindex_pages": noindex_pages,
        "redirect_aliases": sum(bool(page.refreshes) for page in pages.values()),
    }
    return sorted_findings, stats


def _report(
    status: str,
    findings: list[Finding],
    errors: list[dict[str, str]],
    stats: dict[str, int] | None = None,
) -> dict[str, Any]:
    counts = stats or {
        "canonical_aliases": 0,
        "html_files": 0,
        "indexable_pages": 0,
        "measured_pages": 0,
        "noindex_pages": 0,
        "redirect_aliases": 0,
    }
    return {
        "errors": errors,
        "findings": [
            {"code": item.code, "message": item.message, "path": item.path} for item in findings
        ],
        "schema_version": 1,
        "status": status,
        "summary": {
            **counts,
            "errors": len(errors),
            "findings": len(findings),
        },
    }


def _write_report(path: Path, report: dict[str, Any]) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"{json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False)}\n",
            encoding="utf-8",
        )
    except OSError as exc:
        print(f"Could not write SEO report: {exc}", file=sys.stderr)
        return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-root", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()

    try:
        config = load_config(args.config)
    except ConfigError as exc:
        report = _report("error", [], [{"code": "config.invalid", "message": str(exc)}])
        _write_report(args.report, report)
        print(f"SEO configuration error: {exc}", file=sys.stderr)
        return 2

    if not args.site_root.is_dir():
        message = f"site root does not exist or is not a directory: {args.site_root}"
        report = _report("error", [], [{"code": "site.invalid_root", "message": message}])
        _write_report(args.report, report)
        print(f"SEO site-root error: {message}", file=sys.stderr)
        return 2

    try:
        findings, stats = audit(args.site_root, config)
    except (OSError, UnicodeError) as exc:
        report = _report("error", [], [{"code": "site.unreadable", "message": str(exc)}])
        _write_report(args.report, report)
        print(f"SEO site-root error: {exc}", file=sys.stderr)
        return 2

    status = "fail" if findings else "pass"
    report = _report(status, findings, [], stats)
    if not _write_report(args.report, report):
        return 2
    if findings:
        print(f"Structural SEO checks failed ({len(findings)} findings).")
        # The report is a run artifact, and a failed deploy is read from its
        # log first. Name the findings here so the cause is on the page that
        # says the deploy stopped, capped so a broken build cannot flood it.
        for finding in findings[:LOGGED_FINDINGS]:
            print(f"  {finding.code}  {finding.path}: {finding.message}")
        if len(findings) > LOGGED_FINDINGS:
            print(f"  ... and {len(findings) - LOGGED_FINDINGS} more in the report.")
        return 1
    print(f"Structural SEO checks passed ({stats['html_files']} HTML files).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
