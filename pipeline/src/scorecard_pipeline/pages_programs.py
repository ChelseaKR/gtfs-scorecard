"""Program rollup and program-index static page renderers (/program/).

Extracted from render_site.py to keep page families modular while preserving
all public and test-imported symbols via render_site re-exports.
"""

from __future__ import annotations

# ruff: noqa: E501
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ._stats import _GRADES
from .instance import ORG_NAME
from .ntd import state_slug
from .rollups import csv_column_headers
from .site_shell import (
    BASE_URL,
    _breadcrumb,
    _grade_class,
    _page,
    esc,
)

if TYPE_CHECKING:
    from .render_site import ProgramOffer


def _rs_finding_url(*args: Any, **kwargs: Any) -> str:
    from . import render_site as _rs

    return _rs._finding_url(*args, **kwargs)


def _program_offer_html(offer: ProgramOffer | None) -> str:
    from . import render_site as _rs

    return _rs._program_offer_section(offer)


def _fix_guide_link(code: str) -> str:
    from . import render_site as _rs

    return _rs._fix_guide_link(code)


def _safe_finding_code(value: object) -> str:
    from . import render_site as _rs

    return _rs._safe_finding_code(value)


def _route_rule() -> str:
    from . import render_site as _rs

    return _rs._route_rule()


def _partial_suffix(qualifier: object) -> str:
    from . import render_site as _rs

    return _rs._partial_suffix(qualifier)


def _expired_ago(days: int) -> str:
    from . import render_site as _rs

    return _rs._expired_ago(days)


def _collection_page_jsonld(name: str, description: str, url: str) -> dict[str, Any]:
    from . import render_site as _rs

    return _rs._collection_page_jsonld(name, description, url)


def _grade_distribution_bar(dist: dict[str, Any], total: int) -> str:
    from . import render_site as _rs

    return _rs._grade_distribution_bar(dist, total)


def _comparison_contract_text(comparison: dict[str, Any]) -> str:
    from . import render_site as _rs

    return _rs._comparison_contract_text(comparison)


def _rollup_guarded_summary(rollup: dict[str, Any]) -> tuple[bool, int]:
    from . import render_site as _rs

    return _rs._rollup_guarded_summary(rollup)


def _month_name(index: int) -> str:
    from .pages_docs import _MONTH_NAMES

    return _MONTH_NAMES[index]


def _get_ntd_labels() -> dict[str, str]:
    from . import render_site as _rs

    return _rs._NTD_LABELS


def _whole_number(value: Any) -> int:
    """A non-negative count from an artifact field, or 0 when it is not one."""
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return 0


# The static twin of the app's #/programs card list (web/src/app.js
# renderPrograms), and the page the analysis of 2026-09-12 found missing: every
# named rollup had zero inbound links from any indexable page, because the only
# index of them lived inside the JavaScript app at /app/#/programs, where no
# crawler and no no-JS reader can reach it, and /program/ itself returned 404.
_PROGRAM_INDEX_LEDE = (
    "A view for the people who support many agencies at once. Each rollup puts the feeds "
    "needing attention first, then lists the rest alphabetically, and names the fixes "
    "shared across the group."
)


def _render_program_index(rollups: list[dict[str, Any]]) -> str:
    """One crawlable row per published rollup, ordered by name.

    Every number here is read back from the same rollup payload the rollup page
    renders, through the same ``_rollup_guarded_summary`` guard, so the index
    cannot advertise an average the rollup page itself declines to publish.

    This page carries the bundle pointer near the top, which the placement rule
    (never beside a single agency's grade) permits by construction: it is the
    one page on the site whose entire subject is a group of programs and which
    shows no agency's grade at all.
    """
    rows_parts: list[str] = []
    for payload in sorted(
        rollups,
        key=lambda r: (str(r["rollup"]["name"]).casefold(), str(r["rollup"]["id"])),
    ):
        rid = str(payload["rollup"]["id"])
        rname = str(payload["rollup"]["name"])
        guarded, comparable = _rollup_guarded_summary(payload)
        average_score = payload.get("average_score")
        avg = (
            f"{average_score} out of 100 average over {comparable} comparable"
            if guarded
            else "average unavailable"
        )
        agency_count = _whole_number(payload.get("agency_count"))
        needs_attention = _whole_number(payload.get("needs_attention"))
        attention = (
            f'<span class="pill-warn">{needs_attention} need attention</span>'
            if needs_attention
            else '<span class="pill-ok">none flagged for attention</span>'
        )
        noun = "feed scorecard" if agency_count == 1 else "feed scorecards"
        rows_parts.append(
            f'<li class="agency-card"><div>'
            f'<h3><a href="/program/{esc(rid)}/">{esc(rname)}</a></h3>'
            f'<p class="meta">{agency_count} {noun} · {avg} · {attention}</p>'
            "</div></li>"
        )
    rows = "".join(rows_parts)
    canonical = f"{BASE_URL}/program/"
    desc = (
        f"Every published program rollup: {len(rows_parts)} portfolio views of the same GTFS "
        "feed scorecards, grouped by state, country, or named cohort."
    )
    pointer = _bundle_pointer(
        "Supporting a whole program rather than one agency is what these pages are for."
    )
    body = f"""    {_breadcrumb([("Home", "/"), ("Program rollups", None)])}
    <a class="backlink" href="/agencies/">&larr; All agencies</a>
    <h1 class="page-title">Program rollups.</h1>
    <p class="page-lede">{_PROGRAM_INDEX_LEDE}</p>
    {pointer}
    <section aria-labelledby="rollups-h">
      <h2 class="section-title" id="rollups-h">Published rollups <span class="grade-count">{len(rows_parts)}</span></h2>
      <ul class="agency-list">{rows}</ul>
    </section>"""
    body = "\n".join(line.rstrip() for line in body.splitlines())
    return _page(
        title="Program rollups — GTFS Scorecard",
        description=desc,
        canonical=canonical,
        body=body,
        wide=True,
        jsonld=_collection_page_jsonld("Program rollups", desc, canonical),
    )


