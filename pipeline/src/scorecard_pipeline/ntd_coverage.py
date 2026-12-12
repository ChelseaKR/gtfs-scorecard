"""Invert the NTD join: start from the reporter roster, not from a feed.

`ntd_crosswalk` populates an `ntd_id` outward from a feed we already track, so
the population it can describe is closed by construction. A reporter with no
feed in any catalog can never enter that crosswalk, and therefore can never be
counted. The question a Caltrans district liaison or an FTA reviewer actually
asks -- which reporters obligated to publish GTFS have nothing discoverable at
all -- is unreachable from that direction.

This module runs the join the other way. The left side is FTA's own reporter
roster (NTD Annual Database, Agency Information). The right side is every open
feed registry we can read: this project's registry, the Transitland Atlas, and
the Mobility Database, and then FTA's own table of the GTFS links agencies
report to it (the NTD GTFS weblinks dataset), joined by NTD ID. Each reporter is
placed in exactly one match tier, and the tiers are ordered by how much the
evidence is worth, so a reader can draw the line wherever they trust it and
read a different number.

The FTA link table is the last strong tier on purpose. It is consulted only for
a reporter the three catalogs could not place, so adding it moved no reporter
out of any existing tier; it only drained the two unmatched tiers. Until it was
read (2026-10-23) the page said 473 to 641 reporters had "no feed discoverable
in any open catalog this site reads", which was literally true and materially
misleading: 438 of the 473 had told FTA where their feed is.

Three things this deliberately does not do.

It does not grade anyone. A reporter with no link reported to FTA and no
catalog match is reported as a gap in what these sources can see, never as a
zero and never as a finding about the agency. The fix may belong to FTA's own
crosswalk, to a catalog, or to us.

It does not fetch or validate a link. A GTFS link in FTA's table is
self-reported by the agency; the tier records that the agency told FTA where
its feed is, not that the feed is current or valid.

It does not guess. Where the evidence is a name that merely shares a token, the
tier says so and the number is reported twice: once counting weak matches as
matches, once not. The distance between those two numbers is the honest width of
the measurement, and it is wide.

It does not mix units. Every count here is a count of NTD reporters. The
registry counts feed records, which is a different unit -- regional feeds, modal
variants, and retired aliases are separate records for one operator -- and the
two must never be added or compared as though they were the same thing.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .ntd_crosswalk import normalize_name

# NTD mode codes that describe scheduled, route-based service. The RY2023 D-10
# requirement applies to reporters operating fixed-route or deviated-fixed-route
# service, so these are the modes that put a reporter in scope.
#
# Deviated fixed route has no distinct NTD mode code -- agencies report it under
# Bus (MB) or, when the deviation dominates, under Demand Response (DR). DR and
# Vanpool (VP) are therefore excluded, which makes the in-scope population a
# lower bound rather than an exact census. Say so wherever the count is used.
FIXED_ROUTE_MODES = frozenset(
    {
        "AR",  # Alaska Railroad
        "CB",  # Commuter Bus
        "CC",  # Cable Car
        "CR",  # Commuter Rail
        "FB",  # Ferryboat
        "HR",  # Heavy Rail
        "IP",  # Inclined Plane
        "LR",  # Light Rail
        "MB",  # Bus
        "MG",  # Monorail / Automated Guideway
        "PB",  # Publico
        "RB",  # Bus Rapid Transit
        "SR",  # Streetcar Rail
        "TB",  # Trolleybus
        "TR",  # Aerial Tramway
        "YR",  # Hybrid Rail
    }
)

# NTD reports Puerto Rico and the territories as states. Registry records for
# them carry their own ISO country code, so a join scoped to country == "US"
# silently drops every territorial reporter.
US_AND_TERRITORY_CODES = frozenset({"US", "PR", "VI", "GU", "AS", "MP"})

# Match tiers, strongest first. `strong` tiers rest on an identifier or an exact
# name within one state; the rest are heuristics that a human should confirm.
#
# `ntd_weblink_ntd_id` is the last strong tier: a reporter lands there only when
# none of the three catalogs placed it, so the eight catalog tiers count exactly
# what they counted before the FTA link table was read.
WEBLINK_TIER = "ntd_weblink_ntd_id"
TIER_ORDER = (
    "registry_ntd_id",
    "registry_name_exact",
    "registry_domain",
    "registry_name_fuzzy",
    "atlas_ntd_id",
    "catalog_name_exact",
    "catalog_domain",
    "catalog_name_fuzzy",
    WEBLINK_TIER,
    "weak_shared_token",
    "no_candidate",
)
STRONG_TIERS = frozenset(
    {
        "registry_ntd_id",
        "registry_name_exact",
        "registry_domain",
        "registry_name_fuzzy",
        "atlas_ntd_id",
        "catalog_name_exact",
        "catalog_domain",
        "catalog_name_fuzzy",
        WEBLINK_TIER,
    }
)
#: The two tiers the FTA link table can drain. A reporter in any other tier was
#: already placed by a catalog and keeps that placement.
UNMATCHED_TIERS = frozenset({"weak_shared_token", "no_candidate"})
#: The FTA link table's own name on the page and in the snapshot.
WEBLINK_SOURCE_LABEL = "fta-ntd-gtfs-weblinks"
WEBLINK_SOURCE_NAME = "FTA NTD GTFS weblinks (Socrata dataset 2u7n-ub22)"

# Copy shared by every surface that prints the range (/ntd/ and the home page).
# Held here so the two can be tested equal rather than drifting apart.
#: The home-page figure label for the range.
NO_LINK_NO_MATCH_LABEL = (
    "NTD reporters with no GTFS link reported to FTA and no feed found in an open catalog"
)
#: Why the range has two ends.
RANGE_CAVEAT = (
    "The low end counts a shared rare word in an agency name as a catalog match; "
    "the high end does not. The gap between them is how wide a name-based join is, "
    "and it is stated rather than averaged away."
)
#: What a reporter in the range is, and is not.
ABSENCE_CAVEAT = (
    "A reporter with no link and no catalog match is a limit of what these sources "
    "can see, not a finding about that agency"
)
#: What a link in FTA's table is, and is not.
FTA_LINK_CAVEAT = (
    "A GTFS link in FTA's NTD data is self-reported by the agency and is not fetched "
    "or validated by this project."
)
TRACKED_BY_US_TIERS = frozenset(
    {
        "registry_ntd_id",
        "registry_name_exact",
        "registry_domain",
        "registry_name_fuzzy",
    }
)
#: Strong tiers resting on a catalog other than our own registry. The FTA link
#: table is a different kind of evidence (an agency's own pointer, not a catalog
#: entry), so it is counted on its own row, never folded into this one.
CATALOG_TIERS = STRONG_TIERS - TRACKED_BY_US_TIERS - {WEBLINK_TIER}

# Two names match loosely when this much of their combined distinctive
# vocabulary is shared. 0.6 keeps "Spokane Transit Authority" against "Spokane
# Transit" and rejects "Valley Transit" against "Antelope Valley Transit".
FUZZY_NAME_THRESHOLD = 0.6

# A host serving feeds for more than this many records is a vendor or archive,
# not an agency's own domain, so a domain match through it proves nothing.
SHARED_HOST_RECORDS = 3

# A token has to be at least this long, and rare enough in one state, before a
# bare token overlap is worth surfacing even as weak evidence.
MIN_TOKEN_LENGTH = 4
MAX_TOKEN_RECORDS = 3

_URL_HOST = re.compile(r"^[a-z][a-z0-9+.-]*://([^/]+)")


def registrable_host(url: str) -> str:
    """The last two labels of a URL's host, lowercased, or "" if there is none.

    Deliberately naive about public suffixes: a two-label reduction folds
    `gtfs.muni.org` and `www.muni.org` together, which is the point, and the
    shared-host filter removes the cases where that folding would over-match.
    """
    match = _URL_HOST.match(url.strip().lower())
    if match is None:
        return ""
    host = match.group(1).split(":")[0].strip(".")
    labels = [label for label in host.split(".") if label]
    if not labels:
        return ""
    return ".".join(labels[-2:]) if len(labels) >= 2 else labels[0]


def name_tokens(name: str) -> frozenset[str]:
    """Distinctive tokens of an operator name, boilerplate already dropped."""
    normalized = normalize_name(name)
    return frozenset(normalized.split()) if normalized else frozenset()


@dataclass(frozen=True)
class FeedRecord:
    """One catalog entry, reduced to what the join can actually use."""

    key: str
    state: str  # two-letter US state or territory code, "" when unknown
    name: str
    urls: tuple[str, ...] = ()


@dataclass(frozen=True)
class Reporter:
    """One NTD reporter from the Agency Information roster."""

    ntd_id: str
    name: str
    dba: str
    state: str
    reporter_type: str
    organization_type: str
    url: str

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(n for n in (self.name, self.dba) if n)


@dataclass(frozen=True)
class Match:
    """Where a reporter was found, and on what evidence."""

    tier: str
    evidence: str


class CatalogIndex:
    """Name, domain, and token views of one catalog, built once and reused."""

    def __init__(self, records: list[FeedRecord], *, label: str) -> None:
        self.label = label
        self._exact: dict[tuple[str, str], list[str]] = defaultdict(list)
        self._tokens: dict[str, list[tuple[str, frozenset[str]]]] = defaultdict(list)
        self._token_counts: dict[str, Counter[str]] = defaultdict(Counter)
        self._domains: dict[str, set[str]] = defaultdict(set)
        for record in records:
            normalized = normalize_name(record.name)
            if normalized:
                self._exact[(record.state, normalized)].append(record.key)
            tokens = name_tokens(record.name)
            if tokens:
                self._tokens[record.state].append((record.key, tokens))
                self._token_counts[record.state].update(tokens)
            for url in record.urls:
                host = registrable_host(url)
                if host:
                    self._domains[host].add(record.key)
        self._shared_hosts = {
            host for host, keys in self._domains.items() if len(keys) > SHARED_HOST_RECORDS
        }

    @property
    def shared_hosts(self) -> frozenset[str]:
        """Hosts serving too many records to identify any one of them."""
        return frozenset(self._shared_hosts)

    def exact_name(self, reporter: Reporter) -> str | None:
        for name in reporter.names:
            normalized = normalize_name(name)
            if normalized:
                keys = self._exact.get((reporter.state, normalized))
                if keys:
                    return ",".join(sorted(keys))
        return None

    def domain(self, reporter: Reporter) -> str | None:
        host = registrable_host(reporter.url)
        if not host or host in self._shared_hosts:
            return None
        keys = self._domains.get(host)
        return ",".join(sorted(keys)) if keys else None

    def fuzzy_name(self, reporter: Reporter) -> str | None:
        wanted: set[str] = set()
        for name in reporter.names:
            wanted |= name_tokens(name)
        if not wanted:
            return None
        best: tuple[str, float] | None = None
        for key, tokens in self._tokens.get(reporter.state, ()):
            union = wanted | tokens
            score = len(wanted & tokens) / len(union) if union else 0.0
            if score >= FUZZY_NAME_THRESHOLD and (best is None or score > best[1]):
                best = (key, score)
        return f"{best[0]} (jaccard {best[1]:.2f})" if best else None

    def shared_token(self, reporter: Reporter) -> str | None:
        """Weak evidence: a long, locally rare token both names carry.

        This is where "Sitka Tribe of Alaska" finds "RIDE Sitka". It is also
        where a placename shared by two unrelated operators produces a wrong
        candidate, which is why it is reported as its own tier and never folded
        into the strong count.
        """
        wanted: set[str] = set()
        for name in reporter.names:
            wanted |= name_tokens(name)
        counts = self._token_counts.get(reporter.state, Counter())
        rare = {
            token
            for token in wanted
            if len(token) >= MIN_TOKEN_LENGTH and 1 <= counts.get(token, 0) <= MAX_TOKEN_RECORDS
        }
        if not rare:
            return None
        keys = sorted(
            {key for key, tokens in self._tokens.get(reporter.state, ()) if tokens & rare}
        )
        return ",".join(keys) if keys else None


def obligated_reporters(
    roster: list[dict[str, str]],
    service_by_mode: list[dict[str, str]],
    *,
    report_year: str,
) -> list[Reporter]:
    """Roster rows for reporters running at least one fixed-route mode.

    `roster` is the Agency Information table and `service_by_mode` is the
    Service (by Mode) table; both are keyed by the five-character NTD ID, which
    is a zero-padded string and sometimes alphanumeric ("A0015", "03R06"). It is
    never an integer. A roster carrying several rows for one ID (division and
    department rows) contributes the first row only.
    """
    in_scope = {
        row.get("NTD ID", "").strip()
        for row in service_by_mode
        if row.get("Report Year", "").strip() == report_year
        and row.get("Mode", "").strip() in FIXED_ROUTE_MODES
    }
    in_scope.discard("")
    seen: set[str] = set()
    out: list[Reporter] = []
    for row in roster:
        ntd_id = row.get("NTD ID", "").strip()
        if ntd_id not in in_scope or ntd_id in seen:
            continue
        seen.add(ntd_id)
        out.append(
            Reporter(
                ntd_id=ntd_id,
                name=row.get("Agency Name", "").strip(),
                dba=row.get("Doing Business As", "").strip(),
                state=row.get("State", "").strip().upper(),
                reporter_type=row.get("Reporter Type", "").strip(),
                organization_type=row.get("Organization Type", "").strip(),
                url=row.get("URL", "").strip(),
            )
        )
    return sorted(out, key=lambda r: r.ntd_id)


def classify(
    reporter: Reporter,
    *,
    registry_by_ntd_id: dict[str, list[str]],
    registry: CatalogIndex,
    atlas_ntd_ids: frozenset[str],
    catalog: CatalogIndex,
    weblink_ntd_ids: frozenset[str] = frozenset(),
) -> Match:
    """Place one reporter in the strongest tier its evidence supports.

    `weblink_ntd_ids` is the set of NTD IDs that report a GTFS link to FTA. It is
    read after every catalog tier and before the weak name tier, so it can only
    move a reporter the catalogs did not place.
    """
    keys = registry_by_ntd_id.get(reporter.ntd_id)
    if keys:
        return Match("registry_ntd_id", "registry:" + ",".join(sorted(keys)))
    for tier, found in (
        ("registry_name_exact", registry.exact_name(reporter)),
        ("registry_domain", registry.domain(reporter)),
        ("registry_name_fuzzy", registry.fuzzy_name(reporter)),
    ):
        if found:
            return Match(tier, "registry:" + found)
    if reporter.ntd_id in atlas_ntd_ids:
        return Match("atlas_ntd_id", "transitland-atlas")
    for tier, found in (
        ("catalog_name_exact", catalog.exact_name(reporter)),
        ("catalog_domain", catalog.domain(reporter)),
        ("catalog_name_fuzzy", catalog.fuzzy_name(reporter)),
    ):
        if found:
            return Match(tier, f"{catalog.label}:{found}")
    if reporter.ntd_id in weblink_ntd_ids:
        return Match(WEBLINK_TIER, WEBLINK_SOURCE_LABEL)
    for source in (registry, catalog):
        found = source.shared_token(reporter)
        if found:
            return Match("weak_shared_token", f"{source.label}:{found}")
    return Match("no_candidate", "")


def atlas_ntd_ids_with_a_feed(docs: list[dict[str, Any]]) -> frozenset[str]:
    """NTD IDs the Transitland Atlas ties to an operator that has a static feed.

    Unlike `ntd_crosswalk.build_index`, a comma-joined `us_ntd_id` tag is split
    rather than dropped. Dropping it is right when stamping one ID onto one feed
    record; here the question is only whether SOME feed exists for a reporter,
    and every ID in a joint tag has one.
    """
    feed_urls: dict[str, str] = {}
    for doc in docs:
        for feed in doc.get("feeds", []) or []:
            osid = feed.get("id")
            static = (feed.get("urls") or {}).get("static_current")
            if osid and static:
                feed_urls[str(osid)] = str(static)
    found: set[str] = set()
    for doc in docs:
        for operator in doc.get("operators", []) or []:
            raw = str((operator.get("tags") or {}).get("us_ntd_id") or "").strip()
            if not raw:
                continue
            associated = operator.get("associated_feeds", []) or []
            if not any(feed_urls.get(str(a.get("feed_onestop_id"))) for a in associated):
                continue
            for piece in raw.replace(";", ",").split(","):
                if piece.strip():
                    found.add(piece.strip())
    return frozenset(found)


def has_link(value: str) -> bool:
    """A Weblink cell carries a link when it is not blank.

    Deliberately no further test. The cell is what the agency told FTA; whether
    it is a zip, a landing page, or an API endpoint, and whether it is live, is
    not this module's business and nothing here fetches it.
    """
    return bool(value and value.strip())


def weblink_ntd_ids(rows: list[dict[str, str]]) -> frozenset[str]:
    """NTD IDs with at least one non-blank Weblink in FTA's NTD GTFS weblinks table.

    Exact string match on the five-character NTD ID, no name matching. The rules
    for the awkward rows are fixed here so a re-run cannot change them quietly:

    * a Waived row that still carries a link counts as linked. The waiver excuses
      the agency from the requirement; it does not erase a pointer the agency gave
      FTA. (Two RY2024 reporters hang on this; the strict alternative would
      raise the low end of the range from 35 to 37.)
    * a row whose Certification Flag is false or blank counts too. The flag says
      whether the agency certified its submission, not whether a link exists.
    * a link to a page rather than a zip or a GTFS URL counts. The value is
      whatever the agency typed.
    * a blank link never counts, with or without a written justification: a
      justification is an agency saying why it has no link, which is a stated
      absence and stays one.

    The table has no report-year column (Date Validated is 2025 or 2026), so the
    IDs are joined against the RY2024 reporters on identity alone.
    """
    return frozenset(
        row["NTD ID"].strip()
        for row in rows
        if row.get("NTD ID", "").strip() and has_link(row.get("Weblink", ""))
    )


def weblink_edge_cases(rows: list[dict[str, str]], ids: frozenset[str]) -> dict[str, int]:
    """How many linked reporters rest on each awkward kind of row.

    Informational: these counts are published beside the snapshot so a reader
    can see what the rules in `weblink_ntd_ids` decided, and nothing branches on
    them. Counted from the link text only; no link is opened.
    """
    by_id: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        ntd_id = row.get("NTD ID", "").strip()
        if ntd_id in ids and has_link(row.get("Weblink", "")):
            by_id[ntd_id].append(row)

    def is_true(value: str) -> bool:
        return value.strip().lower() == "true"

    def feed_like(link: str) -> bool:
        lowered = link.strip().lower()
        return urlsplit(lowered).path.endswith(".zip") or "gtfs" in lowered

    return {
        "linked_only_on_waived_rows": sum(
            1 for linked in by_id.values() if all(is_true(r.get("Waived", "")) for r in linked)
        ),
        "linked_only_on_uncertified_rows": sum(
            1
            for linked in by_id.values()
            if not any(is_true(r.get("Certification Flag", "")) for r in linked)
        ),
        "linked_only_to_a_page": sum(
            1 for linked in by_id.values() if not any(feed_like(r["Weblink"]) for r in linked)
        ),
    }


@dataclass(frozen=True)
class Coverage:
    """The counts, with the weak tier kept separable on purpose."""

    report_year: str
    obligated: int
    by_tier: dict[str, int] = field(default_factory=dict)

    @property
    def tracked_by_registry(self) -> int:
        return sum(self.by_tier.get(tier, 0) for tier in TRACKED_BY_US_TIERS)

    @property
    def discoverable_elsewhere(self) -> int:
        return sum(self.by_tier.get(tier, 0) for tier in CATALOG_TIERS)

    @property
    def reported_to_fta(self) -> int:
        return self.by_tier.get(WEBLINK_TIER, 0)

    @property
    def no_candidate_strict(self) -> int:
        """Counting only strong evidence as a match: the upper bound."""
        return self.obligated - sum(self.by_tier.get(tier, 0) for tier in STRONG_TIERS)

    @property
    def no_candidate_lenient(self) -> int:
        """Counting weak name overlap as a match too: the lower bound."""
        return self.by_tier.get("no_candidate", 0)


def summarize(matches: list[Match], *, report_year: str, obligated: int) -> Coverage:
    counts = Counter(match.tier for match in matches)
    return Coverage(
        report_year=report_year,
        obligated=obligated,
        by_tier={tier: counts.get(tier, 0) for tier in TIER_ORDER},
    )


# --- publishing the committed snapshot ---------------------------------------

#: Where the committed reporter-coverage snapshot lives, and the unit it must
#: declare. `data/ntd/PROVENANCE.md` records the sources, their retrieval date
#: and their terms.
SNAPSHOT_NAME = "reporter-coverage-ry2024.json"

#: The only unit these counts may carry. The registry counts feed records, which
#: is a different unit, and the two must never be added or compared as though
#: they were the same thing.
REPORTER_UNIT = "ntd_reporters"


def snapshot_path() -> Path:
    """The committed snapshot's path under the repository root."""
    from .config import repo_root

    return repo_root() / "data" / "ntd" / SNAPSHOT_NAME


