#!/usr/bin/env python3
"""Reproducible empirical summary over the committed GTFS Scorecard snapshot.

Computes the "Valid Spec, Rider-Facing Gaps" and service-horizon distributions
from ``data/artifacts/index.json`` and ``data/artifacts/<id>/latest.json`` with
zero network calls. By design, this script aggregates feed-level structural
conditions across the corpus without ranking agencies or inferring vendors.

Usage (from ``pipeline/``):

    uv run python scripts/corpus_empirical_brief.py
    uv run python scripts/corpus_empirical_brief.py --json
    uv run python scripts/corpus_empirical_brief.py \
        --check-doc ../docs/research/2026-08-07-valid-spec-broken-for-riders.md
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ARTIFACTS_ROOT = REPO_ROOT / "data" / "artifacts"
DEFAULT_DOC_PATH = REPO_ROOT / "docs" / "research" / "2026-08-07-valid-spec-broken-for-riders.md"

HORIZON_BUCKETS = (
    "days_28_plus",
    "days_14_27",
    "days_1_13",
    "expired",
    "unusually_distant",
    "unmeasured",
)


@dataclass(frozen=True)
class CorpusBriefStats:
    """Aggregated feed-level counts for the empirical practitioner brief."""

    snapshot_date: str
    total_feeds: int
    correctness_measured: int
    zero_error_feeds: int
    zero_error_expired: int
    zero_error_under_28_days: int
    zero_error_expired_or_under_28: int
    zero_error_routability_gap: int
    zero_error_calendar_or_routability: int
    zero_error_zero_wheelchair: int
    zero_error_missing_fares: int
    zero_error_any_four_gaps: int
    freshness_measured: int
    horizon_counts: dict[str, int]
    zero_error_horizon_counts: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        """Serialize counts and derived percentages to a JSON-ready mapping."""
        return {
            "snapshot_date": self.snapshot_date,
            "total_feeds": self.total_feeds,
            "correctness_measured": self.correctness_measured,
            "zero_error_feeds": self.zero_error_feeds,
            "zero_error_share_pct": _pct(self.zero_error_feeds, self.correctness_measured),
            "among_zero_error": {
                "expired": _count_and_pct(self.zero_error_expired, self.zero_error_feeds),
                "under_28_days": _count_and_pct(
                    self.zero_error_under_28_days, self.zero_error_feeds
                ),
                "expired_or_under_28_days": _count_and_pct(
                    self.zero_error_expired_or_under_28, self.zero_error_feeds
                ),
                "routability_gap": _count_and_pct(
                    self.zero_error_routability_gap, self.zero_error_feeds
                ),
                "calendar_or_routability_gap": _count_and_pct(
                    self.zero_error_calendar_or_routability, self.zero_error_feeds
                ),
                "zero_stated_wheelchair": _count_and_pct(
                    self.zero_error_zero_wheelchair, self.zero_error_feeds
                ),
                "missing_fares_not_fare_free": _count_and_pct(
                    self.zero_error_missing_fares, self.zero_error_feeds
                ),
                "any_four_primary_gaps": _count_and_pct(
                    self.zero_error_any_four_gaps, self.zero_error_feeds
                ),
            },
            "freshness_measured": self.freshness_measured,
            "horizon_counts": dict(self.horizon_counts),
            "zero_error_horizon_counts": dict(self.zero_error_horizon_counts),
        }


def _pct(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator * 100.0) / denominator, 1)


def _count_and_pct(numerator: int, denominator: int) -> dict[str, int | float]:
    return {"count": numerator, "pct": _pct(numerator, denominator)}


def _int_or_zero(value: Any) -> int:
    if isinstance(value, bool):
        return 0
    if isinstance(value, int):
        return value
    return 0


def _float_or_zero(value: Any) -> float:
    if isinstance(value, bool):
        return 0.0
    if isinstance(value, (int, float)):
        return float(value)
    return 0.0


def is_zero_validator_error(artifact: dict[str, Any]) -> bool | None:
    """Return True when correctness is measured with zero ERROR notices, None if unmeasured."""
    categories = artifact.get("categories")
    if not isinstance(categories, dict):
        return None
    correctness = categories.get("correctness")
    if not isinstance(correctness, dict) or correctness.get("status") != "measured":
        return None
    details = correctness.get("details")
    sev = details.get("instances_by_severity") if isinstance(details, dict) else None
    errors = _int_or_zero(sev.get("ERROR")) if isinstance(sev, dict) else 0
    return errors == 0


def classify_horizon(artifact: dict[str, Any]) -> str:
    """Classify a feed's measured service horizon into one mutually exclusive bucket."""
    categories = artifact.get("categories")
    freshness = categories.get("freshness") if isinstance(categories, dict) else None
    if not isinstance(freshness, dict) or freshness.get("status") != "measured":
        return "unmeasured"
    details = freshness.get("details")
    if not isinstance(details, dict):
        return "unmeasured"
    if details.get("service_horizon_status") == "unusually_distant":
        return "unusually_distant"
    days = details.get("days_until_expiry")
    if not isinstance(days, int) or isinstance(days, bool):
        return "unmeasured"
    if days <= 0:
        return "expired"
    if days < 14:
        return "days_1_13"
    if days < 28:
        return "days_14_27"
    return "days_28_plus"


