"""Corpus coverage, pulse, map, routes, NTD, equity, adoption, realtime,
problems, and national trend static page renderers.

Extracted from render_site.py to keep cross-agency observatory views modular.
"""

from __future__ import annotations

# ruff: noqa: E501
import csv
import datetime as dt
import io
import itertools
import json
import math
from collections import Counter
from collections.abc import Callable
from typing import Any, Final

from .findings_national import plain_language_coverage
from .location import country_name
from .ntd import MIN_STATE_PAGE_FEEDS, StateFeedRow, state_slug
from .ntd import state_pages as ntd_state_pages
from .ntd_coverage import (
    ABSENCE_CAVEAT as NTD_ABSENCE_CAVEAT,
)
from .ntd_coverage import (
    FTA_LINK_CAVEAT as NTD_FTA_LINK_CAVEAT,
)
from .ntd_coverage import (
    RANGE_CAVEAT as NTD_RANGE_CAVEAT,
)
from .ntd_coverage import (
    REPORTER_STATUS_LABELS,
    REPORTER_STATUS_ORDER,
    REPORTER_TYPE_ORDER,
    RY2026_REPORTER_TYPES,
    StateReporter,
    published_reporter_coverage,
    state_reporter_counts,
    state_reporter_csv,
    state_reporters,
)
from .pages_docs import _tech_article_jsonld
from .pages_programs import _bundle_pointer
from .score import grade_qualifier, qualified_grade
from .site_shell import (
    BASE_URL,
    _breadcrumb,
    _page,
    esc,
    json_for_script,
)
from .site_shell import (
    SEO_TITLE_MAX_LENGTH as _TITLE_MAX,
)


def _ellipsize_words(value: str, limit: int) -> str:
    from . import render_site as _rs

    return _rs._ellipsize_words(value, limit)


def _strip_blank_line_whitespace(markup: str) -> str:
    from . import render_site as _rs

    return _rs._strip_blank_line_whitespace(markup)


def _route_rule() -> str:
    from . import render_site as _rs

    return _rs._route_rule()


def _spark_svg(*args: Any, **kwargs: Any) -> str:
    from . import render_site as _rs

    return _rs._spark_svg(*args, **kwargs)


def _spark_mini(*args: Any, **kwargs: Any) -> str:
    from . import render_site as _rs

    return _rs._spark_mini(*args, **kwargs)


def newest_data_date(values: Any) -> str | None:
    from . import render_site as _rs

    return _rs.newest_data_date(values)


def _service_bar_chart(*args: Any, **kwargs: Any) -> str:
    from . import render_site as _rs

    return _rs._service_bar_chart(*args, **kwargs)


def _location_label(record: dict[str, Any] | None) -> str:
    from . import render_site as _rs

    return _rs._location_label(record)


def _comparison_contract_text(comparison: dict[str, Any]) -> str:
    from . import render_site as _rs

    return _rs._comparison_contract_text(comparison)


def _realtime_cohort_note(comparison: dict[str, Any]) -> str:
    from . import render_site as _rs

    return _rs._realtime_cohort_note(comparison)


def _guarded_comparison_count(payload: dict[str, Any]) -> int:
    from . import render_site as _rs

    return _rs._guarded_comparison_count(payload)


def _changes_sections(*args: Any, **kwargs: Any) -> str:
    from . import render_site as _rs

    return _rs._changes_sections(*args, **kwargs)


def _fix_codes_with_pages() -> set[str]:
    from . import render_site as _rs

    return _rs.FIX_CODES_WITH_PAGES


def _coverage_shares(coverage: dict[str, Any]) -> str:
    """The two curated-text shares, naming any that has no denominator.

    A share over an empty corpus is None, never 100.0: an unmeasured corpus
    must not read like a fully curated one.
    """
    parts = []
    for key, noun in (
        ("distinct_code_coverage", "of codes"),
        ("instance_weighted_coverage", "of all finding instances"),
    ):
        value = coverage.get(key)
        parts.append(
            f"the share {noun} is not measured"
            if value is None
            else f"<strong>{esc(value)}%</strong> {noun}"
        )
    return " and ".join(parts)


def _ridership_impact_line(impact: dict[str, Any] | None) -> str:
    """One United States context sentence weighting quality by rider-trips (ADR 0021).

    Rendered only when the NTD ridership snapshot matched enough feeds to be
    honest, and always with its coverage stated. A stat about trips, never a
    worldwide ranking."""
    if not impact or not impact.get("matched_ntd_reporters", impact.get("matched_agencies")):
        return ""
    matched = impact.get("matched_ntd_reporters", impact.get("matched_agencies", 0))
    total = impact.get("total_feed_records", impact.get("total_agencies", matched))
    excluded = impact.get("duplicate_feed_records_excluded", 0)
    trips = impact.get("total_annual_trips", 0)
    pct = impact.get("expired_trips_pct")
    # None when no weighted trips were matched, so there is no share to state.
    expired_clause = (
        "the matched reporters report no annual trips, so no expired share can be taken"
        if pct is None
        else f"<strong>{pct}%</strong> of those trips ride on a feed that has expired"
    )
    duplicate_note = (
        f"{excluded} feed records sharing an NTD ID were excluded rather than double-counted. "
        if excluded
        else ""
    )
    return (
        '<p class="page-lede"><strong>United States ridership context:</strong> '
        "among unique, unambiguous NTD reporter matches, tracked feeds carry about "
        f"<strong>{trips:,}</strong> annual rider-trips ({matched} matches across {total} "
        f"eligible feed records), and "
        f"{expired_clause}. "
        f"{duplicate_note}"
        'The same numbers are at <a href="/api/v1/ridership-impact.json">the '
        "ridership-impact API</a>.</p>"
    )


def _render_pulse_page(
    board: dict[str, Any],
    changes: list[dict[str, Any]],
    trend_points: list[dict[str, Any]],
    trend_sum: dict[str, Any],
    improvers: list[dict[str, Any]] | None,
    ridership_impact: dict[str, Any] | None = None,
    histories: dict[str, list[dict[str, Any]]] | None = None,
    *,
    rescored_trend: dict[str, Any] | None = None,
) -> str:
    """The coverage overview (/pulse/): named changes and the corpus trend.

    Absolute rankings and individual percentiles are deliberately absent. The
    retired /leaderboard/, /changes/, and /trends/ URLs redirect to the closest
    useful section. Common problems keeps its own actionable page.
    """
    del histories  # retained in the signature for direct-caller compatibility
    comparison = board.get("comparison") or {}
    raw_eligible_count = comparison.get("eligible_count")
    guarded_comparisons_available = bool(
        isinstance(raw_eligible_count, int)
        and not isinstance(raw_eligible_count, bool)
        and raw_eligible_count > 0
    )
    if guarded_comparisons_available:
        baseline_date = (
            str(trend_points[0].get("date") or "").strip() if len(trend_points) == 1 else None
        )
        changes_content = _changes_sections(changes, baseline_date=baseline_date)
        trend_content = _trend_sections(trend_points, trend_sum, improvers, rescored_trend)
    else:
        changes_content = (
            '<p class="page-lede">Named changes are unavailable until current-contract '
            "checks create a comparable cohort. No improvement or regression claim is made "
            "for this snapshot.</p>"
        )
        trend_content = (
            '<p class="page-lede">The covered-corpus trend is unavailable until '
            "current-contract checks create a comparable cohort.</p>"
        )
    jump = (
        '<nav class="grade-jump" aria-label="Jump to section">Jump to: '
        '<a href="#changes">What changed</a> · '
        '<a href="#trend">The trend</a> · <a href="/problems/">Common problems</a></nav>'
    )
    # This page reads the corpus rather than one feed, so the reader is usually
    # someone who supports a set of agencies. Send them to the free per-program
    # view first, and name the free board reports after it.
    program_pointer = _bundle_pointer(
        "Following a group of agencies rather than one? The "
        '<a href="/program/all/">program rollups</a> group these same numbers by program.'
    )
    body = f"""    {_breadcrumb([("Home", "/"), ("Coverage overview", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Coverage overview.</h1>
    <p class="page-lede">How the public transit feeds in this site's current coverage
    are changing and whether the comparable covered corpus is getting better. This is
    not a census of any country or of the world. An absent scorecard is simply not
    covered yet.</p>
    {jump}
    <p class="fineprint">Absolute score rankings and individual percentiles are not
    published. Named changes compare a feed only with its own prior check when the rubric,
    scoring profile, validator, and measured category set are unchanged. Corpus aggregates
    use {_comparison_contract_text(comparison)}; records with unresolved duplicate identities
    are excluded.</p>
    {_realtime_cohort_note(comparison)}
    {_ridership_impact_line(ridership_impact)}
    <section id="changes" aria-labelledby="changes-h" tabindex="-1">
      <h2 class="section-title" id="changes-h">What changed since the last check</h2>
      {changes_content}
    </section>
    {_route_rule()}
    <section id="trend" aria-labelledby="trend-h" tabindex="-1">
      <h2 class="section-title" id="trend-h">Is transit data getting better?</h2>
      {trend_content}
    </section>
    <p class="plain-summary"><strong>In plain words:</strong> this page tracks the covered
    corpus at once, not any single agency. The <a href="/problems/">most common
    problems</a> page names the recurring fixes behind these numbers. Writing about
    this data? <a href="/press/">Start with the reporter's page.</a></p>
    {program_pointer}"""
    body = "\n".join(line.rstrip() for line in body.splitlines())
    return _page(
        title="Coverage overview — GTFS Scorecard",
        description=(
            "How the public GTFS feeds covered by this site are changing, and the "
            "comparable corpus trend over time."
        ),
        canonical=f"{BASE_URL}/pulse/",
        body=body,
        wide=True,
        head_extra=(
            '<link rel="alternate" type="application/atom+xml" '
            f'title="GTFS Scorecard feed quality changes" href="{BASE_URL}/changes/feed.xml">'
        ),
    )


def _beyond_validator_stat(catalog: list[dict[str, Any]]) -> str:
    """How many published feed records currently clear the Google/Apple Maps
    four-week bar, read straight off the ``google_gate`` status each catalog row
    already carries (render_site.py builds it from ``google_gate.from_artifact``).
    This counts an existing per-feed status for display; it computes no new
    metric and changes no score. Rows without a usable status are left out of
    both sides of the ratio, and an empty corpus falls back to naming where the
    check is reported instead of publishing a hollow "0 of 0"."""
    rated = [row for row in catalog if row.get("google_gate") in {"pass", "at_risk", "fail"}]
    if not rated:
        return "Stated on each scorecard"
    clearing = sum(1 for row in rated if row.get("google_gate") == "pass")
    noun, verb = ("feed record", "clears") if len(rated) == 1 else ("feed records", "clear")
    return f"{clearing} of {len(rated)} published {noun} {verb} the bar"


def _render_focus_page(
    ntd_payload: dict[str, Any],
    rt_rollup: dict[str, Any],
    catalog: list[dict[str, Any]] | None = None,
) -> str:
    """The focus-areas hub (/focus/): one screen naming the dimensional lenses
    (NTD readiness, realtime reliability, equity, what feeds publish), each with
    its headline number and a one-line reason to open it. These pages share a
    skeleton but serve different audiences, so they stay separate destinations;
    this hub remains a coverage subpage even though feature discovery now has a
    direct primary-nav entry.

    The first group collects the checks that run past the canonical validator.
    Each of them already renders somewhere (the Maps coverage line and the
    routability findings on an agency page, realtime uptime on /realtime/, feed
    URL liveness on /status/), but a visitor met them one at a time and had no
    way to see that they answer a different question from validator output.
    Grouping them here is presentation only: no rule, weight, or score moves,
    and every item in this group is reported beside the grade rather than
    inside it.
    """
    pct_ready = ntd_payload.get("pct_ready", 0)
    monitored = rt_rollup.get("monitored_count", 0)
    beyond_areas = [
        (
            "/agencies/",
            "Four weeks of service ahead",
            _beyond_validator_stat(catalog or []),
            "Google and Apple want at least four weeks of upcoming service before they will "
            "show an agency. A feed can stay valid, slip under that line, and stop reaching "
            "the apps riders already have open. Every scorecard states where its feed sits, "
            "and the directory groups the calendars that have run out.",
        ),
        (
            "",
            "A rider can complete the trip",
            "Reported on each scorecard",
            "Trips with no rideable leg, and stops that no trip serves. The file parses and "
            "the journey still does not work.",
        ),
        (
            "/realtime/",
            "Realtime that is actually up",
            f"{monitored} realtime feeds monitored",
            "Whether a monitored realtime feed answered when we checked, and how far behind "
            "real time its data was. An agency that publishes no realtime feed is not counted "
            "here.",
        ),
        (
            "/status/",
            "The feed URL still answers",
            "Liveness recorded between full runs",
            "A trip planner keeps fetching the address it already has. The status page records "
            "which configured URLs responded and which have gone quiet, so a feed that moved "
            "reads as something to confirm rather than a silent gap.",
        ),
    ]
    universal_areas = [
        (
            "/adoption/",
            "What feeds publish",
            "Flex, fares, pathways, translations, and accessibility data",
            "Adoption of optional parts of GTFS, and how complete wheelchair-access data is.",
        ),
    ]
    us_areas = [
        (
            "/ntd/",
            "NTD GTFS readiness",
            f"{pct_ready}% of assessed U.S. feeds look ready to certify",
            "Which U.S. feeds are published, valid, current, and identified with "
            "agency_id against the FTA requirement, with a state breakdown.",
        ),
        (
            "/equity/",
            "U.S. equity overlay",
            "Where weak data meets high need",
            "A U.S.-specific view using domestic demographic sources and state geography.",
        ),
    ]

    def area_label(href: str, name: str) -> str:
        # An empty href renders the name as plain text. That check is reported on
        # each agency scorecard and has no hub page of its own; inventing a
        # destination would send a reader somewhere that does not show it.
        if not href:
            return esc(name)
        return f'<a href="{esc(href)}">{esc(name)}</a>'

    def area_items(areas: list[tuple[str, str, str, str]]) -> str:
        return "".join(
            f'<li class="finding"><p class="what">{area_label(href, name)} '
            f'<span class="count">{esc(stat)}</span></p>'
            f'<p class="why">{esc(what)}</p></li>'
            for href, name, stat, what in areas
        )

    body = f"""    {_breadcrumb([("Home", "/"), ("Focus areas", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Focus areas.</h1>
    <p class="page-lede">Open one lens per question. The first two groups apply
    across the covered corpus. Regional policy views are separated below and only
    apply where their source data and rules do.</p>
    <h2 class="section-title" id="beyond-the-validator">Checks a validator does not run</h2>
    <p class="page-lede">MobilityData's canonical validator answers whether a feed
    follows the specification. A feed can answer yes and still strand a rider.
    These lenses ask the second question, about the places riders actually reach
    an agency through. For the first question, see the
    <a href="/gtfs-validator/">GTFS validator guide</a>.</p>
    <ul class="findings">{area_items(beyond_areas)}</ul>
    <h2 class="section-title">Optional GTFS features</h2>
    <ul class="findings">{area_items(universal_areas)}</ul>
    <h2 class="section-title">United States</h2>
    <ul class="findings">{area_items(us_areas)}</ul>
    <p class="fineprint">Every lens measures published data, never a compliance
    determination or on-the-ground service quality, and none of them changes a
    grade. The first group is reported next to the rubric rather than folded into
    it.</p>"""
    return _page(
        title="Focus areas — GTFS Scorecard",
        description=(
            "GTFS checks that run past the canonical validator, plus clearly scoped "
            "regional policy views for jurisdictions where local source data applies."
        ),
        canonical=f"{BASE_URL}/focus/",
        body=body,
    )


def _write_catalog(write: Callable[..., None], catalog: list[dict[str, Any]]) -> None:
    """Write catalog.json and catalog.csv with row-level producer provenance."""
    from . import DATA_ATTRIBUTION, DATA_LICENSE, SCHEMA_VERSION

    rubric_versions = sorted(
        {str(row.get("rubric_version") or "").strip() or "unknown" for row in catalog}
    )
    catalog_rubric = rubric_versions[0] if len(rubric_versions) == 1 else "mixed"
    if not rubric_versions:
        catalog_rubric = "unknown"

    payload = {
        "source": BASE_URL,
        "schema_version": SCHEMA_VERSION,
        # This describes the rows actually published, not the version imported
        # by the renderer. During a methodology rollout the honest value is mixed.
        "rubric_version": catalog_rubric,
        "rubric_versions": rubric_versions,
        "license": DATA_LICENSE,
        "attribution": DATA_ATTRIBUTION,
        "agencies": catalog,
    }
    write("catalog.json", json.dumps(payload, indent=2, sort_keys=True) + "\n")

    buf = io.StringIO()
    cols = [
        "id",
        "name",
        "state",
        "grade",
        "score",
        "comparison_eligible",
        "size_tier",
        "snapshot_date",
        "days_until_expiry",
        "service_horizon_status",
        "expiry_status",
        "mdb_id",
        "rubric_version",
        "scoring_profile_id",
        "scoring_profile_rubric_version",
        "validator_version",
        "reader_archive_profile",
        "feed_sha256",
        "feed_url",
        "top_fix",
        "scorecard_url",
        "country",
        "subdivision_code",
        "subdivision_name",
    ]
    writer = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(catalog)
    write("catalog.csv", buf.getvalue())


# Grade colors for the map, matching the badge palette. Chosen to stay
# distinguishable under common color-vision deficiencies; the grade letter in
# each popup and the legend carries the meaning, never color alone.
_MAP_GRADE_COLOR = {
    "A": "#1f7a4d",
    "B": "#3f7d20",
    "C": "#9a7d0a",
    "D": "#b5651d",
    "F": "#a32020",
}


def _map_feature(
    agency_id: str,
    artifact: dict[str, Any],
    state: str = "",
    country: str = "",
    subdivision_code: str = "",
    subdivision_name: str = "",
) -> dict[str, Any] | None:
    """A GeoJSON point feature for an agency, or None when it has no geometry.

    Location fields come from the portable directory record; they ride along so
    the map and accessible list share country and subdivision filters.
    """
    geo = artifact.get("geo")
    if not isinstance(geo, dict):
        return None
    lon, lat = geo.get("lon"), geo.get("lat")
    if not isinstance(lon, (int, float)) or not isinstance(lat, (int, float)):
        return None
    overall = artifact.get("overall", {})
    grade = str(overall.get("grade", "?"))
    qualifier = grade_qualifier(artifact)
    partial = {"grade_qualifier": qualifier} if qualifier else {}
    name = str(artifact.get("agency", {}).get("name", agency_id))
    # Flexible (demand-responsive) service, as detected by flex.py and recorded
    # under categories.completeness.details.flex in the artifact.
    completeness = (artifact.get("categories") or {}).get("completeness") or {}
    flex_details = (completeness.get("details", {}) or {}).get("flex", {}) or {}
    has_flex = bool(flex_details.get("has_flex", False))
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": {
            "id": agency_id,
            "name": name,
            "grade": grade,
            "score": overall.get("score"),
            "state": state or "",
            "country": country or "",
            "subdivision_code": subdivision_code or "",
            "subdivision_name": subdivision_name or state or "",
            "has_flex": has_flex,
            # Only on a partial grade, so the national feature file does not
            # grow a null on every point.
            **partial,
            # The grade letter is drawn as the marker's label so grade is never
            # carried by color alone (WCAG 1.4.1); color only reinforces it.
            "color": _MAP_GRADE_COLOR.get(grade, "#5a5a5a"),
            "url": f"/agency/{agency_id}/",
        },
    }


_MAP_LIB_VERSION = "4.7.1"
_MAP_TABLE_INITIAL_ROWS = 50