def published_reporter_coverage(path: Path | None = None) -> dict[str, Any] | None:
    """The committed reporter counts, or None when they cannot be trusted.

    Fails closed on every disagreement rather than publishing a number that
    does not reconcile:

    * a missing or unreadable snapshot publishes nothing;
    * a snapshot that does not declare `unit: ntd_reporters` publishes nothing,
      so a feed-record count can never be rendered under a reporter label;
    * tier counts that do not sum to the stated obligated population publish
      nothing, because then no denominator on the page would be the real one.

    Returning None is the honest outcome: the page keeps its existing
    tracked-feed measurement and says nothing about reporters at all.
    """
    source = path if path is not None else snapshot_path()
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict) or payload.get("unit") != REPORTER_UNIT:
        return None

    obligated = payload.get("obligated_reporters")
    by_tier = payload.get("by_tier")
    if not _is_count(obligated) or not isinstance(by_tier, dict):
        return None
    if sorted(by_tier) != sorted(TIER_ORDER):
        return None
    if not all(_is_count(count) for count in by_tier.values()):
        return None
    if sum(by_tier.values()) != obligated:
        return None

    # The section dates its own denominator -- "Report Year {year}, retrieved
    # {date}" -- and that sentence is what lets a reader judge how old the 1,253
    # is. Rendered from an absent field it reads "Report Year , retrieved ",
    # which is a provenance claim with nothing behind it sitting beside real
    # counts. Same rule as the tiers: if the snapshot cannot say when it is
    # from, the section does not render.
    report_year = str(payload.get("report_year") or "").strip()
    retrieved_utc = str(payload.get("retrieved_utc") or "").strip()
    if not report_year or len(retrieved_utc) < len("YYYY-MM-DD"):
        return None

    # Whether the FTA link table was read for this snapshot. A snapshot that
    # counts reporters in the link tier without saying it read the table, or that
    # says it did not read it and still counts some, contradicts itself, and
    # publishes nothing. When the table was not read the page says so; it never
    # quietly falls back to the older, wider range as though nothing were missing.
    fta = payload.get("fta_weblinks")
    fta = fta if isinstance(fta, dict) else {}
    fta_read = fta.get("read") is True
    in_link_tier = by_tier[WEBLINK_TIER]
    if (in_link_tier > 0 and not fta_read) or (fta_read and not fta.get("retrieved")):
        return None

    tracked = sum(by_tier[tier] for tier in TRACKED_BY_US_TIERS)
    elsewhere = sum(by_tier[tier] for tier in CATALOG_TIERS)
    return {
        "unit": REPORTER_UNIT,
        "report_year": report_year,
        "retrieved_utc": retrieved_utc,
        "obligated_reporters": obligated,
        "tracked_by_registry": tracked,
        "discoverable_elsewhere": elsewhere,
        # Reporters whose agency told FTA where its feed is, and that no catalog
        # placed. Self-reported: not fetched, not validated, not scored.
        "fta_link_reported": in_link_tier,
        "fta_links_read": fta_read,
        "fta_links_retrieved": str(fta.get("retrieved") or "") if fta_read else "",
        # The two ends of the same honest range: the low end counts a shared
        # rare word as a catalog match, the high end does not. The distance
        # between them is the width of a name-based join, and it is wide. Each
        # end is a reporter with no link reported to FTA AND no catalog match
        # when the link table was read, and with no catalog match alone when it
        # was not (`fta_links_read` says which).
        "no_discoverable_feed_low": by_tier["no_candidate"],
        "no_discoverable_feed_high": obligated - sum(by_tier[tier] for tier in STRONG_TIERS),
        "needs_human_review": by_tier["weak_shared_token"],
        "by_tier": dict(by_tier),
    }