def has_routability_gap(artifact: dict[str, Any]) -> bool:
    """Return True when graph routability flags orphan stops or single-stop trips."""
    routability = artifact.get("routability")
    if not isinstance(routability, dict):
        return False
    findings = routability.get("findings")
    if isinstance(findings, list) and len(findings) > 0:
        return True
    return (
        _int_or_zero(routability.get("orphan_stops")) > 0
        or _int_or_zero(routability.get("single_stop_trips")) > 0
    )


def has_zero_stated_wheelchair(artifact: dict[str, Any]) -> bool:
    """Return True when completeness is measured and 0% of stops and trips state accessibility."""
    categories = artifact.get("categories")
    completeness = categories.get("completeness") if isinstance(categories, dict) else None
    if not isinstance(completeness, dict) or completeness.get("status") != "measured":
        return False
    details = completeness.get("details")
    if not isinstance(details, dict):
        return False
    access = details.get("accessibility")
    access_map = access if isinstance(access, dict) else {}
    stops_pct = _float_or_zero(
        access_map.get("stops_stated_pct", details.get("wheelchair_boarding_pct", 0.0))
    )
    trips_pct = _float_or_zero(
        access_map.get("trips_stated_pct", details.get("wheelchair_accessible_pct", 0.0))
    )
    return stops_pct == 0.0 and trips_pct == 0.0


def has_missing_fares(artifact: dict[str, Any]) -> bool:
    """Return True when completeness is measured, not fare-free, and no fare data is published."""
    categories = artifact.get("categories")
    completeness = categories.get("completeness") if isinstance(categories, dict) else None
    if not isinstance(completeness, dict) or completeness.get("status") != "measured":
        return False
    details = completeness.get("details")
    if not isinstance(details, dict) or bool(details.get("fare_free")):
        return False
    return not bool(details.get("has_fares"))


def load_snapshot_artifacts(artifacts_root: Path) -> list[dict[str, Any]]:
    """Load ``latest.json`` for every agency listed in ``index.json`` in slug order."""
    index_path = artifacts_root / "index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    agencies = index.get("agencies")
    if not isinstance(agencies, dict):
        raise ValueError(f"{index_path} does not contain an agencies mapping")
    loaded: list[dict[str, Any]] = []
    for slug in sorted(agencies):
        latest_path = artifacts_root / slug / "latest.json"
        if latest_path.is_file():
            loaded.append(json.loads(latest_path.read_text(encoding="utf-8")))
    return loaded


def _dominant_snapshot_date(artifacts: list[dict[str, Any]]) -> str:
    dates = [
        str(a.get("snapshot_date"))
        for a in artifacts
        if isinstance(a.get("snapshot_date"), str) and a.get("snapshot_date")
    ]
    if not dates:
        return "unknown"
    return max(dates)


