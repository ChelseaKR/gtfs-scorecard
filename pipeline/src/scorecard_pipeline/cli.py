"""Command-line entrypoint: from feed URL to scorecard artifact, plus the
operational commands the rollout roadmap (docs/roadmap.md) needs.

scorecard run --all
scorecard run --agency unitrans [--date 2026-06-11] [--force-fetch]
scorecard try <gtfs-zip-url-or-path> [--country CA] [--name "Agency"]  # ad-hoc, unpublished
scorecard try <feed> --sarif out.sarif             # notices as SARIF 2.1.0 for code scanning
scorecard diff OLD NEW [--format markdown|json]   # what changed between two artifacts
scorecard sync --country US --state California   # propose registry entries
scorecard discover --expired [--apply]            # find feeds whose URL moved
scorecard vendors [--rollup <id>]                 # expiry status by feed host
scorecard shards --count 4                        # CI fan-out plan (JSON)
scorecard publish-artifacts --root data/artifacts --bucket b --prefix data/artifacts  # changed only
scorecard activation-targets --ids "unitrans yolobus"  # validate manual publish scope
scorecard activation-hydrate --bucket name --targets-file ids.txt  # exact current S3 corpus
scorecard run-summary build --shard 0 --outcomes o.ndjson --started <iso> --out s.json
scorecard run-summary merge --out data/artifacts/run/latest.json s0.json s1.json ...
scorecard alerts [--out digest.md]                # expiry/regression digest
scorecard portfolio-digest [--rollup id] [--out]  # weekly cohort digest for liaisons
scorecard coverage-check [--save]                 # weekly plain-language coverage advisory
scorecard rollups                                 # portfolio rollup artifacts
scorecard campaign --rollup id --kind calendar-renewal  # bounded support worklist
scorecard sensitivity [--factor 0.2]              # rubric weight-sensitivity study
scorecard canary --candidate-version 8.1.0 --candidate-sha256 <hex>  # validator-upgrade report
scorecard reproduce unitrans 2026-06-11            # re-derive a published grade (FIX-02)
scorecard evidence-packet artifact.json [--format markdown]  # vendor remediation record
scorecard fix-outcomes [--format markdown]          # observed resolution and recurrence
scorecard report --agency unitrans [--brand b.yaml] [--out r.html]  # board-ready report file
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import json
import logging
import os
import shutil
import sys
import time
import urllib.parse
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

import requests

from .agencies import AgencyConfigError, load_agencies
from .config import (
    AGENCIES as AGENCIES,
)
from .config import (
    Agency,
    current_agency_ids,
    raw_dir,
    repo_root,
)
from .config import (
    utc_today as utc_today,
)
from .constants_export import GRADE_RANK
from .fetch import FetchResult, fetch_static, prepare_reader_archive
from .metrics import CategoryResult, correctness
from .net import UnsafeURLError
from .publish import build_artifact, publish
from .rt import capture_window, realtime, scheduled_trip_ids_at
from .rt_drift import compute_drift, vehicle_plausibility
from .score import build_scorecard, build_scorecard_for_fetch, score_feed_content
from .url_redaction import redact_url_text
from .validate import (
    ValidationReport,
    country_scoped_output_dir,
    parse_report,
    run_validator,
    validator_country_code,
)
from .worklock import heavy_section, outside_heavy_section

if TYPE_CHECKING:  # imported lazily at runtime, inside the commands that use it
    from .liveness import LivenessRecord

from .cli_catalog import (
    _CATALOG_PERMISSION_LIMITATION as _CATALOG_PERMISSION_LIMITATION,
)
from .cli_catalog import (
    _DEFAULT_PROPOSAL_COLUMNS as _DEFAULT_PROPOSAL_COLUMNS,
)
from .cli_catalog import (
    _SYNC_CANDIDATE_LEDGER_SCHEMA_VERSION as _SYNC_CANDIDATE_LEDGER_SCHEMA_VERSION,
)
from .cli_catalog import (
    _SYNC_PROPOSAL_CONTRACT_VERSION as _SYNC_PROPOSAL_CONTRACT_VERSION,
)
from .cli_catalog import (
    _SYNC_SOURCE_METADATA_FORMAT_CHECKER as _SYNC_SOURCE_METADATA_FORMAT_CHECKER,
)
from .cli_catalog import (
    _SYNC_SOURCE_METADATA_SCHEMA_FILENAME as _SYNC_SOURCE_METADATA_SCHEMA_FILENAME,
)
from .cli_catalog import (
    _SYNC_SOURCE_METADATA_SCHEMA_SHA256 as _SYNC_SOURCE_METADATA_SCHEMA_SHA256,
)
from .cli_catalog import (
    _SYNC_SOURCE_METADATA_SCHEMA_URL as _SYNC_SOURCE_METADATA_SCHEMA_URL,
)
from .cli_catalog import (
    _SYNC_SOURCE_METADATA_SCHEMA_VERSION as _SYNC_SOURCE_METADATA_SCHEMA_VERSION,
)
from .cli_catalog import (
    CATALOG_PAUSED_EXIT as CATALOG_PAUSED_EXIT,
)
from .cli_catalog import (
    _catalog_feeds as _catalog_feeds,
)
from .cli_catalog import (
    _cmd_backfill_state as _cmd_backfill_state,
)
from .cli_catalog import (
    _cmd_discover as _cmd_discover,
)
from .cli_catalog import (
    _cmd_supersessions as _cmd_supersessions,
)
from .cli_catalog import (
    _cmd_sync as _cmd_sync,
)
from .cli_catalog import (
    _cmd_vendor_radar as _cmd_vendor_radar,
)
from .cli_catalog import (
    _cmd_vendor_report as _cmd_vendor_report,
)
from .cli_catalog import (
    _csv_header as _csv_header,
)
from .cli_catalog import (
    _expiry_status_for as _expiry_status_for,
)
from .cli_catalog import (
    _is_offset_datetime as _is_offset_datetime,
)
from .cli_catalog import (
    _report_discovery as _report_discovery,
)
from .cli_catalog import (
    _sync_proposal_outputs as _sync_proposal_outputs,
)
from .cli_catalog import (
    _sync_registry_identity as _sync_registry_identity,
)
from .cli_catalog import (
    _sync_registry_matches as _sync_registry_matches,
)
from .cli_catalog import (
    _sync_source_metadata as _sync_source_metadata,
)
from .cli_catalog import (
    _sync_source_metadata_schema_bytes as _sync_source_metadata_schema_bytes,
)
from .cli_catalog import (
    _sync_source_metadata_schema_path as _sync_source_metadata_schema_path,
)
from .cli_catalog import (
    _sync_source_metadata_validator as _sync_source_metadata_validator,
)
from .cli_catalog import (
    _sync_source_reference as _sync_source_reference,
)
from .cli_catalog import (
    _sync_tool_identity as _sync_tool_identity,
)
from .cli_catalog import (
    _validate_sync_output_paths as _validate_sync_output_paths,
)
from .cli_catalog import (
    _validate_sync_source_metadata as _validate_sync_source_metadata,
)
from .cli_catalog import (
    _validated_sync_catalog as _validated_sync_catalog,
)
from .cli_outputs import (
    _cmd_alerts as _cmd_alerts,
)
from .cli_outputs import (
    _cmd_backfill_index_history as _cmd_backfill_index_history,
)
from .cli_outputs import (
    _cmd_bundle as _cmd_bundle,
)
from .cli_outputs import (
    _cmd_bundle_email as _cmd_bundle_email,
)
from .cli_outputs import (
    _cmd_bundle_sample as _cmd_bundle_sample,
)
from .cli_outputs import (
    _cmd_campaign as _cmd_campaign,
)
from .cli_outputs import (
    _cmd_canary as _cmd_canary,
)
from .cli_outputs import (
    _cmd_coverage_check as _cmd_coverage_check,
)
from .cli_outputs import (
    _cmd_explain as _cmd_explain,
)
from .cli_outputs import (
    _cmd_notify as _cmd_notify,
)
from .cli_outputs import (
    _cmd_portfolio_digest as _cmd_portfolio_digest,
)
from .cli_outputs import (
    _cmd_program_refunds as _cmd_program_refunds,
)
from .cli_outputs import (
    _cmd_reindex as _cmd_reindex,
)
from .cli_outputs import (
    _cmd_render_constants as _cmd_render_constants,
)
from .cli_outputs import (
    _cmd_render_measure as _cmd_render_measure,
)
from .cli_outputs import (
    _cmd_render_site as _cmd_render_site,
)
from .cli_outputs import (
    _cmd_report as _cmd_report,
)
from .cli_outputs import (
    _cmd_reproduce as _cmd_reproduce,
)
from .cli_outputs import (
    _cmd_rescore_history as _cmd_rescore_history,
)
from .cli_outputs import (
    _cmd_rollups as _cmd_rollups,
)
from .cli_outputs import (
    _cmd_trend as _cmd_trend,
)
from .cli_outputs import (
    _save_coverage_baseline as _save_coverage_baseline,
)
from .cli_outputs import (
    _send_digests as _send_digests,
)
from .cli_parser import build_parser as _build_cli_parser

log = logging.getLogger(__name__)


def _maybe_api_report(agency: Agency, sha256: str, validator_version: str):  # type: ignore[no-untyped-def]
    """MobilityData's validation report for this feed's bytes, or None.

    Only attempted for U.S. feeds when the agency pins an mdb id and a Feed API
    token is in the environment (MOBILITY_FEED_API_TOKEN). The Feed API response
    proves feed hash and validator version but does not expose the validator's
    country flag, so reusing it abroad could import country-sensitive notices
    produced under the wrong rules. Every miss falls back to the local validator.
    """
    token = os.environ.get("MOBILITY_FEED_API_TOKEN", "")
    if validator_country_code(agency.country) != "US" or not agency.mdb_id or not token:
        return None
    from .feedapi import try_cached_report

    report = try_cached_report(agency.mdb_id, sha256, validator_version, token)
    if report is not None:
        log.info("%s: reused MobilityData validation (%s)", agency.id, sha256[:12])
    return report


@dataclasses.dataclass(frozen=True)
class RunOutcome:
    """What run_agency actually did, for the FIX-11 run-health summary: the
    artifact path plus the two operational signals a shard's outcome log
    (run_summary.py) needs and that only run_agency's own locals know --
    whether the feed had to fall back to the Mobility Database mirror, and
    whether the validator report was reused from the sha-keyed cache."""

    path: str
    mirrored: bool
    cache_hit: bool


def _realtime_categories(
    agency: Agency,
    static_path: Path,
    date: dt.date,
    *,
    rt_samples: int,
    rt_interval: int,
) -> list[CategoryResult]:
    """Sample and score only the realtime capabilities an agency publishes.

    A list of nothing or one, so the caller adds a scored realtime category
    without having to branch on its absence. Empty when the sampling window
    turned out to be evidence about our fetcher rather than about the feed:
    an absent category renders as not yet measured, where a fabricated one
    would render as a grade.

    TripUpdates analysis reads schedule tables and VehiclePositions analysis
    reads shapes. Avoiding those paths when the corresponding feed kind is not
    configured keeps a partial realtime feed from paying irrelevant CPU and
    memory costs or failing on data that its score does not use.
    """
    # The window is a minute of mostly sleeping, so it gives the shared turn
    # back (worklock.py). Its end is read before the turn is taken again: the
    # scheduled trips are the ones due when the samples were taken, however
    # long a sibling's validator then keeps this run waiting.
    with outside_heavy_section():
        window = capture_window(agency, date, samples=rt_samples, interval_seconds=rt_interval)
        sampled_at = dt.datetime.now(dt.UTC)
    has_trip_updates = "trip_updates" in agency.rt_urls
    has_vehicle_positions = "vehicle_positions" in agency.rt_urls
    scheduled = scheduled_trip_ids_at(str(static_path), sampled_at) if has_trip_updates else None
    drift = compute_drift(window.samples, str(static_path)) if has_trip_updates else None
    plausibility = (
        vehicle_plausibility(window.samples, str(static_path)) if has_vehicle_positions else None
    )
    category = realtime(
        window,
        scheduled or None,
        drift=drift,
        plausibility=plausibility,
        configured_kinds=agency.rt_urls,
    )
    return [category] if category is not None else []


def _routability_block(reader_path: Path) -> dict[str, Any]:
    """Build the ungraded routability block without failing a national feed.

    stop_times.txt is streamed, so its size no longer decides whether this block
    can be measured; the remaining way to get here is a trips.txt or stops.txt
    over the whole-table reader's cap. Routability is descriptive and
    zero-deduction, so report that it was not measured rather than withholding
    the feed's graded scorecard, and never let an unread table reach the
    artifact as a count of zero.
    """
    from .gtfs import TableTooLargeError
    from .routability import assess_routability

    try:
        routability = assess_routability(str(reader_path))
    except TableTooLargeError as exc:
        log.warning("%s: routability not measured: %s", reader_path, exc)
        return {
            "measured": False,
            "reason": "table_too_large",
            "findings": [],
        }
    return {
        **routability.to_details(),
        "findings": [finding.to_json() for finding in routability.findings],
    }


def _resolve_validation_report(
    agency: Agency,
    fetched: FetchResult,
    date: dt.date,
    *,
    force_fetch: bool,
) -> tuple[ValidationReport, bool]:
    from .validate import VALIDATOR_VERSION
    from .vcache import load_cached, store_cached

    report = (
        None
        if force_fetch
        else load_cached(
            agency.id,
            fetched.sha256,
            VALIDATOR_VERSION,
            country_code=agency.country,
        )
    )
    if report is not None:
        log.info("%s: validator cache hit (%s)", agency.id, fetched.sha256[:12])
        return report, True
    report = _maybe_api_report(agency, fetched.sha256, VALIDATOR_VERSION)
    if report is None:
        report_dir = country_scoped_output_dir(
            raw_dir() / agency.id / date.isoformat() / "validator",
            agency.country,
        )
        report_path = report_dir / "report.json"
        if not report_path.exists() or force_fetch:
            report_path = run_validator(
                fetched.path,
                report_dir,
                country_code=agency.country,
                large_feed=agency.large_feed,
            )
        report = parse_report(report_path)
    store_cached(
        agency.id,
        fetched.sha256,
        VALIDATOR_VERSION,
        report,
        country_code=agency.country,
    )
    return report, False


def run_agency(
    agency_id: str,
    date: dt.date,
    force_fetch: bool = False,
    rt_samples: int = 3,
    rt_interval: int = 30,
    skip_rt: bool = False,
) -> RunOutcome:
    """Run the full pipeline for one agency; return its RunOutcome."""
    agency = AGENCIES[agency_id]
    fetched = fetch_static(agency, date, force=force_fetch)
    reader_path = fetched.reader_view_path

    # Content-addressed raw archive (FIX-02): keep the bytes that produced this
    # grade, deduplicated by hash, so a disputed grade or `scorecard reproduce`
    # can pull the exact zip later. Best-effort by design (archive.py); never
    # blocks a score.
    from . import archive

    try:
        archive.store(fetched.sha256, fetched.path)
    except OSError as exc:
        log.warning("%s: raw archive write failed: %s", agency.id, exc)

    report, cache_hit = _resolve_validation_report(agency, fetched, date, force_fetch=force_fetch)

    # Rubric 1.6: errors the last record reported that a newly unreadable file
    # hides from this check stay counted until a check can see them again
    # (clearance.still_hidden). The previous record is staged beside this
    # agency's artifacts before the run; without it nothing is carried.
    from .clearance import hidden_from_report, previous_record
    from .config import artifacts_dir as _prior_dir

    hidden = hidden_from_report(previous_record(_prior_dir() / agency.id, date), report)
    cats = [
        correctness(report, hidden),
        *score_feed_content(
            str(reader_path),
            today=date,
            service_type=agency.service_type,
            fare_free=agency.fare_free,
        ),
    ]
    if agency.rt_urls and not skip_rt:
        cats.extend(
            _realtime_categories(
                agency,
                reader_path,
                date,
                rt_samples=rt_samples,
                rt_interval=rt_interval,
            )
        )
    # An expired Mobility Database mirror copy is not the agency's calendar, so
    # its freshness is held out and the failed download leads (score.py).
    scorecard = build_scorecard_for_fetch(
        cats,
        fetch_source=fetched.source,
        configured_url=redact_url_text(agency.static_gtfs_url),
        origin_error=fetched.origin_error,
    )
    # Derive generated_at from the snapshot date (not wall-clock) so re-running a
    # given date reproduces the artifact byte-for-byte (publish.py contract).
    generated_at = dt.datetime.combine(fetched.fetched_date, dt.time(), dt.UTC)
    artifact = build_artifact(agency, fetched, scorecard, generated_at=generated_at)
    # Descriptive route modes are an ungraded contract. They power consumer
    # filtering and presentation without changing any category or overall score.
    from .modes import mode_profile_from_zip

    artifact["mode_profile"] = mode_profile_from_zip(str(reader_path))
    # Ferry-specific schedule capabilities remain descriptive and ungraded.
    # Empty enum values stay unknown, matching the GTFS specification.
    from .ferry_profile import ferry_profile_from_zip

    ferry_profile = ferry_profile_from_zip(
        str(reader_path),
        fare_free=agency.fare_free,
        configured_realtime_kinds=agency.rt_urls,
    )
    if ferry_profile is not None:
        artifact["ferry_profile"] = ferry_profile
    # Beyond-the-grade opportunities (Fares v2, Flex completeness, accessibility):
    # attached as a separate block so they show as recommendations without moving
    # any category score.
    from .recommend import gather_recommendations

    # The block carries recommendations_not_measured only when a check could not
    # run: an empty rows list otherwise means the checks ran and found nothing,
    # which is a different thing and must not read the same on the page.
    artifact.update(gather_recommendations(str(reader_path)).artifact_block())
    # Conformance mark: a pass/not-yet credential over the scores just computed.
    # Attached so the badge and the page can show it without recomputing.
    from .conformance import assess as assess_conformance

    artifact["conformance"] = assess_conformance(artifact).to_dict()
    # A small per-agency geometry (median stop point + bbox) for the national
    # map. Attached when the feed has located stops; absent feeds are simply not
    # plotted. Computed here so the map needs no separate geometry pass.
    from .geo import agency_geo_from_zip

    geo = agency_geo_from_zip(str(reader_path))
    if geo is not None:
        artifact["geo"] = geo
    # Per-agency route + stop geometry for the scorecard map: one deduplicated
    # LineString per route plus the stops as points, drawn from this feed's own
    # shapes.txt and stops.txt. The drawable GeoJSON is written next to the
    # artifacts (committed and served like the dated JSON); a compact summary (the
    # route list with colors and the stop count) rides on the artifact so the
    # page's accessible route table needs no second file read. Feeds with neither
    # routes nor located stops carry no map.
    from .config import artifacts_dir as _artifacts_dir
    from .route_geometry import route_geometry_from_zip

    geometry = route_geometry_from_zip(str(reader_path))
    geometry_dir = _artifacts_dir() / agency.id
    geometry_dir.mkdir(parents=True, exist_ok=True)
    geometry_path = geometry_dir / "geometry.geojson"
    if geometry.feature_collection is not None:
        geometry_path.write_text(
            json.dumps(geometry.feature_collection, sort_keys=True, separators=(",", ":")) + "\n"
        )
        route_map = dict(geometry.summary)
        route_map["path"] = f"data/artifacts/{agency.id}/geometry.geojson"
        artifact["route_map"] = route_map
    else:
        # No drawable geometry this run: drop any stale file so the page falls back
        # cleanly and the artifact stays free of a dead map reference.
        geometry_path.unlink(missing_ok=True)
        artifact["route_map"] = dict(geometry.summary)
    # The export diff (EXP-18): what changed in the feed itself since the last
    # export, diffed from the compact structure fingerprint remembered in the
    # private cache. Best-effort by design; a diff must never block a score.
    from .exportdiff import export_diff

    try:
        diff_block = export_diff(agency.id, str(reader_path), fetched.sha256)
        if diff_block is not None:
            artifact["export_diff"] = diff_block
    except Exception as exc:
        log.warning("%s: export diff failed: %s", agency.id, exc)

    # Routing-flavored usability checks (single-stop trips, orphan stops): a
    # zero-deduction block so the grade is unchanged, attached for the page.
    artifact["routability"] = _routability_block(reader_path)
    # NTD GTFS readiness and optional NTD-ID equality are US-only surfaces:
    # they map the feed onto the FTA National Transit Database, which has no
    # meaning abroad. A non-US agency is scored on the same rubric but skips both,
    # so no hollow NTD box appears (ADR 0026). Absent keys mean the SPA and API
    # omit the section, and render_site gates its recomputed view on country too.
    if agency.country == "US":
        from .gtfs import read_agency_ids, read_shapes_coverage
        from .ntd import assess as assess_ntd_readiness
        from .ntd import assess_id_alignment, assess_shapes_readiness

        # RY2026 feed identity plus optional NTD-ID equality: agency_id presence
        # is required and crosswalked on P-50, while equality to the five-digit
        # NTD ID is only a neutral, zero-deduction convention. The comparison is
        # shown as not-yet-checked when we have no NTD ID on file.
        artifact["ntd_id_alignment"] = assess_id_alignment(
            read_agency_ids(str(reader_path)), agency.ntd_id
        ).to_dict()
        # Shapes readiness: does shapes.txt cover this feed's trips? FTA's July
        # 2025 final rule requires shapes.txt from Reduced, Rural, and Tribal
        # NTD reporters starting Report Year 2026 (Full Reporters, RY2025).
        shapes_coverage = read_shapes_coverage(str(reader_path))
        artifact["shapes_readiness"] = {
            **assess_shapes_readiness(
                shapes_coverage.total_trips,
                shapes_coverage.trips_with_shape,
                flex_only=shapes_coverage.flex_only,
            ).to_dict(),
            **shapes_coverage.stored_fields(),
        }
        # NTD GTFS readiness (published / valid / current / agency_id), precomputed so
        # the web app and API render it without re-deriving the verdict.
        artifact["ntd_readiness"] = assess_ntd_readiness(artifact).to_dict()
    from .mode_language import adapt_artifact_language

    artifact = adapt_artifact_language(artifact)
    path = publish(artifact)
    log.info(
        "%s: %s (%s) -> %s",
        agency.id,
        artifact["overall"]["grade"],
        artifact["overall"]["score"],
        path,
    )
    return RunOutcome(path=str(path), mirrored=fetched.source == "mirror", cache_hit=cache_hit)


def run_adhoc(
    source: str,
    name: str | None,
    date: dt.date,
    country: str = "US",
    *,
    large_feed: bool = False,
) -> dict[str, Any]:
    """Score an arbitrary GTFS Schedule URL or local zip without publishing.

    The artifact only. :func:`run_adhoc_detailed` additionally hands back the
    parsed validator report, which carries the per-notice file and row samples
    the artifact does not.
    """
    artifact, _report = run_adhoc_detailed(source, name, date, country, large_feed=large_feed)
    return artifact


def run_adhoc_detailed(
    source: str,
    name: str | None,
    date: dt.date,
    country: str = "US",
    *,
    large_feed: bool = False,
) -> tuple[dict[str, Any], ValidationReport]:
    """Score an arbitrary feed and return both the artifact and the raw report.

    For live, exploratory use: point it at a public feed or a local corrected
    copy and get the same grade, category scores, and plain-language fixes a
    tracked agency gets. Nothing is written to the public artifacts or index;
    scratch bytes and validator output land in the gitignored data/raw cache.
    Realtime is not sampled because an ad-hoc source carries no RT endpoints.

    ``large_feed`` applies the same opted-in ceilings a registry record gets
    from ``large_feed: true``. Without it a curator cannot preflight the very
    feeds that need the large-feed decision: the standard caps reject them, so
    the answer to "should this be admitted?" was unobtainable from this command.
    """
    country_code = validator_country_code(country)
    candidate = Path(source).expanduser()
    is_local = candidate.is_file()
    parsed = urllib.parse.urlparse(source)
    if not is_local and parsed.scheme not in {"http", "https"}:
        raise FileNotFoundError(f"local GTFS zip not found: {candidate}")
    local_path = candidate.resolve() if is_local else None
    # What every output records the feed as. A local zip is recorded by file
    # name only, the way `try --batch` (#363) and `scorecard retest` (#366)
    # already record one: a scorecard is written to be forwarded to a vendor or
    # attached to a ticket, and an absolute path carries a user name and a
    # folder layout into it while adding no evidence -- the feed's SHA-256 in
    # the same artifact already identifies the bytes, and `fetch.source` already
    # says "local". See #398.
    source_ref = local_path.name if local_path is not None else source
    # What keeps concurrent runs apart, which is a different question: two
    # people's `corrected.zip` are different feeds, so the scratch key stays on
    # the resolved absolute path even though nothing records it.
    scratch_ref = local_path.as_uri() if local_path is not None else source
    label = name or (candidate.stem if is_local else parsed.netloc) or "Ad-hoc feed"
    agency = Agency(
        id="_adhoc",
        name=label,
        static_gtfs_url=source_ref,
        country=country_code,
        large_feed=large_feed,
    )
    # Keep the public artifact identity stable while isolating scratch files by
    # URL and validator country. Several local/worker invocations can score
    # different feeds at once; a shared `_adhoc/<date>` path lets one download
    # replace another between fetch and validation.
    scratch_key = f"{country_code}\0{scratch_ref}".encode()
    scratch_id = f"_adhoc-{hashlib.sha256(scratch_key).hexdigest()[:16]}"
    scratch_agency = dataclasses.replace(agency, id=scratch_id)
    if local_path is not None:
        local_source = local_path
        scratch_dir = raw_dir() / scratch_id / date.isoformat()
        scratch_dir.mkdir(parents=True, exist_ok=True)
        scratch_path = scratch_dir / "gtfs.zip"
        shutil.copyfile(local_source, scratch_path)
        digest = hashlib.sha256()
        with scratch_path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        reader = prepare_reader_archive(scratch_path)
        fetched = FetchResult(
            agency_id=scratch_id,
            path=scratch_path,
            url=source_ref,
            fetched_date=date,
            sha256=digest.hexdigest(),
            size_bytes=scratch_path.stat().st_size,
            reused=False,
            source="local",
            final_url=source_ref,
            user_agent="local-file",
            max_attempts=0,
            reader_path=reader.path if reader.normalized else None,
            reader_archive_normalized=reader.normalized,
        )
    else:
        fetched = fetch_static(scratch_agency, date, force=True)
    reader_path = fetched.reader_view_path
    report_dir = raw_dir() / scratch_id / date.isoformat() / "validator"
    report = parse_report(run_validator(fetched.path, report_dir, country_code=country_code))
    cats = [correctness(report), *score_feed_content(str(reader_path), today=date)]
    scorecard = build_scorecard(cats)
    generated_at = dt.datetime.combine(fetched.fetched_date, dt.time(), dt.UTC)
    artifact = build_artifact(agency, fetched, scorecard, generated_at=generated_at)
    from .modes import mode_profile_from_zip

    artifact["mode_profile"] = mode_profile_from_zip(str(reader_path))
    from .ferry_profile import ferry_profile_from_zip

    ferry_profile = ferry_profile_from_zip(str(reader_path))
    if ferry_profile is not None:
        artifact["ferry_profile"] = ferry_profile
    from .mode_language import adapt_artifact_language

    # The report goes back with the artifact because it is the only place the
    # per-notice file and row samples exist: `build_artifact` aggregates each
    # notice code to a count and drops the samples. SARIF needs them, and
    # re-reading report.json off disk would depend on a scratch path that is an
    # implementation detail of this function.
    return adapt_artifact_language(artifact), report


_SUMMARY_LABELS = {
    "correctness": "Correctness",
    "freshness": "Freshness",
    "completeness": "Rider experience",
    "realtime": "Realtime",
}


def _print_scorecard_summary(artifact: dict[str, Any]) -> None:
    """A clean terminal scorecard: grade, category bars, and the top fixes."""
    overall = artifact["overall"]
    print(f"\n  {artifact['agency']['name']}")
    print(f"  {artifact['feed']['static_url']}")
    print(f"\n  Overall grade: {overall['grade']}  ({overall['score']}/100)\n")
    for key, label in _SUMMARY_LABELS.items():
        cat = artifact["categories"].get(key, {})
        if cat.get("status") == "measured":
            score = float(cat["score"])
            filled = round(score / 10)
            bar = "█" * filled + "░" * (10 - filled)
            print(f"  {label:16} {score:5.1f}  {bar}")
        else:
            print(f"  {label:16}    --  not yet measured")
    fixes = artifact.get("top_fixes", [])
    if fixes:
        print("\n  Top things to fix:")
        for i, fix in enumerate(fixes, 1):
            print(f"    {i}. {fix['fix']}  ({fix['effort']})")
    else:
        print("\n  Nothing urgent. This feed passed every check we translate into fixes.")
    print()


def _write_sarif(path_text: str, payload: dict[str, Any]) -> None:
    out = Path(path_text)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")


def _finding_copy(artifact: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Each finding code's plain-language wording, for the SARIF rule metadata."""
    copy: dict[str, dict[str, str]] = {}
    for category in artifact.get("categories", {}).values():
        if not isinstance(category, dict):
            continue
        for finding in category.get("findings", []) or []:
            code = str(finding.get("code") or "")
            if code and code not in copy:
                copy[code] = {
                    "what": str(finding.get("what") or ""),
                    "why": str(finding.get("why") or ""),
                }
    return copy


