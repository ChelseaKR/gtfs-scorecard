"""Generate crawlable static HTML from published artifacts (SEO).

The web app is a hash-routed single-page app, so its agency pages, rollups, and
fix guides are not individually indexable: search engines see one URL. This
renders a static, server-rendered HTML page per agency, per rollup, and per fix
code at a real path, plus a static agency index, sitemap.xml, and robots.txt, so
the content can be crawled and ranked. Each page carries a unique title, meta
description, canonical URL, Open Graph tags, and JSON-LD, and links into the
interactive app.

Output goes under web/ (the Pages deploy copies web/. to the site root), so the
pages are served at /agency/<id>/, /program/<id>/, and /fix/<code>/.
"""

from __future__ import annotations

# This module emits HTML; long literal lines (URLs, markup) are inherent.
# ruff: noqa: E501
import contextlib
import datetime as dt
import hashlib
import json
import logging
import math
import re
import shutil
import sys
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlencode, urlsplit

from ._stats import _GRADES
from .anomaly import latest_anomaly
from .atomfeed import agency_change_feed, site_change_feed
from .clearance import absence_was_checked
from .comparisons import (
    current_producer_contract_suffix,
    reader_archive_profile,
    same_producer_contract,
)
from .completeness import WEIGHTS as COMPLETENESS_WEIGHTS
from .config import Agency, artifacts_dir
from .conformance import assess as conformance_assess
from .consequence import CONTEXT_HEADING, NOT_A_RANKING, FeedContext
from .constants_export import GRADE_RANK
from .directory import build_directory
from .embed_badge import HEIGHT as BADGE_HEIGHT
from .embed_badge import WIDTH as BADGE_WIDTH
from .embed_badge import BadgeState, badge_sentence, badge_state, render_named_badge
from .feed_provenance import feed_source_lede, mirror_copy_caveat
from .feeddiff import FeedDiff, diff_artifacts
from .findings_national import agency_findings
from .fixlog import load_fixlog
from .google_gate import from_artifact as google_from_artifact
from .i18n import (
    APP_CATALOG_LOCALES,
    CATALOG_DIR,
    PSEUDOLOCALE,
    SUPPORTED_LOCALES,
    load_app_catalog,
    validate_catalogs,
)
from .identity import normalized_mdb_id, resolve_published_agency_name
from .instance import ORG_NAME
from .jurisdiction_guidance import guidance_for
from .license_notice import LicenseNotice, notice_for_agency, notice_html
from .location import country_name, resolve_published_location
from .metrics import (
    expiry_status,
    operating_signal,
    presented_freshness_summary,
    resolve_service_horizon_status,
)
from .ntd import assess as ntd_assess
from .ntd import presented_readiness as presented_ntd_readiness
from .ntd_coverage import (
    published_reporter_coverage,
)
from .pages_coverage import (
    _ACCESS_BAND_LABELS as _ACCESS_BAND_LABELS,
)
from .pages_coverage import (
    _EQUITY_BRUSH_JS as _EQUITY_BRUSH_JS,
)
from .pages_coverage import (
    _FEDERAL_REGISTER_GTFS_WAIVER_PROPOSAL as _FEDERAL_REGISTER_GTFS_WAIVER_PROPOSAL,
)
from .pages_coverage import (
    _FEDERAL_REGISTER_RY2026 as _FEDERAL_REGISTER_RY2026,
)
from .pages_coverage import (
    _FEDERAL_REGISTER_RY2026_PROPOSAL as _FEDERAL_REGISTER_RY2026_PROPOSAL,
)
from .pages_coverage import (
    _FLEX_SHAPES_CAVEAT as _FLEX_SHAPES_CAVEAT,
)
from .pages_coverage import (
    _MAP_GRADE_COLOR as _MAP_GRADE_COLOR,
)
from .pages_coverage import (
    _MAP_LIB_VERSION as _MAP_LIB_VERSION,
)
from .pages_coverage import (
    _MAP_TABLE_INITIAL_ROWS as _MAP_TABLE_INITIAL_ROWS,
)
from .pages_coverage import (
    _NATIONAL_ROUTES_PMTILES as _NATIONAL_ROUTES_PMTILES,
)
from .pages_coverage import (
    _NEED_LABELS as _NEED_LABELS,
)
from .pages_coverage import (
    _NEED_TIER_FILL as _NEED_TIER_FILL,
)
from .pages_coverage import (
    _NEED_TIER_PATTERN as _NEED_TIER_PATTERN,
)
from .pages_coverage import (
    _PMTILES_LIB_VERSION as _PMTILES_LIB_VERSION,
)
from .pages_coverage import (
    _PROBLEM_CHART_LABELS as _PROBLEM_CHART_LABELS,
)
from .pages_coverage import (
    _ROUTE_TYPE_MAP_COLORS as _ROUTE_TYPE_MAP_COLORS,
)
from .pages_coverage import (
    _ROUTE_TYPE_OTHER as _ROUTE_TYPE_OTHER,
)
from .pages_coverage import (
    _RT_BAND_LABELS as _RT_BAND_LABELS,
)
from .pages_coverage import (
    _SHAPES_NOTICE_QUOTE as _SHAPES_NOTICE_QUOTE,
)
from .pages_coverage import (
    _STATE_AGENCY_ID_LABELS as _STATE_AGENCY_ID_LABELS,
)
from .pages_coverage import (
    _STATE_SHAPES_LABELS as _STATE_SHAPES_LABELS,
)
from .pages_coverage import (
    _TREND_MAX_DOTS as _TREND_MAX_DOTS,
)
from .pages_coverage import (
    _TREND_MONTHS as _TREND_MONTHS,
)
from .pages_coverage import (
    _TREND_X_INSET as _TREND_X_INSET,
)
from .pages_coverage import (
    _access_sections as _access_sections,
)
from .pages_coverage import (
    _beyond_validator_stat as _beyond_validator_stat,
)
from .pages_coverage import (
    _corpus_trend_chart as _corpus_trend_chart,
)
from .pages_coverage import (
    _coverage_shares as _coverage_shares,
)
from .pages_coverage import (
    _equity_choropleth as _equity_choropleth,
)
from .pages_coverage import (
    _grade_color_expr as _grade_color_expr,
)
from .pages_coverage import (
    _leaderboard_sections as _leaderboard_sections,
)
from .pages_coverage import (
    _map_feature as _map_feature,
)
from .pages_coverage import (
    _ntd_state_title as _ntd_state_title,
)
from .pages_coverage import (
    _portable_rollup_table as _portable_rollup_table,
)
from .pages_coverage import (
    _problem_chart_label as _problem_chart_label,
)
from .pages_coverage import (
    _render_adoption_page as _render_adoption_page,
)
from .pages_coverage import (
    _render_disappeared_page as _render_disappeared_page,
)
from .pages_coverage import (
    _render_equity_page as _render_equity_page,
)
from .pages_coverage import (
    _render_focus_page as _render_focus_page,
)
from .pages_coverage import (
    _render_map_page as _render_map_page,
)
from .pages_coverage import (
    _render_ntd_page as _render_ntd_page,
)
from .pages_coverage import (
    _render_ntd_state_page as _render_ntd_state_page,
)
from .pages_coverage import (
    _render_problems_page as _render_problems_page,
)
from .pages_coverage import (
    _render_pulse_page as _render_pulse_page,
)
from .pages_coverage import (
    _render_routes_page as _render_routes_page,
)
from .pages_coverage import (
    _render_rt_page as _render_rt_page,
)
from .pages_coverage import (
    _render_shapes_page as _render_shapes_page,
)
from .pages_coverage import (
    _reporter_coverage_section as _reporter_coverage_section,
)
from .pages_coverage import (
    _rescored_control_note as _rescored_control_note,
)
from .pages_coverage import (
    _rescored_note as _rescored_note,
)
from .pages_coverage import (
    _ridership_impact_line as _ridership_impact_line,
)
from .pages_coverage import (
    _route_type_color_expr as _route_type_color_expr,
)
from .pages_coverage import (
    _routes_map_script as _routes_map_script,
)
from .pages_coverage import (
    _rt_vintage_line as _rt_vintage_line,
)
from .pages_coverage import (
    _state_cell as _state_cell,
)
from .pages_coverage import (
    _state_reporters_section as _state_reporters_section,
)
from .pages_coverage import (
    _state_shapes_cell as _state_shapes_cell,
)
from .pages_coverage import (
    _trend_axis_window as _trend_axis_window,
)
from .pages_coverage import (
    _trend_chart_and_table as _trend_chart_and_table,
)
from .pages_coverage import (
    _trend_date_labels as _trend_date_labels,
)
from .pages_coverage import (
    _trend_move as _trend_move,
)
from .pages_coverage import (
    _trend_sections as _trend_sections,
)
from .pages_coverage import (
    _trend_x_positions as _trend_x_positions,
)
from .pages_coverage import (
    _write_catalog as _write_catalog,
)
from .pages_coverage import (
    _write_ntd_state_pages as _write_ntd_state_pages,
)
from .pages_docs import (
    _AUTHORED_DATE_KEYS as _AUTHORED_DATE_KEYS,
)
from .pages_docs import (
    _AUTHORED_FRONT_MATTER as _AUTHORED_FRONT_MATTER,
)
from .pages_docs import (
    _FIX_MARKDOWN as _FIX_MARKDOWN,
)
from .pages_docs import (
    _GUIDE_WORKFLOW_SECTIONS as _GUIDE_WORKFLOW_SECTIONS,
)
from .pages_docs import (
    _MONTH_NAMES as _MONTH_NAMES,
)
from .pages_docs import (
    _SANDBOX_JS as _SANDBOX_JS,
)
from .pages_docs import (
    _SANDBOX_STYLE as _SANDBOX_STYLE,
)
from .pages_docs import (
    _STALENESS_BUCKETS as _STALENESS_BUCKETS,
)
from .pages_docs import (
    COMMON_FINDINGS_DESCRIPTION as COMMON_FINDINGS_DESCRIPTION,
)
from .pages_docs import (
    VALIDATOR_PAGE_DESCRIPTION as VALIDATOR_PAGE_DESCRIPTION,
)
from .pages_docs import (
    _authored_dates_html as _authored_dates_html,
)
from .pages_docs import (
    _AuthoredMarkdown as _AuthoredMarkdown,
)
from .pages_docs import (
    _canonical_state as _canonical_state,
)
from .pages_docs import (
    _correction_rows as _correction_rows,
)
from .pages_docs import (
    _fix_article_about as _fix_article_about,
)
from .pages_docs import (
    _fix_category as _fix_category,
)
from .pages_docs import (
    _fix_description as _fix_description,
)
from .pages_docs import (
    _global_coverage_charts as _global_coverage_charts,
)
from .pages_docs import (
    _global_coverage_section as _global_coverage_section,
)
from .pages_docs import (
    _global_coverage_value as _global_coverage_value,
)
from .pages_docs import (
    _insert_authored_dates as _insert_authored_dates,
)
from .pages_docs import (
    _load_authored_metadata as _load_authored_metadata,
)
from .pages_docs import (
    _md_to_html as _md_to_html,
)
from .pages_docs import (
    _methodology_versions_section as _methodology_versions_section,
)
from .pages_docs import (
    _parse_authored_date as _parse_authored_date,
)
from .pages_docs import (
    _parse_authored_markdown as _parse_authored_markdown,
)
from .pages_docs import (
    _plain_html_text as _plain_html_text,
)
from .pages_docs import (
    _render_accessibility as _render_accessibility,
)
from .pages_docs import (
    _render_claim_page as _render_claim_page,
)
from .pages_docs import (
    _render_common_findings_page as _render_common_findings_page,
)
from .pages_docs import (
    _render_corrections as _render_corrections,
)
from .pages_docs import (
    _render_crosswalk_page as _render_crosswalk_page,
)
from .pages_docs import (
    _render_fix as _render_fix,
)
from .pages_docs import (
    _render_fix_index as _render_fix_index,
)
from .pages_docs import (
    _render_guide as _render_guide,
)
from .pages_docs import (
    _render_not_found_page as _render_not_found_page,
)
from .pages_docs import (
    _render_press_page as _render_press_page,
)
from .pages_docs import (
    _render_procurement as _render_procurement,
)
from .pages_docs import (
    _render_spanish_rider_page as _render_spanish_rider_page,
)
from .pages_docs import (
    _render_status as _render_status,
)
from .pages_docs import (
    _render_validator_page as _render_validator_page,
)
from .pages_docs import (
    _sandbox_section as _sandbox_section,
)
from .pages_docs import (
    _scope_run_summary as _scope_run_summary,
)
from .pages_docs import (
    _sensitivity_note as _sensitivity_note,
)
from .pages_docs import (
    _sitemap as _sitemap,
)
from .pages_docs import (
    _staleness_distribution as _staleness_distribution,
)
from .pages_docs import (
    _status_commitment_section as _status_commitment_section,
)
from .pages_docs import (
    _status_evidence_section as _status_evidence_section,
)
from .pages_docs import (
    _status_shard_rows as _status_shard_rows,
)
from .pages_docs import (
    _tech_article_jsonld as _tech_article_jsonld,
)
from .pages_docs import (
    _write_common_findings_page as _write_common_findings_page,
)
from .pages_docs import (
    _write_validator_page as _write_validator_page,
)
from .pages_programs import (
    _BOARD_REPORT_DOC_URL as _BOARD_REPORT_DOC_URL,
)
from .pages_programs import (
    _BUNDLE_FREE_NOTE as _BUNDLE_FREE_NOTE,
)
from .pages_programs import (
    _BUNDLE_INDEPENDENCE as _BUNDLE_INDEPENDENCE,
)
from .pages_programs import (
    _ISO_DATE_RE as _ISO_DATE_RE,
)
from .pages_programs import (
    _PROGRAM_INDEX_LEDE as _PROGRAM_INDEX_LEDE,
)
from .pages_programs import (
    _ROLLUP_WATCH_CARD as _ROLLUP_WATCH_CARD,
)
from .pages_programs import (
    COMPACT_ROLLUP_MIN_MEMBERS as COMPACT_ROLLUP_MIN_MEMBERS,
)
from .pages_programs import (
    _all_rollup_search_copy as _all_rollup_search_copy,
)
from .pages_programs import (
    _bundle_pointer as _bundle_pointer,
)
from .pages_programs import (
    _compact_member_groups as _compact_member_groups,
)
from .pages_programs import (
    _compact_member_item as _compact_member_item,
)
from .pages_programs import (
    _full_member_rows as _full_member_rows,
)
from .pages_programs import (
    _is_large_rollup as _is_large_rollup,
)
from .pages_programs import (
    _month_label as _month_label,
)
from .pages_programs import (
    _plural as _plural,
)
from .pages_programs import (
    _render_program_index as _render_program_index,
)
from .pages_programs import (
    _render_rollup as _render_rollup,
)
from .pages_programs import (
    _rollup_common_fixes_section as _rollup_common_fixes_section,
)
from .pages_programs import (
    _rollup_content_date as _rollup_content_date,
)
from .pages_programs import (
    _rollup_dataset_jsonld as _rollup_dataset_jsonld,
)
from .pages_programs import (
    _rollup_description as _rollup_description,
)
from .pages_programs import (
    _rollup_expired_section as _rollup_expired_section,
)
from .pages_programs import (
    _rollup_member_row as _rollup_member_row,
)
from .pages_programs import (
    _rollup_ntd_state_link as _rollup_ntd_state_link,
)
from .pages_programs import (
    _rollup_outside_section as _rollup_outside_section,
)
from .pages_programs import (
    _rollup_place_label as _rollup_place_label,
)
from .pages_programs import (
    _rollup_realtime_section as _rollup_realtime_section,
)
from .pages_programs import (
    _rollup_reconciliation_section as _rollup_reconciliation_section,
)
from .pages_programs import (
    _rollup_shapes_section as _rollup_shapes_section,
)
from .pages_programs import (
    _state_slug as _state_slug,
)
from .pages_programs import (
    _whole_number as _whole_number,
)
from .pages_programs import (
    _write_program_pages as _write_program_pages,
)
from .pages_programs import (
    state_hub_outside_members as state_hub_outside_members,
)
from .pages_tools import (
    _render_check_page,
    _render_compare_page,
    _render_compare_picker_data,
    _render_query_page,
    _render_tools_page,
)
from .removed_twins import RemovedTwin, load_removed_twins
from .rule_links import (
    BEST_PRACTICE,
    REALTIME_REFERENCE,
    REFERENCE,
    RULE_LINKS,
    RuleLink,
    rule_link_for,
)
from .score import grade_qualifier, letter_grade, published_score, qualified_grade
from .site_shell import (  # noqa: F401  (re-exported: the site's shared shell)
    _SOCIAL_IMAGE_HEIGHT,
    _SOCIAL_IMAGE_URL,
    _SOCIAL_IMAGE_WIDTH,
    BASE_URL,
    BUNDLE_PLAN_PATH,
    CATEGORY_LABELS,
    CATEGORY_ORDER,
    SEVERITY_LABELS,
    STATIC_NAV_PAGES,
    _breadcrumb,
    _grade_class,
    _nav_active,
    _nav_html,
    _nav_stops_html,
    _page,
    _redirect_page,
    _repo_root,
    bundle_offer_nodes,
    esc,
    json_for_script,
    sync_static_navs,
    utc_stamp,
)
from .timemachine import Event, grade_story, history_events
from .timemachine import finding_codes as _finding_codes
from .tool_profiles import detect_tool
from .url_redaction import is_credential_param, redact_artifact

log = logging.getLogger(__name__)

FIX_CODES_WITH_PAGES: set[str] = set()  # filled in by render_fixes()

#: The five validator notices ranked on /fix/common-validator-findings/
#: (docs/common-validator-findings.md), chosen from the published problem
#: counts of 2026-12-19. Data, not prose: tests/test_common_validator_findings.py
#: asserts the guide has a section for each, so the list and the page move together.
COMMON_VALIDATOR_FINDINGS: tuple[str, ...] = (
    "unknown_column",
    "mixed_case_recommended_field",
    "missing_feed_contact_email_and_url",
    "non_ascii_or_non_printable_char",
    "missing_recommended_field",
)
COMMON_FINDINGS_PATH = "/fix/common-validator-findings/"
#: Filled in by render_site() only when the guide page is written, so no
#: finding links to a page that a checkout without the document lacks.
COMMON_FINDINGS_LINKED: set[str] = set()


def _strip_blank_line_whitespace(markup: str) -> str:
    """Keep optional template fragments from leaving whitespace-only lines."""
    return re.sub(r"(?m)^[ \t]+$", "", markup)


def _finding_severity_badge(value: object) -> str:
    """Render an artifact severity from fixed labels and CSS classes only."""
    key = str(value or "").upper()
    if key == "ERROR":
        class_name, label = "sev-error", SEVERITY_LABELS["ERROR"]
    elif key == "WARNING":
        class_name, label = "sev-warning", SEVERITY_LABELS["WARNING"]
    else:
        class_name, label = "sev-info", SEVERITY_LABELS["INFO"]
    return f'<span class="sev {class_name}">{esc(label)}</span>'


# Non-validator RuleLink.kind -> the phrase naming that authority, for the
# "Finding code" line's visually-hidden context. A dict, not an if/elif
# chain, so a kind added to rule_links.py without an entry here raises a
# KeyError instead of silently falling through to the wrong authority name
# (exactly the kind of drift ADR 0024 exists to prevent).
_NON_VALIDATOR_WHERE = {
    BEST_PRACTICE: "GTFS Best Practices",
    REFERENCE: "the GTFS Schedule reference",
    REALTIME_REFERENCE: "the GTFS-Realtime reference",
}


def _route_rule() -> str:
    dots = '<span class="stopdot"></span>'
    return (
        '<div class="route-rule" role="presentation"><span class="stopdot"></span>'
        f'<span class="seg"></span>{dots}<span class="seg"></span>{dots}'
        '<span class="seg"></span><span class="stopdot"></span></div>'
    )


def _fix_guide_link(code: str) -> str:
    """Link a finding to its fix guide, naming the finding the guide is about.

    Measured on the rendered site on 2026-09-13: "Read the fix guide" was the
    text of 23,304 of the 23,360 internal links into /fix/, spread over 2,052
    pages and pointing at 40 different guides. On /problems/ alone, 23 links
    reading the same six words went to 23 different destinations.

    Two separate things followed from that, and naming the destination closes
    both. WCAG 2.2 AAA 2.4.9 Link Purpose (Link Only) asks that a link's
    purpose be identifiable from its text alone, and docs/accessibility.md
    records that criterion as MET; a page carrying 23 identically worded links
    to 23 different pages is the criterion's own failure case. Two of the four
    callers below (the fix-loop list and the program rollup's shared findings)
    do not print the code anywhere near the link, so there was no adjacent
    context to fall back on either.

    The code is also the string a practitioner has in hand when their feed is
    failing, and the fix guides are the only pages here written for that
    reader rather than for someone looking up a stop. _rule_ref_link already
    spends a code-bearing description on MobilityData's copy of the rule, so
    the site was describing the external rule better than its own guide.
    """
    if code in FIX_CODES_WITH_PAGES:
        return (
            f' · <a class="fix-guide" href="/fix/{esc(code)}/">'
            f"Read the fix guide for {esc(code)}</a>"
        ) + _common_findings_link(code)
    return _common_findings_link(code)


def _common_findings_link(code: str) -> str:
    """Point a finding at the common-findings guide when it ranks there."""
    if code not in COMMON_FINDINGS_LINKED:
        return ""
    return (
        f' · <a class="fix-guide" href="{COMMON_FINDINGS_PATH}">'
        f"{esc(code)} in the five most common validator findings</a>"
    )


_SAFE_FINDING_CODE = re.compile(r"^[A-Za-z0-9_-]+$")
_SAFE_AGENCY_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def _safe_finding_code(value: object) -> str:
    code = str(value or "")
    return code if _SAFE_FINDING_CODE.fullmatch(code) else ""


def _finding_card_attrs(fix: dict[str, Any]) -> str:
    code = _safe_finding_code(fix.get("code"))
    if not code:
        return ""
    return f' id="finding-{esc(code)}" data-finding-card="{esc(code)}"'


def _finding_url(
    path: str,
    code: str,
    *,
    agency_id: str | None = None,
    anchor: str = "finding-handoff",
) -> str:
    """Attach one validated finding to a route without accepting arbitrary URLs.

    The finding rides in the URL fragment (``#finding=<code>``), never the
    query string. A fragment is not a separate URL to a crawler, so every link
    to an agency page counts toward the clean canonical page. Query links
    (``?finding=``) made Google pick the query URL as canonical (ADR 0074).
    ``at`` names the element to scroll to when it is not the handoff itself.
    Old ``?finding=`` links still work: the page script reads both forms.
    """
    safe_code = _safe_finding_code(code)
    if not safe_code:
        return path
    params = {"finding": safe_code}
    if agency_id and _SAFE_AGENCY_ID.fullmatch(agency_id):
        params["agency"] = agency_id
    if anchor and anchor != "finding-handoff" and _SAFE_AGENCY_ID.fullmatch(anchor):
        params["at"] = anchor
    return f"{path}#{urlencode(params)}"


_FINDING_CONTEXT_SCRIPT = """<script>
(function () {
  "use strict";
  var safeCode = /^[A-Za-z0-9_-]+$/;
  var safeAgency = /^[A-Za-z0-9_-]+$/;
  // The finding rides in the fragment (#finding=<code>). Older links carry it
  // in the query string instead, and they still work (ADR 0074).
  function readParams() {
    var query = new URL(window.location.href).searchParams;
    var hash = new URLSearchParams((window.location.hash || "").replace(/^#/, ""));
    var fromHash = hash.get("finding") || "";
    return {
      fromHash: Boolean(fromHash),
      finding: fromHash || query.get("finding") || "",
      agency: hash.get("agency") || query.get("agency") || "",
      at: hash.get("at") || ""
    };
  }
  var params = readParams();
  var requested = params.finding;
  if (!safeCode.test(requested)) requested = "";

  function applySelection() {
    document.querySelectorAll("[data-finding-handoff]").forEach(function (handoff) {
      var panels = Array.from(handoff.querySelectorAll("[data-finding-panel]"));
      if (!panels.length) return;
      var selected = panels.some(function (panel) {
        return panel.getAttribute("data-finding-panel") === requested;
      }) ? requested : panels[0].getAttribute("data-finding-panel");
      panels.forEach(function (panel) {
        panel.hidden = panel.getAttribute("data-finding-panel") !== selected;
      });
      handoff.querySelectorAll("[data-finding-choice]").forEach(function (choice) {
        if (choice.getAttribute("data-finding-choice") === selected) {
          choice.setAttribute("aria-current", "true");
        } else {
          choice.removeAttribute("aria-current");
        }
      });
      document.querySelectorAll("[data-finding-card]").forEach(function (card) {
        card.classList.toggle(
          "finding-selected",
          card.getAttribute("data-finding-card") === selected
        );
      });
    });
  }

  function scrollToRequested() {
    if (!params.fromHash) return;
    var target = safeCode.test(params.at) ? params.at : "finding-handoff";
    var el = document.getElementById(target);
    if (el && el.scrollIntoView) el.scrollIntoView();
  }

  applySelection();
  if (document.readyState === "loading") {
    // Cards and the history section sit below this script: select and
    // scroll again once they exist.
    document.addEventListener("DOMContentLoaded", function () {
      applySelection();
      scrollToRequested();
    });
  } else {
    scrollToRequested();
  }
  window.addEventListener("hashchange", function () {
    var next = readParams();
    // A plain in-page anchor (#trend-h) keeps the current selection.
    if (!next.fromHash) return;
    params = next;
    requested = safeCode.test(params.finding) ? params.finding : "";
    applySelection();
    scrollToRequested();
  });

  document.querySelectorAll("[data-handoff-copy]").forEach(function (button) {
    button.addEventListener("click", function () {
      var panel = button.closest("[data-finding-panel]");
      var field = panel && panel.querySelector("textarea");
      var status = panel && panel.querySelector("[data-copy-status]");
      if (!field) return;
      var copied = navigator.clipboard && window.isSecureContext
        ? navigator.clipboard.writeText(field.value)
        : Promise.reject();
      copied.catch(function () {
        field.focus();
        field.select();
        document.execCommand("copy");
      }).then(function () {
        if (status) status.textContent = "Copied.";
      });
    });
  });

  document.querySelectorAll("[data-fix-context]").forEach(function (context) {
    var agency = params.agency;
    var code = context.getAttribute("data-fix-context") || "";
    if (!safeAgency.test(agency) || !safeCode.test(code)) return;
    context.hidden = false;
    var agencyLabel = context.querySelector("[data-context-agency]");
    if (agencyLabel) agencyLabel.textContent = agency;
    var base = "/agency/" + encodeURIComponent(agency) + "/";
    var finding = "#finding=" + encodeURIComponent(code);
    context.querySelectorAll("[data-context-target]").forEach(function (link) {
      var target = link.getAttribute("data-context-target");
      if (target === "scorecard") link.href = base + finding;
      if (target === "brief") link.href = base + "brief/" + finding;
      if (target === "board") link.href = base + "board/" + finding;
      if (target === "history") link.href = base + finding + "&at=trend-h";
    });
  });
}());
</script>"""


def _finding_handoff(
    artifact: dict[str, Any],
    agency_id: str,
    surface_path: str,
    *,
    cards_on_page: bool = False,
) -> str:
    """Render one operational handoff whose selection survives across surfaces.

    The artifact remains the source of every statement. The handoff does not
    claim who owns the change and does not create a ticket or workflow state.

    ``cards_on_page`` is set where the page already prints each finding as a
    card with ``id="finding-<code>"`` (the full scorecard). There the panel
    points at the card instead of printing the evidence and the requested
    change a second time; the copy-ready text keeps both, since it is what the
    copy button sends.
    """
    agency_name = str(artifact.get("agency", {}).get("name") or agency_id)
    # Each kept fix with its card number on the full scorecard ("Fix 01" is
    # the first entry of top_fixes, whether or not every entry has a code).
    card_numbers = [
        number
        for number, fix in enumerate(artifact.get("top_fixes", [])[:3], start=1)
        if _safe_finding_code(fix.get("code"))
    ]
    fixes = [
        fix for fix in artifact.get("top_fixes", [])[:3] if _safe_finding_code(fix.get("code"))
    ]
    if not fixes:
        return ""

    choices: list[str] = []
    panels: list[str] = []
    for index, fix in enumerate(fixes, start=1):
        code = _safe_finding_code(fix.get("code"))
        choice_href = _finding_url(surface_path, code)
        choices.append(
            f'<a href="{esc(choice_href)}" data-finding-choice="{esc(code)}">'
            f"<span>0{index}</span> {esc(code)}</a>"
        )
        evidence_url = _finding_url(
            f"{BASE_URL}/agency/{agency_id}/",
            code,
        )
        recheck = (
            "Publish the changed feed at the same URL. On the next complete, comparable "
            "scorecard run, confirm that this finding is no longer reported."
        )
        handoff_text = (
            f"Agency: {agency_name}\n"
            f"Finding: {code}\n"
            f"Feed evidence: {fix.get('what', '')}\n"
            f"Why it matters: {fix.get('why', '')}\n"
            f"Requested change: {fix.get('fix', '')}\n"
            f"Recheck: {recheck}\n"
            f"Evidence: {evidence_url}"
        )
        guide_link = (
            f'<a href="{esc(_finding_url(f"/fix/{code}/", code, agency_id=agency_id))}">'
            "Open fix guide</a>"
            if code in FIX_CODES_WITH_PAGES
            else ""
        )
        if cards_on_page:
            finding_rows = (
                f'<div><dt>Finding</dt><dd><a href="#finding-{esc(code)}">'
                f"Fix {card_numbers[index - 1]:02d} in Top things to fix</a>: "
                "its feed evidence and the requested change.</dd></div>"
            )
        else:
            finding_rows = (
                f"<div><dt>Feed evidence</dt><dd>{esc(fix.get('what', ''))}</dd></div>"
                f"<div><dt>Next action</dt><dd>{esc(fix.get('fix', ''))}</dd></div>"
            )
        surface_links = [
            guide_link,
            f'<a href="{esc(_finding_url(f"/agency/{agency_id}/brief/", code))}">Call brief</a>',
            f'<a href="{esc(_finding_url(f"/agency/{agency_id}/board/", code))}">Board view</a>',
            f'<a href="{esc(_finding_url(f"/agency/{agency_id}/", code, anchor="trend-h"))}">Feed history</a>',
        ]
        panels.append(
            f'<div class="handoff-panel" data-finding-panel="{esc(code)}"'
            f"{' hidden' if index > 1 else ''}>"
            '<dl class="handoff-grid">'
            f"{finding_rows}"
            f"<div><dt>Recheck</dt><dd>{esc(recheck)}</dd></div>"
            "</dl>"
            f'<nav class="handoff-links" aria-label="Finding {esc(code)} links">'
            f"{''.join(link for link in surface_links if link)}</nav>"
            '<details class="handoff-copy">'
            "<summary>Copy handoff text</summary>"
            f'<textarea readonly rows="8" aria-label="Handoff text for {esc(code)}">{esc(handoff_text)}</textarea>'
            '<div class="handoff-copy-actions"><button type="button" class="copy-btn" '
            "data-handoff-copy>Copy handoff</button>"
            '<span class="copy-status" data-copy-status aria-live="polite"></span></div>'
            "</details></div>"
        )

    return (
        '<section class="finding-handoff" id="finding-handoff" '
        'data-finding-handoff aria-labelledby="finding-handoff-h">'
        '<div class="handoff-head"><div>'
        '<p class="handoff-kicker">Finding handoff</p>'
        '<h2 id="finding-handoff-h">Move one finding to a recheck</h2></div>'
        "<p>Select one finding. Copy the request, make the change in the "
        "feed-producing tool, then compare the next complete run.</p></div>"
        '<nav class="finding-picker" aria-label="Select a prioritized finding">'
        f"{''.join(choices)}</nav>{''.join(panels)}</section>{_FINDING_CONTEXT_SCRIPT}"
    )


def _rule_ref_link(code: str) -> str:
    """Inline link to a finding's authoritative rule, for the 'Finding code'
    line on agency findings. Links the canonical gtfs-validator notice (or the
    relevant GTFS Best Practice / reference) so the Cal-ITP / state-DOT reader
    lands on the canonical rule used across validator reports. Empty when no
    honest mapping exists (some scorecard-only completeness checks)."""
    link = rule_link_for(code)
    if link is None:
        return ""
    where = "the validator rules" if link.is_validator else _NON_VALIDATOR_WHERE[link.kind]
    text = f"See {link.authority}"
    return f' · <a class="rule-ref" href="{esc(link.url)}">{esc(text)}</a><span class="visually-hidden"> (opens {esc(where)} on an external site)</span>'


def _fix_rule_reference(code: str) -> str:
    """The authoritative-rule reference block shown on a /fix/<code>/ page.

    Surfaces the canonical rule a finding maps to: a gtfs-validator notice, a
    GTFS Best Practice, or a GTFS Schedule reference section. Where the
    scorecard's code diverges from the validator notice, the canonical notice is
    named as an alias so the audience recognizes it."""
    link: RuleLink | None = RULE_LINKS.get(code)
    if link is None:
        return ""
    if link.is_validator:
        notice = link.canonical or code
        if link.canonical:
            lead = (
                f"This scorecard finding maps to the canonical MobilityData "
                f"GTFS Validator notice <code>{esc(notice)}</code>, so the finding "
                f"can be checked against the ecosystem's shared rule text."
            )
        else:
            lead = (
                f"<code>{esc(code)}</code> is a canonical MobilityData GTFS "
                f"Validator notice used in validator reports across the GTFS ecosystem."
            )
        link_text = f"Read the authoritative rule for {notice} in the GTFS Validator rules"
    elif link.kind == BEST_PRACTICE:
        if code in {"scorecard_feed_expired", "scorecard_feed_expiring_soon"}:
            lead = (
                "This scorecard finding combines feed_info and calendar service "
                "dates to estimate when riders lose trip-planning coverage. The "
                "GTFS Validator has related expiry notices, but no single validator "
                "rule uses this exact combined calculation, so the operational "
                "expectation comes from the community GTFS Best Practices."
            )
        else:
            lead = (
                "The GTFS Validator does not flag this, so the expectation comes "
                "from the community GTFS Best Practices."
            )
        link_text = "Read the relevant GTFS Best Practice"
    elif link.kind == REALTIME_REFERENCE:
        lead = (
            "This scorecard finding concerns GTFS-Realtime, while the MobilityData "
            "GTFS Validator validates GTFS Schedule. The linked GTFS-Realtime "
            "reference defines the message this scorecard checks."
        )
        link_text = "Read the relevant GTFS-Realtime reference section"
    else:  # reference
        lead = (
            "The linked GTFS Schedule reference defines the field or data this "
            "scorecard finding checks."
        )
        link_text = "Read the relevant GTFS Schedule reference section"
    return (
        '\n<h2 class="section-title">Authoritative rule</h2>'
        f"\n<p>{lead} "
        f'<a class="rule-ref" href="{esc(link.url)}">{esc(link_text)}</a>.'
        '<span class="visually-hidden"> (opens on an external site)</span></p>'
    )


def _cleared_findings(prev: dict[str, Any] | None, cur: dict[str, Any]) -> list[tuple[str, str]]:
    """Findings present in one comparable check but absent from the next.

    Returns ``(code, what)`` pairs, where ``what`` is the earlier check's
    description. Absence establishes later feed state, not who changed it or
    why.
    """
    if not prev or not same_producer_contract(prev, cur):
        return []
    current = _finding_codes(cur)
    return [
        (code, what)
        for code, what in _finding_codes(prev).items()
        if code not in current and absence_was_checked(code, prev, cur)
    ]


def _previous_indexed_artifact(
    agency_id: str,
    history: list[dict[str, Any]],
    dated_artifacts: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Return the exact prior indexed snapshot when it is locally hydrated.

    A bounded Pages checkout can contain old cutover artifacts plus the current
    record without containing the immediately preceding record. Treating the
    second-to-last local file as "previous" would then compare non-adjacent
    checks and could claim a finding cleared in the wrong interval.
    """
    if len(history) < 2:
        return None
    indexed_previous = history[-2]
    previous_date = str(indexed_previous.get("date") or "")
    if not previous_date:
        return None
    from .publish import _history_entry

    for artifact in reversed(dated_artifacts):
        try:
            if str(artifact.get("snapshot_date") or "") != previous_date:
                continue
            if str(artifact.get("agency", {}).get("id") or "") != agency_id:
                continue
            candidate_summary = _history_entry(artifact)
        except (AttributeError, KeyError, TypeError, ValueError):
            continue
        if any(candidate_summary.get(field) != value for field, value in indexed_previous.items()):
            continue
        return artifact
    return None


def _history_section(
    history: list[dict[str, Any]] | None,
    artifacts: list[dict[str, Any]] | None = None,
) -> str:
    """A plain-language timeline of what changed across this feed's history, the
    text companion to the trend chart (and the screen-reader-friendly version of
    it). Leads with a short deterministic "grade story" paragraph — a few dated
    sentences tracing how the current grade came to be, composed from the dated
    artifacts (``artifacts``, oldest first) so cleared findings are named too.
    Empty when the feed has been steady."""
    comparable_history = _current_rubric_history(history or [])
    events = history_events(comparable_history)
    if not events:
        return ""
    comparable_artifacts = current_producer_contract_suffix(artifacts or [])
    story = grade_story(comparable_history, comparable_artifacts)
    story_html = f'<p class="grade-story">{" ".join(esc(s) for s in story)}</p>' if story else ""
    items = "".join(
        f'<li class="event"><span class="event-date">{esc(e.date)}</span> {esc(e.detail)}</li>'
        for e in events[:12]
    )
    return (
        '<section aria-labelledby="history-h"><h2 class="section-title" id="history-h">'
        "What changed over time</h2>"
        f"{story_html}"
        '<p class="page-lede">A plain-language history of this feed, newest first.</p>'
        f'<ul class="events">{items}</ul></section>'
    )


def _spark_svg(
    points: list[tuple[str, Any]],
    *,
    aria_label: str,
    w: int = 320,
    h: int = 64,
    pad: float = 8,
    y_min: float = 0.0,
    y_max: float = 100.0,
    css_class: str = "trend-spark",
    dot_r: float = 2.5,
    last_dot_r: float = 4,
    stroke_width: float = 2,
) -> str:
    """One SVG sparkline in the site's three-part accessible pattern, shared by
    the per-agency trend, the national-average chart, and the per-row minis.

    ``points`` is (label, value) pairs oldest first (at least two): the value
    positions the point, clamped to ``y_min``..``y_max`` (pass the data's own
    min/max for an autoscaled line), and its raw text rides in the dot's
    ``<title>`` so hover and long-press get a native readout. Every dot carries
    that tooltip, the last one emphasized. The chart stays ``role="img"`` with
    the full series appended to ``aria_label``, so the numbers are never
    image-only; callers pair it with a text table for the operable equivalent.
    """
    n = len(points)
    span = max(y_max - y_min, 1.0)

    def px(i: int) -> float:
        return pad + (i * (w - 2 * pad) / (n - 1))

    def py(value: Any) -> float:
        v = max(y_min, min(y_max, float(value)))
        return h - pad - ((v - y_min) / span) * (h - 2 * pad)

    pts = " ".join(f"{px(i):.1f},{py(v):.1f}" for i, (_, v) in enumerate(points))
    series = "; ".join(f"{label} {v}" for label, v in points)
    dots = "".join(
        f'<circle class="trend-dot" cx="{px(i):.1f}" cy="{py(v):.1f}" '
        f'r="{last_dot_r if i == n - 1 else dot_r:g}" fill="currentColor">'
        f"<title>{esc(str(label))}: {esc(str(v))}</title></circle>"
        for i, (label, v) in enumerate(points)
    )
    return (
        f'<svg class="{css_class}" viewBox="0 0 {w} {h}" preserveAspectRatio="none" role="img" '
        f'aria-label="{esc(aria_label)}: {esc(series)}">'
        f'<polyline points="{pts}" fill="none" stroke="currentColor" stroke-width="{stroke_width:g}" '
        'stroke-linejoin="round" stroke-linecap="round"/>'
        f"{dots}</svg>"
    )


def _spark_mini(history: list[dict[str, Any]] | None, name: str) -> str:
    """A compact per-row score sparkline for the leaderboard-style tables, in
    the same accessible pattern as the big trend chart (dots with native
    tooltips, the series in the aria-label). Autoscaled to its own score range,
    like the national chart, so a few-point move is visible in a table cell (a
    half-point margin keeps a flat series centered). Rows with fewer than two
    checks render an em dash instead of an empty chart."""
    comparable = _current_rubric_history(history or [])
    points = [
        (str(p.get("date", "")), p["score"])
        for p in comparable
        if isinstance(p.get("score"), (int, float))
    ][-12:]
    if len(points) < 2:
        return '<span class="spark-none">&mdash;</span>'
    scores = [float(v) for _, v in points]
    return _spark_svg(
        points,
        aria_label=f"Score trend for {name}",
        w=80,
        h=20,
        pad=3,
        y_min=min(scores) - 0.5,
        y_max=max(scores) + 0.5,
        css_class="trend-spark spark-mini",
        dot_r=1.5,
        last_dot_r=1.5,
        stroke_width=1.5,
    )


def _current_rubric_history(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The contiguous history suffix produced by one complete contract.

    Rubric, scoring profile, validator, and measured categories must all match.
    Missing provenance restarts the trend at the latest point.
    """
    return current_producer_contract_suffix(history)


def _rescored_trend(
    art: Path,
    index: dict[str, Any],
    comparable_ids: set[str],
    native_points: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """The corpus trend with earlier-rubric records rescored under the current one.

    Reads ``rescored-history.json`` (rescore_history.py) beside the index. Each
    comparable feed's index history has its earlier-rubric rows replaced, date
    for date, by rescored rows, and then goes through the same contract suffix
    and coverage rule as the native series. A record that could not be
    rescored keeps its old row, which still ends the feed's suffix, so no value
    is carried across it. None when there is no usable file.
    """
    from .national_trend import as_of_points, trend_summary
    from .rescore_history import (
        RESCORED_HISTORY_FILENAME,
        rescored_history_rows,
        splice_rescored,
    )

    path = art / RESCORED_HISTORY_FILENAME
    if not path.exists():
        return None
    try:
        document = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        log.warning("ignoring unreadable %s: %s", path, exc)
        return None
    if not isinstance(document, dict):
        return None
    rows = rescored_history_rows(document)
    if not rows:
        return None
    spliced = {
        "agencies": {
            agency_id: {
                **entry,
                "history": _current_rubric_history(
                    splice_rescored(entry.get("history", []), rows.get(agency_id, {}))
                ),
            }
            for agency_id, entry in index.get("agencies", {}).items()
            if agency_id in comparable_ids
        }
    }
    # The coverage rule alone still lets the cohort grow by up to a fifth
    # inside the window, and a feed entering moves the average without any
    # feed changing. Over the long rescored window that is most of the visible
    # movement, so the published series is a fixed panel: the feeds that have
    # a comparable score on the window's first date, and only those, on every
    # date. A feed whose suffix starts later is left out, not carried back.
    window = as_of_points(spliced)
    panel_ids: set[str] = set()
    if window:
        start = str(window[0]["date"])
        panel_ids = {
            agency_id
            for agency_id, entry in spliced["agencies"].items()
            if entry["history"] and str(entry["history"][0].get("date") or "") <= start
        }
    points = (
        [
            point
            for point in as_of_points(
                {
                    "agencies": {
                        agency_id: entry
                        for agency_id, entry in spliced["agencies"].items()
                        if agency_id in panel_ids
                    }
                },
                min_coverage=0.0,
            )
            if point["date"] >= window[0]["date"]
        ]
        if window
        else []
    )
    reproduction = document.get("reproduction") or {}
    checked = reproduction.get("native_records_checked")
    exact = reproduction.get("native_records_exact")
    reproduces = bool(
        isinstance(checked, int)
        and not isinstance(checked, bool)
        and checked > 0
        and exact == checked
    )
    return {
        "rubric_version": document.get("rubric_version"),
        "scoring_profile_id": document.get("scoring_profile_id"),
        "method": document.get("method"),
        "coverage": document.get("coverage"),
        "reproduction": reproduction,
        "reproduces_native_exactly": reproduces,
        "native_points_since": native_points[0]["date"] if native_points else None,
        "panel_feed_count": len(panel_ids),
        "points": points,
        "summary": trend_summary(points),
    }


_SHA256_HEX = re.compile(r"[0-9a-f]{64}")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def feed_change_date(history: list[dict[str, Any]] | None) -> str | None:
    """The date the agency's current feed file was first observed, or None.

    Walks the index history (oldest first) back from the newest record while the
    published zip's sha256 stays the same. The answer is the first date of that
    run, and only when the record before it carries a *different* known sha256:
    that is an observed change. After a gap in checks, the publisher may have
    changed the file earlier; this is the first check that saw it, which is also
    when this page's content changed. If the run reaches the start of the
    history, or the record before it has no readable sha256 or date, the change
    is not observed and the answer is None. It is never simply the run date.
    """
    rows = [
        row
        for row in (history or [])
        if isinstance(row, dict)
        and isinstance(row.get("date"), str)
        and _ISO_DATE.fullmatch(row["date"])
    ]
    rows.sort(key=lambda row: row["date"])
    if not rows:
        return None

    def sha(row: dict[str, Any]) -> str | None:
        value = row.get("feed_sha256")
        return value if isinstance(value, str) and _SHA256_HEX.fullmatch(value) else None

    current = sha(rows[-1])
    if current is None:
        return None
    index = len(rows) - 1
    while index > 0 and sha(rows[index - 1]) == current:
        index -= 1
    if index == 0:
        return None
    previous = sha(rows[index - 1])
    if previous is None:
        return None
    return str(rows[index]["date"])


# The date the scorecard template last changed what every agency page says,
# deployed. Bump it in the change that does that, and only then: a sitemap
# lastmod Google cannot verify against the page teaches it to ignore every
# lastmod (docs/decisions/0067-agency-lastmod-and-moved-companion-pages.md).
# 2026-10-06: "About this feed", the feed history table and the de-duplicated
# finding handoff reached every scorecard (#501, #502).
# 2026-11-21: the answer block at the top of every scorecard (ADR 0085).
AGENCY_TEMPLATE_REVISED = "2026-11-21"


def agency_page_lastmod(history: list[dict[str, Any]] | None) -> str:
    """The sitemap ``<lastmod>`` for an agency page: the later of the day its
    feed file last changed (``feed_change_date``) and the day the template last
    changed every agency page. Both are days the page's content changed; the
    daily check date, which moves whether or not anything did, is neither."""
    dates = [
        row["date"]
        for row in (history or [])
        if isinstance(row, dict)
        and isinstance(row.get("date"), str)
        and _ISO_DATE.fullmatch(row["date"])
    ]
    # A scorecard first published after the revision was never on the old
    # template; its first check is when its content began.
    candidates = [AGENCY_TEMPLATE_REVISED, min(dates, default=AGENCY_TEMPLATE_REVISED)]
    changed = feed_change_date(history)
    if changed is not None:
        candidates.append(changed)
    return max(candidates)


def data_date(value: Any) -> str:
    """A real ISO calendar date from recorded data, or "" for anything else.

    The sitemap ``<lastmod>`` of a clearance log, a directory page and an NTD
    page is the newest such date the page itself reports (a clearance, a
    check). It is never the build clock, so two renders of one artifact set
    agree, and a page with no usable date carries no ``<lastmod>`` rather than
    a guessed one."""
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value):
        return ""
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return ""
    return value


def newest_data_date(values: Iterable[Any]) -> str | None:
    """The latest valid ISO date among ``values``, or None when there is none."""
    dates = [d for d in (data_date(v) for v in values) if d]
    return max(dates) if dates else None


def fixlog_lastmod(receipts: list[dict[str, str]]) -> str | None:
    """The sitemap ``<lastmod>`` for a clearance log: the newest ``cleared`` date
    it lists. A new receipt is the only thing that changes the page."""
    return newest_data_date(r.get("cleared") for r in receipts)


def _agency_feed_events(artifact: dict[str, Any], history: list[dict[str, Any]]) -> list[Any]:
    """Grade/score/expiry events plus, when the latest run's export changed
    structurally (EXP-18), a synthetic ``export_change`` event naming what
    moved. Feeds the per-agency Atom feed (``agency_change_feed``) so a
    subscriber hears about a structural export change the same way they hear
    about a grade drop, not just from the agency page."""
    events: list[Any] = list(history_events(_current_rubric_history(history)))
    export = artifact.get("export_diff")
    changes = (export or {}).get("changes") or []
    if changes:
        events.insert(
            0,
            Event(
                date=str(artifact.get("snapshot_date") or ""),
                kind="export_change",
                detail=" ".join(str(c) for c in changes),
            ),
        )
    return events


def _service_bar_chart(
    rows: list[tuple[str, float, str]],
    *,
    title: str,
    note: str,
    css_class: str = "",
) -> str:
    """Direct-labeled horizontal percentage bars for ranked comparisons.

    The list is the chart and its text equivalent: every label, exact percentage,
    and supporting count stays visible in semantic HTML. The track is decorative
    and starts with a stop marker, borrowing the visual language of a transit
    route without asking color to carry meaning. Values are clamped to the
    zero-based 0–100 scale used by every caller.
    """
    if not rows:
        return ""
    items = []
    for label, raw_value, detail in rows:
        value = max(0.0, min(100.0, float(raw_value)))
        shown = f"{value:g}%"
        items.append(
            f'<li class="service-bar" style="--value:{value:g}">'
            '<div class="service-bar-head">'
            f'<span class="service-bar-label">{esc(label)}</span>'
            f'<span class="service-bar-value">{shown}'
            f'<span class="service-bar-detail">{esc(detail)}</span></span></div>'
            '<div class="service-track" aria-hidden="true">'
            '<span class="service-fill"></span><span class="service-stop"></span></div></li>'
        )
    extra = f" {css_class}" if css_class else ""
    return (
        f'<figure class="service-chart{extra}"><figcaption>'
        f'<span class="service-chart-title">{esc(title)}</span>'
        f'<span class="service-chart-note">{esc(note)}</span></figcaption>'
        f'<ol class="service-bars">{"".join(items)}</ol>'
        '<div class="service-scale" aria-hidden="true"><span>0%</span><span>100%</span></div>'
        "</figure>"
    )


def _bucket_chart(
    rows: list[tuple[str, int]],
    *,
    title: str,
    note: str,
    css_class: str = "",
    accessible_unit: str | None = None,
) -> str:
    """Ordered count buckets as zero-based columns with visible exact values.

    This is for distributions whose order matters (age ranges), not ranked
    categories. Equal-width buckets are deliberately presented as named bands,
    not as a continuous time axis, because their underlying ranges differ.
    """
    if not rows:
        return ""
    maximum = max((count for _, count in rows), default=0)
    items = []
    for label, count in rows:
        height = round((count / maximum) * 100, 1) if maximum else 0
        aria_label = ""
        aria_hidden = ""
        if accessible_unit:
            unit = accessible_unit if count == 1 else f"{accessible_unit}s"
            aria_label = f' aria-label="{esc(f"{count} {unit}, {label}")}"'
            aria_hidden = ' aria-hidden="true"'
        items.append(
            f'<li class="bucket-bar" style="--height:{height:g}"{aria_label}>'
            f'<span class="bucket-value"{aria_hidden}>{count}</span>'
            '<span class="bucket-column" aria-hidden="true"><span></span></span>'
            f'<span class="bucket-label"{aria_hidden}>{esc(label)}</span></li>'
        )
    extra = f" {css_class}" if css_class else ""
    return (
        f'<figure class="bucket-chart{extra}" style="--bins:{len(rows)}"><figcaption>'
        f'<span class="service-chart-title">{esc(title)}</span>'
        f'<span class="service-chart-note">{esc(note)}</span></figcaption>'
        f'<ol class="bucket-bars">{"".join(items)}</ol></figure>'
    )


def _movement_balance(changes: list[dict[str, Any]]) -> str:
    """Part-to-whole summary of agencies with a material latest change.

    The band covers only the significant changes returned by ``compute_changes``;
    the note says so explicitly to avoid implying that quiet agencies were
    measured as unchanged in this view.
    """
    improved = sum(not bool(c.get("regressed")) for c in changes)
    declined = sum(bool(c.get("regressed")) for c in changes)
    total = improved + declined
    if not total:
        return '<p class="page-lede">No material score or grade changes were detected.</p>'
    return (
        '<figure class="movement-chart"><figcaption>'
        '<span class="service-chart-title">Direction of material changes</span>'
        '<span class="service-chart-note">Feed scorecards shown in the change lists below.</span>'
        "</figcaption>"
        '<ul class="movement-counts">'
        f'<li class="movement-up"><strong>{improved}</strong> improved</li>'
        f'<li class="movement-down"><strong>{declined}</strong> slipped</li></ul>'
        '<div class="movement-band" aria-hidden="true">'
        f'<span class="movement-up" style="--share:{improved}"></span>'
        f'<span class="movement-down" style="--share:{declined}"></span></div>'
        '<p class="movement-note">This summarizes significant movers, not every quiet feed.</p>'
        "</figure>"
    )


_HISTORY_SHA = re.compile(r"[0-9a-f]{64}")
_HISTORY_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
#: Periods shown in the feed history table, newest first.
FEED_HISTORY_MAX_PERIODS = 12


def _service_through(row: dict[str, Any]) -> str:
    """The service end date the published file carried at that check, or ''."""
    days = row.get("days_until_expiry")
    if isinstance(days, bool) or not isinstance(days, int):
        return ""
    try:
        return (dt.date.fromisoformat(str(row["date"])) + dt.timedelta(days=days)).isoformat()
    except (ValueError, OverflowError):
        return ""


def _feed_history_section(history: list[dict[str, Any]]) -> str:
    """Every recorded check of this feed, grouped by published file and rubric.

    The trend above ("Over time") uses only checks under the current producer
    contract, so a feed scored under earlier rubrics shows a short trend even
    when we have months of records. This table shows the rest without mixing
    it in: each period names its file, its service end date and, for checks
    under an earlier rubric, the grade of the time labeled with its rubric and
    marked as not comparable. Checks under the current contract show no score
    here; they are the trend above. Anything not recorded says so. Empty when
    there is nothing beyond the trend to show.
    """
    rows = sorted(
        (
            row
            for row in history
            if isinstance(row, dict)
            and isinstance(row.get("date"), str)
            and _HISTORY_DATE.fullmatch(row["date"])
        ),
        key=lambda row: row["date"],
    )
    if not rows:
        return ""
    current_from = len(rows) - len(current_producer_contract_suffix(rows))

    def sha(row: dict[str, Any]) -> str:
        value = row.get("feed_sha256")
        return value if isinstance(value, str) and _HISTORY_SHA.fullmatch(value) else ""

    periods: list[list[tuple[int, dict[str, Any]]]] = []
    for position, row in enumerate(rows):
        key = (sha(row), str(row.get("rubric_version") or ""), position >= current_from)
        if periods:
            last_position, last_row = periods[-1][-1]
            last_key = (
                sha(last_row),
                str(last_row.get("rubric_version") or ""),
                last_position >= current_from,
            )
            # Consecutive checks of one file under one contract are one period.
            # Checks with no recorded file merge the same way: an unknown file
            # is not evidence of a new one.
            if key == last_key:
                periods[-1].append((position, row))
                continue
        periods.append([(position, row)])

    if current_from == 0 and len(periods) < 2:
        return ""

    shown = periods[-FEED_HISTORY_MAX_PERIODS:][::-1]
    body_rows = []
    for period in shown:
        first_position, first = period[0]
        _, last = period[-1]
        count = len(period)
        checks = (
            f"{esc(first['date'])}"
            if count == 1
            else f"{esc(first['date'])} to {esc(last['date'])} ({count} checks)"
        )
        file_sha = sha(first)
        file_cell = (
            f'<code title="sha256 {esc(file_sha)}">{esc(file_sha[:12])}</code>'
            if file_sha
            else "not recorded"
        )
        through = _service_through(first)
        through_cell = esc(through) if through else "not recorded"
        if first_position >= current_from:
            score_cell = "Current rubric: see the trend above"
        else:
            rubric = str(last.get("rubric_version") or "")
            grade = last.get("grade")
            score = last.get("score")
            rubric_label = f"rubric {esc(rubric)}" if rubric else "an unrecorded rubric"
            if (
                isinstance(grade, str)
                and grade in {"A", "B", "C", "D", "F"}
                and isinstance(score, (int, float))
                and not isinstance(score, bool)
            ):
                score_cell = (
                    f"{esc(grade)}, {score:g} under {rubric_label}, an earlier scoring "
                    "contract; not comparable with today&rsquo;s grade"
                )
            else:
                score_cell = f"Not graded under {rubric_label}, an earlier scoring contract"
        body_rows.append(
            f"<tr><td>{checks}</td><td>{file_cell}</td><td>{through_cell}</td>"
            f"<td>{score_cell}</td></tr>"
        )
    more = (
        f'<p class="fineprint">Showing the {len(shown)} most recent of {len(periods)} periods.</p>'
        if len(periods) > len(shown)
        else ""
    )
    return (
        '<section aria-labelledby="feed-history-h">'
        '<h2 class="section-title" id="feed-history-h">Feed history</h2>'
        '<p class="page-lede">Every check on record for this feed, grouped by the published '
        "file, newest first. A new file means the published zip changed. Grades from "
        "earlier rubric versions are shown with their rubric and are not comparable with "
        "today&rsquo;s grade or the trend above.</p>"
        # The wrapper scrolls sideways on a narrow screen and holds nothing
        # focusable, so it is a named, focusable region: without that the
        # columns past the edge cannot be reached from the keyboard in Safari.
        '<div class="table-wrap" tabindex="0" role="region" '
        'aria-labelledby="feed-history-caption"><table class="route-table">'
        '<caption class="visually-hidden" id="feed-history-caption">'
        "Feed history by published file</caption>"
        '<thead><tr><th scope="col">Checked</th><th scope="col">Published file</th>'
        '<th scope="col">Service dates through</th><th scope="col">Grade at the time</th>'
        f"</tr></thead><tbody>{''.join(body_rows)}</tbody></table></div>{more}</section>"
    )


def _trend_section(history: list[dict[str, Any]]) -> str:
    """An 'Over time' block: an overall-score line plus per-category change since
    the previous check. Mirrors the interactive app so static and SPA agree. The
    finding-level change (what cleared or newly appeared) lives in the feed-diff
    section below, so it is not repeated here."""
    comparable = _current_rubric_history(history)
    if len(comparable) < 2:
        lead = (
            "The producer or measurement contract changed since the prior check, so the trend "
            "restarts here. No improvement or regression is claimed across that boundary."
            if len(history) >= 2
            else 'This is the first scorecard for this agency. A trend and a "what changed" '
            "summary appear here once it has been checked more than once."
        )
        return (
            '<section aria-labelledby="trend-h"><h2 class="section-title" id="trend-h">Over time</h2>'
            f'<p class="page-lede">{lead}</p></section>'
        )
    history = comparable
    cur, prev = history[-1], history[-2]
    delta = round(cur["score"] - prev["score"], 1)
    direction = f"up {delta}" if delta > 0 else f"down {abs(delta)}" if delta < 0 else "unchanged"

    n = len(history)
    # The shared sparkline: a dot at every check with a native hover tooltip
    # (its date and score), the full series in the aria-label, and every number
    # repeated in the data table below.
    spark = _spark_svg(
        [(str(p["date"]), p["score"]) for p in history],
        aria_label=f"Overall score across {n} checks",
    )

    rows = []
    for key in CATEGORY_ORDER:
        a = (prev.get("categories") or {}).get(key)
        b = (cur.get("categories") or {}).get(key)
        if a is None or b is None:
            continue
        d = round(b - a, 1)
        text = f"up {d}" if d > 0 else f"down {abs(d)}" if d < 0 else "no change"
        sym = "&#9650;" if d > 0 else "&#9660;" if d < 0 else "&mdash;"
        cls = "delta-up" if d > 0 else "delta-down" if d < 0 else "delta-flat"
        rows.append(
            f'<li class="delta-row"><span class="delta-cat">{esc(CATEGORY_LABELS[key])}</span>'
            f'<span class="delta {cls}"><span aria-hidden="true">{sym}</span> {text}</span></li>'
        )
    deltas = f'<ul class="delta-list">{"".join(rows)}</ul>' if rows else ""

    # The "Show the numbers" table is the operable, screen-reader equivalent of
    # the sparkline: every check's date, score, and change from the check before,
    # with the change carried in words and an arrow, never color alone.
    trows = []
    for i, p in enumerate(history):
        if i == 0:
            change = '<span class="delta delta-flat"><span aria-hidden="true">&mdash;</span> first check</span>'
        else:
            d = round(p["score"] - history[i - 1]["score"], 1)
            t = f"up {d}" if d > 0 else f"down {abs(d)}" if d < 0 else "no change"
            sym = "&#9650;" if d > 0 else "&#9660;" if d < 0 else "&mdash;"
            cls = "delta-up" if d > 0 else "delta-down" if d < 0 else "delta-flat"
            change = f'<span class="delta {cls}"><span aria-hidden="true">{sym}</span> {t}</span>'
        trows.append(
            f'<tr><th scope="row">{esc(str(p["date"]))}</th>'
            f"<td>{esc(str(p['score']))}</td><td>{change}</td></tr>"
        )
    data_table = (
        '<details class="trend-data"><summary>Show the numbers</summary>'
        '<table class="trend-table"><caption class="visually-hidden">Overall score by '
        "check, with the change from the previous check</caption>"
        '<thead><tr><th scope="col">Check</th><th scope="col">Score</th>'
        '<th scope="col">Change</th></tr></thead>'
        f"<tbody>{''.join(trows)}</tbody></table></details>"
    )

    return (
        '<section aria-labelledby="trend-h"><h2 class="section-title" id="trend-h">Over time</h2>'
        f'<p class="page-lede">Overall score across the last {n} checks &mdash; {direction} '
        f"since {esc(prev['date'])}.</p>"
        f'<div class="trend-chart">{spark}</div>'
        f"{data_table}"
        '<h3 class="trend-sub">What changed since your last check</h3>'
        f"{deltas}</section>"
    )


def _feeddiff_summary_line(diff: FeedDiff) -> str:
    """One plain-language sentence on the overall move since the last snapshot."""
    if diff.grade_moved:
        verb = "dropped" if diff.grade_dropped else "improved"
        return (
            f"Grade {verb} from {esc(diff.prev_grade)} to {esc(diff.curr_grade)} since "
            f"{esc(diff.prev_date)}."
        )
    d = round(diff.score_delta, 1)
    if d > 0:
        return f"Overall score rose {d} points since {esc(diff.prev_date)}."
    if d < 0:
        return f"Overall score fell {abs(d)} points since {esc(diff.prev_date)}."
    return f"Overall grade and score held steady since {esc(diff.prev_date)}."


def _feeddiff_feedstate_line(diff: FeedDiff) -> str:
    """Whether the published zip itself changed, in plain language."""
    if not diff.feed_bytes_changed:
        return f"Same feed file as {esc(diff.prev_date)}; the published zip did not change."
    size = ""
    if diff.size_delta:
        kb = round(diff.size_delta / 1024)
        if kb:
            size = f" ({'+' if kb > 0 else ''}{kb} KB)"
    return f"The feed file was re-published since {esc(diff.prev_date)}{size}."


def _feeddiff_finding_cards(changes: list[Any]) -> str:
    """New findings rendered as the same finding cards used elsewhere, so a
    regression reads exactly like the check it represents."""
    items = []
    for c in changes:
        count = c.curr_count or 0
        noun = "instance" if count == 1 else "instances"
        items.append(
            f'<li class="finding"><div class="finding-head">'
            f"{_finding_severity_badge(c.severity)}"
            f'<span class="count">{count} {noun}</span></div>'
            f'<p class="what">{esc(c.what)}</p>'
            f'<p class="code">Finding code: {esc(c.code)}{_fix_guide_link(str(c.code))}{_rule_ref_link(str(c.code))}</p></li>'
        )
    return "".join(items)


def _feeddiff_changed_rows(changes: list[Any]) -> str:
    """Findings whose instance count moved, with direction stated in words."""
    rows = []
    for c in changes:
        before, after = c.prev_count or 0, c.curr_count or 0
        worse = after > before
        word = "up" if worse else "down"
        sym = "&#9650;" if worse else "&#9660;"
        # More instances of a problem is a decline; fewer is progress.
        cls = "delta-down" if worse else "delta-up"
        rows.append(
            f'<li class="cleared-row"><span class="delta {cls}">'
            f'<span aria-hidden="true">{sym}</span> {word}</span> {esc(c.what)} '
            f'({before} &rarr; {after}) <span class="code">({esc(c.code)})</span></li>'
        )
    return "".join(rows)


def _feeddiff_resolved_rows(changes: list[Any]) -> str:
    """Findings the later comparable snapshot no longer reports."""
    return "".join(
        f'<li class="cleared-row"><span class="cleared-mark" aria-hidden="true">&#10003;</span> '
        f'{esc(c.what)} <span class="code">({esc(c.code)})</span></li>'
        for c in changes
    )


def _feeddiff_section(
    prev_artifact: dict[str, Any] | None, cur_artifact: dict[str, Any], agency_id: str
) -> str:
    """A snapshot-to-snapshot diff of this feed: what newly appeared, what cleared,
    and what changed in count, plus whether the feed file itself was re-published.

    The trend section above shows the score's shape; this shows the substance of
    the change a manager can act on. Rendered as accessible lists with the severity
    and direction stated in words, never by color alone. Empty before there is a
    previous snapshot to compare against (the trend section covers the first
    check)."""
    if prev_artifact is None:
        return ""
    if not same_producer_contract(prev_artifact, cur_artifact):
        return (
            '<section aria-labelledby="feeddiff-h"><h2 class="section-title" '
            'id="feeddiff-h">What changed in this feed</h2>'
            '<p class="page-lede">The scoring or measurement contract changed since the '
            "previous snapshot, so finding and score changes restart here. No issue is "
            "described as new, resolved, improved, or regressed across this boundary.</p>"
            "</section>"
        )
    diff = diff_artifacts(prev_artifact, cur_artifact)
    feed_url = f"/agency/{esc(agency_id)}/feed.xml"
    subscribe = (
        '<p class="fineprint"><a href="' + feed_url + '">Subscribe to this feed’s '
        "changes (Atom)</a> to hear about grade drops and export changes in a "
        "reader, with no sign-up.</p>"
    )
    if not diff.has_changes:
        return (
            '<section aria-labelledby="feeddiff-h"><h2 class="section-title" id="feeddiff-h">'
            "What changed in this feed</h2>"
            f'<p class="page-lede">Nothing changed since {esc(diff.prev_date)}: the same feed '
            "file, the same grade, and the same findings.</p>"
            f"{subscribe}</section>"
        )

    blocks = []
    # The export diff (EXP-18): what changed in the feed file itself, from the
    # structure fingerprint the pipeline remembers between runs. Shown first
    # because a content change is usually the cause of the finding changes
    # below it. Descriptive only; change is normal and carries no judgment.
    export = cur_artifact.get("export_diff")
    if export and export.get("changes"):
        items = "".join(f"<li>{esc(change)}</li>" for change in export["changes"])
        blocks.append(
            '<h3 class="trend-sub">What changed inside the export</h3>'
            f'<ul class="cleared-list">{items}</ul>'
            '<p class="fineprint">Read from the feed file itself, compared with the '
            "previous export. A service change is normal; this is a heads-up so "
            "nothing disappears silently.</p>"
        )
    if diff.new:
        noun = "finding" if len(diff.new) == 1 else "findings"
        blocks.append(
            f'<h3 class="trend-sub">New since {esc(diff.prev_date)} ({len(diff.new)} {noun})</h3>'
            f'<ul class="findings">{_feeddiff_finding_cards(diff.new)}</ul>'
        )
    if diff.changed:
        blocks.append(
            '<h3 class="trend-sub">Changed counts</h3>'
            f'<ul class="cleared-list">{_feeddiff_changed_rows(diff.changed)}</ul>'
        )
    if diff.resolved:
        noun = "finding" if len(diff.resolved) == 1 else "findings"
        blocks.append(
            f'<h3 class="trend-sub">No longer reported since {esc(diff.prev_date)} '
            f"({len(diff.resolved)} {noun})</h3>"
            f'<ul class="cleared-list">{_feeddiff_resolved_rows(diff.resolved)}</ul>'
            '<p class="fineprint">This records the later feed state. It does not '
            "establish who made a change or why.</p>"
        )
    if diff.not_checked:
        noun = "finding" if len(diff.not_checked) == 1 else "findings"
        items = "".join(f"<li>{esc(c.what)}</li>" for c in diff.not_checked)
        blocks.append(
            f'<h3 class="trend-sub">Not checked this time ({len(diff.not_checked)} {noun})</h3>'
            f'<ul class="cleared-list">{items}</ul>'
            '<p class="fineprint">A new problem stopped part of the feed from being read, '
            "so these could not be checked. They may still be there. Fix the new problem "
            "first, and the next check will look again.</p>"
        )

    return (
        '<section aria-labelledby="feeddiff-h"><h2 class="section-title" id="feeddiff-h">'
        "What changed in this feed</h2>"
        f'<p class="page-lede">{_feeddiff_summary_line(diff)}</p>'
        f'<p class="diff-feedstate">{_feeddiff_feedstate_line(diff)}</p>'
        f"{''.join(blocks)}{subscribe}</section>"
    )


def _not_rechecked_note(finding: Mapping[str, Any]) -> str:
    """The line under a finding carried from an earlier check (rubric 1.6).

    Without it a carried finding reads as found today, at today's size.
    """
    carried = finding.get("not_rechecked")
    if not isinstance(carried, Mapping):
        return ""
    last = str(carried.get("last_reported") or "")
    when = f" since {esc(last)}" if last else ""
    return (
        f'<p class="fineprint">Not checked again{when}. A file the validator needs '
        "could not be read this time, so this still counts against the grade at "
        "the size last reported.</p>"
    )


@contextlib.contextmanager
def _rendering_feed(agency_id: str) -> Iterator[None]:
    """Name the feed in any failure raised while its pages are rendered.

    #308. A TypeError in `_accessibility_score` took down four pipeline runs
    over roughly 20 hours. Every traceback named the function, the line and the
    type, and none named which feed's artifact was being rendered. `render_site`
    logs nothing per agency, so the surrounding log was a list of rollup paths
    and then the traceback, and the diagnosis had to be reasoned backwards from
    `completeness.py` instead of read off a slug.

    The exception is re-raised, never swallowed. A feed that cannot be rendered
    is a real failure and still fails the run; the only thing added is which
    feed. Whether one bad artifact should abort the whole site render is a
    separate product call and is deliberately not made here.
    """
    try:
        yield
    except Exception as exc:
        raise RuntimeError(f"rendering agency {agency_id!r}") from exc


def _grade_band(score: float) -> str:
    """Map a 0-100 score to a grade-band token (a/b/c/d/f) for bar color: the
    rubric's own letter (score.GRADE_BANDS), lowercased.

    Rounds through ``published_score`` first. Callers pass an already-published
    score, so this changes no output; it keeps every letter in the package on
    the one path, which is what ``test_published_grade_path.py`` asserts."""
    return letter_grade(published_score(score)).lower()


def _accessibility_score(comp_cat: dict[str, Any]) -> float | None:
    """The accessibility sub-score (0-100) for a completeness category (ADR 0006).

    Prefers the structured ``accessibility`` block when the artifact carries it,
    and otherwise derives the same number from the wheelchair components that
    already-published artifacts contain, so the sub-score appears without a
    re-score. Returns None when the category is not measured, and when neither
    wheelchair component was measurable.
    """
    if comp_cat.get("status") != "measured":
        return None
    details = comp_cat.get("details", {})
    acc = details.get("accessibility")
    if isinstance(acc, dict) and isinstance(acc.get("score"), (int, float)):
        return float(acc["score"])
    comp = details.get("components", {})
    # A component is null when the feed gave the pipeline nothing to measure
    # (no stops, or no trips) rather than zero -- issue #286, fixed in
    # completeness.py by #300. Reweight over the weight actually measurable,
    # exactly as completeness.py does, so an unmeasurable half is left out of
    # the denominator instead of scored as zero points earned. Note that
    # `comp.get(key, 0)` cannot be used to normalize this: it returns the
    # default only when the key is absent, and these keys are present and
    # null.
    terms = [
        (COMPLETENESS_WEIGHTS[key], value)
        for key in ("wheelchair_stops", "wheelchair_trips")
        if isinstance(value := comp.get(key), (int, float))
    ]
    measurable = sum(weight for weight, _ in terms)
    if not measurable:
        return None
    return round(sum(value for _, value in terms) / measurable * 100, 1)


def _accessibility_depth_signals(artifact: dict[str, Any]) -> str:
    """Adoption-framed accessibility-depth signals (EXP-05).

    The second accessibility lens (``accessibility.py``, modeled on the
    BlinkTag ``gtfs-accessibility-validator``) checks field plausibility
    (route-color contrast a low-vision rider can read, stop names a screen
    reader pronounces correctly) and pathway-graph connectivity (step-free
    routing inside stations) -- past whether a field is merely populated. Those
    checks are zero-deduction: they never move the sub-score above or the
    grade, and are surfaced here as adoption progress to make, not as failures,
    so a small agency is never shamed for a gap the field-presence sub-score
    already treats fairly. Empty when the feed has nothing to flag or the
    checks did not run.
    """
    if "accessibility" in (artifact.get("recommendations_not_measured") or []):
        # The audit did not run for this feed. Saying nothing here would read
        # as "nothing to flag", which is what a clean feed looks like.
        return (
            '<div class="a11y-depth">'
            '<p class="a11y-depth-label">Accessibility depth not checked</p>'
            '<p class="a11y-depth-note">The deeper accessibility checks could not run over '
            "this feed, so this page has nothing to say about them. That is a gap in our "
            "check, not a finding about your data.</p></div>"
        )
    recs = [
        r for r in (artifact.get("recommendations") or []) if r.get("category") == "accessibility"
    ]
    if not recs:
        return ""
    items = "".join(
        f'<li><p class="a11y-depth-what">{esc(str(r.get("what", "")))}</p>'
        f'<p class="a11y-depth-fix"><strong>Consider:</strong> {esc(str(r.get("fix", "")))}</p>'
        "</li>"
        for r in recs
    )
    noun = "signal" if len(recs) == 1 else "signals"
    return (
        '<div class="a11y-depth">'
        f'<p class="a11y-depth-label">{len(recs)} accessibility depth {noun}</p>'
        f'<ul class="a11y-depth-list">{items}</ul>'
        '<p class="a11y-depth-note">Opportunities to strengthen the data, not deductions from '
        "the sub-score above. States what the second accessibility lens can check from the "
        "feed, not verified physical usability.</p>"
        "</div>"
    )


def _accessibility_substat(comp_cat: dict[str, Any], artifact: dict[str, Any] | None = None) -> str:
    """A small accessibility sub-score block for the Rider experience card."""
    score = _accessibility_score(comp_cat)
    if score is None:
        return ""
    shown = int(score) if float(score).is_integer() else score
    band = _grade_band(score)
    width = max(2, min(100, score))
    details = comp_cat.get("details", {})
    acc = details.get("accessibility") if isinstance(details.get("accessibility"), dict) else {}
    stated = acc.get("stops_stated_pct", details.get("wheelchair_boarding_pct"))
    marked = acc.get("stops_marked_accessible_pct", details.get("wheelchair_marked_accessible_pct"))
    from .mode_language import boarding_place_noun

    place_plural = boarding_place_noun(artifact or {}, plural=True)
    note = "States accessibility, not verified physical usability."
    if isinstance(stated, (int, float)) and isinstance(marked, (int, float)):
        note = (
            f"{round(stated)}% of {place_plural} state accessibility "
            f"({round(marked)}% marked accessible). "
            "Reflects what the feed states, not verified physical usability."
        )
    depth = _accessibility_depth_signals(artifact) if artifact is not None else ""
    return (
        '<div class="substat" role="group" aria-label="Accessibility sub-score">'
        '<div class="ptop"><span class="pname">Accessibility</span>'
        f'<span class="pscore">{shown}<span class="outof"> / 100</span></span></div>'
        f'<div class="pbar" role="meter" aria-valuenow="{shown}" aria-valuemin="0" '
        f'aria-valuemax="100" aria-label="Accessibility sub-score">'
        f'<span style="width:{width}%;background:var(--grade-{band})"></span></div>'
        f'<p class="pstat">{esc(note)}</p>{depth}</div>'
    )


def _fares_substat(comp_cat: dict[str, Any]) -> str:
    """A small fares status line for the Rider experience card (ADR 0008): the
    fare model and whether fares are applied to trips. Renders nothing when fares
    are absent or fare-free, which the summary and findings already cover."""
    if comp_cat.get("status") != "measured":
        return ""
    fares = comp_cat.get("details", {}).get("fares")
    if not isinstance(fares, dict) or fares.get("fare_free"):
        return ""
    model = fares.get("model")
    if model not in ("v2", "legacy"):
        return ""
    model_label = "Fares v2" if model == "v2" else "Legacy fares"
    note = (
        "Fares are applied to trips."
        if fares.get("applied")
        else "Products are published but not applied to any trip yet."
    )
    return (
        '<div class="substat" role="group" aria-label="Fares">'
        '<div class="ptop"><span class="pname">Fares</span>'
        f'<span class="pscore">{esc(model_label)}</span></div>'
        f'<p class="pstat">{esc(note)}</p></div>'
    )


def _board_hero_chips(artifact: dict[str, Any]) -> list[str]:
    chips: list[str] = []
    fresh_details = artifact.get("categories", {}).get("freshness", {}).get("details", {})
    days = fresh_details.get("days_until_expiry")
    horizon_status = resolve_service_horizon_status(fresh_details, artifact.get("snapshot_date"))
    if isinstance(days, (int, float)) and not isinstance(days, bool):
        days = int(days)
        if horizon_status == "unusually_distant":
            chips.append('<span class="chip warn">Review service end date</span>')
        elif days <= 0:
            chips.append('<span class="chip warn">Feed expired</span>')
        elif days < 30:
            chips.append(f'<span class="chip warn">Expires in {days} days</span>')
        else:
            chips.append(f'<span class="chip ok">Covers {days} days</span>')
    comp = artifact.get("categories", {}).get("completeness", {})
    a11y = _accessibility_score(comp)
    if a11y is not None and a11y < 70:
        chips.append('<span class="chip warn">Accessibility gaps</span>')
    flex = comp.get("details", {}).get("flex", {})
    if isinstance(flex, dict) and flex.get("has_flex"):
        chips.append('<span class="chip">Flexible service</span>')
    pathways = comp.get("details", {}).get("pathways", {})
    if isinstance(pathways, dict) and pathways.get("has_pathways"):
        chips.append('<span class="chip">Station pathways</span>')
    realtime = artifact.get("categories", {}).get("realtime", {})
    if realtime.get("status") != "measured":
        chips.append(f'<span class="chip">{esc(_realtime_unmeasured_label(realtime))}</span>')
    return chips


def _board_hero(
    agency_name: str,
    agency_id: str,
    artifact: dict[str, Any],
    history: list[dict[str, Any]],
    peer_record: dict[str, Any] | None = None,
) -> str:
    """The dark status-board hero: a split-flap grade reel, score, trend, and
    status chips. Shared visual language with the interactive app."""
    o = artifact["overall"]
    g = str(o["grade"]).upper()[:1]
    idx = GRADE_RANK.get(g, 0)
    chips = _board_hero_chips(artifact)

    comparable_history = _current_rubric_history(history)
    if len(comparable_history) >= 2:
        prev, cur = comparable_history[-2], comparable_history[-1]
        d = round(cur["score"] - prev["score"], 1)
        # The letter move is shown whenever the letter moved, in either
        # direction, and never as "B -> B": the /changes/ page and the board
        # report already show a grade that fell, so the hero does too.
        grade_move = (
            f" &middot; {esc(prev['grade'])} &rarr; {esc(cur['grade'])}"
            if prev.get("grade") != cur.get("grade")
            else ""
        )
        if d > 0:
            trend = f'<span aria-hidden="true">&#9650;</span> up {d} since {esc(prev["date"])}{grade_move}'
        elif d < 0:
            trend = f'<span aria-hidden="true">&#9660;</span> down {abs(d)} since {esc(prev["date"])}{grade_move}'
        else:
            trend = f"unchanged since {esc(prev['date'])}"
    else:
        trend = (
            "Methodology changed; trend restarts here"
            if len(history) >= 2
            else "First scorecard for this agency"
        )

    qualifier = grade_qualifier(artifact)
    reel = (
        f'<div class="reel" role="img" aria-label="Overall grade {esc(qualified_grade(g, qualifier))}" '
        f'style="--flap-end: calc(var(--reel-h) * -{idx})">'
        '<div class="reel-strip"><span>F</span><span>D</span><span>C</span><span>B</span><span>A</span></div></div>'
    )
    from .mode_language import mode_label

    service_mode = mode_label(artifact)
    mode_html = (
        f'<p class="board-mode"><span>Service mode</span> {esc(service_mode)}</p>'
        if service_mode
        else ""
    )
    return (
        '<div class="board-hero" id="report-overview"><div class="board-inner">'
        f'<p class="board-kicker"><span class="blip" aria-hidden="true"></span>Feed status &middot; checked {esc(artifact["snapshot_date"])}</p>'
        f'<h1 class="board-title"><bdi>{esc(agency_name)}</bdi></h1>'
        f'<p class="board-sub">{esc(feed_source_lede(_artifact_source_provenance(artifact), _artifact_fetch_source(artifact)))}</p>'
        f"{_mirror_caveat_html(artifact, 'board-sub')}"
        f"{mode_html}"
        f'<div class="grade-block">{reel}'
        f'<div class="score-block"><div><span class="score-big">{o["score"]}</span><span class="score-of"> / 100</span></div>'
        f"{_grade_qualifier_html(qualifier)}"
        f'<p class="score-trend">{trend}</p>{_peer_context(peer_record)}'
        f'<div class="chips">{"".join(chips)}</div></div></div>'
        f"{_GRADE_EXPLAINER}"
        "</div></div>"
    )


#: Under the grade in the grade card (approved 2026-11-21 with the answer
#: block, ADR 0085): what the grade weighs, and where the method is written
#: down. The anchor is the methodology heading on /how-to-read/.
_GRADE_EXPLAINER = (
    '<p class="grade-explainer">The grade is not a count of validator errors. It also '
    'weighs freshness and rider information. <a href="/how-to-read/#methodology-h">'
    "How the grade works</a></p>"
)


def _grade_qualifier_html(qualifier: str | None) -> str:
    """The partial-grade mark under the score, or "" for a full grade.

    Rubric 1.5 keeps the letter when freshness was not measured, but never
    shows it bare: the words sit beside the score, not in a tooltip.
    """
    if not qualifier:
        return ""
    return f'<p class="score-qualifier"><strong>{esc(qualifier.capitalize())}.</strong></p>'


def _partial_suffix(qualifier: object) -> str:
    """`` · partial: freshness not measured`` for a list row, or ""."""
    return f" · {esc(qualifier)}" if isinstance(qualifier, str) and qualifier else ""


def _brief_partial_html(artifact: dict[str, Any]) -> str:
    """`` &middot; partial: freshness not measured`` after a brief's grade line, or ""."""
    qualifier = grade_qualifier(artifact)
    return f" &middot; {esc(qualifier)}" if qualifier else ""


def _mirror_caveat_html(artifact: dict[str, Any], css_class: str) -> str:
    """The mirror-copy sentence as one paragraph, or "" for an origin fetch."""
    caveat = mirror_copy_caveat(artifact)
    return f'<p class="{css_class}">{esc(caveat)}</p>' if caveat else ""


def _realtime_unmeasured_label(category: dict[str, Any]) -> str:
    """Truthful short label for an unmeasured realtime category."""
    summary = str(category.get("summary") or "").casefold()
    if "access key" in summary or "api key" in summary or "authentication" in summary:
        return "Realtime access needed"
    return "Realtime not yet published"


def _peer_context(record: dict[str, Any] | None) -> str:
    """Location context retained after public percentile claims were removed.

    The name is kept for internal-call compatibility. A scorecard may say where
    its feed record is cataloged, but it does not claim a national or size-peer
    standing.
    """
    if not record:
        return ""
    location = _location_label(record)
    return (
        f'<p class="peer-context">Cataloged in <bdi>{esc(location)}</bdi>.</p>' if location else ""
    )


def _ago(now: dt.datetime, then: dt.datetime) -> str:
    """Plain-language gap between two instants ('3 hours ago', '2 days ago')."""
    seconds = max(0, int((now - then).total_seconds()))
    if seconds < 90 * 60:
        minutes = max(1, seconds // 60)
        return "just now" if seconds < 60 else f"{minutes} minutes ago"
    hours = seconds // 3600
    if hours < 36:
        return f"{hours} hours ago"
    days = seconds // 86400
    return f"{days} days ago"


def _liveness_note(record: dict[str, Any] | None, now: dt.datetime | None = None) -> str:
    """How current the change detection is for this feed: when it was last checked
    and last seen to change, from the liveness state. Empty when not yet checked,
    so a feed the monitor has not reached shows nothing rather than a blank claim."""
    if not record:
        return ""
    now = now or dt.datetime.now(dt.UTC)
    try:
        checked = dt.datetime.fromisoformat(str(record.get("checked_at")))
    except (TypeError, ValueError):
        return ""
    parts = [f"Checked for changes {_ago(now, checked)}"]
    changed_raw = record.get("changed_at")
    changed = None
    if changed_raw:
        try:
            changed = dt.datetime.fromisoformat(str(changed_raw))
        except (TypeError, ValueError):
            changed = None
    if changed:
        parts.append(f"last changed {_ago(now, changed)}")
    status = record.get("status")
    if isinstance(status, int) and status not in (200, 304):
        parts.append(f"last fetch returned HTTP {status}")
    elif status is None:
        # A failure with no HTTP status (an expired certificate, a refused
        # connection, a timeout) used to print only "Checked for changes ...",
        # which reads as a clean check. SacRT's page did exactly that while
        # every check of iportal.sacrt.com failed on its expired certificate.
        failures = record.get("consecutive_failures")
        if isinstance(failures, int) and failures > 0:
            checks = "check" if failures == 1 else f"{failures} checks"
            parts.append(f"the last {checks} could not download the feed")
    return f'<p class="monitoring-note">{esc("; ".join(parts))}.</p>'


#: The Mobility Database's "latest" copies, the only saved copies of a feed
#: this site links. The scorecard never hosts a copy itself (docs/api.md: the
#: raw archive is private). These are the two shapes the published artifacts
#: record as ``fetch.final_url`` when a grade was scored from such a copy:
#: ``files.mobilitydatabase.org/<id>/latest.zip`` and the ``mdb-latest``
#: bucket on Google Cloud Storage (checked 2026-11-20 across the 85 pages
#: whose address on file failed with HTTP 4xx). Anything else is not linked.
_SAVED_COPY_URL_RE: Final = re.compile(
    r"https://files\.mobilitydatabase\.org/(?:mdb|tld|ntd|tdg)-[0-9]+/latest\.zip"
    r"|https://storage\.googleapis\.com/storage/v1/b/mdb-latest/o/[a-z0-9-]+\.zip\?alt=media"
)


def _saved_copy_url(artifact: dict[str, Any]) -> str | None:
    """The Mobility Database copy this grade was scored from, when it was one."""
    fetch = artifact.get("fetch")
    if not isinstance(fetch, dict) or fetch.get("source") != "mirror":
        return None
    url = fetch.get("final_url")
    return url if isinstance(url, str) and _SAVED_COPY_URL_RE.fullmatch(url) else None


def _dead_feed_note(agency_id: str, record: dict[str, Any] | None, artifact: dict[str, Any]) -> str:
    """One sentence at the top of the page when the address on file failed.

    Shown only when the daily check's last answer was an HTTP 4xx (the address
    is gone or refuses the download). It links the Mobility Database's newest
    saved copy when the grade was scored from one, and always offers the
    existing correction route for the new address. A 5xx, a timeout or a
    certificate error can be passing, so none of them shows it.
    """
    status = _failed_status_code(record)
    if status is None:
        return ""
    fix = f'<a href="/claim/?agency={esc(agency_id)}">send us the new address</a>'
    copy = _saved_copy_url(artifact)
    if copy:
        rest = (
            f'<a href="{esc(copy)}">Download the newest saved copy</a> from the Mobility '
            f"Database, or {fix}."
        )
    else:
        rest = f"If the feed moved, {fix}."
    return (
        f'<p class="feed-help">The feed address on file failed at our last check '
        f"(HTTP {status}). {rest}</p>"
    )


def _watch_line(agency_id: str) -> str:
    """The free alert, offered right under the grade on every agency page.

    The link opens the alerts form with this agency already chosen
    (``subscribe.js`` reads ``?agency=``). It is the page's one primary
    button (ADR 0085), with ADR 0084's words, and the cookieless counter
    records a press of it (ADR 0055; the privacy statement names it)."""
    return (
        f'<p class="watch-line"><a class="button button-primary watch-button" '
        f'href="/subscribe.html?agency={esc(agency_id)}" data-measure="agency_watch_click">'
        "Watch this feed</a> for free: we email you before it expires or when its grade "
        "drops.</p>"
    )


def _failed_status_code(record: dict[str, Any] | None) -> int | None:
    """The HTTP 4xx the daily check last got for the address on file, or None.

    The one rule behind both ADR 0084's sentence and the feed card's status
    line: a 5xx, a timeout or a certificate error can pass by the next check,
    so none of them counts as a failed address."""
    status = (record or {}).get("status")
    if isinstance(status, bool) or not isinstance(status, int) or not 400 <= status < 500:
        return None
    return status


#: Copies a feed URL for the "Copy URL" button on the feed card. The button is
#: rendered hidden and shown only when the browser offers the clipboard, so a
#: reader without scripts never meets a control that does nothing. It reads
#: the URL from the button's own attribute, so focus stays on the button.
_COPY_URL_SCRIPT = (
    "<script>document.querySelectorAll('.copy-url[data-copy-text]').forEach(function(b){"
    "if(!navigator.clipboard){return;}b.hidden=false;"
    "b.addEventListener('click',function(){"
    "navigator.clipboard.writeText(b.getAttribute('data-copy-text'));"
    "var o=b.textContent;b.textContent='Copied';"
    "setTimeout(function(){b.textContent=o;},1500);});});</script>"
)


def _feed_file_card(
    source_url: str | None,
    mdb_page: str | None,
    record: dict[str, Any] | None,
    artifact: dict[str, Any],
) -> str:
    """The "Feed file" card beside the grade (ADR 0085), or nothing.

    It holds what a reader who searched for an agency's GTFS file came for:
    the publisher's own download, a Copy URL button, and the feed's version
    history on the Mobility Database. When the address failed at the last
    check it says so, and links the newest saved copy when the grade was
    scored from one (ADR 0084's rule). No public source URL renders nothing,
    the same rule the old "Source feed" line kept, so the card never shows a
    label with no link.
    """
    if not source_url:
        return ""
    status = _failed_status_code(record)
    status_html = ""
    if status is not None:
        copy = _saved_copy_url(artifact)
        copy_html = (
            f' <span aria-hidden="true">&middot;</span> <a href="{esc(copy)}">Newest saved copy</a>'
            if copy
            else ""
        )
        status_html = f'<p class="feed-status">Failed at last check (HTTP {status}){copy_html}</p>'
    history = (
        f' <a href="{esc(mdb_page)}">Version history on the Mobility Database</a>'
        if mdb_page
        else ""
    )
    return (
        '<section class="feed-card" aria-labelledby="feed-file-h">'
        '<h2 class="feed-card-title" id="feed-file-h">Feed file</h2>'
        f'<p class="feed-source">Feed URL: <a href="{esc(source_url)}">{esc(source_url)}</a></p>'
        f"{status_html}"
        '<p class="feed-card-actions"><button type="button" class="copy-url" hidden '
        f'data-copy-text="{esc(source_url)}" data-measure="agency_copy_url_click">Copy URL</button>'
        f"{history}</p></section>"
    )


#: The one sentence for a reader who came for times or routes (ADR 0085, D3).
#: It opens "About this feed", below the answer block, not in the hero.
_RIDER_LINE = (
    "Looking for times or routes? This page checks the data file that trip planners use. "
    "For schedules, use the agency's own website or a trip planner."
)


_NOT_FETCHED_COPY = {
    "not fetched: robots disallows": (
        "The latest run did not download this feed: the host's robots.txt asks "
        "automated tools not to request it, and this scorecard follows that."
    ),
    "not fetched: robots.txt refused or unreadable": (
        "The latest run did not download this feed: the host's robots.txt could not "
        "be read, and this scorecard does not request a feed until it can."
    ),
}


def _not_fetched_note(reason: str | None, artifact: dict[str, Any]) -> str:
    """Say plainly that the latest run chose not to request this feed (ADR 0070).

    The grade on the page is the last one measured, with its own date; it is
    not replaced by a zero or by anything else.
    """
    if not reason:
        return ""
    copy = _NOT_FETCHED_COPY.get(reason)
    if copy is None:
        return ""
    date = str(artifact.get("snapshot_date") or "")
    since = f" The grade shown was measured on {date}." if date else ""
    return f'<p class="monitoring-note">{esc(copy + since)}</p>'


def _artifact_source_provenance(artifact: dict[str, Any]) -> object:
    """Configured-source classification, absent on artifacts before schema 1.18."""

    feed = artifact.get("feed")
    return feed.get("source_provenance") if isinstance(feed, dict) else None


def _artifact_fetch_source(artifact: dict[str, Any]) -> object:
    """How the bytes were obtained, preferring the confidence contract."""

    confidence = artifact.get("confidence")
    if isinstance(confidence, dict) and confidence.get("fetch_source"):
        return confidence["fetch_source"]
    fetch = artifact.get("fetch")
    return fetch.get("source") if isinstance(fetch, dict) else "unknown"


def _confidence_source_phrase(artifact: dict[str, Any]) -> str:
    """Quiet-line source wording; legacy/malformed ownership fails closed."""

    provenance = _artifact_source_provenance(artifact)
    fetch_source = _artifact_fetch_source(artifact)
    if fetch_source == "mirror":
        return " from the Mobility Database's mirror copy of the feed"
    if fetch_source == "unknown":
        return " from a snapshot whose original source was not recorded"
    if fetch_source == "local":
        return " from a local feed copy"
    if provenance == "official":
        return " from the official feed URL on file"
    if provenance == "archive":
        return " from the archived feed URL on file"
    if provenance == "third_party":
        return " from the third-party feed URL on file"
    return " from the feed URL on file (publisher not verified)"


def _confidence_section(artifact: dict[str, Any]) -> str:
    """The measurement-confidence read (EXP-01): one quiet line saying how much
    of the grade this run could measure and from what source, plus an expandable
    per-signal breakdown. A legibility layer on the one grade; it never shows a
    second letter or number, and low confidence describes our measurement
    coverage, not the feed. Artifacts published before schema 1.5 carry no
    confidence block and render byte-for-byte as before (returns empty)."""
    conf = artifact.get("confidence")
    if not conf:
        return ""
    source_phrase = _confidence_source_phrase(artifact)
    fetch_block = artifact.get("fetch")
    if isinstance(fetch_block, dict) and fetch_block.get("auth") == "env-ref":
        # Issue #371: the provenance line says the source is gated. Only the
        # fixed disclosure is read, never anything that could hold the key.
        source_phrase += ", using a registered credential"
    line = (
        f"Measured {conf.get('measured_categories', 0)} of "
        f"{conf.get('total_categories', 0)} score categories{source_phrase}."
    )
    level = str(conf.get("level", ""))
    level_html = f"<p>Confidence in this measurement: {esc(level)}.</p>" if level else ""
    # Old artifacts embedded two claims that equated a successful configured
    # fetch with agency ownership. A code-only site rebuild must fail closed
    # before the corpus is regenerated with schema 1.18 provenance.
    notes = "".join(
        f"<li>{esc(note)}</li>"
        for note in conf.get("notes", [])
        if "agency's own" not in str(note).casefold()
    )
    notes_html = f"<ul>{notes}</ul>" if notes else ""
    return (
        f'<p class="confidence-note">{esc(line)}</p>\n'
        f'    <details class="confidence-how"><summary>How we measured this</summary>'
        f"{level_html}{notes_html}"
        '<p class="fineprint">Confidence describes how much the pipeline could '
        "measure this run, not the feed itself. It never changes the grade.</p>"
        "</details>"
    )


_OUTREACH_CODES = (
    "scorecard_feed_expired",
    "scorecard_feed_expiring_soon",
    "scorecard_feed_end_date_before_calendar",
)


def _outreach_note(artifact: dict[str, Any], canonical: str) -> str | None:
    """A short note a liaison can paste into an email to an agency whose feed
    has expired or is about to. Built from the freshness finding so the words
    match the scorecard, and only when there is an expiry finding to act on."""
    fresh = artifact.get("categories", {}).get("freshness", {})
    finding = next((f for f in fresh.get("findings", []) if f.get("code") in _OUTREACH_CODES), None)
    if not finding:
        return None
    name = artifact["agency"]["name"]
    # When the producing tool is known, say who actually makes the change so the
    # note lands as a next step, not a homework assignment (RESEARCH-ROADMAP R5).
    tool = detect_tool(artifact.get("feed", {}).get("static_url"))
    tool_line = ""
    if tool and tool.kind == "hosted":
        tool_line = (
            f"Your feed is produced by {tool.name}, so the quickest path is "
            f"usually forwarding this to your {tool.name} contact.\n\n"
        )
    return (
        f"Hi {name} team,\n\n"
        f"{finding.get('what', '')} {finding.get('why', '')}\n\n"
        f"The fix is usually one export setting: {finding.get('fix', '')}\n\n"
        f"{tool_line}"
        f"This came from your GTFS data quality scorecard, which checks the feed "
        f"you publish and lists the fixes in plain language: {canonical}"
    )


# Wires every .copy-btn on the page (outreach note, vendor request) to copy the
# textarea it points at. Emitted once per page; the textarea is selectable on its
# own, so the note is reachable with no JavaScript.
_COPY_SCRIPT = (
    "<script>document.querySelectorAll('.copy-btn').forEach(function(b){"
    "b.addEventListener('click',function(){"
    "var t=document.getElementById(b.getAttribute('data-copy'));t.focus();t.select();"
    "if(navigator.clipboard){navigator.clipboard.writeText(t.value);}"
    "var o=b.textContent;b.textContent='Copied';"
    "setTimeout(function(){b.textContent=o;},1500);});});</script>"
)


def _embed_section(agency_id: str, agency_name: str, state: BadgeState | None = None) -> str:
    """A copy-paste badge an agency can put on its own site or feed README.

    The badge is a static SVG served next to this page, naming the agency and
    showing the grade, score, and check date, or "No current score" when there
    is none to show. Both snippets link back to this scorecard. Their alt text
    names the agency but no grade: pasted markup is never updated, so a grade
    in it would be the one stale number left on the agency's site after the
    image itself has moved on. The image is a plain file request with no
    script, cookie, or tracking parameter.
    """
    page = f"{BASE_URL}/agency/{agency_id}/"
    badge = f"{page}badge.svg"
    alt_text = f"{agency_name}: current GTFS data quality score from GTFS Scorecard"
    html_snippet = (
        f'<a href="{page}"><img src="{badge}" width="{BADGE_WIDTH}" '
        f'height="{BADGE_HEIGHT}" alt="{esc(alt_text)}"></a>'
    )
    markdown = f"[![{alt_text}]({badge})]({page})"
    badge_json = f"{BASE_URL}/data/artifacts/{agency_id}/badge.json"
    shields = f"https://img.shields.io/endpoint?url={badge_json}"
    preview_alt = badge_sentence(state) if state is not None else alt_text
    return (
        '<section class="embed" id="embed" aria-labelledby="embed-h">'
        '<h2 class="section-title" id="embed-h">Show your grade</h2>'
        '<p class="page-lede">Put this badge on your agency site or feed README. It '
        "updates after each completed scoring check, shows the date of that check, "
        "and links back to this scorecard. When there is no current score it says "
        "so instead of showing an old one.</p>"
        f'<p><img src="/agency/{esc(agency_id)}/badge.svg" width="{BADGE_WIDTH}" '
        f'height="{BADGE_HEIGHT}" alt="{esc(preview_alt)}"></p>'
        '<label for="embed-html">Badge HTML</label>'
        f'<textarea id="embed-html" class="outreach-text" rows="3" readonly>{esc(html_snippet)}</textarea>'
        '<button type="button" class="copy-btn" data-copy="embed-html">Copy HTML</button>'
        '<label for="embed-md">Badge Markdown</label>'
        f'<textarea id="embed-md" class="outreach-text" rows="2" readonly>{esc(markdown)}</textarea>'
        '<button type="button" class="copy-btn" data-copy="embed-md">Copy Markdown</button>'
        f'<p class="fineprint">Prefer a shields.io style? Point a '
        f'<a href="{esc(shields)}">dynamic endpoint badge</a> at the published '
        f"<code>badge.json</code>.</p>"
        "</section>"
    )


def _citation_reference(
    artifact: dict[str, Any], agency_id: str, agency_name: str, record_url: str
) -> str:
    """The plain-text formatted reference for a single agency's pinned, dated
    record (EXP-09). Names exactly what a citation needs to resolve to a fixed
    claim: which record (the dated JSON, not the page that keeps changing),
    what methodology produced it (rubric + validator version), and what feed
    bytes it scored (the sha256 already carried in ``feed`` for FIX-01
    provenance), so a manager, board packet, or regulatory filing can cite a grade
    the way a paper cites a dataset snapshot instead of a URL that quietly
    drifts."""
    date = str(artifact.get("snapshot_date", ""))
    year = date[:4] or "n.d."
    rubric = str(artifact.get("rubric_version", "—"))
    validator = str(artifact.get("validator_version", "—"))
    reader_profile = reader_archive_profile(artifact) or "unknown"
    sha = str((artifact.get("feed") or {}).get("sha256", "") or "")
    sha_note = f", feed sha256 {sha[:12]}…" if sha else ""
    overall = artifact.get("overall") or {}
    grade_note = (
        f"grade {qualified_grade(overall.get('grade', '—'), grade_qualifier(artifact))} "
        f"({overall.get('score', '—')}/100)"
    )
    return (
        f"GTFS Scorecard. ({year}). {agency_name} GTFS feed-quality record, "
        f"dated {date} ({grade_note}, rubric v{rubric}, gtfs-validator "
        f"{validator}, reader archive profile {reader_profile}{sha_note}). {record_url}"
    )


def _citation_bibtex(
    artifact: dict[str, Any], agency_id: str, agency_name: str, record_url: str
) -> str:
    """The same record as a BibTeX @misc entry, for a researcher's reference
    manager. The key is built from the agency slug and the record date so two
    records for the same agency never collide."""
    date = str(artifact.get("snapshot_date", ""))
    year = date[:4] or "n.d."
    rubric = str(artifact.get("rubric_version", "—"))
    validator = str(artifact.get("validator_version", "—"))
    reader_profile = reader_archive_profile(artifact) or "unknown"
    overall = artifact.get("overall") or {}
    key = f"gtfsscorecard-{agency_id}-{date}".replace(":", "")
    note = (
        f"Checked {date}; rubric v{rubric}; gtfs-validator {validator}; "
        f"reader archive profile {reader_profile}; "
        f"grade {qualified_grade(overall.get('grade', '—'), grade_qualifier(artifact))} "
        f"({overall.get('score', '—')}/100)"
    )
    return (
        f"@misc{{{key},\n"
        f"  title        = {{{agency_name} GTFS feed-quality record}},\n"
        "  author       = {GTFS Scorecard},\n"
        f"  year         = {{{year}}},\n"
        f"  howpublished = {{\\url{{{record_url}}}}},\n"
        f"  note         = {{{note}}}\n"
        "}"
    )


def _citation_section(artifact: dict[str, Any], agency_id: str, agency_name: str) -> str:
    """A 'Cite this record' affordance (EXP-09): a stable, versioned, per-agency
    record any manager, board, or regulatory filing can point at, distinct from the
    live page above (which is overwritten on every check). The record it cites
    is the dated JSON artifact the publish step already writes and never
    overwrites (``<agency>/<date>.json``), pinning grade, category scores,
    methodology (rubric + validator version + reader archive profile), and
    provenance (the exact feed bytes scored, by sha256) as they stood on that date, backed by the
    per-agency history archive so the cited state is reproducible. Emits both a
    plain-text formatted reference and a BibTeX entry, each with a copy button
    (the page-level copy script wires them), so citing a grade takes one click
    instead of hand-formatting one."""
    date = str(artifact.get("snapshot_date", ""))
    if not date:
        return ""
    record_url = f"{BASE_URL}/data/artifacts/{agency_id}/{date}.json"
    reference = _citation_reference(artifact, agency_id, agency_name, record_url)
    bibtex = _citation_bibtex(artifact, agency_id, agency_name, record_url)
    repo = "https://github.com/ChelseaKR/gtfs-scorecard"
    return (
        '<section class="citation" id="cite" aria-labelledby="cite-h">'
        '<h2 class="section-title" id="cite-h">Cite this record</h2>'
        '<p class="page-lede">This page updates on every check. The record below does not: it is '
        f'the dated file this grade came from, published at <a href="{esc(record_url)}">'
        f"{esc(record_url)}</a> and never overwritten, pinning the grade, category scores, "
        "rubric version, validator version, reader archive profile, and the scored feed's "
        "sha256 as they stood on "
        f"{esc(date)}. Use it in a board packet, a regulatory filing, or a research citation "
        "instead of linking the live page, whose content will differ on your next visit.</p>"
        '<label class="visually-hidden" for="cite-text">Formatted reference</label>'
        f'<textarea id="cite-text" class="outreach-text" rows="3" readonly>{esc(reference)}</textarea>'
        '<button type="button" class="copy-btn" data-copy="cite-text">Copy reference</button>'
        '<label class="visually-hidden" for="cite-bibtex">BibTeX</label>'
        f'<textarea id="cite-bibtex" class="outreach-text" rows="7" readonly>{esc(bibtex)}</textarea>'
        '<button type="button" class="copy-btn" data-copy="cite-bibtex">Copy BibTeX</button>'
        '<p class="fineprint">Citing the tool itself rather than one agency\'s record? Use the '
        f'repo\'s <a href="{esc(repo)}/blob/main/CITATION.cff">CITATION.cff</a>.</p>'
        "</section>"
    )


def _outreach_section(artifact: dict[str, Any], canonical: str) -> str:
    """The 'Send the agency a note' block: a ready-to-paste message with a copy
    button (the page emits the copy script once)."""
    note = _outreach_note(artifact, canonical)
    if not note:
        return ""
    return (
        '<section class="outreach" id="send-note" aria-labelledby="send-note-h">'
        '<h2 class="section-title" id="send-note-h">Send the agency a note</h2>'
        '<p class="page-lede">Supporting this agency? Copy this and email it to them. '
        "It names what lapsed, why it matters to riders, and the one setting to change.</p>"
        '<label class="visually-hidden" for="outreach-text">Outreach note</label>'
        f'<textarea id="outreach-text" class="outreach-text" rows="9" readonly>{esc(note)}</textarea>'
        '<button type="button" class="copy-btn" data-copy="outreach-text">Copy note</button>'
        "</section>"
    )


def _vendor_request(artifact: dict[str, Any], canonical: str) -> str | None:
    """A ready-to-send fix request a manager can forward to whoever runs their
    GTFS export (the vendor or scheduling tool). Built from the top fixes so the
    words match the scorecard, with the finding codes and the fix-guide
    links, so a non-technical manager can act without translating anything."""
    fixes = artifact.get("top_fixes", [])
    if not fixes:
        return None
    name = artifact["agency"]["name"]
    overall = artifact["overall"]
    lines = [
        f"Hi,\n\nOur GTFS feed ({name}) scored {overall['grade']} "
        f"({overall['score']} out of 100) on the GTFS Scorecard. Could you review "
        "these in our export settings:\n",
    ]
    for i, f in enumerate(fixes, 1):
        lines.append(f"{i}. {f.get('fix', '')}")
        what = f.get("what", "")
        code = f.get("code", "")
        if what:
            lines.append(f"   What: {what}")
        if code:
            lines.append(f"   Finding code: {code}")
            if code in FIX_CODES_WITH_PAGES:
                lines.append(f"   Guide: {BASE_URL}/fix/{code}/")
        lines.append("")
    lines.append(f"Full scorecard: {canonical}")
    return "\n".join(lines)


def _vendor_section(artifact: dict[str, Any], canonical: str) -> str:
    """The 'Send your vendor a fix request' block: the forwardable artifact a
    manager who does not control the export needs. When the evidence identifies
    the producing tool, the heading and lede name it and say how the fix lands
    there (RESEARCH-ROADMAP R5); otherwise the copy stays generic."""
    note = _vendor_request(artifact, canonical)
    if not note:
        return ""
    tool = detect_tool(artifact.get("feed", {}).get("static_url"))
    heading = "Send your vendor a fix request"
    lede = (
        "You may not control the GTFS export yourself. Copy this "
        "and send it to whoever runs your scheduling software export. It names each fix "
        "with the validator notice and a guide link."
    )
    if tool:
        lede = f"{tool.request_lede} Each fix names the validator notice and a guide link."
        if tool.kind == "hosted":
            heading = f"Send {tool.name} a fix request"
    return (
        '<section class="outreach" id="send-vendor" aria-labelledby="send-vendor-h">'
        f'<h2 class="section-title" id="send-vendor-h">{esc(heading)}</h2>'
        f'<p class="page-lede">{esc(lede)}</p>'
        '<label class="visually-hidden" for="vendor-text">Fix request</label>'
        f'<textarea id="vendor-text" class="outreach-text" rows="10" readonly>{esc(note)}</textarea>'
        '<button type="button" class="copy-btn" data-copy="vendor-text">Copy request</button>'
        "</section>"
    )


# The MapLibre build the agency map shares with the national map (/map/). Pinned
# here once; bumped in one place. The agency map adds it to the page only when the
# feed actually has geometry to draw, so a feed without shapes pays nothing.
_AGENCY_MAP_STOP_LIST_CAP = 250
# A national or statewide aggregate can contain tens of thousands of routes.
# Rendering every row makes the scorecard unusably large even though the same
# complete data already ships in the per-agency JSON artifact. Keep ordinary
# agency tables unchanged while bounding aggregate pages.
_AGENCY_MAP_ROUTE_LIST_CAP = 500


# The agency map's client script. Kept as a plain string with a JSON-encoded
# placeholder for the geometry URL, so the JavaScript braces don't need doubling
# the way an f-string would force. Linked brushing ties each map line to its row
# in the route table below; the table stays the accessible primary and the canvas
# remains aria-hidden. The table is also the keyboard surface: the script makes
# each drawable route's row focusable (so a page without the script gains no
# inert tab stops), focus brushes its line, and Enter or Space pins it, the
# keyboard equivalent of hovering and clicking a line on the canvas.
_AGENCY_MAP_JS = r"""      function initAgencyMap() {
        if (!window.maplibregl) return;
        var geoUrl = __GEO_URL_JSON__;
        var reduce = window.matchMedia
          && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        var NONE = "__none__";  // sentinel route id; no real route matches

        // Route id -> table row, so a hovered/selected map line can light up its
        // row and vice versa. Visual only: the row text is the accessible source.
        var rows = {};
        document.querySelectorAll(".route-table tr[data-route-key]").forEach(function (tr) {
          rows[tr.getAttribute("data-route-key")] = tr;
        });
        var current = null;   // route id currently brushed, or null
        var pinned = null;    // sticky selection from a tap/click, or null
        var mapReady = false;

        function paintRow(key, on) {
          var tr = rows[key];
          if (tr) tr.classList.toggle("is-brushed", on);
        }
        function highlight(key) {
          if (key === current) return;
          if (current !== null) paintRow(current, false);
          current = key;
          if (mapReady) {
            map.setFilter("routes-hi", ["==", ["get", "route_id"], key === null ? NONE : key]);
          }
          if (key !== null) paintRow(key, true);
        }

        // Hover on desktop; tap to pin on touch (no hover there). Rows carry no
        // links, so a click only toggles the highlight. The rows are also the
        // keyboard surface (the canvas stays aria-hidden and untabbable): each
        // becomes focusable here, not in the markup, so a page without this
        // script gains no inert tab stops, focus brushes its line, and Enter
        // or Space toggles the pin, mirroring the click.
        function togglePin(key) {
          pinned = (pinned === key) ? null : key;
          highlight(pinned);
          // Reflect the pin on each row so a screen reader announces the toggle
          // state, not just that a control was activated.
          Object.keys(rows).forEach(function (k) {
            rows[k].setAttribute("aria-pressed", k === pinned ? "true" : "false");
          });
        }
        Object.keys(rows).forEach(function (key) {
          var tr = rows[key];
          tr.setAttribute("tabindex", "0");
          // The row is an operable toggle (focus brushes its route; Enter/Space
          // pins it), so give it a button role, a pressed state, and an
          // accessible name so assistive tech perceives it as actionable. Its
          // cell text (route name and detail) supplies the name.
          tr.setAttribute("role", "button");
          tr.setAttribute("aria-pressed", "false");
          tr.addEventListener("mouseenter", function () { highlight(key); });
          tr.addEventListener("mouseleave", function () { highlight(pinned); });
          tr.addEventListener("focus", function () { highlight(key); });
          tr.addEventListener("blur", function () { highlight(pinned); });
          tr.addEventListener("click", function () { togglePin(key); });
          tr.addEventListener("keydown", function (e) {
            if (e.key !== "Enter" && e.key !== " ") return;
            e.preventDefault();  // Space must pin, never scroll the page
            togglePin(key);
          });
        });

        var map = new maplibregl.Map({
          container: "route-map",
          style: "https://tiles.openfreemap.org/styles/positron",
          center: [-96, 38], zoom: 3,
          attributionControl: false,
          keyboard: false
        });
        // Take the canvas out of the tab order synchronously (not only on load),
        // so this aria-hidden map never briefly holds a focusable canvas while a
        // slower basemap style is still loading (WCAG aria-hidden-focus).
        map.getCanvas().setAttribute("tabindex", "-1");
        map.on("load", function () {
          // The canvas is a visual layer only; the route table is the operable
          // equivalent, so keep the canvas out of the keyboard tab order.
          map.getCanvas().setAttribute("tabindex", "-1");
          fetch(geoUrl).then(function (r) { return r.json(); }).then(function (gj) {
            map.addSource("geo", { type: "geojson", data: gj });
            map.addLayer({
              id: "routes", type: "line", source: "geo",
              filter: ["==", ["get", "kind"], "route"],
              layout: { "line-join": "round", "line-cap": "round" },
              paint: { "line-color": ["get", "color"], "line-width": 3.5 }
            });
            // Highlight layer above the base routes, empty until brushing sets its
            // filter to one route id, thickening just that line.
            map.addLayer({
              id: "routes-hi", type: "line", source: "geo",
              filter: ["==", ["get", "route_id"], NONE],
              layout: { "line-join": "round", "line-cap": "round" },
              paint: { "line-color": ["get", "color"], "line-width": 7, "line-opacity": 1 }
            });
            map.addLayer({
              id: "stops", type: "circle", source: "geo",
              filter: ["==", ["get", "kind"], "stop"],
              paint: {
                "circle-radius": 3.5, "circle-color": "#1c1c1c",
                "circle-stroke-width": 1.5, "circle-stroke-color": "#ffffff"
              }
            });
            var b = new maplibregl.LngLatBounds();
            (gj.features || []).forEach(function (f) {
              var g = f.geometry; if (!g) return;
              if (g.type === "Point") { b.extend(g.coordinates); }
              else if (g.type === "LineString") { g.coordinates.forEach(function (c) { b.extend(c); }); }
            });
            if (!b.isEmpty()) { map.fitBounds(b, { padding: 36, animate: !reduce, duration: reduce ? 0 : 600 }); }

            mapReady = true;
            var statusEl = document.getElementById("route-map-load-status");
            if (statusEl) statusEl.textContent = "Interactive route map loaded.";
            if (current !== null) {
              map.setFilter("routes-hi", ["==", ["get", "route_id"], current]);
            }

            // Hovering a line brushes it and its row; leaving falls back to the
            // pinned selection (or clears).
            map.on("mousemove", "routes", function (e) {
              map.getCanvas().style.cursor = "pointer";
              highlight(e.features[0].properties.route_id);
            });
            map.on("mouseleave", "routes", function () {
              map.getCanvas().style.cursor = "";
              highlight(pinned);
            });

            function popup(e) {
              var p = e.features[0].properties;
              var div = document.createElement("div");
              var strong = document.createElement("strong");
              strong.textContent = p.kind === "route"
                ? (p.label + (p.long && p.long !== p.label ? ": " + p.long : ""))
                : p.name;
              div.appendChild(strong);
              if (p.kind === "route") {
                var sub = document.createElement("div");
                sub.textContent = p.type_label + ", " + p.color_name + " line";
                div.appendChild(sub);
              }
              new maplibregl.Popup().setLngLat(e.lngLat).setDOMContent(div).addTo(map);
            }
            map.on("click", "routes", popup);
            map.on("click", "stops", popup);
            map.on("mouseenter", "stops", function () { map.getCanvas().style.cursor = "pointer"; });
            map.on("mouseleave", "stops", function () { map.getCanvas().style.cursor = ""; });
          }).catch(function () {
            var statusEl = document.getElementById("route-map-load-status");
            if (statusEl) statusEl.textContent =
              "The route data could not load. The complete route and stop data is still below.";
          });
        });
      }"""


def _agency_map_script(geo_url: str) -> str:
    """The MapLibre bootstrap for an agency map: draw routes + stops, fit to the
    data, and respect prefers-reduced-motion (no animated fit). The map is a
    visual enhancement marked aria-hidden; the route table below it is the
    operable, screen-reader equivalent, so the canvas is taken out of the tab
    order and no zoom/pan controls are added. Hovering (or tapping) a line brushes
    its row in the table and the reverse; clicking names the route or stop. The
    same rows carry the keyboard model: the script makes each drawable route's
    row focusable, focusing it brushes its line, and Enter or Space pins the
    selection exactly as a click does. MapLibre and the route geometry load only
    after an explicit request, so the optional canvas cannot block the scorecard."""
    js = _AGENCY_MAP_JS.replace("__GEO_URL_JSON__", json_for_script(geo_url))
    return (
        "    <script>\n"
        "      (function () {\n"
        '        var loadEl = document.getElementById("route-map-load");\n'
        '        var statusEl = document.getElementById("route-map-load-status");\n'
        '        var mapEl = document.getElementById("route-map");\n' + js + "\n"
        '        loadEl.addEventListener("click", function () {\n'
        "          loadEl.disabled = true;\n"
        '          loadEl.textContent = "Loading map…";\n'
        '          if (statusEl) statusEl.textContent = "Loading the interactive route map.";\n'
        '          var css = document.createElement("link");\n'
        '          css.rel = "stylesheet";\n'
        f'          css.href = "https://unpkg.com/maplibre-gl@{_MAP_LIB_VERSION}/dist/maplibre-gl.css";\n'
        "          document.head.appendChild(css);\n"
        '          var script = document.createElement("script");\n'
        f'          script.src = "https://unpkg.com/maplibre-gl@{_MAP_LIB_VERSION}/dist/maplibre-gl.js";\n'
        "          script.onload = function () {\n"
        "            loadEl.hidden = true;\n"
        '            if (mapEl) mapEl.textContent = "";\n'
        "            initAgencyMap();\n"
        "          };\n"
        "          script.onerror = function () {\n"
        "            loadEl.disabled = false;\n"
        '            loadEl.textContent = "Try loading the map again";\n'
        "            if (statusEl) statusEl.textContent =\n"
        '              "The map could not load. The complete route and stop data is still below.";\n'
        "          };\n"
        "          document.head.appendChild(script);\n"
        "        });\n"
        "      })();\n"
        "    </script>"
    )


def _geometry_stop_names(geometry_path: Path) -> list[str]:
    """Stop names from a geometry.geojson, in the file's order, or [] if absent.

    The names live only in the geometry artifact (not the per-day JSON), so the
    page's stop list reads them here. A missing or unreadable file is normal for a
    feed without geometry and yields an empty list, not an error."""
    try:
        gj = json.loads(geometry_path.read_text())
    except (json.JSONDecodeError, OSError):
        return []
    names: list[str] = []
    for feature in gj.get("features", []):
        props = feature.get("properties", {})
        if props.get("kind") == "stop":
            names.append(str(props.get("name", "")))
    return names


def _brush_key_attr(route: dict[str, Any]) -> str:
    """A ``data-route-key`` for rows whose route the map can draw, so the map
    script can brush a row from its line and the reverse. Undrawable routes get
    nothing: they have no line to link to."""
    if not route.get("has_shape"):
        return ""
    return f' data-route-key="{esc(str(route.get("id", "")))}"'


def _route_map_section(
    artifact: dict[str, Any],
    agency_id: str,
    stop_names: list[str] | None = None,
) -> str:
    """The per-agency route + stop map, with its always-present accessible
    equivalent.

    The map (MapLibre) is the enhancement; the conformant primary is the route
    table and stop summary built from the artifact's ``route_map`` block, reached
    by a 'Skip to route and stop data' bypass before the map. A feed with no
    drawable routes and no located stops renders nothing here.
    """
    route_map = artifact.get("route_map")
    if not isinstance(route_map, dict):
        return ""
    routes = route_map.get("routes") or []
    stop_count = int(route_map.get("stop_count") or 0)
    has_shapes = bool(route_map.get("has_shapes"))
    geo_path = route_map.get("path")
    if not routes and stop_count == 0:
        return ""

    ferry_only = artifact.get("mode_profile", {}).get("ferry_only") is True
    stop_noun = "terminal" if ferry_only else "stop"
    stop_noun_plural = "terminals" if ferry_only else "stops"

    agency_name = esc(artifact.get("agency", {}).get("name", agency_id))

    # The accessible route table: route, type, and the line color described in
    # words (never color alone). Scoped headers for screen-reader navigation.
    shown_routes = routes[:_AGENCY_MAP_ROUTE_LIST_CAP]
    hidden_route_count = max(0, len(routes) - len(shown_routes))
    drawn = [r for r in shown_routes if r.get("has_shape")]
    if routes:
        rows = "".join(
            f"<tr{_brush_key_attr(r)}>"
            f'<th scope="row">'
            f'<span class="route-swatch" style="background:#{esc(str(r.get("color", "4A4A4A")))}" '
            f'aria-hidden="true"></span>{esc(str(r.get("label", r.get("id", ""))))}'
            + (
                f' <span class="route-long">{esc(str(r.get("long")))}</span>'
                if r.get("long") and r.get("long") != r.get("label")
                else ""
            )
            + "</th>"
            f"<td>{esc(str(r.get('type_label', 'Transit line')))}</td>"
            f"<td>{esc(str(r.get('color_name', '')))}"
            + (
                ""
                if r.get("has_shape")
                else ' <span class="route-noline">(no shape in feed)</span>'
            )
            + "</td></tr>"
            for r in shown_routes
        )
        route_caption = (
            f"First {len(shown_routes):,} of {len(routes):,} routes in {agency_name}'s feed"
            if hidden_route_count
            else f"Routes in {agency_name}'s feed"
        )
        route_remainder = (
            f'<p class="fineprint">Showing {len(shown_routes):,} of {len(routes):,} routes. '
            f'The <a href="/data/artifacts/{esc(agency_id)}/latest.json">current scorecard JSON</a> '
            "contains the complete route list.</p>"
            if hidden_route_count
            else ""
        )
        route_table = (
            '<div class="table-wrap"><table class="route-table">'
            f"<caption>{route_caption}</caption>"
            '<thead><tr><th scope="col">Route</th><th scope="col">Type</th>'
            '<th scope="col">Line color</th></tr></thead>'
            f"<tbody>{rows}</tbody></table></div>{route_remainder}"
        )
    else:
        route_table = '<p class="page-lede">This feed lists no routes.</p>'

    # Keep the stop count eligible for search snippets, while the stop names stay
    # in the utility-detail boundary with the map and route table. The names form
    # the map points' text equivalent without weighing the page down by default.
    if stop_count:
        names = stop_names or []
        shown = names[:_AGENCY_MAP_STOP_LIST_CAP]
        more = stop_count - len(shown)
        stop_items = "".join(f"<li>{esc(n)}</li>" for n in shown)
        remainder = (
            f'<li class="stop-more">and {more} more (see the full list on the map '
            f'or in the <a href="/{esc(str(geo_path))}">GeoJSON</a>)</li>'
            if more > 0
            else ""
        )
        stop_summary = (
            f'<p class="map-stopcount">This feed has <strong>{stop_count}</strong> '
            f"{stop_noun if stop_count == 1 else stop_noun_plural}.</p>"
        )
        stop_details = (
            f'<details class="stop-list-wrap"><summary>List every {stop_noun}</summary>'
            f'<ul class="stop-list">{stop_items}{remainder}</ul></details>'
            if stop_items
            else ""
        )
    else:
        stop_summary = f'<p class="page-lede">This feed has no located {stop_noun_plural}.</p>'
        stop_details = ""

    # Legend: a swatch plus the route label and color word, so the legend reads
    # without relying on color. Only drawn routes carry a line on the map.
    legend = ""
    if drawn:
        items = "".join(
            f'<li><span class="map-dot" style="background:#{esc(str(r.get("color", "4A4A4A")))}"></span>'
            f"{esc(str(r.get('label', r.get('id', ''))))} "
            f'<span class="legend-note">({esc(str(r.get("color_name", "")))})</span></li>'
            for r in drawn
        )
        legend = f'<ul class="map-legend" aria-label="Route colors">{items}</ul>'

    if has_shapes:
        intro = (
            "Each route is drawn once, using the longest shape its trips follow; "
            f"{stop_noun_plural} are the dots."
        )
    elif stop_count:
        intro = f"This feed has no route shapes, so the map shows its {stop_noun_plural} only."
    else:
        intro = ""

    map_html = ""
    script = ""
    if geo_path:
        map_html = (
            f'<a class="skip-link-inline" href="#route-data">Skip to route and {stop_noun} data</a>'
            '<div class="map-load-panel">'
            '<button type="button" class="button button-secondary" id="route-map-load" '
            'aria-controls="route-map">'
            "Load interactive route map"
            "</button>"
            '<p id="route-map-load-status" class="fineprint" role="status">'
            f"The route and {stop_noun} data is ready below. Load the map only when you want "
            "the geographic view. It uses additional data.</p>"
            "</div>"
            '<div id="route-map" class="agency-map" aria-hidden="true">'
            '<p class="map-fallback">The interactive map has not loaded. '
            f"The route and {stop_noun} data below carries the same information.</p></div>"
            '<p class="fineprint">Basemap: OpenFreeMap, &copy; OpenStreetMap contributors. '
            f"Routes and {stop_noun_plural}: this "
            "agency's GTFS feed.</p>"
        )
        script = _agency_map_script(f"/{geo_path}")

    return (
        '<section aria-labelledby="map-h" class="route-map-section">'
        f'<h2 class="section-title" id="map-h">Routes and {stop_noun_plural}</h2>'
        + (f'<p class="page-lede">{intro}</p>' if intro else "")
        + stop_summary
        + "<div data-nosnippet>"
        + map_html
        + legend
        + '<div id="route-data" tabindex="-1">'
        + route_table
        + stop_details
        + "</div></div></section>"
        + script
    )


def _guided_fix_flow(artifact: dict[str, Any], agency_id: str, has_fixlog: bool) -> str:
    """The closed-loop guided fix flow (EXP-11): one compact three-step loop per
    top fix, stitching the pieces that already exist into a single per-finding
    path — (1) the plain-language finding with its /fix/<code>/ guide, (2) "Make
    the change", naming the producing tool where the feed's evidence identifies
    one, and (3)
    "Check the result", explaining that the next comparable run checks whether
    the finding is still reported.

    The boundary stays explicit: the scorecard observes the published feed; an
    action or ticket record is required to attribute a change. Empty when the
    feed has no top fixes, so an all-clear feed renders exactly as it did before
    this feature."""
    fixes = artifact.get("top_fixes", [])
    if not fixes:
        return ""
    fix_tool = detect_tool(artifact.get("feed", {}).get("static_url"))
    tool_path = esc(fix_tool.fix_path) if fix_tool else ""
    if has_fixlog:
        prove_link = (
            f' <a class="fix-guide" href="/agency/{esc(agency_id)}/fixes/">'
            "See this feed's finding-clearance log</a>."
        )
    else:
        prove_link = (
            ' <a class="fix-guide" href="/check/">Self-check a feed before you publish</a>.'
        )
    items = []
    for index, f in enumerate(fixes, start=1):
        code = str(f.get("code", ""))
        guide = _fix_guide_link(code)
        change = tool_path or (
            "Make this change in whatever tool produces your feed, then re-export."
        )
        # The card above already states the requested change; name it by its
        # card instead of printing the sentence again. A fix without a safe
        # code has no card anchor, so its own text stays.
        safe_code = _safe_finding_code(code)
        name = (
            f'<a href="#finding-{esc(safe_code)}">Fix {index:02d}</a>'
            if safe_code
            else esc(f.get("fix", ""))
        )
        items.append(
            f'<li class="fixloop-item"><p class="fixloop-name">{name}{guide}</p>'
            f'<p class="fixloop-step"><strong>Make the change.</strong> {change}</p>'
            f'<p class="fixloop-step"><strong>Check the result.</strong> The next scorecard '
            "run checks this finding again. If a comparable check no longer reports it, "
            "the feed's clearance log records that result. This confirms feed state, not "
            "who made the change."
            f"{prove_link}</p></li>"
        )
    return (
        '<details class="fixloop">'
        "<summary>How to make and check these changes</summary>"
        '<p class="fixloop-lede"><strong>Check the result on the published feed.</strong> '
        "Read the guide, make the change in your tool, and use the next comparable run to "
        "see whether the finding is still reported. Only an action or ticket record can "
        "attribute who made the change.</p>"
        f'<ol class="fixloop-list">{"".join(items)}</ol></details>'
    )


def _rider_impact_section(artifact: dict[str, Any]) -> str:
    """Summarize rider-visible data already present in an artifact.

    This is deliberately a closed, presentation-only disclosure after the
    agency fix list. It does not add a rider score or infer service quality from
    feed quality. Unknown and older artifact shapes stay neutral rather than
    being treated as a gap.
    """

    schedule = _rider_schedule_text(
        _artifact_category(artifact, "freshness"), artifact.get("snapshot_date")
    )
    completeness = _artifact_category(artifact, "completeness")
    from .mode_language import boarding_place_noun

    accessibility = _rider_accessibility_text(
        completeness,
        boarding_place_noun(artifact),
        boarding_place_noun(artifact, plural=True),
        "vessels" if boarding_place_noun(artifact) == "terminal" else "vehicles",
    )
    fare = _rider_fare_text(completeness)
    live = _rider_live_text(_artifact_category(artifact, "realtime"))
    rows = (
        f"<dt>Schedule visibility</dt><dd>{schedule}</dd>"
        f"<dt>Published accessibility data</dt><dd>{accessibility}</dd>"
        f"<dt>Fare information</dt><dd>{fare}</dd>"
        f"<dt>Realtime information</dt><dd>{live}</dd>"
    )
    return (
        '<details class="rider-impact" id="rider-impact">'
        "<summary>Rider view: what this feed publishes</summary>"
        '<p class="rider-impact-intro">A quick read of rider-facing information in this feed.</p>'
        f"<dl>{rows}</dl>"
        '<p class="rider-impact-boundary"><strong>Important:</strong> This does not rate service '
        "reliability. Riders should confirm current service alerts, fares, and accessibility "
        "accommodations with the transit operator before traveling.</p></details>"
    )


def _ferry_enum_text(profile: dict[str, Any], subject: str, field: str) -> str:
    """Explain a ferry enum while keeping blank/0 values explicitly unknown."""
    total = int(profile.get("total_count") or 0)
    stated = int(profile.get("stated_count") or 0)
    allowed = int(profile.get("allowed_count") or 0)
    if total == 0:
        return f"No {subject} were available to measure in this snapshot."
    if stated == 0:
        return f"Unknown: none of the {total:,} {subject} publish {field}."
    stated_label = _numeric_percent(profile.get("stated_pct"))
    allowed_label = _numeric_percent(profile.get("allowed_pct"))
    return (
        f"{_plain_number(stated_label or 0.0)}% of {subject} publish a value; "
        f"{_plain_number(allowed_label or 0.0)}% of all {subject} explicitly say allowed "
        f"({allowed:,} of {total:,}). Unstated values remain unknown."
    )


def _ferry_profile_section(artifact: dict[str, Any]) -> str:
    """Render the ungraded ferry subset without extending the scoring rubric."""
    profile = artifact.get("ferry_profile")
    if not isinstance(profile, dict) or profile.get("measured") is not True:
        return ""

    hierarchy = profile.get("terminal_hierarchy", {})
    hierarchy = hierarchy if isinstance(hierarchy, dict) else {}
    boarding = int(hierarchy.get("boarding_location_count") or 0)
    parented = int(hierarchy.get("parented_boarding_location_count") or 0)
    stations = int(hierarchy.get("referenced_station_count") or 0)
    if boarding == 0:
        hierarchy_text = "No ferry boarding locations were available to measure."
    elif parented == 0:
        hierarchy_text = (
            f"{boarding:,} ferry boarding locations; no parent-station hierarchy is published."
        )
    else:
        hierarchy_text = (
            f"{boarding:,} ferry boarding locations; {parented:,} link to "
            f"{stations:,} referenced station record{'s' if stations != 1 else ''}."
        )

    stop_access = profile.get("stop_access", {})
    stop_access = stop_access if isinstance(stop_access, dict) else {}
    eligible = int(stop_access.get("eligible_terminal_count") or 0)
    access_stated = int(stop_access.get("stated_count") or 0)
    if eligible == 0:
        access_text = (
            "Not applicable: no ferry boarding location is linked to a parent station, "
            "so stop_access is not permitted here."
        )
    elif access_stated == 0:
        access_text = (
            f"Unknown: none of the {eligible:,} eligible child terminal locations publish "
            "stop_access."
        )
    else:
        direct = int(stop_access.get("direct_count") or 0)
        through = int(stop_access.get("through_station_count") or 0)
        access_pct = _numeric_percent(stop_access.get("stated_pct"))
        access_text = (
            f"{_plain_number(access_pct or 0.0)}% of eligible child terminal "
            f"locations publish access: {direct:,} direct from the street network and "
            f"{through:,} through the station or its pathways."
        )

    accessibility = profile.get("accessibility", {})
    accessibility = accessibility if isinstance(accessibility, dict) else {}
    terminal_access = accessibility.get("terminals", {})
    trip_access = accessibility.get("trips", {})
    terminal_access = terminal_access if isinstance(terminal_access, dict) else {}
    trip_access = trip_access if isinstance(trip_access, dict) else {}
    accessibility_text = (
        _ferry_enum_text(terminal_access, "ferry boarding locations", "wheelchair_boarding")
        + " "
        + _ferry_enum_text(trip_access, "ferry trips", "wheelchair_accessible")
        + " This reports published values, not verified physical usability."
    )

    bikes = profile.get("bikes", {})
    cars = profile.get("cars", {})
    bikes = bikes if isinstance(bikes, dict) else {}
    cars = cars if isinstance(cars, dict) else {}

    fares = profile.get("fares", {})
    fares = fares if isinstance(fares, dict) else {}
    model = str(fares.get("model") or "none")
    if fares.get("fare_free") is True:
        fares_text = "Whole feed: the service is curated as fare-free."
    elif fares.get("applied") is True:
        label = {"legacy": "GTFS Fares v1", "v2": "GTFS Fares v2"}.get(model, model)
        fares_text = f"Whole feed: applied fare data is published using {label}."
    elif model == "v2":
        fares_text = (
            "Whole feed: Fares v2 products are present, but no leg rules apply them to trips."
        )
    else:
        fares_text = (
            "Whole feed: no applied fare data is published. This is not evidence that ferry "
            "service is free."
        )

    realtime = profile.get("realtime", {})
    realtime = realtime if isinstance(realtime, dict) else {}
    kinds = realtime.get("configured_kinds", [])
    kinds = kinds if isinstance(kinds, list) else []
    kind_labels = {
        "trip_updates": "Trip Updates",
        "vehicle_positions": "Vehicle Positions",
        "service_alerts": "Service Alerts",
    }
    realtime_text = (
        "Whole feed: configured GTFS-Realtime endpoints are "
        + ", ".join(kind_labels.get(str(kind), str(kind).replace("_", " ")) for kind in kinds)
        + "."
        if kinds
        else "Whole feed: no GTFS-Realtime endpoints are configured in this scorecard."
    )

    items = [
        (
            "Ferry service",
            f"{int(profile.get('route_count') or 0):,} routes · {int(profile.get('trip_count') or 0):,} trips",
        ),
        ("Terminal structure", hierarchy_text),
        ("Terminal access", access_text),
        ("Published accessibility", accessibility_text),
        ("Bicycles", _ferry_enum_text(bikes, "ferry trips", "bikes_allowed")),
        ("Cars", _ferry_enum_text(cars, "ferry trips", "cars_allowed")),
        ("Fares", fares_text),
        ("Realtime", realtime_text),
    ]
    cards = "".join(
        f"<div><dt>{esc(label)}</dt><dd>{esc(value)}</dd></div>" for label, value in items
    )
    return (
        '<section class="feed-details ferry-profile" aria-labelledby="ferry-profile-h">'
        '<p class="ferry-profile-kicker">Ungraded capability read</p>'
        '<h2 class="section-title" id="ferry-profile-h">Ferry data profile</h2>'
        '<p class="page-lede">A ferry-specific view of what this GTFS feed publishes. '
        "Schedule measurements use ferry routes and trips only; fare and realtime facts are "
        "labeled as whole-feed. Unknown values are not treated as no.</p>"
        f'<dl class="ferry-profile-grid">{cards}</dl>'
        '<p class="fineprint">Descriptive only. This profile does not change the grade or '
        "verify vessels, terminal facilities, vehicle carriage, fares, or accessibility in "
        'the real world. Field meanings follow the <a href="https://gtfs.org/documentation/'
        'schedule/reference/">GTFS Schedule reference</a>.</p></section>'
    )


def _artifact_category(artifact: dict[str, Any], name: str) -> dict[str, Any]:
    categories = artifact.get("categories", {})
    category = categories.get(name, {}) if isinstance(categories, dict) else {}
    return category if isinstance(category, dict) else {}


def _measured_details(category: dict[str, Any]) -> dict[str, Any]:
    details = category.get("details", {})
    return details if category.get("status") == "measured" and isinstance(details, dict) else {}


def _rider_schedule_text(freshness: dict[str, Any], snapshot_date: Any = None) -> str:
    fresh_details = freshness.get("details", {})
    fresh_details = fresh_details if isinstance(fresh_details, dict) else {}
    days = (
        _numeric_percent(fresh_details.get("days_until_expiry"))
        if freshness.get("status") == "measured"
        else None
    )
    if days is None:
        return "Schedule visibility is not known from this scorecard."
    if resolve_service_horizon_status(fresh_details, snapshot_date) == "unusually_distant":
        end = fresh_details.get("effective_expiry_date")
        through = f" through {esc(str(end))}" if end else " to an unusually distant date"
        return (
            f"The feed states that service is published{through}. This may be intentional "
            "or a placeholder; confirm current service with the transit operator."
        )
    if days > 0:
        return f"The feed's last published service date is in {_plain_number(days)} days."
    if days == 0:
        return "The feed's last published service date is today."
    return f"The feed's last published service date was {_plain_number(abs(days))} days ago."


def _rider_accessibility_text(
    completeness: dict[str, Any],
    place: str = "stop",
    places: str = "stops",
    vehicles: str = "vehicles",
) -> str:
    comp_details = _measured_details(completeness)
    access = comp_details.get("accessibility", {})
    access = access if isinstance(access, dict) else {}
    stops = _numeric_percent(
        access.get("stops_stated_pct", comp_details.get("wheelchair_boarding_pct"))
    )
    trips = _numeric_percent(
        access.get("trips_stated_pct", comp_details.get("wheelchair_accessible_pct"))
    )
    if stops is not None and trips is not None:
        text = (
            f"Accessibility information is stated for {_plain_number(stops)}% of {places} and "
            f"{_plain_number(trips)}% of trips."
        )
    elif stops is not None:
        text = (
            f"Accessibility information is stated for {_plain_number(stops)}% of {places}; "
            "trip coverage is not known."
        )
    elif trips is not None:
        text = (
            f"Accessibility information is stated for {_plain_number(trips)}% of trips; "
            f"{place.capitalize()} coverage is not known."
        )
    else:
        text = "Published accessibility-data coverage is not known from this scorecard."
    return text + (
        f" This measures published data, not whether {places} or {vehicles} are physically usable."
    )


def _rider_fare_text(completeness: dict[str, Any]) -> str:
    comp_details = _measured_details(completeness)
    fare_free = comp_details.get("fare_free")
    has_fares = comp_details.get("has_fares")
    fares = comp_details.get("fares", {})
    fares = fares if isinstance(fares, dict) else {}
    if fare_free is True:
        return "The feed marks this service as fare-free."
    if has_fares is True:
        model = fares.get("model")
        model_label = (
            {"legacy": "GTFS Fares v1", "v2": "GTFS Fares v2"}.get(model)
            if isinstance(model, str)
            else None
        )
        if model_label is None and isinstance(model, str) and model:
            model_label = model
        return (
            f"Fare information is published using {esc(model_label)}."
            if model_label
            else "Fare information is published in the feed."
        )
    if has_fares is False and fare_free is False:
        return "No fare information is published in the feed."
    return "Fare-information availability is not known from this scorecard."


def _rider_live_text(realtime: dict[str, Any]) -> str:
    rt_details = realtime.get("details", {})
    rt_details = rt_details if isinstance(rt_details, dict) else {}
    coverage = (
        _numeric_percent(rt_details.get("coverage_pct"))
        if realtime.get("status") == "measured"
        else None
    )
    reachable = _numeric_percent(rt_details.get("kinds_reachable"))
    if coverage is not None:
        return (
            f"Live-arrival data covered {_plain_number(coverage)}% of scheduled trips "
            "in the sampled window."
        )
    if realtime.get("status") == "measured" and reachable is not None and reachable > 0:
        return "One or more realtime feeds were reachable; live-arrival coverage is not known."
    if realtime.get("status") == "measured" and reachable == 0:
        return "No realtime feed was reachable during sampling."
    return "Realtime-feed availability and live-arrival coverage are not known from this scorecard."


def _plain_number(value: float) -> str:
    """A stable, compact number for static/interactive disclosure parity."""
    rounded = round(value, 1)
    return str(int(rounded)) if rounded.is_integer() else f"{rounded:.1f}"


def _load_effort_bands() -> dict[str, str]:
    """Code -> empirical clearance-timing band, from the calibration file.

    Only codes that clear the sample floor get an entry (band_text returns None
    below it). A missing or unreadable file yields an empty mapping, which is
    the gate that keeps calibration purely additive: no file, no bands, output
    unchanged (so golden fixtures without one stay byte-identical)."""
    from .effort_calibration import band_text

    path = _repo_root() / "data" / "effort-calibration.json"
    try:
        data = json.loads(path.read_text())
    except (FileNotFoundError, ValueError, OSError):
        return {}
    codes = data.get("codes", {}) if isinstance(data, dict) else {}
    bands: dict[str, str] = {}
    for code, stats in sorted(codes.items()):
        if isinstance(stats, dict) and (text := band_text(stats)):
            bands[str(code)] = text
    return bands


def _effort_band_html(code: str, effort_bands: dict[str, str] | None) -> str:
    """Empirical clearance timing for a notice code, or '' when none applies.

    Additive by design: the hand-authored hint always renders first, and this
    appends a causally neutral timing band only when the corpus has enough
    compatible closed episodes for this code (effort_calibration.band_text)
    and the calibration file exists. Absent file -> empty mapping -> no change,
    so goldens rendered without calibration stay byte-identical."""
    band = (effort_bands or {}).get(str(code))
    return f'<p class="effort-band">{esc(band)}</p>' if band else ""


def _location_label(record: dict[str, Any] | None) -> str:
    """Human location label from the portable directory contract.

    Existing U.S. pages keep their familiar state-only label. Everywhere else
    includes the country so names such as Georgia, Victoria, and England are
    not presented without geographic context.
    """
    row = record or {}
    country = str(row.get("country") or "US").strip().upper()
    subdivision = str(row.get("subdivision_name") or "").strip()
    legacy_state = str(row.get("state") or "").strip()
    if country == "US":
        return subdivision or legacy_state
    country_label = country_name(country, country)
    if subdivision:
        return f"{subdivision}, {country_label}"
    return country_label or legacy_state


@dataclass(frozen=True)
class AgencySeoMetadata:
    """Unique search metadata planned for one published feed record.

    ``identity`` is the title's agency stem (name plus its location or feed
    qualifier), kept so derived pages such as the clearance log can reuse the
    corpus-unique identity without parsing the title back apart.
    """

    title: str
    description: str
    dataset_name: str
    identity: str = ""
    #: The inputs the title was fitted from, kept so a derived page can refit
    #: its own title with the same rules when its suffix does not fit beside
    #: ``identity``.
    agency_name: str = ""
    location_label: str = ""
    disambiguator: str = ""
    #: The clearance log's (title, identity), planned corpus-wide so that it is
    #: as unique as ``title``. Empty when the metadata was not planned.
    clearance_title: str = ""
    clearance_identity: str = ""


def _ellipsize(value: str, limit: int) -> str:
    """Fit human text within ``limit`` without cutting a trailing separator."""
    if len(value) <= limit:
        return value
    if limit <= 1:
        return "…"[:limit]
    return value[: limit - 1].rstrip(" ,-/;:") + "…"


def _ellipsize_words(value: str, limit: int) -> str:
    """Like ``_ellipsize``, but end on a whole word when that keeps most of it.

    A search result that reads "San Francisco Municipal Tr…" spends its last
    characters on a fragment nobody searched for.
    """
    if len(value) <= limit:
        return value
    cut = value[: max(0, limit - 1)]
    space = cut.rfind(" ")
    if space >= limit // 2:
        cut = cut[:space]
    return cut.rstrip(" ,-/;:(") + "…"


def _seo_location_label(location_label: str, limit: int) -> str:
    """Keep a useful location within a metadata budget."""
    if len(location_label) <= limit:
        return location_label
    country = location_label.rsplit(",", 1)[-1].strip()
    if country and len(country) <= limit:
        return country
    return _ellipsize(location_label, limit)


_TRAILING_PARENTHETICAL = re.compile(r"^(?P<outer>.*\S)\s*\((?P<inner>[^()]+)\)$")


def _agency_name_forms(agency_name: str) -> list[str]:
    """Shorter forms an agency name already carries, best first, or [].

    Registry names often end in a parenthetical: the form riders search
    ("San Francisco Municipal Transportation Agency (SFMTA - Muni)"), a parent
    body ("Orbus (Otago Regional Council)"), or a native-script name
    ("Nagi Town Bus (なぎバス)"). When the full name cannot fit a title, one of
    its own parts is a truer fit than a name cut partway through a word.
    Nothing is invented: a name without a trailing parenthetical has no
    shorter form. The parenthetical comes first only when it is the shorter
    part and is written in Latin letters, as an acronym or nickname is.
    """
    match = _TRAILING_PARENTHETICAL.match(agency_name.strip())
    if not match:
        return []
    outer = match.group("outer").strip()
    inner = match.group("inner").strip()
    forms = [outer] if len(outer) >= 2 else []
    if len(inner) >= 2 and any("a" <= ch.lower() <= "z" for ch in inner):
        if len(inner) < len(outer):
            forms.insert(0, inner)
        else:
            forms.append(inner)
    return forms


def _agency_short_name(agency_name: str) -> str:
    """The best shorter form of an agency name, or '' when it has none."""
    forms = _agency_name_forms(agency_name)
    return forms[0] if forms else ""


#: The title says what the searcher's query names (the agency's GTFS feed) and
#: what the page holds about it. It never carries the grade: a title is the
#: page's stable identity, and a grade in it would go stale between crawls.
_TITLE_SUFFIXES = (
    " GTFS feed: quality report and fixes",
    " GTFS feed quality report",
    " GTFS feed quality",
)
_TITLE_MAX = 60
_DESC_MAX = 155

#: ADR 0078, a Search Console test that starts the day it deploys: the title and description
#: name the source feed URL the page links, because the queries that reach
#: agency pages are "<agency> gtfs", the feed's own URL, and "official". Half
#: the agency pages get this copy and the other half keep the copy above, so
#: the two halves can be compared at 28 and 56 days. The words name only what
#: the page shows: the source feed link, the grade and the fixes. A title still
#: never carries the grade itself. The last resort is the control's own.
_SOURCE_TITLE_SUFFIXES = (
    " GTFS feed: source URL, grade and fixes",
    " GTFS feed: URL, grade, fixes",
    " GTFS feed URL and grade",
    " GTFS feed quality",
)
#: Changing the salt reshuffles the halves, which ends the test. Leave it.
_SOURCE_TITLE_TEST_SALT: Final = "agency-source-title-test-2026-11"


def source_title_test_arm(agency_id: str) -> bool:
    """True when ``agency_id`` is in the half that gets the source-feed copy.

    The split is a hash of the id, so it is the same on every render and on
    every machine, needs no list to keep, and places a new agency without
    moving any other. Being in this half is necessary but not enough: the
    page must also link a source feed and show a grade
    (``_source_title_test_ids``).
    """
    digest = hashlib.sha256(f"{_SOURCE_TITLE_TEST_SALT}:{agency_id}".encode()).digest()
    return digest[0] % 2 == 0


def _seo_grade_facts(artifact: dict[str, Any] | None) -> tuple[str, str, str] | None:
    """(grade, score, checked date) exactly as the agency page shows them, or None.

    The description repeats the page's own headline numbers, dated, so a result
    never states a grade the page does not. Anything missing or malformed
    yields None and the description simply carries no grade; it never falls
    back to a zero or a placeholder.
    """
    if not isinstance(artifact, dict):
        return None
    overall = artifact.get("overall")
    if not isinstance(overall, dict):
        return None
    grade = overall.get("grade")
    score = overall.get("score")
    checked = artifact.get("snapshot_date")
    if not (isinstance(grade, str) and grade in {"A", "B", "C", "D", "F"}):
        return None
    if isinstance(score, bool) or not isinstance(score, (int, float)):
        return None
    if not (0 <= float(score) <= 100):
        return None
    if not (isinstance(checked, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", checked)):
        return None
    # A partial grade (rubric 1.5) carries its qualifier into the snippet too,
    # so a search result never states it as a full grade.
    return qualified_grade(grade, grade_qualifier(artifact)), str(score), checked


def _agency_title(
    agency_name: str,
    location_label: str,
    disambiguator: str,
    suffixes: tuple[str, ...] = _TITLE_SUFFIXES,
) -> tuple[str, str]:
    """Return (title, identity) for an agency page within the title budget.

    First fit wins, in this order of what matters most to a searcher: the
    whole agency name, then its location, then the descriptive suffix. So a
    long name drops its location and shortens the suffix before it is ever
    cut; next it tries the shorter forms the name itself carries; only then
    is it cut, on a word boundary. A feed disambiguator, when the planner
    needed one, is identity and is never dropped.

    ``suffixes`` lets a derived page (the clearance log) fit its own suffix
    with exactly these rules. The result always fits: the last resort cuts
    the name to whatever the qualifier and the shortest suffix leave.
    """
    if disambiguator:
        qualifiers = [f" [{_ellipsize(disambiguator, 20)}]"]
    else:
        location = _seo_location_label(location_label, 25)
        qualifiers = [f" ({location})", ""] if location else [""]
    names = [agency_name]
    for form in _agency_name_forms(agency_name):
        if form.casefold() not in {name.casefold() for name in names}:
            names.append(form)
    for name in names:
        for qualifier in qualifiers:
            for suffix in suffixes:
                identity = f"{name}{qualifier}"
                if len(identity) + len(suffix) <= _TITLE_MAX:
                    return f"{identity}{suffix}", identity
    qualifier = qualifiers[-1]
    suffix = suffixes[-1]
    budget = max(1, _TITLE_MAX - len(qualifier) - len(suffix))
    identity = f"{_ellipsize_words(agency_name, budget)}{qualifier}"
    return f"{identity}{suffix}", identity


def _agency_seo_metadata(
    agency_name: str,
    *,
    location_label: str = "",
    rt_measured: bool = False,
    disambiguator: str = "",
    grade_facts: tuple[str, str, str] | None = None,
    source_feed_copy: bool = False,
) -> AgencySeoMetadata:
    """Build bounded metadata while keeping any disambiguator visible.

    ``grade_facts`` comes from ``_seo_grade_facts``; when it is None the
    description describes the report without stating any grade.
    ``source_feed_copy`` selects the ADR 0078 test copy, which names the
    source feed URL. It applies only with a grade, since its title says
    "grade"; the caller decides whether the page links a source feed.
    """
    source_copy = source_feed_copy and grade_facts is not None
    title, identity = _agency_title(
        agency_name,
        location_label,
        disambiguator,
        _SOURCE_TITLE_SUFFIXES if source_copy else _TITLE_SUFFIXES,
    )

    contents = (
        "validator findings, service dates, rider information, realtime, and fixes."
        if rt_measured
        else "validator findings, service dates, rider information, and fixes."
    )
    source_contents = (
        "Source feed URL, validator findings, service dates, realtime and fixes."
        if rt_measured
        else "Source feed URL, validator findings, service dates and fixes."
    )
    desc_disambiguator = _ellipsize(disambiguator, 24)
    identity_suffix = f" [{desc_disambiguator}]" if desc_disambiguator else ""
    desc_location = _seo_location_label(location_label, 35)
    location_suffix = f" ({desc_location})" if desc_location else ""
    if grade_facts is not None:
        grade, score, checked = grade_facts
        lead = f" GTFS feed: grade {grade}, {score} of 100, checked {checked}. "
        first_tail = source_contents if source_copy else f"See {contents}"
        tails = [first_tail, "See the findings and fixes."]
    else:
        lead = " GTFS feed quality report: "
        tails = [contents, "findings and fixes."]
    description = ""
    # The test copy's longer tail is used only beside the whole name, so the
    # test never cuts a name the control shows whole; a name too long for it
    # takes the short tail.
    name_floor = len(agency_name) if source_copy else min(len(agency_name), 24)
    for tail in tails:
        fixed = len(identity_suffix) + len(location_suffix) + len(lead) + len(tail)
        max_desc_name = _DESC_MAX - fixed
        if max_desc_name >= name_floor or tail is tails[-1]:
            desc_name = _ellipsize_words(agency_name, max(1, max_desc_name))
            description = f"{desc_name}{identity_suffix}{location_suffix}{lead}{tail}"
            break

    dataset_context = ", ".join(value for value in (location_label, disambiguator) if value)
    dataset_name = (
        f"{agency_name} ({dataset_context}) GTFS data quality report"
        if dataset_context
        else f"{agency_name} GTFS data quality report"
    )
    if len(title) > _TITLE_MAX or len(description) > _DESC_MAX:
        raise ValueError(f"agency SEO metadata exceeds its length budget for {agency_name!r}")
    return AgencySeoMetadata(
        title,
        description,
        dataset_name,
        identity,
        agency_name=agency_name,
        location_label=location_label,
        disambiguator=disambiguator,
    )


def _derived_page_title(metadata: AgencySeoMetadata, suffix: str) -> tuple[str, str]:
    """Return (title, identity) for a page derived from an agency page.

    The planned identity is reused verbatim when the derived suffix fits
    beside it, so the derived title stays as corpus-unique as the agency
    page's. When it does not fit (the agency title chose a shorter report
    suffix to keep a long name whole), the title is refitted from the same
    inputs with the same rules as the agency page: the full name first, then
    its location, then its own shorter form, then a word-boundary cut. A
    feed disambiguator survives every step. This never raises: one long
    agency name must not stop the rest of the site from rendering.
    """
    identity = metadata.identity
    if identity and len(identity) + len(suffix) <= _TITLE_MAX:
        return f"{identity}{suffix}", identity
    name = metadata.agency_name or identity
    return _agency_title(name, metadata.location_label, metadata.disambiguator, (suffix,))


def _metadata_collision_components(
    planned: dict[str, AgencySeoMetadata],
) -> list[set[str]]:
    """Return connected groups that collide on any indexable metadata field."""
    parent = {agency_id: agency_id for agency_id in planned}

    def find(agency_id: str) -> str:
        while parent[agency_id] != agency_id:
            parent[agency_id] = parent[parent[agency_id]]
            agency_id = parent[agency_id]
        return agency_id

    def union(left: str, right: str) -> None:
        left_root, right_root = find(left), find(right)
        if left_root != right_root:
            parent[right_root] = left_root

    for field in ("title", "description", "dataset_name"):
        seen: dict[str, str] = {}
        for agency_id, metadata in planned.items():
            value = str(getattr(metadata, field)).casefold()
            if value in seen:
                union(agency_id, seen[value])
            else:
                seen[value] = agency_id

    groups: dict[str, set[str]] = {}
    for agency_id in planned:
        groups.setdefault(find(agency_id), set()).add(agency_id)
    return [group for group in groups.values() if len(group) > 1]


@dataclass(frozen=True)
class SearchIntentCopy:
    """Hand-written search copy for one agency page, chosen from real queries.

    ``identity`` + ``suffix`` is the title. ``lead`` opens the description and
    ``tail`` closes it; the page's own dated grade goes between them exactly
    as ``_agency_seo_metadata`` writes it, or is left out when the page has
    none. Every word must be something the agency page itself shows. An entry
    with an empty ``identity`` and ``suffix`` keeps the generated title and
    replaces only the description.
    """

    identity: str
    suffix: str
    lead: str
    tail: str


#: Search Console, 90 days to 2026-10-29: these pages ranked between 3 and 15
#: with almost no clicks, and the queries that reached them name something
#: the generated copy did not. JGP Niš is searched in Latin letters ("jgp
#: nis") while its title was Cyrillic only. The others are searched as
#: "<agency> gtfs", sometimes with "download", "official", or the feed's own
#: URL: people looking for the feed itself, which every agency page links as
#: its source feed. A few also fix a doubled word the generator produced
#: ("FlixBus (Norway) (Norway)", "national GTFS GTFS") or a name cut mid-way.
#: A record missing from the corpus is ignored, and copy that does not fit
#: the length budget or collides with another page falls back to the
#: generated metadata (see ``_apply_search_intent``).
_SEARCH_INTENT_COPY: dict[str, SearchIntentCopy] = {
    "jgp-nis": SearchIntentCopy(
        "JGP Niš (Јавни градски превоз Ниш)",
        " GTFS feed quality report",
        "JGP Niš (the Niš city network, Serbia) GTFS feed",
        "See the source feed, service dates and fixes.",
    ),
    "lpp-ljubljana": SearchIntentCopy(
        "LPP Ljubljana",
        " GTFS feed: download link and quality report",
        "Ljubljanski potniški promet (LPP), Ljubljana, Slovenia, GTFS feed",
        "See the feed download link and fixes.",
    ),
    "caltrain": SearchIntentCopy(
        "Caltrain",
        " GTFS feed: source URL, realtime access, quality",
        "Caltrain (California) GTFS feed",
        "See the source feed URL, realtime access, service dates and fixes.",
    ),
    "amtrak": SearchIntentCopy(
        "Amtrak",
        " GTFS feed: source URL and quality report",
        "Amtrak GTFS feed",
        "See the source feed URL, service dates, validator findings and fixes.",
    ),
    "metra-2854": SearchIntentCopy(
        "Metra (Illinois)",
        " GTFS feed: source URL and quality report",
        "Metra (Illinois) GTFS feed",
        "See the source feed URL, validator findings and fixes.",
    ),
    "israel-mot-national": SearchIntentCopy(
        "Israel national",
        " GTFS feed: source URL and quality report",
        "Israel Ministry of Transport national GTFS feed",
        "See the source feed URL, validator findings and fixes.",
    ),
    "flixbus-norway": SearchIntentCopy(
        "FlixBus (Norway)",
        " GTFS feed: source URL and quality report",
        "FlixBus (Norway) GTFS feed",
        "See the source feed URL, validator findings and fixes.",
    ),
    "fr-pan-81653": SearchIntentCopy(
        "Trenitalia France",
        " GTFS feed: source URL and quality report",
        "Réseau national Trenitalia France GTFS feed",
        "See the source feed URL, validator findings and fixes.",
    ),
    "mwasalat-oman": SearchIntentCopy(
        "Mwasalat (Oman National Transport Company)",
        " GTFS feed quality",
        "Mwasalat (Oman National Transport Company) GTFS feed",
        "See the source feed URL, service dates and fixes.",
    ),
    # Search Console, 2026-11-20: "pid gtfs" reached this page at position 4.8
    # with no clicks, under a Czech-only title.
    "pid-prague": SearchIntentCopy(
        "PID Prague",
        " GTFS feed: source URL and quality report",
        "Prague Integrated Transport (PID), Czechia, GTFS feed",
        "See the source feed URL, validator findings and fixes.",
    ),
    # "go transit gtfs" ranked the /fixes/ log instead of the main page.
    "go-transit-metrolinx": SearchIntentCopy(
        "GO Transit",
        " GTFS feed: source URL and quality report",
        "GO Transit (Metrolinx, Ontario) GTFS feed",
        "See the source feed URL, validator findings and fixes.",
    ),
    # Description only: the generated title is fine, but the generated
    # description cut the name to "Greensboro Transit…".
    "greensboro-transit-authority-gta": SearchIntentCopy(
        "",
        "",
        "Greensboro Transit Authority (GTA) GTFS feed",
        "See fixes.",
    ),
}


def _apply_search_intent(
    agency_id: str,
    metadata: AgencySeoMetadata,
    grade_facts: tuple[str, str, str] | None,
) -> AgencySeoMetadata:
    """Swap in the hand-written copy for ``agency_id`` when it fits the budget.

    The grade clause is the same one the generated description carries, so a
    result never states a grade the page does not. Copy that cannot fit is
    dropped, not cut: the generated metadata is always a safe fallback.
    """
    copy = _SEARCH_INTENT_COPY.get(agency_id)
    if copy is None:
        return metadata
    if copy.identity or copy.suffix:
        title, identity = f"{copy.identity}{copy.suffix}", copy.identity
    else:
        title, identity = metadata.title, metadata.identity
    if not 15 <= len(title) <= _TITLE_MAX:
        return metadata
    if grade_facts is not None:
        grade, score, checked = grade_facts
        candidates = [
            f"{copy.lead}: grade {grade}, {score} of 100, checked {checked}. {copy.tail}",
            f"{copy.lead}: grade {grade}, {score} of 100, checked {checked}.",
        ]
    else:
        candidates = [f"{copy.lead} quality report. {copy.tail}"]
    description = next((d for d in candidates if 50 <= len(d) <= _DESC_MAX), "")
    if not description:
        return metadata
    return replace(metadata, title=title, description=description, identity=identity)


def _source_title_test_ids(
    agency_ids: Iterable[str],
    artifacts_by_id: dict[str, dict[str, Any]],
    source_shown: Collection[str],
) -> frozenset[str]:
    """The agency pages that carry the ADR 0078 source-feed copy.

    A page qualifies when its id falls in the test half, it renders a "Source
    feed" link (``source_shown``: a redacted, authenticated or withheld URL
    renders none), and it shows a grade. The hand-written search-intent pages
    are left out of both halves: their copy is already chosen, and their
    generated fallback keeps the control wording.
    """
    return frozenset(
        agency_id
        for agency_id in agency_ids
        if source_title_test_arm(agency_id)
        and agency_id in source_shown
        and agency_id not in _SEARCH_INTENT_COPY
        and _seo_grade_facts(artifacts_by_id.get(agency_id)) is not None
    )


def _plan_agency_seo_metadata(
    records: list[dict[str, Any]],
    artifacts_by_id: dict[str, dict[str, Any]],
    registry_by_id: dict[str, Agency],
    source_shown: Collection[str] = frozenset(),
) -> dict[str, AgencySeoMetadata]:
    """Plan unique titles, descriptions, and Dataset names for the corpus.

    ``source_shown`` names the agency pages that render a "Source feed" link;
    only those can carry the ADR 0078 test copy. Empty means none do. The
    test copy is applied last (``_apply_source_title_test``), so every page in
    the control half is exactly what it would be without the test.
    """
    planned: dict[str, AgencySeoMetadata] = {}
    record_by_id = {str(record["id"]): record for record in records}
    for agency_id, record in record_by_id.items():
        artifact = artifacts_by_id[agency_id]
        grade_facts = _seo_grade_facts(artifact)
        planned[agency_id] = _apply_search_intent(
            agency_id,
            _agency_seo_metadata(
                str(record.get("name") or agency_id),
                location_label=_location_label(record),
                rt_measured=(
                    artifact.get("categories", {}).get("realtime", {}).get("status") == "measured"
                ),
                grade_facts=grade_facts,
            ),
            grade_facts,
        )

    for group in _metadata_collision_components(planned):
        agencies = [registry_by_id.get(agency_id) for agency_id in sorted(group)]
        variants = [agency.feed_variant.strip() if agency else "" for agency in agencies]
        mdb_ids = [
            normalized_mdb_id(agency.mdb_id) if agency and agency.mdb_id else ""
            for agency in agencies
        ]
        if all(variants) and len({value.casefold() for value in variants}) == len(group):
            qualifiers = dict(zip(sorted(group), variants, strict=True))
        elif all(mdb_ids) and len(set(mdb_ids)) == len(group):
            qualifiers = {
                agency_id: f"MDB {mdb_id.removeprefix('mdb-')}"
                for agency_id, mdb_id in zip(sorted(group), mdb_ids, strict=True)
            }
        else:
            qualifiers = {
                agency_id: f"record {hashlib.sha256(agency_id.encode()).hexdigest()[:8]}"
                for agency_id in group
            }
        for agency_id in group:
            record = record_by_id[agency_id]
            artifact = artifacts_by_id[agency_id]
            planned[agency_id] = _agency_seo_metadata(
                str(record.get("name") or agency_id),
                location_label=_location_label(record),
                rt_measured=(
                    artifact.get("categories", {}).get("realtime", {}).get("status") == "measured"
                ),
                grade_facts=_seo_grade_facts(artifact),
                disambiguator=qualifiers[agency_id],
            )

    remaining = _metadata_collision_components(planned)
    for group in remaining:
        for agency_id in group:
            record = record_by_id[agency_id]
            artifact = artifacts_by_id[agency_id]
            planned[agency_id] = _agency_seo_metadata(
                str(record.get("name") or agency_id),
                location_label=_location_label(record),
                rt_measured=(
                    artifact.get("categories", {}).get("realtime", {}).get("status") == "measured"
                ),
                grade_facts=_seo_grade_facts(artifact),
                disambiguator=(f"record {hashlib.sha256(agency_id.encode()).hexdigest()[:8]}"),
            )

    remaining = _metadata_collision_components(planned)
    if remaining:
        collisions = ", ".join(",".join(sorted(group)) for group in remaining)
        raise ValueError(f"agency SEO metadata is not unique: {collisions}")
    return _apply_source_title_test(_plan_clearance_titles(planned), artifacts_by_id, source_shown)


def _apply_source_title_test(
    planned: dict[str, AgencySeoMetadata],
    artifacts_by_id: dict[str, dict[str, Any]],
    source_shown: Collection[str],
) -> dict[str, AgencySeoMetadata]:
    """Swap the ADR 0078 test copy into the agency pages that qualify.

    Each test page is rebuilt from its own planned inputs, including any
    disambiguator, so it stays as distinct as before. Only the agency page's
    title, description and identity change; the clearance-log title and the
    Dataset name stay as planned. A test page whose new copy would collide
    with any other page keeps its planned copy, so the corpus stays unique
    and the control half is never touched.
    """
    test_ids = _source_title_test_ids(planned, artifacts_by_id, source_shown)
    trial = dict(planned)
    for agency_id in test_ids:
        meta = planned[agency_id]
        artifact = artifacts_by_id[agency_id]
        rebuilt = _agency_seo_metadata(
            meta.agency_name or agency_id,
            location_label=meta.location_label,
            rt_measured=(
                artifact.get("categories", {}).get("realtime", {}).get("status") == "measured"
            ),
            disambiguator=meta.disambiguator,
            grade_facts=_seo_grade_facts(artifact),
            source_feed_copy=True,
        )
        trial[agency_id] = replace(
            meta,
            title=rebuilt.title,
            description=rebuilt.description,
            identity=rebuilt.identity,
        )
    while True:
        clashing = {
            agency_id
            for group in _metadata_collision_components(trial)
            for agency_id in group & test_ids
            if trial[agency_id] is not planned[agency_id]
        }
        if not clashing:
            return trial
        for agency_id in clashing:
            trial[agency_id] = planned[agency_id]


_CLEARANCE_SUFFIX = " GTFS clearance log"


def _plan_clearance_titles(
    planned: dict[str, AgencySeoMetadata],
) -> dict[str, AgencySeoMetadata]:
    """Give every record a clearance-log title that fits and is corpus-unique.

    The first choice is ``_derived_page_title``. Refitting a long identity to
    a shorter form can make two records share a title (four BC Transit
    systems all shorten to "BC Transit"), so a colliding record falls back to
    its own planned identity cut on a word boundary, and then to a record
    qualifier, the same last resort the agency titles use. Nothing here
    raises: a duplicate that survives every step is rendered as is rather
    than stopping the site.
    """

    def by_title(fitted: dict[str, tuple[str, str]]) -> list[set[str]]:
        groups: dict[str, set[str]] = {}
        for agency_id, (title, _identity) in fitted.items():
            groups.setdefault(title.casefold(), set()).add(agency_id)
        return [group for group in groups.values() if len(group) > 1]

    fitted = {
        agency_id: _derived_page_title(meta, _CLEARANCE_SUFFIX)
        for agency_id, meta in planned.items()
    }
    budget = _TITLE_MAX - len(_CLEARANCE_SUFFIX)
    for group in by_title(fitted):
        for agency_id in group:
            identity = _ellipsize_words(planned[agency_id].identity, budget)
            fitted[agency_id] = (f"{identity}{_CLEARANCE_SUFFIX}", identity)
    for group in by_title(fitted):
        for agency_id in group:
            meta = planned[agency_id]
            fitted[agency_id] = _agency_title(
                meta.agency_name or meta.identity,
                meta.location_label,
                f"record {hashlib.sha256(agency_id.encode()).hexdigest()[:8]}",
                (_CLEARANCE_SUFFIX,),
            )
    return {
        agency_id: replace(
            meta,
            clearance_title=fitted[agency_id][0],
            clearance_identity=fitted[agency_id][1],
        )
        for agency_id, meta in planned.items()
    }


_RT_KIND_LABELS = {
    "trip_updates": "trip updates",
    "vehicle_positions": "vehicle positions",
    "service_alerts": "service alerts",
}


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _count_phrase(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def _join_words(items: list[str]) -> str:
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + f" and {items[-1]}"


def _about_size_sentence(artifact: dict[str, Any]) -> str:
    """Routes, trips and stops, each only when measured."""
    agency_name = str(artifact.get("agency", {}).get("name") or "This agency")
    profile = artifact.get("mode_profile")
    profile = profile if isinstance(profile, dict) and profile.get("measured") else {}
    geo = artifact.get("geo")
    geo = geo if isinstance(geo, dict) else {}
    routes = _count(profile.get("route_count"))
    trips = _count(profile.get("trip_count"))
    stops = _count(geo.get("stop_count"))
    # An unclassified route type names no mode, so it is left out of the
    # wording rather than printed as "other / unclassified routes".
    modes = [
        str(m.get("label")).lower()
        for m in profile.get("modes") or []
        if isinstance(m, dict) and m.get("label") and m.get("key") != "other"
    ]
    parts = []
    if routes:
        noun = f"{modes[0]} route" if len(modes) == 1 else "route"
        mode_words = f" ({_join_words(modes)})" if len(modes) > 1 else ""
        parts.append(f"{_count_phrase(routes, noun, noun + 's')}{mode_words}")
    if trips:
        parts.append(_count_phrase(trips, "scheduled trip", "scheduled trips"))
    if stops:
        parts.append(_count_phrase(stops, "stop", "stops"))
    if not parts:
        return ""
    return f"{esc(agency_name)}&rsquo;s published feed lists {esc(_join_words(parts))}."


def _about_service_sentence(artifact: dict[str, Any]) -> str:
    """The service window, only when freshness was measured with both dates."""
    fresh = (artifact.get("categories") or {}).get("freshness")
    if not isinstance(fresh, dict) or fresh.get("status") != "measured":
        return ""
    details = fresh.get("details")
    if not isinstance(details, dict):
        return ""
    start, end = details.get("feed_start_date"), details.get("effective_expiry_date")
    if not (isinstance(start, str) and isinstance(end, str)):
        return ""
    if not (_ISO_DATE.fullmatch(start) and _ISO_DATE.fullmatch(end)):
        return ""
    return f"Its service dates run from {esc(start)} through {esc(end)}."


def _about_realtime_sentence(artifact: dict[str, Any]) -> str:
    """Which realtime feeds are configured and answered, only when measured."""
    realtime = (artifact.get("categories") or {}).get("realtime")
    if not isinstance(realtime, dict) or realtime.get("status") != "measured":
        return ""
    rt = realtime.get("details")
    if not isinstance(rt, dict):
        return ""
    configured = [k for k in rt.get("configured_kinds") or [] if k in _RT_KIND_LABELS]
    if not configured:
        return ""
    reachable = {k for k in rt.get("reachable_kinds") or [] if k in _RT_KIND_LABELS}
    answered = sum(1 for k in configured if k in reachable)
    if answered == len(configured):
        tail = "all of them answered" if len(configured) > 1 else "it answered"
    else:
        tail = f"{answered} of {len(configured)} answered"
    names = _join_words([_RT_KIND_LABELS[k] for k in configured])
    return f"It publishes realtime {esc(names)}; when we checked, {tail}."


def _about_change_sentence(history: list[dict[str, Any]] | None) -> str:
    """When the published file last changed, or that it has not, when observed."""
    rows = sorted(
        (
            r
            for r in history or []
            if isinstance(r, dict)
            and isinstance(r.get("date"), str)
            and _ISO_DATE.fullmatch(r["date"])
        ),
        key=lambda r: r["date"],
    )
    changed = feed_change_date(rows)
    if changed:
        return f"The published file last changed on {esc(changed)}."
    hashes = {str(r.get("feed_sha256") or "") for r in rows}
    only = next(iter(hashes)) if len(hashes) == 1 else ""
    if len(rows) > 1 and _SHA256_HEX.fullmatch(only):
        return (
            f"The published file has not changed since our first check on {esc(rows[0]['date'])}."
        )
    return ""


def _about_feed_section(
    artifact: dict[str, Any],
    history: list[dict[str, Any]] | None,
    *,
    rider_line: bool = False,
) -> str:
    """A short lead built only from what the checks measured about the feed.

    Every sentence needs its own measured fields and is dropped when any is
    missing or malformed, so the lead never states a zero or a "none" it did
    not observe. Realtime is described only when the realtime category was
    measured. The change sentence uses the same observed-change rule as the
    sitemap (``feed_change_date``) and says "has not changed since" only when
    every recorded check carries the same known file hash. Empty when nothing
    is measured, unless ``rider_line`` asks for the agency page's one sentence
    for riders (ADR 0085), which opens the section whether or not anything
    was measured.
    """
    sentences = [
        sentence
        for sentence in (
            _about_size_sentence(artifact),
            _about_service_sentence(artifact),
            _about_realtime_sentence(artifact),
            _about_change_sentence(history),
        )
        if sentence
    ]
    if not sentences and not rider_line:
        return ""
    rider = f'<p class="rider-line">{esc(_RIDER_LINE)}</p>' if rider_line else ""
    lede = f'<p class="page-lede">{" ".join(sentences)}</p>' if sentences else ""
    return (
        '<section aria-labelledby="about-feed-h" class="about-feed">'
        '<h2 class="section-title" id="about-feed-h">About this feed</h2>'
        f"{rider}{lede}</section>"
    )


def place_key(record: dict[str, Any]) -> tuple[str, str]:
    """(country, state or region) for grouping directory records by place."""
    return (
        str(record.get("country") or ""),
        str(record.get("subdivision_name") or "").strip(),
    )


def records_grouped_by_place(
    records: list[dict[str, Any]],
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Directory records by ``place_key``, built once per render."""
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for record in records:
        grouped.setdefault(place_key(record), []).append(record)
    return grouped


#: How many other scorecards "Similar feeds" links.
SIMILAR_FEEDS_LIMIT = 6


def similar_feeds(
    record: dict[str, Any] | None,
    directory_records: list[dict[str, Any]],
    limit: int = SIMILAR_FEEDS_LIMIT,
) -> list[dict[str, Any]]:
    """Other published scorecards in the same state or region, most alike first.

    Alike means, in order: the same primary mode and size tier, then the same
    primary mode, then anything else in the same place. Ties are alphabetical.
    Nothing is ranked by score, and a record without a location gets none.
    """
    if not record:
        return []
    country = str(record.get("country") or "")
    place = str(record.get("subdivision_name") or "").strip()
    if not country or not place:
        return []
    mode = str(record.get("primary_mode") or "")
    tier = str(record.get("size_tier") or "")

    def closeness(other: dict[str, Any]) -> int:
        same_mode = bool(mode) and str(other.get("primary_mode") or "") == mode
        same_tier = bool(tier) and str(other.get("size_tier") or "") == tier
        return 0 if same_mode and same_tier else 1 if same_mode else 2

    peers = [
        other
        for other in directory_records
        if other.get("id") != record.get("id")
        and str(other.get("country") or "") == country
        and str(other.get("subdivision_name") or "").strip() == place
    ]
    peers.sort(key=lambda o: (closeness(o), str(o.get("name") or "").casefold(), str(o.get("id"))))
    # Feed variants of one agency share a name; a list of identical link texts
    # helps no one, so each name appears once (its closest record).
    seen = {str(record.get("name") or "").casefold()}
    distinct = []
    for other in peers:
        name = str(other.get("name") or "").casefold()
        if name in seen:
            continue
        seen.add(name)
        distinct.append(other)
    return distinct[:limit]


def _similar_feeds_section(record: dict[str, Any] | None, peers: list[dict[str, Any]]) -> str:
    if not record or not peers:
        return ""
    place = str(record.get("subdivision_name") or "").strip()
    items = "".join(
        f'<li><a href="/agency/{esc(str(p["id"]))}/">{esc(str(p.get("name") or p["id"]))}</a></li>'
        for p in peers
    )
    return (
        '<section aria-labelledby="similar-h">'
        f'<h2 class="section-title" id="similar-h">Similar feeds in {esc(place)}</h2>'
        f'<p class="fineprint">Other scorecards in {esc(place)}, starting with the same kind '
        "of service at a similar size. Listed for comparison, not ranked.</p>"
        f'<ul class="program-list">{items}</ul></section>'
    )


def _rider_reality_calendar_item(artifact: dict[str, Any], feed_context: FeedContext | None) -> str:
    fresh = _artifact_category(artifact, "freshness")
    if fresh.get("status") != "measured":
        return ""
    raw_details = fresh.get("details")
    details = raw_details if isinstance(raw_details, dict) else {}
    if (
        resolve_service_horizon_status(details, artifact.get("snapshot_date"))
        == "unusually_distant"
    ):
        return ""
    raw_days = details.get("days_until_expiry")
    if not isinstance(raw_days, (int, float)) or isinstance(raw_days, bool):
        return ""
    days = int(raw_days)
    profile = artifact.get("mode_profile")
    routes = (
        _count(profile.get("route_count"))
        if isinstance(profile, dict) and profile.get("measured")
        else None
    )
    routes_note = f" ({routes:,} published route{'s' if routes != 1 else ''})" if routes else ""
    ridership_note = ""
    if (
        feed_context is not None
        and feed_context.ridership.annual_rider_trips is not None
        and feed_context.ridership_source is not None
    ):
        ridership_note = f" {feed_context.ridership_line()}"
    if days == 0:
        return (
            f"Service calendar runs out today{routes_note}: major trip planners drop "
            f"schedules once their published dates end.{ridership_note}"
        )
    if days < 0:
        past = abs(days)
        unit = "day" if past == 1 else "days"
        return (
            f"Service calendar ended {past:,} {unit} ago{routes_note}: major trip planners "
            f"drop expired schedules until current service dates are published.{ridership_note}"
        )
    if days < 28:
        unit = "day" if days == 1 else "days"
        return (
            f"Under the 28-day trip-planner coverage bar: {days:,} {unit} of published "
            "service remain before apps such as Google Maps and Apple Maps can drop the schedule."
        )
    return ""


def _rider_reality_other_items(artifact: dict[str, Any]) -> list[str]:
    from .mode_language import boarding_place_noun

    items: list[str] = []
    routability = artifact.get("routability")
    r_findings = routability.get("findings") if isinstance(routability, dict) else None
    if isinstance(r_findings, list):
        whats = [
            str(f.get("what", "")).strip()
            for f in r_findings
            if isinstance(f, dict) and str(f.get("what", "")).strip()
        ]
        if whats:
            items.append(f"Valid file syntax, unroutable elements: {' '.join(whats)}")

    rq = artifact.get("routing_qa")
    rq_details = (
        rq.get("details") if isinstance(rq, dict) and rq.get("status") == "measured" else None
    )
    if isinstance(rq_details, dict):
        total = _count(rq_details.get("total_sampled"))
        routable = _count(rq_details.get("routable_trips"))
        if total and routable is not None and routable < total:
            items.append(
                f"Sampled trip-planner check: {routable} of {total} origin-destination pairs "
                "returned an itinerary in OpenTripPlanner."
            )

    rt = _artifact_category(artifact, "realtime")
    rt_details = rt.get("details") if rt.get("status") == "measured" else None
    if isinstance(rt_details, dict) and rt_details.get("kinds_reachable") == 0:
        items.append(
            "Configured live feed did not answer during sampling: riders see scheduled times "
            "without live arrival updates or alerts."
        )

    comp = _measured_details(_artifact_category(artifact, "completeness"))
    raw_access = comp.get("accessibility")
    access = raw_access if isinstance(raw_access, dict) else {}
    stops_wc = _numeric_percent(access.get("stops_stated_pct", comp.get("wheelchair_boarding_pct")))
    trips_wc = _numeric_percent(
        access.get("trips_stated_pct", comp.get("wheelchair_accessible_pct"))
    )
    if stops_wc == 0.0 and trips_wc == 0.0:
        places = boarding_place_noun(artifact, plural=True)
        items.append(
            f"Wheelchair access is unstated across {places} and trips: riders using wheelchairs "
            "cannot filter for accessible trips in trip planners."
        )
    return items


def _rider_reality_lead(artifact: dict[str, Any], feed_context: FeedContext | None = None) -> str:
    """High-visibility summary of downstream rider-breaking gaps beyond spec syntax.

    Surfaces calendar drop-offs, unroutable trips or orphan stops, failed OTP
    itinerary checks, unreachable configured realtime endpoints, and completely
    unstated wheelchair fields right above Top things to fix. Returns empty
    when none of these downstream blind spots applies, and never flags an agency
    without configured realtime.
    """
    cal = _rider_reality_calendar_item(artifact, feed_context)
    items = ([cal] if cal else []) + _rider_reality_other_items(artifact)
    if not items:
        return ""
    correctness = _artifact_category(artifact, "correctness")
    spec_clean = correctness.get("status") == "measured" and not any(
        str(f.get("severity", "")).upper() == "ERROR"
        for f in (correctness.get("findings") or [])
        if isinstance(f, dict)
    )
    heading = "Valid file, rider-facing gaps" if spec_clean else "What riders hit in trip planners"
    lede = (
        "This feed has zero critical GTFS validator errors, yet checks beyond file syntax "
        "found gaps that affect riders in trip planners:"
        if spec_clean
        else "Checks beyond file syntax flagged items that affect how riders find or plan service:"
    )
    lis = "".join(f'<li class="finding"><p class="what">{esc(item)}</p></li>' for item in items)
    return (
        '<section class="feed-details rider-reality" aria-labelledby="rider-reality-h">'
        f'<h2 class="section-title" id="rider-reality-h">{heading}</h2>'
        f'<p class="page-lede">{lede}</p>'
        f'<ul class="findings">{lis}</ul></section>'
    )


def _agency_fixes_html(
    artifact: dict[str, Any],
    effort_bands: dict[str, str] | None,
    feed_context: FeedContext | None,
) -> str:
    fixes = artifact.get("top_fixes", [])
    if fixes:
        alerts = []
        for i, f in enumerate(fixes):
            sev = str(f.get("severity", "")).upper()
            cls = " sev-warning" if sev == "WARNING" else " sev-info" if sev == "INFO" else ""
            code = _safe_finding_code(f.get("code"))
            finding_attrs = (
                f' id="finding-{esc(code)}" data-finding-card="{esc(code)}"' if code else ""
            )
            pts = f.get("points")
            worth = (
                f'<span class="aworth">worth about +{round(float(pts))} '
                "points in its category</span>"
                if isinstance(pts, (int, float)) and pts >= 1
                else ""
            )
            owner = f.get("owner")
            owner_tag = f'<span class="aowner">{esc(owner)}</span>' if owner else ""
            alerts.append(
                f'<div class="alert"{finding_attrs}><span class="badge{cls}">Fix {i + 1:02d}</span>'
                f'<div><p class="afix">{esc(f["fix"])}{owner_tag}</p>'
                f'<p class="awhy">{esc(f["what"])} {esc(f["why"])}</p>'
                f'<p class="awhy">{esc(_reach_line(f, artifact))}</p>'
                f'<p class="aeta">⏱ {esc(f["effort"])}{worth}</p>'
                f"{_effort_band_html(str(f.get('code', '')), effort_bands)}</div></div>"
            )
        fixes_html = (
            '<div class="alerts">'
            + "".join(alerts)
            + "</div>"
            + _consequence_context_html(artifact, feed_context, "consequence-h")
        )
    else:
        fixes_html = (
            '<p class="all-clear">Nothing urgent. This feed passed every check we '
            "translate into fixes.</p>"
        )
    fix_tool = detect_tool(artifact.get("feed", {}).get("static_url"))
    if fix_tool and (fixes or fix_tool.kind == "archive"):
        fixes_html += f'<p class="fineprint">{esc(fix_tool.fix_path)}</p>'
    return fixes_html


def _render_agency(
    artifact: dict[str, Any],
    history: list[dict[str, Any]] | None = None,
    prev_artifact: dict[str, Any] | None = None,
    dir_record: dict[str, Any] | None = None,
    liveness: dict[str, Any] | None = None,
    stop_names: list[str] | None = None,
    has_fixlog: bool = False,
    now: dt.datetime | None = None,
    artifacts: list[dict[str, Any]] | None = None,
    effort_bands: dict[str, str] | None = None,
    seo_metadata: AgencySeoMetadata | None = None,
    program_ids: set[str] | None = None,
    feed_context: FeedContext | None = None,
    license_notice: LicenseNotice | None = None,
    similar: list[dict[str, Any]] | None = None,
    source_withheld: bool = False,
    not_fetched_reason: str | None = None,
) -> str:
    name = artifact["agency"]["id"], artifact["agency"]["name"]
    agency_id, agency_name = name
    canonical = f"{BASE_URL}/agency/{agency_id}/"
    location_record = dict(dir_record or {})
    location_record["country"] = location_record.get("country") or artifact.get("agency", {}).get(
        "country", "US"
    )
    location_label = _location_label(location_record) if dir_record else ""
    # The portable directory is authoritative for location. Enrich a local copy
    # so every country-gated body helper behaves correctly for older artifacts
    # that predate the additive agency.country field, without mutating callers.
    effective_country = str(location_record.get("country") or "US").upper()
    artifact = {
        **artifact,
        "agency": {**artifact.get("agency", {}), "country": effective_country},
    }
    # Older artifacts predate mode-aware copy. Adapt a deep copy at render time
    # so ferry and mixed-mode pages are correct before their next scoring run.
    from .mode_language import adapt_artifact_language

    artifact = adapt_artifact_language(artifact)
    rt_measured = artifact.get("categories", {}).get("realtime", {}).get("status") == "measured"
    metadata = seo_metadata or _agency_seo_metadata(
        agency_name,
        location_label=location_label,
        rt_measured=rt_measured,
        grade_facts=_seo_grade_facts(artifact),
    )
    title = metadata.title
    desc = metadata.description

    map_section = _route_map_section(artifact, agency_id, stop_names)
    # Insert the map and a closing rule only when there is a map, so a feed without
    # geometry renders byte-for-byte as it did before this feature.
    map_block = f"\n    {map_section}\n    {_route_rule()}" if map_section else ""

    fixes_html = _agency_fixes_html(artifact, effort_bands, feed_context)

    cats_html = ""
    measured_vars = []
    for i, key in enumerate(CATEGORY_ORDER):
        cat = artifact["categories"].get(key, {})
        label = CATEGORY_LABELS[key]
        trk = f"{i + 1:02d}"
        summary = (
            presented_freshness_summary(cat, artifact.get("snapshot_date"))
            if key == "freshness"
            else str(cat.get("summary") or "")
        )
        if cat.get("status") != "measured":
            note = summary or "Not part of the grade yet."
            cats_html += (
                f'<div class="platform neutral">'
                f'<span class="trk" aria-hidden="true">{trk}</span>'
                f'<div class="pmain"><div class="ptop">'
                f'<span class="pname">{esc(label)}</span>'
                f'<span class="pscore">Not yet measured</span></div>'
                f'<p class="pstat">{esc(note)}</p></div></div>'
            )
            continue
        score = cat["score"]
        width = max(2, min(100, score))
        band = _grade_band(score)
        # Accessibility gets a visible sub-score inside the Rider experience card
        # (ADR 0006); it is a lens on this category, not a change to the grade.
        substat = (
            _accessibility_substat(cat, artifact) + _fares_substat(cat)
            if key == "completeness"
            else ""
        )
        cats_html += (
            f'<div class="platform">'
            f'<span class="trk" aria-hidden="true">{trk}</span>'
            f'<div class="pmain"><div class="ptop">'
            f'<span class="pname">{esc(label)}</span>'
            f'<span class="pscore">{score}<span class="outof"> / 100</span></span></div>'
            f'<div class="pbar" role="meter" aria-valuenow="{score}" aria-valuemin="0" '
            f'aria-valuemax="100" aria-label="{esc(label)} score">'
            f'<span style="width:{width}%;background:var(--grade-{band})"></span></div>'
            f'<p class="pstat">{esc(summary)}</p>{substat}</div></div>'
        )
        measured_vars.append({"@type": "PropertyValue", "name": label, "value": score})

    findings = []
    for key in CATEGORY_ORDER:
        cat = artifact["categories"].get(key, {})
        if cat.get("status") == "measured":
            findings.extend(cat.get("findings", []))
    rank = {"ERROR": 0, "WARNING": 1, "INFO": 2}
    findings.sort(key=lambda f: (rank.get(f.get("severity"), 9), -f.get("count", 0)))
    findings_html = "".join(
        f'<li class="finding"><div class="finding-head">'
        f"{_finding_severity_badge(f.get('severity'))}"
        f'<span class="count">{f.get("count", 0)} {"instance" if f.get("count", 0) == 1 else "instances"}</span></div>'
        f'<p class="what">{esc(f.get("what", ""))}</p><p class="why">{esc(f.get("why", ""))}</p>'
        f"{_not_rechecked_note(f)}"
        f'<p class="how"><strong>Fix:</strong> {esc(f.get("fix", ""))} <em>({esc(f.get("effort", ""))})</em></p>'
        f"{_effort_band_html(str(f.get('code', '')), effort_bands)}"
        f'<p class="code">Finding code: {esc(f.get("code", ""))}{_fix_guide_link(str(f.get("code", "")))}{_rule_ref_link(str(f.get("code", "")))}</p></li>'
        for f in findings
    )
    if findings_html:
        finding_word = "finding" if len(findings) == 1 else "findings"
        findings_block = (
            f'<p class="findings-count">{len(findings)} {finding_word}, ordered by severity.</p>'
            '<details class="evidence-drawer"><summary>Show every finding</summary>'
            f'<ul class="findings">{findings_html}</ul></details>'
        )
    else:
        findings_block = (
            '<p class="all-clear">No findings. This feed passed every measured check.</p>'
        )

    op_note = artifact.get("agency", {}).get("operating_note")
    op_html = (
        f'<p class="operating-note"><span aria-hidden="true">&#10003;</span> {esc(op_note)}</p>'
        if op_note
        else ""
    )
    # The measurement-confidence read rides on its own line only when the
    # artifact carries one, so a pre-1.5 artifact renders byte-for-byte as it
    # did before this feature.
    confidence = _confidence_section(artifact)
    confidence_block = f"\n    {confidence}" if confidence else ""
    # The reuse notice for a share-alike feed (issue #372). Present only when the
    # record's license block affirmatively says share-alike, so every other page
    # renders byte-for-byte as it did before this feature.
    license_notice_block = f"\n    {notice_html(license_notice)}" if license_notice else ""
    ferry_profile = _ferry_profile_section(artifact)
    ferry_profile_block = f"\n    {ferry_profile}" if ferry_profile else ""
    _outreach_block = _outreach_section(artifact, canonical)
    _vendor_block = _vendor_section(artifact, canonical)
    _embed_block = _embed_section(
        agency_id,
        agency_name,
        badge_state(agency_name, artifact, (now or dt.datetime.now(dt.UTC)).date()),
    )
    _citation_block = _citation_section(artifact, agency_id, agency_name)
    # Watch this feed is the page's one primary action (_watch_line, under
    # the answer block). The rest are text links in one row (ADR 0085): the
    # vendor request has its own section after the fixes, so it needs no
    # button up here.
    action_links = [
        f'<a href="/claim/?agency={esc(agency_id)}">Correct this listing</a>',
        f'<a href="/agency/{esc(agency_id)}/board/">Board one-pager</a>',
        f'<a href="/agency/{esc(agency_id)}/brief/">Call brief</a>',
        f'<a href="/compare/?a={esc(agency_id)}">Compare</a>',
        f'<a href="/check/?agency={esc(agency_id)}">Check draft zip</a>',
    ]
    if has_fixlog:
        action_links.append(f'<a href="/agency/{esc(agency_id)}/fixes/">Clearance log</a>')
    actions = (
        '<nav class="report-actions" aria-label="More for this agency"><ul>'
        + "".join(f"<li>{link}</li>" for link in action_links)
        + "</ul></nav>"
    )
    report_stops = [("Fixes", "#fixes-h")]
    if artifact.get("ferry_profile"):
        report_stops.append(("Ferry profile", "#ferry-profile-h"))
    report_stops.extend([("About this feed", "#about-feed-h"), ("Scores", "#cats-h")])
    if map_section:
        report_stops.append(("Routes", "#map-h"))
    report_stops.extend(
        [
            ("History", "#trend-h"),
            ("Evidence", "#findings-h"),
            ("How we measured this", "#measured-h"),
            ("Standards", "#standards-h"),
        ]
    )
    report_route = (
        '<nav class="report-route" aria-labelledby="report-route-h">'
        '<p class="report-route-title" id="report-route-h">On this page</p><ol>'
        + "".join(
            f'<li><a href="{href}"><span aria-hidden="true"></span>{label}</a></li>'
            for label, href in report_stops
        )
        + "</ol></nav>"
    )
    # The copy script is emitted once if any copyable block (outreach, vendor,
    # embed, citation) is present, so multiple buttons never double-bind.
    _copy_script = (
        _COPY_SCRIPT
        if (_outreach_block or _vendor_block or _embed_block or _citation_block)
        else ""
    )
    source_url = _public_source_url(artifact, source_withheld)
    feed_card = _feed_file_card(
        source_url, _mdb_feed_page((dir_record or {}).get("mdb_id")), liveness, artifact
    )
    if feed_card:
        _copy_script += _COPY_URL_SCRIPT
    # A pointer to the free group view this agency sits in, for the reader who
    # supports several. It names a rollup, never the paid tier: the program
    # panel lives on that rollup page (ADR 0064, which moved it off this page),
    # and test_paid_tier_visibility.py fails if /bundle/ appears above this
    # page's footer.
    portfolio_line = _portfolio_pointer(
        dir_record,
        artifact,
        program_ids,
        css_class="fineprint",
        tail="the same scorecards for every feed we track in that group, on one free page.",
    )
    # Home > Agencies > the place page > this agency. The place level appears
    # only when that state or country page was rendered (_portfolio_route), so
    # the trail never links a page that does not exist.
    place = _portfolio_route(dir_record, artifact, program_ids)
    crumb = _breadcrumb(
        [
            ("Home", "/"),
            ("Agencies", "/agencies/"),
            *([(place[1], f"/program/{place[0]}/")] if place else []),
            (agency_name, None),
        ]
    )
    # How the grade was measured: the liveness, run and confidence notes and
    # the disclaimer, moved below the evidence with their text unchanged
    # (ADR 0085). The partial-grade qualifier and the one-line provenance stay
    # in the grade card (ADR 0030).
    measured_notes = (
        f"{_liveness_note(liveness, now)}{_not_fetched_note(not_fetched_reason, artifact)}"
        f"{confidence_block}"
    )
    body = f"""    <div class="report-head">
    {_dead_feed_note(agency_id, liveness, artifact)}
    {crumb}
    <div class="answer-block">
    {_board_hero(agency_name, agency_id, artifact, history or [], dir_record)}
    <div class="answer-side">
    {feed_card}
    {_watch_line(agency_id)}
    {actions}
    </div>
    </div>
    {op_html}
    {_anomaly_note(history)}
    </div>
    {report_route}
    <div class="report-content">{license_notice_block}{_rider_reality_lead(artifact, feed_context)}
    <section aria-labelledby="fixes-h">
      <h2 class="section-title" id="fixes-h">Top things to fix</h2>
      {fixes_html}
      {_finding_handoff(artifact, agency_id, f"/agency/{agency_id}/", cards_on_page=True)}
      {_guided_fix_flow(artifact, agency_id, has_fixlog)}
    </section>
    {_rider_impact_section(artifact)}{ferry_profile_block}
    {_vendor_block}
    {_outreach_block}
    {_route_rule()}
    {_about_feed_section(artifact, history, rider_line=True)}
    {_route_rule()}
    <section aria-labelledby="cats-h">
      <h2 class="section-title" id="cats-h">Score by category</h2>
      <div class="platforms">{cats_html}</div>
    </section>
    {_route_rule()}{map_block}
    {_trend_section(history or [])}
    {_feed_history_section(history or [])}
    {_feeddiff_section(prev_artifact, artifact, agency_id)}
    {_history_section(history, artifacts)}
    {_route_rule()}
    <section aria-labelledby="findings-h">
      <h2 class="section-title" id="findings-h">Everything we checked</h2>
      {findings_block}
    </section>
    {_recommendations_section(artifact)}
    {_autofix_section(artifact)}
    {_route_rule()}
    <section aria-labelledby="measured-h" class="measured">
      <h2 class="section-title" id="measured-h">How we measured this</h2>
      {measured_notes}
      <p class="disclaimer">A data-quality and completeness lens to help an agency improve its
      <abbr title="General Transit Feed Specification">GTFS</abbr> feed. Not an official compliance
      determination from any transit program.
      <a href="/how-to-read/">New to this? How to read your scorecard.</a>
      <a href="/app/#/agency/{esc(agency_id)}">Interactive view of this scorecard.</a>
      {_rubric_version_html(artifact)}, validator {esc(artifact.get("validator_version", "—"))}.</p>
    </section>
    {_route_rule()}
    {_ntd_section(artifact)}
    {_canada_equity_section(artifact)}
    {_route_rule()}
    {_conformance_section(artifact, agency_id, agency_name)}
    {_routability_section(artifact)}
    {_otp_section(artifact)}
    {_rt_health_section(agency_id)}
    {_rt_accuracy_section(artifact)}
    {_google_gate_line(artifact, now)}
    {_route_rule()}
    {_standards_section(artifact, (dir_record or {}).get("state", ""), (dir_record or {}).get("subdivision_code", ""))}
    {portfolio_line}
    {_similar_feeds_section(dir_record, similar or [])}
    {_route_rule()}
    {_embed_block}
    {_citation_block}
    {_copy_script}
    </div>"""
    body = "\n".join(line.rstrip() for line in body.splitlines())

    jsonld = {
        "@context": "https://schema.org",
        "@type": "Dataset",
        "name": metadata.dataset_name,
        "description": desc,
        "url": canonical,
        "identifier": [
            {"@type": "PropertyValue", "propertyID": "GTFS Scorecard", "value": agency_id},
            *(
                [
                    {
                        "@type": "PropertyValue",
                        "propertyID": "Mobility Database",
                        "value": str((dir_record or {}).get("mdb_id")),
                    }
                ]
                if (dir_record or {}).get("mdb_id")
                else []
            ),
        ],
        "license": "https://creativecommons.org/licenses/by/4.0/",
        # Every scorecard is free to read and download, with no account.
        "isAccessibleForFree": True,
        # The place the directory catalogs this feed under, as the page shows
        # it. Omitted rather than guessed when the directory has no location.
        **(
            {"spatialCoverage": {"@type": "Place", "name": location_label}}
            if location_label
            else {}
        ),
        # Only a fetchable link belongs in a schema.org URL slot. An ad-hoc
        # score of a local zip records the feed by file name (#398), which
        # is honest as prose and wrong as a URL, so the key is omitted
        # rather than filled with something a consumer would try to GET.
        **_based_on(artifact, source_withheld),
        "includedInDataCatalog": {"@type": "DataCatalog", "url": BASE_URL},
        "creator": {"@type": "Organization", "name": ORG_NAME, "url": BASE_URL},
        "about": {"@type": "Organization", "name": agency_name},
        "variableMeasured": measured_vars,
        "dateModified": artifact["snapshot_date"],
        "distribution": {
            "@type": "DataDownload",
            "encodingFormat": "application/json",
            "contentUrl": f"{BASE_URL}/data/artifacts/{agency_id}/latest.json",
        },
        "keywords": ["GTFS", "transit data quality", "GTFS feed", agency_name],
    }
    atom = (
        f'<link rel="alternate" type="application/atom+xml" '
        f'title="{esc(agency_name)} feed quality changes" href="{canonical}feed.xml">'
    )
    return _page(
        title=title,
        description=desc,
        canonical=canonical,
        body=body,
        jsonld=jsonld,
        head_extra=atom,
        country_code=str(location_record.get("country") or "US"),
        wide=True,
        main_modifier="agency-report",
    )


def _public_source_url(artifact: dict[str, Any], withheld: bool = False) -> str | None:
    """The feed URL this page may link as its source, or ``None``.

    ``feed.static_url`` is the URL on file that the pipeline fetches, which for
    a tracked agency is a link to the publisher's own download. It is a public
    source only when all of these hold, and ``None`` is returned otherwise:

    - it is an http or https URL (#398: a feed scored from a local zip records
      only the file's name, which is a fact and not a link);
    - the fetch presented no credential (#371): a registration-walled URL is
      not something a reader can follow, even though the credential itself
      never reaches the artifact;
    - it does not point at this site, so the link can never be a copy of the
      feed hosted here;
    - it has no user-info and no credential-like query parameter, redacted or
      not (the names ``url_redaction.is_credential_param`` lists);
    - the caller has not withheld it (``withheld``): a publisher listed in
      history-export-exclusions.yaml, or a record whose structured license
      block says redistribution is not allowed.

    The visible "Source feed" link and the JSON-LD ``isBasedOn`` both read this
    one function, so they cannot disagree.
    """
    if withheld:
        return None
    feed = artifact.get("feed")
    static_url = feed.get("static_url") if isinstance(feed, dict) else None
    if not isinstance(static_url, str) or not static_url.startswith(("http://", "https://")):
        return None
    fetch = artifact.get("fetch")
    if isinstance(fetch, dict) and (fetch.get("auth") or fetch.get("auth_kind")):
        return None
    try:
        parts = urlsplit(static_url)
        host = (parts.hostname or "").lower()
    except ValueError:
        return None
    if not host or host == _SITE_HOST or host.endswith("." + _SITE_HOST):
        return None
    # A URL that carries, or once carried, a credential (url_redaction.py, ADR
    # 0066) is not a link a reader can follow: after redaction its key reads
    # REDACTED, and before it the key must not be published at all.
    if "@" in parts.netloc or any(
        is_credential_param(pair.partition("=")[0]) for pair in parts.query.split("&") if pair
    ):
        return None
    return static_url


#: This site's host. A source link to it would be a copy hosted here, which the
#: scorecard never serves (docs/api.md: the raw archive is private).
_SITE_HOST: Final = urlsplit(BASE_URL).hostname or "gtfsscorecard.org"

#: The Mobility Database's stable feed ids: the legacy numeric ids (written
#: ``mdb-N`` once normalized) and the V2 catalog's prefixed imports. Each prefix
#: was opened on mobilitydatabase.org/feeds/gtfs/<id> on 2026-10-11 and named
#: its feed (mdb-3 Barrie Transit, mdb-225 Anchorage People Mover, tld-764,
#: ntd-44929, tdg-83582). Anything else is not linked: the site answers every
#: path with a page, so a guessed id would look like a working link.
_MDB_FEED_ID_RE: Final = re.compile(r"(?:mdb|tld|ntd|tdg)-[0-9]+")


def _mdb_feed_page(mdb_id: object) -> str | None:
    """The feed's page on the Mobility Database, which lists its dataset history."""
    if isinstance(mdb_id, bool) or not isinstance(mdb_id, (str, int)):
        return None
    normalized = normalized_mdb_id(str(mdb_id).strip())
    if not _MDB_FEED_ID_RE.fullmatch(normalized):
        return None
    return f"https://mobilitydatabase.org/feeds/gtfs/{normalized}"


def _withheld_source_ids(root: Path) -> frozenset[str] | None:
    """Ids in history-export-exclusions.yaml, or ``None`` when it cannot be read.

    ``None`` means "withhold every source link": the ledger is the record of
    who asked, and an unreadable ledger is not an empty one.
    """
    from .history_export import HistoryExportError, exclusions_path, read_exclusions

    try:
        return read_exclusions(exclusions_path(root)).ids
    except HistoryExportError as exc:
        print(f"warning: source links withheld on every agency page: {exc}", file=sys.stderr)
        return None


def _source_shown_ids(
    artifacts_by_id: dict[str, dict[str, Any]],
    withheld_ids: frozenset[str] | None,
    registry_by_id: dict[str, Agency],
) -> frozenset[str]:
    """The agency pages that will render a "Source feed" link.

    The same rule as the link itself (``_public_source_url`` under
    ``_source_withheld``), so the ADR 0078 copy never names a link the page
    lacks.
    """
    return frozenset(
        agency_id
        for agency_id, artifact in artifacts_by_id.items()
        if _public_source_url(
            artifact,
            _source_withheld(agency_id, withheld_ids, registry_by_id.get(agency_id)),
        )
    )


def _license_forbids_redistribution(agency: Agency | None) -> bool:
    """True only when a record's license block says redistribution is not allowed.

    ``unknown`` and a missing block are not a prohibition; the link points at
    the publisher's own URL and the scorecard never hosts a copy.
    """
    block = agency.license_block if agency is not None else None
    return block is not None and block.redistribution_allowed is False


def _source_withheld(
    agency_id: str, withheld_ids: frozenset[str] | None, agency: Agency | None
) -> bool:
    """True when the agency page must not link its source feed.

    ``withheld_ids`` is ``_withheld_source_ids``: ``None`` (an unreadable
    opt-out ledger) withholds every link. The page's "Source feed" line and the
    ADR 0078 search copy both read this, so the copy never names a link the
    page does not show.
    """
    return (
        withheld_ids is None or agency_id in withheld_ids or _license_forbids_redistribution(agency)
    )


def _based_on(artifact: dict[str, Any], withheld: bool = False) -> dict[str, str]:
    """The schema.org ``isBasedOn`` pair, present only with a public source link.

    The same rule as the visible "Source feed" line (``_public_source_url``),
    so the JSON-LD never names a source the page does not link, and a local
    zip's file name (#398) is never published as a URL.
    """
    source_url = _public_source_url(artifact, withheld)
    return {"isBasedOn": source_url} if source_url else {}


def _portfolio_route(
    dir_record: dict[str, Any] | None,
    artifact: dict[str, Any],
    program_ids: set[str] | None,
) -> tuple[str, str] | None:
    """The published rollup this agency belongs to, as ``(slug, label)``.

    A US agency routes to its state's rollup. Everything else — a non-US agency,
    and a US record with no state — routes to its country's rollup. The country
    fallback is the point: the state-only gate this replaces dropped every
    agency outside the United States and every unlocated record, so 15 of 30
    sampled call briefs carried the link (measured 2026-09-12) while 18
    ``country-*`` rollups sat published and unused.

    ``None`` when no published rollup covers the record, so no surface links a
    page that was never rendered. ``program_ids`` is the set of slugs the render
    actually wrote, which is what makes that guarantee hold rather than be hoped
    for.
    """
    ids = program_ids or set()
    record = dir_record or {}
    country = str(
        record.get("country") or artifact.get("agency", {}).get("country") or "US"
    ).upper()
    state = str(record.get("state") or "").strip()
    if country == "US" and state:
        slug = state.lower().replace(" ", "-")
        if slug in ids:
            return slug, state
    if len(country) == 2 and country.isalpha():
        slug = f"country-{country.lower()}"
        if slug in ids:
            return slug, country_name(country, fallback=country)
    return None


def _portfolio_pointer(
    dir_record: dict[str, Any] | None,
    artifact: dict[str, Any],
    program_ids: set[str] | None,
    *,
    css_class: str,
    tail: str,
) -> str:
    """The "Part of the <group> portfolio" line, or ``""`` when none applies.

    One sentence shape for the scorecard and for the call brief, differing only
    in the class each page styles it with and the clause saying why that reader
    would follow it. It links a free group view and names nothing paid, which is
    what lets it sit on an agency-facing page at all.

    Returning ``""`` instead of branching in each caller also keeps both
    template assemblers off the complexity ratchet (CQ-05).
    """
    route = _portfolio_route(dir_record, artifact, program_ids)
    if not route:
        return ""
    slug, label = route
    return (
        f'<p class="{css_class}">Part of the '
        f'<a href="/program/{esc(slug)}/">{esc(label)} portfolio</a>: {tail}</p>'
    )


def _brief_trend_line(history: list[dict[str, Any]] | None) -> str:
    """One plain-language sentence on the score's direction since the last check,
    reusing the same delta logic the trend section uses. Neutral on the first
    check."""
    hist = history or []
    comparable = _current_rubric_history(hist)
    if len(comparable) < 2:
        if len(hist) >= 2:
            return (
                "The scoring methodology changed since the prior check; the trend "
                "restarts here without an improvement or regression claim."
            )
        return "First check for this agency, so there is no trend yet."
    prev, cur = comparable[-2], comparable[-1]
    delta = round(cur["score"] - prev["score"], 1)
    if delta > 0:
        return f"Up {delta} points since {prev['date']} ({prev['grade']} to {cur['grade']})."
    if delta < 0:
        return f"Down {abs(delta)} points since {prev['date']} ({prev['grade']} to {cur['grade']})."
    return f"Unchanged since {prev['date']}."


def _brief_changed_section(
    history: list[dict[str, Any]] | None, cleared: list[tuple[str, str]]
) -> str:
    """The 'what changed since the last check' block for the brief: per-category
    deltas plus any findings that cleared. Reuses CATEGORY_ORDER/LABELS and the
    cleared-findings helper so it stays in step with the full page. Empty content
    is handled by the caller."""
    hist = history or []
    rows = ""
    comparable = _current_rubric_history(hist)
    if len(comparable) >= 2:
        prev, cur = comparable[-2], comparable[-1]
        items = []
        for key in CATEGORY_ORDER:
            a = (prev.get("categories") or {}).get(key)
            b = (cur.get("categories") or {}).get(key)
            if a is None or b is None:
                continue
            d = round(b - a, 1)
            text = f"up {d}" if d > 0 else f"down {abs(d)}" if d < 0 else "no change"
            items.append(
                f'<li><span class="brief-cat">{esc(CATEGORY_LABELS[key])}</span> {text}</li>'
            )
        if items:
            rows = f'<ul class="brief-deltas">{"".join(items)}</ul>'
    elif len(hist) >= 2:
        rows = (
            "<p>The scoring methodology changed since the prior check. Category "
            "deltas restart with this scorecard.</p>"
        )
    cleared_html = ""
    if cleared:
        lis = "".join(f"<li>{esc(what)} ({esc(code)})</li>" for code, what in cleared)
        noun = "finding" if len(cleared) == 1 else "findings"
        cleared_html = (
            f'<p class="brief-sub">No longer reported since the last check '
            f"({len(cleared)} {noun}):</p>"
            f'<ul class="brief-cleared">{lis}</ul>'
            '<p class="fineprint">This compares feed state. It does not identify who '
            "made a change or why.</p>"
        )
    if not rows and not cleared_html:
        rows = "<p>No category changes since the last check.</p>"
    return rows + cleared_html


def _brief_ntd_blocks(artifact: dict[str, Any]) -> tuple[str, str, str]:
    readiness = presented_ntd_readiness(artifact) or {}
    ntd_status = str(readiness.get("status", "unknown"))
    ntd_label = _NTD_LABELS.get(ntd_status, ntd_status)
    pillar_rows = "".join(
        f"<dt>{esc(_NTD_PILLAR_NAMES.get(p.get('key', ''), p.get('key', '')))} "
        f'<span class="ntd-status {_ntd_status_class(str(p.get("status", "")))}">'
        f"{esc(_NTD_LABELS.get(str(p.get('status', '')), str(p.get('status', ''))))}</span></dt>"
        f"<dd>{esc(str(p.get('detail', '')))}</dd>"
        for p in readiness.get("pillars", [])
    )
    ntd_html = (
        f'<p class="brief-ntd-summary">{esc(str(readiness.get("summary", "")))}</p>'
        f'<dl class="brief-ntd">{pillar_rows}</dl>'
        if readiness
        else ""
    )
    align = _current_alignment(artifact) or {}
    align_html = ""
    if align and align.get("status") != "missing":
        a_status = str(align.get("status", "unknown"))
        a_label = _NTD_ALIGN_LABELS.get(a_status, a_status)
        body = esc(str(align.get("detail", "")))
        if align.get("fix"):
            body += f" {esc(str(align.get('fix')))}"
        align_html = (
            f'<p class="brief-align"><strong>agency_id equals NTD ID (optional):</strong> '
            f"{esc(a_label)}. {body}</p>"
        )
    return ntd_label, ntd_html, align_html


def _brief_facts_list(artifact: dict[str, Any], location_label: str) -> list[str]:
    fresh = artifact.get("categories", {}).get("freshness", {}).get("details", {})
    days = fresh.get("days_until_expiry")
    horizon_status = resolve_service_horizon_status(fresh, artifact.get("snapshot_date"))
    if isinstance(days, (int, float)) and not isinstance(days, bool):
        days_int = int(days)
        if horizon_status == "unusually_distant":
            end = fresh.get("effective_expiry_date")
            through = f" through {esc(str(end))}" if end else " unusually far ahead"
            expiry = (
                f"The feed states that service is published{through}. Confirm that this "
                "end date is intentional before relying on it as a maintenance signal."
            )
        else:
            expiry = (
                "Feed has expired." if days_int <= 0 else f"{days_int} days of service data remain."
            )
        if fresh.get("last_service_date"):
            expiry += f" Last service date {esc(str(fresh['last_service_date']))}."
    else:
        expiry = "Expiry date not stated in the feed."
    feed = artifact.get("feed", {})
    facts = [
        f"<dt>Feed URL</dt><dd>{esc(str(feed.get('static_url', '')))}</dd>",
        f"<dt>Last checked</dt><dd>{esc(str(artifact.get('snapshot_date', '')))}</dd>",
        f"<dt>Service window</dt><dd>{expiry}</dd>",
    ]
    if fresh.get("feed_version"):
        facts.append(f"<dt>Feed version</dt><dd>{esc(str(fresh['feed_version']))}</dd>")
    comp = artifact.get("categories", {}).get("completeness", {}).get("details", {})
    contact = comp.get("agency_url") or comp.get("agency_contact")
    if contact:
        facts.append(f"<dt>Agency contact</dt><dd>{esc(str(contact))}</dd>")
    if location_label:
        facts.append(f"<dt>Location</dt><dd>{esc(location_label)}</dd>")
    return facts


def _brief_standards_html(country: str, dir_record: dict[str, Any] | None, where: object) -> str:
    guidance = guidance_for(
        country,
        str((dir_record or {}).get("subdivision_code") or ""),
        str(where or ""),
    )
    local_guidance = guidance["jurisdiction"] or guidance["support"]
    if not local_guidance:
        return ""
    std_lead = (
        f"The published guideline in {esc(str(where))} is "
        if local_guidance.get("kind") == "guideline"
        else "A local transit-data support resource is "
    )
    return (
        '<section aria-labelledby="brief-std-h">'
        '<h2 id="brief-std-h">The bar this score answers to</h2>'
        f'<p class="brief-standards">{std_lead}'
        f'<a href="{esc(local_guidance["url"])}">{esc(local_guidance["name"])}</a>. '
        f"{esc(local_guidance['note'])}</p></section>"
    )


def _render_brief(
    artifact: dict[str, Any],
    history: list[dict[str, Any]] | None = None,
    prev_artifact: dict[str, Any] | None = None,
    dir_record: dict[str, Any] | None = None,
    liveness: dict[str, Any] | None = None,
    program_ids: set[str] | None = None,
    effort_bands: dict[str, str] | None = None,
    feed_context: FeedContext | None = None,
) -> str:
    """A calm, print-clean one-page brief for a program liaison to have open or
    printed during an agency check-in. Renders only precomputed artifact fields:
    the grade and trend, what changed since the last check, the top three fixes,
    NTD readiness and ID alignment, the state guideline the score answers to,
    the ready-to-send outreach note when the feed has lapsed, and the key facts
    about the feed. ``program_ids`` is the set of published rollup slugs, so the
    portfolio backlink renders only when the state's rollup page exists.
    Designed to fit one page and to print black-on-white."""
    agency_id = artifact["agency"]["id"]
    agency_name = artifact["agency"]["name"]
    overall = artifact["overall"]
    canonical = f"{BASE_URL}/agency/{agency_id}/brief/"
    location_record = dict(dir_record or {})
    location_record["country"] = location_record.get("country") or artifact.get("agency", {}).get(
        "country", "US"
    )
    location_label = _location_label(location_record) if dir_record else ""

    fixes = artifact.get("top_fixes", [])[:3]
    if fixes:
        fix_items = "".join(
            f'<li class="brief-fix"{_finding_card_attrs(f)}>'
            f'<p class="brief-fix-do">{esc(f.get("fix", ""))}</p>'
            f'<p class="brief-fix-why">{esc(f.get("what", ""))} {esc(f.get("why", ""))}</p>'
            f'<p class="brief-fix-why">{esc(_reach_line(f, artifact))}</p>'
            f'<p class="brief-fix-eta">Effort: {esc(f.get("effort", ""))}</p>'
            f"{_effort_band_html(str(f.get('code', '')), effort_bands)}</li>"
            for f in fixes
        )
        fixes_html = f'<ol class="brief-fixes">{fix_items}</ol>' + _consequence_context_html(
            artifact, feed_context, "brief-consequence-h"
        )
    else:
        fixes_html = "<p>Nothing urgent. This feed passed every check we translate into a fix.</p>"

    ntd_label, ntd_html, align_html = _brief_ntd_blocks(artifact)
    facts = _brief_facts_list(artifact, location_label)
    where = (dir_record or {}).get("state")
    portfolio_html = _portfolio_pointer(
        dir_record,
        artifact,
        program_ids,
        css_class="brief-portfolio no-print",
        tail="see where this agency sits among the other feeds in that group before the call.",
    )
    country = str(
        (dir_record or {}).get("country") or artifact.get("agency", {}).get("country") or "US"
    )
    standards_html = _brief_standards_html(country, dir_record, where)

    # The ready-to-send outreach note, on the brief itself, so an expired feed's
    # highest-urgency artifact is in hand mid-call rather than a page away. A
    # blockquote prints cleanly; the full page keeps the copy button.
    note = _outreach_note(artifact, f"{BASE_URL}/agency/{agency_id}/")
    outreach_html = (
        (
            '<section aria-labelledby="brief-note-h">'
            '<h2 id="brief-note-h">Ready to send to the agency</h2>'
            f'<blockquote class="brief-outreach">{esc(note)}</blockquote>'
            '<p class="no-print"><a href="/agency/'
            f'{esc(agency_id)}/#send-note">Copy this note from the full scorecard.</a></p>'
            "</section>"
        )
        if note
        else ""
    )

    cleared = _cleared_findings(prev_artifact, artifact)
    ntd_section = ""
    if country.upper() == "US":
        ntd_section = f"""    <section aria-labelledby="brief-ntd-h">
      <h2 id="brief-ntd-h">NTD GTFS readiness: {esc(ntd_label)}</h2>
      {ntd_html}
      {align_html}
    </section>"""
    call_prompt = (
        "confirm the feed is current and the NTD details line up"
        if country.upper() == "US"
        else "confirm the feed is current and the rider information is complete"
    )
    body = f"""    <div class="brief brief-call">
    <p class="brief-nav no-print"><a href="/agency/{esc(agency_id)}/">&larr; Back to the full scorecard</a></p>
    <header class="brief-head">
      <p class="brief-kicker">Call-prep brief &middot; checked {esc(str(artifact.get("snapshot_date", "")))}</p>
      <h1 class="brief-title">{esc(agency_name)}</h1>
      <p class="brief-grade">Grade {esc(str(overall["grade"]))} &middot; {esc(str(overall["score"]))} / 100{_brief_partial_html(artifact)}</p>
      <p class="brief-trend">{_brief_trend_line(history)}</p>{_mirror_caveat_html(artifact, "brief-trend")}
      <p class="brief-forcall">For this call: lead with the grade and the three fixes below, then
        {call_prompt}. Each fix is framed as a next step,
        not a failure.</p>
    </header>
    <section aria-labelledby="brief-changed-h">
      <h2 id="brief-changed-h">What changed since the last check</h2>
      {_brief_changed_section(history, cleared)}
    </section>
    <section aria-labelledby="brief-fixes-h">
      <h2 id="brief-fixes-h">Top three things to fix</h2>
      {fixes_html}
    </section>
    {_finding_handoff(artifact, agency_id, f"/agency/{agency_id}/brief/")}
    {outreach_html}
{ntd_section}
    {standards_html}
    <section aria-labelledby="brief-facts-h">
      <h2 id="brief-facts-h">Key facts</h2>
      <dl class="brief-facts">{"".join(facts)}</dl>
    </section>
    {portfolio_html}
    <p class="brief-foot">A data-quality and completeness read to support an agency conversation.
      Not an official compliance determination. Rubric v{esc(str(artifact.get("rubric_version", "—")))},
      validator {esc(str(artifact.get("validator_version", "—")))}.</p>
    </div>"""
    body = "\n".join(line.rstrip() for line in body.splitlines())
    scope_detail = "NTD readiness" if country.upper() == "US" else "guidance"
    desc = (
        f"Call-prep brief for {agency_name}: grade "
        f"{qualified_grade(overall['grade'], grade_qualifier(artifact))}, top fixes, "
        f"{scope_detail}, and key feed facts on one page."
    )
    title = f"{agency_name} call-prep brief — GTFS Scorecard"
    return _page(
        title=title,
        description=desc,
        canonical=canonical,
        body=body,
        robots="noindex,follow",
        country_code=country,
    )


def _render_board_page(
    artifact: dict[str, Any],
    history: list[dict[str, Any]] | None = None,
    prev_artifact: dict[str, Any] | None = None,
    dir_record: dict[str, Any] | None = None,
    effort_bands: dict[str, str] | None = None,
    feed_context: FeedContext | None = None,
) -> str:
    """A one-page summary written for an agency's board packet (docs/
    RESEARCH-ROADMAP.md E6). The call brief prepares the liaison; this page is
    what the manager hands to board members, so it explains what the grade
    measures, leads with progress, and frames the remaining fixes as the asks.
    Renders only precomputed artifact fields and prints black-on-white."""
    agency_id = artifact["agency"]["id"]
    agency_name = artifact["agency"]["name"]
    overall = artifact["overall"]
    canonical = f"{BASE_URL}/agency/{agency_id}/board/"
    country = str(
        (dir_record or {}).get("country") or artifact.get("agency", {}).get("country") or "US"
    )

    # Progress first. A compatible later check can show that a finding is no
    # longer reported, but not who acted or why.
    cleared = _cleared_findings(prev_artifact, artifact)
    if cleared:
        wins = "".join(f"<li>{esc(what)}</li>" for _code, what in cleared)
        noun = "finding" if len(cleared) == 1 else "findings"
        progress_html = (
            f"<p>Since the previous compatible check, {len(cleared)} {noun} "
            f"{'was' if len(cleared) == 1 else 'were'} no longer reported:</p>"
            f'<ul class="brief-cleared">{wins}</ul>'
            '<p class="fineprint">This records feed state, not who made a change or why.</p>'
        )
    else:
        progress_html = (
            "<p>No newly cleared items this period. The score and trend above "
            "reflect the mirror copy described above, which may not match the "
            "feed the agency publishes today.</p>"
            if mirror_copy_caveat(artifact)
            else "<p>No newly cleared items this period. The score and trend above "
            "reflect where the feed stands today.</p>"
        )

    # The asks: the same top three fixes the scorecard leads with, framed for a
    # body that approves staff time rather than one that edits the feed.
    fixes = artifact.get("top_fixes", [])[:3]
    if fixes:
        ask_items = "".join(
            f'<li class="brief-fix"{_finding_card_attrs(f)}>'
            f'<p class="brief-fix-do">{esc(f.get("fix", ""))}</p>'
            f'<p class="brief-fix-why">{esc(f.get("what", ""))} {esc(f.get("why", ""))}</p>'
            f'<p class="brief-fix-why">{esc(_reach_line(f, artifact))}</p>'
            f'<p class="brief-fix-eta">Estimated effort: {esc(f.get("effort", ""))}</p>'
            f"{_effort_band_html(str(f.get('code', '')), effort_bands)}</li>"
            for f in fixes
        )
        asks_html = (
            "<p>Three improvements, in priority order, each sized so the board "
            "can see what it is approving:</p>"
            f'<ol class="brief-fixes">{ask_items}</ol>'
            + _consequence_context_html(artifact, feed_context, "board-consequence-h")
        )
    else:
        asks_html = (
            "<p>None at this time. The feed passes every check the scorecard "
            "translates into a fix; the ask is continued upkeep.</p>"
        )

    who_makes = ""
    tool = detect_tool(artifact.get("feed", {}).get("static_url"))
    if tool and fixes:
        who_makes = f'<p class="brief-fix-why">{esc(tool.fix_path)}</p>'

    body = f"""    <div class="brief brief-board">
    <p class="brief-nav no-print"><a href="/agency/{esc(agency_id)}/">&larr; Back to the full scorecard</a></p>
    <header class="brief-head">
      <p class="brief-kicker">Board packet &middot; transit data quality &middot; checked {esc(str(artifact.get("snapshot_date", "")))}</p>
      <h1 class="brief-title">{esc(agency_name)}</h1>
      <p class="brief-grade">Grade {esc(str(overall["grade"]))} &middot; {esc(str(overall["score"]))} / 100{_brief_partial_html(artifact)}</p>
      <p class="brief-trend">{_brief_trend_line(history)}</p>{_mirror_caveat_html(artifact, "brief-trend")}
    </header>
    <section aria-labelledby="board-what-h">
      <h2 id="board-what-h">What this grade measures</h2>
      <p>The quality of the schedule data in the feed scored here for trip-planning
      apps: whether riders using Google Maps, Apple Maps, or Transit see current,
      correct, and complete information. It measures the data feed, not service
      quality or operations.</p>
    </section>
    <section aria-labelledby="board-progress-h">
      <h2 id="board-progress-h">Progress this period</h2>
      {progress_html}
    </section>
    <section aria-labelledby="board-asks-h">
      <h2 id="board-asks-h">What needs attention next</h2>
      {asks_html}
      {who_makes}
    </section>
    {_finding_handoff(artifact, agency_id, f"/agency/{agency_id}/board/")}
    <p class="brief-foot">Produced by the GTFS Scorecard, an open-source data quality
      tool. A data-quality read to support the board conversation, not an official
      compliance determination. Live scorecard: {esc(f"{BASE_URL}/agency/{agency_id}/")}.
      Rubric v{esc(str(artifact.get("rubric_version", "—")))},
      validator {esc(str(artifact.get("validator_version", "—")))}.</p>
    </div>"""
    desc = (
        f"Board-packet one-pager for {agency_name}: grade "
        f"{qualified_grade(overall['grade'], grade_qualifier(artifact))}, progress "
        "this period, and the next asks, on one printable page."
    )
    title = f"{agency_name} board one-pager — GTFS Scorecard"
    return _page(
        title=title,
        description=desc,
        canonical=canonical,
        body=body,
        robots="noindex,follow",
        country_code=country,
    )


def _receipt_anchor(receipt: dict[str, str]) -> str:
    """A stable fragment id for one receipt, so its link survives re-renders."""
    return f"r-{receipt.get('cleared', '')}-{receipt.get('code', '')}"


#: A clearance log with fewer entries than this is a few list items under the
#: agency's name: thin next to the agency page it belongs to, so it stays
#: reachable (linked from the scorecard, followed) but out of the index and the
#: sitemap. It becomes indexable on its own once it records enough clearances.
FIXLOG_INDEX_MIN_RECEIPTS = 3


def fixlog_is_indexable(receipts: list[dict[str, str]]) -> bool:
    """Whether a clearance log is substantial enough to index and list."""
    return len(receipts) >= FIXLOG_INDEX_MIN_RECEIPTS


#: ADR 0080: the clearance logs that earned a search impression, written by
#: scripts/clearance_log_sitemap_list.py from a Search Console export.
CLEARANCE_SITEMAP_LIST = Path("data") / "clearance-logs-in-sitemap.json"


def load_clearance_sitemap_ids(root: Path) -> frozenset[str] | None:
    """Agency ids whose clearance log the sitemap may list, or ``None``.

    ``None`` (no list, or one that cannot be read) lists every indexable log,
    which is the rule before ADR 0080, so losing the file never drops a page
    from the sitemap that the old rule would list.
    """
    path = root / CLEARANCE_SITEMAP_LIST
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        print(f"warning: {path} unreadable, listing every indexable log: {exc}", file=sys.stderr)
        return None
    ids = data.get("agency_ids") if isinstance(data, dict) else None
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
        print(
            f"warning: {path} has no agency_ids list; listing every indexable log", file=sys.stderr
        )
        return None
    return frozenset(ids)


def fixlog_in_sitemap(
    agency_id: str, receipts: list[dict[str, str]], listed: frozenset[str] | None
) -> bool:
    """Whether the sitemap lists this clearance log (ADR 0080).

    Only an indexable log is ever listed. Of those, only one that earned a
    search impression is, when the list is available. A log left out stays
    indexable and linked from its scorecard and the directory: this is a
    sitemap rule, never a noindex.
    """
    return fixlog_is_indexable(receipts) and (listed is None or agency_id in listed)


def _render_fixlog_page(
    artifact: dict[str, Any],
    receipts: list[dict[str, str]],
    dir_record: dict[str, Any] | None = None,
    seo_metadata: AgencySeoMetadata | None = None,
) -> str:
    """The durable clearance log (/agency/<id>/fixes/), newest first.

    Each receipt says only that one compatible check found a code and a later
    check did not. It is a citable check result, not causal proof that a named
    agency, vendor, or intervention produced the change.
    """
    agency_id = artifact["agency"]["id"]
    agency_name = artifact["agency"]["name"]
    canonical = f"{BASE_URL}/agency/{agency_id}/fixes/"

    items = []
    for r in sorted(
        receipts, key=lambda r: (r.get("cleared", ""), r.get("code", "")), reverse=True
    ):
        code = r.get("code", "")
        anchor = _receipt_anchor(r)
        guide = (
            f' <a href="/fix/{esc(code)}/">What this finding means</a>.'
            if code in FIX_CODES_WITH_PAGES
            else ""
        )
        items.append(
            f'<li class="cleared-row" id="{esc(anchor)}">'
            f'<span class="cleared-mark" aria-hidden="true">&#10003;</span> '
            f'{esc(r.get("what", ""))} <span class="code">({esc(code)})</span> '
            f"Reported through {esc(r.get('last_seen', ''))}; the {esc(r.get('cleared', ''))} "
            f"check verified it gone.{guide} "
            f'<a href="#{esc(anchor)}" aria-label="Link to this fix record">Link</a></li>'
        )

    # The first line leads to the scorecard (the 2026-11 IA): this log outranks
    # the scorecard for some "<agency> gtfs" searches, and those readers came
    # for the feed URL and the grade, which live on the scorecard.
    body = f"""    <p class="brief-nav fixlog-lead">Feed URL and current grade: <a href="/agency/{esc(agency_id)}/"><bdi>{esc(agency_name)}</bdi> scorecard</a></p>
    <header class="page-head">
      <h1 class="page-title">Finding clearance log: {esc(agency_name)}</h1>
      <p class="page-lede">A dated record of findings that appeared in one compatible
      check and were absent from a later one. Each entry keeps its own link so the check
      result can be cited without guessing who changed the feed or why.</p>
    </header>
    <section aria-labelledby="fixlog-h">
      <h2 class="section-title" id="fixlog-h">{len(receipts)} verified finding {"clearance" if len(receipts) == 1 else "clearances"}</h2>
      <ul class="cleared-list">{"".join(items)}</ul>
      <p class="fineprint">Verified means the later check used the same complete producer
      contract, measured the finding's category, and stopped reporting its code. It does
      not establish who acted, why the feed changed, or how much work it took. A finding
      that returns and clears again appears as a separate entry.</p>
      <p class="fixloop-close">This is the comparable-feed check in the guided change flow.
      Pair a clearance with the owner or vendor's action record when you need evidence of a
      specific intervention. <a href="/agency/{esc(agency_id)}/">Return to the current scorecard</a>.</p>
    </section>"""
    metadata = seo_metadata or _agency_seo_metadata(
        agency_name,
        location_label=_location_label(dir_record),
    )
    if not metadata.identity or not metadata.title.startswith(metadata.identity):
        raise ValueError(f"agency SEO title has an unexpected shape for {agency_name!r}")
    # The planned identity can take up to 42 of the 60 characters (the agency
    # title keeps a long name whole by dropping to the 18-character " GTFS feed
    # quality" suffix), which leaves too little for this page's 19-character
    # suffix. _derived_page_title reuses the identity when the suffix fits and
    # otherwise refits it with the agency title's own rules, and the planner
    # keeps the result corpus-unique, so the title is always within budget and
    # an over-long name never aborts the render.
    if metadata.clearance_title:
        title, identity = metadata.clearance_title, metadata.clearance_identity
    else:
        title, identity = _derived_page_title(metadata, _CLEARANCE_SUFFIX)
    clearance_label = "clearance" if len(receipts) == 1 else "clearances"
    lead = f"Dated, linkable record of {len(receipts)} finding {clearance_label} observed for "
    desc = f"{lead}{_ellipsize_words(identity, max(1, _DESC_MAX - len(lead) - 1))}."
    country = str(
        (dir_record or {}).get("country") or artifact.get("agency", {}).get("country") or "US"
    )
    return _page(
        title=title,
        description=desc,
        canonical=canonical,
        body=body,
        country_code=country,
        robots=None if fixlog_is_indexable(receipts) else "noindex,follow",
    )


#: Reader-facing names for the beyond-the-grade checks, used when one of them
#: could not run and the page has to say which.
_RECOMMENDATION_CHECK_NAMES = {"fares": "fare detail", "flex": "on-demand service"}


def _sentence_list(items: list[str]) -> str:
    """ "a", "a and b", "a, b and c" — for naming checks in a sentence."""
    if len(items) <= 1:
        return items[0] if items else ""
    return f"{', '.join(items[:-1])} and {items[-1]}"


def _recommendations_section(artifact: dict[str, Any]) -> str:
    """Beyond-the-grade opportunities (fares, on-demand service) attached to the
    artifact at score time. These do not affect the grade; empty when there is
    nothing to suggest. Accessibility-depth items (EXP-05) are excluded here --
    they get their own celebrated presentation in the Rider experience card's
    accessibility sub-score (see `_accessibility_depth_signals`), not this
    generic list, per the ideation item's "celebrated sub-score" bar."""
    recs = [
        r for r in (artifact.get("recommendations") or []) if r.get("category") != "accessibility"
    ]
    # Named separately from the rows: a check that could not run has no rows to
    # show, and an empty list here would otherwise read as "nothing to suggest".
    unmeasured = [
        _RECOMMENDATION_CHECK_NAMES.get(c, c)
        for c in (artifact.get("recommendations_not_measured") or [])
        if c != "accessibility"
    ]
    if not recs and not unmeasured:
        return ""
    note = ""
    if unmeasured:
        checks = _sentence_list(unmeasured)
        was = "check" if len(unmeasured) == 1 else "checks"
        note = (
            f'<p class="rec-not-measured">The {checks} {was} could not run over this feed, '
            "so nothing here speaks to them.</p>"
        )
    items = []
    for rec in recs:
        what = esc(str(rec.get("what", "")))
        fix = esc(str(rec.get("fix", "")))
        items.append(
            f'<li class="rec"><p class="rec-what">{what}</p>'
            f'<p class="rec-fix"><strong>Consider:</strong> {fix}</p></li>'
        )
    return (
        '<section aria-labelledby="recs-h"><h2 class="section-title" id="recs-h">'
        "Beyond the grade</h2>"
        '<p class="page-lede">Opportunities that do not change your grade today: fare detail, '
        "on-demand service, and deeper accessibility data.</p>"
        f'{note}<ul class="recs">{"".join(items)}</ul></section>'
    )


def _autofix_section(artifact: dict[str, Any]) -> str:
    """Describe the safe mechanical subset that a user can run locally.

    The autofix engine (autofix.py) makes only changes that have one certain
    edit (surrounding whitespace, shouting stop and route names) and leaves the
    feed otherwise byte-for-byte. Legacy artifacts may carry a public download
    URL, but this renderer deliberately ignores it: the service does not publish
    modified copies of agency feeds. Empty when the artifact carries no autofix
    block or found nothing to change."""
    autofix = artifact.get("autofix")
    if not autofix or not autofix.get("available"):
        return ""
    rows = []
    for fix in autofix.get("fixes", []):
        label = esc(str(fix.get("label", "")))
        count = fix.get("count", 0)
        noun = "change" if count == 1 else "changes"
        examples = fix.get("examples") or []
        example_html = (
            f'<p class="autofix-example">For example: {esc(str(examples[0]))}</p>'
            if examples
            else ""
        )
        rows.append(
            f'<li class="autofix-item"><p class="autofix-label">{label} '
            f'<span class="count">{count} {noun}</span></p>{example_html}</li>'
        )
    action = (
        '<p class="autofix-cli">Run it locally on a copy of the feed you control: '
        "<code>scorecard autofix &lt;feed.zip&gt; --out corrected.zip</code></p>"
    )
    return (
        '<section aria-labelledby="autofix-h"><h2 class="section-title" id="autofix-h">'
        "Safe fixes you can run locally</h2>"
        '<p class="page-lede">The local command applies only these mechanical changes to a copy '
        "you control. The scorecard does not publish a modified feed. Review the diff before you "
        "publish through your usual process.</p>"
        f'<ul class="autofix-list">{"".join(rows)}</ul>{action}</section>'
    )


def _anomaly_note(history: list[dict[str, Any]] | None) -> str:
    """A heads-up when the most recent check looks like a transient glitch rather
    than a real change (a one-day cliff or a calendar that jumped backward), so a
    reader doesn't over-react to a vendor export blip. Empty when nothing is off."""
    anomaly = latest_anomaly(current_producer_contract_suffix(history or []))
    if anomaly is None:
        return ""
    return (
        f'<p class="anomaly-note"><strong>Heads-up:</strong> {esc(anomaly.detail)} '
        f"(checked {esc(anomaly.date)}). This can be a brief vendor export glitch; "
        "watch the next update before acting.</p>"
    )


def _google_gate_line(artifact: dict[str, Any], now: dt.datetime | None = None) -> str:
    """The "will riders see me?" line: whether the feed clears the Google/Apple
    Maps bar of at least four weeks of upcoming service, the de-facto gate for
    staying on the map. When the feed also carries validator errors, say so
    here, because errors are the other thing Maps onboarding checks; a low
    warning-driven grade alone does not remove an agency from riders' apps,
    and this line is where that worry gets answered. ``now`` follows
    render_site's frozen instant so the "days of service ahead" prose is
    reproducible (the golden test relies on that); it defaults to real time."""
    gate = google_from_artifact(artifact, (now or dt.datetime.now(dt.UTC)).date())
    label = {"pass": "Clears", "at_risk": "At risk for", "fail": "Below"}.get(
        gate.status, gate.status
    )
    correctness = artifact.get("categories", {}).get("correctness", {})
    errors = sum(
        int(f.get("count", 0) or 0)
        for f in correctness.get("findings", [])
        if str(f.get("severity", "")).upper() == "ERROR"
    )
    if errors:
        plural = "s" if errors != 1 else ""
        errors_note = (
            f" The feed also carries {errors} validator error{plural}, the other thing "
            "Maps checks at onboarding; the findings below name each fix."
        )
    elif gate.status == "pass":
        errors_note = (
            " No validator errors either, so riders keep seeing this agency in their "
            "trip planners; warnings lower the grade here but do not remove a feed "
            "from Maps."
        )
    else:
        errors_note = ""
    return (
        f'<p class="gate-line"><span class="gate-{gate.status}">{label}</span> '
        f"the Google and Apple Maps four-week coverage bar. {esc(gate.detail)}{errors_note}</p>"
    )


_NTD_LABELS = {
    "flex_only": "Flex-only feed",
    "ready": "Ready",
    "at_risk": "Needs attention",
    "not_ready": "Not ready",
    # A pillar nobody measured. Same wording the optional-equality row already
    # uses for its unchecked case, so an unmeasured dimension never borrows the
    # "Needs attention" badge that genuine failures carry.
    "not_checked": "Not checked yet",
}
_NTD_PILLAR_NAMES = {
    "published": "Published",
    "valid": "Valid",
    "current": "Current",
    "agency_id": "agency_id provided",
}
# Status to badge class. "not_checked" reuses the neutral class the equality row
# already uses, rather than the warning color that reads as a defect.
_NTD_STATUS_CLASSES = {
    "flex_only": "ntd-unknown",
    "ready": "ntd-ready",
    "at_risk": "ntd-at_risk",
    "not_ready": "ntd-not_ready",
    "not_checked": "ntd-unknown",
}


def _ntd_status_class(status: str) -> str:
    return _NTD_STATUS_CLASSES.get(status, "ntd-unknown")


# Equality between agency_id and the five-digit NTD ID is optional, separate
# from the required agency_id presence pillar, and carries no score. A mismatch
# therefore reads neutrally. A missing value is handled by the readiness pillar
# and the equality row is omitted.
_NTD_ALIGN_LABELS = {
    "aligned": "Equal",
    "mismatch": "Different (allowed)",
    "missing": "Not available",
    "unknown": "Not checked yet",
}
_NTD_ALIGN_CLASSES = {
    "aligned": "ntd-ready",
    "mismatch": "ntd-unknown",
    "missing": "ntd-unknown",
    "unknown": "ntd-unknown",
}


def _current_alignment(artifact: dict[str, Any]) -> dict[str, Any] | None:
    """The agency_id / NTD-ID equality block, re-worded at render time.

    Artifacts store the alignment verdict's prose at score time, so a feed not
    re-scored since the July 2025 final-rule copy fix can still carry the old
    prescriptive "should be your NTD ID by report year 2026" text. The stored
    inputs (feed_agency_ids, ntd_id) let us recompute the current wording here,
    so every rendered page distinguishes required agency_id presence from
    optional equality regardless of artifact age. The stored block is the
    fallback when the inputs are absent."""
    align = artifact.get("ntd_id_alignment")
    if not align:
        return None
    ids = align.get("feed_agency_ids")
    if isinstance(ids, list):
        from .ntd import assess_id_alignment

        return assess_id_alignment([str(v) for v in ids], str(align.get("ntd_id") or "")).to_dict()
    return dict(align)


def _ntd_id_alignment_html(artifact: dict[str, Any]) -> str:
    """Render the optional NTD-ID equality line when it can be compared.

    RY2026 requires agency_id presence and a P-50 crosswalk, but not equality to
    the five-digit NTD ID. Missing presence is already shown as a readiness
    pillar, so this neutral, zero-deduction row is omitted when there is no value
    to compare. It is also absent for artifacts that predate the check."""
    align = _current_alignment(artifact)
    if not align or align.get("status") == "missing":
        return ""
    status = str(align.get("status", "unknown"))
    label = _NTD_ALIGN_LABELS.get(status, status)
    cls = _NTD_ALIGN_CLASSES.get(status, "ntd-unknown")
    detail = str(align.get("detail", ""))
    fix = str(align.get("fix", ""))
    body = esc(detail)
    if fix:
        body += f" {esc(fix)}"
    return (
        '<dl class="standards-list">'
        f'<dt>agency_id equals your NTD ID (optional) <span class="ntd-status {cls}">'
        f"{esc(label)}</span></dt><dd>{body}</dd></dl>"
    )


def _current_shapes_readiness(artifact: dict[str, Any]) -> dict[str, Any] | None:
    """The shapes readiness block, re-worded at render time from the stored trip
    counts, the same way ``_current_alignment`` re-words the agency_id check —
    so a wording fix reaches every page without a rescore."""
    shapes = artifact.get("shapes_readiness")
    if not shapes:
        return None
    total = shapes.get("total_trips")
    with_shape = shapes.get("trips_with_shape")
    if isinstance(total, int) and isinstance(with_shape, int):
        from .ntd import assess_shapes_readiness

        return assess_shapes_readiness(
            total, with_shape, flex_only=shapes.get("flex_only") is True
        ).to_dict()
    return dict(shapes)


def _shapes_readiness_html(artifact: dict[str, Any]) -> str:
    """Render the shapes.txt readiness line, when the check ran for this feed.

    FTA's July 2025 final rule requires shapes.txt from Reduced, Rural, and
    Tribal NTD reporters starting Report Year 2026 (Full Reporters, RY2025).
    Absent for artifacts that predate the check."""
    shapes = _current_shapes_readiness(artifact)
    if not shapes:
        return ""
    status = str(shapes.get("status", "not_ready"))
    label = _NTD_LABELS.get(status, status)
    detail = str(shapes.get("detail", ""))
    fix = str(shapes.get("fix", ""))
    body = esc(detail)
    if fix:
        body += f" {esc(fix)}"
    return (
        '<dl class="standards-list">'
        f'<dt>shapes.txt covers your trips <span class="ntd-status {_ntd_status_class(status)}">'
        f"{esc(label)}</span></dt><dd>{body}</dd></dl>"
    )


def _reach_line(fix: dict[str, Any], artifact: dict[str, Any]) -> str:
    """What fixing this finding covers, computed from the artifact's own counts.

    Read from the artifact rather than from its stored ``consequence`` block, so a
    record published before schema 1.19 gets the same sentence.
    """
    from .consequence import reach_for, reach_sentence

    return reach_sentence(reach_for(fix, artifact))


# Stated under every consequence block. It says what the two joined numbers are
# not: a ranking, or an input to the grade or the fix order.
_CONSEQUENCE_NOT_A_RANKING = NOT_A_RANKING


def _consequence_context_html(
    artifact: dict[str, Any], feed_context: FeedContext | None, heading_id: str
) -> str:
    """Rider-trips and need for the feed behind the fixes, joined at render time.

    Each line is either a number with its source and snapshot date or the reason
    there is none. ``feed_context=None`` means the caller holds no snapshots, and
    the block then says that plainly rather than going quiet (issue #367).
    """
    from .consequence import join_feed_context

    context = feed_context if feed_context is not None else join_feed_context(artifact)
    items = "".join(f"<li>{esc(line)}</li>" for line in context.lines())
    return (
        f'<div class="consequence"><h3 id="{esc(heading_id)}">{esc(CONTEXT_HEADING)}</h3>'
        f"<ul>{items}</ul>"
        f'<p class="fineprint">{esc(_CONSEQUENCE_NOT_A_RANKING)}</p></div>'
    )


_CIMD_TIER_PHRASE = {"high": "higher need", "moderate": "moderate need", "lower": "lower need"}


def _canada_equity_section(artifact: dict[str, Any]) -> str:
    """A within-Canada served-area need reading from the CIMD, for Canadian
    agencies only (ADR 0027).

    The tier maps economic dependency and situational vulnerability in the areas
    a feed serves onto a within-Canada quintile. It is a Canadian measure and is
    not comparable to the US ACS need tier. The CIMD excludes the territories, so
    a feed there (e.g. Yukon) shows a neutral no-coverage note instead.

    A CA agency the overlay has not computed yet (no ``canada_equity`` record:
    the command has not run, or the agency is new) shows nothing, so the "not
    covered" note is reserved for feeds that were actually queried and fell
    outside CIMD coverage."""
    if artifact.get("agency", {}).get("country", "US") != "CA":
        return ""
    ce = artifact.get("canada_equity")
    if not ce:
        return ""  # not computed yet -> show nothing, not a false territories note
    phrase = _CIMD_TIER_PHRASE.get(ce.get("need_tier") or "")
    if phrase:
        body = (
            "In the areas this feed serves, the Canadian Index of Multiple Deprivation reads as "
            f"<strong>{esc(phrase)}</strong>, a within-Canada measure of economic dependency and "
            "situational vulnerability. Current, complete data matters most where need is highest."
        )
    else:
        body = (
            "The Canadian Index of Multiple Deprivation does not cover the territories, so there is "
            "no served-area need reading for this feed. The data-quality grade above still applies."
        )
    return (
        '<section aria-labelledby="cimd-h" class="feed-details">'
        '<h2 class="section-title" id="cimd-h">Who this service reaches</h2>'
        f'<p class="page-lede">{body}</p></section>'
    )


def _ntd_section(artifact: dict[str, Any]) -> str:
    """Map this feed's scores onto the FTA National Transit Database GTFS
    requirement, so an agency facing annual D-10 certification gets a direct
    'is my feed ready?' read. Four pillars (published, valid, current, agency_id),
    each labeled in text as well as color so status never relies on color alone.

    US-only: a non-US agency (agency.country != "US") has no FTA NTD, so this
    returns "" and the page shows just the GTFS-quality rubric. See ADR 0026.

    Gated on ``presented_readiness``, which returns None when the artifact
    carries no stored ``ntd_readiness``. Calling the assessor directly here used
    to synthesize a verdict for feeds the pipeline had never assessed, so the
    standalone HTML showed a readiness box that the SPA and the API both omitted
    for the same artifact. The three surfaces now agree: no stored readiness, no
    box."""
    if artifact.get("agency", {}).get("country", "US") != "US":
        return ""
    readiness = presented_ntd_readiness(artifact)
    if not readiness:
        return ""
    pillars = readiness.get("pillars", [])
    rows = []
    for pillar in pillars:
        status = str(pillar.get("status", ""))
        label = _NTD_LABELS.get(status, status)
        key = str(pillar.get("key", ""))
        name = _NTD_PILLAR_NAMES.get(key, key)
        rows.append(
            f'<dt>{esc(name)} <span class="ntd-status {_ntd_status_class(status)}">'
            f"{esc(label)}</span></dt>"
            f"<dd>{esc(str(pillar.get('detail', '')))}</dd>"
        )
    readiness_status = str(readiness.get("status", ""))
    overall = _NTD_LABELS.get(readiness_status, readiness_status)
    # Curator-recorded reporting arrangement (a shared regional feed, an FTA
    # waiver): shown with the verdict so those agencies are never read as
    # flagged for identity or coverage they do not own (R15).
    ntd_note = str(artifact.get("agency", {}).get("ntd_note") or "").strip()
    note_html = (
        f'<p class="operating-note"><span aria-hidden="true">&#9432;</span> {esc(ntd_note)}</p>'
        if ntd_note
        else ""
    )
    # The shapes.txt requirement is only stated when this page actually shows a
    # shapes coverage line. Asserting the requirement with no measurement beside
    # it left a reader to supply the missing verdict themselves, which is how a
    # workshop participant reported partial coverage for a feed whose shapes were
    # never counted. Requirement and measurement now appear together or not at all.
    shapes_html = _shapes_readiness_html(artifact)
    shapes_fineprint = (
        "FTA also requires shapes.txt in the published GTFS: Full Reporters from Report "
        "Year 2025, and Reduced, Rural, and Tribal Reporters from Report Year 2026. "
        if shapes_html
        else ""
    )
    return (
        '<section aria-labelledby="ntd-h" class="feed-details">'
        '<h2 class="section-title" id="ntd-h">'
        '<abbr title="National Transit Database">NTD</abbr> GTFS readiness '
        f'<span class="ntd-status {_ntd_status_class(readiness_status)}">'
        f"{esc(overall)}</span></h2>"
        f"{note_html}"
        f'<p class="page-lede">{esc(str(readiness.get("summary", "")))}</p>'
        f'<dl class="standards-list">{"".join(rows)}</dl>'
        f"{_ntd_id_alignment_html(artifact)}"
        f"{shapes_html}"
        '<p class="plain-summary"><strong>In plain words:</strong> if you report to the federal '
        "transit database, you have to publish a working, up-to-date feed, provide a stable "
        "agency_id for each represented reporter, and confirm the feed and P-50 crosswalk each "
        "year. This box is a heads-up; your filings are the official check.</p>"
        '<p class="fineprint">A readiness signal mapping this feed to the '
        '<a href="https://www.transit.dot.gov/ntd">'
        '<abbr title="Federal Transit Administration">FTA</abbr> National Transit Database</a> GTFS '
        "requirement (Report Year 2023 onward: a public, valid, current feed, certified "
        'annually on the <abbr title="FTA NTD certification form D-10">D-10</abbr>). For RY2026, '
        "each represented reporter needs a stable agency_id, unique within the feed and "
        "crosswalked to its five-digit NTD ID on P-50; the values do not need to be equal. "
        f"{shapes_fineprint}Not an "
        "official determination; your certification is the official check.</p></section>"
    )


def _rt_health_section(agency_id: str) -> str:
    """Longitudinal realtime reliability for an agency, when the monitor has run.

    Uptime and median header lag over the recorded window, so a reader sees how
    dependable the realtime feed has been, not only its score on the last sample.
    Absent (returns empty) for agencies the monitor has not yet observed, so a
    feed without realtime is never shown a hollow reliability box. Also absent
    (logged, not raised) when the agency's record file exists but is corrupt —
    the site must still build; the corruption itself is not silently erased,
    since only ``append_observation`` writes this file and it refuses to treat
    corruption as an empty history to overwrite.

    The window names the date it **ends**, and that is the point of it. This
    read "over the last N days", which is a claim about now, computed from a
    span that need not end now: the page is rebuilt on the deploy cadence
    whether or not the monitor recorded anything, so a monitor that stops
    leaves every agency page saying "the last N days" about a window that
    closed whenever the last observation landed. It is not hypothetical --
    ``rt-monitor.yml`` recorded nothing between 2026-09-05 and 2026-09-08, and
    this repository's own golden fixture renders "over the last 9 days" for a
    record whose newest observation is 2026-07-01. Naming the end date is
    threshold-free and clock-free: it needs no judgment about how stale is
    too stale, it cannot drift, and a reader can compare it against the build
    date the page already carries."""
    from .rt_health import RtHealthRecordCorruptError, load_observations, summarize

    try:
        observations = load_observations(agency_id)
    except RtHealthRecordCorruptError:
        log.warning("%s: rt-health record is corrupt; omitting the reliability section.", agency_id)
        return ""
    if not observations:
        return ""
    s = summarize(observations)
    span = ""
    if s.last_ts:
        ended = dt.datetime.fromtimestamp(s.last_ts, dt.UTC).date().isoformat()
        if s.first_ts and s.last_ts > s.first_ts:
            days = max(1, round((s.last_ts - s.first_ts) / 86400))
            span = f" in the {days} day{'s' if days != 1 else ''} to {ended}"
        else:
            span = f" on {ended}"
    lag = (
        f"{s.median_lag_seconds}s median lag"
        if s.median_lag_seconds is not None
        else "lag not reported by the feed"
    )
    cov = (
        f" Median trip coverage was {s.median_coverage_pct}%."
        if s.median_coverage_pct is not None
        else ""
    )
    return (
        '<section aria-labelledby="rth-h" class="feed-details">'
        '<h2 class="section-title" id="rth-h">Realtime reliability</h2>'
        f'<p class="page-lede">The realtime feed responded on {s.uptime_pct}% of '
        f"{s.observations} checks{span}, with {esc(lag)}.{esc(cov)}</p>"
        '<p class="fineprint">Sampled on a schedule between full scores, so this '
        "tracks uptime and freshness over time rather than at a single moment. "
        "The window ends at the newest observation, which is not always today: "
        "if the monitor stops, this window stops with it.</p></section>"
    )


def _rt_accuracy_section(artifact: dict[str, Any]) -> str:
    """Live predictions versus schedule from the last full realtime sample: how far arrival
    predictions ran from the schedule, and how many vehicle positions sat on or
    near the route. Both are already computed (rt_drift.py) and recorded in the
    realtime category detail, but were not shown; this surfaces them. Returns
    empty when the feed had too few predictions or positions to measure, so it
    never renders a hollow box (about half of measured feeds have this data)."""
    rt = artifact.get("categories", {}).get("realtime", {})
    if rt.get("status") != "measured":
        return ""
    details = rt.get("details") or {}
    drift = details.get("drift") or {}
    on_route = details.get("vehicles_on_route_pct")
    parts: list[str] = []
    median = drift.get("median_seconds")
    on_time = drift.get("on_time_share_pct")
    if median is not None and on_time is not None:
        median = int(median)
        p90 = drift.get("p90_abs_seconds")
        if median == 0:
            timing = "ran right on the schedule"
        else:
            timing = (
                f"ran a median <strong>{abs(median)}s {'late' if median > 0 else 'early'}</strong> "
                "versus the schedule"
            )
        p90_txt = f", and stayed within {int(p90)}s nine times in ten" if p90 is not None else ""
        parts.append(
            f"Arrival predictions {timing}{p90_txt}. They were on time "
            f"(about a minute early to five late) <strong>{esc(on_time)}%</strong> of the time."
        )
    if on_route is not None:
        parts.append(
            f"<strong>{esc(on_route)}%</strong> of reported vehicle positions sat on or near the "
            "published route shape."
        )
    if not parts:
        return ""
    return (
        '<section aria-labelledby="rta-h" class="feed-details">'
        '<h2 class="section-title" id="rta-h">Live predictions vs schedule</h2>'
        f'<p class="page-lede">{" ".join(parts)}</p>'
        '<p class="fineprint">From the last full realtime sample: how far live arrival predictions '
        "sat from the schedule, and whether vehicle positions fell on the route. These feed the "
        "realtime score; they change no other category.</p></section>"
    )


def _routability_section(artifact: dict[str, Any]) -> str:
    """Router-flavored usability gaps (single-stop trips, orphan stops) when the
    feed has any. Zero-deduction, so this names a concrete "validates but a rider
    can't use it" problem without implying a score change. Absent when clean."""
    routability = artifact.get("routability")
    if not isinstance(routability, dict):
        return ""
    findings = routability.get("findings") or []
    if not findings:
        return ""
    items = "".join(
        f"<li><strong>{esc(f.get('what', ''))}</strong> {esc(f.get('why', ''))} "
        f"<em>{esc(f.get('fix', ''))}</em></li>"
        for f in findings
        if isinstance(f, dict)
    )
    return (
        '<section aria-labelledby="route-h" class="feed-details">'
        '<h2 class="section-title" id="route-h">Can riders use it?</h2>'
        '<p class="page-lede">Checks beyond structural validation: places where the '
        "feed is valid but a rider still could not travel.</p>"
        f'<ul class="findings">{items}</ul>'
        '<p class="fineprint">These do not change the grade. They catch trips with no '
        "rideable leg and stops no trip serves, the kind of gap a trip planner trips over."
        "</p></section>"
    )


def _otp_section(artifact: dict[str, Any]) -> str:
    """Trip-plannability QA from an OpenTripPlanner run, when the artifact
    carries a routing_qa block (docs/OTP_WIRING_PATTERN.md). Feeds never
    sampled carry no block, so their pages render unchanged; this lights up
    the day the OTP job starts publishing results."""
    rq = artifact.get("routing_qa")
    if not isinstance(rq, dict) or rq.get("status") != "measured":
        return ""
    details = rq.get("details") or {}
    total = details.get("total_sampled")
    routable = details.get("routable_trips")
    if not isinstance(total, int) or not isinstance(routable, int) or total <= 0:
        return ""
    notes = str(details.get("notes") or "").strip()
    notes_html = f'<p class="fineprint">{esc(notes)}</p>' if notes else ""
    return (
        '<section aria-labelledby="otp-h" class="feed-details">'
        '<h2 class="section-title" id="otp-h">Can a rider plan a trip?</h2>'
        f'<p class="page-lede">{routable} of {total} sampled origin&ndash;destination '
        "pairs returned an itinerary in "
        '<a href="https://www.opentripplanner.org/">OpenTripPlanner</a>, the same kind '
        "of engine trip-planning apps run on. This samples the published feed; it does "
        "not change the grade.</p>"
        f"{notes_html}"
        "</section>"
    )


_CONFORMANCE_NAMES = {"valid": "Valid", "current": "Current", "accessible": "Accessible"}


def _conformance_section(artifact: dict[str, Any], agency_id: str, agency_name: str) -> str:
    """The conformance trust mark: a pass/not-yet credential over the same checks
    the grade uses. When earned, the seal and a copy-paste embed appear; when not,
    the criteria show what is left, framed as a mark to earn rather than a failure.
    Each criterion is labeled in text, never by color alone."""
    mark = conformance_assess(artifact)
    from .mode_language import adapt_text, boarding_place_noun, language_kind

    kind = language_kind(artifact)
    place = boarding_place_noun(artifact)
    rows = []
    for crit in mark.criteria:
        name = _CONFORMANCE_NAMES.get(crit.key, crit.key)
        status = "ntd-ready" if crit.met else "ntd-not_ready"
        label = "Met" if crit.met else "Not yet"
        rows.append(
            f'<dt>{name} <span class="ntd-status {status}">{label}</span></dt>'
            f"<dd>{esc(adapt_text(crit.detail, kind))}</dd>"
        )
    head_status = "ntd-ready" if mark.awarded else "ntd-not_ready"
    head_label = "Awarded" if mark.awarded else "Not yet"
    seal = ""
    if mark.awarded:
        mark_svg = f"{BASE_URL}/data/artifacts/{agency_id}/mark.svg"
        page = f"{BASE_URL}/agency/{agency_id}/"
        markdown = f"[![GTFS conformance mark]({mark_svg})]({page})"
        seal = (
            f'<p><img src="/data/artifacts/{esc(agency_id)}/mark.svg" '
            f'alt="GTFS conformance mark for {esc(agency_name)}"></p>'
            '<label class="visually-hidden" for="mark-md">Conformance mark Markdown</label>'
            f'<textarea id="mark-md" class="outreach-text" rows="2" readonly>{esc(markdown)}'
            "</textarea>"
            '<button type="button" class="copy-btn" data-copy="mark-md">Copy Markdown</button>'
        )
    return (
        '<section aria-labelledby="mark-h" class="feed-details">'
        '<h2 class="section-title" id="mark-h">Conformance mark '
        f'<span class="ntd-status {head_status}">{head_label}</span></h2>'
        f'<p class="page-lede">{esc(adapt_text(mark.summary, kind))}</p>'
        f"{seal}"
        f'<dl class="standards-list">{"".join(rows)}</dl>'
        '<p class="plain-summary"><strong>In plain words:</strong> earn this mark when your feed '
        f"passes validation, has not expired, and says whether nearly every {place} and trip is "
        "wheelchair accessible.</p>"
        '<p class="fineprint">A pass credential for a feed that is valid, current, and states '
        f"wheelchair access on nearly every {place} and trip. Accessibility here measures what the "
        f"feed publishes, not whether a {place} is physically usable. "
        '<a href="https://github.com/ChelseaKR/gtfs-scorecard/blob/main/docs/conformance.md">'
        "How the conformance mark works.</a></p></section>"
    )


def _numeric_percent(value: Any) -> float | None:
    """``value`` as a percentage, or None when it isn't really one.

    Excludes bool even though ``isinstance(True, int)`` is True in Python: a
    future refactor that stores a plain "meets the floor" flag under a details
    key this reads must not silently pass as a percentage here.
    """
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float) and math.isfinite(value):
        return float(value)
    return None


def _california_guideline_checklist(artifact: dict[str, Any]) -> list[dict[str, Any]]:
    """The California Minimum GTFS Guidelines v2.0 Data Process Checklist, item
    by item, scored from data this scorecard already computes -- no new metric,
    per E11/03-A7's own scope. Each item's ``met`` is True/False when this tool
    can honestly check it, or None when it cannot (the guideline covers ground
    the scorecard does not, by design: it wraps the canonical validator and
    scores rider-facing completeness, it does not run a second GTFS-Realtime
    validator or track publish-cadence history). Wording and grouping mirror
    the checklist's own three sections (fetched and verified 2026-07-05; see
    docs/crosswalk.md) so a reader can match an item back to the source.
    """
    comp = artifact.get("categories", {}).get("completeness", {})
    comp_measured = comp.get("status") == "measured"
    comp_codes = {f.get("code") for f in comp.get("findings", [])} if comp_measured else set()
    comp_details = comp.get("details", {}) if comp_measured else {}

    correctness = artifact.get("categories", {}).get("correctness", {})
    errors: int | None = None
    if correctness.get("status") == "measured":
        errors = sum(
            1
            for f in correctness.get("findings", [])
            if str(f.get("severity", "")).upper() == "ERROR"
        )

    reachable = artifact.get("feed", {}).get("reachable")

    access = comp_details.get("accessibility") or {}
    stops_num = _numeric_percent(access.get("stops_stated_pct"))
    trips_num = _numeric_percent(access.get("trips_stated_pct"))
    wheelchair_met: bool | None = None
    wheelchair_detail = "Accessibility completeness has not been measured."
    if stops_num is not None and trips_num is not None:
        wheelchair_met = stops_num >= 90 and trips_num >= 90
        wheelchair_detail = (
            f"States wheelchair access on {round(stops_num)}% of "
            f"{('terminals' if artifact.get('mode_profile', {}).get('ferry_only') is True else 'stops')} and "
            f"{round(trips_num)}% of trips."
        )

    shapes = _current_shapes_readiness(artifact)
    # A Flex-only feed is neither met nor unmet: the notice is silent on it.
    shapes_met = (
        None
        if not shapes or shapes.get("status") == "flex_only"
        else shapes.get("status") == "ready"
    )

    has_fares = comp_details.get("has_fares") if comp_measured else None
    fare_free = comp_details.get("fare_free") if comp_measured else None
    fares_met = True if fare_free else (bool(has_fares) if has_fares is not None else None)

    contact_met = "scorecard_no_feed_contact" not in comp_codes if comp_measured else None

    return [
        {
            "section": "GTFS Schedule",
            "label": "Publish GTFS Schedule at a stable, automatically-fetchable URL",
            "met": bool(reachable) if reachable is not None else None,
            "detail": "The published feed URL downloaded at the last check."
            if reachable
            else "The published feed URL did not download at the last check."
            if reachable is False
            else "This feed has not yet been checked for reachability.",
        },
        {
            "section": "GTFS Schedule",
            "label": "Implement required fields: Fares v2, text-to-speech stop names, "
            "shapes.txt, wheelchair_boarding, and Pathways where applicable",
            "met": None,
            "detail": "This scorecard measures wheelchair_boarding, shapes.txt coverage, "
            "fare data, and station pathways separately, below; it does not check the "
            "Fares v2 format specifically or text-to-speech stop names.",
        },
        {
            "section": "GTFS Schedule",
            "label": "Achieve a passing score in every category of the MobilityData GTFS "
            "Grading Scheme v1",
            "met": None,
            "detail": "This scorecard automates a proxy for the Grading Scheme's rider-"
            "facing fields (see the standards crosswalk) rather than running the scheme "
            "itself, which grades by comparison to the real world by hand.",
        },
        {
            "section": "GTFS Schedule",
            "label": "Publish changes to the base schedule at least one week ahead of "
            "every service change",
            "met": None,
            "detail": "This scorecard does not track a feed's publish history, so advance "
            "notice cannot be checked.",
        },
        {
            "section": "GTFS Schedule",
            "label": "Produce no critical errors in the MobilityData GTFS Validator",
            "met": (errors == 0) if errors is not None else None,
            "detail": "Passes validation with no errors."
            if errors == 0
            else f"{errors} validator error{'s' if errors != 1 else ''} to resolve."
            if errors
            else "Validation has not run for this feed yet.",
        },
        {
            "section": "GTFS Realtime",
            "label": "Publish Trip Updates, Vehicle Positions, and Alerts feeds",
            "met": None,
            "detail": "This scorecard checks realtime reachability and freshness overall; "
            "it does not check for all three feed types individually.",
        },
        {
            "section": "GTFS Realtime",
            "label": "Update Trip Updates and Vehicle Positions at least every 20 seconds",
            "met": None,
            "detail": "This scorecard samples realtime freshness; it does not check this "
            "specific 20-second cadence.",
        },
        {
            "section": "GTFS Realtime",
            "label": "Publish information for at least 99% of vehicles in service",
            "met": None,
            "detail": "This scorecard measures the share of scheduled trips represented "
            "in TripUpdates, a related but different figure than vehicle coverage.",
        },
        {
            "section": "GTFS Realtime",
            "label": "Keep 100% of trip_ids consistent between Schedule and Realtime",
            "met": None,
            "detail": "This scorecard does not currently check trip_id consistency "
            "between the Schedule and Realtime feeds.",
        },
        {
            "section": "GTFS Realtime",
            "label": "Produce no critical errors in the Center for Urban Transportation "
            "Research realtime validator",
            "met": None,
            "detail": "This scorecard does not run the CUTR realtime validator.",
        },
        {
            "section": "Data Access & Maintenance",
            "label": "Publish accessible feed links on the agency or regional partner website",
            "met": None,
            "detail": "This scorecard does not check the agency's own website.",
        },
        {
            "section": "Data Access & Maintenance",
            "label": "Register GTFS and GTFS-Realtime feeds with transit.land and the "
            "Mobility Database",
            "met": None,
            "detail": "This scorecard does not currently check aggregator registration "
            "for this section.",
        },
        {
            "section": "Data Access & Maintenance",
            "label": "Designate a technical contact in feed_info.txt's feed_contact_email",
            "met": contact_met,
            "detail": "feed_info.txt states a technical contact."
            if contact_met
            else "feed_info.txt has no feed_contact_email or feed_contact_url."
            if contact_met is False
            else "Contact completeness has not been measured.",
        },
        {
            "section": "Rider experience (measured elsewhere on this checklist's behalf)",
            "label": "wheelchair_boarding stated on stops and trips",
            "met": wheelchair_met,
            "detail": wheelchair_detail,
        },
        {
            "section": "Rider experience (measured elsewhere on this checklist's behalf)",
            "label": "shapes.txt with a shape for every trip",
            "met": shapes_met,
            "detail": str(shapes.get("detail", ""))
            if shapes
            else "Shape coverage has not been measured for this feed.",
        },
        {
            "section": "Rider experience (measured elsewhere on this checklist's behalf)",
            "label": "Fare data published, or the service marked fare-free",
            "met": fares_met,
            "detail": "This service is marked fare-free."
            if fare_free
            else "Fare data is published."
            if fares_met
            else "No fare data is published."
            if fares_met is False
            else "Fare completeness has not been measured.",
        },
    ]


def _california_guideline_html(artifact: dict[str, Any]) -> str:
    """The California checklist, rendered as a labeled list grouped by the
    guideline's own three sections. A pass/gap/not-measured read, never a
    compliance determination -- the official checklist and its own reporting
    are the authoritative source (docs/crosswalk.md)."""
    items = _california_guideline_checklist(artifact)
    measured = [i for i in items if i["met"] is not None]
    met_count = sum(1 for i in items if i["met"])
    rows = []
    for item in items:
        if item["met"] is True:
            mark, cls = "Meets", "ntd-ready"
        elif item["met"] is False:
            mark, cls = "Gap", "ntd-not_ready"
        else:
            mark, cls = "Not measured here", "ntd-unknown"
        rows.append(
            f'<li><span class="ntd-status {cls}">{esc(mark)}</span> '
            f"<strong>{esc(item['label'])}</strong>"
            f'<p class="fineprint">{esc(item["detail"])}</p></li>'
        )
    return (
        '<details class="confidence-how"><summary>California Minimum GTFS Guidelines '
        f"checklist ({met_count} of {len(measured)} measured items met)</summary>"
        '<p class="fineprint">The state\'s own Data Process Checklist, matched item by '
        'item to what this scorecard already measures. An item marked "not measured '
        'here" is real ground the checklist covers that this tool does not check; see '
        "the official checklist for the full picture.</p>"
        f'<ul class="autofix-list">{"".join(rows)}</ul></details>'
    )


def _standards_section(
    artifact: dict[str, Any], state: str = "", subdivision_code: str = ""
) -> str:
    """How this agency's category scores line up with the standards it relates to.

    Universal GTFS references are shown globally. US agencies also receive the
    FTA NTD overlay; California receives its guideline, while selected state
    programs are labeled as support resources rather than scoring authorities.
    """
    country = str(artifact.get("agency", {}).get("country", "US"))
    guidance = guidance_for(country, subdivision_code, state)
    universal = guidance["universal"]
    national = guidance["national"]
    cw = "/crosswalk/"
    rows = []
    for key in CATEGORY_ORDER:
        cat = artifact.get("categories", {}).get(key, {})
        if cat.get("status") == "measured":
            score = f"{round(float(cat.get('score', 0)))} / 100"
        elif key == "realtime" and _realtime_unmeasured_label(cat) == "Realtime access needed":
            score = "Access needed to measure"
        else:
            score = "Not yet published"
        note = str(universal["category_notes"][key])
        if national and key in national.get("category_notes", {}):
            note += f" {national['category_notes'][key]}"
        rows.append(
            f"<dt>{esc(CATEGORY_LABELS[key])} "
            f'<span class="std-score">{esc(score)}</span></dt>'
            f"<dd>{esc(note)}</dd>"
        )
    state_std = guidance["jurisdiction"] or guidance["support"]
    state_html = ""
    if state_std:
        if state_std.get("kind") == "guideline":
            lead = (
                f"In {esc(state)}, the published guideline is "
                if state
                else "The published guideline for this jurisdiction is "
            )
        else:
            lead = "A local transit-data support resource is "
        state_html = (
            f'<p class="page-lede">{lead}'
            f'<a href="{esc(state_std["url"])}">{esc(state_std["name"])}</a>. '
            f"{esc(state_std['note'])}"
        )
        if state_std.get("kind") != "guideline":
            state_html += " This resource supports agencies; it is not a scoring authority."
        state_html += "</p>"
        if state_std.get("kind") == "guideline":
            state_html += _california_guideline_html(artifact)
    refs = list(universal["references"])
    if national:
        refs.append(national)
    ref_links = ", ".join(
        f'<a href="{esc(str(ref["url"]))}">{esc(str(ref["name"]))}</a>' for ref in refs
    )
    return (
        '<section aria-labelledby="standards-h" class="feed-details">'
        '<h2 class="section-title" id="standards-h">How this agency maps to the standards</h2>'
        f'<p class="page-lede">{esc(str(universal["note"]))} Useful references here are '
        f"{ref_links}. "
        f'Read the full <a href="{cw}">standards crosswalk</a>.</p>'
        f"{state_html}"
        f'<dl class="standards-list">{"".join(rows)}</dl></section>'
    )


def _expired_ago(days: int) -> str:
    """Plain-language age of an expired feed from a negative days-until-expiry."""
    n = -int(days)
    if n < 60:
        return f"{n} days ago"
    if n < 365:
        return f"about {n // 30} months ago"
    years = n // 365
    return f"about {years} year{'s' if years != 1 else ''} ago"


def _index_card(aid: str, a: dict[str, Any], note: str = "", *, fixlog: bool = False) -> str:
    """One agency row for the directory. `note` adds a second meta line (used by
    the expired panel to say how long ago the feed lapsed). A curator's
    operating_note, when present, adds a verified status line below that.
    `fixlog` adds a link to the agency's clearance log, which the caller passes
    only for a log that is indexable, so the link and the sitemap agree."""
    last = a["history"][-1]
    extra = f'<p class="meta meta-flag">{esc(note)}</p>' if note else ""
    op_note = a.get("operating_note")
    op = (
        f'<p class="meta op-note"><span aria-hidden="true">&#10003;</span> {esc(op_note)}</p>'
        if op_note
        else ""
    )
    log = (
        f'<p class="meta"><a href="/agency/{esc(aid)}/fixes/">Clearance log'
        f'<span class="visually-hidden"> for {esc(a["name"])}</span></a></p>'
        if fixlog
        else ""
    )
    return (
        f'<li class="agency-card"><span class="grade-chip {_grade_class(last["grade"])}">'
        f'{esc(last["grade"])}<span class="visually-hidden"> grade</span></span>'
        f'<div><h3><a href="/agency/{esc(aid)}/"><bdi>{esc(a["name"])}</bdi></a></h3>'
        f'<p class="meta">Overall {last["score"]} out of 100'
        f"{_partial_suffix(last.get('grade_qualifier'))} · "
        f"checked {esc(last['date'])}</p>{extra}{op}{log}</div></li>"
    )


_AGENCY_INDEX_PAGE_SIZE = 80


def _agency_index_href(page: int) -> str:
    """Stable public URL for one human-readable directory page."""
    return "/agencies/" if page == 1 else f"/agencies/page/{page}/"


def _agency_index_groups(
    index: dict[str, Any], liveness: dict[str, dict[str, Any]]
) -> tuple[int, list[dict[str, Any]]]:
    """Directory rows grouped in their reading order: current feeds A to Z
    first, then the expired feeds in their own groups (ADR 0085's directory
    phase, D4). A first-time visitor sees working feeds before lapsed ones.

    The returned rows are already ordered. Pagination happens after grouping so
    every feed appears exactly once and the page chain stays deterministic.
    """
    agencies = sorted(index["agencies"].items(), key=lambda kv: kv[1]["name"].lower())
    lapsed: list[tuple[str, dict[str, Any], int]] = []
    stale_reachable: list[tuple[str, dict[str, Any], int]] = []
    stale_unreachable: list[tuple[str, dict[str, Any], int]] = []
    current: list[tuple[str, dict[str, Any], int | None]] = []
    for aid, agency in agencies:
        last = agency["history"][-1]
        days = last.get("days_until_expiry")
        status = expiry_status(days)
        if status == "lapsed":
            lapsed.append((aid, agency, int(days)))
        elif status == "stale":
            failures = int((liveness.get(aid) or {}).get("consecutive_failures") or 0)
            if operating_signal(status, failures) == "unreachable":
                stale_unreachable.append((aid, agency, int(days)))
            else:
                stale_reachable.append((aid, agency, int(days)))
        else:
            current.append((aid, agency, None))

    # Most recently expired first: the closest to recovery, and the most likely
    # to still be operating. Current records retain alphabetical order.
    lapsed.sort(key=lambda row: row[2], reverse=True)
    stale_reachable.sort(key=lambda row: row[2], reverse=True)
    stale_unreachable.sort(key=lambda row: row[2], reverse=True)
    return len(agencies), [
        {
            "key": "current",
            "heading": "Current feeds, A to Z",
            "note": (
                "Listed alphabetically. Each grade describes only that feed's published bytes "
                "under its stated scoring contract; this list is not a cross-feed ranking."
            ),
            "rows": [(aid, agency, "") for aid, agency, _ in current],
        },
        {
            "key": "lapsed",
            "heading": "Recently lapsed",
            "note": (
                "Expired within the last year. These feeds are almost certainly still running. "
                "Re-exporting the feed with a calendar that reaches further out brings them "
                "back into trip planners."
            ),
            "rows": [
                (aid, agency, f"Feed expired {_expired_ago(days)} · likely still running")
                for aid, agency, days in lapsed
            ],
        },
        {
            "key": "stale",
            "heading": "Expired over a year ago",
            "note": (
                "Expired more than a year ago. For these, the feed URL on file is still the one "
                "listed in the Mobility Database, so the stale data is at the source: the agency "
                "or its vendor stopped refreshing the export. Worth confirming the agency still "
                "runs before reading the grade as a current failure."
            ),
            "rows": [
                (aid, agency, f"Feed expired {_expired_ago(days)} · check the feed URL")
                for aid, agency, days in stale_reachable
            ],
        },
        {
            "key": "unreachable",
            "heading": "Long unreachable",
            "note": (
                "Expired more than a year ago, and the feed URL itself has not answered the last "
                "30 checks in a row — a stronger signal than an old calendar alone. This may "
                "mean the feed moved, the listing is stale, or service has changed; we cannot "
                "tell which from here. Worth confirming directly before reading it either way."
            ),
            "rows": [
                (
                    aid,
                    agency,
                    f"Feed expired {_expired_ago(days)} · link unreachable for 30+ checks",
                )
                for aid, agency, days in stale_unreachable
            ],
        },
    ]


def _agency_index_flat_rows(
    groups: list[dict[str, Any]],
) -> list[tuple[str, str, dict[str, Any], str]]:
    """Every directory row in reading order, tagged with its group key."""
    flat_rows: list[tuple[str, str, dict[str, Any], str]] = []
    for group in groups:
        flat_rows.extend(
            (str(group["key"]), aid, agency, note) for aid, agency, note in group["rows"]
        )
    return flat_rows


def agency_index_lastmod(
    index: dict[str, Any],
    liveness: dict[str, dict[str, Any]],
    *,
    page: int = 1,
    page_size: int = _AGENCY_INDEX_PAGE_SIZE,
) -> str | None:
    """The sitemap ``<lastmod>`` for one directory page: the newest "checked"
    date printed on a card it lists (``_index_card``). None when no listed card
    carries a valid date."""
    _, groups = _agency_index_groups(index, liveness)
    start = (page - 1) * page_size
    rows = _agency_index_flat_rows(groups)[start : start + page_size]
    return newest_data_date(
        (agency.get("history") or [{}])[-1].get("date") for _, _, agency, _ in rows
    )


def _agency_index_pager(page: int, page_count: int, *, label: str) -> str:
    """Compact crawlable previous/next navigation for the directory."""
    if page_count <= 1:
        return ""
    previous = (
        f'<a rel="prev" href="{_agency_index_href(page - 1)}">&larr; Previous page</a>'
        if page > 1
        else '<span aria-hidden="true">&larr; Previous page</span>'
    )
    following = (
        f'<a rel="next" href="{_agency_index_href(page + 1)}">Next page &rarr;</a>'
        if page < page_count
        else '<span aria-hidden="true">Next page &rarr;</span>'
    )
    return (
        f'<nav class="directory-pager" aria-label="{esc(label)}">{previous}'
        f'<span aria-current="page">Page {page} of {page_count}</span>{following}</nav>'
    )


def _agency_index_head_links(page: int, page_count: int) -> str:
    """HTML discovery links for the adjacent directory documents."""
    links = []
    if page > 1:
        links.append(f'<link rel="prev" href="{BASE_URL}{_agency_index_href(page - 1)}">')
    if page < page_count:
        links.append(f'<link rel="next" href="{BASE_URL}{_agency_index_href(page + 1)}">')
    return "\n  ".join(links)


def _agency_index_jump_nav(*, expired_total: int, expired_href: str | None) -> str:
    """One link to the expired feeds, which now follow every current feed.

    ``expired_href`` is where the expired section starts: ``#expired`` on a
    page that holds it, or the first directory page that does. Nothing when
    there are no expired feeds."""
    if not expired_total or not expired_href:
        return ""
    return (
        '<nav class="grade-jump" aria-label="Jump to section">'
        f'<a href="{esc(expired_href)}">Jump to expired feeds ({expired_total})</a></nav>'
    )


#: The existing state and country pages, as the directory's "Browse by place"
#: lists them: (slug, label) pairs for the United States and for other
#: countries. Only rollups whose payload was written are listed, the same rule
#: as ``program_ids``, so the directory never links a page that does not exist.
DirectoryPlaces = tuple[list[tuple[str, str]], list[tuple[str, str]]]


def _directory_places(rollup_entries: list[dict[str, Any]], written: set[str]) -> DirectoryPlaces:
    """Split the published rollups into US states and other countries.

    A ``country-xx`` rollup is a country page, labeled with its name. A state
    rollup is named "<State> agencies"; its label is the state. Named cohorts
    (``all``, a county) are not places and are left out."""
    states: list[tuple[str, str]] = []
    countries: list[tuple[str, str]] = []
    for entry in rollup_entries:
        slug = str(entry.get("id") or "")
        name = str(entry.get("name") or "").strip()
        if slug not in written or not name:
            continue
        if slug.startswith("country-"):
            countries.append((slug, name))
        elif slug != "all" and name.endswith(" agencies"):
            states.append((slug, name.removesuffix(" agencies")))
    return (
        sorted(states, key=lambda row: row[1].casefold()),
        sorted(countries, key=lambda row: row[1].casefold()),
    )


def _published_directory_places(art: Path) -> DirectoryPlaces:
    """``_directory_places`` over the rollups whose payload file exists, the
    same gate the rollup render loop and ``program_ids`` use."""
    rollup_index = art / "rollups" / "index.json"
    if not rollup_index.exists():
        return ([], [])
    try:
        entries = json.loads(rollup_index.read_text()).get("rollups", [])
    except (json.JSONDecodeError, OSError):
        return ([], [])
    written = {
        str(entry.get("id", ""))
        for entry in entries
        if (art / "rollups" / f"{entry.get('id', '')}.json").exists()
    }
    return _directory_places(entries, written)


#: Markers around the home page's "Browse by place" chips. The home page is
#: hand-authored; the render writes the chips between these from the rollups.
HOME_CHIPS_START = "<!-- place-chips:start -->"
HOME_CHIPS_END = "<!-- place-chips:end -->"
HOME_CHIP_COUNT = 6


def home_place_chips(rollup_entries: list[dict[str, Any]], written: set[str]) -> str:
    """The home page's place chips: the state and country pages with the most
    published scorecards, then "All states and countries" (the 2026-11 IA,
    D6). Only rollups whose payload was written are linked."""
    states, countries = _directory_places(rollup_entries, written)
    labels = dict(states + countries)
    counts = {
        str(entry.get("id") or ""): _whole_number(entry.get("agency_count"))
        for entry in rollup_entries
    }
    top = sorted(labels, key=lambda slug: (-counts.get(slug, 0), labels[slug].casefold()))
    chips = "".join(
        f'<li><a href="/program/{esc(slug)}/">{esc(labels[slug])}</a></li>'
        for slug in top[:HOME_CHIP_COUNT]
    )
    return (
        f'<ul class="chip-list">{chips}'
        '<li><a href="/program/">All states and countries</a></li></ul>'
    )


def sync_home_place_chips(home: Path, art: Path) -> bool:
    """Write the place chips into the home page; True when it changed.

    A tree without the home page or its markers (a test fixture) is left
    alone, as is one whose rollup index cannot be read."""
    if not home.exists():
        return False
    page = home.read_text()
    start, end = page.find(HOME_CHIPS_START), page.find(HOME_CHIPS_END)
    rollup_index = art / "rollups" / "index.json"
    if start < 0 or end < start or not rollup_index.exists():
        return False
    try:
        entries = json.loads(rollup_index.read_text()).get("rollups", [])
    except (json.JSONDecodeError, OSError):
        return False
    written = {
        str(entry.get("id", ""))
        for entry in entries
        if (art / "rollups" / f"{entry.get('id', '')}.json").exists()
    }
    indent = page[page.rfind("\n", 0, start) + 1 : start]
    new = (
        page[: start + len(HOME_CHIPS_START)]
        + f"\n{indent}{home_place_chips(entries, written)}\n{indent}"
        + page[end:]
    )
    if new == page:
        return False
    home.write_text(new)
    return True


def _place_links(places: list[tuple[str, str]]) -> str:
    return (
        '<ul class="place-links">'
        + "".join(
            f'<li><a href="/program/{esc(slug)}/">{esc(label)}</a></li>' for slug, label in places
        )
        + "</ul>"
    )


def _browse_by_place(places: DirectoryPlaces) -> str:
    """The directory's "Browse by place" block, or nothing without places.

    Each group is a disclosure, so 47 state links do not push the list of
    feeds off a phone's first screen; the links are in the page either way."""
    states, countries = places
    if not states and not countries:
        return ""
    groups = []
    if states:
        groups.append(
            f'<details class="place-group"><summary>United States</summary>'
            f"{_place_links(states)}</details>"
        )
    if countries:
        groups.append(
            f'<details class="place-group"><summary>Other countries</summary>'
            f"{_place_links(countries)}"
            '<p class="fineprint">Countries without their own page are in the full list '
            "below.</p></details>"
        )
    return (
        '<section class="browse-place" id="browse-by-place" aria-labelledby="browse-place-h">'
        '<h2 class="section-title" id="browse-place-h">Browse by place</h2>'
        f"{''.join(groups)}</section>"
    )


#: The directory's agency search: the home page's form and wording, sent to
#: the interactive app without scripts. With scripts, the shared picker
#: (agency-combobox.js) loads the first time the form gets focus, never with
#: the page, so it adds nothing before the first paint; choosing a suggestion,
#: or a query that names one agency, opens that scorecard.
_DIRECTORY_SEARCH = """<form class="directory-search" id="directory-search" action="/app/" method="get" role="search"
      data-msg-short="Type at least two characters to search published scorecards."
      data-msg-loading="Loading agency names…"
      data-msg-none="No published scorecard matches that search."
      data-msg-one="1 match. Choose it to show the scorecard."
      data-msg-many="{count} matches. Choose one to show its scorecard."
      data-msg-more="{count} of {total} matches shown. Keep typing to narrow them."
      data-msg-closed="Search results closed."
      data-msg-error="The directory could not load. Browse every scorecard instead."
      data-msg-detail="Feed ID {id}">
      <label for="directory-search-input">Find a published feed</label>
      <div class="directory-search-row"><div class="agency-picker-box">
        <input id="directory-search-input" name="q" type="search" autocomplete="off" enterkeyhint="search" aria-describedby="directory-search-status" placeholder="Agency name">
        <ul class="agency-options" id="directory-search-results" aria-label="Matching scorecards" hidden></ul>
      </div><button class="button" type="submit">Find</button></div>
      <p class="fineprint" id="directory-search-status" role="status" aria-live="polite">Search the published directory. Choosing an agency opens its scorecard.</p>
    </form>"""

_DIRECTORY_SEARCH_SCRIPT = (
    "<script>(function(){var f=document.getElementById('directory-search');"
    "if(!f)return;var i=document.getElementById('directory-search-input'),"
    "l=document.getElementById('directory-search-results'),"
    "st=document.getElementById('directory-search-status'),p=null,ready=null;"
    "function page(r){return '/agency/'+encodeURIComponent(r.slug||r.id)+'/';}"
    "function results(q){return '/app/#/?q='+encodeURIComponent(q);}"
    "function load(){if(ready)return ready;ready=new Promise(function(ok,no){"
    "if(window.ScorecardAgencySearch){ok(window.ScorecardAgencySearch);return;}"
    "var s=document.createElement('script');s.src='/src/agency-combobox.js?v=20261119-agency-search';"
    "s.onload=function(){window.ScorecardAgencySearch?ok(window.ScorecardAgencySearch):no(new Error('missing'));};"
    "s.onerror=function(){no(new Error('load'));};document.head.appendChild(s);})"
    ".then(function(a){p=a.attach({input:i,listbox:l,status:st,messages:a.messagesFrom(f),"
    "onChoose:function(r){if(r&&r.id)window.location.assign(page(r));}});"
    "if(i.value&&document.activeElement===i)i.dispatchEvent(new Event('input'));return p;},"
    "function(e){ready=null;throw e;});return ready;}"
    "f.addEventListener('focusin',function(){load().catch(function(){});});"
    "f.addEventListener('submit',function(e){e.preventDefault();var q=i.value.trim();"
    "if(p)p.close();if(!q){window.location.assign(results(q));return;}"
    "load().then(function(r){return r.clearMatch();}).then("
    "function(r){window.location.assign(r?page(r):results(q));},"
    "function(){window.location.assign(results(q));});});})();</script>"
)


def _render_agency_index(
    index: dict[str, Any],
    liveness: dict[str, dict[str, Any]],
    *,
    page: int = 1,
    page_size: int = _AGENCY_INDEX_PAGE_SIZE,
    fixlog_ids: frozenset[str] = frozenset(),
    places: DirectoryPlaces = ([], []),
) -> str:
    """Render one bounded page of the crawlable agency directory. Agencies in
    ``fixlog_ids`` (those with an indexable clearance log) link to it.

    Every page opens with the agency search and "Browse by place" (the
    existing state and country pages); current feeds come first, A to Z, and
    the expired feeds follow in their own section (ADR 0085, D4). The page
    URLs and their count are unchanged."""
    total, groups = _agency_index_groups(index, liveness)
    page_count = max(1, math.ceil(total / page_size))
    if page < 1 or page > page_count:
        raise ValueError(f"directory page {page} is outside 1..{page_count}")

    flat_rows = _agency_index_flat_rows(groups)
    group_by_key = {str(group["key"]): group for group in groups}
    start = (page - 1) * page_size
    page_rows = flat_rows[start : start + page_size]
    end = start + len(page_rows)

    rows_by_group: dict[str, list[tuple[str, dict[str, Any], str]]] = {}
    for key, aid, agency, note in page_rows:
        rows_by_group.setdefault(key, []).append((aid, agency, note))

    expired_keys = ("lapsed", "stale", "unreachable")
    expired_total = sum(len(group_by_key[key]["rows"]) for key in expired_keys)
    expired_groups = []
    for key in expired_keys:
        selected = rows_by_group.get(key, [])
        if not selected:
            continue
        group = group_by_key[key]
        rows = "".join(
            _index_card(aid, agency, note, fixlog=aid in fixlog_ids)
            for aid, agency, note in selected
        )
        expired_groups.append(
            f'<section aria-labelledby="{key}-h">'
            f'<h3 class="section-sub" id="{key}-h">{esc(group["heading"])} '
            f'<span class="grade-count">{len(selected)} on this page · '
            f"{len(group['rows'])} total</span></h3>"
            f'<p class="group-note">{esc(group["note"])}</p>'
            f'<ul class="agency-list">{rows}</ul></section>'
        )
    expired_section = ""
    if expired_groups:
        expired_section = (
            '<section class="expired-panel" aria-labelledby="expired">'
            '<h2 class="section-title" id="expired">Expired feeds '
            f'<span class="grade-count">{expired_total} total</span></h2>'
            '<p class="page-lede">A feed whose calendar has run out is invisible to trip '
            "planners even while service continues. These are pulled out of the current-service "
            "list so the fixable ones are easy to find.</p>"
            f"{''.join(expired_groups)}</section>"
        )

    current_section = ""
    selected_current = rows_by_group.get("current", [])
    if selected_current:
        current_group = group_by_key["current"]
        rows = "".join(
            _index_card(aid, agency, note, fixlog=aid in fixlog_ids)
            for aid, agency, note in selected_current
        )
        current_section = (
            '<section aria-labelledby="current">'
            f'<h2 class="section-title" id="current">{esc(current_group["heading"])} '
            f'<span class="grade-count">{len(selected_current)} on this page · '
            f"{len(current_group['rows'])} total</span></h2>"
            f'<p class="group-note">{esc(current_group["note"])}</p>'
            f'<ul class="agency-list">{rows}</ul></section>'
        )

    canonical_path = _agency_index_href(page)
    canonical = f"{BASE_URL}{canonical_path}"
    page_suffix = f", page {page}" if page > 1 else ""
    title = f"Agency scorecards{page_suffix} — GTFS Scorecard"
    desc = (
        f"Page {page} of {page_count} for {total} published GTFS feed scorecards, "
        "including current, recently expired, and older published feeds."
    )
    current_count = len(group_by_key["current"]["rows"])
    expired_href = (
        "#expired"
        if expired_groups
        else f"{_agency_index_href(current_count // page_size + 1)}#expired"
    )
    jump_nav = _agency_index_jump_nav(expired_total=expired_total, expired_href=expired_href)
    pager_top = _agency_index_pager(page, page_count, label="Directory pages before the list")
    pager_bottom = _agency_index_pager(page, page_count, label="Directory pages after the list")
    body = f"""    {_breadcrumb([("Home", "/"), ("Agencies", None)])}
    <h1 class="page-title">Agency scorecards</h1>
    <p class="page-lede">{total} published feed scorecards, each with a
    <abbr title="General Transit Feed Specification">GTFS</abbr> data
    quality grade and the fixes to start with.</p>
    {_DIRECTORY_SEARCH}
    {_browse_by_place(places)}
    <nav class="grade-jump" aria-label="Other views of the same scorecards">Same scorecards, other
    views: <a href="/app/">live search and filters</a> · <a href="/map/">on a map</a> ·
    <a href="/routes/">every route</a> · <a href="/compare/">compare two</a> ·
    <a href="/program/">grouped by program</a></nav>
    <p class="fineprint">Showing records {start + 1 if total else 0}&ndash;{end} of {total}.
      Use the page links to browse the complete directory.</p>
{pager_top}
{jump_nav}
{current_section}
{expired_section}
{pager_bottom}
{_DIRECTORY_SEARCH_SCRIPT}"""
    return _page(
        title=title,
        description=desc,
        canonical=canonical,
        head_extra=_agency_index_head_links(page, page_count),
        body=body,
        wide=True,
        jsonld=_collection_page_jsonld(f"Agency scorecards{page_suffix}", desc, canonical),
    )


def _collection_page_jsonld(name: str, description: str, canonical: str) -> dict[str, Any]:
    """A listing page's structured identity, from what the page already says.

    Every value here is the page's own visible name, its meta description, and
    its canonical URL. Nothing is counted, inferred, or added: a listing page
    is a schema.org CollectionPage, and saying only that is the whole claim.
    Matches the node the /fix/ index has published since it shipped."""
    return {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": name,
        "description": description,
        "url": canonical,
        "isPartOf": {"@type": "WebSite", "name": "GTFS Scorecard", "url": BASE_URL},
    }


def _grade_distribution_bar(dist: dict[str, Any], total: int) -> str:
    """One labeled segment per grade, sized by share -- the Python twin of
    app.js's gradeDistributionBar, so the static program page shows the same
    shape crawlers and no-JS visitors get everywhere else. Decorative fill, but
    each segment is a labeled list item so the same information (grade,
    count, share) is available without color; empty when there is nothing to
    show a distribution over."""
    if not total:
        return ""
    segs = []
    for g in _GRADES:
        raw = dist.get(g)
        n = raw if isinstance(raw, int) and not isinstance(raw, bool) else 0
        if not n:
            continue
        pct = round(100 * n / total)
        segs.append(
            f'<li class="grade-seg {_grade_class(g)}" style="--share:{pct}" '
            f'title="{n} graded {g} ({pct}%)"><span class="seg-fill" aria-hidden="true">'
            f'</span><span class="seg-label">{g} <span class="seg-n">{n}</span></span></li>'
        )
    return (
        '<ul class="grade-distribution" aria-label="Grade distribution across this program">'
        f"{''.join(segs)}</ul>"
    )


def _rollup_percentile_context(payload: dict[str, Any]) -> str:
    """Compatibility shim for retired public program-percentile output."""
    del payload
    return ""


def _comparison_contract_text(comparison: dict[str, Any]) -> str:
    """Human-readable producer contract behind a cross-feed aggregate."""
    rubric = esc(comparison.get("required_rubric_version") or "current")
    profile = esc(comparison.get("required_scoring_profile_id") or "current")
    validator = esc(comparison.get("required_validator_version") or "current")
    reader_profile = esc(comparison.get("required_reader_archive_profile") or "raw-v1")
    raw_categories = comparison.get("required_measured_categories") or []
    categories = [
        esc(CATEGORY_LABELS.get(str(category), str(category))) for category in raw_categories
    ]
    measured = ", ".join(categories) if categories else "one shared measured-category set"
    return (
        f"rubric {rubric}, scoring profile {profile}, MobilityData gtfs-validator "
        f"{validator}, reader archive profile {reader_profile}, and measured categories {measured}"
    )


def _excluded_realtime_cohort(comparison: dict[str, Any]) -> int:
    """How many current-contract feeds this aggregate drops for having realtime.

    The cohort rule in `comparisons.py` picks the largest homogeneous
    measured-category set, and the largest set is the one without realtime, so
    every feed with measured realtime falls out of the corpus average, the
    trend series, and the change lists (#248). The reasoning is sound: a
    three-category overall score and a four-category one are not the same
    measurement, and averaging them would be worse.

    The consequence points the wrong way for this audience. An agency that adds
    a realtime feed, the upgrade this site spends a page encouraging and the one
    that costs them most, disappears from the headline number on the day they do
    it. A state program using the corpus average to argue its cohort is
    improving cannot see the improvement it most wants to show.

    Returns 0 unless realtime is genuinely the difference: the selected set has
    to omit realtime, and some other cohort has to include it. Zero means there
    is nothing to disclose, not that the disclosure was skipped.
    """
    selected = [str(name) for name in comparison.get("required_measured_categories") or []]
    if not selected or "realtime" in selected:
        return 0
    cohorts = comparison.get("measured_category_cohorts")
    if not isinstance(cohorts, dict):
        return 0
    return sum(
        int(count)
        for signature, count in cohorts.items()
        if "realtime" in str(signature).split("+")
        and isinstance(count, int)
        and not isinstance(count, bool)
    )


def _realtime_cohort_note(comparison: dict[str, Any]) -> str:
    """One sentence saying the aggregate leaves out the feeds that publish realtime.

    `comparison-policy.md` already says a feed without realtime is never
    excluded for that reason. It was silent on the inverse, which is the half a
    reader needs, so the disclosure said less than the code did.
    """
    excluded = _excluded_realtime_cohort(comparison)
    if not excluded:
        return ""
    feeds = "feed was" if excluded == 1 else "feeds were"
    return (
        '<p class="fineprint">Feeds with measured realtime are not in this average. '
        f"{excluded:,} {feeds} scored on four categories this run, and a four-category "
        "score is not the same measurement as a three-category one. Their realtime "
        'results are on the <a href="/realtime/">realtime page</a>. A feed leaves this '
        "average by publishing realtime, not by getting worse.</p>"
    )


def _guarded_comparison_count(payload: dict[str, Any]) -> int:
    """A cross-feed denominator only when both public count fields agree.

    The aggregate APIs carry a convenient top-level count and the same count in
    their auditable ``comparison`` block.  Rendering fails closed when either is
    missing, malformed, or stale so a legacy metric cannot appear beside a new
    zero-cohort disclaimer.
    """
    raw_comparison = payload.get("comparison")
    comparison = raw_comparison if isinstance(raw_comparison, dict) else {}
    nested = comparison.get("eligible_count")
    declared = payload.get("comparison_eligible_count")
    if not (
        isinstance(nested, int)
        and not isinstance(nested, bool)
        and isinstance(declared, int)
        and not isinstance(declared, bool)
        and nested == declared
        and nested > 0
    ):
        return 0
    return nested


def _rollup_guarded_summary(rollup: dict[str, Any]) -> tuple[bool, int]:
    """May this rollup's cross-feed average be published, and over how many feeds?

    One definition, shared by ``/program/<id>/`` and the ``/program/`` index, so
    the two surfaces can never disagree about whether an average exists. A
    rollup with no comparison cohort, a non-numeric average, or a grade
    distribution that does not add up to the cohort returns ``False``, and every
    caller then prints "average unavailable" instead of a number nothing
    measured. The count is returned alongside so a caller can say what the
    average is over rather than implying it covers every member.
    """
    raw_comparison = rollup.get("comparison")
    comparison = raw_comparison if isinstance(raw_comparison, dict) else {}
    raw_count = comparison.get("eligible_count")
    count = raw_count if isinstance(raw_count, int) and not isinstance(raw_count, bool) else 0
    raw_distribution = rollup.get("grade_distribution")
    distribution = raw_distribution if isinstance(raw_distribution, dict) else {}
    distribution_total = sum(
        value
        for value in distribution.values()
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0
    )
    average_score = rollup.get("average_score")
    guarded = bool(
        count > 0
        and isinstance(average_score, (int, float))
        and not isinstance(average_score, bool)
        and distribution_total == count
    )
    return guarded, count


# Program rollups are the generated page family that names the paid tier most
# fully, and the reasoning is the placement rule, not the conversion rate.
# The tier is for people who manage many agencies at once; this page is the view
# those people already use. An agency's call brief and its board report are the
# free product and stay clean, and report.py's methodology footer is untouched,
# so the document an agency hands its board carries no offer to sell anything.
# The agency's scorecard page carried a program panel from 2026-09-18 (ADR
# 0058); in 23 days 0 of 2,945 sessions that landed on an agency page reached
# /bundle/, so ADR 0064 moved the panel here, to ``_program_offer_section``.
_ROLLUP_BUNDLE_SECTION = (
    '<section aria-labelledby="bundle-h">'
    '<h2 class="section-title" id="bundle-h">Board reports for this group</h2>'
    "<p>Every agency listed above has a free, printable board one-pager on its own page, and "
    "always will. A program that needs all of them at once can "
    f'<a href="{_BOARD_REPORT_DOC_URL}">generate them with the open-source command</a>. '
    "Program report bundles are closed. "
    f"{_BUNDLE_INDEPENDENCE}</p>"
    "</section>"
)


@dataclass(frozen=True)
class ProgramOffer:
    """The one plan a rollup page's program panel quotes, read from plan.json.

    Nothing here is authored: every field comes out of ``bundle_offer_nodes``,
    which applies the same refusals the /bundle/ page's generated offers block
    does (payments switched on, a numeric price, an https checkout link). A
    plan that sells nothing yields no ``ProgramOffer`` at all, so no rollup
    page can quote a price the checkout would not honor.
    """

    label: str
    amount: str
    other_plans: bool
    has_refresh: bool
    delivery_days: int | None


def _plan_amount(price: str, currency: str) -> str:
    """``"149"`` and ``"USD"`` as a reader writes them, without typing a price."""
    value = float(price)
    number = f"{value:,.0f}" if value.is_integer() else f"{value:,.2f}"
    return f"${number}" if currency == "USD" else f"{number} {currency}"


def load_program_offer(web_root: Path | None = None) -> ProgramOffer | None:
    """The cheapest one-time bundle in ``web/bundle/plan.json``, or ``None``.

    ``None`` whenever the plan is missing, unreadable, switched off, or lists
    no one-time product that passes ``bundle_offer_nodes``. Read once per
    render, from the same checkout the deploy copies ``plan.json`` out of, so
    the amount on a rollup page and the amount on /bundle/ always come from
    one commit.
    """
    path = (web_root or _repo_root() / "web") / BUNDLE_PLAN_PATH
    try:
        plan = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(plan, dict):
        return None
    nodes = bundle_offer_nodes(plan)
    one_time = [node for node in nodes if node["category"] == "one-time"]
    if not one_time:
        return None
    cheapest = min(one_time, key=lambda node: float(node["price"]))
    days = plan.get("provisioning_business_days")
    return ProgramOffer(
        label=str(cheapest["name"]),
        amount=_plan_amount(str(cheapest["price"]), str(cheapest["priceCurrency"])),
        other_plans=len(nodes) > 1,
        has_refresh=any(node["category"] == "subscription" for node in nodes),
        delivery_days=days
        if isinstance(days, int) and not isinstance(days, bool) and days > 0
        else None,
    )


def _rubric_version_html(artifact: dict[str, Any]) -> str:
    """The scorecard's rubric stamp, linked to the methodology it names.

    A reader deciding whether to trust (or pay for) a grade should reach the
    method in one step from the grade itself. The link appears only when the
    artifact records a version; a missing one keeps the old dash, with nothing
    to link to.
    """
    version = artifact.get("rubric_version")
    if not version:
        return "Rubric v—"
    return f'<a href="/how-to-read/#methodology-h">Rubric v{esc(version)}</a>'


def _program_offer_section(offer: ProgramOffer | None) -> str:
    """The program panel on a program rollup page (ADR 0064, amending 0058).

    A rollup page is a group view, read by the people the bundle is for, so
    the panel lives here and not on any one agency's scorecard. Without a
    sellable plan it is the plain pointer ``_ROLLUP_BUNDLE_SECTION``, word for
    word what the app's rollup view says. With one, the same heading and
    paragraph gain the plan's label, amount, and delivery promise (all from
    ``offer``, read from plan.json), one counted link to /bundle/, and the
    sample report. Nothing here is typed as a price.
    """
    if offer is None:
        return _ROLLUP_BUNDLE_SECTION
    delivery = (
        f", delivered within {offer.delivery_days} business days or refunded"
        if offer.delivery_days
        else ""
    )
    if offer.has_refresh:
        more = " Other plans, including a monthly refresh, are on the bundle page."
    elif offer.other_plans:
        more = " Other plans are on the bundle page."
    else:
        more = ""
    # The pointer's "Prices are on that page." gives way to the price itself.
    pointer = (
        _ROLLUP_BUNDLE_SECTION.removesuffix("</section>")
        .replace(
            '<section aria-labelledby="bundle-h">',
            '<section class="action-panel program-offer" aria-labelledby="bundle-h">',
            1,
        )
        .replace(" Prices are on that page.", "", 1)
    )
    return (
        pointer + f"<p><strong>{esc(offer.label)}:</strong> {esc(offer.amount)}, paid once"
        f"{delivery}.{more}</p>"
        '<p class="report-actions">'
        # data-measure opts this one link into the click event web/src/measure.js
        # sends (ADR 0055), so a panel click is counted as its own event; the
        # privacy statement on /about/ names it.
        '<a class="report-action report-action-primary" href="/bundle/" '
        'data-measure="bundle_panel_click">'
        "See the program report bundle</a></p>"
        '<p><a href="/bundle/sample/">See a sample bundle report</a>: a real agency\'s current '
        "grade, with placeholder branding.</p>"
        "</section>"
    )


def _states_by_agency() -> dict[str, str]:
    """Map each tracked agency to its US state for the directory's browse-by-place.

    A curator's `state` in the registry wins. Next comes the registry's own
    curated US subdivision (`subdivision_code` / `subdivision_name`), read the
    way the published location is (resolve_published_location), so a record's
    state always agrees with its own subdivision columns. This is also exactly
    what the dataset release validator expects (dataset_release
    _validate_catalog_surfaces). Before 2026-10-02 this step was missing: 95 US
    records with a curated subdivision but no `state` published a blank state,
    and 4 published the Mobility Database's different one (County Connection
    as Tennessee, Norwalk Transit District as California), which made every
    monthly dataset cut refuse with "catalog.json geography disagrees with the
    canonical registry".

    Only a record with neither falls back to the Mobility Database: the
    catalog's subdivision via the pinned mdb_id, normalized to a recognized
    state name (a stray city or region in the catalog drops to unlocated rather
    than becoming its own chip). The catalog is only downloaded when at least
    one agency actually needs it (so tests and the pilot registry never hit the
    network), and any catalog failure degrades to unlocated rather than
    breaking the render.
    """
    from .config import AGENCIES

    states = {aid: a.state for aid, a in AGENCIES.items() if a.state}
    for aid, agency in AGENCIES.items():
        if aid in states:
            continue
        location = resolve_published_location(
            registry_country=agency.country,
            registry_subdivision_code=agency.subdivision_code,
            registry_subdivision_name=agency.subdivision_name,
        )
        if location.country_code == "US" and location.subdivision_name:
            curated = _canonical_state(location.subdivision_name)
            if curated:
                states[aid] = curated
    needs_catalog = any(a.mdb_id and aid not in states for aid, a in AGENCIES.items())
    if not needs_catalog:
        return states
    try:
        from .identity import normalized_mdb_id
        from .mobilitydb import load_catalog

        by_mdb = {
            normalized_mdb_id(f.mdb_id): f.subdivision
            for f in load_catalog()
            if f.mdb_id and f.subdivision
        }
    except Exception as exc:
        # The live catalog is the authoritative source, but a transient outage
        # must not silently wipe every agency's state from the rendered site.
        # Carry forward the state from the last published catalog.json instead,
        # so a render without network reproduces the previous state of record.
        print(f"::warning title=state lookup::catalog unavailable: {exc}", file=sys.stderr)
        return _published_states() | states
    for aid, agency in AGENCIES.items():
        if aid not in states and agency.mdb_id:
            sub = by_mdb.get(normalized_mdb_id(agency.mdb_id))
            canonical = _canonical_state(sub) if sub else ""
            if canonical:
                states[aid] = canonical
    return states


def _load_liveness() -> dict[str, dict[str, Any]]:
    """The daily liveness check's per-feed change-detection state, keyed by agency
    id. Missing or malformed file degrades to empty, so the site renders fine
    before the first check has run."""
    path = _repo_root() / "data" / "liveness.json"
    try:
        data = json.loads(path.read_text())
    except (FileNotFoundError, ValueError, OSError):
        return {}
    feeds = data.get("feeds", {})
    return feeds if isinstance(feeds, dict) else {}


def _published_states() -> dict[str, str]:
    """State per agency from the last published catalog.json, the offline fallback
    when the live Mobility Database catalog can't be reached. Missing or malformed
    file degrades to empty, same as an unavailable catalog."""
    path = _repo_root() / "web" / "catalog.json"
    try:
        catalog = json.loads(path.read_text())
    except (FileNotFoundError, ValueError, OSError):
        return {}
    return {
        a["id"]: a["state"] for a in catalog.get("agencies", []) if a.get("id") and a.get("state")
    }


def compute_changes(
    index: dict[str, Any],
    min_score_delta: float = 1.0,
    *,
    allowed_ids: set[str] | None = None,
    required_rubric_version: str | None = None,
) -> list[dict[str, Any]]:
    """Agencies whose grade or score moved between their two most recent checks.

    The "what changed today" feed an ops consumer (a trip planner, a transit app)
    wants instead of diffing the whole catalog. Pure over the index so it is
    testable; worst regressions first, then biggest moves.
    """
    out: list[dict[str, Any]] = []
    for agency_id, entry in index.get("agencies", {}).items():
        if allowed_ids is not None and agency_id not in allowed_ids:
            continue
        hist = entry.get("history", [])
        if len(hist) < 2:
            continue
        prev, cur = hist[-2], hist[-1]
        if required_rubric_version is not None and (
            str(prev.get("rubric_version") or "") != required_rubric_version
            or str(cur.get("rubric_version") or "") != required_rubric_version
        ):
            continue
        if not same_producer_contract(prev, cur):
            continue
        grade_changed = prev.get("grade") != cur.get("grade")
        delta = round(float(cur.get("score", 0)) - float(prev.get("score", 0)), 1)
        if not grade_changed and abs(delta) < min_score_delta:
            continue
        regressed = grade_changed and (
            GRADE_RANK.get(str(cur.get("grade")), 0) < GRADE_RANK.get(str(prev.get("grade")), 0)
        )
        out.append(
            {
                "id": agency_id,
                "name": entry.get("name", agency_id),
                "from_grade": prev.get("grade"),
                "to_grade": cur.get("grade"),
                "from_score": prev.get("score"),
                "to_score": cur.get("score"),
                "score_delta": delta,
                "regressed": bool(regressed or delta < 0),
                "since": prev.get("date"),
                "date": cur.get("date"),
            }
        )
    # Regressions first (the actionable ones), then largest absolute move.
    out.sort(key=lambda c: (not c["regressed"], -abs(float(c["score_delta"]))))
    return out


def compute_export_changes(
    artifacts_by_id: dict[str, dict[str, Any]],
    *,
    allowed_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Agencies whose export changed structurally on the latest run (EXP-18).

    A grade or score move (``compute_changes``) and a structural export change
    are different events: a route can drop out of an export with no notice the
    validator catches, so the grade never moves even though a rider-facing
    change happened. Feeds the site-wide Atom feed
    (``atomfeed.site_change_feed``) so a subscriber hears about both kinds of
    change. Pure over the already-assembled per-agency artifacts, mirroring
    ``compute_changes``'s shape over the index.
    """
    out: list[dict[str, Any]] = []
    for agency_id, artifact in artifacts_by_id.items():
        if allowed_ids is not None and agency_id not in allowed_ids:
            continue
        export = artifact.get("export_diff")
        changes = (export or {}).get("changes") or []
        if not changes:
            continue
        out.append(
            {
                "id": agency_id,
                "name": artifact.get("agency", {}).get("name", agency_id),
                # Coerced here, not at the Atom entry: a missing snapshot_date
                # would otherwise reach the feed as the string "None" inside a
                # reader-visible sentence ("On None, X's GTFS export changed").
                "date": str(artifact.get("snapshot_date") or ""),
                "changes": list(changes),
            }
        )
    out.sort(key=lambda c: (str(c["date"]), str(c["id"])), reverse=True)
    return out


def _changes_sections(changes: list[dict[str, Any]], *, baseline_date: str | None = None) -> str:
    """The upward/downward sections of the change feed
    (compute_changes), side by side on wide screens. Rendered inside the
    national pulse page; reuses the delta-* styles from the per-agency trend
    section."""
    improved = sorted(
        (c for c in changes if not c["regressed"]), key=lambda c: -float(c["score_delta"])
    )
    declined = sorted((c for c in changes if c["regressed"]), key=lambda c: float(c["score_delta"]))

    def _rows(items: list[dict[str, Any]], up: bool) -> str:
        if not items:
            msg = (
                "No comparable upward moves were recorded in this snapshot."
                if up
                else "No comparable downward moves were recorded in this snapshot."
            )
            return f'<li class="delta-row"><span class="delta-cat">{msg}</span></li>'
        cls, arrow, word = (
            ("delta-up", "&#9650;", "up") if up else ("delta-down", "&#9660;", "down")
        )
        rows = []
        for c in items:
            delta = abs(float(c["score_delta"]))
            grade = (
                f"{esc(c.get('from_grade'))} &rarr; {esc(c.get('to_grade'))}"
                if c.get("from_grade") != c.get("to_grade")
                else esc(c.get("to_grade"))
            )
            rows.append(
                f'<li class="delta-row">'
                f'<a class="delta-cat" href="/agency/{esc(c["id"])}/"><bdi>{esc(c["name"])}</bdi></a>'
                f'<span class="delta {cls}"><span aria-hidden="true">{arrow}</span> '
                f"{word} {delta:g} &middot; {grade}</span></li>"
            )
        return "".join(rows)

    movement = (
        '<p class="page-lede">This is the first comparable snapshot under the current '
        f"scoring contract, dated {esc(baseline_date)}. Any scores from earlier contracts "
        "are intentionally excluded, so there is no prior comparable snapshot yet.</p>"
        if not changes and baseline_date
        else _movement_balance(changes)
    )
    return f"""{movement}
    <div class="section-grid">
    <section aria-labelledby="improved-h">
      <h2 class="section-title" id="improved-h">Most improved</h2>
      <ul class="delta-list">{_rows(improved, True)}</ul>
    </section>
    <section aria-labelledby="attention-h">
      <h2 class="section-title" id="attention-h">Needs attention</h2>
      <ul class="delta-list">{_rows(declined, False)}</ul>
    </section>
    </div>
    <p class="subscribe-line"><a href="/changes/feed.xml">Subscribe to changes (Atom)</a>
    to get grade drops and export changes in a feed reader or a webhook, with no
    sign-up. Each agency also has its own feed at
    <code>/agency/&lt;id&gt;/feed.xml</code>.</p>"""


def _remove_unlisted_agency_pages(agency_pages: Path, published_ids: set[str]) -> None:
    """Remove generated HTML for ids absent from the bounded artifact index."""
    if not agency_pages.exists():
        return
    for page_dir in agency_pages.iterdir():
        if page_dir.is_dir() and page_dir.name not in published_ids:
            shutil.rmtree(page_dir)


def _scope_index_to_canonical_registry(
    index: dict[str, Any], registry_by_id: dict[str, Agency]
) -> int:
    """Drop stale/unlisted feed records from the current public index in place.

    Reindex normally enforces this boundary first. Rendering enforces it again
    so a registry retirement cannot leave an old scorecard public merely
    because deploy started from a previously committed index.
    """
    if not registry_by_id:
        return 0
    indexed = index.setdefault("agencies", {})
    removed = [
        agency_id
        for agency_id in indexed
        if agency_id not in registry_by_id or not registry_by_id[agency_id].is_canonical_feed
    ]
    for agency_id in removed:
        indexed.pop(agency_id, None)
    return len(removed)


def _published_alias_target(
    agency: Agency, registry_by_id: dict[str, Agency], published_ids: set[str]
) -> str:
    """Resolve a retained alias to the live scorecard it should redirect to."""
    target = agency.alias_of
    seen = {agency.id}
    while target and target not in seen:
        if target in published_ids:
            return target
        seen.add(target)
        target_agency = registry_by_id.get(target)
        target = target_agency.alias_of if target_agency else ""
    return ""


def _removed_twin_redirects(
    registry_by_id: dict[str, Agency],
    published_ids: set[str],
    twins: list[RemovedTwin] | None = None,
) -> dict[str, str]:
    """Map each removed duplicate id to the live scorecard that replaced it.

    The kept record is followed through any later retained alias, the same
    way an alias redirect resolves. Nothing is written for an id that is a
    registry record or a published scorecard again (it owns its URL), or
    whose successor no longer publishes a scorecard: a redirect to a page
    that is gone would only move the 404.
    """
    if twins is None:
        twins = load_removed_twins()
    redirects: dict[str, str] = {}
    for twin in twins:
        if twin.id in registry_by_id or twin.id in published_ids:
            continue
        if twin.kept in published_ids:
            redirects[twin.id] = twin.kept
            continue
        kept = registry_by_id.get(twin.kept)
        target = _published_alias_target(kept, registry_by_id, published_ids) if kept else ""
        if target:
            redirects[twin.id] = target
    return redirects


def _write_removed_twin_redirects(
    write: Callable[[str, str], None],
    registry_by_id: dict[str, Agency],
    published_ids: set[str],
    retained_agency_redirects: dict[str, str],
) -> None:
    """Write a redirect page for each resolvable removed twin, and record it.

    A path an alias already redirects keeps that redirect. Kept out of
    ``render_site`` so the orchestrator's complexity does not grow
    (docs/lint-complexity-ratchet.md).
    """
    for source_id, target in _removed_twin_redirects(registry_by_id, published_ids).items():
        source_path = f"/agency/{source_id}/"
        if source_path in retained_agency_redirects:
            continue
        retained_agency_redirects[source_path] = f"/agency/{target}/"
        successor = registry_by_id.get(target)
        write(
            f"agency/{source_id}/index.html",
            _redirect_page(
                f"/agency/{target}/",
                successor.name if successor else target,
                link_label=successor.name if successor else None,
            ),
        )


# The pages every scorecard links beside itself. When a scorecard moves, each
# of their old addresses points at the successor's scorecard, which links its
# own brief, board and (when there is one) clearance log. Not at the
# successor's brief or board: those are noindex, and a redirect must land on a
# page that can be indexed (the structural SEO contract's alias rule).
_AGENCY_COMPANION_PAGES: tuple[tuple[str, str], ...] = (
    ("brief/", "call-prep brief"),
    ("board/", "board one-pager"),
    ("fixes/", "clearance log"),
)


def _write_agency_subpage_redirects(
    write: Callable[[str, str], None],
    registry_by_id: dict[str, Agency],
    retained_agency_redirects: dict[str, str],
) -> None:
    """Redirect a moved scorecard's brief, board and clearance-log URLs too.

    A retired or removed id's scorecard already redirects, but the pages it
    linked beside itself answered 404, and Search Console counts them: in a
    2026-10-11 probe every brief, board and fixes URL of a redirected id was a
    404. Each now redirects to the successor's scorecard and is recorded in the
    redirect manifest, so the structural SEO gate validates it like any other
    redirect. Kept out of ``render_site`` so the orchestrator's complexity does
    not grow (docs/lint-complexity-ratchet.md).
    """
    for source_path, target_path in sorted(retained_agency_redirects.copy().items()):
        target_id = target_path.strip("/").rsplit("/", 1)[-1]
        successor = registry_by_id.get(target_id)
        successor_name = successor.name if successor else target_id
        for suffix, label in _AGENCY_COMPANION_PAGES:
            companion = f"{source_path}{suffix}"
            if companion in retained_agency_redirects:
                continue
            retained_agency_redirects[companion] = target_path
            write(
                f"{companion.lstrip('/')}index.html",
                _redirect_page(
                    target_path,
                    f"{successor_name} {label}",
                    link_label=successor_name,
                ),
            )


def _remove_stale_agency_index_pages(page_root: Path) -> None:
    """Remove only generated numeric directory pages before rebuilding them."""
    if not page_root.exists():
        return
    for page_dir in page_root.iterdir():
        if page_dir.is_dir() and page_dir.name.isdigit():
            shutil.rmtree(page_dir)


def _scope_liveness_state(
    liveness_state: dict[str, dict[str, Any]], published_ids: set[str]
) -> dict[str, dict[str, Any]]:
    """Restrict refresh-success evidence to the current published catalog."""
    return {
        agency_id: record
        for agency_id, record in liveness_state.items()
        if agency_id in published_ids
    }


def _has_auditable_change_contract(payload: object) -> bool:
    """Whether a named-change snapshot discloses a complete comparison contract."""
    if not isinstance(payload, dict):
        return False
    comparison = payload.get("comparison")
    eligible = payload.get("comparison_eligible_count")
    changes = payload.get("changes")
    if not isinstance(comparison, dict) or not isinstance(eligible, int):
        return False
    if comparison.get("eligible_count") != eligible:
        return False
    if not isinstance(changes, list) or payload.get("count") != len(changes):
        return False
    for key in (
        "required_rubric_version",
        "required_scoring_profile_id",
        "required_validator_version",
        "required_reader_archive_profile",
    ):
        if not isinstance(comparison.get(key), str) or not comparison[key].strip():
            return False
    return isinstance(comparison.get("required_measured_categories"), list)


def _prune_unverifiable_change_snapshots(changes_dir: Path) -> None:
    """Remove legacy named-change JSON that cannot prove its comparison basis."""
    if not changes_dir.exists():
        return
    for path in changes_dir.glob("*.json"):
        try:
            payload = json.loads(path.read_text())
        except (OSError, ValueError):
            payload = None
        if not _has_auditable_change_contract(payload):
            path.unlink(missing_ok=True)


def _apply_registry_agency_names(
    index: dict[str, Any],
    registry_by_id: dict[str, Agency],
) -> bool:
    """Overlay mutable curated names onto the current derived index."""
    changed = False
    for agency_id, entry in (index.get("agencies") or {}).items():
        if not isinstance(entry, dict):
            continue
        registry = registry_by_id.get(str(agency_id))
        name = resolve_published_agency_name(
            str(agency_id),
            registry_name=registry.name if registry else "",
            artifact_name=str(entry.get("name") or ""),
        )
        if entry.get("name") != name:
            entry["name"] = name
            changed = True
    return changed


def _write_fixes_and_docs(root: Path, write: Callable[..., None]) -> None:
    fixes_dir = root / "docs" / "fixes"
    fix_guides: list[dict[str, str]] = []
    for md_file in sorted(fixes_dir.glob("*.md")):
        if md_file.stem == "README":
            continue
        FIX_CODES_WITH_PAGES.add(md_file.stem)
    for md_file in sorted(fixes_dir.glob("*.md")):
        if md_file.stem == "README":
            continue
        code = md_file.stem
        document = _parse_authored_markdown(md_file.read_text(), str(md_file))
        body_html, title_text = _md_to_html(document.body)
        fix_guides.append(
            {
                "code": code,
                "title": title_text or f"Fix: {code}",
                "description": _fix_description(body_html, code),
                "category": _fix_category(code),
            }
        )
        write(
            f"fix/{code}/index.html",
            _render_fix(code, document),
            f"{BASE_URL}/fix/{code}/",
            lastmod=document.date_modified,
        )
    write(
        "fix/index.html",
        _render_fix_index(fix_guides, common_guide=_write_common_findings_page(root, write)),
        f"{BASE_URL}/fix/",
    )
    write("how-to-read/index.html", _render_guide(), f"{BASE_URL}/how-to-read/")
    write("concept/index.html", _redirect_page("/how-to-read/", "Design concept"))
    write("accessibility/index.html", _render_accessibility(), f"{BASE_URL}/accessibility/")
    from .corrections import load_corrections

    write(
        "corrections/index.html",
        _render_corrections(
            sorted(load_corrections().values(), key=lambda entry: entry.agency_name)
        ),
        f"{BASE_URL}/corrections/",
    )
    write("claim/index.html", _render_claim_page(), f"{BASE_URL}/claim/")
    validate_catalogs()
    write("es/index.html", _render_spanish_rider_page(), f"{BASE_URL}/es/")
    write("404.html", _render_not_found_page())
    for locale in SUPPORTED_LOCALES:
        write(f"locales/{locale}.json", (CATALOG_DIR / f"{locale}.json").read_text())
    for locale in APP_CATALOG_LOCALES:
        write(f"locales/app.{locale}.json", (CATALOG_DIR / f"app.{locale}.json").read_text())
    write(
        f"locales/app.{PSEUDOLOCALE}.json",
        json.dumps(load_app_catalog(PSEUDOLOCALE), sort_keys=True, indent=2, ensure_ascii=False)
        + "\n",
    )


def _write_redirects_and_agency_index(
    root: Path,
    web: Path,
    art: Path,
    index: dict[str, Any],
    index_file: Path,
    index_changed: int,
    registry_by_id: dict[str, Agency],
    published_ids: set[str],
    liveness_state: dict[str, dict[str, Any]],
    write: Callable[..., None],
) -> tuple[
    dict[str, list[dict[str, Any]]],
    dict[str, list[dict[str, str]]],
    frozenset[str] | None,
]:
    _remove_unlisted_agency_pages(web / "agency", published_ids)
    retained_agency_redirects: dict[str, str] = {}
    for agency in sorted(registry_by_id.values(), key=lambda item: item.id):
        target = _published_alias_target(agency, registry_by_id, published_ids)
        if target:
            source_path = f"/agency/{agency.id}/"
            target_path = f"/agency/{target}/"
            retained_agency_redirects[source_path] = target_path
            successor = registry_by_id.get(target)
            write(
                f"agency/{agency.id}/index.html",
                _redirect_page(
                    target_path,
                    agency.name,
                    link_label=successor.name if successor else None,
                ),
            )
    _write_removed_twin_redirects(write, registry_by_id, published_ids, retained_agency_redirects)
    _write_agency_subpage_redirects(write, registry_by_id, retained_agency_redirects)
    write(
        "_meta/retained-agency-redirects.json",
        json.dumps(
            {"schema_version": 1, "redirects": retained_agency_redirects}, indent=2, sort_keys=True
        )
        + "\n",
    )
    from .publish import enrich_index_history_provenance

    index_changed |= enrich_index_history_provenance(index, art)
    index_changed |= _apply_registry_agency_names(index, registry_by_id)
    if index_changed:
        index_file.write_text(json.dumps(index, indent=2, sort_keys=True) + "\n")
    histories: dict[str, list[dict[str, Any]]] = {
        str(aid): (entry or {}).get("history") or []
        for aid, entry in (index.get("agencies") or {}).items()
    }
    _remove_stale_agency_index_pages(web / "agencies" / "page")
    fixlog_receipts: dict[str, list[dict[str, str]]] = {
        agency_id: load_fixlog(art / agency_id)
        for agency_id in sorted(index["agencies"])
        if (art / agency_id / "latest.json").exists()
    }
    fixlog_ids = frozenset(
        agency_id for agency_id, found in fixlog_receipts.items() if fixlog_is_indexable(found)
    )
    clearance_sitemap_ids = load_clearance_sitemap_ids(root)
    directory_places = _published_directory_places(art)
    sync_home_place_chips(web / "index.html", art)
    agency_count = len(index.get("agencies") or {})
    agency_page_count = max(1, math.ceil(agency_count / _AGENCY_INDEX_PAGE_SIZE))
    for page_number in range(1, agency_page_count + 1):
        page_href = _agency_index_href(page_number)
        page_rel = (
            "agencies/index.html" if page_number == 1 else f"agencies/page/{page_number}/index.html"
        )
        write(
            page_rel,
            _render_agency_index(
                index,
                liveness_state,
                page=page_number,
                page_size=_AGENCY_INDEX_PAGE_SIZE,
                fixlog_ids=fixlog_ids,
                places=directory_places,
            ),
            f"{BASE_URL}{page_href}",
            lastmod=agency_index_lastmod(
                index, liveness_state, page=page_number, page_size=_AGENCY_INDEX_PAGE_SIZE
            ),
        )
    return histories, fixlog_receipts, clearance_sitemap_ids


def _build_catalog_pass(
    art: Path,
    index: dict[str, Any],
    registry_by_id: dict[str, Agency],
    states: dict[str, str],
    now: dt.datetime,
) -> tuple[
    list[dict[str, Any]],
    list[dict[str, Any]],
    list[dict[str, Any]],
    dict[str, dict[str, Any]],
    dict[str, list[dict[str, Any]]],
]:
    catalog: list[dict[str, Any]] = []
    directory_catalog: list[dict[str, Any]] = []
    ntd_artifacts: list[dict[str, Any]] = []
    artifacts_by_id: dict[str, dict[str, Any]] = {}
    problem_findings_by_id: dict[str, list[dict[str, Any]]] = {}
    from .features import feature_measurements

    for agency_id in sorted(index["agencies"]):
        latest = art / agency_id / "latest.json"
        if not latest.exists():
            continue
        try:
            artifact = json.loads(latest.read_text())
        except (json.JSONDecodeError, OSError) as exc:
            print(f"::warning title=unreadable artifact::skipping {latest}: {exc}", file=sys.stderr)
            continue
        redact_artifact(artifact)
        overall = artifact["overall"]
        categories = artifact.get("categories", {})
        fresh = categories.get("freshness", {}).get("details", {})
        comp = categories.get("completeness", {}).get("details", {})
        feed = artifact.get("feed", {})
        fixes = artifact.get("top_fixes", [])
        days = fresh.get("days_until_expiry")
        agency_cfg = registry_by_id.get(agency_id)
        artifact_agency = artifact.setdefault("agency", {})
        artifact_agency["name"] = resolve_published_agency_name(
            agency_id,
            registry_name=agency_cfg.name if agency_cfg else "",
            artifact_name=str(artifact_agency.get("name") or ""),
        )
        location = resolve_published_location(
            registry_country=agency_cfg.country if agency_cfg else "",
            registry_subdivision_code=agency_cfg.subdivision_code if agency_cfg else "",
            registry_subdivision_name=agency_cfg.subdivision_name if agency_cfg else "",
            artifact_country=str(artifact_agency.get("country") or ""),
            artifact_subdivision_code=str(artifact_agency.get("subdivision_code") or ""),
            artifact_subdivision_name=str(artifact_agency.get("subdivision_name") or ""),
            legacy_state=states.get(agency_id, ""),
        )
        artifact_agency["state"] = states.get(agency_id, "")
        artifacts_by_id[agency_id] = artifact
        ntd_artifacts.append(artifact)
        problem_findings_by_id[agency_id] = agency_findings(artifact)
        catalog_record: dict[str, Any] = {
            "id": agency_id,
            "name": artifact["agency"]["name"],
            "grade": overall["grade"],
            "grade_qualifier": grade_qualifier(artifact),
            "score": overall["score"],
            "correctness": (categories.get("correctness") or {}).get("score"),
            "freshness": (categories.get("freshness") or {}).get("score"),
            "completeness": (categories.get("completeness") or {}).get("score"),
            "realtime": (categories.get("realtime") or {}).get("score"),
            "state": states.get(agency_id, ""),
            "country": location.country_code,
            "stops": comp.get("stops"),
            "snapshot_date": artifact["snapshot_date"],
            "days_until_expiry": days,
            "service_horizon_status": resolve_service_horizon_status(
                fresh, artifact.get("snapshot_date")
            ),
            "expiry_status": expiry_status(days),
            "ntd_ready": (ntd_assess(artifact).status if location.country_code == "US" else None),
            "google_gate": google_from_artifact(artifact, now.date()).status,
            "feed_url": feed.get("static_url"),
            "top_fix": fixes[0]["fix"] if fixes else None,
            "scorecard_url": f"{BASE_URL}/agency/{agency_id}/",
            "mdb_id": agency_cfg.mdb_id if agency_cfg else "",
            "validator_version": artifact.get("validator_version"),
            "reader_archive_profile": reader_archive_profile(artifact),
            "rubric_version": artifact.get("rubric_version"),
            "scoring_profile_id": (artifact.get("scoring_profile") or {}).get("id"),
            "scoring_profile_rubric_version": (artifact.get("scoring_profile") or {}).get(
                "rubric_version"
            ),
            "retrieved_at": artifact.get("generated_at"),
            "feed_sha256": feed.get("sha256"),
        }
        if location.subdivision_code:
            catalog_record["subdivision_code"] = location.subdivision_code
        if location.subdivision_name:
            catalog_record["subdivision_name"] = location.subdivision_name
        catalog.append(catalog_record)
        directory_record = dict(catalog_record)
        directory_record.update(feature_measurements(artifact))
        directory_catalog.append(directory_record)
    return catalog, directory_catalog, ntd_artifacts, artifacts_by_id, problem_findings_by_id


def _load_dated_agency_artifacts(agency_dir: Path) -> list[dict[str, Any]]:
    dated_artifacts: list[dict[str, Any]] = []
    for dated_path in sorted(agency_dir.glob("[0-9]" * 4 + "-[0-9][0-9]-[0-9][0-9].json")):
        try:
            dated_artifacts.append(json.loads(dated_path.read_text()))
        except (json.JSONDecodeError, OSError):
            continue
    return dated_artifacts


def _load_canada_equity_and_programs(
    art: Path, write: Callable[..., None]
) -> tuple[dict[str, Any], set[str]]:
    canada_equity: dict[str, Any] = {}
    ce_path = art / "canada-equity.json"
    if ce_path.exists():
        try:
            ce_doc = json.loads(ce_path.read_text())
            canada_equity = ce_doc.get("agencies", {})
            write("api/v1/canada-equity.json", json.dumps(ce_doc, indent=2, sort_keys=True) + "\n")
        except (json.JSONDecodeError, OSError):
            canada_equity = {}
    program_ids: set[str] = set()
    rollup_index_file = art / "rollups" / "index.json"
    if rollup_index_file.exists():
        try:
            program_ids = {
                str(r.get("id", ""))
                for r in json.loads(rollup_index_file.read_text()).get("rollups", [])
                if (art / "rollups" / f"{r.get('id', '')}.json").exists()
            }
        except (json.JSONDecodeError, OSError):
            program_ids = set()
    return canada_equity, program_ids


def _render_agency_pages_pass(
    *,
    web: Path,
    art: Path,
    root: Path,
    index: dict[str, Any],
    by_id: dict[str, dict[str, Any]],
    registry_by_id: dict[str, Agency],
    records_by_place: dict[tuple[str, str], list[dict[str, Any]]],
    agency_seo_metadata: dict[str, AgencySeoMetadata],
    liveness_state: dict[str, dict[str, Any]],
    fixlog_receipts: dict[str, list[dict[str, str]]],
    clearance_sitemap_ids: frozenset[str] | None,
    effort_bands: dict[str, str],
    withheld_sources: frozenset[str] | None,
    not_fetched_by_id: dict[str, str],
    now: dt.datetime,
    write: Callable[..., None],
) -> list[dict[str, Any]]:
    from .config import AGENCIES as _REGISTRY
    from .consequence import join_feed_context
    from .consequence_sources import load_render_sources
    from .mode_language import adapt_artifact_language
    from .ridership import duplicate_ntd_reporter_ids as _duplicate_reporters

    canada_equity, program_ids = _load_canada_equity_and_programs(art, write)
    consequence_sources = load_render_sources(
        root,
        frozenset(_duplicate_reporters(a for a in _REGISTRY.values() if a.is_canonical_feed)),
    )
    map_features: list[dict[str, Any]] = []
    for agency_id in sorted(index["agencies"]):
        latest = art / agency_id / "latest.json"
        if not latest.exists() or agency_id not in by_id:
            continue
        try:
            artifact = json.loads(latest.read_text())
        except (json.JSONDecodeError, OSError):
            continue
        redact_artifact(artifact)
        with _rendering_feed(agency_id):
            agency_cfg = registry_by_id.get(agency_id)
            artifact_agency = artifact.setdefault("agency", {})
            artifact_agency["name"] = resolve_published_agency_name(
                agency_id,
                registry_name=agency_cfg.name if agency_cfg else "",
                artifact_name=str(artifact_agency.get("name") or ""),
            )
            artifact = adapt_artifact_language(artifact)
            artifact["canada_equity"] = canada_equity.get(agency_id)
            dir_row = by_id[agency_id]
            feature = _map_feature(
                agency_id,
                artifact,
                dir_row.get("state", ""),
                dir_row.get("country", ""),
                dir_row.get("subdivision_code", ""),
                dir_row.get("subdivision_name", ""),
            )
            if feature is not None:
                map_features.append(feature)
            history = index["agencies"][agency_id].get("history", [])
            dated_artifacts = _load_dated_agency_artifacts(art / agency_id)
            prev_artifact = _previous_indexed_artifact(agency_id, history, dated_artifacts)
            stop_names = _geometry_stop_names(art / agency_id / "geometry.geojson")
            receipts = (
                fixlog_receipts[agency_id]
                if agency_id in fixlog_receipts
                else load_fixlog(art / agency_id)
            )
            feed_context = join_feed_context(
                artifact,
                consequence_sources,
                us_state=str(dir_row.get("state") or ""),
            )
            source_withheld = _source_withheld(agency_id, withheld_sources, agency_cfg)
            _write_single_agency_outputs(
                web=web,
                agency_id=agency_id,
                artifact=artifact,
                history=history,
                prev_artifact=prev_artifact,
                dir_row=dir_row,
                liveness=liveness_state.get(agency_id),
                stop_names=stop_names,
                receipts=receipts,
                clearance_sitemap_ids=clearance_sitemap_ids,
                dated_artifacts=dated_artifacts,
                effort_bands=effort_bands,
                seo_meta=agency_seo_metadata[agency_id],
                program_ids=program_ids,
                feed_context=feed_context,
                agency_cfg=agency_cfg,
                peers=similar_feeds(dir_row, records_by_place.get(place_key(dir_row), [])),
                source_withheld=source_withheld,
                not_fetched_reason=not_fetched_by_id.get(agency_id),
                now=now,
                write=write,
            )
    return map_features


def _write_single_agency_outputs(
    *,
    web: Path,
    agency_id: str,
    artifact: dict[str, Any],
    history: list[dict[str, Any]],
    prev_artifact: dict[str, Any] | None,
    dir_row: dict[str, Any],
    liveness: dict[str, Any] | None,
    stop_names: list[str] | None,
    receipts: list[dict[str, str]],
    clearance_sitemap_ids: frozenset[str] | None,
    dated_artifacts: list[dict[str, Any]],
    effort_bands: dict[str, str],
    seo_meta: AgencySeoMetadata,
    program_ids: set[str],
    feed_context: FeedContext | None,
    agency_cfg: Agency | None,
    peers: list[dict[str, Any]],
    source_withheld: bool,
    not_fetched_reason: str | None,
    now: dt.datetime,
    write: Callable[..., None],
) -> None:
    write(
        f"agency/{agency_id}/index.html",
        _render_agency(
            artifact,
            history,
            prev_artifact,
            dir_row,
            liveness,
            stop_names,
            has_fixlog=bool(receipts),
            now=now,
            artifacts=dated_artifacts,
            effort_bands=effort_bands,
            seo_metadata=seo_meta,
            program_ids=program_ids,
            feed_context=feed_context,
            license_notice=notice_for_agency(agency_cfg),
            similar=peers,
            source_withheld=source_withheld,
            not_fetched_reason=not_fetched_reason,
        ),
        f"{BASE_URL}/agency/{agency_id}/",
        lastmod=agency_page_lastmod(history),
    )
    write(
        f"agency/{agency_id}/badge.svg",
        render_named_badge(badge_state(str(artifact["agency"]["name"]), artifact, now.date())),
    )
    write(
        f"agency/{agency_id}/brief/index.html",
        _render_brief(
            artifact,
            history,
            prev_artifact,
            dir_row,
            liveness,
            program_ids,
            effort_bands=effort_bands,
            feed_context=feed_context,
        ),
    )
    write(
        f"agency/{agency_id}/board/index.html",
        _render_board_page(
            artifact,
            history,
            prev_artifact,
            dir_row,
            effort_bands=effort_bands,
            feed_context=feed_context,
        ),
    )
    fixlog_page_dir = web / "agency" / agency_id / "fixes"
    if receipts:
        write(
            f"agency/{agency_id}/fixes/index.html",
            _render_fixlog_page(artifact, receipts, dir_row, seo_metadata=seo_meta),
            (
                f"{BASE_URL}/agency/{agency_id}/fixes/"
                if fixlog_in_sitemap(agency_id, receipts, clearance_sitemap_ids)
                else None
            ),
            lastmod=fixlog_lastmod(receipts),
        )
    elif fixlog_page_dir.exists():
        shutil.rmtree(fixlog_page_dir)
    write(
        f"agency/{agency_id}/feed.xml",
        agency_change_feed(
            agency_id,
            artifact["agency"]["name"],
            _agency_feed_events(artifact, history),
            base_url=BASE_URL,
            checked_on=data_date(artifact.get("snapshot_date")),
        ),
    )


def _collect_rt_summaries(
    published_ids: set[str],
    registry_by_id: dict[str, Agency],
    index: dict[str, Any],
    states: dict[str, str],
) -> list[dict[str, Any]]:
    from .rt_health import RtHealthRecordCorruptError, load_observations, state_path, summarize

    rt_summaries: list[dict[str, Any]] = []
    rt_dir = state_path("_probe").parent
    if not rt_dir.exists():
        return rt_summaries
    for hf in sorted(rt_dir.glob("*.json")):
        rt_id = hf.stem
        if rt_id not in published_ids:
            continue
        try:
            health = summarize(load_observations(rt_id))
        except RtHealthRecordCorruptError:
            log.warning(
                "%s: rt-health record is corrupt; excluding it from the national rollup.", rt_id
            )
            continue
        if health.observations == 0:
            continue
        cfg = registry_by_id.get(rt_id)
        name = cfg.name if cfg else index["agencies"].get(rt_id, {}).get("name", rt_id)
        rt_summaries.append(
            {
                "id": rt_id,
                "name": name,
                "state": states.get(rt_id, ""),
                "country": cfg.country if cfg else "",
                "subdivision_code": cfg.subdivision_code if cfg else "",
                "subdivision_name": cfg.subdivision_name if cfg else "",
                **health.to_dict(),
            }
        )
    return rt_summaries


def _publish_ridership_impact(
    web: Path,
    root: Path,
    ntd_artifacts: list[dict[str, Any]],
    comparable_ids: set[str],
    comparison_metadata: dict[str, Any],
    write: Callable[..., None],
) -> dict[str, Any] | None:
    from . import DATA_ATTRIBUTION, DATA_LICENSE
    from .config import AGENCIES
    from .ridership import duplicate_ntd_reporter_ids, load_ridership, weighted_impact

    (web / "api" / "v1" / "ridership-impact.json").unlink(missing_ok=True)
    rid = load_ridership(root / "data" / "ntd-ridership.csv")
    if rid is None or not comparable_ids:
        return None
    rid_records = []
    for a in ntd_artifacts:
        agency_id = str(a.get("agency", {}).get("id", ""))
        cfg = AGENCIES.get(agency_id) if agency_id in comparable_ids else None
        if cfg is None or cfg.country != "US":
            continue
        days = (a.get("categories", {}).get("freshness", {}).get("details", {})).get(
            "days_until_expiry"
        )
        rid_records.append(
            {
                "id": agency_id,
                "ntd_id": cfg.ntd_id,
                "score": a.get("overall", {}).get("score"),
                "grade": a.get("overall", {}).get("grade"),
                "expiry_status": expiry_status(days),
            }
        )
    candidate_impact = weighted_impact(
        rid_records,
        rid,
        quarantined_ntd_ids=duplicate_ntd_reporter_ids(
            agency for agency in AGENCIES.values() if agency.is_canonical_feed
        ),
    )
    if candidate_impact.get("matched_ntd_reporters", 0) <= 0:
        return None
    write(
        "api/v1/ridership-impact.json",
        json.dumps(
            {
                "license": DATA_LICENSE,
                "attribution": DATA_ATTRIBUTION,
                "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "source": "FTA NTD annual metrics (data.transportation.gov, g27i-aq2u)",
                "comparison_eligible_count": len(comparable_ids),
                "comparison": comparison_metadata,
                **candidate_impact,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
    )
    return candidate_impact


def _load_optional_json(path: Path, *, warn_label: str | None = None) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        return data if isinstance(data, dict) else None
    except (json.JSONDecodeError, OSError) as exc:
        if warn_label:
            print(f"::warning title={warn_label}::{path}: {exc}", file=sys.stderr)
        return None


def _publish_public_api_and_equity(
    *,
    web: Path,
    now: dt.datetime,
    index: dict[str, Any],
    registry_by_id: dict[str, Agency],
    catalog: list[dict[str, Any]],
    states: dict[str, str],
    dataset: dict[str, Any],
    written: list[Path],
    write: Callable[..., None],
) -> None:
    from . import DATA_ATTRIBUTION, DATA_LICENSE
    from .config import AGENCIES
    from .publicapi import build_api
    from .warehouse import duckdb_available, to_parquet

    coverage_agencies = list(AGENCIES.values()) or list(registry_by_id.values())
    locations = {
        str(record["id"]): {
            "country": str(record.get("country") or ""),
            "subdivision_code": str(record.get("subdivision_code") or ""),
            "subdivision_name": str(record.get("subdivision_name") or ""),
        }
        for record in catalog
    }
    api = build_api(
        index,
        agencies=coverage_agencies,
        states=states,
        locations=locations,
        base_url=BASE_URL,
        generated_at=dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
    )
    for name, payload in api.items():
        write(f"api/v1/{name}", json.dumps(payload, indent=2, sort_keys=True) + "\n")
    write(
        "api/v1/ids.json",
        json.dumps(
            {
                "license": DATA_LICENSE,
                "attribution": DATA_ATTRIBUTION,
                "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "agencies": [
                    {
                        "id": c["id"],
                        "name": c["name"],
                        "mdb_id": c.get("mdb_id") or None,
                        "ntd_id": (AGENCIES[c["id"]].ntd_id or None)
                        if c["id"] in AGENCIES
                        else None,
                        "feed_url": c.get("feed_url"),
                    }
                    for c in catalog
                ],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
    )
    from .agency_index import INDEX_PATH, build_agency_index

    write(
        INDEX_PATH,
        json.dumps(
            build_agency_index(catalog, generated_at=now.isoformat(timespec="seconds")),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        + "\n",
    )
    if duckdb_available():
        to_parquet(dataset["rows"], str(web / "api" / "v1" / "agencies.parquet"))
        written.append(web / "api" / "v1" / "agencies.parquet")


def _write_equity_page(web: Path, write: Callable[..., None]) -> None:
    overlay = _load_optional_json(web / "api" / "v1" / "equity.json") or {}
    states_geo = _load_optional_json(web / "us-states.json") or {}
    write("equity/index.html", _render_equity_page(overlay, states_geo), f"{BASE_URL}/equity/")


def render_site(now: dt.datetime | None = None) -> list[Path]:
    """Generate all static pages, the sitemap, and robots.txt under web/.

    ``now`` is the instant used for wall-clock-relative prose (the liveness
    "checked N hours ago" note); it defaults to the real current time, but a
    caller (e.g. the golden-file test) can freeze it so output derived from
    ``_ago()`` is reproducible.
    """
    now = now or dt.datetime.now(dt.UTC)
    root = _repo_root()
    web = root / "web"
    art = artifacts_dir()
    index_file = art / "index.json"
    index = _load_optional_json(index_file) or {"agencies": {}}
    from . import DATA_ATTRIBUTION, DATA_LICENSE, RUBRIC_VERSION, SCHEMA_VERSION
    from .agencies import read_agencies
    from .comparisons import build_comparison_cohort
    from .config import AGENCIES
    from .dataset import build_quality_dataset, to_csv
    from .features import build_feature_dataset
    from .findings_national import national_problems
    from .global_coverage import build_global_coverage
    from .national_routes import build_national_routes
    from .national_trend import as_of_points, trend_summary
    from .ntd import one_fix_from_ready, portfolio_summary, shapes_portfolio_summary
    from .publicapi import leaderboard
    from .rt_national import national_rt
    from .score import methodology
    from .status_commitment import build_status_commitment

    registry_by_id = dict(AGENCIES) or {agency.id: agency for agency in read_agencies()}
    index_changed = _scope_index_to_canonical_registry(index, registry_by_id)
    published_ids = {str(agency_id) for agency_id in (index.get("agencies") or {})}
    raw_liveness_state = _load_liveness()
    liveness_state = _scope_liveness_state(raw_liveness_state, published_ids)
    effort_bands = _load_effort_bands()
    program_offer = load_program_offer(web)
    withheld_sources = _withheld_source_ids(root)
    written: list[Path] = []
    urls: list[str] = [
        f"{BASE_URL}/",
        f"{BASE_URL}/about/",
        f"{BASE_URL}/support/",
        f"{BASE_URL}/fetcher/",
        f"{BASE_URL}/data/",
        f"{BASE_URL}/data/history/",
        f"{BASE_URL}/submit.html",
        f"{BASE_URL}/try.html",
        f"{BASE_URL}/subscribe.html",
        f"{BASE_URL}/agencies/",
        f"{BASE_URL}/app/",
    ]
    sitemap_lastmods: dict[str, str] = {}
    FIX_CODES_WITH_PAGES.clear()
    COMMON_FINDINGS_LINKED.clear()

    def write(
        rel: str, content: str, url: str | None = None, *, lastmod: str | None = None
    ) -> None:
        path = web / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        written.append(path)
        if url:
            urls.append(url)
            if lastmod:
                sitemap_lastmods[url] = lastmod

    _write_fixes_and_docs(root, write)

    status_doc = build_status_commitment(liveness_state, now, BASE_URL)
    status_doc["scope"] = {
        "published_feed_record_count": len(published_ids),
        "liveness_records_in_scope": len(liveness_state),
        "liveness_records_outside_current_published_set": (
            len(raw_liveness_state) - len(liveness_state)
        ),
        "note": (
            "Liveness statistics are restricted to feed records in the current published "
            "artifact index. Records outside that index are excluded."
        ),
    }
    write("api/v1/status.json", json.dumps(status_doc, indent=2, sort_keys=True) + "\n")
    crosswalk_file = root / "docs" / "crosswalk.md"
    if crosswalk_file.exists():
        crosswalk = _parse_authored_markdown(crosswalk_file.read_text(), str(crosswalk_file))
        write(
            "crosswalk/index.html",
            _render_crosswalk_page(crosswalk),
            f"{BASE_URL}/crosswalk/",
            lastmod=crosswalk.date_modified,
        )
    _write_validator_page(root, write)

    histories, fixlog_receipts, clearance_sitemap_ids = _write_redirects_and_agency_index(
        root,
        web,
        art,
        index,
        index_file,
        index_changed,
        registry_by_id,
        published_ids,
        liveness_state,
        write,
    )
    states = _states_by_agency()
    catalog, directory_catalog, ntd_artifacts, artifacts_by_id, problem_findings_by_id = (
        _build_catalog_pass(art, index, registry_by_id, states, now)
    )

    directory = build_directory(
        directory_catalog,
        dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        agencies=registry_by_id.values(),
    )
    (art / "directory.json").write_text(json.dumps(directory, indent=2, sort_keys=True) + "\n")
    by_id = {r["id"]: r for r in directory["agencies"]}
    records_by_place = records_grouped_by_place(directory["agencies"])
    agency_seo_metadata = _plan_agency_seo_metadata(
        directory["agencies"],
        artifacts_by_id,
        registry_by_id,
        source_shown=_source_shown_ids(artifacts_by_id, withheld_sources, registry_by_id),
    )
    for catalog_record in catalog:
        directory_record = by_id[catalog_record["id"]]
        for key in ("size_tier", "national_percentile", "peer_percentile", "comparison_eligible"):
            catalog_record[key] = directory_record[key]

    comparable_records, _comparison_metadata = build_comparison_cohort(
        catalog, agencies=registry_by_id.values()
    )
    comparable_ids = {str(record["id"]) for record in comparable_records}
    comparable_artifacts = [
        artifacts_by_id[aid] for aid in sorted(comparable_ids) if aid in artifacts_by_id
    ]
    aggregate_context = {
        "feed_record_count": len(catalog),
        "comparison_eligible_count": len(comparable_ids),
        "comparison": _comparison_metadata,
    }

    feature_payload = build_feature_dataset(
        directory["agencies"], directory["generated_at"], _comparison_metadata
    )
    write("api/v1/features.json", json.dumps(feature_payload, indent=2, sort_keys=True) + "\n")

    global_coverage_payload = build_global_coverage(
        registry_by_id.values(),
        directory,
        feature_payload,
        now.astimezone(dt.UTC).isoformat(timespec="seconds"),
        now=now,
    )
    write(
        "api/v1/global-coverage.json",
        json.dumps(global_coverage_payload, indent=2, sort_keys=True) + "\n",
    )

    changes = compute_changes(
        index, allowed_ids=comparable_ids, required_rubric_version=RUBRIC_VERSION
    )
    changes_payload = {
        "schema_version": SCHEMA_VERSION,
        "license": DATA_LICENSE,
        "attribution": DATA_ATTRIBUTION,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        **aggregate_context,
        "count": len(changes),
        "changes": changes,
    }
    changes_dir = art / "changes"
    changes_dir.mkdir(parents=True, exist_ok=True)
    _prune_unverifiable_change_snapshots(changes_dir)
    changes_text = json.dumps(changes_payload, indent=2, sort_keys=True) + "\n"
    (changes_dir / "latest.json").write_text(changes_text)
    (changes_dir / f"{now.date().isoformat()}.json").write_text(changes_text)
    write("changes/index.html", _redirect_page("/pulse/#changes", "What changed"))
    export_changes = compute_export_changes(artifacts_by_id, allowed_ids=comparable_ids)
    write(
        "changes/feed.xml",
        site_change_feed(
            changes,
            base_url=BASE_URL,
            comparison=_comparison_metadata,
            export_changes=export_changes,
            checked_on=newest_data_date(
                artifact.get("snapshot_date") for artifact in artifacts_by_id.values()
            ),
        ),
    )

    scoring_json = json.dumps(methodology(), indent=2) + "\n"
    (art / "scoring.json").write_text(scoring_json)
    write("api/v1/scoring.json", scoring_json)

    run_summary = _scope_run_summary(
        _load_optional_json(art / "run" / "latest.json", warn_label="unreadable run summary"),
        catalog,
    )
    not_fetched_by_id = {
        str(aid): str(reason)
        for aid, reason in ((run_summary or {}).get("unreachable_reasons") or {}).items()
        if str(reason).startswith("not fetched:")
    }
    write("api/v1/run-status.json", json.dumps(run_summary, indent=2, sort_keys=True) + "\n")
    write(
        "status/index.html",
        _render_status(status_doc, run_summary, catalog, now, global_coverage_payload),
        f"{BASE_URL}/status/",
    )

    map_features = _render_agency_pages_pass(
        web=web,
        art=art,
        root=root,
        index=index,
        by_id=by_id,
        registry_by_id=registry_by_id,
        records_by_place=records_by_place,
        agency_seo_metadata=agency_seo_metadata,
        liveness_state=liveness_state,
        fixlog_receipts=fixlog_receipts,
        clearance_sitemap_ids=clearance_sitemap_ids,
        effort_bands=effort_bands,
        withheld_sources=withheld_sources,
        not_fetched_by_id=not_fetched_by_id,
        now=now,
        write=write,
    )

    _write_catalog(write, catalog)
    dataset = build_quality_dataset(index, agencies=registry_by_id.values())
    write("dataset.json", json.dumps(dataset, indent=2, sort_keys=True) + "\n")
    write("dataset.csv", to_csv(dataset))

    summary = portfolio_summary(ntd_artifacts)
    one_fix = one_fix_from_ready(ntd_artifacts)
    shapes_summary = shapes_portfolio_summary(ntd_artifacts)
    shapes_payload: dict[str, Any] = {
        "total": shapes_summary.total,
        "ready": shapes_summary.ready,
        "at_risk": shapes_summary.at_risk,
        "not_ready": shapes_summary.not_ready,
        "pct_ready": shapes_summary.pct_ready,
        "flex_only": shapes_summary.flex_only,
        "flex_only_by_state": shapes_summary.flex_only_by_state,
        "by_state": shapes_summary.by_state,
    }
    ntd_payload: dict[str, Any] = {
        "total": summary.total,
        "ready": summary.ready,
        "at_risk": summary.at_risk,
        "not_ready": summary.not_ready,
        "pct_ready": summary.pct_ready,
        "by_state": summary.by_state,
        "one_fix_from_ready": one_fix[:40],
        "one_fix_total": len(one_fix),
        "shapes": shapes_payload,
    }
    reporter_coverage = published_reporter_coverage()
    if reporter_coverage is not None:
        ntd_payload["reporter_coverage"] = reporter_coverage
    write("ntd.json", json.dumps(ntd_payload, indent=2, sort_keys=True) + "\n")
    ntd_state_links = _write_ntd_state_pages(write, ntd_artifacts)
    ntd_lastmod = newest_data_date(a.get("snapshot_date") for a in ntd_artifacts)
    write(
        "ntd/index.html",
        _render_ntd_page(ntd_payload, histories, ntd_state_links),
        f"{BASE_URL}/ntd/",
        lastmod=ntd_lastmod,
    )
    write(
        "ntd/shapes/index.html",
        _render_shapes_page(shapes_payload, ntd_state_links),
        f"{BASE_URL}/ntd/shapes/",
        lastmod=ntd_lastmod,
    )
    write(
        "guide/disappeared-from-trip-planners/index.html",
        _render_disappeared_page(),
        f"{BASE_URL}/guide/disappeared-from-trip-planners/",
    )

    from .access import coverage_record, national_coverage
    from .adoption import adoption_record, national_adoption

    coverage = national_coverage(
        [rec for a in comparable_artifacts if (rec := coverage_record(a)) is not None]
    )
    coverage_payload = {
        "license": DATA_LICENSE,
        "attribution": DATA_ATTRIBUTION,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        **aggregate_context,
        **coverage,
    }
    write(
        "api/v1/accessibility.json", json.dumps(coverage_payload, indent=2, sort_keys=True) + "\n"
    )
    write("access/index.html", _redirect_page("/adoption/#access", "Accessibility data coverage"))
    write(
        "api/index.html",
        _redirect_page(
            "/data/#get-h", "The read API", "the open data page, which lists every endpoint"
        ),
    )

    adoption_national = national_adoption(
        [rec for a in comparable_artifacts if (rec := adoption_record(a)) is not None]
    )
    adoption_payload = {
        "license": DATA_LICENSE,
        "attribution": DATA_ATTRIBUTION,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        **aggregate_context,
        **adoption_national,
    }
    write("api/v1/adoption.json", json.dumps(adoption_payload, indent=2, sort_keys=True) + "\n")
    write(
        "adoption/index.html",
        _render_adoption_page(adoption_payload, coverage_payload),
        f"{BASE_URL}/adoption/",
    )
    write("procurement/index.html", _render_procurement(), f"{BASE_URL}/procurement/")
    write("press/index.html", _render_press_page(), f"{BASE_URL}/press/")

    rt_summaries = _collect_rt_summaries(published_ids, registry_by_id, index, states)
    rt_rollup = national_rt([s for s in rt_summaries if str(s.get("id") or "") in comparable_ids])
    rt_payload = {
        "license": DATA_LICENSE,
        "attribution": DATA_ATTRIBUTION,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        **aggregate_context,
        "raw_monitored_feed_record_count": len(rt_summaries),
        **rt_rollup,
    }
    write("api/v1/realtime.json", json.dumps(rt_payload, indent=2, sort_keys=True) + "\n")
    write("realtime/index.html", _render_rt_page(rt_payload, histories), f"{BASE_URL}/realtime/")

    problems = national_problems(
        [problem_findings_by_id[aid] for aid in sorted(comparable_ids)],
        total_feed_records=len(comparable_ids),
    )
    problems_payload = {
        "license": DATA_LICENSE,
        "attribution": DATA_ATTRIBUTION,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        **aggregate_context,
        **problems,
    }
    write("api/v1/problems.json", json.dumps(problems_payload, indent=2, sort_keys=True) + "\n")
    write("problems/index.html", _render_problems_page(problems_payload), f"{BASE_URL}/problems/")

    trend_index = {
        "agencies": {
            aid: {**entry, "history": _current_rubric_history(entry.get("history", []))}
            for aid, entry in index.get("agencies", {}).items()
            if aid in comparable_ids
        }
    }
    trend_points = as_of_points(trend_index)
    trend_sum = trend_summary(trend_points)
    rescored_trend = _rescored_trend(art, index, comparable_ids, trend_points)
    improvers: list[dict[str, Any]] = []
    write(
        "api/v1/trend.json",
        json.dumps(
            {
                "license": DATA_LICENSE,
                "attribution": DATA_ATTRIBUTION,
                "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "summary": trend_sum,
                "points": trend_points,
                "top_improvers": improvers,
                "comparison": _comparison_metadata,
                **({"rescored": rescored_trend} if rescored_trend else {}),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
    )
    write("trends/index.html", _redirect_page("/pulse/#trend", "Coverage trend"))

    geojson = {
        "type": "FeatureCollection",
        "license": DATA_LICENSE,
        "attribution": DATA_ATTRIBUTION,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "features": map_features,
    }
    write("map.geojson", json.dumps(geojson, sort_keys=True) + "\n")
    write("map/index.html", _render_map_page(map_features), f"{BASE_URL}/map/")
    write("compare/index.html", _render_compare_page(catalog), f"{BASE_URL}/compare/")
    write("compare/agencies.json", _render_compare_picker_data(catalog))
    write("query/index.html", _render_query_page(), f"{BASE_URL}/query/")
    write("tools/index.html", _render_tools_page(), f"{BASE_URL}/tools/")
    write("check/index.html", _render_check_page(catalog), f"{BASE_URL}/check/")

    route_grades = {
        c["id"]: {"name": str(c.get("name", c["id"])), "grade": str(c.get("grade", "?"))}
        for c in catalog
    }
    national_routes = build_national_routes(art, route_grades, allowed_agency_ids=published_ids)
    write("routes/index.html", _render_routes_page(national_routes.summary), f"{BASE_URL}/routes/")

    _publish_public_api_and_equity(
        web=web,
        now=now,
        index=index,
        registry_by_id=registry_by_id,
        catalog=catalog,
        states=states,
        dataset=dataset,
        written=written,
        write=write,
    )
    ridership_impact = _publish_ridership_impact(
        web, root, ntd_artifacts, comparable_ids, _comparison_metadata, write
    )

    board = leaderboard(index, dataset, agencies=registry_by_id.values())
    write(
        "pulse/index.html",
        _render_pulse_page(
            board,
            changes,
            trend_points,
            trend_sum,
            improvers,
            ridership_impact,
            histories,
            rescored_trend=rescored_trend,
        ),
        f"{BASE_URL}/pulse/",
    )
    write("leaderboard/index.html", _redirect_page("/pulse/#changes", "Feed changes"))
    write(
        "focus/index.html",
        _render_focus_page(ntd_payload, rt_rollup, catalog),
        f"{BASE_URL}/focus/",
    )
    _write_equity_page(web, write)
    _write_program_pages(art, write, directory["agencies"], program_offer, ntd_state_links)

    write("sitemap.xml", _sitemap(urls, sitemap_lastmods))
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}/sitemap.xml\n")

    roots = sorted({f"web/{p.relative_to(web).parts[0]}" for p in written})
    manifest = root / "build" / "render-manifest.txt"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text("\n".join(roots) + "\n")
    return written