def _render_map_page(features: list[dict[str, Any]]) -> str:
    """The agency map page: every located agency as a point labeled with its
    grade letter and colored by grade, rendered client-side by MapLibre over the
    keyless OpenFreeMap basemap and clustered at low zoom.

    The map is an enhancement. The conformant primary is the agency table below
    it (grade, state, score, link), reached by a 'Skip to the agency list'
    bypass before the map. A bounded first set is server-rendered; a reader can
    explicitly load the complete filterable table, or follow the crawlable
    paginated directory without JavaScript. The MapLibre canvas is marked
    aria-hidden and kept out of the tab order, so a keyboard or screen-reader
    user works the table, never the canvas (docs/vpat.md).

    Linked brushing ties each point to its row: hovering a point lights up its
    row (scrolled into view unless reduced motion is set), and hovering or
    focusing a row enlarges its point through a highlight layer, mirroring the
    agency map's routes-hi pattern. The rows' existing agency links are the tab
    stops (no extra tabindex); Space pins the highlight, Enter keeps its meaning
    and follows the link. A user-driven filter updates a live result count
    without moving focus out of the native control."""
    count = len(features)
    legend_items = "".join(
        f'<li><span class="map-dot" style="background:{color}">'
        f'<span class="map-dot-letter" aria-hidden="true">{grade}</span></span>'
        f"Grade {grade}</li>"
        for grade, color in _MAP_GRADE_COLOR.items()
    )
    # The accessible primary's bounded first set. The same sorted records become
    # the complete table only after an explicit load, keeping the initial DOM
    # stable at national scale.
    rows_data = sorted(
        (
            {
                "id": str(p.get("id", "")),
                "name": str(p.get("name", "")),
                "grade": qualified_grade(p.get("grade", "?"), p.get("grade_qualifier")),
                "letter": str(p.get("grade", "?")),
                "state": str(p.get("state", "") or ""),
                "country": str(p.get("country", "") or ""),
                "subdivision_code": str(p.get("subdivision_code", "") or ""),
                "subdivision_name": str(p.get("subdivision_name", "") or ""),
                "country_name": country_name(
                    str(p.get("country", "") or ""), str(p.get("country", "") or "")
                ),
                "has_flex": bool(p.get("has_flex", False)),
                "score": p.get("score"),
            }
            for p in (f.get("properties", {}) for f in features)
        ),
        key=lambda r: r["name"].lower(),
    )
    # The agency link ties each row to its GeoJSON feature for linked brushing.
    # Do not duplicate that identifier in a data attribute: at full coverage,
    # repeated row metadata has a measurable first-paint cost.
    table_rows = "".join(
        f'<tr data-grade="{esc(r["letter"])}" '
        f'data-state="{esc(r["state"])}" '
        f'data-country="{esc(r["country"])}" '
        f'data-subdivision="{esc(r["subdivision_code"])}" '
        f'data-has-flex="{str(r["has_flex"]).lower()}">'
        f'<td><a href="/agency/{esc(r["id"])}/"><bdi>{esc(r["name"])}</bdi></a></td>'
        f"<td>{esc(r['grade'])}</td>"
        f"<td><bdi>{esc(_location_label(r)) or '&mdash;'}</bdi></td>"
        f"<td>{esc(r['score'])}</td></tr>"
        for r in rows_data[:_MAP_TABLE_INITIAL_ROWS]
    )
    # Countries are the primary scope. Every covered ISO subdivision is a
    # namespaced drill-down, so adding a country needs no renderer branch and
    # names such as Georgia cannot collide.
    countries = sorted(
        {(r["country"], r["country_name"]) for r in rows_data if r["country"]},
        key=lambda row: (row[1], row[0]),
    )
    country_opts = "".join(
        f'<option value="country:{esc(code)}">{esc(name)}</option>' for code, name in countries
    )
    subdivisions = sorted(
        {
            (
                r["subdivision_code"],
                r["subdivision_name"],
                r["country_name"],
                r["country"],
            )
            for r in rows_data
            if r["subdivision_code"] and r["subdivision_name"]
        },
        key=lambda row: (row[2], row[1], row[0]),
    )
    subdivision_name_counts = Counter((code, name.casefold()) for _, name, _, code in subdivisions)
    subdivision_options = []
    for code, name, parent, country in subdivisions:
        disambiguator = (
            f" ({esc(code)})" if subdivision_name_counts[(country, name.casefold())] > 1 else ""
        )
        subdivision_options.append(
            f'<option value="subdivision:{esc(code)}">{esc(name)}{disambiguator}, '
            f"{esc(parent)}</option>"
        )
    subdivision_opts = "".join(subdivision_options)
    legacy_states = sorted(
        {
            r["state"]
            for r in rows_data
            if r["state"] and r["country"] in ("", "US") and not r["subdivision_code"]
        }
    )
    legacy_opts = "".join(
        f'<option value="{esc(state)}">{esc(state)}, United States</option>'
        for state in legacy_states
    )
    location_opts = (
        f'<optgroup label="Countries">{country_opts}</optgroup>' if country_opts else ""
    ) + (
        f'<optgroup label="Subdivisions">{subdivision_opts}{legacy_opts}</optgroup>'
        if subdivision_opts or legacy_opts
        else ""
    )
    grade_opts = "".join(f'<option value="{g}">Grade {g}</option>' for g in _MAP_GRADE_COLOR)
    country_labels_json = json_for_script(
        {code: name for code, name in countries}, ensure_ascii=False
    )
    initial_count = min(count, _MAP_TABLE_INITIAL_ROWS)
    needs_complete_load = count > _MAP_TABLE_INITIAL_ROWS
    list_button_hidden = "" if needs_complete_load else " hidden"
    list_status = (
        f"The first {initial_count} of {count} scorecards are ready. Choose a filter or load the "
        "complete list to fetch the remaining records."
        if needs_complete_load
        else f"All {count} scorecards are ready, and the filters are available."
    )
    body = f"""    {_breadcrumb([("Home", "/"), ("Agency map", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Agency map.</h1>
    <p class="page-lede">Every tracked feed scorecard with locatable
    <abbr title="General Transit Feed Specification">GTFS</abbr> stops, placed at the feed's
    service area, labeled with its grade letter and colored by grade. {count} feed scorecards
    are on the map. Select a point for its grade and a link to the scorecard, or work
    the list below.</p>
    <p class="page-lede">To see the actual route lines instead of one point per feed scorecard,
    open <a href="/routes/">every route on one map</a>.</p>
    <a class="skip-link-inline" href="#agency-list">Skip to the agency list</a>
    <form class="map-filters" aria-label="Filter the map and list">
      <p class="map-filters-intro">Filter by grade, location, or flexible service. The map and the list update together.</p>
      <div class="map-filter-row">
        <label for="map-grade">Grade</label>
        <select id="map-grade" name="grade" aria-describedby="map-list-status"><option value="">All grades</option>{grade_opts}</select>
        <label for="map-state">Location</label>
        <select id="map-state" name="state" aria-describedby="map-list-status"><option value="">All locations</option>{location_opts}</select>
      </div>
      <div class="map-filter-row">
        <label><input type="checkbox" id="map-flex" name="flex" aria-describedby="map-list-status"> Offers GTFS-Flex (demand-responsive service)</label>
      </div>
    </form>
    <div class="map-load-panel">
      <button type="button" class="button button-secondary" id="map-list-load"{list_button_hidden}>
        Load the complete filterable list
      </button>
      <p id="map-list-status" class="fineprint" role="status">{esc(list_status)}
        <a href="/agencies/">Browse the paginated agency directory.</a></p>
    </div>
    <div class="map-load-panel">
      <button type="button" class="button button-secondary" id="map-load">
        Load interactive map
      </button>
      <p id="map-load-status" class="fineprint" role="status">The first scorecard rows are ready
        now. Load the map only when you want the geographic view. It also loads the complete list.</p>
    </div>
    <div id="map" class="national-map national-map-pending" aria-hidden="true"><p class="map-fallback">
      The interactive map has not loaded. Use the complete-list control or the paginated agency
      directory for the same feed records, grades, locations, and scorecard links.</p></div>
    <ul class="map-legend" aria-label="Grade colors">{legend_items}</ul>
    <p class="fineprint">Points are placed at each feed's median stop. Basemap:
      OpenFreeMap, &copy; OpenStreetMap contributors. Data: this scorecard, CC BY 4.0.</p>
    <section id="agency-list" tabindex="-1" aria-labelledby="agency-list-h">
      <h2 class="section-title" id="agency-list-h">Every feed scorecard on the map</h2>
      <p class="map-count" role="status"><span id="map-result-count">{initial_count}</span> of {count}
        feed scorecards shown.</p>
      <table class="leaderboard map-table">
        <caption class="visually-hidden">Feed scorecards on the coverage map, with grade, location,
          and score. Use the grade and location filters above to narrow the list.</caption>
        <thead><tr><th scope="col">Scorecard</th><th scope="col">Grade</th>
          <th scope="col">Location</th><th scope="col">Score</th></tr></thead>
        <tbody id="map-tbody">{table_rows}</tbody>
      </table>
    </section>
    <noscript><p class="fineprint">The first {initial_count} map records are listed above.
      Browse the <a href="/agencies/">complete paginated agency directory</a> for every
      scorecard without JavaScript.</p></noscript>
    <script>
      (function () {{
        var gradeEl = document.getElementById("map-grade");
        var stateEl = document.getElementById("map-state");
        var flexEl = document.getElementById("map-flex");
        var countEl = document.getElementById("map-result-count");
        var tbodyEl = document.getElementById("map-tbody");
        var agencyListEl = document.getElementById("agency-list");
        var listLoadEl = document.getElementById("map-list-load");
        var listStatusEl = document.getElementById("map-list-status");
        var loadEl = document.getElementById("map-load");
        var loadStatusEl = document.getElementById("map-load-status");
        var mapEl = document.getElementById("map");
        var rows = Array.prototype.slice.call(
          document.querySelectorAll("#map-tbody tr"));
        var countryNames = {country_labels_json};
        var all = null;  // the full FeatureCollection, fetched once
        var dataPromise = null;
        var rowsHydrated = {str(not needs_complete_load).lower()};
        var map = null;

        function rowAgencyId(tr) {{
          var link = tr.querySelector('a[href^="/agency/"]');
          var href = link ? link.getAttribute("href") : "";
          var match = /^\\/agency\\/([^/]+)\\/$/.exec(href);
          return match ? match[1] : "";
        }}

        function textValue(value) {{
          return value === null || value === undefined ? "" : String(value);
        }}

        function locationLabel(properties) {{
          var country = textValue(properties.country || "US").toUpperCase();
          var subdivision = textValue(properties.subdivision_name);
          var state = textValue(properties.state);
          if (country === "US") return subdivision || state || "—";
          var parent = countryNames[country] || country;
          return subdivision ? subdivision + ", " + parent : parent || state || "—";
        }}

        function tableRow(feature) {{
          var p = feature && feature.properties ? feature.properties : {{}};
          var id = textValue(p.id);
          if (!/^[a-z0-9][a-z0-9-]*$/.test(id)) return null;
          var tr = document.createElement("tr");
          tr.setAttribute("data-grade", textValue(p.grade || "?"));
          tr.setAttribute("data-state", textValue(p.state));
          tr.setAttribute("data-country", textValue(p.country));
          tr.setAttribute("data-subdivision", textValue(p.subdivision_code));
          tr.setAttribute("data-has-flex", p.has_flex ? "true" : "false");

          var nameCell = document.createElement("td");
          var link = document.createElement("a");
          link.href = "/agency/" + id + "/";
          var name = document.createElement("bdi");
          name.textContent = textValue(p.name || id);
          link.appendChild(name);
          nameCell.appendChild(link);
          tr.appendChild(nameCell);

          [textValue(p.grade || "?"), locationLabel(p), textValue(p.score)].forEach(
            function (value, index) {{
              var cell = document.createElement("td");
              if (index === 1) {{
                var bdi = document.createElement("bdi");
                bdi.textContent = value;
                cell.appendChild(bdi);
              }} else {{
                cell.textContent = value;
              }}
              tr.appendChild(cell);
            }}
          );
          return tr;
        }}

        function setFiltersDisabled(disabled) {{
          gradeEl.disabled = disabled;
          stateEl.disabled = disabled;
          if (flexEl) flexEl.disabled = disabled;
        }}

        function hydrateRows(geojson) {{
          if (rowsHydrated) return;
          var features = geojson && Array.isArray(geojson.features) ? geojson.features.slice() : [];
          features.sort(function (left, right) {{
            var a = textValue((left.properties || {{}}).name).toLowerCase();
            var b = textValue((right.properties || {{}}).name).toLowerCase();
            return a < b ? -1 : a > b ? 1 : 0;
          }});
          var fragment = document.createDocumentFragment();
          features.forEach(function (feature) {{
            var tr = tableRow(feature);
            if (tr) fragment.appendChild(tr);
          }});
          while (tbodyEl.firstChild) tbodyEl.removeChild(tbodyEl.firstChild);
          tbodyEl.appendChild(fragment);
          rows = Array.prototype.slice.call(tbodyEl.querySelectorAll("tr"));
          rowsHydrated = true;
          setFiltersDisabled(false);
          if (listLoadEl) listLoadEl.hidden = true;
          if (listStatusEl) {{
            listStatusEl.textContent =
              "Complete list loaded. Grade, location, and flexible-service filters are ready.";
          }}
        }}

        function loadData(afterRows) {{
          if (!dataPromise) {{
            dataPromise = fetch("/map.geojson", {{ headers: {{ Accept: "application/geo+json" }} }})
              .then(function (response) {{
                if (!response.ok) throw new Error("map data " + response.status);
                return response.json();
              }})
              .then(function (geojson) {{
                if (!geojson || !Array.isArray(geojson.features)) {{
                  throw new Error("map data has no feature list");
                }}
                all = geojson;
                hydrateRows(geojson);
                return geojson;
              }})
              .catch(function (error) {{
                dataPromise = null;
                throw error;
              }});
          }}
          return dataPromise.then(function (geojson) {{
            if (afterRows) afterRows();
            return geojson;
          }});
        }}

        function matches(grade, state, country, subdivision, hasFlex) {{
          var g = gradeEl.value, loc = stateEl.value, f = flexEl && flexEl.checked;
          var countryPrefix = "country:";
          var subdivisionPrefix = "subdivision:";
          var locOk = !loc ||
            (loc.indexOf(countryPrefix) === 0
              ? country === loc.slice(countryPrefix.length)
              : loc.indexOf(subdivisionPrefix) === 0
              ? subdivision === loc.slice(subdivisionPrefix.length)
              : state === loc);
          // hasFlex is a string from the table's data attribute and a boolean
          // from the GeoJSON properties; accept both.
          var flexOk = !f || hasFlex === true || hasFlex === "true";
          return (!g || grade === g) && locOk && flexOk;
        }}
        // The table is the conformant primary; filter it even when the map
        // (and MapLibre) never load.
        function filterTable() {{
          var shown = 0;
          rows.forEach(function (tr) {{
            var ok = matches(tr.getAttribute("data-grade"),
                             tr.getAttribute("data-state"),
                             tr.getAttribute("data-country"),
                             tr.getAttribute("data-subdivision"),
                             tr.getAttribute("data-has-flex"));
            tr.hidden = !ok;
            if (ok) shown++;
          }});
          if (countEl) countEl.textContent = shown;
        }}

        // A changed filter updates the count in its role="status" live region
        // (see #map-result-count), which a screen reader announces on its own,
        // and the "Skip to the agency list" link jumps there on demand. So the
        // filter never moves focus: on a native <select>, keyboard arrow keys
        // fire "change" per option, and moving focus then would yank the caret
        // out of the control mid-choice (WCAG 3.2.2 On Input).
        function initMap() {{
        var reduce = window.matchMedia
          && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        var worldBounds = [[-180, -85], [180, 85]];
        map = new maplibregl.Map({{
          container: "map",
          style: "https://tiles.openfreemap.org/styles/positron",
          bounds: worldBounds,
          fitBoundsOptions: {{ padding: 16, duration: 0 }},
          keyboard: false,
          attributionControl: false
        }});
        // Take the canvas out of the tab order synchronously (not only on load),
        // so this aria-hidden map never briefly holds a focusable canvas while a
        // slower basemap style is still loading (WCAG aria-hidden-focus).
        map.getCanvas().setAttribute("tabindex", "-1");
        // No on-canvas controls: the canvas is aria-hidden and out of the tab
        // order, so it must hold nothing focusable. Scroll/pinch zooms; clicking
        // a cluster zooms in; the table is the operable primary.

        var NONE = "__none__";  // sentinel agency id; no real feature matches
        var fittedLocation = "";  // last location that changed the default camera

        // Agency id -> table row, so a hovered map point can light up its row
        // and the reverse. Visual only: the row text is the accessible source.
        var rowById = {{}};
        var current = null;   // agency id currently brushed, or null
        var pinned = null;    // sticky selection from Space or a row tap, or null
        var hiReady = false;  // the highlight layer exists once the map loads

        function paintRow(id, on) {{
          var tr = rowById[id];
          if (tr) tr.classList.toggle("is-brushed", on);
        }}
        function highlight(id) {{
          if (id === current) return;
          if (current !== null) paintRow(current, false);
          current = id;
          if (hiReady) {{
            map.setFilter("agencies-hi", ["==", ["get", "id"], id === null ? NONE : id]);
          }}
          if (id !== null) paintRow(id, true);
        }}
        function togglePin(id) {{
          pinned = (pinned === id) ? null : id;
          highlight(pinned);
        }}

        // Row -> point: hovering or focusing a row enlarges its point. The
        // row's existing agency link is the tab stop (no tabindex added), so
        // focus reaching it brushes through focusin; Space pins the highlight,
        // while Enter keeps its meaning and follows the link. A click outside
        // the link pins too, for touch.
        function wireRows() {{
          rowById = {{}};
          rows.forEach(function (tr) {{
            var id = rowAgencyId(tr);
            if (!id) return;
            rowById[id] = tr;
            if (tr.getAttribute("data-map-wired") === "true") return;
            tr.setAttribute("data-map-wired", "true");
            tr.addEventListener("mouseenter", function () {{ highlight(id); }});
            tr.addEventListener("mouseleave", function () {{ highlight(pinned); }});
            tr.addEventListener("focusin", function () {{ highlight(id); }});
            tr.addEventListener("focusout", function () {{ highlight(pinned); }});
            tr.addEventListener("click", function (e) {{
              if (e.target && e.target.closest && e.target.closest("a")) return;
              togglePin(id);
            }});
            tr.addEventListener("keydown", function (e) {{
              if (e.key !== " ") return;
              e.preventDefault();  // Space pins, never scrolls the page
              togglePin(id);
            }});
          }});
        }}
        wireRows();

        function filtered() {{
          if (!all) return {{ type: "FeatureCollection", features: [] }};
          return {{
            type: "FeatureCollection",
            features: all.features.filter(function (f) {{
              var p = f.properties || {{}};
              return matches(
                p.grade,
                p.state || "",
                p.country || "",
                p.subdivision_code || "",
                p.has_flex
              );
            }})
          }};
        }}
        function fitFiltered(data) {{
          // The default camera shows the world. Once a reader chooses a
          // location, move the optional visual map to those results.
          if (!map) return;
          var location = stateEl.value;
          if (!location) {{
            // Clearing a location restores the default camera once. Grade and
            // Flex changes with no active location leave a reader's pan/zoom
            // alone instead of repeatedly snapping the map back.
            if (fittedLocation) {{
              map.fitBounds(worldBounds, {{
                padding: 16, animate: !reduce, duration: reduce ? 0 : 500
              }});
            }}
            fittedLocation = "";
            return;
          }}
          fittedLocation = location;
          if (!data.features.length) return;
          if (data.features.length === 1) {{
            map.easeTo({{
              center: data.features[0].geometry.coordinates,
              zoom: 7, animate: !reduce, duration: reduce ? 0 : 500
            }});
            return;
          }}
          var bounds = new maplibregl.LngLatBounds();
          data.features.forEach(function (feature) {{
            bounds.extend(feature.geometry.coordinates);
          }});
          map.fitBounds(bounds, {{
            padding: 48, maxZoom: 8,
            animate: !reduce, duration: reduce ? 0 : 500
          }});
        }}
        function applyFilter() {{
          filterTable();
          var data = filtered();
          var src = map && map.getSource("agencies");
          if (src) src.setData(data);
          fitFiltered(data);
        }}

        map.on("load", function () {{
          // The canvas is a visual layer only; the table is the operable
          // equivalent, so keep the canvas out of the keyboard tab order.
          map.getCanvas().setAttribute("tabindex", "-1");
          map.addSource("agencies", {{
            type: "geojson", data: {{ type: "FeatureCollection", features: [] }},
            cluster: true, clusterRadius: 48, clusterMaxZoom: 6
          }});
          // Clusters: a neutral disc with a count, a low-zoom convenience.
          map.addLayer({{
            id: "clusters", type: "circle", source: "agencies",
            filter: ["has", "point_count"],
            paint: {{
              "circle-color": "#3a4a42",
              "circle-radius": ["step", ["get", "point_count"], 14, 25, 18, 100, 24],
              "circle-stroke-width": 1.5, "circle-stroke-color": "#ffffff"
            }}
          }});
          map.addLayer({{
            id: "cluster-count", type: "symbol", source: "agencies",
            filter: ["has", "point_count"],
            layout: {{
              "text-field": ["get", "point_count_abbreviated"],
              "text-font": ["Noto Sans Regular"],
              "text-size": 12, "text-allow-overlap": true
            }},
            paint: {{ "text-color": "#ffffff" }}
          }});
          map.addLayer({{
            id: "agencies", type: "circle", source: "agencies",
            filter: ["!", ["has", "point_count"]],
            paint: {{
              "circle-radius": 9, "circle-color": ["get", "color"],
              "circle-stroke-width": 1, "circle-stroke-color": "#ffffff"
            }}
          }});
          // Highlight layer above the base points, empty until brushing sets
          // its filter to one agency id, enlarging just that point (the agency
          // map's routes-hi pattern). Added before the grade letters so the
          // letter still draws on top of the enlarged disc.
          map.addLayer({{
            id: "agencies-hi", type: "circle", source: "agencies",
            filter: ["==", ["get", "id"], NONE],
            paint: {{
              "circle-radius": 12, "circle-color": ["get", "color"],
              "circle-stroke-width": 2, "circle-stroke-color": "#ffffff"
            }}
          }});
          // The grade letter, drawn on every point so grade reads without color.
          map.addLayer({{
            id: "agency-grade", type: "symbol", source: "agencies",
            filter: ["!", ["has", "point_count"]],
            layout: {{
              "text-field": ["get", "grade"], "text-size": 11,
              "text-font": ["Noto Sans Bold"], "text-allow-overlap": true
            }},
            paint: {{
              "text-color": "#ffffff",
              "text-halo-color": "#1c1c1c", "text-halo-width": 0.8
            }}
          }});
          hiReady = true;
          if (current !== null) {{
            map.setFilter("agencies-hi", ["==", ["get", "id"], current]);
          }}
          mapEl.classList.remove("national-map-pending");
          if (loadStatusEl) loadStatusEl.textContent =
            "Interactive basemap loaded. Loading the scorecard points and complete list.";
          loadData(wireRows)
            .then(function () {{
              applyFilter();
              if (loadStatusEl) loadStatusEl.textContent =
                "Interactive map and complete scorecard list loaded.";
            }})
            .catch(function () {{
              if (loadStatusEl) loadStatusEl.textContent =
                "The basemap loaded, but the scorecard points did not. The paginated agency " +
                "directory is still available.";
            }});

          map.on("click", "clusters", function (e) {{
            var f = map.queryRenderedFeatures(e.point, {{ layers: ["clusters"] }})[0];
            if (!f) return;
            // MapLibre GL >= 3 returns a Promise here (the callback form was
            // removed); a click on a cluster zooms in to expand it.
            Promise.resolve(
              map.getSource("agencies").getClusterExpansionZoom(f.properties.cluster_id)
            ).then(function (zoom) {{
              map.easeTo({{
                center: f.geometry.coordinates, zoom: zoom,
                animate: !reduce, duration: reduce ? 0 : 500
              }});
            }}).catch(function () {{}});
          }});
          map.on("click", "agencies", function (e) {{
            var p = e.features[0].properties;
            var link = document.createElement("a");
            link.href = p.url; link.textContent = p.name + " (grade " + p.grade + ")";
            var div = document.createElement("div");
            div.appendChild(link);
            new maplibregl.Popup().setLngLat(e.lngLat).setDOMContent(div).addTo(map);
          }});
          // Point -> row: hovering a point brushes its row and scrolls it into
          // view (skipped under prefers-reduced-motion); leaving falls back to
          // the pinned selection (or clears).
          map.on("mousemove", "agencies", function (e) {{
            map.getCanvas().style.cursor = "pointer";
            var id = e.features[0].properties.id;
            highlight(id);
            var tr = rowById[id];
            if (tr && !tr.hidden && !reduce) {{
              tr.scrollIntoView({{ block: "nearest" }});
            }}
          }});
          map.on("mouseleave", "agencies", function () {{
            map.getCanvas().style.cursor = "";
            highlight(pinned);
          }});
          map.on("mouseenter", "clusters", function () {{ map.getCanvas().style.cursor = "pointer"; }});
          map.on("mouseleave", "clusters", function () {{ map.getCanvas().style.cursor = ""; }});
        }});
        }}
        function syncFilters() {{
          if (!map || !all || !map.getSource || !map.getSource("agencies")) {{
            filterTable();
            return;
          }}
          applyFilter();
        }}
        function onFilterChange() {{
          // The first filter choice is also an explicit request for the
          // complete dataset. Keep the chosen value, announce the short load,
          // then apply it to every row and (when present) every map point.
          if (!rowsHydrated) {{
            if (listStatusEl) listStatusEl.textContent =
              "Loading the complete scorecard list for this filter.";
            loadData()
              .then(syncFilters)
              .catch(function () {{
                setFiltersDisabled(false);
                filterTable();
                if (listStatusEl) listStatusEl.textContent =
                  "The complete list could not load. This filter applies to the first " +
                  "{initial_count} rows only; use the paginated agency directory for every " +
                  "scorecard.";
              }});
            return;
          }}
          syncFilters();
        }}
        gradeEl.addEventListener("change", onFilterChange);
        stateEl.addEventListener("change", onFilterChange);
        if (flexEl) flexEl.addEventListener("change", onFilterChange);
        filterTable();

        listLoadEl.addEventListener("click", function () {{
          if (listLoadEl.getAttribute("aria-disabled") === "true") return;
          listLoadEl.setAttribute("aria-disabled", "true");
          listLoadEl.textContent = "Loading complete list…";
          if (listStatusEl) listStatusEl.textContent = "Loading the complete scorecard list.";
          loadData()
            .then(function () {{
              syncFilters();
              // This explicit action asked to open the complete result set, so
              // move focus to its existing tabindex="-1" region after the
              // initiating button is removed. Filter-triggered hydration never
              // moves focus out of the selected control.
              if (agencyListEl) agencyListEl.focus();
            }})
            .catch(function () {{
              listLoadEl.removeAttribute("aria-disabled");
              listLoadEl.textContent = "Try loading the complete list again";
              if (listStatusEl) listStatusEl.textContent =
                "The complete list could not load. The first scorecards and paginated agency " +
                "directory are still available.";
            }});
        }});

        loadEl.addEventListener("click", function () {{
          loadEl.disabled = true;
          loadEl.textContent = "Loading map…";
          if (loadStatusEl) loadStatusEl.textContent = "Loading the interactive map.";
          var css = document.createElement("link");
          css.rel = "stylesheet";
          css.href = "https://unpkg.com/maplibre-gl@{_MAP_LIB_VERSION}/dist/maplibre-gl.css";
          document.head.appendChild(css);
          var script = document.createElement("script");
          script.src = "https://unpkg.com/maplibre-gl@{_MAP_LIB_VERSION}/dist/maplibre-gl.js";
          script.onload = function () {{
            loadEl.hidden = true;
            initMap();
          }};
          script.onerror = function () {{
            loadEl.disabled = false;
            loadEl.textContent = "Try loading the map again";
            if (loadStatusEl) loadStatusEl.textContent =
              "The map could not load. Use the complete-list control or paginated agency directory.";
          }};
          document.head.appendChild(script);
        }});
      }})();
    </script>"""  # noqa: S608 - static HTML template text, never executed as SQL
    return _page(
        title="Agency map — GTFS Scorecard",
        description=(
            "A world map of the feed scorecards currently covered, labeled and colored "
            "by GTFS data quality grade."
        ),
        canonical=f"{BASE_URL}/map/",
        wide=True,
        body=body,
    )