_ISO_DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")


def _rollup_content_date(rollup: dict[str, Any]) -> str:
    """The most recent member snapshot in a rollup, or "" when there is none.

    This is the rollup's ``dateModified`` and its sitemap ``<lastmod>``, and it
    is deliberately **not** the payload's ``generated_at``. Every deploy runs
    ``scorecard rollups`` before rendering, so ``generated_at`` is the build
    clock: publishing it would tell a crawler that all 68 program pages changed
    every time the site was rebuilt, which is the same untruth the sitemap's
    own comment gives as the reason hand-authored pages carry no date at all.

    A member's ``snapshot_date`` is when that agency's feed was actually
    checked. The newest one is the freshest thing this page reports, it moves
    only when the underlying data does, and it is what the agency pages already
    publish as their own ``dateModified`` -- so the same date means the same
    thing across the site. Two builds of one artifact set produce one answer,
    which is also what keeps the committed sitemap from churning.

    Returns "" when no member carries a parseable date; callers then omit the
    field rather than substituting today's.
    """
    dates = [
        member.get("snapshot_date")
        for member in rollup.get("members", [])
        if isinstance(member, dict)
    ]
    valid = [
        value for value in dates if isinstance(value, str) and _ISO_DATE_RE.fullmatch(value.strip())
    ]
    return max(valid).strip() if valid else ""


def _rollup_dataset_jsonld(
    rollup: dict[str, Any], description: str, canonical: str
) -> dict[str, Any]:
    """The rollup as a schema.org Dataset, beside its CollectionPage node.

    A rollup page is two things at once and says so: a listing a person reads,
    and a published dataset a machine can take away. The JSON and CSV named
    here are the files ``scripts/assemble_public_artifacts.sh`` already copies
    across the deployment boundary, so this advertises nothing the site does
    not ship -- and ``check_site_seo.py`` resolves every same-origin
    ``contentUrl`` against the assembled tree, so a distribution that stopped
    being published fails the build rather than 404ing for a reader.

    Three things are deliberately absent:

    * **No aggregate values.** ``average_score`` is published on the page only
      when ``_rollup_guarded_summary`` allows it, and a Dataset node is exactly
      the place where a withheld number gets restated as a confident one. The
      variables below are the CSV's own column names -- what is measured, never
      a measurement -- so this node has no way to publish a figure the page
      withholds.
    * **No ``spatialCoverage``.** A country rollup states in its own words that
      it measures reviewed feed records and is not a claim to cover that
      country; a ``Country`` place here would contradict the sentence above it.
    * **No ``about`` member list.** The members are named in the page's own
      markup and each one's ``/agency/<id>/`` page carries its own Dataset with
      ``about`` naming that agency. Restating 2,182 organizations inside
      /program/all/ would be the same claim at ten times the bytes.
    """
    rid = str(rollup["rollup"]["id"])
    rname = str(rollup["rollup"]["name"])
    modified = _rollup_content_date(rollup)
    node: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "@id": f"{canonical}#dataset",
        "name": f"{rname}: GTFS data quality rollup",
        "description": description,
        "url": canonical,
        "identifier": {
            "@type": "PropertyValue",
            "propertyID": "GTFS Scorecard program rollup",
            "value": rid,
        },
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "includedInDataCatalog": {"@type": "DataCatalog", "url": BASE_URL},
        "creator": {"@type": "Organization", "name": ORG_NAME, "url": BASE_URL},
        "variableMeasured": list(csv_column_headers()),
        "distribution": [
            {
                "@type": "DataDownload",
                "encodingFormat": "application/json",
                "contentUrl": f"{BASE_URL}/data/artifacts/rollups/{rid}.json",
            },
            {
                "@type": "DataDownload",
                "encodingFormat": "text/csv",
                "contentUrl": f"{BASE_URL}/data/artifacts/rollups/{rid}.csv",
            },
        ],
        "keywords": ["GTFS", "transit data quality", "program rollup", rname],
    }
    if modified:
        node["dateModified"] = modified
    return node


def _state_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")


