"""ArgumentParser construction for the `scorecard` CLI."""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path
from typing import Any

from .s3_publish import DEFAULT_PUBLISH_WORKERS, MAX_PUBLISH_WORKERS


def utc_today() -> dt.date:
    from . import cli

    return cli.utc_today()


def build_parser(*, country_arg: Any, positive_int: Any) -> argparse.ArgumentParser:
    _country_arg = country_arg
    _positive_int = positive_int
    parser = argparse.ArgumentParser(prog="scorecard", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="fetch, validate, score, and publish")
    run.add_argument("--agency", help="one agency id")
    run.add_argument("--all", action="store_true", help="run every current registered agency")
    run.add_argument(
        "--date",
        type=dt.date.fromisoformat,
        default=utc_today(),
        help="snapshot date (default: today in UTC)",
    )
    run.add_argument("--force-fetch", action="store_true", help="re-download and re-validate")
    run.add_argument("--rt-samples", type=int, default=3, help="realtime samples per endpoint")
    run.add_argument("--rt-interval", type=int, default=30, help="seconds between realtime samples")
    run.add_argument("--skip-rt", action="store_true", help="skip realtime sampling")
    run.add_argument(
        "--skip-unchanged",
        action="store_true",
        help="skip re-scoring only when a conditional GET confirms the feed is unchanged "
        "and latest.json already uses the current artifact, rubric, scoring-profile, and "
        "validator contract (exit 2 for a single skip)",
    )
    run.add_argument(
        "--outcome-out",
        help="append one ndjson outcome line per agency here (FIX-11 shard run-health log; "
        "the CI shard loop calls `run` once per agency, so lines accumulate across "
        "invocations, then `scorecard run-summary build` turns the log into a summary)",
    )

    adhoc = sub.add_parser("try", help="score any GTFS feed URL or local zip (not published)")
    adhoc.add_argument(
        "url",
        nargs="?",
        help="direct link or local path to a GTFS Schedule zip (leave out with --batch)",
    )
    adhoc.add_argument("--name", help="agency name to show (default: the feed host)")
    adhoc.add_argument(
        "--country",
        type=_country_arg,
        default="US",
        help="assigned ISO 3166-1 alpha-2 feed country (default: US)",
    )
    adhoc.add_argument(
        "--date",
        type=dt.date.fromisoformat,
        default=utc_today(),
        help="snapshot date (default: today in UTC)",
    )
    adhoc.add_argument(
        "--large-feed",
        action="store_true",
        help="apply the large-feed ingestion ceilings, as a record with large_feed: true gets",
    )
    adhoc.add_argument("--html", help="also write a standalone HTML scorecard to this path")
    adhoc.add_argument(
        "--comment",
        help="also write a markdown comment summary to this path (for the onboarding bot)",
    )
    adhoc.add_argument(
        "--json-out",
        help="write the complete scorecard artifact as JSON before applying CI thresholds",
    )
    adhoc.add_argument(
        "--history",
        metavar="DIR",
        help=(
            "append this run to a private history at DIR/<feed>/history.jsonl, read back "
            "with `scorecard trend --history DIR`; counts and codes only, nothing published"
        ),
    )
    adhoc.add_argument(
        "--page-url", help="link to the full scorecard, included in the --comment markdown"
    )
    adhoc.add_argument(
        "--min-grade",
        choices=["A", "B", "C", "D", "F"],
        help="exit non-zero if the overall grade is below this (for CI gating)",
    )
    adhoc.add_argument(
        "--min-days-to-expiry",
        type=int,
        help="exit non-zero if the feed expires within this many days (for CI gating)",
    )
    adhoc.add_argument(
        "--sarif",
        help="write validator notices as SARIF 2.1.0 to this path, for upload-sarif",
    )
    adhoc.add_argument(
        "--sarif-base",
        default="",
        help=(
            "directory the feed's files sit in inside the repository being annotated "
            "(e.g. gtfs/); leave blank when the feed is a zip or sits at the root"
        ),
    )
    adhoc.add_argument(
        "--batch",
        metavar="CSV",
        help=(
            "score every feed listed in this CSV (columns name, url, country, and optionally "
            "ntd_id and large_feed) and write a private cohort rollup; see docs/batch-scoring.md"
        ),
    )
    adhoc.add_argument(
        "--out",
        metavar="DIR",
        help="with --batch: a new or empty directory for the per-feed scorecards and the rollup",
    )
    adhoc.add_argument(
        "--batch-workers",
        type=int,
        choices=range(1, 5),
        default=2,
        metavar="N",
        help="with --batch: how many feeds to score at once, 1 to 4 (default: 2)",
    )
    adhoc.add_argument(
        "--strict",
        action="store_true",
        help="with --batch: exit 1 when any listed feed could not be scored",
    )

    diff = sub.add_parser(
        "diff",
        help="compare two scorecard artifacts, refusing across a measurement-contract boundary",
    )
    diff.add_argument(
        "old",
        help="older artifact: a file path, an http(s) URL, or agency@YYYY-MM-DD / agency@latest",
    )
    diff.add_argument("new", help="newer artifact, in any of the same three forms")
    diff.add_argument(
        "--format",
        choices=["text", "markdown", "json"],
        default="text",
        help="output format (default: text)",
    )
    diff.add_argument("--out", help="write the rendered diff to this path instead of stdout")

    onboard = sub.add_parser(
        "onboard", help="parse a feed URL and name from a score-a-feed issue body"
    )
    onboard.add_argument("--body-file", required=True, help="path to the rendered issue body")
    onboard.add_argument("--out", help="write the parsed request as JSON here (default: stdout)")

    autofix = sub.add_parser(
        "autofix", help="apply safe deterministic fixes to a GTFS zip, writing a patched copy"
    )
    autofix.add_argument("zip", help="path to a GTFS Schedule zip")
    autofix.add_argument("--out", required=True, help="write the patched zip here")
    autofix.add_argument("--report", help="also write a markdown record of the changes here")

    gbfs = sub.add_parser("gbfs", help="GBFS version-currency report over the open GBFS catalog")
    gbfs.add_argument("--catalog", help="catalog CSV path or URL (default: MobilityData GBFS)")
    gbfs.add_argument("--country", help="ISO country code filter, e.g. US")
    gbfs.add_argument("--out", help="write the report here instead of stdout")

    equity = sub.add_parser(
        "equity", help="equity overlay: where weak data meets high transit need (ACS)"
    )
    equity.add_argument("--json-out", help="write the overlay as JSON here")
    equity.add_argument("--out", help="write the markdown report here instead of stdout")
    equity.add_argument(
        "--allow-empty",
        action="store_true",
        help="write a counts-only overlay even when ACS returns no need tiers (default: fail)",
    )

    canada_equity = sub.add_parser(
        "canada-equity",
        help="Canada equity: served-area CIMD need tier per Canadian agency (StatCan, gated)",
    )
    canada_equity.add_argument(
        "--out", help="write canada-equity.json here (default: data/artifacts/canada-equity.json)"
    )
    canada_equity.add_argument(
        "--allow-empty",
        action="store_true",
        help=(
            "write the overlay even when it drops an agency that is already published, "
            "or has no tiers at all (default: fail rather than empty the overlay)"
        ),
    )

    query = sub.add_parser(
        "query", help="run SQL over the covered dataset (DuckDB), or export Parquet"
    )
    query.add_argument("sql", nargs="?", help="SQL against the 'agencies' table")
    query.add_argument("--export", help="write the dataset to this Parquet path and exit")

    history_export = sub.add_parser(
        "history-export",
        help="build the scorecard history tables (checks + findings Parquet, ADR 0063)",
    )
    history_export.add_argument("--out", required=True, help="a new or empty directory")
    history_export.add_argument("--zip", help="also pack the export into this zip")
    history_export.add_argument(
        "--artifacts", help="artifact root to read (default: data/artifacts)"
    )
    history_export.add_argument(
        "--exclusions",
        help="the opt-out ledger to apply (default: history-export-exclusions.yaml)",
    )
    history_export.add_argument(
        "--generated-on",
        help="ISO date for the provenance file (default: the newest snapshot date)",
    )

    otp = sub.add_parser(
        "otp", help="routing QA: ask an OpenTripPlanner instance to plan sample trips"
    )
    otp.add_argument("--base", required=True, help="OTP base URL, e.g. http://localhost:8080")
    otp.add_argument(
        "--feed", required=True, help="GTFS zip to sample origin/destination stops from"
    )
    otp.add_argument("--pairs", type=int, default=3, help="how many O/D pairs to test")
    otp.add_argument(
        "--allow-loopback",
        action="store_true",
        help="allow the OTP base to be localhost (only for a trusted local QA server)",
    )
    otp.add_argument(
        "--date",
        default=utc_today().isoformat(),
        help="service date (YYYY-MM-DD, default: today in UTC)",
    )
    otp.add_argument("--time", default="08:00", help="departure time (HH:MM)")

    otp_batch = sub.add_parser(
        "otp-batch",
        help="weekly routing-QA batch: pick best/worst feeds for CI, or route one feed",
    )
    otp_batch.add_argument(
        "--select",
        choices=["best-worst"],
        help="print the chosen feeds as a JSON matrix ({feed_id, feed_url, cohort}) and exit",
    )
    otp_batch.add_argument("--count", type=int, default=2, help="feeds per cohort (best and worst)")
    otp_batch.add_argument("--base", help="OTP base URL, e.g. http://localhost:8080")
    otp_batch.add_argument("--feed", help="GTFS zip to sample origin/destination stops from")
    otp_batch.add_argument("--pairs", type=int, default=5, help="how many O/D pairs to test")
    otp_batch.add_argument(
        "--date",
        default=utc_today().isoformat(),
        help="service date (YYYY-MM-DD, default: today in UTC)",
    )
    otp_batch.add_argument("--time", default="08:00", help="departure time (HH:MM)")

    otp_build_check = sub.add_parser(
        "otp-build-check",
        help="classify a failed OTP graph build: unparseable feed, or a broken run",
    )
    otp_build_check.add_argument("--log", required=True, help="path to the captured build log")
    otp_build_check.add_argument(
        "--exit-code",
        type=int,
        required=True,
        help="the exit code the OTP build container returned",
    )

    sync = sub.add_parser("sync", help="propose registry entries from a feed catalog")
    sync.add_argument(
        "--source",
        choices=("mobilitydb", "transitland", "all"),
        default="mobilitydb",
        help="discovery source: the Mobility Database (default), the Transitland "
        "Atlas, or both concatenated (dedup handles overlap)",
    )
    sync.add_argument("--catalog", help="catalog CSV path or URL (default: Mobility Database)")
    sync.add_argument("--country", help="ISO country code filter, e.g. US")
    sync.add_argument("--state", help="state/subdivision filter, e.g. California")
    sync.add_argument("--provider", action="append", help="provider name filter (repeatable)")
    sync.add_argument("--out", help="write proposals here instead of stdout")
    sync.add_argument(
        "--source-metadata-out",
        metavar="PATH",
        help="write a versioned Mobility Database source-provenance sidecar here",
    )

    discover = sub.add_parser(
        "discover", help="check tracked feed URLs against the Mobility Database for replacements"
    )
    discover.add_argument("--catalog", help="catalog CSV path or URL (default: Mobility Database)")
    discover.add_argument(
        "--expired", action="store_true", help="only check expired feeds (lapsed or stale)"
    )
    discover.add_argument(
        "--stale", action="store_true", help="only check long-dead feeds (expired over a year)"
    )
    discover.add_argument("--out", help="write the report here instead of stdout")
    discover.add_argument(
        "--apply",
        action="store_true",
        help="rewrite static_gtfs_url in registry shards for agencies whose feed moved",
    )
    discover.add_argument(
        "--check-candidates",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="HEAD-check proposed replacement URLs before listing or applying them (default: true)",
    )

    supersessions = sub.add_parser(
        "supersessions",
        help="check tracked feed records against the Mobility Database's own retirements",
    )
    supersessions.add_argument(
        "--catalog", help="catalog CSV path or URL (default: Mobility Database feeds v2)"
    )
    supersessions.add_argument("--out", help="write the report here instead of stdout")
    supersessions.add_argument(
        "--apply",
        action="store_true",
        help="record the retirement (alias_of + feed_status) in the registry shards",
    )

    prune = sub.add_parser(
        "prune", help="report artifact directories whose agency left the registry"
    )
    prune.add_argument(
        "--delete",
        action="store_true",
        help="actually delete the orphaned directories (default: report only)",
    )

    vendors = sub.add_parser("vendors", help="operator view: expiry status aggregated by feed host")
    vendors.add_argument("--rollup", help="scope to a rollup's members (default: all agencies)")
    vendors.add_argument(
        "--quality", action="store_true", help="benchmark data quality by feed host instead"
    )
    vendors.add_argument("--out", help="write the report here instead of stdout")

    vendor_report = sub.add_parser(
        "vendor-report",
        help="markdown/CSV freshness-by-host report for CI step summaries (internal only)",
    )
    vendor_report.add_argument(
        "--format",
        choices=["markdown", "csv"],
        default="markdown",
        help="output format (default: markdown for GitHub Actions step summary)",
    )
    vendor_report.add_argument("--out", help="write the report here instead of stdout")

    vendor_radar = sub.add_parser(
        "vendor-radar",
        help=(
            "standing cross-corpus scan for same-day vendor regressions "
            "(EXP-07: public digest by default, --private for the internal worklist)"
        ),
    )
    vendor_radar.add_argument(
        "--private",
        action="store_true",
        help="emit the private per-vendor worklist (names agencies; do not publish) "
        "instead of the public de-identified digest",
    )
    vendor_radar.add_argument("--out", help="write the report here instead of stdout")

    evidence_packet = sub.add_parser(
        "evidence-packet",
        help="turn one scorecard artifact into a reproducible vendor remediation packet",
    )
    evidence_packet.add_argument("artifact", help="path to a published scorecard artifact JSON")
    evidence_packet.add_argument(
        "--format",
        choices=["json", "markdown"],
        default="json",
        help="output format (default: json)",
    )
    evidence_packet.add_argument("--scorecard-url", help="override the canonical scorecard URL")
    evidence_packet.add_argument("--out", help="write the packet here instead of stdout")

    retest = sub.add_parser(
        "retest",
        help=(
            "score a new export and check it against an evidence packet's acceptance "
            "tests: cleared, still present, or not comparable (#366)"
        ),
    )
    retest.add_argument(
        "packet", help="evidence packet JSON written by `scorecard evidence-packet --format json`"
    )
    retest.add_argument(
        "feed",
        nargs="?",
        help="direct link or local path to the new GTFS Schedule zip (or use --artifact)",
    )
    retest.add_argument(
        "--artifact",
        help=(
            "scorecard JSON the export was already scored into by `scorecard try "
            "--json-out`, to retest instead of scoring FEED; the Action's "
            "evidence-packet input uses this so the validator runs once"
        ),
    )
    retest.add_argument(
        "--country",
        type=_country_arg,
        required=True,
        help=(
            "ISO 3166-1 alpha-2 country the packet's scorecard was scored under; the packet "
            "does not record it, and the validator's country setting changes some checks"
        ),
    )
    retest.add_argument(
        "--name", help="agency name for the scratch scorecard (default: the packet's)"
    )
    retest.add_argument(
        "--date",
        type=dt.date.fromisoformat,
        help="snapshot date to score FEED under (default: today in UTC)",
    )
    retest.add_argument(
        "--large-feed",
        action="store_true",
        help="apply the large-feed ingestion ceilings, as `scorecard try --large-feed` does",
    )
    retest.add_argument("--json-out", help="also write the retest record as JSON to this path")
    retest.add_argument(
        "--markdown-out", help="also write the retest record as Markdown to this path"
    )
    retest.set_defaults(registry_free=True)

    fix_outcomes = sub.add_parser(
        "fix-outcomes",
        help="measure finding resolution time and recurrence from dated artifact history",
    )
    fix_outcomes.add_argument(
        "--format",
        choices=["json", "markdown"],
        default="json",
        help="output format (default: json)",
    )
    fix_outcomes.add_argument(
        "--min-episodes",
        type=int,
        default=1,
        help="minimum episodes per code in Markdown output (default: 1)",
    )
    fix_outcomes.add_argument("--out", help="write the report here instead of stdout")

    dataset = sub.add_parser("dataset", help="build the open covered-set dataset (JSON + CSV)")
    dataset.add_argument("--out", help="write dataset.json (and a sibling .csv) here")

    sensitivity = sub.add_parser(
        "sensitivity",
        help="rubric weight-sensitivity study: grade churn under perturbed weights",
    )
    sensitivity.add_argument(
        "--factor",
        type=float,
        default=0.2,
        help="one-at-a-time weight perturbation, as a fraction (default 0.2 = ±20%%)",
    )
    sensitivity.add_argument(
        "--out", help="write the study here (default: data/artifacts/sensitivity.json)"
    )

    ntd = sub.add_parser("ntd", help="NTD GTFS-readiness portfolio summary")
    ntd.add_argument("--state", help="scope to one state (default: all agencies)")
    ntd.add_argument("--out", help="write the summary here instead of stdout")

    crosswalk = sub.add_parser(
        "ntd-crosswalk", help="populate agency NTD IDs from the Transitland Atlas (by feed URL)"
    )
    crosswalk.add_argument(
        "--apply", action="store_true", help="write matched ntd_id values into registry shards"
    )

    ridership = sub.add_parser(
        "ntd-ridership", help="weight feed quality by NTD annual ridership (rider-trips)"
    )
    ridership.add_argument(
        "--csv",
        help="NTD ridership CSV (default: data/ntd-ridership.csv if present)",
    )
    ridership.add_argument(
        "--fetch",
        action="store_true",
        help="fetch the latest NTD annual ridership from data.transportation.gov first",
    )

    shards = sub.add_parser("shards", help="emit a JSON fan-out plan for CI")
    shards.add_argument("--count", type=int, default=4, help="number of shards")

    publish_artifacts = sub.add_parser(
        "publish-artifacts",
        help="publish a tree to S3, uploading only objects whose content changed",
    )
    publish_artifacts.add_argument(
        "--root", type=Path, required=True, help="local directory to publish"
    )
    publish_artifacts.add_argument("--bucket", required=True, help="destination S3 bucket")
    publish_artifacts.add_argument(
        "--prefix", required=True, help="destination key prefix, e.g. data/artifacts"
    )
    publish_artifacts.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="glob of paths under --root never to publish (repeatable)",
    )
    publish_artifacts.add_argument(
        "--cache-control", help="Cache-Control header to set on every uploaded object"
    )
    publish_artifacts.add_argument(
        "--retirement-manifest",
        type=Path,
        help=(
            "validated local manifest of retired agency ids whose mutable current "
            "artifacts must be deleted; dated history is never deleted"
        ),
    )
    publish_artifacts.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_PUBLISH_WORKERS,
        help=f"parallel hash/upload workers (maximum {MAX_PUBLISH_WORKERS})",
    )

    activation_targets = sub.add_parser(
        "activation-targets",
        help="validate a bounded manual agency selection against the registry",
    )
    activation_targets.add_argument(
        "--ids",
        required=True,
        help="agency ids separated by commas, spaces, or newlines (maximum 25)",
    )
    activation_targets.add_argument(
        "--out",
        type=Path,
        help="write one validated agency id per line instead of stdout",
    )
    activation_hydrate = sub.add_parser(
        "activation-hydrate",
        help="hydrate the exact authoritative current corpus for targeted activation",
    )
    activation_hydrate.add_argument("--bucket", required=True, help="authoritative S3 bucket")
    activation_hydrate.add_argument(
        "--targets-file",
        required=True,
        type=Path,
        help="validated file with one selected registry id per line",
    )
    activation_hydrate.add_argument(
        "--index-before-out",
        required=True,
        type=Path,
        help="preserve the exact captured index bytes here for merge and comparison",
    )
    activation_hydrate.add_argument(
        "--etag-out",
        required=True,
        type=Path,
        help="write the captured index ETag here for optimistic publication guards",
    )
    activation_hydrate.add_argument(
        "--workers",
        type=int,
        default=16,
        help="bounded concurrent exact S3 reads (default 16; maximum 32)",
    )

    run_summary = sub.add_parser(
        "run-summary",
        help="build/merge per-shard pipeline run-health summaries for /status/ (FIX-11)",
    )
    run_summary_sub = run_summary.add_subparsers(dest="run_summary_cmd", required=True)
    rs_build = run_summary_sub.add_parser(
        "build", help="turn one shard's --outcome-out ndjson log into its run-summary.json"
    )
    rs_build.add_argument("--shard", required=True, help="shard id (e.g. the matrix job index)")
    rs_build.add_argument(
        "--outcomes",
        required=True,
        help="ndjson outcome log written by `scorecard run --outcome-out`",
    )
    rs_build.add_argument(
        "--started",
        required=True,
        type=dt.datetime.fromisoformat,
        help="ISO 8601 shard start time",
    )
    rs_build.add_argument("--out", required=True, help="write this shard's run-summary.json here")
    rs_merge = run_summary_sub.add_parser(
        "merge", help="merge every shard's run-summary.json into data/artifacts/run/latest.json"
    )
    rs_merge.add_argument("summaries", nargs="+", help="paths to shard run-summary.json files")
    rs_merge.add_argument("--out", required=True, help="write the merged run summary here")
    rs_merge.add_argument(
        "--expected-shards",
        type=int,
        default=None,
        help=(
            "how many shards the run planned. A shard whose runner died uploads no "
            "summary at all, so without this the merge cannot tell a whole shard's "
            "worth of missing feed records from a smaller run, and /status/ reports "
            "the day as complete."
        ),
    )

    alerts = sub.add_parser("alerts", help="build the expiry/regression alert digest")
    alerts.add_argument(
        "--date", type=dt.date.fromisoformat, default=utc_today(), help="as-of date (UTC)"
    )
    alerts.add_argument("--expiry-days", type=int, default=60, help="warn within this many days")
    alerts.add_argument("--out", help="write the digest here instead of stdout")

    trend = sub.add_parser(
        "trend",
        help=(
            "read a private history written by `try --history` as a trend, with the "
            "alerts `scorecard alerts` would raise (#362)"
        ),
    )
    trend.add_argument(
        "--history", required=True, metavar="DIR", help="the directory given to `try --history`"
    )
    trend.add_argument(
        "--feed",
        action="append",
        metavar="NAME",
        help="only this feed's history (its folder name under DIR); repeat for more",
    )
    trend.add_argument(
        "--format",
        choices=["text", "markdown", "html"],
        default="text",
        help="output format (default: text)",
    )
    trend.add_argument(
        "--expiry-days",
        type=int,
        default=60,
        help="warn within this many days, as `scorecard alerts` does (default: 60)",
    )
    trend.add_argument("--out", help="write the trend here instead of stdout")
    trend.set_defaults(registry_free=True)

    notify = sub.add_parser("notify", help="build per-subscriber feed-health emails")
    notify.add_argument("--subscriptions", help="path to subscriptions.yaml")
    notify.add_argument(
        "--table",
        help="read subscribers from this DynamoDB table instead of YAML "
        "(or set SUBSCRIPTIONS_TABLE); the private opt-in store",
    )
    notify.add_argument(
        "--date", type=dt.date.fromisoformat, default=utc_today(), help="as-of date (UTC)"
    )
    notify.add_argument("--expiry-days", type=int, default=60, help="warn within this many days")
    notify.add_argument(
        "--send", action="store_true", help="send via SES (needs --from or SES_FROM)"
    )
    notify.add_argument("--from", dest="sender", help="verified SES sender address")

    portfolio = sub.add_parser(
        "portfolio-digest", help="build the weekly cohort digest for a program liaison"
    )
    portfolio.add_argument("--rollup", help="scope to one rollup id (default: every rollup)")
    portfolio.add_argument(
        "--date", type=dt.date.fromisoformat, default=utc_today(), help="as-of date (UTC)"
    )
    portfolio.add_argument("--out", help="write the digest here instead of stdout")
    portfolio.add_argument(
        "--save",
        action="store_true",
        help="persist this run as the new weekly baseline (default: preview only, "
        "so a re-run never silently consumes a week's movement)",
    )

    coverage = sub.add_parser(
        "coverage-check",
        help="weekly advisory: warn if plain-language coverage dropped (FIX-08)",
    )
    coverage.add_argument(
        "--date", type=dt.date.fromisoformat, default=utc_today(), help="as-of date (UTC)"
    )
    coverage.add_argument(
        "--save",
        action="store_true",
        help="persist this run's coverage as the new baseline (default: preview only)",
    )

    sub.add_parser("rollups", help="publish portfolio rollup artifacts")
    campaign = sub.add_parser(
        "campaign", help="build a bounded, fix-themed support campaign for a rollup"
    )
    campaign.add_argument("--rollup", required=True, help="configured rollup id")
    campaign.add_argument(
        "--kind",
        required=True,
        choices=["calendar-renewal", "accessibility-fields", "rider-information"],
        help="campaign theme",
    )
    campaign.add_argument(
        "--format",
        choices=["json", "markdown"],
        default="json",
        help="output format (default: json)",
    )
    campaign.add_argument(
        "--date", type=dt.date.fromisoformat, default=utc_today(), help="baseline date (UTC)"
    )
    campaign.add_argument("--out", help="write the campaign here instead of stdout")
    sub.add_parser("reindex", help="rebuild index.json from artifacts on disk")
    backfill = sub.add_parser(
        "backfill-index-history",
        help="restore index.json rows from a local mirror of the stored dated records",
    )
    backfill.add_argument(
        "--mirror", required=True, help="local copy of data/artifacts dated files"
    )
    backfill.add_argument("--index", help="index.json to update (default: the artifacts dir)")
    backfill.add_argument("--write", action="store_true", help="write the index (default: dry run)")
    rescore_hist = sub.add_parser(
        "rescore-history",
        help="rescore stored earlier-rubric records under the current rubric, offline",
    )
    rescore_hist.add_argument("--mirror", required=True, help="local copy of the dated records")
    rescore_hist.add_argument("--index", help="index.json naming the feed records and their tails")
    rescore_hist.add_argument("--out", help="output path (default: beside the index)")
    sub.add_parser("render-site", help="generate crawlable static HTML pages, sitemap, robots")
    sub.add_parser(
        "render-constants",
        help="regenerate web/src/generated/constants.js from the Python definitions",
    )
    render_measure = sub.add_parser(
        "render-measure",
        help=(
            "write web/src/measure.js with the POSTHOG_KEY from the environment and the "
            "GA4 id from site-seo.json (deploy only)"
        ),
    )
    render_measure.add_argument(
        "--out",
        required=True,
        help="where to write the rendered shim, e.g. ../_site/src/measure.js",
    )

    report = sub.add_parser(
        "report",
        help="render one agency's scorecard as a self-contained board-ready HTML report",
    )
    report.add_argument("--agency", required=True, help="agency id, e.g. unitrans")
    report.add_argument(
        "--brand",
        type=Path,
        default=None,
        help="brand YAML (name, optional logo path, optional #rrggbb accent) for the cover",
    )
    report.add_argument(
        "--out",
        type=Path,
        default=None,
        help="output path (default: <agency>-board-report.html in the current directory)",
    )

    bundle = sub.add_parser(
        "bundle",
        help="render a program's branded board reports for a cohort as one zip",
    )
    bundle.add_argument("--request", required=True, type=Path, help="request JSON (see bundle.py)")
    bundle.add_argument("--out", type=Path, default=None, help="zip to write")
    bundle.add_argument("--manifest", type=Path, default=None, help="also write the manifest here")
    bundle.add_argument(
        "--plan",
        type=Path,
        default=None,
        help="write the build plan (ids to fetch, ids refused) and stop; renders nothing",
    )
    bundle.add_argument(
        "--max-agencies",
        type=int,
        default=None,
        metavar="N",
        help="hold the cohort to what the order was sold with (setup route stores it)",
    )
    bundle_sample = sub.add_parser(
        "bundle-sample",
        help="render the on-site sample of a Program Report Bundle cover (web/bundle/sample/)",
    )
    bundle_sample.add_argument(
        "--out",
        type=Path,
        default=None,
        help="output path (default: web/bundle/sample/index.html at the repo root)",
    )

    bundle_email = sub.add_parser(
        "bundle-email", help="render or send the delivery email for a built program bundle"
    )
    bundle_email.add_argument("--request", required=True, type=Path)
    bundle_email.add_argument("--manifest", required=True, type=Path)
    bundle_email.add_argument("--download-url", required=True)
    bundle_email.add_argument("--expires-on", required=True, help="ISO date the link stops working")
    bundle_email.add_argument(
        "--out", type=Path, default=None, help="write the rendered email here"
    )
    bundle_email.add_argument("--send", action="store_true", help="send through SES (needs boto3)")
    bundle_email.add_argument("--from", dest="sender", default="", help="verified SES sender")
    bundle_email.add_argument(
        "--promised-by",
        default="",
        help="the date this order was committed to at checkout, as the buyer was told it",
    )

    program_refunds = sub.add_parser(
        "program-refunds",
        help="list paid program orders past the delivery promise (reads DynamoDB; refunds nothing)",
    )
    program_refunds.add_argument(
        "--table", default="gtfs-scorecard-program-bundles", help="DynamoDB table of capabilities"
    )
    program_refunds.add_argument("--bucket", required=True, help="artifacts bucket to check")
    program_refunds.add_argument("--region", default="us-west-2")
    program_refunds.add_argument("--json", action="store_true", help="machine-readable output")

    backfill = sub.add_parser(
        "backfill-state", help="fill missing agency state from the Mobility Database catalog"
    )
    backfill.add_argument("--catalog", help="catalog CSV path or URL (default: Mobility Database)")
    backfill.add_argument("--apply", action="store_true", help="write state into registry shards")

    lint = sub.add_parser("lint", help="check the agency registry for hygiene issues")
    lint.add_argument(
        "--strict",
        action="store_true",
        help=(
            "exit non-zero for feed-descriptor names or duplicate canonical feed identity (for CI)"
        ),
    )

    license_audit = sub.add_parser(
        "license-audit",
        help="count registry records by the license their license_note names (report only)",
    )
    license_audit.add_argument("--json", action="store_true", help="print the report as JSON")

    license_lint = sub.add_parser(
        "license-lint",
        help=(
            "report records with no structured license block or an inconsistent one "
            "(advisory only; changes nothing about admission)"
        ),
    )
    license_lint.add_argument("--json", action="store_true", help="print the report as JSON")
    license_lint.add_argument(
        "--all", action="store_true", help="also list every record that has no block yet"
    )

    license_migrate = sub.add_parser(
        "license-migrate",
        help=(
            "propose structured license blocks from license notes; a dry run unless --apply "
            "is given"
        ),
    )
    license_migrate.add_argument("--json", action="store_true", help="print the report as JSON")
    license_migrate.add_argument(
        "--apply",
        action="store_true",
        help="write the proposed blocks into the registry shards (default: a dry run)",
    )

    identity = sub.add_parser(
        "identity", help="report feed records, canonical feeds, organizations, and aliases"
    )
    identity.add_argument("--out", help="write the identity ledger JSON here")

    sweep = sub.add_parser(
        "freshness-sweep",
        help="recompute freshness/expiry from the last score without re-fetching",
    )
    sweep.add_argument(
        "--date", type=dt.date.fromisoformat, default=utc_today(), help="sweep as-of date (UTC)"
    )
    sweep.add_argument(
        "--apply", action="store_true", help="publish refreshed artifacts (default: report only)"
    )
    sweep.add_argument(
        "--changed-out",
        help="write ids whose artifacts were refreshed (one per line)",
    )
    sweep.add_argument(
        "--budget-seconds",
        type=_positive_int,
        default=None,
        help="start no agency once this many seconds have passed; the rest keep their last "
        "record and are named in the log (default: no budget)",
    )

    liveness = sub.add_parser(
        "liveness",
        help="conditionally check feeds for change/outage without a full score",
    )
    liveness.add_argument(
        "--apply", action="store_true", help="persist liveness state (default: report only)"
    )
    liveness.add_argument(
        "--timeout", type=float, default=30.0, help="per-feed request timeout in seconds"
    )
    liveness.add_argument(
        "--changed-out",
        dest="changed_out",
        help="write the ids of changed/recovered feeds here (one per line) to re-score",
    )
    liveness.add_argument(
        "--only", help="check only the feed ids listed in this file (one per line)"
    )
    liveness.add_argument(
        "--workers",
        type=_positive_int,
        default=1,
        help="hosts checked at the same time; never more than one request per host (default: 1)",
    )
    liveness.add_argument(
        "--baseline-out",
        dest="baseline_out",
        help="write the liveness state as it was before this sweep here",
    )

    rescore = sub.add_parser(
        "rescore",
        help="re-score a list of feeds a few at a time within a deadline (intraday refresh)",
    )
    rescore.add_argument(
        "--ids", required=True, help="feed ids to re-score, one per line (missing or empty: none)"
    )
    rescore.add_argument(
        "--workers",
        type=_positive_int,
        default=1,
        help="feeds in flight at once; they take turns validating and scoring (default: 1)",
    )
    rescore.add_argument(
        "--started-epoch",
        type=int,
        required=True,
        help="when the job began, in Unix seconds; the budget is measured from here",
    )
    rescore.add_argument(
        "--budget-seconds",
        type=_positive_int,
        required=True,
        help="start no feed once this many seconds have passed since --started-epoch",
    )
    rescore.add_argument(
        "--heavy-lock",
        type=Path,
        help="lock file the runs take turns on for validating and scoring",
    )
    rescore.add_argument(
        "--liveness-baseline",
        type=Path,
        help="put deferred feeds' liveness records back from this pre-sweep state file",
    )
    rescore.add_argument("--deferred-out", type=Path, help="write deferred feed ids here")

    cadence = sub.add_parser(
        "cadence",
        help="list the feeds due for a liveness check this cycle, by tier",
    )
    cadence.add_argument(
        "--at", type=int, help="hour of day 0-23 for the cycle (default: now, UTC)"
    )
    cadence.add_argument("--out", help="write due feed ids here (one per line)")

    rthealth = sub.add_parser(
        "rt-health",
        help="sample realtime feeds and append an uptime/freshness observation",
    )
    rthealth.add_argument("--agency", help="one agency id (default: all)")
    rthealth.add_argument("--samples", type=int, default=2, help="samples per feed this run")
    rthealth.add_argument(
        "--interval", type=int, default=30, help="seconds between samples (polling etiquette)"
    )

    rtarchive = sub.add_parser(
        "rt-archive",
        help="high-cadence realtime archiving session for one agency (ADR 0012)",
    )
    rtarchive.add_argument("--agency", required=True, help="agency id")
    rtarchive.add_argument(
        "--duration", type=int, default=600, help="session length in seconds (default: 600)"
    )
    rtarchive.add_argument(
        "--interval", type=int, default=20, help="seconds between polls (spec cadence)"
    )

    feedapi = sub.add_parser(
        "feedapi",
        help="inspect a feed's Mobility Feed API dataset and validation summary",
    )
    feedapi.add_argument("feed_id", help="Feed API id (e.g. mdb-1234) or a bare mdb id")
    feedapi.add_argument(
        "--token",
        help="Feed API bearer token (default: MOBILITY_FEED_API_TOKEN env var)",
    )

    canary = sub.add_parser(
        "canary",
        help="shadow-score a candidate validator version and write an impact report (FIX-06)",
    )
    canary.add_argument(
        "--candidate-version",
        required=True,
        help="gtfs-validator version to shadow-score against the pinned one, e.g. 8.1.0",
    )
    canary.add_argument(
        "--candidate-sha256",
        required=True,
        help=(
            "SHA-256 of the candidate's gtfs-validator-<version>-cli.jar. The jar is run "
            "only if its bytes match; get the digest from the release page and check it "
            "against your own download (see VALIDATOR_JAR_SHA256 in validate.py)"
        ),
    )
    canary.add_argument(
        "--sample-size",
        type=int,
        default=100,
        help="how many agencies to dual-score (deterministic stratified sample)",
    )
    canary.add_argument("--seed", type=int, default=0, help="rotate the deterministic sample")
    canary.add_argument(
        "--out",
        help="directory for the Markdown + JSON impact report (default: data/canary)",
    )
    canary.add_argument(
        "--date",
        type=dt.date.fromisoformat,
        default=utc_today(),
        help="snapshot date to fetch/score (default: today in UTC)",
    )

    reproduce = sub.add_parser(
        "reproduce",
        help=(
            "re-derive a published grade from the archived raw feed bytes and diff it "
            "against the published artifact (FIX-02)"
        ),
    )
    reproduce.add_argument("agency", help="agency id, e.g. unitrans")
    reproduce.add_argument("date", help="published snapshot date, YYYY-MM-DD")

    explain = sub.add_parser(
        "explain",
        help=(
            "print the deduction-by-deduction arithmetic behind a published artifact's "
            "grade, reading the artifact only (#364)"
        ),
    )
    explain.add_argument("artifact", help="path to a scorecard artifact JSON file")
    explain.add_argument(
        "--format",
        choices=("text", "markdown", "json"),
        default="text",
        help="output format (default: text)",
    )
    explain.set_defaults(registry_free=True)

    return parser