# The protomaps PMTiles client, pinned alongside MapLibre. It registers the
# pmtiles:// protocol so MapLibre can read a single range-requested archive of
# vector tiles straight from static hosting (no tile server). See ADR 0023.
_PMTILES_LIB_VERSION = "3.2.1"

# Where the committed national-routes archive lives, served by the same static
# host as the rest of the site (GitHub Pages, which honors HTTP range requests).
_NATIONAL_ROUTES_PMTILES = "/tiles/national-routes.pmtiles"

# Route-type colors for the all-routes map, paired with the words the legend
# shows, so meaning never rides on color alone (WCAG 1.4.1). Order is the legend
# order; the trailing entry is the catch-all for less common modes.
_ROUTE_TYPE_MAP_COLORS: list[tuple[str, str]] = [
    ("Bus", "#1A7A46"),
    ("Rail", "#8844AA"),
    ("Subway / metro", "#3344CC"),
    ("Tram / light rail", "#C03020"),
    ("Ferry", "#1B7FA8"),
    ("Trolleybus", "#B5651D"),
]
_ROUTE_TYPE_OTHER = ("Other modes", "#5a5a5a")


def _route_type_color_expr() -> list[Any]:
    """A MapLibre ``match`` expression: route ``type`` string -> line color."""
    expr: list[Any] = ["match", ["get", "type"]]
    for label, color in _ROUTE_TYPE_MAP_COLORS:
        expr.extend([label, color])
    expr.append(_ROUTE_TYPE_OTHER[1])  # fallback for unlisted modes
    return expr


def _grade_color_expr() -> list[Any]:
    """A MapLibre ``match`` expression: agency ``grade`` letter -> line color."""
    expr: list[Any] = ["match", ["get", "grade"]]
    for grade, color in _MAP_GRADE_COLOR.items():
        expr.extend([grade, color])
    expr.append("#5a5a5a")  # ungraded / unknown
    return expr


def _routes_map_script() -> str:
    """The MapLibre bootstrap for the all-routes coverage map.

    Reads the vector tiles from a single PMTiles archive over the pmtiles://
    protocol (range requests, no tile server), draws every agency's route lines,
    and lets the reader recolor by route type or agency grade. The canvas is a
    visual enhancement marked aria-hidden: it carries no keyboard tab stop and no
    zoom controls, because the operable equivalent is the agencies list and the
    per-agency route tables linked above it. prefers-reduced-motion is honored
    (no animated fly-to on click)."""
    type_expr = json_for_script(_route_type_color_expr())
    grade_expr = json_for_script(_grade_color_expr())
    return f"""    <script src="https://unpkg.com/maplibre-gl@{_MAP_LIB_VERSION}/dist/maplibre-gl.js"></script>
    <script src="https://unpkg.com/pmtiles@{_PMTILES_LIB_VERSION}/dist/pmtiles.js"></script>
    <script>
      (function () {{
        if (!window.maplibregl || !window.pmtiles) return;
        var reduce = window.matchMedia
          && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        var typeColor = {type_expr};
        var gradeColor = {grade_expr};
        var protocol = new pmtiles.Protocol();
        maplibregl.addProtocol("pmtiles", protocol.tile);
        var worldBounds = [[-180, -85], [180, 85]];
        var map = new maplibregl.Map({{
          container: "routes-map",
          style: "https://tiles.openfreemap.org/styles/positron",
          bounds: worldBounds,
          fitBoundsOptions: {{ padding: 16, duration: 0 }},
          attributionControl: false,
          keyboard: false
        }});
        // Take the canvas out of the tab order synchronously (not only on load),
        // so this aria-hidden map never briefly holds a focusable canvas while a
        // slower basemap style is still loading (WCAG aria-hidden-focus).
        map.getCanvas().setAttribute("tabindex", "-1");
        map.on("load", function () {{
          // The canvas is a visual layer only; the agencies list and per-agency
          // route tables are the operable equivalent, so keep it out of the tab
          // order (mirrors the aria-hidden container).
          map.getCanvas().setAttribute("tabindex", "-1");
          map.addSource("routes", {{
            type: "vector",
            url: "pmtiles://{_NATIONAL_ROUTES_PMTILES}",
            attribution: "GTFS Scorecard, CC BY 4.0"
          }});
          map.addLayer({{
            id: "routes-line", type: "line", source: "routes",
            "source-layer": "routes",
            layout: {{ "line-join": "round", "line-cap": "round" }},
            paint: {{ "line-color": typeColor, "line-width": 1.6, "line-opacity": 0.85 }}
          }});
          map.on("click", "routes-line", function (e) {{
            var p = e.features[0].properties;
            var div = document.createElement("div");
            var strong = document.createElement("strong");
            strong.textContent = (p.agency_name || p.agency) + ", route " + p.route;
            div.appendChild(strong);
            var sub = document.createElement("div");
            sub.textContent = p.type + ", grade " + p.grade;
            div.appendChild(sub);
            var link = document.createElement("a");
            link.href = "/agency/" + p.agency + "/";
            link.textContent = "Open this agency's scorecard";
            div.appendChild(link);
            new maplibregl.Popup().setLngLat(e.lngLat).setDOMContent(div).addTo(map);
          }});
          map.on("mouseenter", "routes-line", function () {{ map.getCanvas().style.cursor = "pointer"; }});
          map.on("mouseleave", "routes-line", function () {{ map.getCanvas().style.cursor = ""; }});
          // Recolor control: route type (default) or agency grade. Each radio
          // also toggles which text legend is shown.
          var radios = document.querySelectorAll('input[name="route-color-mode"]');
          function apply(mode) {{
            map.setPaintProperty("routes-line", "line-color",
              mode === "grade" ? gradeColor : typeColor);
            var typeLeg = document.getElementById("legend-type");
            var gradeLeg = document.getElementById("legend-grade");
            if (typeLeg) typeLeg.hidden = mode === "grade";
            if (gradeLeg) gradeLeg.hidden = mode !== "grade";
          }}
          radios.forEach(function (r) {{
            r.addEventListener("change", function () {{ if (r.checked) apply(r.value); }});
          }});
        }});
      }})();
    </script>"""


def _render_routes_page(summary: dict[str, Any]) -> str:
    """The all-routes coverage map: every feed record's route shapes on one canvas,
    rendered from a single PMTiles archive of vector tiles.

    This is an exploratory enhancement, not the conformant data interface. A
    map of route lines cannot be a literal data table, so the page leads
    with a prominent bypass to the equivalents that *are* AAA-conformant: the
    sortable scorecard list and the per-scorecard route tables. See docs/vpat.md.
    """
    agency_count = int(summary.get("agency_count") or 0)
    route_count = int(summary.get("route_count") or 0)

    type_legend_items = "".join(
        f'<li><span class="map-dot" style="background:{color}"></span>{esc(label)}</li>'
        for label, color in [*_ROUTE_TYPE_MAP_COLORS, _ROUTE_TYPE_OTHER]
    )
    grade_legend_items = "".join(
        f'<li><span class="map-dot" style="background:{color}"></span>Grade {grade}</li>'
        for grade, color in _MAP_GRADE_COLOR.items()
    )

    body = f"""    {_breadcrumb([("Home", "/"), ("All routes", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Every route, one map.</h1>
    <p class="page-lede">The route shapes of every tracked feed record, drawn from each
    feed's own <abbr title="General Transit Feed Specification">GTFS</abbr> and
    combined on a single map. {route_count} routes from {agency_count} feed records are
    on it. Recolor by route type or by the scorecard's data-quality grade, and select
    a line for the named operator and a link to its scorecard.</p>
    <p class="page-lede"><strong>This map is a visual extra, not the accessible way
    to read the data.</strong> A map of this many route lines can't be a data table.
    For a screen-reader and keyboard friendly view, use
    <a href="/agencies/">the alphabetical scorecard list</a>; each scorecard
    carries <a href="/agency/unitrans/">a route-by-route table</a> of its lines.</p>
    <section aria-labelledby="routes-map-h" class="route-map-section">
      <h2 id="routes-map-h" class="section-title">All tracked routes</h2>
      <a class="skip-link-inline" href="#routes-after-map">Skip to the accessible scorecard list</a>
      <fieldset class="map-colormode">
        <legend>Color routes by</legend>
        <label><input type="radio" name="route-color-mode" value="type" checked> Route type</label>
        <label><input type="radio" name="route-color-mode" value="grade"> Scorecard grade</label>
      </fieldset>
      <div id="routes-map" class="national-map" aria-hidden="true"></div>
      <ul class="map-legend" id="legend-type" aria-label="Route type colors">{type_legend_items}</ul>
      <ul class="map-legend" id="legend-grade" aria-label="Scorecard grade colors" hidden>{grade_legend_items}</ul>
    </section>
    <div id="routes-after-map" tabindex="-1"></div>
    <p class="page-lede">Read the data without the map:</p>
    <ul class="route-skip-targets">
      <li><a href="/app/">All scorecards</a>, searchable by name, country, subdivision, grade, and size.</li>
      <li><a href="/pulse/#changes">Coverage changes</a> since each feed's prior check.</li>
      <li>Each scorecard (for example <a href="/agency/unitrans/">Unitrans</a>) lists its
        routes and stops in a table.</li>
    </ul>
    <p class="fineprint">Routes are one representative shape per route, simplified for
    the combined view; zoom in for detail. Tiles are served as a single PMTiles
    archive over HTTP range requests. Basemap: OpenFreeMap, &copy; OpenStreetMap
    contributors. Data: this scorecard, CC BY 4.0.</p>
{_routes_map_script()}"""
    head_extra = (
        f'<link rel="stylesheet" '
        f'href="https://unpkg.com/maplibre-gl@{_MAP_LIB_VERSION}/dist/maplibre-gl.css">'
    )
    return _page(
        title="Every route on one map — GTFS Scorecard",
        description=(
            "A world vector map of every tracked feed record's transit routes, "
            "colored by route type or data-quality grade."
        ),
        canonical=f"{BASE_URL}/routes/",
        body=body,
        head_extra=head_extra,
    )


def _leaderboard_sections(
    board: dict[str, Any], histories: dict[str, list[dict[str, Any]]] | None = None
) -> str:
    """Render only same-feed changes from the legacy leaderboard payload.

    The function is kept for downstream callers of the v1 payload, but ignores
    ``top`` and ``bottom`` even if an old cached payload contains them. This is
    defense in depth for the no-absolute-rankings policy.
    """
    hist = histories or {}
    comparison = board.get("comparison") or {}

    def _trend_cell(r: dict[str, Any]) -> str:
        return f"<td>{_spark_mini(hist.get(str(r['id'])), str(r.get('name', r['id'])))}</td>"

    def _trips_cell(r: dict[str, Any]) -> str:
        t = r.get("annual_trips")
        return f"<td>{esc(f'{t:,}')}</td>" if t is not None else "<td></td>"

    def _move_table(rows: list[dict[str, Any]], caption: str) -> str:
        if not rows:
            return ""
        show_trips = any(r.get("annual_trips") is not None for r in rows)
        items = "".join(
            f'<tr><td><a href="/agency/{esc(r["id"])}/"><bdi>'
            f"{esc(r.get('name', r['id']))}</bdi></a></td>"
            f"<td>{esc(r.get('grade'))}</td><td>{esc(r.get('score'))}</td>"
            f"<td>{'+' if r['score_delta'] > 0 else ''}{esc(r['score_delta'])}</td>"
            f"{_trips_cell(r) if show_trips else ''}{_trend_cell(r)}</tr>"
            for r in rows
        )
        trips_th = "<th>Riders/yr</th>" if show_trips else ""
        return (
            f'<section class="feed-details"><h2 class="section-title">{esc(caption)}</h2>'
            '<table class="leaderboard"><thead><tr><th>Agency</th><th>Grade</th>'
            f"<th>Score</th><th>Change</th>{trips_th}<th>Trend</th></tr></thead>"
            f"<tbody>{items}</tbody></table></section>"
        )

    return f"""<div class="section-grid">
    {_move_table(board.get("most_improved", []), "Recent improvements")}
    {_move_table(board.get("most_declined", []), "Changes to review")}
    </div>
    <p class="fineprint">These rows compare each feed only with its own prior check when
    the rubric, scoring profile, validator, and measured category set are unchanged.
    Absolute rankings and individual percentiles are not published.
    The v1-compatible JSON is available at
    <a href="/api/v1/leaderboard.json">leaderboard.json</a>; its historical top and bottom
    arrays are always empty. {esc(comparison.get("note", ""))}</p>"""


_NEED_LABELS = {
    "high": "High need",
    "moderate": "Moderate need",
    "lower": "Lower need",
    "unknown": "Need unknown",
}

# Choropleth encoding for the equity need tiers. Color is never the only signal:
# each tier also carries a distinct SVG fill pattern (hatch density) and its name
# in the state's title text and the paired table, so the map reads in grayscale
# and to a screen reader (WCAG 1.4.1). Fills are the same family as the existing
# expired-feed choropleth in styles.css (good green to rust).
_NEED_TIER_FILL = {
    "high": "#b5482a",
    "moderate": "#d6894e",
    "lower": "#5b9c7a",
    "unknown": "#d8d2c4",
}
# Pattern id per tier (defined once in the SVG defs); "" means a plain fill.
_NEED_TIER_PATTERN = {
    "high": "needHatchDense",
    "moderate": "needHatch",
    "lower": "",
    "unknown": "",
}