def state_hub_outside_members(
    rollup: dict[str, Any], directory_records: list[dict[str, Any]]
) -> tuple[str, list[dict[str, Any]]] | None:
    """For a US state rollup, the state's published scorecards outside its members.

    A state rollup's members are a curated list (rollups.yaml), so a state hub
    can omit scorecards the site publishes for that state. This returns the
    state name and those directory records, alphabetical, so the hub can link
    every one of them without counting them in the rollup's figures. A rollup
    whose id is not a US state's name (``all``, a county, a country) gets None.
    """
    rid = str(rollup.get("rollup", {}).get("id") or "")
    member_ids = {str(m.get("id")) for m in rollup.get("members") or []}
    state_name = ""
    outside: list[dict[str, Any]] = []
    for record in directory_records:
        if str(record.get("country") or "") != "US":
            continue
        name = str(record.get("subdivision_name") or "").strip()
        if not name or _state_slug(name) != rid:
            continue
        state_name = name
        if str(record.get("id")) not in member_ids:
            outside.append(record)
    if not state_name:
        return None
    outside.sort(key=lambda r: (str(r.get("name") or "").casefold(), str(r.get("id"))))
    return state_name, outside


def _rollup_outside_section(others: tuple[str, list[dict[str, Any]]] | None) -> str:
    if not others or not others[1]:
        return ""
    state_name, records = others
    count = len(records)
    noun = "scorecard" if count == 1 else "scorecards"
    items = "".join(
        f'<li><a href="/agency/{esc(str(r["id"]))}/">{esc(str(r.get("name") or r["id"]))}</a></li>'
        for r in records
    )
    return f"""<section aria-labelledby="outside-h">
      <h2 class="section-title" id="outside-h">Other {esc(state_name)} feed scorecards</h2>
      <p class="fineprint">{count} more {noun} in {esc(state_name)} that this rollup's
      member list does not include. They are linked here so every {esc(state_name)}
      scorecard is reachable from this page, and they are not counted in any figure
      above.</p>
      <ul class="program-list">{items}</ul>
    </section>"""


def _rollup_description(name: str, agency_count: int, needs_attention: int) -> str:
    """Search-result description for a program rollup.

    Leads with the searcher's words (GTFS grades for transit feeds) and the
    two counts the page itself shows, from the same rollup payload, so a
    result never states a figure the page does not. The whole sentence is
    kept under the description bound for the longest rollup name.
    """
    noun = "transit feed" if agency_count == 1 else "transit feeds"
    attention = (
        f"{needs_attention} needing attention" if needs_attention else "none needing attention"
    )
    return f"{name}: GTFS grades for {agency_count} {noun}, {attention}, plus the fixes they share."


def _all_rollup_search_copy(agency_count: int, needs_attention: int) -> tuple[str, str]:
    """(title, description) for /program/all/, the one list of every tracked feed.

    ADR 0081: people reach this page searching for a list of GTFS feeds, so
    the title says "GTFS feed list" first. Both counts are the ones the page
    shows, from the same rollup payload, so they change with the corpus and
    are never written by hand. State and country rollups keep
    ``_rollup_description``.
    """
    noun = "transit feed" if agency_count == 1 else "transit feeds"
    title = f"GTFS feed list: quality grades for {agency_count:,} {noun}"
    if needs_attention == 0:
        attention = "none need attention"
    elif needs_attention == 1:
        attention = "1 needs attention"
    else:
        attention = f"{needs_attention:,} need attention"
    listed = "transit GTFS feed" if agency_count == 1 else "transit GTFS feeds"
    description = (
        f"All {agency_count:,} tracked {listed} in one list, each with its quality grade; "
        f"{attention}, plus the fixes they share."
    )
    return title, description


# A rollup with more members than this renders its member lists compactly: one
# link per agency under a heading per grade, with no per-row heading, grade chip,
# snapshot date or #finding= handoff link (query form until ADR 0074). Those extras multiplied by every
# member made /program/all/ over a megabyte and added thousands of links to the
# same agency pages with different query strings (ADR 0067 "Alternate page with
# proper canonical"). State and country rollups stay below the line and keep
# the full rows.
COMPACT_ROLLUP_MIN_MEMBERS = 500


def _is_large_rollup(rollup: dict[str, Any]) -> bool:
    from . import render_site as _rs

    return len(rollup.get("members") or []) > _rs.COMPACT_ROLLUP_MIN_MEMBERS


def _full_member_rows(members: list[dict[str, Any]]) -> str:
    rows_parts = []
    for m in members:
        top_fix_code = _safe_finding_code(m.get("top_fix_code"))
        handoff_link = (
            f' · <a class="program-next" href="{esc(_rs_finding_url(f"/agency/{m['id']}/", top_fix_code))}">'
            "Open next finding</a>"
            if top_fix_code
            else ""
        )
        attn = (
            f' <span class="pill-warn">{esc(m.get("attention_reason") or "needs attention")}</span>'
            if m.get("needs_attention")
            else ""
        )
        rows_parts.append(
            f'<li class="program-row"><span class="grade-chip {_grade_class(m["grade"])}">'
            f'{esc(m["grade"])}<span class="visually-hidden"> grade</span></span>'
            f'<div><h3><a href="/agency/{esc(m["id"])}/">{esc(m["name"])}</a>{attn}</h3>'
            f'<p class="meta">{m["score"]} out of 100{_partial_suffix(m.get("grade_qualifier"))} · checked {esc(m["snapshot_date"])}'
            f"{handoff_link}</p>"
            "</div></li>"
        )
    return "".join(rows_parts)