def compute_corpus_brief(artifacts: list[dict[str, Any]]) -> CorpusBriefStats:
    """Aggregate empirical counts across a loaded list of scorecard artifacts."""
    all_horizons: Counter[str] = Counter()
    zero_horizons: Counter[str] = Counter()
    correctness_measured = 0
    zero_error: list[dict[str, Any]] = []

    for artifact in artifacts:
        horizon = classify_horizon(artifact)
        all_horizons[horizon] += 1
        zero_flag = is_zero_validator_error(artifact)
        if zero_flag is not None:
            correctness_measured += 1
        if zero_flag is True:
            zero_error.append(artifact)
            zero_horizons[horizon] += 1

    return _summarize_zero_error(
        artifacts=artifacts,
        correctness_measured=correctness_measured,
        zero_error=zero_error,
        all_horizons=all_horizons,
        zero_horizons=zero_horizons,
    )


def _summarize_zero_error(
    *,
    artifacts: list[dict[str, Any]],
    correctness_measured: int,
    zero_error: list[dict[str, Any]],
    all_horizons: Counter[str],
    zero_horizons: Counter[str],
) -> CorpusBriefStats:
    z_exp = zero_horizons["expired"]
    z_u28 = zero_horizons["days_1_13"] + zero_horizons["days_14_27"]
    z_rout = sum(1 for a in zero_error if has_routability_gap(a))
    z_wc = sum(1 for a in zero_error if has_zero_stated_wheelchair(a))
    z_fare = sum(1 for a in zero_error if has_missing_fares(a))
    z_cal_or_rout = sum(
        1
        for a in zero_error
        if classify_horizon(a) in {"expired", "days_1_13", "days_14_27"} or has_routability_gap(a)
    )
    z_any4 = sum(
        1
        for a in zero_error
        if classify_horizon(a) in {"expired", "days_1_13", "days_14_27"}
        or has_routability_gap(a)
        or has_zero_stated_wheelchair(a)
    )
    freshness_measured = len(artifacts) - all_horizons["unmeasured"]
    return CorpusBriefStats(
        snapshot_date=_dominant_snapshot_date(artifacts),
        total_feeds=len(artifacts),
        correctness_measured=correctness_measured,
        zero_error_feeds=len(zero_error),
        zero_error_expired=z_exp,
        zero_error_under_28_days=z_u28,
        zero_error_expired_or_under_28=z_exp + z_u28,
        zero_error_routability_gap=z_rout,
        zero_error_calendar_or_routability=z_cal_or_rout,
        zero_error_zero_wheelchair=z_wc,
        zero_error_missing_fares=z_fare,
        zero_error_any_four_gaps=z_any4,
        freshness_measured=freshness_measured,
        horizon_counts={bucket: all_horizons[bucket] for bucket in HORIZON_BUCKETS},
        zero_error_horizon_counts={bucket: zero_horizons[bucket] for bucket in HORIZON_BUCKETS},
    )


def _table_row(label: str, count: int, denom: int) -> str:
    return f"| {label} | {count:,} | {_pct(count, denom):.1f}% |"


def _cell_pair(count: int, denom: int) -> str:
    return f"| {count:,} | {_pct(count, denom):.1f}% |"