def _equity_choropleth(states_geo: dict[str, Any], by_state: dict[str, dict[str, Any]]) -> str:
    """An inline SVG choropleth of the ACS need tiers, built from the committed,
    public-domain simplified state geometry (web/us-states.json, see ADR 0022).

    Each state is filled by tier color with a tier-specific hatch pattern, and
    carries a <title> naming the tier and the numbers, so the map is operable
    without color and to assistive tech. States with no overlay row render faint
    and inert. It is purely static (no script, no tiles), so reduced-motion needs
    nothing extra. The paired table below carries the same numbers."""
    geo = states_geo.get("states") or {}
    if not geo:
        return ""
    paths = []
    for name, d in geo.items():
        row = by_state.get(name)
        if not row:
            paths.append(
                f'<path d="{esc(d)}" class="need-state need-empty" aria-hidden="true"></path>'
            )
            continue
        tier = str(row.get("need_tier", "unknown"))
        fill = _NEED_TIER_FILL.get(tier, _NEED_TIER_FILL["unknown"])
        pattern = _NEED_TIER_PATTERN.get(tier, "")
        share = row.get("low_grade_share")
        comparable = row.get("comparison_eligible_count")
        feed_records = row.get("feed_record_count", row.get("agency_count", 0))
        noun = "feed record" if feed_records == 1 else "feed records"
        label = f"{name}: {_NEED_LABELS.get(tier, tier)}, {feed_records} {noun} covered"
        if (
            isinstance(comparable, int)
            and not isinstance(comparable, bool)
            and comparable > 0
            and isinstance(share, (int, float))
            and not isinstance(share, bool)
        ):
            comparable_noun = (
                "comparable feed record" if comparable == 1 else "comparable feed records"
            )
            label += f", {share}% on D or F across {comparable} {comparable_noun}"
        fill_attr = f"fill:{fill}"
        path = (
            f'<path d="{esc(d)}" class="need-state need-{esc(tier)}" '
            f'data-state="{esc(name)}" style="{fill_attr}">'
            f"<title>{esc(label)}</title></path>"
        )
        # A hatch overlay path for the higher tiers, drawn on top with the same
        # geometry so color is reinforced by texture in grayscale.
        if pattern:
            path += (
                f'<path d="{esc(d)}" class="need-hatch" '
                f'fill="url(#{pattern})" aria-hidden="true"></path>'
            )
        paths.append(path)
    legend = "".join(
        f'<span class="map-key"><span class="need-swatch need-{tier}" '
        f'aria-hidden="true"></span>{esc(_NEED_LABELS[tier])}</span>'
        for tier in ("high", "moderate", "lower")
    )
    return (
        '<figure class="us-map need-map">'
        f'<svg class="us-map-svg" viewBox="{esc(states_geo.get("viewBox", "0 0 960 600"))}" '
        'role="img" aria-labelledby="need-map-h need-map-desc">'
        '<title id="need-map-h">Transit need by state</title>'
        '<desc id="need-map-desc">Each state is shaded and hatched by its ACS transit-need '
        "tier; the same figures are in the state table below.</desc>"
        "<defs>"
        '<pattern id="needHatch" width="7" height="7" patternUnits="userSpaceOnUse" '
        'patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="7" '
        'stroke="#3a1d12" stroke-width="1.1" stroke-opacity="0.55"></line></pattern>'
        '<pattern id="needHatchDense" width="4" height="4" patternUnits="userSpaceOnUse" '
        'patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="4" '
        'stroke="#2a1109" stroke-width="1.2" stroke-opacity="0.6"></line></pattern>'
        "</defs>"
        f"{''.join(paths)}"
        "</svg>"
        f'<figcaption class="map-legend"><span class="map-key-lab">Need tier:</span> {legend}'
        '<span class="map-key need-empty-key"><span class="need-swatch need-empty" '
        'aria-hidden="true"></span>No tracked feeds</span></figcaption>'
        "</figure>"
    )


# Brushing between the equity choropleth and the state table: hovering (or, on
# touch, tapping) a state and its table row light each other up. A progressive
# enhancement over the static map and its accessible-primary table, so it adds no
# tab stops and the page reads unchanged with JavaScript off.
_EQUITY_BRUSH_JS = r"""    <script>
      (function () {
        var svg = document.querySelector(".need-map .us-map-svg");
        var tables = document.getElementById("equity-tables");
        if (!svg || !tables) return;
        var paths = {}, rows = {};
        svg.querySelectorAll("path[data-state]").forEach(function (p) {
          paths[p.getAttribute("data-state")] = p;
        });
        tables.querySelectorAll("tr[data-state-key]").forEach(function (r) {
          rows[r.getAttribute("data-state-key")] = r;
        });
        var current = null, pinned = null;
        function paint(key, on) {
          if (paths[key]) paths[key].classList.toggle("is-brushed", on);
          if (rows[key]) rows[key].classList.toggle("is-brushed", on);
        }
        function brush(key) {
          if (key === current) return;
          if (current !== null) paint(current, false);
          current = key;
          if (key !== null) paint(key, true);
        }
        function wire(el, key) {
          el.addEventListener("mouseenter", function () { brush(key); });
          el.addEventListener("mouseleave", function () { brush(pinned); });
          el.addEventListener("click", function () {
            pinned = (pinned === key) ? null : key;
            brush(pinned);
          });
        }
        Object.keys(paths).forEach(function (key) { wire(paths[key], key); });
        Object.keys(rows).forEach(function (key) { wire(rows[key], key); });
      })();
    </script>"""


def _render_equity_page(overlay: dict[str, Any], states_geo: dict[str, Any] | None = None) -> str:
    """The equity overlay page: high-need states carrying many weak feeds, so a
    program sees where bad data lands on riders with the fewest alternatives.
    Rendered from the published overlay (the equity workflow's ACS join); shows a
    neutral note when the overlay has not been computed yet.

    A state-level choropleth visualizes the ACS need tiers when both the overlay
    and the committed state geometry are present. The priority and per-state
    tables are the conformant primary: they carry every number the map encodes,
    reached by a 'Skip to the state tables' bypass before the map."""
    raw_comparison = overlay.get("comparison")
    comparison = raw_comparison if isinstance(raw_comparison, dict) else {}
    raw_eligible_count = comparison.get("eligible_count")
    comparable_count = (
        raw_eligible_count
        if isinstance(raw_eligible_count, int) and not isinstance(raw_eligible_count, bool)
        else 0
    )
    guarded_scores_available = comparable_count > 0
    priority = (overlay.get("priority") or []) if guarded_scores_available else []
    states = overlay.get("states") or []
    by_state = {str(s.get("state")): s for s in states}

    if not guarded_scores_available:
        table = ""
        lead = (
            "ACS transit-need tiers remain available, but score-based priority, state "
            "medians, and D/F shares are unavailable until current-contract checks create "
            "a comparable cohort. No state quality ranking is shown for this snapshot."
        )
    elif priority:
        rows = "".join(
            f"<tr><td>{esc(s['state'])}</td><td>{esc(s['low_grade_share'])}%</td>"
            f"<td>{esc(s['comparison_eligible_count'])}</td>"
            f"<td>{esc(s.get('median_score'))}</td></tr>"
            for s in priority
        )
        table = (
            '<section aria-labelledby="priority-h"><h2 class="section-title" id="priority-h">'
            "High-need states</h2>"
            '<table class="leaderboard"><thead><tr><th scope="col">State</th>'
            '<th scope="col">D/F share</th><th scope="col">Comparable feeds</th>'
            '<th scope="col">Median score</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></section>"
        )
        lead = (
            "High-need states (by ACS poverty, zero-vehicle, and disability shares), "
            "ordered by the share of their feeds on a D or F grade. This is where weak "
            "data lands on riders with the fewest alternatives."
        )
    else:
        table = ""
        lead = (
            "No state currently meets the high-need threshold (two or more of the ACS "
            "poverty, zero-vehicle, and disability indicators in their high band), or the "
            "ACS indicators have not loaded yet. It refreshes from Census ACS on a schedule."
        )

    # The full per-state table: the conformant equivalent of the choropleth, so
    # every state the map shades is also readable as text. A guarded score share
    # may order states within a need tier only when the comparison cohort exists.
    states_table = ""
    if states:
        tier_rank = {"high": 0, "moderate": 1, "lower": 2, "unknown": 3}
        ordered = sorted(
            states,
            key=lambda s: (
                tier_rank.get(str(s.get("need_tier")), 9),
                -float(s.get("low_grade_share") or 0) if guarded_scores_available else 0,
                str(s.get("state")),
            ),
        )

        def _score_cell(state: dict[str, Any], key: str, suffix: str = "") -> str:
            state_count = state.get("comparison_eligible_count")
            if not (
                guarded_scores_available
                and isinstance(state_count, int)
                and not isinstance(state_count, bool)
                and state_count > 0
            ):
                return "Not compared"
            value = state.get(key)
            return f"{esc(value)}{suffix}" if value is not None else "Not compared"

        srows = "".join(
            f'<tr data-state-key="{esc(s.get("state"))}">'
            f'<th scope="row">{esc(s.get("state"))}</th>'
            f"<td>{esc(_NEED_LABELS.get(str(s.get('need_tier')), s.get('need_tier')))}</td>"
            f"<td>{_score_cell(s, 'low_grade_share', '%')}</td>"
            f"<td>{esc(s.get('feed_record_count', s.get('agency_count')))}</td>"
            f"<td>{esc(s.get('comparison_eligible_count', 0))}</td>"
            f"<td>{_score_cell(s, 'median_score')}</td></tr>"
            for s in ordered
        )
        states_table = (
            '<section aria-labelledby="states-h"><h2 class="section-title" id="states-h">'
            "Every state</h2>"
            '<p class="page-lede">The ACS need tier for every state we track, with guarded '
            "score summaries only where a comparable feed cohort exists.</p>"
            '<table class="leaderboard"><thead><tr><th scope="col">State</th>'
            '<th scope="col">Need tier</th><th scope="col">D/F share</th>'
            '<th scope="col">Feed records</th><th scope="col">Comparable feeds</th>'
            '<th scope="col">Median score</th></tr></thead>'
            f"<tbody>{srows}</tbody></table></section>"
        )

    choropleth = ""
    skip = ""
    if states_geo and by_state:
        choropleth = _equity_choropleth(states_geo, by_state)
        if choropleth:
            skip = '<a class="skip-link-inline" href="#equity-tables">Skip to the state tables</a>'
    brush_script = _EQUITY_BRUSH_JS if choropleth else ""

    plain_summary = (
        "this highlights high-need states where a guarded score cohort also shows weak "
        "feeds, so help can go where it matters most."
        if guarded_scores_available
        else "this shows ACS transit-need tiers without making state quality comparisons "
        "until current-contract feed checks are available."
    )
    comparison_contract = _comparison_contract_text(comparison)
    return _page(
        title="Equity overlay — GTFS Scorecard",
        description="Where weak GTFS data meets high transit need, from Census ACS indicators.",
        canonical=f"{BASE_URL}/equity/",
        wide=True,
        body=_strip_blank_line_whitespace(
            f"""    {_breadcrumb([("Home", "/"), ("Equity overlay", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Equity overlay.</h1>
    <p class="page-lede">{lead}</p>
    {skip}
    {choropleth}
    <div id="equity-tables" tabindex="-1">
    {table}
    {states_table}
    </div>
    <p class="plain-summary"><strong>In plain words:</strong> {plain_summary} It never changes
    any feed's grade.</p>
    <p class="fineprint">Need tiers come from Census
    <abbr title="American Community Survey">ACS</abbr> (poverty, zero-vehicle households,
    disability share), joined to agencies by state. They prioritize data-quality help; they
    never change a grade. Score summaries use {comparable_count} canonical, non-duplicate feed
    scorecards under {comparison_contract}. The same data is at
    <a href="/api/v1/equity.json">the equity API (equity.json)</a>. State outlines:
    public-domain simplified geometry (docs/decisions/0022-equity-choropleth.md). State-level is
    a first cut; a tract-level refinement is in progress.</p>
    {brush_script}"""
        ),
    )


def _reporter_coverage_section(coverage: dict[str, Any] | None) -> str:
    """The reporter-side counts, in reporter units, beside the feed-side one.

    /ntd/ answers "how ready is this feed to certify" over this project's
    registry, and says so plainly. The question an FTA reviewer or a district
    liaison asks first is the other one: which obligated reporters have nothing
    to certify at all. That population was unreachable from a feed-outward join,
    so it was never counted (#278).

    Three things this section is careful about. Every number is a count of
    reporters, and the registry counts feed records, so the two are never added.
    A reporter with no GTFS link reported to FTA and no catalog match is a limit
    of what these sources can see, not a finding about the agency and never a
    zero; "has no feed" is never printed. And the range is published at both
    ends, because a name-based join is wide and pretending otherwise would be
    the overclaim. The link table is read by NTD ID and is self-reported: when
    the snapshot says it was not read, the section says so rather than quietly
    printing the older, wider range.
    """
    if not coverage:
        return ""
    obligated = coverage["obligated_reporters"]
    low = coverage["no_discoverable_feed_low"]
    high = coverage["no_discoverable_feed_high"]
    fta_read = bool(coverage.get("fta_links_read"))
    row_specs = [
        ("tracked_by_registry", "Matched to a feed this site tracks"),
        ("discoverable_elsewhere", "Feed found in another open catalog"),
    ]
    if fta_read:
        row_specs.append(
            ("fta_link_reported", "GTFS link reported to FTA, not matched to a catalog")
        )
    row_specs.append(("needs_human_review", "Name overlap only, needs a human"))
    rows = "".join(
        f"<tr><td>{esc(label)}</td><td>{esc(f'{coverage[key]:,}')}</td></tr>"
        for key, label in row_specs
    )
    if fta_read:
        last_row = "No GTFS link reported and no candidate in the catalogs read"
        lede = f"""between <strong>{esc(f"{low:,}")} and
      {esc(f"{high:,}")}</strong> have no GTFS link reported to FTA and no feed found in
      the three open catalogs this site reads (this project's registry, the Transitland
      Atlas, and the Mobility Database). The others either report a GTFS link to FTA or
      are matched to a feed in those catalogs. {NTD_RANGE_CAVEAT}"""
        fta_note = f""" {NTD_FTA_LINK_CAVEAT} It shows that the agency has told FTA
      where its feed is, not that the feed is current or valid. The link table has no
      report-year column, so it is matched by NTD ID against the Report Year
      {esc(coverage["report_year"])} reporters; it was retrieved
      {esc(coverage["fta_links_retrieved"])}."""
        absence = NTD_ABSENCE_CAVEAT
    else:
        last_row = "No candidate in the three catalogs read"
        lede = f"""between <strong>{esc(f"{low:,}")} and
      {esc(f"{high:,}")}</strong> have no feed found in the three open catalogs this site
      reads (this project's registry, the Transitland Atlas, and the Mobility Database).
      {NTD_RANGE_CAVEAT} The GTFS links agencies report to FTA were not read for this
      snapshot, so some reporters counted here do report a feed to FTA."""
        fta_note = ""
        absence = (
            "A reporter with no feed found in these catalogs is a limit of what they can "
            "see, not a finding about that agency"
        )
    return f"""<section class="feed-details" id="reporters">
      <h2 class="section-title">Reporters, not feeds</h2>
      <p class="page-lede">Of the <strong>{esc(f"{obligated:,}")} NTD reporters</strong>
      that operated at least one fixed-route mode in Report Year
      {esc(coverage["report_year"])}, {lede}</p>
      <table class="leaderboard"><thead><tr><th>Reporters</th><th>Count</th></tr></thead>
      <tbody>{rows}
      <tr><td>{esc(last_row)}</td><td>{esc(f"{low:,}")}</td></tr></tbody></table>
      <p class="fineprint">These are counts of NTD reporters. The
      {esc(f"{obligated:,}")} above is a different denominator from the tracked-feed
      count at the top of this page, which counts feed records: one operator can
      publish several, and a regional feed can carry many operators. The two are never
      added. {absence}, and the fix may belong to FTA's own
      crosswalk or to a catalog rather than to the agency.{fta_note} Report year
      {esc(coverage["report_year"])}, retrieved {esc(coverage["retrieved_utc"][:10])};
      sources and terms are in <code>data/ntd/PROVENANCE.md</code>.</p>
    </section>"""


def _render_ntd_page(
    payload: dict[str, Any],
    histories: dict[str, list[dict[str, Any]]] | None = None,
    state_pages: dict[str, str] | None = None,
) -> str:
    """The national NTD GTFS-readiness view, for an FTA or state-DOT
    program lead. Reads the same ntd.json the pipeline publishes (the published,
    valid, and current pillars rolled up across every tracked feed) and shows the
    headline share ready to certify plus a per-state breakdown, so a liaison can
    see where the gaps sit without opening each scorecard. It is a heads-up, not an
    official determination; the agency's own D-10 certification is the official one.
    """
    total = payload.get("total", 0)
    by_state = payload.get("by_state", {}) or {}
    if total:
        state_rows = "".join(
            f"<tr><td>{_state_cell(state, state_pages)}</td><td>{esc(c.get('ready', 0))}</td>"
            f"<td>{esc(c.get('at_risk', 0))}</td><td>{esc(c.get('not_ready', 0))}</td>"
            f"<td>{esc(c.get('total', 0))}</td></tr>"
            for state, c in sorted(by_state.items())
        )
        state_table = (
            '<section class="feed-details"><h2 class="section-title">By state</h2>'
            '<table class="leaderboard"><thead><tr><th>State</th><th>Ready</th>'
            "<th>At risk</th><th>Not ready</th><th>Total</th></tr></thead>"
            f"<tbody>{state_rows}</tbody></table>"
            + (
                '<p class="fineprint">A state name that is a link opens that state\'s '
                "Report Year 2026 list of tracked feeds, with the shapes.txt and agency_id "
                "checks for each.</p>"
                if state_pages
                else ""
            )
            + "</section>"
        )
        lead = (
            f"<strong>{esc(payload.get('pct_ready', 0))}% of {esc(total)} tracked feeds "
            "look ready to certify</strong> against four feed checks for RY2026: the "
            "feed is published at a working "
            "URL, it is valid, its calendar has not lapsed, and agency.txt provides "
            "agency_id for the P-50 crosswalk."
        )
    else:
        state_table = ""
        lead = "No feeds have been assessed for NTD readiness yet."
    reporter_section = _reporter_coverage_section(payload.get("reporter_coverage"))
    one_fix = payload.get("one_fix_from_ready") or []
    one_fix_total = payload.get("one_fix_total", len(one_fix))
    hist = histories or {}
    if one_fix:
        one_fix_rows = "".join(
            f'<tr><td><a href="/agency/{esc(r["id"])}/">{esc(r["name"])}</a></td>'
            f"<td>{esc(r.get('state') or '')}</td><td>{esc(r.get('fix', ''))}</td>"
            f"<td>{_spark_mini(hist.get(str(r['id'])), str(r['name']))}</td></tr>"
            for r in one_fix
        )
        shown_note = (
            f'<p class="fineprint">Showing {len(one_fix)} of {esc(one_fix_total)} feeds; '
            'the full list is in <a href="/ntd.json">ntd.json</a>.</p>'
            if one_fix_total > len(one_fix)
            else ""
        )
        one_fix_table = (
            '<h3 class="section-title">One fix from ready</h3>'
            '<p class="page-lede">Each of these feeds is a single fix away from looking '
            "ready to certify. The fix column is written to be forwarded as-is.</p>"
            '<table class="leaderboard"><thead><tr><th>Agency</th><th>State</th>'
            f"<th>The one fix</th><th>Trend</th></tr></thead><tbody>{one_fix_rows}</tbody></table>"
            f"{shown_note}"
        )
    else:
        one_fix_table = ""
    ry2026 = (
        '<section class="feed-details"><h2 class="section-title">Report year 2026: '
        "small and rural reporters join</h2>"
        '<p class="page-lede">Since Report Year 2023, NTD reporters with fixed-route '
        "service have had to publish and maintain GTFS. For RY2026, every submission must "
        "provide a stable agency_id for each represented reporter and crosswalk it to the "
        "reporter's NTD ID on P-50; agency_id does not need to equal that five-digit ID. "
        "In 2022 FTA proposed that a reporter without a GTFS feed could request a "
        "one-year waiver by documenting that it is seeking technical assistance; we have "
        "not confirmed how that waiver works under the current rule, so ask your NTD "
        "validation analyst. The same rule adds shapes.txt to the published feed: "
        '<a href="/ntd/shapes/">does your feed need shapes.txt, explained</a>.</p>'
        f"{one_fix_table}"
        '<p class="fineprint">Source: FTA\'s '
        '<a href="https://www.federalregister.gov/documents/2025/07/10/2025-12813/'
        'national-transit-database-reporting-changes-and-clarifications-for-report-years-2025-and-2026">'
        "NTD reporting changes for report years 2025 and 2026</a>. State programs can "
        'reach small agencies through the <a href="/program/all/">program rollups</a>, and any '
        "expired feed's page carries a ready-to-send outreach note.</p></section>"
    )
    return _page(
        title="NTD readiness — GTFS Scorecard",
        description=(
            "How many tracked transit feeds look ready for FTA National Transit "
            "Database GTFS certification, nationally and by state."
        ),
        canonical=f"{BASE_URL}/ntd/",
        wide=True,
        body=f"""    {_breadcrumb([("Home", "/"), ("NTD readiness", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">NTD readiness.</h1>
    <p class="page-lede">{lead}</p>
    <section class="feed-details"><h2 class="section-title">Where feeds stand</h2>
    <table class="leaderboard"><thead><tr><th>Status</th><th>Feeds</th></tr></thead>
    <tbody>
      <tr><td>Ready to certify</td><td>{esc(payload.get("ready", 0))}</td></tr>
      <tr><td>At risk</td><td>{esc(payload.get("at_risk", 0))}</td></tr>
      <tr><td>Not ready</td><td>{esc(payload.get("not_ready", 0))}</td></tr>
    </tbody></table></section>
    {reporter_section}
    {ry2026}
    {state_table}
    <p class="plain-summary"><strong>In plain words:</strong> since Report Year 2023, every
    NTD reporter with fixed-route or deviated-fixed-route service has to publish a valid,
    current GTFS feed and certify it each year. For RY2026, each represented reporter also
    needs a stable agency_id crosswalked on P-50. This page reads those four feed signals
    for every feed we track and rolls them up, so a program can see at a glance how its
    agencies are doing.</p>
    <p class="fineprint">This is a data-quality heads-up, not an official compliance
    determination. Each agency's annual
    <a href="https://www.transit.dot.gov/ntd">D-10 certification</a> is the official one.
    The same numbers are published as <abbr title="JavaScript Object Notation">JSON</abbr>
    at <a href="/ntd.json">ntd.json</a>.</p>""",
    )