def _compact_member_item(m: dict[str, Any], pill_text: str | None) -> str:
    pill = f' <span class="pill-warn">{esc(pill_text)}</span>' if pill_text else ""
    return (
        f'<li><a href="/agency/{esc(m["id"])}/">{esc(m["name"])}</a>{pill} '
        f'<span class="fineprint">{m["score"]} out of 100</span></li>'
    )


def _compact_member_groups(members: list[dict[str, Any]]) -> str:
    """Members grouped under one heading per grade, in the order given."""
    by_grade: dict[str, list[dict[str, Any]]] = {g: [] for g in _GRADES}
    for m in members:
        by_grade.setdefault(str(m["grade"]), []).append(m)
    parts = []
    for grade, group in by_grade.items():
        if not group:
            continue
        items = "".join(
            _compact_member_item(
                m,
                (m.get("attention_reason") or "needs attention")
                if m.get("needs_attention")
                else None,
            )
            for m in group
        )
        parts.append(
            f'<h3 class="section-sub" id="members-grade-{esc(grade.lower())}">Grade {esc(grade)} '
            f'<span class="grade-count">{len(group)}</span></h3>'
            f'<ul class="program-list program-list-compact">{items}</ul>'
        )
    return "".join(parts)


def _rollup_ntd_state_link(state: str, href: str) -> str:
    """A pointer from a state program page to that state's NTD shapes.txt page."""
    return (
        '<p class="fineprint">Federal reporting: '
        f'<a href="{esc(href)}">{esc(state)} transit feeds and the NTD shapes.txt '
        "requirement</a>, with each tracked feed's shapes.txt and agency_id check.</p>"
    )


#: The free alert, offered for a whole group of feeds near the top of every
#: program page (the 2026-11 IA). The alerts form offers "All agencies" for a
#: reader who supports many; nothing here is paid (ADR 0064's panel stays last).
_ROLLUP_WATCH_CARD = (
    '<section class="watch-card" aria-labelledby="watch-feeds-h">'
    '<h2 class="section-title" id="watch-feeds-h">Watch these feeds</h2>'
    "<p>Get an email before a feed expires or its grade drops.</p>"
    '<p><a class="button button-secondary" href="/subscribe.html">Feed alerts</a></p>'
    "</section>"
)


def _rollup_place_label(rollup: dict[str, Any]) -> str:
    """The place a state or country rollup stands for, or "" for a named cohort.

    A ``country-xx`` rollup is named for its country; a state rollup is named
    "<State> agencies" (the same rule as the directory's place links)."""
    rid = str(rollup["rollup"]["id"])
    name = str(rollup["rollup"]["name"]).strip()
    if rid.startswith("country-"):
        return name
    if rid != "all" and name.endswith(" agencies"):
        return name.removesuffix(" agencies")
    return ""