def render_markdown_tables(stats: CorpusBriefStats) -> str:
    """Render Markdown summary tables for direct verification or inclusion."""
    z_total = stats.zero_error_feeds
    f_total = stats.freshness_measured
    h = stats.horizon_counts
    zero_share = _pct(stats.zero_error_feeds, stats.correctness_measured)
    lines = [
        f"Snapshot date: `{stats.snapshot_date}` ({stats.total_feeds:,} scored feeds; "
        f"{stats.zero_error_feeds:,} / {stats.correctness_measured:,}, or "
        f"{zero_share:.1f}%, have zero validator errors).",
        "",
        "### Table 1: Rider-facing gaps among feeds with zero validator errors",
        "",
        "| Condition among zero-error feeds | Feeds | Share of zero-error feeds |",
        "| --- | ---: | ---: |",
        f"| Zero `ERROR` notices in MobilityData `gtfs-validator` | {z_total:,} | 100.0% |",
        _table_row(
            "Service calendar already expired (`days_until_expiry <= 0`)",
            stats.zero_error_expired,
            z_total,
        ),
        _table_row(
            "Active calendar covers `1` to `27` days (below 28-day trip-planner bar)",
            stats.zero_error_under_28_days,
            z_total,
        ),
        _table_row(
            "Expired or under 28 days combined",
            stats.zero_error_expired_or_under_28,
            z_total,
        ),
        _table_row(
            "Graph routability defect (orphan stops or single-stop trips)",
            stats.zero_error_routability_gap,
            z_total,
        ),
        _table_row(
            "Calendar horizon gap or routability defect",
            stats.zero_error_calendar_or_routability,
            z_total,
        ),
        _table_row(
            "`0%` stated wheelchair accessibility on both stops and trips",
            stats.zero_error_zero_wheelchair,
            z_total,
        ),
        _table_row(
            "No fare tables published (excluding declared fare-free feeds)",
            stats.zero_error_missing_fares,
            z_total,
        ),
        _table_row(
            "At least one of: expired, `< 28` days, routability defect, or `0%` wheelchair",
            stats.zero_error_any_four_gaps,
            z_total,
        ),
        "",
        "### Table 2: Service-horizon distribution across freshness-measured feeds",
        "",
        "| Service horizon bucket | All measured feeds | Share of measured feeds |",
        "| --- | ---: | ---: |",
        _table_row(
            "`28+` days forward (within review threshold)",
            h["days_28_plus"],
            f_total,
        ),
        _table_row("`14` to `27` days forward", h["days_14_27"], f_total),
        _table_row("`1` to `13` days forward", h["days_1_13"], f_total),
        _table_row("Expired (`<= 0` days remaining)", h["expired"], f_total),
        _table_row(
            "Multi-year placeholder (`unusually_distant`)",
            h["unusually_distant"],
            f_total,
        ),
        f"| Total freshness-measured feeds | {f_total:,} | 100.0% |",
    ]
    return "\n".join(lines)


def check_document_figures(stats: CorpusBriefStats, doc_path: Path) -> list[str]:
    """Verify that the committed research brief quotes exact figures from ``stats``."""
    text = doc_path.read_text(encoding="utf-8")
    z = stats.zero_error_feeds
    f = stats.freshness_measured
    h = stats.horizon_counts
    expected_tokens = [
        f"{stats.total_feeds:,}",
        f"{z:,}",
        f"{_pct(z, stats.correctness_measured):.1f}%",
        _cell_pair(stats.zero_error_expired, z),
        _cell_pair(stats.zero_error_under_28_days, z),
        _cell_pair(stats.zero_error_expired_or_under_28, z),
        _cell_pair(stats.zero_error_routability_gap, z),
        _cell_pair(stats.zero_error_calendar_or_routability, z),
        _cell_pair(stats.zero_error_zero_wheelchair, z),
        _cell_pair(stats.zero_error_missing_fares, z),
        _cell_pair(stats.zero_error_any_four_gaps, z),
        _cell_pair(h["days_28_plus"], f),
        _cell_pair(h["days_14_27"], f),
        _cell_pair(h["days_1_13"], f),
        _cell_pair(h["expired"], f),
        _cell_pair(h["unusually_distant"], f),
    ]
    missing = [token for token in expected_tokens if token not in text]
    if "\u2014" in text:
        missing.append("zero-em-dash style check failed: found U+2014 in research brief")
    return missing


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--artifacts-root",
        type=Path,
        default=DEFAULT_ARTIFACTS_ROOT,
        help="Path to data/artifacts directory containing index.json and <slug>/latest.json",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit machine-readable JSON instead of Markdown tables",
    )
    parser.add_argument(
        "--check-doc",
        type=Path,
        default=None,
        help="Verify that the given research Markdown file matches computed figures",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    artifacts = load_snapshot_artifacts(args.artifacts_root)
    stats = compute_corpus_brief(artifacts)

    if args.check_doc is not None:
        missing = check_document_figures(stats, args.check_doc)
        if missing:
            for item in missing:
                print(f"MISMATCH: {item}", file=sys.stderr)
            return 1
        print(f"OK: {args.check_doc} matches {stats.total_feeds:,} snapshot artifacts.")
        return 0

    if args.as_json:
        print(json.dumps(stats.to_dict(), indent=2, sort_keys=True))
        return 0

    print(render_markdown_tables(stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