# What the final notice says about shapes.txt, and what it leaves open. Quoted
# from 90 FR 30772-30773 (document 2025-12813): "FTA received 11 comments in
# support of the proposed change to make the shapes.txt file mandatory" and
# "FTA is adopting this change as proposed." The notice never mentions GTFS-Flex
# or demand-response service, and never says how many routes or trips the file
# must cover; the pages say so instead of paraphrasing a rule it does not state.
_SHAPES_NOTICE_QUOTE = (
    "FTA's final notice says it is making &ldquo;the shapes.txt file mandatory&rdquo; "
    "and adopting the change &ldquo;as proposed.&rdquo; It does not say how many routes "
    "or trips the file must cover, and it does not mention GTFS-Flex or other "
    "demand-response service."
)
_FLEX_SHAPES_CAVEAT = (
    "A feed in which every trip is GTFS-Flex demand-response service (riders are picked "
    "up in zones or time windows, not along a fixed path) is reported on its own row as "
    "a Flex-only feed and is not counted in the headline totals. The notice does not say "
    "whether such a feed is expected to include shapes.txt. A feed that also runs "
    "fixed-route trips stays in the count, even if it publishes Flex as well."
)

_FEDERAL_REGISTER_RY2026 = (
    "https://www.federalregister.gov/documents/2025/07/10/2025-12813/"
    "national-transit-database-reporting-changes-and-clarifications-for-report-years-2025-and-2026"
)


_FEDERAL_REGISTER_RY2026_PROPOSAL = (
    "https://www.federalregister.gov/documents/2024/10/31/2024-25341/"
    "national-transit-database-proposed-reporting-changes-and-clarifications-for-report-years-2025-and"
)
_FEDERAL_REGISTER_GTFS_WAIVER_PROPOSAL = (
    "https://www.federalregister.gov/documents/2022/07/07/2022-14502/"
    "national-transit-database-reporting-changes-and-clarifications"
)


def _state_cell(state: str, state_pages: dict[str, str] | None) -> str:
    """A state name in a table, linked to its RY2026 page when it has one."""
    href = (state_pages or {}).get(state)
    if href:
        return f'<a href="{esc(href)}">{esc(state)}</a>'
    return esc(state)


def _render_shapes_page(shapes: dict[str, Any], state_pages: dict[str, str] | None = None) -> str:
    """The shapes.txt RY2026 explainer (/ntd/shapes/): does your GTFS feed need
    shapes.txt, who FTA's requirement covers and when, how to check and fix a
    feed, and where tracked feeds stand nationally and per state.

    One page for two readers on the same external clock: the small-agency
    manager hearing about the requirement for the first time, and the reporter
    covering it (the for-reporters section is the story-shaped cut). The numbers
    come from the shapes rollup published in ntd.json and stay population-level;
    per-agency worklists live on the program pages, never here. Like every
    readiness surface, it states what a feed contains and does not certify
    anything; reporter type and waiver status live in the agency's own NTD
    filing.
    """
    canonical = f"{BASE_URL}/ntd/shapes/"
    total = shapes.get("total", 0)
    pct_ready = shapes.get("pct_ready", 0)
    by_state = shapes.get("by_state", {}) or {}
    flex_total = int(shapes.get("flex_only", 0) or 0)
    flex_by_state = shapes.get("flex_only_by_state", {}) or {}
    state_pages_note = (
        '<p class="fineprint">A state name that is a link opens that state\'s list of '
        "tracked feeds. A state appears there once at least "
        f"{MIN_STATE_PAGE_FEEDS} of its feeds have been checked for shapes.txt.</p>"
        if state_pages
        else ""
    )
    if total:
        state_rows = "".join(
            f"<tr><td>{_state_cell(state, state_pages)}</td><td>{esc(c.get('ready', 0))}</td>"
            f"<td>{esc(c.get('at_risk', 0))}</td><td>{esc(c.get('not_ready', 0))}</td>"
            f"<td>{esc(c.get('total', 0))}</td><td>{esc(flex_by_state.get(state, 0))}</td></tr>"
            for state, c in sorted(by_state.items())
        )
        numbers = (
            '<section class="feed-details"><h2 class="section-title">Where tracked feeds '
            "stand</h2>"
            f'<p class="page-lede">Across the {esc(total)} US feeds this site tracks and '
            f"checks, <strong>{esc(pct_ready)}% carry a shape for every trip</strong>. "
            "The rest have the file to add or finish before their report year."
            + (
                f" A further {esc(flex_total)} Flex-only "
                f"{'feed is' if flex_total == 1 else 'feeds are'} reported separately below."
                if flex_total
                else ""
            )
            + "</p>"
            f'<p class="fineprint">{_FLEX_SHAPES_CAVEAT}</p>'
            '<table class="leaderboard"><thead><tr><th>Coverage</th><th>Feeds</th></tr></thead>'
            "<tbody>"
            f"<tr><td>Every trip has a shape</td><td>{esc(shapes.get('ready', 0))}</td></tr>"
            "<tr><td>Some trips are missing one</td>"
            f"<td>{esc(shapes.get('at_risk', 0))}</td></tr>"
            f"<tr><td>No shapes yet</td><td>{esc(shapes.get('not_ready', 0))}</td></tr>"
            f"<tr><td>Flex-only feed (not counted above)</td><td>{esc(flex_total)}</td></tr>"
            "</tbody></table>"
            '<h3 class="section-title">By state</h3>'
            '<table class="leaderboard"><thead><tr><th>State</th><th>Full</th>'
            "<th>Partial</th><th>None</th><th>Checked</th><th>Flex-only</th></tr></thead>"
            f"<tbody>{state_rows}</tbody></table>"
            f"{state_pages_note}</section>"
        )
        reporter_numbers = (
            f"<p>&ldquo;Of {esc(total)} tracked US transit feeds checked, "
            f"{esc(pct_ready)}% include a shape for every trip.&rdquo; "
            "The per-state counts above support a local cut, counted over the covered "
            "set with the state named. The same numbers are machine-readable in "
            '<a href="/ntd.json">ntd.json</a>.</p>'
        )
    else:
        numbers = (
            '<section class="feed-details"><h2 class="section-title">Where tracked feeds '
            'stand</h2><p class="page-lede">No feeds have been checked for shape coverage '
            "yet.</p></section>"
        )
        reporter_numbers = (
            "<p>Once the coverage rollup has run, this page carries the national and "
            "per-state numbers; the machine-readable copy lives in "
            '<a href="/ntd.json">ntd.json</a>.</p>'
        )
    body = f"""    {_breadcrumb([("Home", "/"), ("NTD readiness", "/ntd/"), ("shapes.txt, explained", None)])}
    <a class="backlink" href="/ntd/">&larr; NTD readiness</a>
    <h1 class="page-title">Does your GTFS feed need shapes.txt?</h1>
    <p class="page-lede">If your agency reports fixed-route or deviated-fixed-route service
    to the <abbr title="Federal Transit Administration">FTA</abbr>'s National Transit
    Database, yes: the GTFS feed you publish needs to include shapes.txt. Full Reporters
    have needed it since Report Year 2025, and Reduced, Rural, and Tribal Reporters join
    in Report Year 2026.</p>

    <section class="feed-details"><h2 class="section-title">What shapes.txt is</h2>
    <p>shapes.txt is the file in a GTFS feed that traces each trip's path along the street
    or rail line, point by point. Trip planners use it to draw your routes on the map.
    A feed without it still lists stops and times, but an app can only connect the stops
    with straight lines, so the map shows vehicles cutting across blocks they never
    travel.</p>
    <p>Each row in trips.txt points at a path through its shape_id column. Full coverage
    means every trip carries a shape_id that matches a path in shapes.txt.</p></section>

    <section class="feed-details"><h2 class="section-title">Who needs it, and when</h2>
    <p>FTA's July 2025 final rule added shapes.txt to the GTFS that
    <abbr title="National Transit Database">NTD</abbr> reporters with fixed-route or
    deviated-fixed-route service publish and certify each year on the D-10 form. The
    requirement phases in by reporter type:</p>
    <table class="leaderboard"><thead><tr><th>NTD reporter type</th>
    <th>shapes.txt required from</th></tr></thead><tbody>
      <tr><td>Full Reporters</td><td>Report Year 2025</td></tr>
      <tr><td>Reduced, Rural, and Tribal Reporters</td><td>Report Year 2026</td></tr>
    </tbody></table>
    <p>Report Year 2026 is the step that reaches most small agencies, many of them
    publishing GTFS under the NTD requirement for the first time. In 2022 FTA proposed
    that a reporter without a GTFS feed could request a one-year waiver by documenting
    that it is seeking technical assistance
    (<a href="{_FEDERAL_REGISTER_GTFS_WAIVER_PROPOSAL}">the 2022 proposal</a>). We have
    not confirmed how that waiver works under the current rule, so ask your NTD
    validation analyst. Your reporter type and any waiver live in your own NTD filing,
    not on this site.</p>
    <p class="fineprint">Source: FTA's
    <a href="{_FEDERAL_REGISTER_RY2026}">NTD reporting changes for report years 2025 and
    2026</a>. Reporters with no fixed-route or deviated-fixed-route service are outside
    the GTFS requirement.</p></section>

    <section class="feed-details"><h2 class="section-title">Check whether your feed has it</h2>
    <p>The shapes.txt check already runs on every US feed this site tracks: open
    <a href="/agencies/">your agency's scorecard page</a> and look for &ldquo;shapes.txt
    covers your trips&rdquo; in the NTD GTFS readiness section. If your agency is
    not tracked here, <a href="/try.html">paste your feed's URL</a> to grade it in about a
    minute, or run <a href="/check/">the pre-publish check</a> on an export you have not
    published yet; that one reads the zip in your browser and uploads nothing.</p>
    <p>{_SHAPES_NOTICE_QUOTE} This site counts something simpler and stricter: whether
    every trip in trips.txt carries a shape_id that matches a path in shapes.txt.</p></section>

    <section class="feed-details"><h2 class="section-title">How to add it</h2>
    <p>Shape data usually comes from the software that builds your feed, not from
    hand-drawn maps. If a vendor or scheduling tool produces your GTFS export, ask for
    shapes.txt in the export, with trips.shape_id set to match. If some trips already have
    shapes, the remaining work is to fill in the rest so every trip has a path.</p>
    <p>After you republish, the next completed scoring run re-checks your feed and the readiness line
    on your agency's page updates on its own.</p></section>

    {numbers}

    <section class="feed-details"><h2 class="section-title">For reporters: the Report Year
    2026 story</h2>
    <p>The story here is population-level: a federal data requirement reaches the smallest
    transit agencies in Report Year 2026, and a measurable share of published feeds do not
    carry the file yet. When FTA proposed the requirement in October 2024, it estimated
    that over one-third of all reporters already maintained the file
    (<a href="{_FEDERAL_REGISTER_RY2026_PROPOSAL}">the proposal</a>); the final notice does
    not repeat the estimate.</p>
    {reporter_numbers}
    <p>Two claims these numbers do not support. First, &ldquo;Agency X is out of
    compliance&rdquo;: reporter type and waiver status live in an agency's own NTD filing,
    and this site reads published feeds, not filings; it states what a feed contains and
    certifies nothing. Second, a worst-agencies ranking: the site covers the feeds it
    tracks, so absence means not covered, never failing, and these denominators differ
    from FTA's (tracked feeds, not all NTD reporters). Attribution and more guidance:
    <a href="/press/">writing about this data</a>.</p></section>

    <p class="fineprint">This page is a data-quality heads-up, not an official compliance
    determination or legal advice. The official record is each agency's own NTD filing and
    annual <a href="https://www.transit.dot.gov/ntd">D-10 certification</a>.</p>"""
    jsonld = _tech_article_jsonld(
        headline="Does your GTFS feed need shapes.txt? The RY2026 NTD requirement, explained",
        description=(
            "Who FTA's shapes.txt requirement covers, the Report Year 2026 phase-in for "
            "small transit agencies, and how to check and fix a GTFS feed."
        ),
        canonical=canonical,
        about={"@type": "Thing", "name": "GTFS shapes.txt NTD requirement"},
    )
    return _page(
        title="Does your GTFS feed need shapes.txt? RY2026 NTD requirement",
        description=(
            "Who FTA's shapes.txt requirement covers, the Report Year 2026 phase-in for "
            "small transit agencies, how to check your feed, and where tracked feeds stand."
        ),
        canonical=canonical,
        wide=True,
        body=body,
        jsonld=jsonld,
    )


_STATE_SHAPES_LABELS = {
    "flex_only": "Flex-only feed",
    "ready": "Every trip has a shape",
    "at_risk": "Some trips are missing a shape",
    "not_ready": "No shapes yet",
}
_STATE_AGENCY_ID_LABELS = {
    "ready": "Provided in agency.txt",
    "at_risk": "Needs attention",
    "not_ready": "Missing from agency.txt",
}


def _state_shapes_cell(row: StateFeedRow) -> str:
    if row.shapes is None:
        return "Not checked yet"
    label = _STATE_SHAPES_LABELS.get(row.shapes, row.shapes)
    if row.shapes == "at_risk" and row.total_trips and row.trips_with_shape is not None:
        label += f" ({row.trips_with_shape:,} of {row.total_trips:,} trips have one)"
    if row.shapes == "flex_only" and row.total_trips is not None:
        label += f" ({row.trips_with_shape or 0:,} of {row.total_trips:,} trips have a shape)"
    return label


def _state_reporters_section(
    state: str, reporters: list[StateReporter] | None, coverage: dict[str, Any] | None
) -> str:
    """The state's NTD reporters by match status, in reporter units.

    The feed table above lists what this site tracks. A state program asks the
    other question: of the reporters on FTA's roster for this state, how many
    already match a feed someone can read. This regroups the committed national
    snapshot by state and adds no measurement of its own.

    The page prints counts only. Reporter names are in the CSV the section links,
    labeled with the same plain-language status, so a name never sits in the
    page beside a row that could be read as a finding. Nothing renders when the
    snapshot did not reconcile or the state has no reporters in it.
    """
    if not reporters or not coverage:
        return ""
    counts = state_reporter_counts(reporters)
    fta_read = bool(coverage.get("fta_links_read"))
    statuses = [s for s in REPORTER_STATUS_ORDER if fta_read or s != "fta_link"]
    total = len(reporters)
    tracked = sum(counts["tracked"].values())
    joining = sum(1 for r in reporters if r.reporter_type in RY2026_REPORTER_TYPES)
    head = "".join(f"<th>{esc(t.removesuffix(' Reporter'))}</th>" for t in REPORTER_TYPE_ORDER)
    body = "".join(
        f"<tr><td>{esc(REPORTER_STATUS_LABELS[status])}</td>"
        + "".join(f"<td>{esc(counts[status][t])}</td>" for t in REPORTER_TYPE_ORDER)
        + f"<td>{esc(sum(counts[status].values()))}</td></tr>"
        for status in statuses
    )
    fta_note = f" {NTD_FTA_LINK_CAVEAT}" if fta_read else ""
    return f"""<section class="feed-details" id="reporters">
    <h2 class="section-title">NTD reporters in {esc(state)}</h2>
    <p>FTA's Report Year {esc(coverage["report_year"])} roster lists
    <strong>{esc(total)} {esc(state)} {"reporter" if total == 1 else "reporters"}</strong>
    with fixed-route service. {esc(tracked)} of them {"matches" if tracked == 1 else "match"}
    a feed this site tracks. Reduced and Rural Reporters, the group the shapes.txt
    requirement reaches in Report Year 2026, make up {esc(joining)} of the {esc(total)}.</p>
    <table class="leaderboard"><thead><tr><th>Reporters</th>{head}<th>All</th></tr></thead>
    <tbody>{body}</tbody></table>
    <p>For a state program checking its own list:
    <a href="reporters.csv" download>download the {esc(state)} reporter worklist (CSV)</a>.
    It has one row per reporter with the status shown above.</p>
    <p class="fineprint">These are counts of NTD reporters, a different unit from the
    tracked feeds listed above: one operator can publish several feed records, and a
    regional feed can carry many operators. The two are never added.
    {NTD_ABSENCE_CAVEAT}, and the fix may belong to FTA's own crosswalk or to a catalog
    rather than to the agency. A name-based match can miss an agency whose legal name
    and public name differ.{fta_note} Retrieved {esc(coverage["retrieved_utc"][:10])};
    sources and terms are in <code>data/ntd/PROVENANCE.md</code>.</p></section>"""