def _render_rollup(
    rollup: dict[str, Any],
    others: tuple[str, list[dict[str, Any]]] | None = None,
    offer: ProgramOffer | None = None,
    ntd_state: tuple[str, str] | None = None,
) -> str:
    rid = rollup["rollup"]["id"]
    rname = rollup["rollup"]["name"]
    canonical = f"{BASE_URL}/program/{rid}/"
    desc = _rollup_description(
        str(rname),
        _whole_number(rollup.get("agency_count")),
        _whole_number(rollup.get("needs_attention")),
    )
    title = f"{rname}: GTFS quality scores — GTFS Scorecard"
    if rid == "all":
        title, desc = _all_rollup_search_copy(
            _whole_number(rollup.get("agency_count")),
            _whole_number(rollup.get("needs_attention")),
        )
    compact = _is_large_rollup(rollup)
    if compact:
        members_heading = "Feed scorecards by grade: attention first, then alphabetical"
        members_html = _compact_member_groups(rollup["members"])
    else:
        members_heading = "Feed scorecards: attention first, then alphabetical"
        members_html = f'<ul class="program-list">{_full_member_rows(rollup["members"])}</ul>'
    raw_comparison = rollup.get("comparison")
    comparison = raw_comparison if isinstance(raw_comparison, dict) else {}
    raw_distribution = rollup.get("grade_distribution")
    distribution = raw_distribution if isinstance(raw_distribution, dict) else {}
    average_score = rollup.get("average_score")
    guarded_summary, comparable_count = _rollup_guarded_summary(rollup)
    avg = f"{average_score} out of 100 average" if guarded_summary else "average unavailable"
    comparison_contract = _comparison_contract_text(comparison)
    dist_bar = _grade_distribution_bar(distribution, comparable_count) if guarded_summary else ""
    dist_section = (
        f'<section aria-labelledby="dist-h"><h2 class="section-title visually-hidden" '
        f'id="dist-h">Grade distribution</h2>{dist_bar}</section>'
        if dist_bar
        else ""
    )
    expired_section = _rollup_expired_section(rollup)
    reconciliation_section = _rollup_reconciliation_section(rollup)
    realtime_section = _rollup_realtime_section(rollup)
    shapes_section = _rollup_shapes_section(rollup) + (
        _rollup_ntd_state_link(*ntd_state) if ntd_state else ""
    )
    common_fixes_section = _rollup_common_fixes_section(rollup) if guarded_summary else ""
    if guarded_summary:
        comparison_note = (
            f"The average and grade distribution use {comparable_count} canonical, "
            "non-duplicate feed scorecards under one producer contract: "
            f"{comparison_contract}. Every member remains listed below."
        )
    else:
        comparison_note = (
            "The cross-feed average, grade distribution, and shared-fix counts are "
            "unavailable until this rollup has a complete guarded summary under "
            f"{comparison_contract}. Every member remains listed below."
        )
    # Country rollups state their denominator plainly (global_coverage.py's
    # convention): this page measures reviewed feed records, not operators or
    # a country's public transport, and never claims country coverage.
    country_label = str(
        rollup["rollup"].get("country_name") or rollup["rollup"].get("country_code") or ""
    ).strip()
    scope_html = ""
    if country_label:
        record_count = rollup["agency_count"]
        noun = "reviewed feed record" if record_count == 1 else "reviewed feed records"
        scope_html = (
            f'<p class="fineprint">Scope: {record_count} {noun} tracked in '
            f"{esc(country_label)}. This page measures those records, not operators, "
            f"routes, or all public transport in {esc(country_label)}, and it is not "
            f"a claim that GTFS Scorecard covers {esc(country_label)}.</p>"
        )
    # Up is the rollup index, not the agency directory: a reader on one program's
    # page is looking for programs. This is also what the app's own twin does
    # (app.js renderProgram links back to #/programs), and it is how the other 66
    # rollups become reachable from any one of them.
    # A state or country page is a place page too (the 2026-11 IA): its trail
    # reads Home > Agencies > <place>, the level every scorecard in it now
    # shows. Named cohorts keep the rollup index as their parent.
    place = _rollup_place_label(rollup)
    crumb = _breadcrumb(
        [("Home", "/"), ("Agencies", "/agencies/"), (place, None)]
        if place
        else [("Home", "/"), ("Program rollups", "/program/"), (rname, None)]
    )
    outside_html = _rollup_outside_section(others)
    outside_section = f"\n    {outside_html}" if outside_html else ""
    body = f"""    {crumb}
    <a class="backlink" href="/program/">&larr; All program rollups</a>
    <div class="score-hero">
      <div>
        <h1 class="page-title">{esc(rname)}</h1>
        <p class="overall"><strong>{rollup["agency_count"]} feed scorecards</strong> ·
          {avg} · {rollup["needs_attention"]} need attention</p>
        <p class="fineprint">{comparison_note}</p>{scope_html}
      </div>
    </div>
    {_route_rule()}
    {dist_section}
    {_ROLLUP_WATCH_CARD}
    <section aria-labelledby="members-h">
      <h2 class="section-title" id="members-h">{members_heading}</h2>
      {members_html}
    </section>{outside_section}
    {common_fixes_section}
    {expired_section}
    {realtime_section}
    {shapes_section}
    {reconciliation_section}
    {_program_offer_html(offer)}"""
    body = "\n".join(line.rstrip() for line in body.splitlines())
    return _page(
        title=title,
        description=desc,
        canonical=canonical,
        body=body,
        jsonld=[
            _collection_page_jsonld(rname, desc, canonical),
            _rollup_dataset_jsonld(rollup, desc, canonical),
        ],
    )


# The independence promise, in the words /support/, /bundle/, the shared footer,
# and ADR 0049 already use. Every surface that names the paid tier repeats this
# sentence rather than paraphrasing it, so a reader who meets the offer on a
# second page meets the same promise, and changing the promise stays one edit.
_BUNDLE_INDEPENDENCE = (
    "A purchase buys no influence over grades, methodology, or which agencies are listed."
)

# The other half of that promise: what stays free however much anyone spends.
_BOARD_REPORT_DOC_URL = "https://github.com/ChelseaKR/gtfs-scorecard/blob/main/docs/board-report.md"

_BUNDLE_FREE_NOTE = (
    "Scoring is free for every agency, and each agency keeps a free, printable board "
    "one-pager on its own page."
)


def _bundle_pointer(lead: str) -> str:
    """One paragraph for a program-audience page: the board reports are free.

    Program report bundles are closed (ADR 0086), so this no longer points at a
    purchase. It says what a program can do instead: take each agency's free
    board one-pager, or generate the same file for every agency with the
    open-source command. ``lead`` says why the reader of that page would want
    it. Authored markup, not data, and no price appears here.
    """
    return (
        f'<p class="fineprint">{lead} {_BUNDLE_FREE_NOTE} A program can also '
        f'<a href="{_BOARD_REPORT_DOC_URL}">generate the board report for every agency it '
        f"supports</a> with the open-source command. {_BUNDLE_INDEPENDENCE}</p>"
    )


def _rollup_member_row(m: dict[str, Any], note: str, compact: bool = False) -> str:
    """A program-list row for the expired worklist, with a how-long-ago flag.

    ``compact`` is the large-rollup form: one name link, the note and the score.
    """
    if compact:
        return _compact_member_item(m, note)
    top_fix_code = _safe_finding_code(m.get("top_fix_code"))
    handoff_link = (
        f' · <a class="program-next" href="{esc(_rs_finding_url(f"/agency/{m['id']}/", top_fix_code))}">'
        "Open next finding</a>"
        if top_fix_code
        else ""
    )
    return (
        f'<li class="program-row"><span class="grade-chip {_grade_class(m["grade"])}">'
        f'{esc(m["grade"])}<span class="visually-hidden"> grade</span></span>'
        f'<div><h3><a href="/agency/{esc(m["id"])}/">{esc(m["name"])}</a> '
        f'<span class="pill-warn">{esc(note)}</span></h3>'
        f'<p class="meta">{m["score"]} out of 100{_partial_suffix(m.get("grade_qualifier"))} · checked {esc(m["snapshot_date"])}'
        f"{handoff_link}</p>"
        "</div></li>"
    )