def rebase_on_weblinks(
    rows: list[dict[str, str]],
    linked_ids: frozenset[str] | None,
) -> list[dict[str, str]]:
    """Re-place reporters from the committed per-reporter rows, offline.

    `rows` are the rows of `reporter-coverage-ry2024.csv`. Each carries
    `tier_without_fta_link`, the tier the three catalogs gave it, so this can be
    run in either direction without touching the network or the other four
    sources: with `linked_ids` it moves unmatched reporters that report a link to
    the link tier; with `None` it puts every reporter back where the catalogs
    left it. Only a reporter the catalogs did not place (weak or no candidate)
    can move, so no existing tier count changes.
    """
    out: list[dict[str, str]] = []
    for row in rows:
        base_tier = row.get("tier_without_fta_link") or row["match_tier"]
        base_evidence = row.get("evidence_without_fta_link")
        if base_evidence is None:
            base_evidence = row["match_evidence"]
        placed = dict(row, tier_without_fta_link=base_tier, evidence_without_fta_link=base_evidence)
        if base_tier in UNMATCHED_TIERS and linked_ids is not None and row["ntd_id"] in linked_ids:
            placed["match_tier"], placed["match_evidence"] = WEBLINK_TIER, WEBLINK_SOURCE_LABEL
        else:
            placed["match_tier"], placed["match_evidence"] = base_tier, base_evidence
        out.append(placed)
    return out