def _render_ntd_state_page(
    state: str,
    rows: list[StateFeedRow],
    reporters: list[StateReporter] | None = None,
    coverage: dict[str, Any] | None = None,
) -> str:
    """One state's Report Year 2026 view (/ntd/states/<slug>/): which tracked feeds
    in the state carry shapes.txt for every trip and provide agency_id, as a
    worklist for the manager asking about one feed and the state program asking
    about all of them.

    Counts cover only the feeds where the check ran. A feed it did not run for is
    listed as "Not checked yet" and left out of every count, so a missing
    measurement never reads as a pass or a failure. The page states what a
    published feed contains; reporter type, waivers, and filing dates live in each
    agency's own NTD filing and in FTA's reporting calendar, and are not shown.
    """
    measured = [r for r in rows if r.shapes is not None]
    counted = [r for r in measured if r.shapes != "flex_only"]
    flex_only = len(measured) - len(counted)
    full = sum(1 for r in measured if r.shapes == "ready")
    partial = sum(1 for r in measured if r.shapes == "at_risk")
    none_yet = sum(1 for r in measured if r.shapes == "not_ready")
    unchecked = len(rows) - len(measured)
    flex_lede = (
        f" {esc(flex_only)} more {'is a Flex-only feed' if flex_only == 1 else 'are Flex-only feeds'}"
        " (every trip is demand-response service), listed below and not counted in these numbers."
        if flex_only
        else ""
    )
    slug = state_slug(state)
    canonical = f"{BASE_URL}/ntd/states/{slug}/"
    table_rows = "".join(
        f'<tr><td><a href="/agency/{esc(r.id)}/">{esc(r.name)}</a></td>'
        f"<td>{esc(_state_shapes_cell(r))}</td>"
        f"<td>{esc(_STATE_AGENCY_ID_LABELS.get(r.agency_id or '', 'Not checked yet'))}</td></tr>"
        for r in rows
    )
    unchecked_note = (
        f"<p>{esc(unchecked)} of the {esc(len(rows))} feeds listed "
        f"{'has' if unchecked == 1 else 'have'} not been checked for shapes.txt yet. "
        "They are listed as not checked and left out of the counts above.</p>"
        if unchecked
        else ""
    )
    shape_links = [
        f'<a href="/fix/{code}/">{code}</a>'
        for code in ("unused_shape", "stop_too_far_from_shape")
        if code in _fix_codes_with_pages()
    ]
    shape_guides = (
        " Two validator notices commonly follow new shapes: " + " and ".join(shape_links) + "."
        if shape_links
        else ""
    )
    body = f"""    {_breadcrumb([("Home", "/"), ("NTD readiness", "/ntd/"), ("shapes.txt, explained", "/ntd/shapes/"), (state, None)])}
    <a class="backlink" href="/ntd/shapes/">&larr; shapes.txt, explained</a>
    <h1 class="page-title">{esc(state)} transit feeds and the NTD shapes.txt requirement.</h1>
    <p class="page-lede">Of the {esc(len(counted))} {esc(state)} feeds this site tracks and
    has checked for shapes.txt, <strong>{esc(full)} carry a shape for every trip</strong>,
    {esc(partial)} cover some trips, and {esc(none_yet)} {"has" if none_yet == 1 else "have"} no shapes yet.{flex_lede}</p>

    <section class="feed-details"><h2 class="section-title">What the requirement says</h2>
    <p>FTA's July 2025 final notice makes shapes.txt part of the GTFS that NTD reporters with
    fixed-route service publish: Full Reporters from Report Year 2025, and Reduced, Rural,
    and Tribal Reporters from Report Year 2026. The same notice makes agency_id a required
    field from Report Year 2025, where it had been required only when a feed names several
    agencies. This page does not say which reporter type a feed belongs to, and filing dates
    are FTA's to set: check your reporter type in your own NTD filing and the due date in
    FTA's NTD reporting calendar. See
    <a href="/ntd/shapes/">the shapes.txt explainer</a> for the rule and its sources.</p></section>

    <section class="feed-details"><h2 class="section-title">Tracked {esc(state)} feeds</h2>
    <table class="leaderboard"><thead><tr><th>Agency</th><th>shapes.txt</th>
    <th>agency_id</th></tr></thead><tbody>{table_rows}</tbody></table>
    <p class="fineprint">{_FLEX_SHAPES_CAVEAT}</p>
    {unchecked_note}
    <p class="fineprint">{_SHAPES_NOTICE_QUOTE} The
    shapes.txt column counts something simpler and stricter: whether every trip in trips.txt
    carries a shape_id that matches a path in shapes.txt. The agency_id column reads agency.txt
    only; the notice also names routes.txt and fare_attributes.txt. Each row reflects the
    feed's most recent scoring run. Absence from this list means a feed is not tracked here, not that it
    is out of compliance.</p></section>

    {_state_reporters_section(state, reporters, coverage)}

    <section class="feed-details"><h2 class="section-title">If your feed is on the list</h2>
    <p>Ask whoever builds your GTFS export for shapes.txt with trips.shape_id set to
    match, republish, and the next completed scoring run re-checks the feed.{shape_guides}</p>
    <p>Not tracked here? <a href="/try.html">Paste your feed's URL</a> to grade it in about
    a minute, or run <a href="/check/">the pre-publish check</a> on an export you have not
    published yet; that one reads the zip in your browser and uploads nothing.</p></section>

    <p class="fineprint">This page is a data-quality heads-up, not an official compliance
    determination or legal advice. The official record is each agency's own NTD filing and
    annual <a href="https://www.transit.dot.gov/ntd">D-10 certification</a>. Source:
    <a href="{_FEDERAL_REGISTER_RY2026}">NTD reporting changes for report years 2025 and
    2026</a>.</p>"""
    description = (
        f"Which tracked {state} transit feeds carry shapes.txt for every trip and provide "
        "agency_id, two items in FTA's NTD GTFS requirement."
    )
    jsonld = _tech_article_jsonld(
        headline=f"{state} transit feeds and the NTD shapes.txt requirement",
        description=description,
        canonical=canonical,
        about={"@type": "Thing", "name": "GTFS shapes.txt NTD requirement"},
    )
    return _page(
        title=_ntd_state_title(state),
        description=description,
        canonical=canonical,
        wide=True,
        body=body,
        jsonld=jsonld,
    )


def _ntd_state_title(state: str) -> str:
    """The NTD state page title: what an agency searching for it types first.

    ADR 0081: "<state> transit GTFS for NTD" names the search, and the tail
    names the two checks the page lists. A state name too long for the full
    tail takes the shorter one; the page never claims a check it does not run.
    """
    for tail in (": shapes.txt and agency_id", ": shapes.txt check"):
        title = f"{state} transit GTFS for NTD{tail}"
        if len(title) <= _TITLE_MAX:
            return title
    stem = " transit GTFS for NTD"
    return f"{_ellipsize_words(state, _TITLE_MAX - len(stem))}{stem}"


def _write_ntd_state_pages(
    write: Callable[..., None], artifacts: list[dict[str, Any]]
) -> dict[str, str]:
    """Write one page per state with enough measured feeds
    (``ntd.MIN_STATE_PAGE_FEEDS``): the same RY2026 checks as a worklist, for the
    manager asking about one feed and the state program asking about all of them.
    Returns state name -> site path for the hub tables to link."""
    links: dict[str, str] = {}
    # Reporter-side rows, regrouped by state. Both are None together when the
    # committed snapshot does not reconcile, and the section then renders nowhere.
    coverage = published_reporter_coverage()
    by_state = state_reporters() if coverage is not None else None
    for state, rows in ntd_state_pages(artifacts).items():
        links[state] = f"/ntd/states/{state_slug(state)}/"
        reporters = (by_state or {}).get(state)
        if reporters and coverage:
            write(
                f"ntd/states/{state_slug(state)}/reporters.csv",
                state_reporter_csv(reporters, report_year=coverage["report_year"]),
            )
        write(
            f"ntd/states/{state_slug(state)}/index.html",
            _render_ntd_state_page(state, rows, reporters, coverage),
            f"{BASE_URL}{links[state]}",
            # The newest scoring run among the feeds the page lists.
            lastmod=newest_data_date(r.snapshot_date for r in rows),
        )
    return links


def _render_disappeared_page() -> str:
    """The symptom-first explainer (/guide/disappeared-from-trip-planners/): why an
    agency's service vanishes from Google Maps, Apple Maps, and Transit, and the
    order to check the causes.

    Riders and managers search the symptom ("bus route not showing in google
    maps"), not a notice code, so this page meets that query in plain language
    and funnels to the fix library, the agency's own scorecard page, and the
    pre-publish check. Static content: no rollup payload, so the page stands
    whether or not any pipeline has run. Like every page here, it explains and
    never shames; the premise is that the buses are still running and the data
    stopped saying so.
    """
    canonical = f"{BASE_URL}/guide/disappeared-from-trip-planners/"
    body = f"""    {_breadcrumb([("Home", "/"), ("Why agencies disappear from trip planners", None)])}
    <h1 class="page-title">Why did my agency disappear from Google Maps?</h1>
    <p class="page-lede">The buses are still running, but riders opening Google Maps,
    Apple Maps, or the Transit app can no longer find them. When that happens, the
    service did not stop; the data did. Trip planners read your published GTFS feed on
    their own schedule, and they drop service silently when the feed goes stale, breaks,
    or moves. These are the causes, in the order worth checking.</p>

    <section class="feed-details"><h2 class="section-title">1. The feed expired</h2>
    <p>The most common cause. Every GTFS feed carries service calendars, and many carry
    an explicit end date in feed_info.txt. The day the last calendar runs out, planners
    stop showing your trips, without warning riders first. The fix is usually a same-day
    re-export; the durable fix is publishing on a schedule so expiry never gets close.</p>
    <p>Start with <a href="/fix/scorecard_feed_expired/">the feed has already expired</a>,
    and the early warnings for a feed expiring
    <a href="/fix/feed_expiration_date7_days/">within 7 days</a> or
    <a href="/fix/feed_expiration_date30_days/">within 30 days</a>.</p></section>

    <section class="feed-details"><h2 class="section-title">2. The feed URL stopped
    working</h2>
    <p>Planners fetch your feed from a fixed URL. A website redesign that moves the zip
    file, a lapsed TLS certificate, or a host outage all look the same from the outside:
    the fetch fails, and after enough failed fetches your service ages out of the apps.
    This is easy to miss because the website itself may look fine to a person.</p>
    <p>Your agency's scorecard page shows when this site last fetched your feed
    successfully; a long-failing fetch there usually means the planners are failing
    too. (Details on how this site fetches feeds are on the
    <a href="/fetcher/">fetcher page</a>.)</p></section>

    <section class="feed-details"><h2 class="section-title">3. The calendar has a gap or
    lives too far in the future</h2>
    <p>A feed can be current and still describe no service for the next few weeks, for
    example when an export carries next quarter's calendars but drops the current
    one. Riders see nothing during the gap. See
    <a href="/fix/big_gap_in_service/">a big gap in service</a> and
    <a href="/fix/expired_calendar/">expired service calendars</a>.</p></section>

    <section class="feed-details"><h2 class="section-title">4. The feed moved and the
    aggregators were not told</h2>
    <p>Publishing a feed at a new URL is not enough; the places planners discover feeds
    have to learn the new address too. That usually means updating your entry in the
    <a href="https://mobilitydatabase.org/">Mobility Database</a>, your listing with any
    state or regional data program, and your feed configuration in
    <a href="https://support.google.com/transitpartners/">Google's transit partner
    tools</a> if your agency manages one. If this site tracks your feed at an old
    address, <a href="/submit.html">tell us the new one</a>.</p></section>

    <section class="feed-details"><h2 class="section-title">5. An export change broke the
    feed</h2>
    <p>Less common, but a scheduling-software upgrade or a settings change can produce a
    feed with errors severe enough that a planner rejects the whole file. The free
    <a href="/check/">pre-publish check</a> runs the canonical validator in your browser
    before the feed goes out the door, so a broken export never reaches riders.</p></section>

    <section class="feed-details"><h2 class="section-title">Check your feed right now</h2>
    <p>Find your agency on <a href="/agencies/">the agency list</a> for its current
    grade, refresh status, and expiry outlook, or run
    <a href="/try.html">an instant score</a> on any feed URL. If you maintain a feed,
    <a href="/subscribe.html">subscribe to feed-health alerts</a> and the expiration
    warning arrives before the silence does.</p></section>

    <p class="fineprint">Each trip planner ingests feeds on its own rules and timetable,
    so this page describes the common causes, not any planner's official policy. The
    durable protection is the same in every case: publish on a schedule, and watch the
    feed the way riders depend on it.</p>"""
    jsonld = _tech_article_jsonld(
        headline="Why did my agency disappear from Google Maps?",
        description=(
            "The five reasons a transit agency's service vanishes from Google Maps, Apple "
            "Maps, and Transit, in the order to check them: expired feeds, broken feed "
            "URLs, calendar gaps, unannounced feed moves, and broken exports."
        ),
        canonical=canonical,
        about={"@type": "Thing", "name": "GTFS feed troubleshooting"},
    )
    return _page(
        title="Why did my agency disappear from Google Maps? — GTFS Scorecard",
        description=(
            "The buses are still running but riders can't find them: the five GTFS feed "
            "problems that make a transit agency vanish from trip planners."
        ),
        canonical=canonical,
        wide=True,
        body=body,
        jsonld=jsonld,
    )


_ACCESS_BAND_LABELS = {
    "most": "Nearly every stop marked",
    "some": "Some stops marked",
    "none": "No accessibility data yet",
}


def _portable_rollup_table(
    countries: list[dict[str, Any]], columns: list[tuple[str, str, str]]
) -> str:
    """Country-first aggregate table with nested covered subdivisions.

    ``columns`` is ``(payload key, heading, suffix)``. The API remains the
    authoritative machine contract; this is its small accessible HTML twin.
    """
    if not countries:
        return ""

    def cells(row: dict[str, Any]) -> str:
        parts = []
        for key, _label, suffix in columns:
            value = row.get(key)
            rendered = "&mdash;" if value is None else f"{esc(value)}{suffix}"
            parts.append(f"<td>{rendered}</td>")
        return "".join(parts)

    rows: list[str] = []
    subdivision_disclosures: list[str] = []
    headings = "".join(f'<th scope="col">{esc(label)}</th>' for _key, label, _ in columns)
    for country in countries:
        label = str(country.get("country_name") or country.get("country_code") or "Unlocated")
        rows.append(f'<tr><th scope="row"><bdi>{esc(label)}</bdi></th>{cells(country)}</tr>')
        subdivisions = country.get("subdivisions") or []
        if not subdivisions:
            continue
        subdivision_rows: list[str] = []
        for subdivision in subdivisions:
            sub_label = str(subdivision.get("subdivision_name") or "Unlocated")
            subdivision_rows.append(
                f'<tr><th scope="row"><span aria-hidden="true">↳ </span><bdi>{esc(sub_label)}</bdi>'
                f'<span class="visually-hidden">, <bdi>{esc(label)}</bdi></span></th>'
                f"{cells(subdivision)}</tr>"
            )
        noun = "subdivision" if len(subdivisions) == 1 else "subdivisions"
        subdivision_disclosures.append(
            '<details class="subdivision-rollup"><summary>Show '
            f"{len(subdivisions)} covered {noun} in <bdi>{esc(label)}</bdi></summary>"
            '<div class="table-wrap"><table class="leaderboard">'
            f'<caption class="visually-hidden">Covered subdivisions in {esc(label)}</caption>'
            f'<thead><tr><th scope="col">Subdivision</th>{headings}</tr></thead>'
            f"<tbody>{''.join(subdivision_rows)}</tbody></table></div></details>"
        )
    return (
        '<section class="feed-details"><h2 class="section-title">By country and subdivision</h2>'
        '<div class="table-wrap"><table class="leaderboard"><thead><tr>'
        f'<th scope="col">Location</th>{headings}</tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div>"
        f"{''.join(subdivision_disclosures)}</section>"
    )


def _access_sections(coverage: dict[str, Any]) -> str:
    """The accessibility-data coverage sections, inside the What-feeds-publish
    page: how many feeds let a wheelchair user plan a trip at all (the share of
    stops carrying ``wheelchair_boarding``), across the corpus and by U.S. state, with the
    most complete feeds highlighted. Changes no grade; framed as coverage to
    build on, for the advocate and the program staff who support them."""
    count = coverage.get("measured_feed_record_count", coverage.get("agency_count", 0))
    comparable_count = _guarded_comparison_count(coverage)
    raw_count = coverage.get("feed_record_count", 0)
    bands = coverage.get("bands", {})
    if comparable_count > 0 and count:
        band_rows = "".join(
            f"<tr><td>{esc(_ACCESS_BAND_LABELS.get(key, key))}</td>"
            f"<td>{esc(bands.get(key, 0))}</td></tr>"
            for key in ("most", "some", "none")
        )
        band_chart = _service_bar_chart(
            [
                (
                    _ACCESS_BAND_LABELS[key],
                    round(100 * int(bands.get(key, 0)) / count, 1),
                    f"{bands.get(key, 0)} of {count} feeds",
                )
                for key in ("most", "some", "none")
            ],
            title="Stop-level accessibility coverage",
            note="Share of feeds in each coverage band.",
            css_class="access-coverage-chart",
        )
        band_table = (
            '<section class="feed-details"><h2 class="section-title">Where feeds stand</h2>'
            f'{band_chart}<details class="viz-data"><summary>Show the table</summary>'
            '<table class="leaderboard"><thead><tr><th>Stop-level coverage</th>'
            f"<th>Feeds</th></tr></thead><tbody>{band_rows}</tbody></table></details></section>"
        )
        complete = coverage.get("most_complete", [])
        complete_rows = "".join(
            f'<tr><td><a href="/agency/{esc(m["id"])}/"><bdi>{esc(m["name"])}</bdi></a></td>'
            f"<td><bdi>{esc(_location_label(m))}</bdi></td><td>{esc(m['pct'])}%</td></tr>"
            for m in complete
        )
        complete_table = (
            (
                '<section class="feed-details"><h2 class="section-title">Most complete</h2>'
                '<p class="page-lede">Feed records whose stops are the most fully marked for '
                "wheelchair access. A target to aim for.</p>"
                '<table class="leaderboard"><thead><tr><th>Feed record</th><th>Location</th>'
                f"<th>Stops marked</th></tr></thead><tbody>{complete_rows}</tbody></table></section>"
            )
            if complete
            else ""
        )
        state_rows = "".join(
            f"<tr><td>{esc(s['state'])}</td>"
            f"<td>{esc(s.get('feed_records', s.get('agencies', 0)))}</td>"
            f"<td>{esc(s.get('average_boarding_pct'))}%</td><td>{esc(s['most'])}</td>"
            f"<td>{esc(s['none'])}</td></tr>"
            for s in coverage.get("states", [])
        )
        state_table = (
            '<section class="feed-details"><h2 class="section-title">United States by state</h2>'
            '<table class="leaderboard"><thead><tr><th>State</th><th>Feed records</th>'
            "<th>Avg stops marked</th><th>Nearly all</th><th>None yet</th></tr></thead>"
            f"<tbody>{state_rows}</tbody></table></section>"
        )
        location_table = _portable_rollup_table(
            coverage.get("countries") or [],
            [
                ("feed_records", "Feed records", ""),
                ("average_boarding_pct", "Avg stops marked", "%"),
                ("most", "Nearly all", ""),
                ("none", "None yet", ""),
            ],
        )
        lead = (
            f"Across {esc(count)} feeds, an average of "
            f"<strong>{esc(coverage.get('average_boarding_pct'))}% of stops</strong> carry "
            "wheelchair-access information. When a stop is unmarked, a rider who uses a "
            "wheelchair cannot tell from a trip planner whether they can board there."
        )
    elif comparable_count <= 0:
        band_table = complete_table = state_table = location_table = ""
        lead = (
            "Cross-feed accessibility coverage is unavailable until current-contract "
            "checks create a comparable feed-record cohort. This snapshot makes no "
            "corpus-wide completeness or named-feed claim."
        )
    else:
        band_table = complete_table = state_table = location_table = ""
        lead = (
            f"{comparable_count} feed records meet the comparison contract, but none has "
            "a readable accessibility-detail block yet."
        )
    comparison_note = (
        f"The directory contains {esc(raw_count)} published feed records; "
        f"{esc(comparable_count)} meet {_comparison_contract_text(coverage.get('comparison') or {})}, "
        f"and {esc(count)} supply the accessibility detail used here."
        if comparable_count > 0
        else f"The directory contains {esc(raw_count)} published feed records. "
        "No cross-feed denominator is published for this snapshot."
    )
    return f"""<p class="page-lede">{lead}
    <strong>What this measures:</strong> whether feeds publish the data, never
    whether a stop is physically usable.</p>
    <div class="section-grid">
    {band_table}
    {complete_table}
    </div>
    {location_table}
    {state_table}
    <p class="fineprint">Coverage is the share of a feed's stops carrying
    <code>wheelchair_boarding</code> and trips carrying <code>wheelchair_accessible</code>,
    the portable GTFS accessibility fields used by trip planners. California's
    Transit Data Guidelines are one regional source for this published scoring profile,
    not its worldwide authority. It never changes a grade. The
    same data is at <a href="/api/v1/accessibility.json">the accessibility API
    (accessibility.json)</a>. This page is about data completeness; for how this site itself
    meets <abbr title="Web Content Accessibility Guidelines">WCAG</abbr>, see
    <a href="/accessibility/">Accessibility</a>. {comparison_note}</p>"""