def _rollup_expired_section(rollup: dict[str, Any]) -> str:
    """A worklist of this program's expired feeds, split lapsed vs stale.

    This is the call list a liaison reads first: which agencies dropped out of
    trip planners, how long ago, and which kind of fix each one needs.
    """
    by_status: dict[str, list[dict[str, Any]]] = {"lapsed": [], "stale": []}
    for m in rollup["members"]:
        if m.get("expiry_status") in by_status:
            by_status[m["expiry_status"]].append(m)
    if not (by_status["lapsed"] or by_status["stale"]):
        return ""
    for group in by_status.values():
        # Most recently expired first: closest to recovery, most likely still running.
        group.sort(key=lambda m: m.get("days_until_expiry") or 0, reverse=True)

    compact = _is_large_rollup(rollup)
    groups = []
    if by_status["lapsed"]:
        rows = "".join(
            _rollup_member_row(
                m, f"expired {_expired_ago(m['days_until_expiry'])}", compact=compact
            )
            for m in by_status["lapsed"]
        )
        groups.append(
            '<h3 class="section-sub" id="rollup-lapsed">Recently lapsed '
            f'<span class="grade-count">{len(by_status["lapsed"])}</span></h3>'
            '<p class="group-note">Expired within the last year. Likely still running; a '
            "re-export with a longer calendar brings each one back into trip planners.</p>"
            f'<ul class="program-list">{rows}</ul>'
        )
    if by_status["stale"]:
        rows = "".join(
            _rollup_member_row(
                m, f"expired {_expired_ago(m['days_until_expiry'])}", compact=compact
            )
            for m in by_status["stale"]
        )
        groups.append(
            '<h3 class="section-sub" id="rollup-stale">Expired over a year ago '
            f'<span class="grade-count">{len(by_status["stale"])}</span></h3>'
            '<p class="group-note">Expired more than a year ago. The listed URL is usually still '
            "canonical, so the source stopped refreshing. Confirm the agency still runs before "
            "reading the grade as a current failure.</p>"
            f'<ul class="program-list">{rows}</ul>'
        )
    total = rollup.get("expired", {}).get("total", 0)
    return (
        '<section class="expired-panel" aria-labelledby="rollup-expired-h">'
        '<h2 class="section-title" id="rollup-expired-h">Expired feeds '
        f'<span class="grade-count">{total} of {rollup["agency_count"]}</span></h2>'
        '<p class="page-lede">These feeds have run out and dropped from trip planners. '
        "Start the program's outreach here.</p>"
        f"{''.join(groups)}</section>"
    )


def _plural(count: int, singular: str, plural: str) -> str:
    return singular if count == 1 else plural


def _month_label(month: str) -> str:
    """Turn an ISO year-month into readable prose, or pass it through unchanged.

    Reuses the module's one-indexed ``_MONTH_NAMES`` table, defined below with
    the authored-Markdown helpers, so month names have a single spelling.
    """
    year, _, number = month.partition("-")
    if not number.isdigit() or not 1 <= int(number) <= 12:
        return month
    return f"{_month_name(int(number))} {year}"


def _rollup_reconciliation_section(rollup: dict[str, Any]) -> str:
    """How this program's feed records line up with a transport authority's own directory.

    The scorecard's registry was assembled from open feed catalogs, so it was
    never the same list as the roster a state program keeps. Saying how far
    the two agree, and where they do not, lets a reader from that program
    check this page against something they already trust. Uncertain matches are
    reported as their own figure and never counted as agreement. Absent when no
    directory has been mapped for the program.
    """
    rec = rollup.get("reconciliation")
    if not rec or not rec.get("reconciled_records"):
        return ""
    matched = rec["matched_records"]
    reconciled = rec["reconciled_records"]
    month = esc(_month_label(str(rec.get("directory_month") or "")))
    source = esc(str(rec.get("directory_source") or ""))
    uncertain = int(rec["uncertain_records"])
    absent = int(rec["absent_records"])
    parts = [
        f'<p class="page-lede">Of the {reconciled} feed records on this page, '
        f"{matched} are matched to an agency in the state's own monthly GTFS report "
        f"directory ({month}). Those reports cover the schedule side; this page adds a "
        "daily evidence layer on top of them. Nothing here changes a grade.</p>",
        '<ul class="fineprint">',
        f"<li>{uncertain} {_plural(uncertain, 'record has', 'records have')} a plausible "
        "match that the evidence does not settle, so it is left unmatched rather than "
        "asserted.</li>",
        f"<li>{absent} {_plural(absent, 'record has', 'records have')} no counterpart in "
        "that directory. Most are services the state's monthly reports do not carry, such "
        "as park, campus, and private shuttles.</li>",
        f"<li>The matched records describe {rec['organizations_matched']} distinct "
        "organizations, because one operator can publish more than one feed.</li>",
    ]
    directory_only = int(rec.get("directory_only_agencies") or 0)
    if directory_only:
        parts.append(
            f"<li>{directory_only} agencies in that directory have no feed record here yet. "
            "They are the clearest place to grow this registry.</li>"
        )
    parts.append("</ul>")
    parts.append(
        f'<p class="fineprint">Directory read on {esc(str(rec.get("directory_retrieved_on") or ""))} '
        f'from <a href="{source}" rel="external">{source}</a>. Method: '
        '<a href="https://github.com/ChelseaKR/gtfs-scorecard/blob/main/docs/'
        'california-reconciliation.md">how the crosswalk is built</a>.</p>'
    )
    inner = "".join(parts)
    return (
        '<section class="expired-panel" aria-labelledby="rollup-reconcile-h">'
        '<h2 class="section-title" id="rollup-reconcile-h">Matched to the state report directory '
        f'<span class="grade-count">{matched} of {reconciled}</span></h2>'
        f"{inner}</section>"
    )