def rebase_snapshot(
    csv_rows: list[dict[str, str]],
    snapshot: dict[str, Any],
    weblink_rows: list[dict[str, str]] | None,
    *,
    weblink_meta: dict[str, Any] | None = None,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """Recompute the committed snapshot with, or without, the FTA link table.

    Offline: the other four sources are not read again, so their hashes and
    counts stay exactly as committed. `weblink_rows` None means the table is
    missing; the snapshot then records `fta_weblinks.read = false`, every tier
    count goes back to what the three catalogs gave, and the page says the
    source was not read.
    """
    linked = weblink_ntd_ids(weblink_rows) if weblink_rows is not None else None
    rows = rebase_on_weblinks(csv_rows, linked)
    counts = Counter(row["match_tier"] for row in rows)
    by_tier = {tier: counts.get(tier, 0) for tier in TIER_ORDER}
    obligated = len(rows)
    strong = sum(by_tier[tier] for tier in STRONG_TIERS)
    out = dict(snapshot)
    out["obligated_reporters"] = obligated
    out["by_tier"] = by_tier
    out["tracked_by_registry"] = sum(by_tier[t] for t in TRACKED_BY_US_TIERS)
    out["discoverable_elsewhere"] = sum(by_tier[t] for t in CATALOG_TIERS)
    out["no_candidate_strict"] = obligated - strong
    out["no_candidate_lenient"] = by_tier["no_candidate"]
    unmatched = [r for r in rows if r["match_tier"] == "no_candidate"]
    out["unmatched_by_state"] = dict(Counter(r["state"] for r in unmatched).most_common())
    out["unmatched_by_reporter_type"] = dict(
        Counter(r["reporter_type"] for r in unmatched).most_common()
    )
    out["unmatched_by_organization_type"] = dict(
        Counter(r["organization_type"] for r in unmatched).most_common()
    )
    sources = [s for s in snapshot.get("sources", []) if s.get("name") != WEBLINK_SOURCE_NAME]
    if weblink_rows is None or linked is None:
        out["fta_weblinks"] = {"read": False}
    else:
        meta = dict(weblink_meta or {})
        placed = frozenset(r["ntd_id"] for r in rows if r["match_tier"] == WEBLINK_TIER)
        meta.update(
            {
                "read": True,
                "rows": len(weblink_rows),
                "distinct_ntd_ids": len(
                    {r["NTD ID"].strip() for r in weblink_rows if r.get("NTD ID", "").strip()}
                ),
                "ntd_ids_with_a_link": len(linked),
                "reporters_in_link_tier": len(placed),
                "edge_cases_in_link_tier": weblink_edge_cases(weblink_rows, placed),
                "has_report_year_column": False,
                "rule_waived_row_with_a_link": "counted as linked",
            }
        )
        out["fta_weblinks"] = meta
        sources.append(
            {
                "name": WEBLINK_SOURCE_NAME,
                "url": meta.get("url", ""),
                "sha256": meta.get("sha256", ""),
                "rows": len(weblink_rows),
                "retrieved": meta.get("retrieved", ""),
                "license": (
                    "Public domain (US Government work); attribution: "
                    "Federal Transit Administration"
                ),
            }
        )
    out["sources"] = sources
    return rows, out


def _is_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


# --- Per-state reporter worklists -------------------------------------------
#
# The national section says how many reporters sit in each match tier. A state
# program asks the same question about its own list: of the reporters in this
# state, which already match a feed someone can read, and which are only known
# through the link the agency reported to FTA. The committed CSV holds one row
# per reporter with its tier, so the state view is a regrouping of evidence that
# is already published, never a new measurement.

#: The row-level snapshot beside the counts file.
ROWS_NAME = "reporter-coverage-ry2024.csv"

#: USPS abbreviation -> the state name the site's state pages are keyed by. The
#: four smaller territories on FTA's roster (AS, GU, MP, VI) have no state page
#: and are deliberately absent.
US_STATE_NAMES = {
    "AL": "Alabama",
    "AK": "Alaska",
    "AZ": "Arizona",
    "AR": "Arkansas",
    "CA": "California",
    "CO": "Colorado",
    "CT": "Connecticut",
    "DE": "Delaware",
    "DC": "District of Columbia",
    "FL": "Florida",
    "GA": "Georgia",
    "HI": "Hawaii",
    "ID": "Idaho",
    "IL": "Illinois",
    "IN": "Indiana",
    "IA": "Iowa",
    "KS": "Kansas",
    "KY": "Kentucky",
    "LA": "Louisiana",
    "ME": "Maine",
    "MD": "Maryland",
    "MA": "Massachusetts",
    "MI": "Michigan",
    "MN": "Minnesota",
    "MS": "Mississippi",
    "MO": "Missouri",
    "MT": "Montana",
    "NE": "Nebraska",
    "NV": "Nevada",
    "NH": "New Hampshire",
    "NJ": "New Jersey",
    "NM": "New Mexico",
    "NY": "New York",
    "NC": "North Carolina",
    "ND": "North Dakota",
    "OH": "Ohio",
    "OK": "Oklahoma",
    "OR": "Oregon",
    "PA": "Pennsylvania",
    "PR": "Puerto Rico",
    "RI": "Rhode Island",
    "SC": "South Carolina",
    "SD": "South Dakota",
    "TN": "Tennessee",
    "TX": "Texas",
    "UT": "Utah",
    "VT": "Vermont",
    "VA": "Virginia",
    "WA": "Washington",
    "WV": "West Virginia",
    "WI": "Wisconsin",
    "WY": "Wyoming",
}

#: Reader-facing status keys, in the order a state table lists them.
REPORTER_STATUS_ORDER = ("tracked", "elsewhere", "fta_link", "review", "none")
#: Plain-language label per status. "Has no feed" is never one of them.
REPORTER_STATUS_LABELS = {
    "tracked": "Matched to a feed this site tracks",
    "elsewhere": "Feed found in another open catalog",
    "fta_link": "GTFS link reported to FTA, not matched to a catalog",
    "review": "Name overlap only, needs a human",
    "none": "No GTFS link reported and no candidate in the catalogs read",
}
#: Reporter types in the order the state table's columns use.
REPORTER_TYPE_ORDER = ("Full Reporter", "Reduced Reporter", "Rural Reporter")
#: The types the shapes.txt requirement first reaches in Report Year 2026.
RY2026_REPORTER_TYPES = frozenset({"Reduced Reporter", "Rural Reporter"})


def reporter_status(tier: str) -> str:
    """The reader-facing status a match tier belongs to."""
    if tier in TRACKED_BY_US_TIERS:
        return "tracked"
    if tier in CATALOG_TIERS:
        return "elsewhere"
    if tier == WEBLINK_TIER:
        return "fta_link"
    if tier == "weak_shared_token":
        return "review"
    return "none"


@dataclass(frozen=True)
class StateReporter:
    """One NTD reporter on a state's worklist, with the tier the join gave it."""

    ntd_id: str
    name: str
    doing_business_as: str
    reporter_type: str
    tier: str

    @property
    def status(self) -> str:
        return reporter_status(self.tier)


def rows_path() -> Path:
    """The committed row-level snapshot's path under the repository root."""
    return snapshot_path().with_name(ROWS_NAME)


def state_reporters(
    rows: Path | None = None, snapshot: Path | None = None
) -> dict[str, list[StateReporter]] | None:
    """Reporters grouped by state name, or None when the rows cannot be trusted.

    Fails closed in the same way the national counts do. The rows are published
    only when the counts file passes its own checks and the rows reproduce it
    exactly: the same number of reporters, in the same tiers. A rows file that
    drifted from the counts would put one denominator on /ntd/ and another on a
    state page, and neither reader could tell which was real.

    A row whose state is not a known abbreviation is left out of every state
    rather than grouped under a guessed one.
    """
    coverage = published_reporter_coverage(snapshot)
    if coverage is None:
        return None
    source = rows if rows is not None else rows_path()
    try:
        with source.open(encoding="utf-8", newline="") as handle:
            raw = list(csv.DictReader(handle))
    except (OSError, csv.Error, UnicodeDecodeError):
        return None
    tiers = Counter(str(row.get("match_tier") or "") for row in raw)
    expected = {tier: count for tier, count in coverage["by_tier"].items() if count}
    if len(raw) != coverage["obligated_reporters"] or dict(tiers) != expected:
        return None

    grouped: dict[str, list[StateReporter]] = defaultdict(list)
    for row in raw:
        state = US_STATE_NAMES.get(str(row.get("state") or "").strip().upper())
        if state is None:
            continue
        grouped[state].append(
            StateReporter(
                ntd_id=str(row.get("ntd_id") or "").strip(),
                name=str(row.get("agency_name") or "").strip(),
                doing_business_as=str(row.get("doing_business_as") or "").strip(),
                reporter_type=str(row.get("reporter_type") or "").strip(),
                tier=str(row.get("match_tier") or ""),
            )
        )
    return {
        state: sorted(reporters, key=lambda r: (r.name.lower(), r.ntd_id))
        for state, reporters in sorted(grouped.items())
    }


def state_reporter_counts(reporters: list[StateReporter]) -> dict[str, dict[str, int]]:
    """Status -> reporter type -> count, with every status and type present."""
    counts = {status: dict.fromkeys(REPORTER_TYPE_ORDER, 0) for status in REPORTER_STATUS_ORDER}
    for reporter in reporters:
        by_type = counts[reporter.status]
        if reporter.reporter_type in by_type:
            by_type[reporter.reporter_type] += 1
    return counts


def state_reporter_csv(reporters: list[StateReporter], *, report_year: str) -> str:
    """The state worklist as CSV: one row per reporter and its match status.

    The status column carries the same plain-language label the page prints, so
    a program reading the file offline sees "no candidate in the catalogs read"
    and not a bare tier code that could be taken for a finding.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(
        [
            "ntd_id",
            "agency_name",
            "doing_business_as",
            "reporter_type",
            "match_status",
            "report_year",
        ]
    )
    for reporter in reporters:
        writer.writerow(
            [
                reporter.ntd_id,
                reporter.name,
                reporter.doing_business_as,
                reporter.reporter_type,
                REPORTER_STATUS_LABELS[reporter.status],
                report_year,
            ]
        )
    return buffer.getvalue()