def _render_adoption_page(adoption: dict[str, Any], coverage: dict[str, Any]) -> str:
    """What feeds publish (/adoption/): the capability-adoption view (flexible
    service, fares and Fares v2, station pathways, translations) and the accessibility-data
    coverage view, one page instead of two with identical skeletons. Reads the
    the corpus adoption and accessibility-coverage rollups.
    Changes no grade; a lens on where the spec is spreading, framed as adoption
    to encourage. The retired /access/ URL redirects to #access here."""
    count = adoption.get("measured_feed_record_count", adoption.get("agency_count", 0))
    comparable_count = _guarded_comparison_count(adoption)
    raw_count = adoption.get("feed_record_count", 0)
    if comparable_count > 0 and count:
        capabilities = [
            ("Flexible (demand-responsive) service", adoption.get("flex") or {}),
            ("Fare data (any model)", adoption.get("fares") or {}),
            ("Fare data using Fares v2", adoption.get("fares_v2") or {}),
            ("Station accessibility (pathways)", adoption.get("pathways") or {}),
            ("Step-free station paths", adoption.get("step_free") or {}),
            ("Contactless payment declared (cEMV)", adoption.get("cemv") or {}),
            ("Translated rider information", adoption.get("translations") or {}),
        ]

        def cap_row(label: str, share: dict[str, Any] | None) -> str:
            s = share or {}
            return (
                f"<tr><td>{esc(label)}</td><td>{esc(s.get('count', 0))}</td>"
                f"<td>{esc(s.get('measured_feed_record_count', count))}</td>"
                f"<td>{esc(s.get('pct', 0))}%</td></tr>"
            )

        cap_rows = "".join(cap_row(label, share) for label, share in capabilities)
        cap_chart = _service_bar_chart(
            [
                (
                    label,
                    float(share.get("pct", 0)),
                    f"{share.get('count', 0)} of "
                    f"{share.get('measured_feed_record_count', count)} measured feeds",
                )
                for label, share in sorted(
                    capabilities, key=lambda row: float(row[1].get("pct", 0)), reverse=True
                )
            ],
            title="Adoption by capability",
            note="Share of tracked feeds publishing each optional capability.",
            css_class="adoption-chart",
        )
        cap_table = (
            '<section class="feed-details"><h2 class="section-title">What feeds publish</h2>'
            f'{cap_chart}<details class="viz-data"><summary>Show the table</summary>'
            '<table class="leaderboard"><thead><tr><th>Capability</th><th>Feeds</th>'
            "<th>Measured feeds</th>"
            f"<th>Share</th></tr></thead><tbody>{cap_rows}</tbody></table></details></section>"
        )
        flex_sample = adoption.get("flex_sample", [])
        flex_rows = "".join(
            f'<tr><td><a href="/agency/{esc(m["id"])}/"><bdi>{esc(m["name"])}</bdi></a></td>'
            f"<td><bdi>{esc(_location_label(m))}</bdi></td></tr>"
            for m in flex_sample
        )
        flex_table = (
            (
                '<section class="feed-details"><h2 class="section-title">Publishing flexible '
                'service</h2><p class="page-lede">Feeds that already describe demand-responsive or '
                "dial-a-ride service in GTFS-Flex, so a trip planner can offer it.</p>"
                '<table class="leaderboard"><thead><tr><th>Feed record</th><th>Location</th></tr></thead>'
                f"<tbody>{flex_rows}</tbody></table></section>"
            )
            if flex_sample
            else ""
        )
        translation_sample = adoption.get("translations_sample", [])
        translation_rows = "".join(
            f'<tr><td><a href="/agency/{esc(m["id"])}/"><bdi>{esc(m["name"])}</bdi></a></td>'
            f"<td><bdi>{esc(_location_label(m))}</bdi></td>"
            f"<td>{esc(', '.join(m.get('languages') or []))}</td>"
            f"<td>{esc(m.get('translation_count', 0))}</td></tr>"
            for m in translation_sample
        )
        translation_table = (
            (
                '<section class="feed-details"><h2 class="section-title">Publishing translations</h2>'
                '<p class="page-lede">Feeds with usable rider-facing text in '
                "<code>translations.txt</code>.</p>"
                '<table class="leaderboard"><thead><tr><th>Feed record</th><th>Location</th>'
                "<th>Language tags</th><th>Rows</th></tr></thead>"
                f"<tbody>{translation_rows}</tbody></table></section>"
            )
            if translation_sample
            else ""
        )
        state_rows = "".join(
            f"<tr><td>{esc(s['state'])}</td>"
            f"<td>{esc(s.get('feed_records', s.get('agencies', 0)))}</td>"
            f"<td>{esc(s['flex'])}</td><td>{esc(s['fares'])}</td>"
            f"<td>{esc(s['fares_v2'])}</td><td>{esc(s['pathways'])}</td>"
            f"<td>{esc(s.get('translations', 0))} of "
            f"{esc(s.get('translations_measured', 0))}</td></tr>"
            for s in adoption.get("states", [])
        )
        state_table = (
            '<section class="feed-details"><h2 class="section-title">United States by state</h2>'
            '<table class="leaderboard"><thead><tr><th>State</th><th>Feed records</th>'
            "<th>Flex</th><th>Fares</th><th>Fares v2</th><th>Pathways</th>"
            "<th>Translations (of measured)</th></tr></thead>"
            f"<tbody>{state_rows}</tbody></table></section>"
        )
        location_table = _portable_rollup_table(
            adoption.get("countries") or [],
            [
                ("feed_records", "Feed records", ""),
                ("flex", "Flex", ""),
                ("fares", "Fares", ""),
                ("fares_v2", "Fares v2", ""),
                ("pathways", "Pathways", ""),
                ("translations", "Translations", ""),
                ("translations_measured", "Translation measured", ""),
            ],
        )
        flex_s = adoption.get("flex", {})
        fares = adoption.get("fares", {})
        v2 = adoption.get("fares_v2", {})
        paths = adoption.get("pathways", {})
        translations = adoption.get("translations", {})
        translation_denominator = translations.get("measured_feed_record_count", 0)
        translation_sentence = (
            f" Among {esc(translation_denominator)} feeds measured for translations, "
            f"<strong>{esc(translations.get('pct', 0))}%</strong> publish rider-facing translations."
            if translation_denominator
            else " Translation adoption will appear after current feeds are measured."
        )
        lead = (
            f"Across {esc(count)} feeds, <strong>{esc(flex_s.get('pct', 0))}%</strong> publish "
            f"flexible (demand-responsive) service, <strong>{esc(fares.get('pct', 0))}%</strong> "
            f"publish fare data ({esc(v2.get('pct', 0))}% using the newer Fares v2), and "
            f"<strong>{esc(paths.get('pct', 0))}%</strong> model stations with accessible paths. "
            "These are optional parts of GTFS; adoption shows where the spec is spreading."
            f"{translation_sentence}"
        )
    elif comparable_count <= 0:
        cap_table = flex_table = translation_table = state_table = location_table = ""
        lead = (
            "Cross-feed capability adoption is unavailable until current-contract checks "
            "create a comparable feed-record cohort. This snapshot makes no adoption-rate "
            "or named-feed claim."
        )
    else:
        cap_table = flex_table = translation_table = state_table = location_table = ""
        lead = (
            f"{comparable_count} feed records meet the comparison contract, but none has "
            "a readable capability-detail block yet."
        )
    comparison_note = (
        f"The directory contains {esc(raw_count)} published feed records; "
        f"{esc(comparable_count)} meet {_comparison_contract_text(adoption.get('comparison') or {})}, "
        f"and {esc(count)} supply the capability detail used here."
        if comparable_count > 0
        else f"The directory contains {esc(raw_count)} published feed records. "
        "No cross-feed denominator is published for this snapshot."
    )
    jump = (
        '<nav class="grade-jump" aria-label="Jump to section">Jump to: '
        '<a href="#features">Optional features</a> · '
        '<a href="#access">Accessibility data coverage</a></nav>'
    )
    body = f"""    {_breadcrumb([("Home", "/"), ("What feeds publish", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">What feeds publish.</h1>
    <p class="page-lede">{lead}</p>
    <p class="page-lede"><strong>What this measures:</strong> adoption of optional
    parts of the spec, never quality. None of these counts changes a grade, and a
    feed without them is early, not failing.</p>
    <p><a class="button-link" href="/app/#/?view=features">Build a feature shortlist</a></p>
    {jump}
    <section id="features" aria-labelledby="features-h" tabindex="-1">
      <h2 class="section-title" id="features-h">Optional parts of GTFS</h2>
      <div class="section-grid">
      {cap_table}
      {flex_table}
      {translation_table}
      </div>
      {location_table}
      {state_table}
    </section>
    {_route_rule()}
    <section id="access" aria-labelledby="access-h" tabindex="-1">
      <h2 class="section-title" id="access-h">Accessibility data coverage</h2>
      {_access_sections(coverage)}
    </section>
    <p class="plain-summary"><strong>In plain words:</strong> a feed does not need any of these to
    earn a good grade. This tracks where optional parts of GTFS are catching on, so an
    agency can see what peers publish and a program can see where to help next.</p>
    <p class="fineprint">Adoption is read from each feed's own files: GTFS-Flex
    (<code>locations.geojson</code>, <code>booking_rules.txt</code>), fare data
    (<code>fare_attributes.txt</code> for the legacy model, <code>fare_products.txt</code> and
    <code>fare_leg_rules.txt</code> for Fares v2), and GTFS-Pathways (<code>pathways.txt</code>,
    <code>levels.txt</code>), plus rider-facing translations (<code>translations.txt</code>).
    It never changes a grade. The same data is at
    <a href="/api/v1/adoption.json">the adoption API (adoption.json)</a>.
    {comparison_note}</p>"""
    return _page(
        title="What feeds publish — GTFS Scorecard",
        description=(
            "Which GTFS features covered transit feeds publish: flexible service, fares, "
            "Fares v2, pathways, translations, and how complete their accessibility data is."
        ),
        canonical=f"{BASE_URL}/adoption/",
        body=_strip_blank_line_whitespace(body),
        wide=True,
    )


_RT_BAND_LABELS = {
    "reliable": "Reliable (99%+ uptime)",
    "mostly": "Mostly up (90–99%)",
    "spotty": "Spotty (under 90%)",
}


def _rt_vintage_line(nat: dict[str, Any]) -> str:
    """When the observations on this page were taken, stated on the page.

    ``generated_at`` is the build time and is written at every render, so a
    reader who takes it for the data's date reads a document stamped today over
    rows nobody has sampled in days -- which is what happened while the monitor
    was down between 2026-09-05 and 2026-09-08 (#389). The dates here are read
    off the members' own recorded observations by ``rt_national.observed_vintage``.

    A rollup with no vintage block, and one whose members recorded no dates,
    each say so. Neither silently omits the sentence: an unstated vintage is
    exactly the condition this line exists to make visible.
    """
    observed = nat.get("observed")
    if not isinstance(observed, dict):
        return (
            '<p class="fineprint">This snapshot does not record when its readings were taken, '
            "so nothing on this page states how current they are.</p>"
        )
    dated = int(observed.get("feed_records_dated") or 0)
    undated = int(observed.get("feed_records_undated") or 0)
    newest = observed.get("newest_last_observation")
    oldest = observed.get("oldest_last_observation")
    median = observed.get("median_last_observation")
    if not dated or not newest:
        missing = (
            f" None of the {undated} feed records here records one."
            if undated
            else " No feed record here records one."
        )
        return (
            '<p class="fineprint">These readings carry no observation date, so this page cannot '
            f"say how current they are.{missing} The date this document was built is not a claim "
            "about them.</p>"
        )
    if oldest == newest:
        span = f"Every one of these {dated} feed records was last observed on {esc(oldest)}."
    else:
        span = (
            f"The newest of these {dated} feed records was last observed on {esc(newest)}; "
            f"the median on {esc(median)}, and the least recently observed on {esc(oldest)}."
        )
    undated_note = (
        (
            " One further monitored feed record carries no observation date and is not "
            "described by those dates."
            if undated == 1
            else f" A further {undated} monitored feed records carry no observation date and "
            "are not described by those dates."
        )
        if undated
        else ""
    )
    return (
        f'<p class="fineprint">{span}{undated_note} Sampling is periodic, so these are the '
        "dates the readings were taken, not the date this page was built.</p>"
    )


def _render_rt_page(
    nat: dict[str, Any], histories: dict[str, list[dict[str, Any]]] | None = None
) -> str:
    """The corpus realtime-reliability view, for a data team or a regional program.
    Reads the rollup (``rt_national.national_rt``) over the uptime and header-lag
    samples the monitor already records and shows how many realtime feeds are
    reliable, the corpus median uptime and freshness, a U.S. state breakdown, and
    the most reliable feeds. It changes no grade; absence of a realtime feed is
    shown neutrally elsewhere, so this page only covers agencies that publish one.
    """
    count = nat.get("monitored_feed_record_count", nat.get("monitored_count", 0))
    comparable_count = _guarded_comparison_count(nat)
    raw_count = nat.get("feed_record_count", 0)
    raw_monitored_count = nat.get("raw_monitored_feed_record_count", 0)
    bands = nat.get("bands", {})
    if comparable_count > 0 and count:
        band_rows = "".join(
            f"<tr><td>{esc(_RT_BAND_LABELS.get(key, key))}</td><td>{esc(bands.get(key, 0))}</td></tr>"
            for key in ("reliable", "mostly", "spotty")
        )
        band_chart = _service_bar_chart(
            [
                (
                    _RT_BAND_LABELS[key],
                    round(100 * int(bands.get(key, 0)) / count, 1),
                    f"{bands.get(key, 0)} of {count} feeds",
                )
                for key in ("reliable", "mostly", "spotty")
            ],
            title="Realtime reliability bands",
            note="Share of monitored feeds in each uptime band.",
            css_class="reliability-chart",
        )
        band_table = (
            '<section class="feed-details"><h2 class="section-title">Where feeds stand</h2>'
            f'{band_chart}<details class="viz-data"><summary>Show the table</summary>'
            '<table class="leaderboard"><thead><tr><th>Reliability</th><th>Feeds</th>'
            f"</tr></thead><tbody>{band_rows}</tbody></table></details></section>"
        )
        reliable = nat.get("most_reliable", [])
        hist = histories or {}
        reliable_rows = "".join(
            f'<tr><td><a href="/agency/{esc(m["id"])}/"><bdi>{esc(m["name"])}</bdi></a></td>'
            f"<td><bdi>{esc(_location_label(m))}</bdi></td><td>{esc(m['uptime_pct'])}%</td>"
            f"<td>{esc(m.get('median_lag_seconds'))}</td>"
            f"<td>{_spark_mini(hist.get(str(m['id'])), str(m['name']))}</td></tr>"
            for m in reliable
        )
        reliable_table = (
            (
                '<section class="feed-details"><h2 class="section-title">Most reliable</h2>'
                '<p class="page-lede">Comparison-eligible feed records that responded on nearly every check, freshest '
                "first. A target to aim for.</p>"
                '<table class="leaderboard"><thead><tr><th>Feed record</th><th>Location</th>'
                "<th>Uptime</th><th>Median lag (s)</th><th>Score trend</th></tr></thead>"
                f"<tbody>{reliable_rows}</tbody></table></section>"
            )
            if reliable
            else ""
        )
        state_rows = "".join(
            f"<tr><td>{esc(s['state'])}</td>"
            f"<td>{esc(s.get('feed_records', s.get('agencies', 0)))}</td>"
            f"<td>{esc(s.get('median_uptime_pct'))}%</td><td>{esc(s['reliable'])}</td></tr>"
            for s in nat.get("states", [])
        )
        state_table = (
            '<section class="feed-details"><h2 class="section-title">United States by state</h2>'
            '<table class="leaderboard"><thead><tr><th>State</th><th>Feeds</th>'
            "<th>Median uptime</th><th>Reliable</th></tr></thead>"
            f"<tbody>{state_rows}</tbody></table></section>"
        )
        location_table = _portable_rollup_table(
            nat.get("countries") or [],
            [
                ("feed_records", "Feed records", ""),
                ("median_uptime_pct", "Median uptime", "%"),
                ("reliable", "Reliable", ""),
            ],
        )
        lag = nat.get("median_lag_seconds")
        lag_txt = f"{esc(lag)} seconds" if lag is not None else "not recorded"
        lead = (
            f"Across <strong>{esc(count)} monitored feed records</strong>, the median realtime "
            f"feed responded <strong>{esc(nat.get('median_uptime_pct'))}% of the time</strong>, "
            f"with the data arriving about {lag_txt} behind real time."
        )
        # Only where readings are published is there anything to date. The two
        # branches below publish no aggregate, so a vintage line there would
        # describe numbers the page does not show.
        vintage = _rt_vintage_line(nat)
    elif comparable_count <= 0:
        band_table = reliable_table = state_table = location_table = vintage = ""
        lead = (
            "Cross-feed realtime reliability is unavailable until current-contract checks "
            "create a comparable feed-record cohort. The raw monitor state contains "
            f"{esc(raw_monitored_count)} observed feed records, but this snapshot makes no "
            "reliability aggregate or named-feed claim."
        )
    else:
        band_table = reliable_table = state_table = location_table = vintage = ""
        lead = (
            f"{comparable_count} feed records meet the comparison contract, but none has "
            "a realtime monitor observation yet."
        )
    comparison_note = (
        f"The directory contains {esc(raw_count)} published feed records; "
        f"{esc(comparable_count)} meet {_comparison_contract_text(nat.get('comparison') or {})}, "
        f"and {esc(count)} have realtime observations used here."
        if comparable_count > 0
        else f"The directory contains {esc(raw_count)} published feed records. "
        "No cross-feed denominator is published for this snapshot."
    )
    return _page(
        title="Realtime reliability — GTFS Scorecard",
        description=(
            "How reliable the covered GTFS-Realtime feed records are: "
            "uptime and freshness across the corpus, with regional breakdowns."
        ),
        canonical=f"{BASE_URL}/realtime/",
        wide=True,
        body=_strip_blank_line_whitespace(
            f"""    {_breadcrumb([("Home", "/"), ("Realtime reliability", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Realtime reliability.</h1>
    <p class="page-lede">{lead}</p>{vintage}
    {band_table}
    {reliable_table}
    {location_table}
    {state_table}
    <p class="plain-summary"><strong>In plain words:</strong> a realtime feed is only useful if
    it is actually up and current. This tracks whether each monitored feed responded when we
    checked and how far behind real time it was. An agency that publishes no realtime feed is not
    counted here and is never penalized for it.</p>
    <p class="fineprint">Reliability is the share of monitor runs the feed responded to, over the
    recorded window; freshness is the median header lag. It never changes a grade. The same data
    is at <a href="/api/v1/realtime.json">the realtime API (realtime.json)</a>. Sampling is
    periodic, not continuous, so this is a reliability signal, not a complete uptime log.
    {comparison_note}</p>"""
        ),
    )


_PROBLEM_CHART_LABELS = {
    "scorecard_wheelchair_boarding_unknown": "Stops missing wheelchair boarding information",
    "scorecard_wheelchair_accessible_unknown": (
        "Trips missing wheelchair accessibility information"
    ),
    "unknown_column": "Non-standard columns",
    "unknown_file": "Non-standard files",
    "expired_calendar": "Expired service calendars",
    "service_window_outside_feed_period": "Service dates outside the feed period",
}


def _problem_chart_label(problem: dict[str, Any]) -> str:
    """Stable corpus label for a problem whose ``what`` may contain one
    agency's instance counts. Known common findings get practitioner-facing
    copy; other validator codes get a readable fallback rather than presenting
    one feed's numbers as the name of a corpus metric."""
    code = str(problem.get("code") or "problem")
    if code in _PROBLEM_CHART_LABELS:
        return _PROBLEM_CHART_LABELS[code]
    return code.removeprefix("scorecard_").replace("_", " ").capitalize()