def _rollup_realtime_section(rollup: dict[str, Any]) -> str:
    """Realtime reliability across the program, agency by agency.

    A state program's monthly reports assess the schedule side and check
    realtime presence at most a couple of times a month. The monitor here
    samples on a schedule and records whether each feed answered, how far
    behind its header timestamp was, and how much of the scheduled service
    showed up in it. This shows that record for the whole cohort at once.

    Least reliable first, because that is the outreach order. Members the
    monitor has not observed are named as a count, never shown as a zero.
    Nothing here changes a grade.
    """
    rt = rollup.get("realtime")
    if not rt or not rt.get("members"):
        return ""
    rows = []
    for m in rt["members"]:
        lag = (
            f"{m['median_lag_seconds']}s behind"
            if m.get("median_lag_seconds") is not None
            else "no header timestamp"
        )
        cov = (
            f", {m['median_coverage_pct']}% of scheduled trips"
            if m.get("median_coverage_pct") is not None
            else ""
        )
        rows.append(
            f'<li class="program-row"><a href="/agency/{esc(m["id"])}/">{esc(m["name"])}</a>'
            f'<span class="fineprint">answered {m["uptime_pct"]}% of {m["observations"]} '
            f"{_plural(int(m['observations']), 'check', 'checks')} &middot; "
            f"{esc(lag)}{esc(cov)}</span></li>"
        )
    configured = rt["configured_feed_records"]
    monitored = rt["monitored_feed_records"]
    unmonitored = max(0, configured - monitored)
    noun = _plural(configured, "feed record", "feed records")
    if unmonitored:
        summary = (
            f"{monitored} of the {configured} {noun} here with a realtime endpoint "
            "configured have been sampled by the monitor so far."
        )
    else:
        summary = (
            f"All {configured} {noun} here with a realtime endpoint configured have been "
            "sampled by the monitor."
        )
    if unmonitored:
        summary += (
            f" The other {unmonitored} are waiting on their first sample and are not "
            "shown as failing."
        )
    medians = []
    if rt.get("median_uptime_pct") is not None:
        medians.append(f"median uptime {rt['median_uptime_pct']}%")
    if rt.get("median_lag_seconds") is not None:
        medians.append(f"median lag {rt['median_lag_seconds']}s")
    if rt.get("median_coverage_pct") is not None:
        medians.append(f"median trip coverage {rt['median_coverage_pct']}%")
    median_line = (
        f'<p class="fineprint">Across the monitored feeds: {esc(", ".join(medians))}.</p>'
        if medians
        else ""
    )
    return (
        '<section class="expired-panel" aria-labelledby="rollup-rt-h">'
        '<h2 class="section-title" id="rollup-rt-h">Realtime health '
        f'<span class="grade-count">{monitored} monitored</span></h2>'
        f'<p class="page-lede">{summary} Least reliable first. Reachability, how far behind '
        "each feed's own timestamp runs, and how much of the scheduled service appears in "
        "it. Sampled on a schedule rather than continuously, and it changes no grade.</p>"
        f'{median_line}<ul class="program-list">{"".join(rows)}</ul></section>'
    )


def _rollup_shapes_section(rollup: dict[str, Any]) -> str:
    """A worklist of this program's members not yet covered by shapes.txt, the
    liaison-facing half of the per-agency NTD shapes readiness check (03-A1).
    FTA's July 2025 final rule requires shapes.txt covering every trip for
    Reduced, Rural, and Tribal NTD reporters by Report Year 2026 (Full
    Reporters already, RY2025); this checks the feed itself, not each
    agency's reporter type, so it is a heads-up to check against each
    agency's own filing, never a claim that a listed agency is currently
    out of compliance. Absent when nothing in the cohort has a gap, or when
    the cohort has no measured members (all non-US, or artifacts that
    predate the check)."""
    shapes = rollup.get("shapes_readiness")
    if not shapes or not (shapes["not_ready"] or shapes["at_risk"]):
        return ""
    gaps = [m for m in rollup["members"] if m.get("shapes_status") in ("not_ready", "at_risk")]
    gaps.sort(key=lambda m: (m["shapes_status"] != "not_ready", m["id"]))
    rows = "".join(
        _rollup_member_row(
            m,
            _get_ntd_labels().get(m["shapes_status"], m["shapes_status"]),
            compact=_is_large_rollup(rollup),
        )
        for m in gaps
    )
    measured = shapes["total"] - shapes["not_measured"]
    return (
        '<section class="expired-panel" aria-labelledby="rollup-shapes-h">'
        '<h2 class="section-title" id="rollup-shapes-h">shapes.txt coverage '
        f'<span class="grade-count">{shapes["ready"]} of {measured}</span></h2>'
        '<p class="page-lede">The FTA National Transit Database requires shapes.txt covering '
        "every trip (Reduced, Rural, and Tribal reporters by Report Year 2026; Full Reporters "
        "already). These agencies are not fully covered yet. Check each one against its own "
        "NTD filing.</p>"
        f'<ul class="program-list">{rows}</ul></section>'
    )