def _standalone_scorecard_html(artifact: dict[str, Any]) -> str:
    """One scorecard page that renders when opened straight from disk (file://)."""
    import re

    from .instance import BASE_URL
    from .render_site import _render_agency

    # Rewrite root-absolute asset and nav links to the live domain so the
    # page renders correctly opened straight from disk (file://).
    return re.sub(r'(href|src)="/', rf'\1="{BASE_URL}/', _render_agency(artifact, []))


# Single-feed `try` options. A batch row carries its own name, country and
# large-feed flag, and the output files are per row, so a batch refuses these
# rather than silently ignoring them.
_SINGLE_FEED_ONLY = (
    ("--name", "name"),
    ("--html", "html"),
    ("--comment", "comment"),
    ("--json-out", "json_out"),
    ("--page-url", "page_url"),
    ("--min-grade", "min_grade"),
    ("--sarif", "sarif"),
    ("--sarif-base", "sarif_base"),
    ("--large-feed", "large_feed"),
    # `--history` is recorded by the single-feed path only; a batch would take
    # the flag and write nothing.
    ("--history", "history"),
)


def _cmd_try_batch(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """`scorecard try --batch CSV --out DIR`: a private cohort rollup (#363).

    The CSV and the output folder are checked before anything is fetched. A
    feed that cannot be scored is listed with its reason and never graded; the
    run still exits 0 so the rest of the rollup is usable, unless ``--strict``.
    """
    from .batch import (
        BatchInputError,
        build_cohort_rollup,
        prepare_output_dir,
        read_batch_csv,
        score_batch,
        write_batch_outputs,
    )

    if getattr(args, "url", None):
        parser.error("give either one feed or --batch CSV, not both")
    if not getattr(args, "out", None):
        parser.error("--batch needs --out DIR")
    refused = [flag for flag, attr in _SINGLE_FEED_ONLY if getattr(args, attr, None)]
    if getattr(args, "min_days_to_expiry", None) is not None:
        refused.append("--min-days-to-expiry")
    if getattr(args, "country", "US") != "US":
        refused.append("--country")
    if refused:
        parser.error(
            f"{', '.join(refused)} apply to one feed; with --batch each CSV row carries "
            "its own values"
        )
    csv_path = Path(args.batch)
    out_dir = Path(args.out)
    try:
        rows = read_batch_csv(csv_path)
        prepare_output_dir(out_dir)
    except BatchInputError as exc:
        log.error("refusing %s before fetching anything: %s", csv_path.name, exc)
        return 2
    results = score_batch(
        rows, date=args.date, score=run_adhoc_detailed, workers=args.batch_workers
    )
    rollup = build_cohort_rollup(results, as_of=args.date, cohort_name=csv_path.stem)
    write_batch_outputs(out_dir, results, rollup, render_html=_standalone_scorecard_html)
    for member in rollup["members"]:
        if member["status"] == "scored":
            print(f"  scored      {member['name']} -> {member['scorecard_html']}")
        else:
            print(f"  not scored  {member['name']}: {member['reason']}")
    print(
        f"\n  {rollup['feeds_scored']} of {rollup['feeds_listed']} feeds scored; "
        f"rollup written to {out_dir / 'rollup.html'}\n"
    )
    if getattr(args, "strict", False) and rollup["feeds_not_scored"]:
        return 1
    return 0


def _cmd_try(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if getattr(args, "batch", None):
        return _cmd_try_batch(args, parser)
    if not getattr(args, "url", None):
        parser.error("try needs a feed URL or local zip, or --batch CSV")
    if getattr(args, "out", None) or getattr(args, "strict", False):
        parser.error("--out and --strict apply only with --batch")
    try:
        artifact, report = run_adhoc_detailed(
            args.url,
            args.name,
            args.date,
            country=getattr(args, "country", "US"),
            large_feed=getattr(args, "large_feed", False),
        )
    except Exception as exc:
        log.error("could not score %s: %s", args.url, exc)
        if getattr(args, "sarif", None):
            # Not an empty successful run. A zero-result SARIF renders exactly
            # like a clean feed, so a feed nobody could read gets an explicit
            # unsuccessful invocation with the reason attached.
            from .sarif import unreadable_feed_sarif

            _write_sarif(args.sarif, unreadable_feed_sarif(f"{args.url}: {exc}"))
        return 1
    _print_scorecard_summary(artifact)
    stopped = _try_side_outputs(artifact, report, args)
    if stopped is not None:
        return stopped

    # CI gating: a feed-deployment repo can run `scorecard try <url> --min-grade B
    # --min-days-to-expiry 30` and fail the build before publishing a bad feed.
    return _try_gate(artifact, args)


def _try_side_outputs(
    artifact: dict[str, Any], report: ValidationReport, args: argparse.Namespace
) -> int | None:
    """Write the optional files a single-feed `try` was asked for, in order.

    Returns an exit code when one of them stops the run, and ``None`` when
    every requested file was written and the run should go on to its gate.
    Only the workspace history stops it: it refuses rather than mix two feeds
    into one folder, and the refusal must not be followed by a SARIF file or a
    threshold verdict that reads like a complete run.

    Split out of ``_cmd_try`` so that function stays under the complexity
    floor -- see docs/lint-complexity-ratchet.md. `--batch` (#363) and
    `--history` (#362) each added a branch there in the same week; neither
    crossed the floor alone and together they did.
    """
    if args.html:
        page = _standalone_scorecard_html(artifact)
        out = Path(args.html)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(page)
        print(f"  Standalone scorecard written to {out}\n")

    if getattr(args, "comment", None):
        from .onboard import render_comment

        out = Path(args.comment)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_comment(artifact, page_url=getattr(args, "page_url", None)))
        print(f"  Comment markdown written to {out}\n")

    if getattr(args, "json_out", None):
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
        print(f"  Scorecard JSON written to {out}\n")

    if getattr(args, "history", None):
        from .workspace import WorkspaceError, append_run, describe_source

        try:
            ledger, step = append_run(
                Path(args.history), artifact, source=describe_source(args.url)
            )
        except WorkspaceError as exc:
            log.error("not recording this run in the history: %s", exc)
            return 2
        print(f"  History appended to {ledger}. {step.sentence}\n")

    if getattr(args, "sarif", None):
        from .sarif import build_sarif

        _write_sarif(
            args.sarif,
            build_sarif(
                report,
                findings=_finding_copy(artifact),
                base=getattr(args, "sarif_base", "") or "",
            ),
        )
        print(f"  SARIF written to {args.sarif}\n")

    return None


def _try_gate(artifact: dict[str, Any], args: argparse.Namespace) -> int:
    """Return a non-zero exit code when the scored feed fails a requested
    threshold, so `scorecard try` can gate CI. No thresholds means exit 0.

    Every artifact that reaches here was read: an archive with no stops and no
    trips is refused by ``score_feed_content`` before a scorecard exists, and
    `_cmd_try` reports that the same way it reports a response body that is not
    a zip -- "could not score <url>: ...", exit 1. The reported bug was this
    function returning 0 with `passed=true` for such an archive; the fix is that
    no such artifact is built, not a threshold-free failure invented here.
    """
    failures: list[str] = []
    if args.min_grade:
        grade = str(artifact["overall"]["grade"])
        if GRADE_RANK.get(grade, 0) < GRADE_RANK[args.min_grade]:
            failures.append(f"grade {grade} is below the required {args.min_grade}")
    if args.min_days_to_expiry is not None:
        days = (
            artifact.get("categories", {})
            .get("freshness", {})
            .get("details", {})
            .get("days_until_expiry")
        )
        if days is None or days < args.min_days_to_expiry:
            shown = "no expiry date" if days is None else f"{days} days"
            failures.append(f"feed expires too soon ({shown} < {args.min_days_to_expiry})")
    for f in failures:
        log.error("gate failed: %s", f)
    return 1 if failures else 0


#: Exit codes for ``scorecard diff``. Kept distinct on purpose: "the feed got
#: worse" and "I cannot tell you whether the feed got worse" are different
#: answers, and a CI gate that collapses them fails closed on the wrong thing.
DIFF_EXIT_OK = 0
DIFF_EXIT_REGRESSED = 1
DIFF_EXIT_NOT_COMPARABLE = 2
#: An operand could not be read at all. Distinct from NOT_COMPARABLE on purpose:
#: "these two artifacts are different measurements" is a verdict about two
#: artifacts, and "I never got one of them" is not a verdict at all. Reporting a
#: fetch failure as a contract boundary would attribute a broken configuration to
#: the feed's methodology, which is the wrong thing to tell a maintainer and the
#: wrong thing for a CI gate to act on.
DIFF_EXIT_UNREADABLE = 3


class ArtifactReferenceError(ValueError):
    """A diff operand could not be resolved to a scorecard artifact."""


def _load_artifact_reference(reference: str) -> dict[str, Any]:
    """Resolve one ``scorecard diff`` operand to a parsed artifact.

    Three forms, in the order they are tried:

    * an ``http(s)`` URL, fetched through the same SSRF and size guards every
      other network read in this project uses;
    * an existing local path;
    * ``agency@YYYY-MM-DD`` or ``agency@latest``, resolved against the local
      artifacts directory.

    An unreadable operand raises. It is never resolved to an empty artifact:
    scoring an absence as a comparable zero is exactly the failure the
    comparability check below exists to prevent, and it must not be reintroduced
    one directory lookup earlier.
    """
    if reference.startswith(("http://", "https://")):
        from .net import safe_get

        body = safe_get(reference, timeout=(10, 60))
        try:
            payload = json.loads(body)
        except json.JSONDecodeError as exc:
            raise ArtifactReferenceError(
                f"{reference} did not return JSON: {exc}. An HTTP 200 carrying an error "
                f"page is not an artifact."
            ) from exc
    else:
        path = Path(reference)
        if not path.exists() and "@" in reference:
            from .config import artifacts_dir

            agency_id, _, when = reference.rpartition("@")
            name = "latest.json" if when == "latest" else f"{when}.json"
            path = artifacts_dir() / agency_id / name
        if not path.exists():
            raise ArtifactReferenceError(
                f"no artifact at {reference!r}: expected a file path, an http(s) URL, or "
                f"agency@YYYY-MM-DD / agency@latest resolvable under the artifacts directory"
            )
        try:
            payload = json.loads(path.read_text())
        except json.JSONDecodeError as exc:
            raise ArtifactReferenceError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or "categories" not in payload:
        raise ArtifactReferenceError(
            f"{reference} is not a scorecard artifact: it carries no 'categories' object, "
            f"so there is nothing to compare"
        )
    return payload


def _cmd_diff(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Compare two scorecard artifacts, refusing across a contract boundary."""
    from .feeddiff import compare_contract, diff_json, render_diff_markdown, render_diff_text

    try:
        prev = _load_artifact_reference(args.old)
        curr = _load_artifact_reference(args.new)
    except (ArtifactReferenceError, UnsafeURLError, OSError) as exc:
        log.error("could not read an artifact to diff: %s", exc)
        return DIFF_EXIT_UNREADABLE

    if args.format == "json":
        rendered = json.dumps(diff_json(prev, curr), indent=2, sort_keys=True) + "\n"
    elif args.format == "markdown":
        rendered = render_diff_markdown(prev, curr)
    else:
        rendered = render_diff_text(prev, curr)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(rendered)
    else:
        print(rendered, end="")

    check = compare_contract(prev, curr)
    if not check.comparable:
        return DIFF_EXIT_NOT_COMPARABLE
    from .feeddiff import diff_artifacts

    return DIFF_EXIT_REGRESSED if diff_artifacts(prev, curr).regressed else DIFF_EXIT_OK


def _country_arg(value: str) -> str:
    """Argparse adapter for assigned ISO 3166-1 alpha-2 country codes."""
    try:
        return validator_country_code(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(str(exc)) from exc


def _positive_int(value: str) -> int:
    """Argparse adapter for a count or duration that has to be at least 1."""
    try:
        number = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"not a whole number: {value!r}") from exc
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1, got {number}")
    return number


def _artifact_contract_current(agency_id: str) -> bool:
    """Whether the last artifact was built with today's scoring contract.

    Feed liveness alone is not enough to reuse an artifact. A rubric, artifact
    schema, scoring-profile, or validator release can change the published
    result while the GTFS bytes stay identical. Returning ``False`` makes the
    normal run rebuild the artifact; the content-addressed validator cache
    still avoids rerunning Java when its own version and feed hash match.
    """
    from . import RUBRIC_VERSION, SCHEMA_VERSION, SCORING_PROFILE_ID
    from .config import artifacts_dir
    from .conformance import CONFORMANCE_VERSION
    from .validate import VALIDATOR_VERSION

    path = artifacts_dir() / agency_id / "latest.json"
    try:
        artifact = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return False
    if not isinstance(artifact, dict):
        return False

    profile = artifact.get("scoring_profile") or {}
    if not isinstance(profile, dict):
        return False
    conformance = artifact.get("conformance") or {}
    if not isinstance(conformance, dict):
        return False
    return bool(
        str(artifact.get("schema_version") or "") == SCHEMA_VERSION
        and str(artifact.get("rubric_version") or "") == RUBRIC_VERSION
        and str(artifact.get("validator_version") or "") == VALIDATOR_VERSION
        and str(profile.get("id") or "") == SCORING_PROFILE_ID
        and str(profile.get("rubric_version") or "") == RUBRIC_VERSION
        and conformance.get("version") == CONFORMANCE_VERSION
    )


def _latest_artifact_scored_from_mirror(agency_id: str) -> bool:
    """Whether the published grade was scored from a Mobility Database mirror copy."""
    from .config import artifacts_dir
    from .feed_provenance import artifact_fetch_source

    try:
        artifact = json.loads((artifacts_dir() / agency_id / "latest.json").read_text())
    except (OSError, json.JSONDecodeError):
        return False
    return artifact_fetch_source(artifact) == "mirror"


def _liveness_unchanged(agency_id: str) -> bool:
    """Perform a cheap conditional GET and return True when the feed is unchanged.

    A stale or missing artifact contract returns False before the network check
    so a methodology release rebuilds unchanged feeds. Otherwise, update and
    persist the liveness record in data/liveness.json so checked_at stays
    current even on a skip. Returns False when there is no prior record (first
    run always scores) or when the feed is unreachable (let the normal score
    attempt surface the failure and increment the consecutive-failure counter
    for the alert digest).
    """
    from .config import repo_root
    from .liveness import UNCHANGED, check_feed, load_state, save_state

    if not _artifact_contract_current(agency_id):
        log.info("Re-scoring %s: published artifact contract is stale or missing", agency_id)
        return False

    agency = AGENCIES[agency_id]
    if agency.fetch_auth is not None:
        # The conditional GET carries no credential (#371), so a gated URL
        # would answer 401 and count as a liveness failure against a feed that
        # is fine. Score it; the credentialed fetch is the real check.
        log.info("Re-scoring %s: credentialed feeds skip the keyless liveness check", agency_id)
        return False
    if _latest_artifact_scored_from_mirror(agency_id):
        # "Unchanged" describes the origin's bytes, and this grade did not come
        # from them. Skipping would keep a mirror copy published for as long as
        # the agency's own file sits still.
        log.info("Re-scoring %s: published grade came from a mirror copy", agency_id)
        return False
    state_path = repo_root() / "data" / "liveness.json"
    state = load_state(state_path)
    prev = state.get(agency_id)
    from .robots_policy import shared_checker

    if not shared_checker().check(agency.static_gtfs_url).allowed:
        # ADR 0070: no conditional GET either. Score it, so the fetch records
        # the refusal as "not fetched" with its reason.
        log.info("Re-scoring %s: robots.txt refuses the feed URL", agency_id)
        return False
    record, classification = check_feed(agency.static_gtfs_url, prev)
    state[agency_id] = record
    save_state(state_path, state)
    return classification == UNCHANGED


def _log_run_failure(agency_id: str, exc: Exception, *, single: bool) -> None:
    """Report one agency's failure at the right level of detail for who is reading.

    A batch run over the whole registry must not stop for one bad feed, and whoever
    is debugging 900 of them wants the stack. A SINGLE-agency run is a different
    audience entirely: it is the check-your-work step in `docs/add-your-agency.md`,
    which promises "a bad URL or typo'd field fails immediately with a plain
    message". A twenty-frame traceback through the retry and mirror-fallback layers
    is not that message — it reads as "the tool is broken" rather than "your URL
    404s". `SCORECARD_TRACEBACK=1` brings the stack back for either audience.
    """
    if single and not os.environ.get("SCORECARD_TRACEBACK"):
        log.error("%s: %s", agency_id, exc)
    else:
        log.exception("%s: pipeline run failed", agency_id)


def _unreachable_reason(exc: Exception) -> str | None:
    """The fixed reason for an unreachable outcome that is ours, not the feed's.

    A missing credential is our configuration (#371) and a robots.txt refusal
    is our policy (ADR 0070). Naming them lets /status/ and the operator tell
    either apart from a publisher outage. Anything else is None.
    """
    from .feed_auth import CredentialNotConfiguredError
    from .robots_policy import RobotsRefusedError

    if isinstance(exc, CredentialNotConfiguredError):
        return CredentialNotConfiguredError.reason
    if isinstance(exc, RobotsRefusedError):
        return exc.reason
    return None


def _cmd_run(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if not args.all and not args.agency:
        parser.error("pass --agency <id> or --all")
    # Retired aliases remain addressable one at a time for reproduction, but a
    # batch run is a refresh of the current public catalog and must not score an
    # old endpoint alongside its live successor.
    targets = (
        sorted(agency_id for agency_id, agency in AGENCIES.items() if agency.is_canonical_feed)
        if args.all
        else [args.agency]
    )
    failures = 0
    skipped = 0
    outcome_out = getattr(args, "outcome_out", None)
    for agency_id in targets:
        started = time.monotonic()
        if (
            getattr(args, "skip_unchanged", False)
            and not args.force_fetch
            and _liveness_unchanged(agency_id)
        ):
            log.info("Skipping %s: feed unchanged since last check", agency_id)
            skipped += 1
            if outcome_out:
                from .run_summary import AgencyOutcome, append_outcome

                append_outcome(
                    outcome_out,
                    AgencyOutcome(
                        agency_id=agency_id,
                        outcome="reused",
                        wall_seconds=time.monotonic() - started,
                    ),
                )
            continue
        try:
            # A no-op unless the intraday rescore set SCORECARD_HEAVY_LOCK, in
            # which case sibling runs take turns at validating and scoring.
            # The download and the realtime sampling window give the turn
            # back while they wait (worklock.py).
            with heavy_section():
                result = run_agency(
                    agency_id,
                    args.date,
                    force_fetch=args.force_fetch,
                    rt_samples=args.rt_samples,
                    rt_interval=args.rt_interval,
                    skip_rt=args.skip_rt,
                )
            print(result.path)
            if outcome_out:
                from .run_summary import AgencyOutcome, append_outcome

                append_outcome(
                    outcome_out,
                    AgencyOutcome(
                        agency_id=agency_id,
                        outcome="scored",
                        mirrored=result.mirrored,
                        cache_hit=result.cache_hit,
                        wall_seconds=time.monotonic() - started,
                    ),
                )
        except Exception as exc:
            failures += 1
            _log_run_failure(agency_id, exc, single=len(targets) == 1)
            if outcome_out:
                from .run_summary import AgencyOutcome, append_outcome

                reason = _unreachable_reason(exc)
                append_outcome(
                    outcome_out,
                    AgencyOutcome(
                        agency_id=agency_id,
                        outcome="unreachable",
                        wall_seconds=time.monotonic() - started,
                        reason=reason,
                    ),
                )
    if failures:
        return 1
    # Single-agency skip: use exit code 2 so the CI shell loop can distinguish
    # "skipped (nothing to stage)" from "scored (stage the fresh artifact)".
    if skipped and len(targets) == 1:
        return 2
    return 0


def _cmd_evidence_packet(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Build a deterministic, single-agency vendor remediation packet."""
    from .evidence_packet import build_evidence_packet, render_evidence_packet_markdown

    artifact_path = Path(args.artifact)
    try:
        artifact = json.loads(artifact_path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(f"could not read scorecard artifact: {exc}")
    # Rider-trips and need are joined here, when the packet is built, from the
    # same snapshots the agency page reads (issue #367). The quarantine needs the
    # registry, which _dispatch has loaded.
    from .consequence import join_feed_context
    from .consequence_sources import load_render_sources
    from .ridership import duplicate_ntd_reporter_ids

    sources = load_render_sources(
        repo_root(),
        frozenset(duplicate_ntd_reporter_ids(a for a in AGENCIES.values() if a.is_canonical_feed)),
    )
    agency_id = str((artifact.get("agency") or {}).get("id") or "")
    feed_context = join_feed_context(
        artifact, sources, us_state=_published_states().get(agency_id, "")
    )
    packet = build_evidence_packet(
        artifact, scorecard_url=args.scorecard_url, feed_context=feed_context
    )
    output = (
        render_evidence_packet_markdown(packet)
        if args.format == "markdown"
        else json.dumps(packet, indent=2, sort_keys=True) + "\n"
    )
    if args.out:
        Path(args.out).write_text(output)
        log.info("Wrote vendor evidence packet to %s", args.out)
    else:
        print(output, end="")
    return 0


#: `retest` options that only mean something when it scores FEED itself.
_RETEST_FEED_ONLY = (("--name", "name"), ("--date", "date"), ("--large-feed", "large_feed"))


def _cmd_retest(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Check a new export against an evidence packet (#366).

    The export is either scored here (FEED) or was already scored by
    `scorecard try --json-out` (``--artifact``), which is how the Action's
    `evidence-packet` input avoids running the validator twice. The packet is
    read and validated first either way, so a refused packet costs no download,
    no validator run and no artifact read. Exit 0 when every packet finding is
    cleared, 1 when any is still present, and 2 for anything this command could
    not judge: a refused packet, a feed that could not be scored, an artifact
    that could not be read, or a finding that is not comparable.
    """
    from .retest import PacketError, validate_packet

    if bool(args.feed) == bool(args.artifact):
        parser.error("give exactly one of FEED to score or --artifact for an export already scored")
    if args.artifact:
        # Refused rather than ignored: the artifact was scored already, so a
        # name, date or large-feed ceiling given here would change nothing
        # while reading as though it had.
        ignored = [flag for flag, attr in _RETEST_FEED_ONLY if getattr(args, attr)]
        if ignored:
            parser.error(f"{', '.join(ignored)} apply only when retest scores FEED itself")
    packet_path = Path(args.packet)
    try:
        packet = validate_packet(json.loads(packet_path.read_text()))
    except (OSError, json.JSONDecodeError, PacketError) as exc:
        log.error(
            "refusing %s before %s: %s",
            packet_path,
            "reading the scored artifact" if args.artifact else "fetching anything",
            exc,
        )
        return 2
    scored = _retest_scored(args, packet)
    if scored is None:
        return 2
    return _write_retest(args, packet, *scored)


def _retest_scored(
    args: argparse.Namespace, packet: dict[str, Any]
) -> tuple[dict[str, Any], str] | None:
    """The retest's artifact and how the record names its feed, or ``None`` after
    logging why there is none. A feed nobody could read is a retest nobody could
    judge, not a finding that is still present, so the caller exits 2 for it."""
    from .retest import ArtifactError, artifact_source, describe_source, read_scored_artifact

    if args.artifact:
        path = Path(args.artifact)
        try:
            artifact = read_scored_artifact(path, country=args.country)
        except ArtifactError as exc:
            log.error("cannot retest: %s", exc)
            return None
        return artifact, artifact_source(artifact, path)
    try:
        artifact, _report = run_adhoc_detailed(
            args.feed,
            args.name or str(packet["agency"].get("name") or "") or None,
            args.date or utc_today(),
            country=args.country,
            large_feed=args.large_feed,
        )
    except Exception as exc:
        # The same breadth `scorecard try` catches.
        log.error("could not score %s: %s", args.feed, exc)
        return None
    return artifact, describe_source(args.feed)


def _write_retest(
    args: argparse.Namespace, packet: dict[str, Any], artifact: dict[str, Any], source: str
) -> int:
    """Build the retest record, write and print it, and return its exit code."""
    from .retest import build_retest_record, render_retest_markdown, retest_exit_code

    record = build_retest_record(packet, artifact, retest_source=source, country=args.country)
    markdown = render_retest_markdown(record)
    if args.json_out:
        out = Path(args.json_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    if args.markdown_out:
        out = Path(args.markdown_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(markdown)
    print(markdown, end="")
    return retest_exit_code(record)


def _cmd_fix_outcomes(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Measure finding resolution and recurrence from dated artifacts on disk."""
    from .config import artifacts_dir
    from .outcomes import build_fix_outcomes, render_fix_outcomes_markdown
    from .publish import RESERVED_ARTIFACT_DIRS

    histories: dict[str, list[dict[str, Any]]] = {}
    root = artifacts_dir()
    if root.exists():
        # Deliberately retain retired aliases here: this command reconstructs
        # historical finding-resolution evidence rather than a current corpus.
        for agency_dir in sorted(path for path in root.iterdir() if path.is_dir()):
            if agency_dir.name in RESERVED_ARTIFACT_DIRS:
                continue
            artifacts: list[dict[str, Any]] = []
            for dated in sorted(agency_dir.glob("[0-9]" * 4 + "-[0-9][0-9]-[0-9][0-9].json")):
                try:
                    artifact = json.loads(dated.read_text())
                    artifact_date = str(artifact["snapshot_date"])
                    parsed_date = dt.date.fromisoformat(artifact_date)
                except (KeyError, OSError, TypeError, ValueError, json.JSONDecodeError):
                    continue
                if parsed_date.isoformat() != artifact_date or artifact_date != dated.stem:
                    continue
                artifacts.append(artifact)
            if artifacts:
                histories[agency_dir.name] = artifacts
    report = build_fix_outcomes(histories)
    output = (
        render_fix_outcomes_markdown(report, min_episodes=args.min_episodes)
        if args.format == "markdown"
        else json.dumps(report, indent=2, sort_keys=True) + "\n"
    )
    if args.out:
        Path(args.out).write_text(output)
        log.info("Wrote finding outcome report to %s", args.out)
    else:
        print(output, end="")
    return 0


def _cmd_prune(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Report (and optionally delete) artifact directories whose agency left the
    registry. Removing an agency from the registry never cleaned up its
    published pages and dated artifacts, so a bookmarked scorecard for a
    retired agency stayed live indefinitely and orphans accumulated with churn
    (review finding). Report-only by default: deletion is a curator decision
    (docs/listing-policy.md), not an automatic one."""
    from .config import artifacts_dir
    from .publish import RESERVED_ARTIFACT_DIRS

    art = artifacts_dir()
    if not art.exists():
        print("no artifacts directory; nothing to prune")
        return 0
    registered = set(AGENCIES)
    orphans = sorted(
        d.name
        for d in art.iterdir()
        if d.is_dir()
        and d.name not in registered
        and d.name not in RESERVED_ARTIFACT_DIRS
        and not d.name.startswith(".")
    )
    if not orphans:
        print("no orphaned artifact directories; every directory has a registry entry")
        return 0
    for name in orphans:
        print(f"orphan\t{name}")
    print(f"{len(orphans)} artifact directories have no registry entry.")
    if args.delete:
        import shutil

        for name in orphans:
            shutil.rmtree(art / name)
        print(f"deleted {len(orphans)} orphaned directories.")
    else:
        print("Report only. Re-run with --delete after checking docs/listing-policy.md.")
    return 0


def _cmd_vendors(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .vendors import render_vendor_report, vendor_breakdown

    agency_ids: list[str] | None = None
    if args.rollup:
        from .rollups import _available_agency_ids, load_rollups

        rollup = next((r for r in load_rollups() if r.id == args.rollup), None)
        if rollup is None:
            parser.error(f"no rollup with id {args.rollup!r}")
        agency_ids = list(rollup.member_ids) or _available_agency_ids()

    if args.quality:
        from .vendors import render_vendor_quality, vendor_quality

        report = render_vendor_quality(vendor_quality(_latest_records(agency_ids)))
        if args.out:
            Path(args.out).write_text(report)
            log.info("Wrote vendor quality report to %s", args.out)
        else:
            print(report, end="")
        return 0

    report = render_vendor_report(vendor_breakdown(agency_ids))
    if args.out:
        Path(args.out).write_text(report)
        log.info("Wrote vendor report to %s", args.out)
    else:
        print(report, end="")
    return 0


def _latest_records(agency_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """Flat per-agency records (id, name, feed_url, grade, score, stops, state)
    from each latest.json, for the portfolio/quality/dataset commands."""
    import json as _json

    from .config import artifacts_dir
    from .publish import registered_agency_dirs
    from .url_redaction import redact_artifact

    root = artifacts_dir()
    if not root.exists():
        return []
    wanted = set(agency_ids) if agency_ids is not None else None
    records: list[dict[str, Any]] = []
    for agency_dir in registered_agency_dirs(root):
        if wanted is not None and agency_dir.name not in wanted:
            continue
        latest = agency_dir / "latest.json"
        if not latest.exists():
            continue
        try:
            art = _json.loads(latest.read_text())
        except (OSError, ValueError):
            continue
        # These records feed public exports (the dataset and portfolio
        # commands); an older artifact's URLs pass the one redaction rule.
        redact_artifact(art)
        comp = art.get("categories", {}).get("completeness", {}).get("details", {})
        records.append(
            {
                "id": agency_dir.name,
                "name": art.get("agency", {}).get("name", agency_dir.name),
                "state": art.get("agency", {}).get("state", ""),
                "feed_url": art.get("feed", {}).get("static_url"),
                "grade": art.get("overall", {}).get("grade"),
                "score": art.get("overall", {}).get("score"),
                "stops": comp.get("stops"),
                "artifact": art,
            }
        )
    return records


def _cmd_dataset(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    import json as _json

    from .config import artifacts_dir
    from .dataset import build_quality_dataset, national_summary, to_csv

    index_path = artifacts_dir() / "index.json"
    index = _json.loads(index_path.read_text()) if index_path.exists() else {"agencies": {}}
    dataset = build_quality_dataset(
        index,
        agencies=AGENCIES.values() if AGENCIES else None,
    )
    if args.out:
        out = Path(args.out)
        out.write_text(_json.dumps(dataset, indent=2, sort_keys=True) + "\n")
        out.with_suffix(".csv").write_text(to_csv(dataset))
        log.info("Wrote %d rows to %s and %s", len(dataset["rows"]), out, out.with_suffix(".csv"))
    else:
        print(to_csv(dataset), end="")
    summary = national_summary(dataset)
    log.info(
        "Covered dataset: %d agencies, average %s, %s%% current.",
        summary["agency_count"],
        summary["average_score"],
        summary["pct_current"],
    )
    return 0


def _cmd_sensitivity(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Publish the rubric weight-sensitivity study (FIX-07): rescore the latest
    national snapshot under one-at-a-time ±factor weight perturbations and report
    how many letter grades change. Written under data/artifacts so it is served
    and committed like the other national artifacts."""
    import json as _json

    from . import DATA_ATTRIBUTION, DATA_LICENSE, RUBRIC_VERSION, SCHEMA_VERSION
    from .comparisons import build_comparison_cohort
    from .config import artifacts_dir
    from .dataset import build_quality_dataset
    from .sensitivity import latest_category_scores, weight_sensitivity

    index_path = artifacts_dir() / "index.json"
    index = _json.loads(index_path.read_text()) if index_path.exists() else {"agencies": {}}
    # Sensitivity is itself a cross-feed claim. Apply the same current producer,
    # category, and identity contract as every other public aggregate before
    # perturbing the weights; stale rubric rows must not dilute or inflate churn.
    rows = build_quality_dataset(index)["rows"]
    comparable, comparison = build_comparison_cohort(
        rows,
        agencies=AGENCIES.values() if AGENCIES else None,
    )
    out = Path(args.out) if args.out else artifacts_dir() / "sensitivity.json"
    comparable_ids = {str(row["id"]) for row in comparable}
    filtered_index = {
        "agencies": {
            agency_id: entry
            for agency_id, entry in (index.get("agencies") or {}).items()
            if agency_id in comparable_ids
        }
    }
    study = weight_sensitivity(latest_category_scores(filtered_index), factor=args.factor)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "rubric_version": RUBRIC_VERSION,
        "license": DATA_LICENSE,
        "attribution": DATA_ATTRIBUTION,
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "comparison": comparison,
        **study,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_json.dumps(payload, indent=2, sort_keys=True) + "\n")
    if comparable:
        log.info(
            "Weight sensitivity over %d comparison-eligible feed records: at most %s%% "
            "of letters change under ±%d%% single-weight perturbations (%s)",
            study["agency_count"],
            study["max_grade_change_pct"],
            round(args.factor * 100),
            out,
        )
    else:
        log.warning(
            "Weight sensitivity is unavailable until current-contract rows exist; wrote a "
            "guarded zero-cohort artifact to %s.",
            out,
        )
    return 0


def _published_states() -> dict[str, str]:
    """Agency id to state from the last published catalog.json, since artifacts
    do not persist state. Empty when the file is absent."""
    import json as _json

    path = repo_root() / "web" / "catalog.json"
    try:
        catalog = _json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return {
        a["id"]: a["state"] for a in catalog.get("agencies", []) if a.get("id") and a.get("state")
    }


def _cmd_ntd(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .ntd import portfolio_summary, render_portfolio

    records = _latest_records()
    states = _published_states()
    artifacts = []
    for r in records:
        art = r["artifact"]
        # Artifacts don't carry state; backfill from the published catalog so the
        # per-state breakdown works (Unlocated when still unknown).
        agency = art.setdefault("agency", {})
        if not agency.get("state") and states.get(r["id"]):
            agency["state"] = states[r["id"]]
        artifacts.append(art)
    if args.state:
        artifacts = [a for a in artifacts if a.get("agency", {}).get("state", "") == args.state]
    summary = portfolio_summary(artifacts)
    report = render_portfolio(summary)
    if args.out:
        Path(args.out).write_text(report)
        log.info("Wrote NTD portfolio summary to %s", args.out)
    else:
        print(report, end="")
    log.info(
        "%d of %d agencies ready to certify (%s%%).",
        summary.ready,
        summary.total,
        summary.pct_ready,
    )
    return 0


def _cmd_ntd_crosswalk(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .agencies import registry_paths
    from .config import repo_root
    from .ntd_crosswalk import (
        agencies_with_ntd_id,
        apply_to_yaml,
        build_index,
        build_name_index,
        fetch_atlas,
        match_agencies,
        match_agencies_by_name,
    )

    registry_files = registry_paths(repo_root())
    texts = {path: path.read_text() for path in registry_files}
    have: set[str] = set()
    for text in texts.values():
        have |= agencies_with_ntd_id(text)

    log.info("Fetching the Transitland Atlas crosswalk...")
    docs = fetch_atlas()
    index = build_index(docs)
    name_index = build_name_index(docs)
    log.info(
        "Atlas maps %d feed URLs and %d unique names to an NTD ID.", len(index), len(name_index)
    )

    # Pass 1: exact feed-URL match (precise).
    registry = [{"id": a.id, "static_gtfs_url": a.static_gtfs_url} for a in AGENCIES.values()]
    url_props = match_agencies(registry, index, skip_ids=have)

    # Pass 2: unique-name match with a geographic guardrail, for agencies the URL
    # pass did not cover. Agency geometry comes from the published artifacts.
    matched_ids = have | {p.agency_id for p in url_props}
    geo = {r["id"]: (r["artifact"].get("geo") or {}) for r in _latest_records()}
    name_candidates = [
        {
            "id": a.id,
            "name": a.name,
            "lat": geo.get(a.id, {}).get("lat"),
            "lon": geo.get(a.id, {}).get("lon"),
        }
        for a in AGENCIES.values()
    ]
    name_props = match_agencies_by_name(name_candidates, name_index, skip_ids=matched_ids)

    proposals = sorted(url_props + name_props, key=lambda p: p.agency_id)
    log.info(
        "Matched %d of %d agencies (%d by feed URL, %d by name; %d already had an NTD ID).",
        len(proposals),
        len(registry),
        len(url_props),
        len(name_props),
        len(have),
    )
    for p in proposals:
        print(f"{p.agency_id}\t{p.ntd_id}")

    if args.apply:
        inserted = 0
        for registry_path, text in texts.items():
            new_text, inserted_here = apply_to_yaml(text, proposals)
            if inserted_here:
                registry_path.write_text(new_text)
                inserted += inserted_here
        log.info("Wrote %d new ntd_id values into the registry.", inserted)
    else:
        log.info("Dry run; pass --apply to write these into the registry.")
    return 0


def _cmd_ntd_ridership(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .comparisons import build_comparison_cohort, reader_archive_profile
    from .config import repo_root
    from .consequence_sources import ridership_meta
    from .metrics import expiry_status
    from .ridership import (
        duplicate_ntd_reporter_ids,
        fetch_ridership_csv,
        parse_ridership_csv,
        weighted_impact,
    )

    csv_path = Path(args.csv) if args.csv else repo_root() / "data" / "ntd-ridership.csv"
    if args.fetch:
        # Latest complete report year first, then the one before: FTA publishes
        # annual products with a lag, so early in a year the prior one is it.
        year = utc_today().year
        for candidate in (year - 1, year - 2):
            try:
                text = fetch_ridership_csv(candidate)
            except Exception as exc:
                log.warning("NTD ridership fetch for %s failed: %s", candidate, exc)
                continue
            if len(parse_ridership_csv(text)) > 100:
                csv_path.parent.mkdir(parents=True, exist_ok=True)
                csv_path.write_text(text)
                # The stamp pages cite when they join these trips (issue #367).
                # Without it the join refuses to show them, so a hand-committed
                # CSV never reads as a dated snapshot.
                csv_path.with_suffix(".meta.json").write_text(
                    json.dumps(ridership_meta(candidate, utc_today()), indent=2, sort_keys=True)
                    + "\n"
                )
                log.info("Fetched NTD %s ridership to %s.", candidate, csv_path)
                break
        else:
            log.warning("No NTD ridership year could be fetched; keeping any existing file.")
    if not csv_path.exists():
        log.warning(
            "No ridership data at %s. Run with --fetch (or commit the public NTD "
            "ridership CSV there) to weight quality by rider-trips; see "
            "docs/decisions/0021-ridership-weighting.md.",
            csv_path,
        )
        return 0
    ridership = parse_ridership_csv(csv_path.read_text())
    log.info("Loaded annual ridership for %d NTD reporters.", len(ridership))

    latest_records = _latest_records()
    comparison_candidates = []
    for r in latest_records:
        artifact = r["artifact"]
        categories = artifact.get("categories") or {}
        days = (categories.get("freshness", {}).get("details", {})).get("days_until_expiry")
        profile = artifact.get("scoring_profile") or {}
        comparison_candidates.append(
            {
                "id": r["id"],
                "name": r["name"],
                "feed_url": r.get("feed_url"),
                "feed_sha256": (artifact.get("feed") or {}).get("sha256"),
                "date": artifact.get("snapshot_date"),
                "score": r["score"],
                "grade": r["grade"],
                "rubric_version": artifact.get("rubric_version"),
                "scoring_profile_id": profile.get("id"),
                "scoring_profile_rubric_version": profile.get("rubric_version"),
                "validator_version": artifact.get("validator_version"),
                "reader_archive_profile": reader_archive_profile(artifact),
                "days_until_expiry": days,
                **{
                    key: (
                        categories.get(key, {}).get("score")
                        if categories.get(key, {}).get("status") == "measured"
                        else None
                    )
                    for key in ("correctness", "freshness", "completeness", "realtime")
                },
            }
        )
    comparable, _comparison = build_comparison_cohort(
        comparison_candidates, agencies=AGENCIES.values()
    )
    comparable_ids = {str(record["id"]) for record in comparable}

    records = []
    for r in latest_records:
        if r["id"] not in comparable_ids:
            continue
        cfg = AGENCIES.get(r["id"])
        days = (r["artifact"].get("categories", {}).get("freshness", {}).get("details", {})).get(
            "days_until_expiry"
        )
        records.append(
            {
                "id": r["id"],
                "ntd_id": cfg.ntd_id if cfg else "",
                "score": r["score"],
                "grade": r["grade"],
                "expiry_status": expiry_status(days),
            }
        )

    impact = weighted_impact(
        records,
        ridership,
        quarantined_ntd_ids=duplicate_ntd_reporter_ids(
            agency for agency in AGENCIES.values() if agency.is_canonical_feed
        ),
    )
    print(json.dumps(impact, indent=2, sort_keys=True))
    log.info(
        "Weighted %d unique NTD reporter matches across %d eligible feed records: "
        "%s annual trips, %s%% on expired feeds; %d duplicate feed records excluded.",
        impact["matched_ntd_reporters"],
        impact["total_feed_records"],
        f"{impact['total_annual_trips']:,}",
        impact["expired_trips_pct"],
        impact["duplicate_feed_records_excluded"],
    )
    return 0


#: Hygiene kinds that ``--strict`` refuses to merge over. Everything else
#: ``lint_registry`` reports is advisory: a standing backlog about the whole
#: registry, not a verdict on the entry in front of you.
#: ``literal_credential`` (#371) blocks because a merged literal credential is
#: published the moment it lands, and the registry is public.
STRICT_LINT_KINDS = frozenset(
    {"feed_descriptor_name", "duplicate_mdb_id", "duplicate_feed_url", "literal_credential"}
)


def _cmd_lint(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Report registry hygiene, and say plainly whether it blocks a merge.

    docs/add-your-agency.md sends a first-time contributor here and tells them
    "a green result here means a green check there". There was no green result
    to see. The advisory kinds -- non-HTTPS feed URLs and missing Mobility
    Database ids -- stand at well over a thousand rows across the whole
    registry, so adding one correct entry prints a screenful of tab-separated
    lines about other people's agencies and then exits 0 silently. The summary
    that would have explained it went to ``log.info``, which the CLI does not
    show by default, so the only signal was an exit status nobody looks at.

    The report itself is unchanged and still goes to stdout, one row per issue,
    so anything parsing it is unaffected. The verdict goes to stderr, where the
    contributor reads it and a pipeline does not.
    """
    from collections import Counter

    from .lint import lint_registry

    issues = lint_registry(AGENCIES.values())
    if not issues:
        print(
            f"Registry lint: clean. {len(AGENCIES)} agencies, no hygiene issues.", file=sys.stderr
        )
        return 0
    for issue in issues:
        print(f"{issue.kind}\t{issue.agency_id}\t{issue.detail}")
    by_kind = Counter(i.kind for i in issues)
    blocking = sorted(STRICT_LINT_KINDS.intersection(by_kind))
    counted = ", ".join(f"{kind} {count}" for kind, count in sorted(by_kind.items()))
    print(
        f"Registry lint: {len(issues)} issue(s) across {len(AGENCIES)} agencies ({counted}).",
        file=sys.stderr,
    )
    if not args.strict:
        print(
            "Registry lint: advisory only; --strict is what the merge gate runs.",
            file=sys.stderr,
        )
        return 0
    if blocking:
        print(
            "Registry lint FAILED: --strict blocks on " + ", ".join(blocking) + ".",
            file=sys.stderr,
        )
        return 1
    print(
        "Registry lint PASSED --strict. Every issue above is advisory and does not "
        "block a merge; none of them is about a single new entry.",
        file=sys.stderr,
    )
    return 0


def _cmd_license_audit(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Count registry records by the license each note names (issue #372).

    A report, never a gate: it exits 0 whatever it finds. Share-alike is admitted
    with a notice (owner decision, 2026-09-19), so its share-alike count is a
    measurement, not a list of records to remove.
    """
    from .license_audit import license_audit, render_text

    report = license_audit(AGENCIES.values())
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        print(render_text(report), end="")
    return 0


def _cmd_license_lint(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Report records with no structured license block, or an inconsistent one (issue #372).

    Advisory, and it says so in its own output: it does not change which feeds
    are admitted, scored, or published, and it exits 0 whatever it finds. There
    is no ``--strict``; an admission rule waits on the migration, and it would
    not refuse a share-alike license.
    """
    from .license_ledger import NO_LICENSE_BLOCK, STATUSES, ledger_report

    report = ledger_report(AGENCIES.values())
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
        return 0
    by_kind = report["by_kind"]
    lines = [
        f"License ledger lint. {report['notice']}",
        f"Records: {report['records']}. With a structured license block: "
        f"{report['with_block']}. Without: {report['without_block']}.",
        "Blocks by status: "
        + ", ".join(f"{status} {report['by_status'][status]}" for status in STATUSES)
        + ".",
        "Findings by kind:",
        *(f"  {kind:<38} {count:>6}" for kind, count in by_kind.items()),
        f"Records with no finding: {report['clean_records']}.",
    ]
    rows = [f for f in report["findings"] if args.all or f["kind"] != NO_LICENSE_BLOCK]
    if rows:
        lines.append("")
        lines.extend(f"{f['kind']}\t{f['agency_id']}\t{f['detail']}" for f in rows)
    hidden = by_kind[NO_LICENSE_BLOCK] if not args.all else 0
    if hidden:
        lines.append("")
        lines.append(f"{hidden} {NO_LICENSE_BLOCK} rows not listed; pass --all to list them.")
    print("\n".join(lines))
    return 0


def _cmd_license_migrate(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Propose structured license blocks from license notes; a dry run unless --apply (#372).

    Mechanical mappings only: a note that names one vocabulary license gets that
    block as ``unreviewed``, and everything else gets ``unknown`` and
    ``needs_review``. It never writes a review. ``--apply`` edits the registry
    shards after verifying every edit in memory; without it nothing is written.
    """
    from .license_migrate import (
        MigrationError,
        apply_migration,
        migration_report,
        plan_migration,
        render_rows,
        render_summary,
    )

    plan = plan_migration(AGENCIES.values())
    files_changed = 0
    if args.apply:
        try:
            files_changed = apply_migration(plan)
        except MigrationError as exc:
            print(f"License migration FAILED, nothing was written: {exc}", file=sys.stderr)
            return 1
    report = migration_report(plan, applied=args.apply, files_changed=files_changed)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False))
    else:
        print(render_summary(report) + "\n" + render_rows(report), end="")
    return 0


def _cmd_identity(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .identity import build_identity_ledger

    payload = build_identity_ledger(AGENCIES.values())
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        log.info("Wrote feed identity ledger to %s.", path)
    else:
        print(text, end="")
    return 0


def _cmd_cadence(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    import json as _json
    from collections import Counter

    from .cadence import cadence_tier, due_now
    from .config import artifacts_dir
    from .publish import registered_agency_dirs

    root = artifacts_dir()
    tiers: dict[str, str] = {}
    if root.exists():
        for agency_dir in registered_agency_dirs(root):
            latest = agency_dir / "latest.json"
            if not latest.exists():
                continue
            try:
                artifact = _json.loads(latest.read_text())
            except (OSError, ValueError):
                continue
            tiers[agency_dir.name] = cadence_tier(artifact)

    hour = args.at if args.at is not None else dt.datetime.now(dt.UTC).hour
    due = due_now(tiers, hour)
    if args.out:
        Path(args.out).write_text("".join(f"{aid}\n" for aid in due))
        log.info("Wrote %d due feed id(s) to %s.", len(due), args.out)
    else:
        for aid in due:
            print(aid)
    counts = Counter(tiers.values())
    log.info(
        "Cadence at hour %02d: %d of %d feeds due (%d priority, %d standard).",
        hour,
        len(due),
        len(tiers),
        counts.get("priority", 0),
        counts.get("standard", 0),
    )
    return 0


def _cmd_rt_archive(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .rt_archiver import run_session
    from .rt_health import RtHealthRecordCorruptError

    agency = AGENCIES[args.agency]
    if not agency.rt_urls:
        log.error("%s publishes no realtime feed to archive.", agency.id)
        return 1
    try:
        recorded = run_session(
            agency, duration_seconds=args.duration, interval_seconds=args.interval
        )
    except RtHealthRecordCorruptError:
        log.error(
            "%s: rt-health record is corrupt on disk; refusing to append to it. "
            "Fix or remove data/rt-health/%s.json by hand.",
            agency.id,
            agency.id,
        )
        return 1
    log.info("Archived %d realtime observations for %s.", recorded, agency.id)
    return 0


def _cmd_rt_health(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .rt_health import RtHealthRecordCorruptError, append_observation, observe

    # One explicit id remains available for historical reproduction. The batch
    # monitor is a current-corpus job and must not keep polling a retired alias
    # beside its live successor.
    targets = [args.agency] if args.agency else current_agency_ids(sorted(AGENCIES))
    monitored = 0
    corrupt = 0
    for agency_id in targets:
        agency = AGENCIES[agency_id]
        if not agency.rt_urls:
            continue
        monitored += 1
        try:
            window = capture_window(
                agency, utc_today(), samples=args.samples, interval_seconds=args.interval
            )
        except Exception:
            log.exception("%s: realtime sampling failed", agency_id)
            continue
        # The monitor stays a lightweight realtime poll: coverage needs the static
        # feed and is recorded by the daily score, not here.
        obs = observe(window, kinds_total=len(agency.rt_urls), scheduled=None)
        if obs is None:
            # Every sample failed inside our own fetcher, so this run is
            # evidence about us and not about the feed. Recording it would
            # publish our outage as theirs on /realtime/.
            log.warning(
                "%s: no realtime endpoint could be sampled; recording no observation.",
                agency_id,
            )
            continue
        try:
            append_observation(agency_id, obs)
        except RtHealthRecordCorruptError:
            # Refused, not swallowed: appending would otherwise need to treat
            # the corrupt file as an empty history and overwrite it, destroying
            # whatever was recorded before. Logged loudly so a human fixes or
            # removes the file; the rest of the cohort keeps being monitored.
            corrupt += 1
            log.error(
                "%s: rt-health record is corrupt on disk; not appending. "
                "Fix or remove data/rt-health/%s.json by hand.",
                agency_id,
                agency_id,
            )
            continue
        log.info(
            "%s: rt-health %d/%d feeds up, worst lag %ss",
            agency_id,
            obs.kinds_reachable,
            obs.kinds_total,
            obs.worst_lag_seconds,
        )
    log.info(
        "Monitored realtime for %d agencies (%d corrupt record files skipped).", monitored, corrupt
    )
    return 0


def _cmd_feedapi(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .feedapi import feed_id_for, fetch_latest_dataset
    from .validate import VALIDATOR_VERSION

    token = args.token or os.environ.get("MOBILITY_FEED_API_TOKEN", "")
    if not token:
        parser.error("a Feed API token is required (--token or MOBILITY_FEED_API_TOKEN)")
    feed_id = feed_id_for(args.feed_id)
    dataset = fetch_latest_dataset(feed_id, token)
    print(f"Feed:            {dataset.feed_id}")
    print(f"Latest dataset:  {dataset.dataset_id}")
    print(f"Downloaded:      {dataset.downloaded_at or 'unknown'}")
    print(f"Content hash:    {dataset.sha256 or 'not reported'}")
    print(f"Hosted zip:      {dataset.hosted_url or 'not reported'}")
    val = dataset.validation
    if val is None:
        print("Validation:      none reported")
    else:
        print(
            f"Validation:      {val.total_error} errors, {val.total_warning} warnings, "
            f"{val.total_info} info (validator {val.validator_version})"
        )
        match = (
            "matches ours" if val.validator_version == VALIDATOR_VERSION else "differs from ours"
        )
        print(f"Validator:       {match} ({VALIDATOR_VERSION})")
        if val.url_json:
            print(f"Report JSON:     {val.url_json}")
    return 0


def _cmd_otp(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .gtfs import read_tables
    from .otp import assess_routing, fetch_plan, sample_scheduled_stop_pairs
    from .rt import _active_service_ids

    tables = read_tables(
        args.feed, ["calendar.txt", "calendar_dates.txt", "trips.txt", "stop_times.txt"]
    )
    service_date = dt.date.fromisoformat(args.date)
    pairs = sample_scheduled_stop_pairs(
        tables["trips.txt"],
        tables["stop_times.txt"],
        _active_service_ids(tables, service_date),
        count=args.pairs,
    )
    if not pairs:
        # A feed with no service on the sampled date cannot answer a routing
        # question, and no router regression is visible either way. Seasonal and
        # limited-service operators hit this on any ordinary date: the Fort
        # Matanzas ferry sampled clean on 2026-08-10 and had no active trips on
        # 2026-08-11. Record it and leave the run green. A calendar that no
        # longer covers today is already a freshness finding on the agency's
        # scorecard, which is where a rider-facing gap belongs.
        detail = f"No active trips with distinct endpoint stops to sample on {args.date}."
        log.warning("Routing QA is not testable for this feed. %s", detail)
        print(f"::warning title=Routing QA not testable::{detail}", file=sys.stderr)
        return 0
    results = []
    for origin, destination, departure_time in pairs:
        try:
            results.append(
                fetch_plan(
                    args.base,
                    origin,
                    destination,
                    date=args.date,
                    time=departure_time,
                    allow_loopback=args.allow_loopback,
                )
            )
        except Exception as exc:
            log.warning("OTP plan request failed: %s", exc)
            from .otp import PlanResult

            results.append(PlanResult(routable=False, itinerary_count=0, error=str(exc)[:120]))
    qa = assess_routing(results)
    log.info(
        "Routing QA: %d of %d sampled trips routable (%.0f%%).",
        qa.pairs_routable,
        qa.pairs_tested,
        qa.routable_share * 100,
    )
    for failure in qa.failures:
        print(f"unroutable\t{failure}")
    return 0 if qa.all_routable else 1


def _cmd_otp_build_check(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Classify a failed OTP graph build: the feed's problem, or the run's?

    Prints `outcome=` and `detail=` lines a CI step can append to $GITHUB_OUTPUT,
    and exits non-zero only when the build failed for a reason outside the feed,
    so a feed OTP cannot parse is reported instead of taking the workflow down.
    """
    from .otp import classify_graph_build

    log_path = Path(args.log)
    if not log_path.exists():
        log.error("No OTP build log at %s, so this run cannot be classified.", log_path)
        print("outcome=harness-error")
        print("detail=The OTP graph build wrote no log.")
        return 1
    result = classify_graph_build(args.exit_code, log_path.read_text(errors="replace"))
    detail = " ".join(result.detail.split())[:400]
    print(f"outcome={result.status}")
    print(f"detail={detail}")
    if result.built:
        return 0
    if result.feed_unbuildable:
        log.warning("OTP could not build a graph from this feed. %s", detail)
        return 0
    log.error("The OTP graph build failed for a reason outside the feed. %s", detail)
    return 1


def _current_canonical_index(index: dict[str, Any]) -> dict[str, Any]:
    """Return an index view bounded to active canonical registry records."""
    entries = index.get("agencies")
    if not AGENCIES or not isinstance(entries, dict):
        return index
    current_ids = {agency_id for agency_id, agency in AGENCIES.items() if agency.is_canonical_feed}
    return {
        **index,
        "agencies": {
            agency_id: entry for agency_id, entry in entries.items() if agency_id in current_ids
        },
    }


def _cmd_otp_batch(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    if args.select:
        from .config import artifacts_dir
        from .otp_batch import matrix_entries, select_best_worst

        index_path = artifacts_dir() / "index.json"
        index = json.loads(index_path.read_text()) if index_path.exists() else {"agencies": {}}
        index = _current_canonical_index(index)
        feed_urls = {
            agency.id: agency.static_gtfs_url
            for agency in AGENCIES.values()
            if agency.is_canonical_feed
        }
        chosen = select_best_worst(index, feed_urls, count=args.count)
        if not chosen:
            log.error("No scored feeds with a known URL to select from.")
            return 1
        for feed in chosen:
            log.info("selected %s feed %s (score %.1f)", feed.cohort, feed.feed_id, feed.score)
        print(json.dumps(matrix_entries(chosen)))
        return 0
    if not (args.base and args.feed):
        parser.error("pass --select best-worst, or --base and --feed to route one feed")
    return _cmd_otp(args, parser)


def _cmd_query(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    import json as _json

    from .config import artifacts_dir
    from .dataset import build_quality_dataset
    from .warehouse import query_rows, to_parquet

    index_path = artifacts_dir() / "index.json"
    index = _json.loads(index_path.read_text()) if index_path.exists() else {"agencies": {}}
    rows = build_quality_dataset(
        index,
        agencies=AGENCIES.values() if AGENCIES else None,
    )["rows"]

    if args.export:
        to_parquet(rows, args.export)
        log.info("Wrote %d rows to %s", len(rows), args.export)
        return 0
    if not args.sql:
        parser.error("pass a SQL query, or --export <path>")
    log.warning(
        "This is a covered feed set, not a census. For cross-feed score comparisons, "
        "filter comparison_eligible = true and inspect the comparison metadata in "
        "api/v1/agencies.json."
    )
    result = query_rows(rows, args.sql)
    print(_json.dumps(result, indent=2, default=str))
    log.info("%d row(s).", len(result))
    return 0


def _cmd_history_export(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Build the scorecard history tables (ADR 0063): checks and findings as
    Parquet, with the data dictionary, provenance, and license, from the dated
    artifacts under data/artifacts. Reads the public data and writes nothing
    into it."""
    from .history_export import HistoryExportError, export_history, read_exclusions

    try:
        exclusions = read_exclusions(Path(args.exclusions)) if args.exclusions else None
        counters = export_history(
            Path(args.out),
            root=Path(args.artifacts) if args.artifacts else None,
            exclusions=exclusions,
            generated_on=args.generated_on,
            zip_path=Path(args.zip) if args.zip else None,
        )
    except HistoryExportError as exc:
        parser.error(str(exc))
    log.info(
        "History tables: %d checks and %d findings over %d feed records (%s to %s); "
        "%d artifacts unreadable; %d feed records excluded by request.",
        counters.checks,
        counters.findings,
        counters.feed_records,
        counters.first_snapshot,
        counters.last_snapshot,
        counters.artifacts_unreadable,
        counters.excluded_records,
    )
    return 0


def _cmd_equity(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    import json as _json

    from .config import artifacts_dir
    from .dataset import build_quality_dataset
    from .equity import ACS_YEAR, build_overlay, fetch_state_indicators, render_overlay

    index_path = artifacts_dir() / "index.json"
    index = _json.loads(index_path.read_text()) if index_path.exists() else {"agencies": {}}
    index = _current_canonical_index(index)
    dataset = build_quality_dataset(
        index,
        agencies=AGENCIES.values() if AGENCIES else None,
    )
    states = _published_states()
    try:
        indicators = fetch_state_indicators()
        log.info("equity: ACS returned indicators for %d states.", len(indicators))
    except Exception as exc:
        if not args.allow_empty:
            log.error(
                "equity: ACS fetch FAILED, refusing to write an overlay without need tiers: %s",
                exc,
            )
            log.error(
                "equity: the Census API now requires a key (keyless requests redirect to "
                "missing_key.html). Set a free CENSUS_API_KEY: "
                "https://api.census.gov/data/key_signup.html"
            )
            return 1
        log.warning("equity: ACS fetch failed; --allow-empty set, writing counts-only (%s)", exc)
        indicators = {}
    overlay = build_overlay(
        dataset["rows"],
        states,
        indicators,
        agencies=AGENCIES.values() if AGENCIES else None,
    )
    tiered = sum(1 for s in overlay["states"] if s["need_tier"] != "unknown")
    log.info("equity: %d of %d states have an ACS need tier.", tiered, len(overlay["states"]))
    if tiered == 0 and not args.allow_empty:
        log.error(
            "equity: 0 of %d states received an ACS need tier; the ACS join produced nothing. "
            "Refusing to overwrite the overlay with empty tiers (pass --allow-empty to override). "
            "Check CENSUS_API_KEY and the ACS variables.",
            len(overlay["states"]),
        )
        return 1
    # The ACS vintage and build date, which a page cites when it joins a
    # state's tier to a feed (issue #367). An undated overlay is not joined.
    overlay["acs_year"] = ACS_YEAR
    overlay["generated_on"] = utc_today().isoformat()
    if args.json_out:
        Path(args.json_out).write_text(_json.dumps(overlay, indent=2, sort_keys=True) + "\n")
        log.info("Wrote equity overlay JSON to %s", args.json_out)
    report = render_overlay(overlay)
    if args.out:
        Path(args.out).write_text(report)
        log.info("Wrote equity report to %s", args.out)
    elif not args.json_out:
        print(report)
    log.info("Equity overlay: %d high-need states flagged.", len(overlay["priority"]))
    return 0


def _cmd_canada_equity(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    import json as _json

    from .agencies import load_agencies
    from .cimd import agency_cimd
    from .config import AGENCIES, artifacts_dir
    from .consequence_sources import CIMD_SOURCE
    from .tract_data import stops_from_geometry

    load_agencies()
    agencies = [a for a in AGENCIES.values() if a.is_canonical_feed and a.country == "CA"]
    if not agencies:
        log.warning("canada-equity: no Canadian agencies in the registry; nothing to do.")
    results: dict[str, Any] = {}
    for agency in sorted(agencies, key=lambda a: a.id):
        geo_path = artifacts_dir() / agency.id / "geometry.geojson"
        if not geo_path.exists():
            log.warning("canada-equity: no geometry for %s; score it first.", agency.id)
            continue
        try:
            stops = stops_from_geometry(_json.loads(geo_path.read_text()))
        except (OSError, ValueError) as exc:
            log.warning("canada-equity: unreadable geometry for %s: %s", agency.id, exc)
            continue
        try:
            tier, quintile = agency_cimd(stops)
        except Exception as exc:
            log.warning("canada-equity: CIMD fetch failed for %s: %s", agency.id, exc)
            continue
        results[agency.id] = {"name": agency.name, "need_tier": tier, "mean_quintile": quintile}
        log.info("canada-equity: %s -> %s (mean quintile %s)", agency.id, tier, quintile)
    # Source and build date, which a page cites when it joins a tier (#367).
    doc: dict[str, Any] = {
        "schema_version": 1,
        "agencies": results,
        "source": CIMD_SOURCE,
        "generated_on": utc_today().isoformat(),
    }
    out_path = Path(args.out) if args.out else artifacts_dir() / "canada-equity.json"

    # Every failure above is a `continue`, so without these two checks a StatCan
    # outage writes an empty overlay, the monthly workflow commits it, and every
    # published Canadian need tier disappears under a green run. The ACS command
    # already refuses that (`equity: 0 of N states ... Refusing to overwrite`);
    # this is the same rule for the CIMD path. --allow-empty is the deliberate
    # override, for the first run and for a real registry change.
    if agencies and not results and not args.allow_empty:
        log.error(
            "canada-equity: 0 of %d Canadian agencies produced a need tier. "
            "Refusing to overwrite %s with an empty overlay (pass --allow-empty to "
            "override). Check the StatCan CIMD service and whether the geometry "
            "artifacts have been scored.",
            len(agencies),
            out_path,
        )
        return 1
    published = _published_canada_tiers(out_path)
    registered = {a.id for a in agencies}
    # An agency that left the registry is allowed to leave the overlay; one that
    # is still tracked and was published before is not allowed to vanish because
    # this run happened to fail on it.
    dropped = sorted((published & registered) - results.keys())
    if dropped and not args.allow_empty:
        log.error(
            "canada-equity: %s %s already published in %s but produced no tier this "
            "run. Refusing to drop %s from the overlay (pass --allow-empty to "
            "override). The warnings above name the reason for each.",
            ", ".join(dropped),
            "was" if len(dropped) == 1 else "were",
            out_path,
            "it" if len(dropped) == 1 else "them",
        )
        return 1

    out_path.write_text(_json.dumps(doc, indent=2, sort_keys=True) + "\n")
    log.info("canada-equity: wrote %d Canadian agency tiers to %s", len(results), out_path)
    return 0


def _published_canada_tiers(out_path: Path) -> set[str]:
    """Agency ids in the overlay this run is about to overwrite, if it is readable.

    An unreadable or absent file is treated as "nothing published yet" rather
    than as a failure: the regression guard above only exists to stop a working
    overlay from being emptied, and there is nothing to protect if there is no
    prior overlay to compare against.
    """
    import json as _json

    try:
        previous = _json.loads(out_path.read_text())
    except (OSError, ValueError):
        return set()
    agencies = previous.get("agencies")
    return set(agencies) if isinstance(agencies, dict) else set()


def _cmd_gbfs(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from pathlib import Path as _Path

    from .gbfs import (
        DEFAULT_CATALOG_URL,
        assess_catalog,
        fetch_systems_csv,
        parse_systems_csv,
        render_report,
    )

    source = args.catalog or DEFAULT_CATALOG_URL
    local = _Path(source)
    text = local.read_text() if local.exists() else fetch_systems_csv(source)
    systems = parse_systems_csv(text)
    if args.country:
        systems = [s for s in systems if s.country_code == args.country.upper()]
    summary = assess_catalog(systems)
    report = render_report(summary, country=args.country)
    if args.out:
        Path(args.out).write_text(report)
        log.info("Wrote GBFS currency report to %s", args.out)
    else:
        print(report)
    log.info(
        "%d GBFS systems: %d current, %d supported, %d outdated, %d unknown.",
        summary.total,
        summary.current,
        summary.supported,
        summary.outdated,
        summary.unknown,
    )
    return 0


def _cmd_autofix(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .autofix import autofix_zip, render_report

    results = autofix_zip(args.zip, args.out)
    report = render_report(results, feed_label=args.zip)
    if args.report:
        Path(args.report).write_text(report)
    total = sum(r.count for r in results)
    if total:
        log.info("Applied %d fix(es) across %d recipe(s) -> %s", total, len(results), args.out)
        for r in results:
            print(f"{r.code}\t{r.count}")
    else:
        log.info("No safe fixes needed; wrote an unchanged copy to %s", args.out)
    return 0


def _cmd_onboard(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .onboard import parse_issue_form

    body = Path(args.body_file).read_text()
    request = parse_issue_form(body)
    if request is None:
        log.error("no usable http(s) GTFS URL found in the issue body")
        return 1
    payload = json.dumps({"url": request.url, "name": request.name})
    if args.out:
        Path(args.out).write_text(payload + "\n")
    else:
        print(payload)
    return 0


def _current_artifact_for_sweep(
    agency_dir: Path, withdrawn: Mapping[str, Any] | None = None
) -> dict[str, Any] | None:
    """This agency's current artifact, or None when there is nothing to sweep.

    A directory with no ``latest.json``, one that cannot be read as JSON, or one
    whose current artifact is withdrawn in ``corrections.yaml`` is not a sweep
    candidate. Kept out of the command so its loop stays a sequence of decisions
    about the artifact rather than about the file.
    """
    from .corrections import suppresses_current

    latest = agency_dir / "latest.json"
    if not latest.exists():
        return None
    try:
        artifact = json.loads(latest.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(artifact, dict):
        return None
    if withdrawn and suppresses_current(withdrawn.get(agency_dir.name), artifact):
        return None
    return artifact


def _warn_held_back_from_sweep(held_back: list[str], corrections_filename: str) -> None:
    """Say which published grades the sweep refused to carry to a new date.

    The sweep runs unattended every cycle, so this is the only place a person
    learns that a record is publishing a letter over an archive with nothing in
    it. Taking that letter down is a reviewed entry in the corrections file,
    which nobody can write for a record they were never told about.
    """
    if not held_back:
        return
    log.warning(
        "Held back %d published grade(s) over an archive with no stops and no "
        "trips; the sweep will not re-date them, and they stay published until "
        "withdrawn in %s: %s",
        len(held_back),
        corrections_filename,
        ", ".join(sorted(held_back)),
    )


@dataclasses.dataclass
class _SweepOutcome:
    """What one freshness sweep did, by agency id."""

    swept_ids: list[str] = dataclasses.field(default_factory=list)
    held_back: list[str] = dataclasses.field(default_factory=list)
    deferred: list[str] = dataclasses.field(default_factory=list)
    changes: list[dict[str, Any]] = dataclasses.field(default_factory=list)


def _sweep_agencies(
    root: Path, today: dt.date, *, apply: bool, deadline: float | None
) -> _SweepOutcome:
    """Re-date every registered agency that is due, until ``deadline`` passes.

    ``deadline`` is a ``time.monotonic()`` reading; None means no budget.
    """
    from .corrections import load_corrections
    from .publish import flush_index, publish, registered_agency_dirs
    from .sweep import carries_a_grade_the_scorer_would_refuse, needs_sweep, resweep

    outcome = _SweepOutcome()
    withdrawn = load_corrections()
    # index.json is written once, after the loop, instead of once per agency:
    # every publish re-serialized the whole file, which holds every agency's
    # full history (148 MB on 2026-10-22), and that alone made a first-of-day
    # sweep of ~2,500 agencies take 134 to 167 minutes.
    index_batch: dict[str, dict[str, Any]] = {}
    # Bounded to the registry: re-stamping an unlisted S3-hydrated directory
    # keeps a delisted feed looking alive (docs/listing-policy.md).
    for agency_dir in registered_agency_dirs(root):
        artifact = _current_artifact_for_sweep(agency_dir, withdrawn)
        if artifact is None:
            continue
        # Named, never skipped quietly: this record publishes a letter over an
        # archive with no stops and no trips, so the sweep must not carry it to
        # a new date. Retracting it is a reviewed corrections.yaml entry, and
        # nobody can write one for a record they were never told about.
        if carries_a_grade_the_scorer_would_refuse(artifact):
            outcome.held_back.append(agency_dir.name)
            continue
        if not needs_sweep(artifact, today):
            continue
        if deadline is not None and time.monotonic() >= deadline:
            # Its last published record stays as it is, byte for byte: its
            # snapshot_date and recompute.as_of still say when it was last
            # computed, and the next cycle finds it again because that date
            # is still older than today.
            outcome.deferred.append(agency_dir.name)
            continue
        new_artifact, summary = resweep(artifact, today)
        outcome.swept_ids.append(str(summary["id"]))
        if summary["grade_changed"]:
            outcome.changes.append(summary)
        if apply:
            publish(new_artifact, index_batch=index_batch)
    if apply:
        flush_index(index_batch)
    return outcome


def _cmd_freshness_sweep(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .config import artifacts_dir
    from .corrections import CORRECTIONS_FILENAME

    today = args.date
    root = artifacts_dir()
    if not root.exists():
        log.info("No artifacts to sweep.")
        return 0

    # The budget counts from here, not from the job's start: this step does no
    # network work, so its own clock is the one that says whether it is still
    # the cheap step the cadence assumes.
    deadline = None if args.budget_seconds is None else time.monotonic() + args.budget_seconds
    outcome = _sweep_agencies(root, today, apply=args.apply, deadline=deadline)

    if args.changed_out:
        Path(args.changed_out).write_text(
            "".join(f"{agency_id}\n" for agency_id in outcome.swept_ids)
        )

    _log_sweep_grade_changes(outcome.changes)
    _warn_held_back_from_sweep(outcome.held_back, CORRECTIONS_FILENAME)
    _warn_deferred_from_sweep(outcome.deferred, args.budget_seconds, len(outcome.swept_ids))
    verb = "Applied" if args.apply else "Would change"
    log.info(
        "Freshness sweep for %s: %d agencies reswept, %d held back, %d deferred, %s %d grade(s).%s",
        today.isoformat(),
        len(outcome.swept_ids),
        len(outcome.held_back),
        len(outcome.deferred),
        verb.lower(),
        len(outcome.changes),
        "" if args.apply else " Re-run with --apply to publish.",
    )
    return 0


def _log_sweep_grade_changes(changes: list[dict[str, Any]]) -> None:
    for c in sorted(changes, key=lambda c: (c["new_grade"], c["id"] or "")):
        log.info(
            "%s: %s -> %s (%s -> %s days)",
            c["id"],
            c["old_grade"],
            c["new_grade"],
            c["old_days"],
            c["new_days"],
        )


def _warn_deferred_from_sweep(deferred: list[str], budget_seconds: int | None, swept: int) -> None:
    """Name every agency the sweep's time budget left for the next cycle.

    A deferred record is not rewritten: it keeps the expiry countdown and the
    dates it was published with, and a reader can tell how old those are from
    its own ``snapshot_date`` and ``recompute.as_of``. Nothing writes a zero or
    a null into it to mean "not recomputed today". The log carries every id;
    the annotation carries the count, because the job summary is where a
    person first sees that a cycle came up short.
    """
    if not deferred:
        return
    log.warning(
        "Freshness sweep stopped at its %ss budget: %d agencies reswept, %d deferred. "
        "A deferred agency keeps its last published record (expiry countdown not "
        "recomputed today) and is swept next cycle. Deferred: %s",
        budget_seconds,
        swept,
        len(deferred),
        ", ".join(sorted(deferred)),
    )
    print(
        f"::warning title=freshness sweep deferred::{len(deferred)} agencies not re-dated "
        f"within {budget_seconds}s; each keeps its last published record and is swept next "
        "cycle (the ids are in the step log)",
        file=sys.stderr,
    )


def _liveness_targets(
    state: dict[str, LivenessRecord], only: set[str] | None, tally: Counter[str]
) -> list[tuple[str, str, LivenessRecord | None]]:
    """The canonical feeds a liveness sweep checks, in id order, with their last record."""
    targets: list[tuple[str, str, LivenessRecord | None]] = []
    for agency_id, agency in sorted(AGENCIES.items()):
        if not agency.is_canonical_feed or (only is not None and agency_id not in only):
            continue
        # The keyless conditional GET would read a gated URL's 401 as an
        # outage (#371). Nothing is recorded, so no failure streak builds
        # against a feed the scoring run fetches with its credential.
        credentialed = agency.fetch_auth is not None
        tally["credentialed_skipped"] += credentialed
        if credentialed:
            continue
        targets.append((agency_id, agency.static_gtfs_url, state.get(agency_id)))
    return targets


def _print_liveness_outcomes(
    state: dict[str, LivenessRecord],
    changed: list[str],
    unreachable: list[str],
    recovered_ids: list[str],
) -> None:
    for agency_id in changed:
        print(f"changed\t{agency_id}\t{state[agency_id].url}")
    for agency_id in unreachable:
        rec = state[agency_id]
        print(f"unreachable\t{agency_id}\tstatus={rec.status} fails={rec.consecutive_failures}")
    for agency_id in recovered_ids:
        print(f"recovered\t{agency_id}")


def _cmd_liveness(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .config import repo_root
    from .liveness import (
        CHANGED,
        NOT_FETCHED,
        UNREACHABLE,
        check_feeds,
        load_state,
        recovered,
        save_state,
    )

    state_path = repo_root() / "data" / "liveness.json"
    state = load_state(state_path)
    if args.baseline_out:
        save_state(Path(args.baseline_out), state)
    tally: Counter[str] = Counter()
    changed: list[str] = []
    unreachable: list[str] = []
    recovered_ids: list[str] = []
    only = (
        {line.strip() for line in Path(args.only).read_text().splitlines() if line.strip()}
        if args.only
        else None
    )

    targets = _liveness_targets(state, only, tally)
    results = check_feeds(targets, workers=args.workers, timeout=args.timeout)
    for agency_id, _url, prev in targets:
        record, classification = results[agency_id]
        if recovered(prev, classification):
            recovered_ids.append(agency_id)
        state[agency_id] = record
        tally[classification] += 1
        if classification == CHANGED:
            changed.append(agency_id)
        elif classification == UNREACHABLE:
            unreachable.append(agency_id)

    _print_liveness_outcomes(state, changed, unreachable, recovered_ids)
    if args.changed_out:
        rescore = sorted(set(changed) | set(recovered_ids))
        Path(args.changed_out).write_text("".join(f"{aid}\n" for aid in rescore))
        log.info("Wrote %d feed id(s) to re-score to %s.", len(rescore), args.changed_out)
    if args.apply:
        save_state(state_path, state)
        log.info("Wrote liveness state for %d feeds.", len(state))
    log.info(
        "Liveness: %d changed, %d unreachable, %d recovered, %d unchanged, "
        "%d credentialed not checked, %d not fetched under robots.txt.%s",
        len(changed),
        len(unreachable),
        len(recovered_ids),
        tally.get("unchanged", 0),
        tally.get("credentialed_skipped", 0),
        tally.get(NOT_FETCHED, 0),
        "" if args.apply else " Report only; re-run with --apply to persist state.",
    )
    return 0


def _cmd_rescore(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Re-score the intraday refresh's changed feeds, several at a time (rescore.py)."""
    import tempfile

    from .config import repo_root
    from .liveness import load_state, requeue, save_state
    from .rescore import job_for, launch_run, report, run_batch

    ids_path = Path(args.ids)
    ids = (
        [line.strip() for line in ids_path.read_text().splitlines() if line.strip()]
        if ids_path.is_file()
        else []
    )
    if args.deferred_out is not None:
        args.deferred_out.write_text("")
    if not ids:
        print("No changed feeds to re-score.")
        return 0

    deadline = args.started_epoch + args.budget_seconds
    jobs = [job_for(AGENCIES[agency_id]) for agency_id in ids if agency_id in AGENCIES]
    print(
        f"re-scoring {len(jobs)} changed feed(s), up to {args.workers} at a time; none starts "
        f"after {dt.datetime.fromtimestamp(deadline, dt.UTC).isoformat(timespec='seconds')}"
    )
    with tempfile.TemporaryDirectory(prefix="rescore-") as log_dir:
        tally = run_batch(
            jobs,
            workers=args.workers,
            deadline=deadline,
            launch=lambda job: launch_run(job, log_dir=Path(log_dir), heavy_lock=args.heavy_lock),
        )
    # Every id here came from the liveness sweep, which reads the same
    # registry, so this should never fire. `scorecard run` answers an unknown
    # id with argparse's exit 2, the code reserved for "unchanged", so one
    # must be caught here and named rather than counted as a success.
    for agency_id in ids:
        if agency_id not in AGENCIES:
            tally.attempted += 1
            tally.failed.append(agency_id)
            print(f"::warning title=rescore failed::{agency_id} is not in the registry")

    if args.deferred_out is not None:
        args.deferred_out.write_text("".join(f"{agency_id}\n" for agency_id in tally.deferred))
    requeued = False
    if tally.deferred and args.liveness_baseline is not None:
        state_path = repo_root() / "data" / "liveness.json"
        state = load_state(state_path)
        requeue(state, load_state(args.liveness_baseline), tally.deferred)
        save_state(state_path, state)
        requeued = True
    return report(tally, budget_minutes=args.budget_seconds // 60, requeued=requeued)


def _cmd_shards(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .shards import plan_shards

    current_ids = sorted(
        agency_id for agency_id, agency in AGENCIES.items() if agency.is_canonical_feed
    )
    # issue #297: a `large_feed` gets a shard to itself, so a killed runner
    # costs that one feed rather than the ~65 records its shard had already
    # scored and had not yet uploaded. A record marked `own_shard` gets the same
    # treatment for a different reason: a source that takes minutes to serve one
    # feed must not spend its neighbors' job budget. See plan_shards.
    solo_feeds = frozenset(
        agency_id
        for agency_id in current_ids
        if AGENCIES[agency_id].large_feed or AGENCIES[agency_id].own_shard
    )
    print(json.dumps(plan_shards(current_ids, args.count, isolate=solo_feeds)))
    return 0


def _cmd_publish_artifacts(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Publish a local tree to S3, uploading only objects whose bytes changed."""
    from .corrections import load_corrections, withdrawn_now
    from .s3_publish import PublishError, publish_tree, s3_client

    # A withdrawal (corrections.py) is not a retirement: the agency stays
    # listed, canonical, and active in the registry, but its current grade is
    # suppressed. The retirement manifest legitimately names it too (see
    # publish.py), so it must not also be protected here -- otherwise the
    # manifest and the protection set agree on the id and every publish fails
    # closed. Only exclude ids the withdrawal actually covers right now;
    # anything else canonical stays protected against showing up unexplained.
    #
    # Ask that of the tree reindex wrote the manifest from, which is the
    # directory the manifest sits in, not of --root. The two differ in the
    # intraday refresh and the targeted score, which publish a staging tree
    # holding only the feeds they touched. A withdrawn id is almost never among
    # them, so asking --root found nothing withdrawn and refused the manifest
    # anyway: Intraday refresh 35299487909, on #456's own commit.
    lifecycle_root = (
        args.retirement_manifest.parent if args.retirement_manifest is not None else args.root
    )
    protected_agency_ids = {
        agency_id for agency_id, agency in AGENCIES.items() if agency.is_canonical_feed
    } - set(withdrawn_now(load_corrections(), lifecycle_root))

    try:
        result = publish_tree(
            s3_client(args.workers),
            root=args.root,
            bucket=args.bucket,
            prefix=args.prefix,
            excludes=args.exclude,
            cache_control=args.cache_control,
            workers=args.workers,
            retirement_manifest=args.retirement_manifest,
            protected_agency_ids=protected_agency_ids,
        )
    except PublishError as exc:
        parser.error(str(exc))
    log.info(
        "Published %d of %d local objects to s3://%s/%s "
        "(%d unchanged, %d retired pointers, %d objects listed).",
        result.uploaded,
        result.considered,
        args.bucket,
        args.prefix.strip("/"),
        result.skipped,
        result.retired,
        result.listed,
    )
    return 0


def _cmd_activation_targets(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Validate and materialize a bounded manual activation selection."""
    from .activation import ActivationTargetError, parse_activation_targets

    try:
        targets = parse_activation_targets(args.ids, AGENCIES)
        noncurrent = [target for target in targets if not AGENCIES[target].is_canonical_feed]
        if noncurrent:
            raise ActivationTargetError(
                "retired/noncanonical agency id(s) cannot be activated as current: "
                + ", ".join(noncurrent)
            )
    except ActivationTargetError as exc:
        parser.error(str(exc))
    output = "".join(f"{target}\n" for target in targets)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(output)
    else:
        print(output, end="")
    return 0


def _cmd_activation_hydrate(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Hydrate the authoritative current corpus for a bounded activation."""
    from .activation import ActivationHydrationError, hydrate_activation_corpus
    from .config import artifacts_dir

    try:
        targets = args.targets_file.read_text(encoding="utf-8").splitlines()
        current_ids = {
            agency_id for agency_id, agency in AGENCIES.items() if agency.is_canonical_feed
        }
        result = hydrate_activation_corpus(
            bucket=args.bucket,
            targets=targets,
            known_ids=current_ids,
            artifacts_root=artifacts_dir(),
            index_before=args.index_before_out,
            etag_out=args.etag_out,
            liveness_out=repo_root() / "data" / "liveness.json",
            workers=args.workers,
        )
    except (ActivationHydrationError, OSError) as exc:
        parser.error(str(exc))
    log.info(
        "Hydrated %d current agencies and %d S3 objects (%d optional misses, "
        "%d selected-directory objects, %d noncurrent/unregistered index entries skipped).",
        result.agencies,
        result.objects,
        result.optional_misses,
        result.selected_objects,
        result.skipped_unregistered,
    )
    return 0


def _cmd_run_summary(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .run_summary import build_shard_summary, merge_run_summaries, read_outcomes

    if args.run_summary_cmd == "build":
        outcomes = read_outcomes(args.outcomes)
        summary = build_shard_summary(args.shard, outcomes, args.started, dt.datetime.now(dt.UTC))
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")
        log.info(
            "shard %s: %d scored, %d reused, %d unreachable -> %s",
            args.shard,
            summary["scored"],
            summary["reused"],
            summary["unreachable"],
            out,
        )
        return 0

    # merge
    summaries = []
    for p in args.summaries:
        path = Path(p)
        if not path.exists():
            log.warning(
                "run-summary merge: %s not found, skipping (shard upload likely failed)", path
            )
            continue
        summaries.append(json.loads(path.read_text()))
    merged = merge_run_summaries(
        summaries, dt.datetime.now(dt.UTC), expected_shard_count=args.expected_shards
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(merged, indent=2, sort_keys=True) + "\n")
    log.info(
        "merged %d shard summaries: %d scored, %d reused, %d unreachable (degraded=%s) -> %s",
        merged["shard_count"],
        merged["scored"],
        merged["reused"],
        merged["unreachable"],
        merged["degraded"],
        out,
    )
    # A shard whose runner was killed uploads no summary, so this is the only
    # place the shortfall is countable. Say it here as well as in the artifact,
    # so the CI log names it without anyone opening /status/.
    for reason in merged["degraded_reasons"]:
        log.warning("run degraded: %s", reason)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_cli_parser(country_arg=_country_arg, positive_int=_positive_int)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    # The ad-hoc scorer is intentionally registry-free: it is the Marketplace
    # action and installed-wheel entry point for checking one supplied URL.
    # Every registry-backed command loads only after argparse has handled help,
    # so `scorecard --help` and `scorecard try` work from a standalone wheel.
    # `SCORECARD_TRACEBACK=1` restores the raw traceback for anyone debugging the
    # pipeline itself rather than adding an agency.
    if os.environ.get("SCORECARD_TRACEBACK"):
        return _dispatch(args, parser)
    try:
        return _dispatch(args, parser)
    except (AgencyConfigError, UnsafeURLError) as exc:
        # A malformed registry entry is a typo, not a crash. The message these
        # exceptions carry is already precise — it names the file, the agency id,
        # and the offending field — but it arrived at the bottom of a twenty-frame
        # traceback, which reads as "the tool is broken" to the first-time
        # contributor `docs/add-your-agency.md` is written for. That doc promises
        # "a bad URL or typo'd field fails immediately with a plain message"; this
        # is what makes the promise true.
        print(f"scorecard: {exc}", file=sys.stderr)
        return 1
    except requests.RequestException as exc:
        # The other half of that sentence. A feed URL that 404s is the single most
        # common thing to get wrong when adding an agency, and a stack trace
        # through the retry and mirror-fallback layers tells the contributor
        # nothing they can act on.
        print(f"scorecard: could not fetch the feed: {exc}", file=sys.stderr)
        return 1


def _dispatch(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Load the registry (except for the registry-free commands) and run the subcommand.

    `try` scores one supplied URL, `otp-build-check` reads one log file, and
    `diff` reads two artifacts it was handed; none looks an agency up, so none
    pays for the registry.
    """
    # A subcommand that never looks an agency up can also say so on its own
    # parser, with ``set_defaults(registry_free=True)``.
    if args.command not in {"try", "otp-build-check", "diff"} and not getattr(
        args, "registry_free", False
    ):
        load_agencies()
        agency_id = getattr(args, "agency", None)
        if agency_id and agency_id not in AGENCIES:
            parser.error(f"unknown agency: {agency_id}")

    handlers = {
        "run": _cmd_run,
        "try": _cmd_try,
        "diff": _cmd_diff,
        "sync": _cmd_sync,
        "discover": _cmd_discover,
        "supersessions": _cmd_supersessions,
        "prune": _cmd_prune,
        "vendors": _cmd_vendors,
        "vendor-report": _cmd_vendor_report,
        "vendor-radar": _cmd_vendor_radar,
        "evidence-packet": _cmd_evidence_packet,
        "retest": _cmd_retest,
        "fix-outcomes": _cmd_fix_outcomes,
        "dataset": _cmd_dataset,
        "sensitivity": _cmd_sensitivity,
        "ntd": _cmd_ntd,
        "ntd-crosswalk": _cmd_ntd_crosswalk,
        "ntd-ridership": _cmd_ntd_ridership,
        "shards": _cmd_shards,
        "publish-artifacts": _cmd_publish_artifacts,
        "activation-targets": _cmd_activation_targets,
        "activation-hydrate": _cmd_activation_hydrate,
        "run-summary": _cmd_run_summary,
        "alerts": _cmd_alerts,
        "trend": _cmd_trend,
        "notify": _cmd_notify,
        "portfolio-digest": _cmd_portfolio_digest,
        "coverage-check": _cmd_coverage_check,
        "rollups": _cmd_rollups,
        "campaign": _cmd_campaign,
        "reindex": _cmd_reindex,
        "backfill-index-history": _cmd_backfill_index_history,
        "rescore-history": _cmd_rescore_history,
        "render-site": _cmd_render_site,
        "render-constants": _cmd_render_constants,
        "render-measure": _cmd_render_measure,
        "report": _cmd_report,
        "bundle": _cmd_bundle,
        "bundle-sample": _cmd_bundle_sample,
        "bundle-email": _cmd_bundle_email,
        "program-refunds": _cmd_program_refunds,
        "backfill-state": _cmd_backfill_state,
        "lint": _cmd_lint,
        "license-audit": _cmd_license_audit,
        "license-lint": _cmd_license_lint,
        "license-migrate": _cmd_license_migrate,
        "identity": _cmd_identity,
        "freshness-sweep": _cmd_freshness_sweep,
        "liveness": _cmd_liveness,
        "rescore": _cmd_rescore,
        "cadence": _cmd_cadence,
        "feedapi": _cmd_feedapi,
        "canary": _cmd_canary,
        "onboard": _cmd_onboard,
        "autofix": _cmd_autofix,
        "gbfs": _cmd_gbfs,
        "equity": _cmd_equity,
        "canada-equity": _cmd_canada_equity,
        "query": _cmd_query,
        "history-export": _cmd_history_export,
        "otp": _cmd_otp,
        "otp-batch": _cmd_otp_batch,
        "otp-build-check": _cmd_otp_build_check,
        "rt-health": _cmd_rt_health,
        "rt-archive": _cmd_rt_archive,
        "reproduce": _cmd_reproduce,
        "explain": _cmd_explain,
    }
    handler = handlers.get(args.command)
    if handler is None:
        return 2
    return handler(args, parser)


if __name__ == "__main__":
    sys.exit(main())