def _render_problems_page(nat: dict[str, Any]) -> str:
    """The corpus "most common GTFS problems" knowledge base, for a practitioner
    or a journalist. Reads the prevalence rollup and lists
    the most widespread problems across tracked feeds, each with how many feeds
    share it, what it means, and the one fix. Framed as common, fixable problems,
    never as a ranking of who is worst; it changes no grade.
    """
    problems = nat.get("problems", [])
    total = nat.get("comparison_feed_record_count", nat.get("total_agencies", 0))
    comparable_count = _guarded_comparison_count(nat)
    raw_count = nat.get("feed_record_count", 0)
    guarded_available = comparable_count > 0 and total == comparable_count
    if guarded_available and problems:
        rows = ""
        for p in problems:
            code = esc(p["code"])
            label = _problem_chart_label(p)
            guide = (
                f' <a class="fix-guide" href="/fix/{code}/">Read the fix guide for {code}</a>'
                if p["code"] in _fix_codes_with_pages()
                else ""
            )
            rows += (
                '<li class="event">'
                f"<p><strong>{esc(label)}</strong> "
                f'<span class="mgrade">({esc(p["prevalence_pct"])}% of feeds, '
                f"{esc(p['severity'])})</span></p>"
                f'<p class="problem-example"><strong>Typical finding:</strong> {esc(p["what"])}</p>'
                f"<p>{esc(p['why'])}</p>"
                f"<p><strong>Fix:</strong> {esc(p['fix'])}"
                f"{(' Effort: ' + esc(p['effort']) + '.') if p.get('effort') else ''}"
                f"{guide}</p>"
                "</li>"
            )
        chart_rows = [
            (
                _problem_chart_label(p),
                float(p.get("prevalence_pct", 0)),
                f"{p.get('feed_records', p.get('agencies', 0))} feed records",
            )
            for p in problems[:6]
        ]
        prevalence_chart = _service_bar_chart(
            chart_rows,
            title="The six most widespread problems",
            note="Share of comparison-eligible feed records carrying each problem.",
            css_class="problems-chart",
        )
        body_problems = (
            f"{prevalence_chart}"
            '<h3 class="section-sub">What each problem means and how to fix it</h3>'
            f'<ul class="events">{rows}</ul>'
        )
        lead = (
            f"Across {esc(total)} comparable feed records, these are the problems most feeds "
            "share. Each one is common, which means each fix helps a lot of riders at once."
        )
    elif guarded_available:
        body_problems = ""
        lead = (
            f"The {esc(total)} comparable feed records have no aggregated findings in this "
            "snapshot. This is a measured empty result under one producer contract."
        )
    else:
        problems = []
        body_problems = ""
        lead = (
            "Cross-feed problem prevalence is unavailable until current-contract checks "
            "create a comparable feed-record cohort. This snapshot makes no clean-corpus "
            "or most-common-problem claim."
        )
    # Plain-language coverage governance: how much of what readers see in the corpus
    # carries curated what/why/fix text, plus the queue of what to curate next.
    # The metric makes the curation debt visible, which is the feature.
    coverage = plain_language_coverage(nat)
    if guarded_available and coverage["total_codes"]:
        queue = coverage["uncurated_queue"][:10]
        if queue:
            queue_rows = "".join(
                f"<tr><td>{esc(q['code'])}</td><td>{esc(q['instances'])}</td>"
                f"<td>{esc(q['agencies'])}</td></tr>"
                for q in queue
            )
            queue_table = (
                "<p>Next up for curation, ranked by how often riders' data actually "
                "hits each problem:</p>"
                '<div class="table-wrap"><table class="leaderboard"><thead><tr><th>Notice code</th>'
                "<th>Instances</th><th>Feed records</th></tr></thead>"
                f"<tbody>{queue_rows}</tbody></table></div>"
            )
        else:
            queue_table = "<p>Every problem code seen in the covered corpus has curated text.</p>"
        coverage_section = (
            '<section class="feed-details" aria-labelledby="coverage-h">'
            '<h2 class="section-title" id="coverage-h">Plain-language coverage</h2>'
            f"<p>Of the <strong>{esc(coverage['total_codes'])}</strong> distinct problem "
            f"codes seen in the covered corpus, <strong>{esc(coverage['curated_codes'])}</strong> carry "
            f"vetted plain-language text: {_coverage_shares(coverage)}. "
            "Codes without curated text fall back to a generic line that links "
            "to the validator's rule documentation.</p>"
            f"{queue_table}</section>"
        )
    else:
        coverage_section = ""
    plain_summary = (
        "most feeds trip on the same handful of things, and most of those are one export "
        "setting. If you run an agency, scanning this list is a fast way to find a fix that "
        "probably applies to you too."
        if guarded_available and problems
        else "this page waits for a valid comparison denominator before describing a problem "
        "as common across feeds. Open an individual scorecard for its own current findings."
    )
    return _page(
        title="The most common GTFS problems — GTFS Scorecard",
        description=(
            "The most widespread GTFS data problems across covered transit feeds, how many "
            "feed records share each, and the one fix for each."
        ),
        canonical=f"{BASE_URL}/problems/",
        wide=True,
        body=_strip_blank_line_whitespace(
            f"""    {_breadcrumb([("Home", "/"), ("Common problems", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">The most common GTFS problems.</h1>
    <p class="page-lede">{lead}</p>
    <section aria-labelledby="problems-h">
    <h2 class="section-title visually-hidden" id="problems-h">Most common problems</h2>
    {body_problems}
    </section>
    {coverage_section}
    <p class="plain-summary"><strong>In plain words:</strong> {plain_summary}</p>
    <p class="fineprint">The directory contains {esc(raw_count)} published feed records.
    Prevalence uses {esc(comparable_count)} canonical, non-duplicate records under
    {_comparison_contract_text(nat.get("comparison") or {})}. It never changes a grade.
    The same data is at
    <a href="/api/v1/problems.json">the problems API (problems.json)</a>.</p>"""
        ),
    )


_TREND_MONTHS: Final = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)
# The line is inset from the plot's left and right edges by this share of its
# width, so the first and last value labels sit inside the plot.
_TREND_X_INSET: Final = 4.0
# Above this many points a dot per date is clutter; only the ends get one.
_TREND_MAX_DOTS: Final = 31


def _trend_axis_window(lo: float, hi: float) -> tuple[int, int, int]:
    """The corpus chart's score axis as whole numbers: (bottom, top, tick step).

    The window is centered on the data and at least four points tall. An axis
    fitted to the data's own minimum and maximum makes a move of a few tenths
    fill the whole plot; this one keeps it visible and in proportion. It stays
    inside 0..100.
    """
    mid = (lo + hi) / 2
    half = max(2.0, (hi - lo) / 2 + 0.5)
    bottom, top = math.floor(mid - half), math.ceil(mid + half)
    span = top - bottom
    step = 1 if span <= 6 else 2 if span <= 12 else 5 if span <= 30 else 10
    bottom = (bottom // step) * step
    top = -((-top) // step) * step
    if bottom < 0:
        bottom, top = 0, min(100, top - bottom)
    if top > 100:
        bottom, top = max(0, bottom - (top - 100)), 100
    return bottom, top, step


def _trend_x_positions(points: list[dict[str, Any]]) -> tuple[list[float], list[dt.date] | None]:
    """Each point's place along the date axis, 0 to 1, and the parsed dates.

    Points are placed by calendar date, so a gap between checks shows as a
    gap. If any date does not parse, or the dates are not strictly increasing,
    the points are spaced evenly and no dates are returned.
    """
    n = len(points)
    even = [i / (n - 1) for i in range(n)]
    try:
        dates = [dt.date.fromisoformat(str(p["date"])[:10]) for p in points]
    except ValueError:
        return even, None
    if any(later <= earlier for earlier, later in itertools.pairwise(dates)):
        return even, None
    total = (dates[-1] - dates[0]).days
    return [(d - dates[0]).days / total for d in dates], dates


def _trend_date_labels(
    points: list[dict[str, Any]], xs: list[float], dates: list[dt.date] | None
) -> list[tuple[float, str]]:
    """The date-axis labels as (position 0 to 1, text): always the first and
    last date, plus the dates between that leave room for a label each side."""
    last = len(points) - 1
    if dates is None:
        return [(xs[0], str(points[0]["date"])), (xs[last], str(points[last]["date"]))]
    with_year = dates[0].year != dates[last].year
    gap = 0.45 if with_year else 0.22

    def text(d: dt.date) -> str:
        short = f"{_TREND_MONTHS[d.month - 1]} {d.day}"
        return f"{short}, {d.year}" if with_year else short

    chosen = [0]
    for i in range(1, last):
        if xs[i] - xs[chosen[-1]] >= gap and xs[last] - xs[i] >= gap:
            chosen.append(i)
    chosen.append(last)
    return [(xs[i], text(dates[i])) for i in chosen]


def _corpus_trend_chart(points: list[dict[str, Any]], *, aria_label: str) -> tuple[str, int, int]:
    """The corpus average as a small line chart with a drawn score axis.

    Returns the chart's HTML and the axis bottom and top. The SVG carries the
    geometry only (gridlines, line, dots) and stretches to its box, with
    strokes that keep their width; every number on the chart is HTML text
    placed by percentage, so it keeps its size on a narrow screen. The SVG
    stays ``role="img"`` with the whole series in its label, each date has a
    native hover readout, and the by-date table is the operable equivalent,
    so the tick and value labels are hidden from assistive technology.
    """
    scores = [float(p["average_score"]) for p in points]
    bottom, top, step = _trend_axis_window(min(scores), max(scores))
    xs, dates = _trend_x_positions(points)
    last = len(points) - 1

    def px(x: float) -> float:
        return _TREND_X_INSET + x * (100 - 2 * _TREND_X_INSET)

    def py(value: float) -> float:
        return (top - value) / (top - bottom) * 100

    ticks = list(range(bottom, top + 1, step))
    grid = "".join(
        f'<line class="trend-grid" x1="0" x2="100" y1="{py(t):.2f}" y2="{py(t):.2f}"/>'
        for t in ticks
    )
    line = " ".join(f"{px(x):.2f},{py(s):.2f}" for x, s in zip(xs, scores, strict=True))
    # A dot is a near-zero-length stroke with a round cap: it stays a circle
    # however the box is stretched. Each visible dot sits on a ring in the
    # page color so it reads apart from the line through it.
    dotted = range(len(points)) if len(points) <= _TREND_MAX_DOTS else (0, last)
    dots = "".join(
        f'<path class="trend-pt-ring{" trend-pt-last" if i == last else ""}" '
        f'd="M{px(xs[i]):.2f} {py(scores[i]):.2f}h0.01"/>'
        f'<path class="trend-pt{" trend-pt-last" if i == last else ""}" '
        f'd="M{px(xs[i]):.2f} {py(scores[i]):.2f}h0.01"/>'
        for i in dotted
    )
    hits = "".join(
        f'<path class="trend-dot trend-hit" d="M{px(x):.2f} {py(s):.2f}h0.01">'
        f"<title>{esc(str(p['date']))}: {esc(str(p['average_score']))}</title></path>"
        for p, x, s in zip(points, xs, scores, strict=True)
    )
    series = "; ".join(f"{p['date']} {p['average_score']}" for p in points)
    svg = (
        '<svg class="trend-plot-svg" viewBox="0 0 100 100" preserveAspectRatio="none" '
        f'role="img" aria-label="{esc(aria_label)}: {esc(series)}">'
        f'{grid}<polyline class="trend-line" points="{line}"/>{dots}{hits}</svg>'
    )
    y_labels = "".join(
        f'<span class="trend-ytick" style="top:{py(t):.2f}%">{t}</span>' for t in ticks
    )

    # Only the first and last values are printed on the chart. Each sits on the
    # side of its dot the line does not leave from: above when the neighboring
    # point is lower or level, below when it is higher.
    def value_label(i: int, neighbor: int, extra: str) -> str:
        side = "trend-val-below" if scores[neighbor] > scores[i] else "trend-val-above"
        return (
            f'<span class="trend-val {side}{extra}" '
            f'style="left:{px(xs[i]):.2f}%;top:{py(scores[i]):.2f}%">'
            f"{esc(str(points[i]['average_score']))}</span>"
        )

    values = value_label(0, 1, "") + value_label(last, last - 1, " trend-val-last")
    x_labels = "".join(
        f'<span style="left:{px(x):.2f}%">{esc(text)}</span>'
        for x, text in _trend_date_labels(points, xs, dates)
    )
    chart = (
        '<div class="trend-chart corpus-trend">'
        f'<div class="trend-plot">{svg}'
        f'<div class="trend-labels" aria-hidden="true">{y_labels}{values}</div></div>'
        f'<div class="trend-xaxis" aria-hidden="true">{x_labels}</div>'
        "</div>"
    )
    return chart, bottom, top


def _trend_chart_and_table(points: list[dict[str, Any]]) -> tuple[str, str]:
    """Line chart and by-date table for a series of two or more points."""
    # A line chart with a drawn score axis and date axis. A dot at each date
    # carries a native hover tooltip (date and average), and the numbers also
    # live in the aria-label and the by-date table below.
    spark, lo, hi = _corpus_trend_chart(points, aria_label="Covered-corpus average score by date")
    # A range caption that names the full dates, since the date axis prints
    # short ones; aria-hidden because the aria-label and table carry them.
    axis = (
        f'<p class="trend-axis" aria-hidden="true">Score axis {lo} to {hi}. '
        f"{esc(str(points[0]['date']))} to {esc(str(points[-1]['date']))}.</p>"
    )
    rescored_col = any("rescored_agency_count" in p for p in points)
    rows = "".join(
        f"<tr><td>{esc(p['date'])}</td><td>{esc(p['average_score'])}</td>"
        f"<td>{esc(p['agency_count'])}</td>"
        + (f"<td>{esc(p.get('rescored_agency_count', 0))}</td>" if rescored_col else "")
        + f"<td>{esc(p['expired_pct'])}%</td></tr>"
        for p in reversed(points)
    )
    # The table is the chart's equivalent, so it is named by its heading and
    # each column header is scoped, as on the site's other tables.
    table = (
        '<section class="feed-details">'
        '<h2 class="section-title" id="trend-by-date-h">By date</h2>'
        '<table class="leaderboard" aria-labelledby="trend-by-date-h"><thead><tr>'
        '<th scope="col">Date</th><th scope="col">Avg score</th>'
        '<th scope="col">Feeds</th>'
        + ('<th scope="col">Of which rescored</th>' if rescored_col else "")
        + '<th scope="col">Expired</th></tr></thead>'
        f"<tbody>{rows}</tbody></table></section>"
    )
    chart = (
        '<section class="feed-details"><h2 class="section-title">Covered-corpus average '
        f"score</h2>{spark}{axis}</section>"
    )
    return chart, table


def _trend_move(summary: dict[str, Any]) -> str:
    delta = summary.get("score_delta")
    return (
        "held about steady"
        if delta is None or abs(delta) < 0.1
        else f"rose {delta} points"
        if delta > 0
        else f"slipped {abs(delta)} points"
    )


def _rescored_note(rescored: dict[str, Any]) -> str:
    """One plain sentence on what the rescored points are and what they leave out."""
    coverage = rescored.get("coverage") or {}
    done = coverage.get("records_rescored")
    left = coverage.get("records_not_rescored")
    version = esc(str(rescored.get("rubric_version") or ""))
    since = rescored.get("native_points_since")
    since_text = f" before {esc(str(since))}" if since else ""
    counts = (
        f" {done:,} earlier records were rescored this way; {left:,} could not be, "
        "because what they stored is not enough to apply the new rules, and they are left "
        "out rather than estimated."
        if isinstance(done, int) and isinstance(left, int)
        else ""
    )
    panel = rescored.get("panel_feed_count")
    panel_text = (
        f" To compare like with like, this series follows the same {panel:,} feeds on every "
        "date: those with a comparable score on its first date."
        if isinstance(panel, int) and not isinstance(panel, bool) and panel > 0
        else ""
    )
    return (
        f"Points{since_text} use records from earlier rubric versions, rescored with the "
        f"rubric {version} rules from what each record stored. No feed was downloaded "
        f"again.{counts}{panel_text}"
    )


def _rescored_control_note(rescored: dict[str, Any]) -> str:
    """What the native reproduction control found, in plain words."""
    reproduction = rescored.get("reproduction") or {}
    checked = reproduction.get("native_records_checked")
    exact = reproduction.get("native_records_exact")
    worst = reproduction.get("max_overall_difference")
    if not isinstance(checked, int) or not isinstance(exact, int) or checked <= 0:
        return ""
    by_date = reproduction.get("native_average_by_date") or {}
    same = sum(
        1
        for value in by_date.values()
        if isinstance(value, dict)
        and value.get("rescored_average") is not None
        and value.get("rescored_average") == value.get("published_average")
    )
    text = (
        f"As a check, the same method was run on the {checked:,} records the current rubric "
        f"published itself: {exact:,} come out exactly as published."
    )
    if exact < checked and isinstance(worst, (int, float)):
        text += (
            f" The rest differ by at most {worst} point in the overall score, because "
            "category scores are stored to one decimal."
        )
    if by_date:
        text += (
            f" On {same} of the {len(by_date)} dates those records cover, the national "
            "average matches the published one to one decimal."
        )
    return text


def _trend_sections(
    points: list[dict[str, Any]],
    summary: dict[str, Any],
    improvers: list[dict[str, Any]] | None = None,
    rescored: dict[str, Any] | None = None,
) -> str:
    """The guarded corpus quality trend, inside the coverage page: the average score over
    time as an autoscaled line plus a by-date table and the 90-day improvers.
    A measure of the whole corpus, not of any one agency; changes no grade.

    When earlier-rubric records have been rescored under the current rubric
    (``rescored``) and that method reproduces every native current-rubric
    record exactly, the longer rescored series is the one charted, with the
    rescored share named on every row. If the control does not hold, the native
    series stays the headline and the rescored one is shown apart, labeled.
    """
    rescored_points = list((rescored or {}).get("points") or [])
    merged = bool(
        rescored
        and rescored.get("reproduces_native_exactly")
        and len(rescored_points) > len(points)
    )
    apart = ""
    if merged and rescored is not None:
        shown, shown_summary = rescored_points, dict(rescored.get("summary") or {})
    else:
        shown, shown_summary = points, summary
        if rescored is not None and len(rescored_points) >= 2:
            r_chart, _r_table = _trend_chart_and_table(rescored_points)
            r_summary = rescored.get("summary") or {}
            apart = (
                '<section class="feed-details"><h2 class="section-title">Earlier records '
                f"rescored under rubric {esc(str(rescored.get('rubric_version') or ''))}</h2>"
                f"<p>{_rescored_note(rescored)} {_rescored_control_note(rescored)} "
                "Because that check is not exact for every record, this series is shown "
                "apart from the one above rather than joined to it. "
                f"Over it, the average {_trend_move(r_summary)} between "
                f"{esc(str((r_summary.get('first') or {}).get('date')))} and "
                f"{esc(str((r_summary.get('last') or {}).get('date')))}.</p>"
                f"{r_chart}</section>"
            )
    if len(shown) >= 2:
        chart, table = _trend_chart_and_table(shown)
        lead = (
            f"Across feed scorecards with one rubric, scoring profile, validator, and measured "
            f"category set, the corpus average score {_trend_move(shown_summary)} between "
            f"{esc(shown_summary['first']['date'])} and {esc(shown_summary['last']['date'])} "
            f"(now {esc(shown_summary['last']['average_score'])})."
        )
        if merged and rescored is not None:
            lead += " " + _rescored_note(rescored)
    elif len(shown) == 1:
        table = chart = ""
        date = esc(str(shown[0].get("date") or ""))
        lead = (
            f"Comparable history under the current scoring contract begins on {date}. "
            "A trend appears after the corpus is checked on a later date. Rechecks on "
            "the same day update that day's snapshot instead of adding another point."
        )
    else:
        table = chart = ""
        lead = (
            "A coverage trend appears here once the corpus has been checked on more than one day."
        )
    chart += apart

    # Top improvers section
    if improvers:
        imp_rows = "".join(
            f"<tr>"
            f'<td><a href="/agency/{esc(r["id"])}/"><bdi>{esc(r["name"])}</bdi></a></td>'
            f"<td>{esc(r['score_start'])}</td>"
            f"<td>{esc(r['score_end'])}</td>"
            f"<td>+{esc(r['delta'])}</td>"
            f"</tr>"
            for r in improvers
        )
        improvers_section = (
            '<section class="feed-details" aria-labelledby="improvers-heading">'
            '<h2 id="improvers-heading" class="section-title">'
            "Agencies that improved most (last 90 days)</h2>"
            '<p class="fineprint">Feeds that moved up the most in this period, '
            "measured by overall score. Only agencies with at least three checks are "
            "included.</p>"
            '<table class="leaderboard">'
            "<thead><tr><th>Agency</th><th>Before</th><th>After</th>"
            "<th>Change</th></tr></thead>"
            f"<tbody>{imp_rows}</tbody>"
            "</table></section>"
        )
    else:
        improvers_section = ""

    return f"""<p class="page-lede">{lead}</p>
    {chart}
    <div class="section-grid">
    {table}
    {improvers_section}
    </div>
    <p class="fineprint">The series carries each agency's most recent score forward to each
    date and averages, so it is smooth even though agencies are checked on different days. It
    never changes a grade. The same data is at <a href="/api/v1/trend.json">the trend API
    (trend.json)</a>.</p>"""