def _rollup_common_fixes_section(rollup: dict[str, Any]) -> str:
    """The fixes this program's own agencies already share, from each member's
    top_fixes (build_rollup's common_fixes, counted the same way and already
    published in the rollup JSON, just not previously rendered anywhere). A
    liaison reads this as "one export setting would lift several agencies at
    once", the same framing top_fixes already uses per agency, applied across
    the cohort. Cross-links each code's fix guide the same way agency findings
    do. Only codes shared by more than one member appear (build_rollup already
    filters to that), so this is never a single agency's own list restated;
    absent when nothing in the cohort is shared."""
    common = rollup.get("common_fixes") or []
    if not common:
        return ""
    rid = rollup["rollup"]["id"]
    top = 10
    shown = common[:top]
    rows = "".join(
        f'<li class="event"><p><strong>{esc(item["fix"])}</strong>'
        f"{_fix_guide_link(item['code'])}</p>"
        f'<p class="meta">Shared by {item["agencies"]} agencies in this group.</p></li>'
        for item in shown
    )
    more = (
        f'<p class="fineprint">{len(common) - top} more shared fixes not shown here; see the '
        f'full list at <a href="/data/artifacts/rollups/{esc(rid)}.json">{esc(rid)}.json</a>.</p>'
        if len(common) > top
        else ""
    )
    return (
        '<section aria-labelledby="rollup-common-fixes-h">'
        '<h2 class="section-title" id="rollup-common-fixes-h">Fixes shared across this group'
        "</h2>"
        '<p class="page-lede">The same fix shows up in more than one agency\'s top 3 here, '
        "often the same export setting or scheduling-software step. Worth raising once with "
        "every agency it touches.</p>"
        f'<ul class="events">{rows}</ul>{more}</section>'
    )


def _write_program_pages(
    art: Path,
    write: Callable[..., None],
    directory_records: list[dict[str, Any]] | None = None,
    offer: ProgramOffer | None = None,
    ntd_state_links: dict[str, str] | None = None,
) -> None:
    """Every ``/program/<id>/`` rollup page, then ``/program/`` listing them.

    The index is built from the payloads this run actually rendered, not from
    the index artifact, so it can never list a page that was not written — and
    it is skipped entirely when nothing rendered, which keeps each rollup page's
    "All program rollups" breadcrumb pointing at a page that exists.

    Lifted out of ``render_site`` with its loop and both guards, which is a net
    ratchet-down of three branches on the site's largest function (CQ-05): the
    index is new work, and the function it would have been written inside is the
    one thing in this module already listed as debt.
    """
    rollup_index = art / "rollups" / "index.json"
    if not rollup_index.exists():
        return
    rendered: list[dict[str, Any]] = []
    # A state's rollup (id == the state's slug) points at that state's NTD page,
    # when one was written; nothing else is matched by name.
    ntd_by_slug = {
        state_slug(state): (state, href) for state, href in (ntd_state_links or {}).items()
    }
    for entry in json.loads(rollup_index.read_text()).get("rollups", []):
        payload_file = art / "rollups" / f"{entry['id']}.json"
        if not payload_file.exists():
            continue
        payload = json.loads(payload_file.read_text())
        rendered.append(payload)
        others = state_hub_outside_members(payload, directory_records or [])
        # A real <lastmod>, in the convention the sitemap comment already sets:
        # generated pages pass a date they can source, hand-authored pages pass
        # none. The rollups were the only generated family passing none, so a
        # crawler had nothing to schedule 68 pages by. The date is the newest
        # member snapshot, never the payload's generated_at -- every deploy
        # rebuilds the rollups, so that field is the build clock and would
        # restate "today" on 68 pages that did not change.
        write(
            f"program/{entry['id']}/index.html",
            _render_rollup(payload, others, offer, ntd_by_slug.get(str(entry["id"]))),
            f"{BASE_URL}/program/{entry['id']}/",
            lastmod=_rollup_content_date(payload) or None,
        )
    if rendered:
        # The index changes whenever any rollup it summarizes does, so the
        # newest member snapshot across them all is its own date -- read from the
        # same payloads the rows are built from.
        index_lastmod = max((_rollup_content_date(payload) for payload in rendered), default="")
        write(
            "program/index.html",
            _render_program_index(rendered),
            f"{BASE_URL}/program/",
            lastmod=index_lastmod or None,
        )
