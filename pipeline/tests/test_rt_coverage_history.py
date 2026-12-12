"""Sampled trip coverage read back from dated artifacts.

The properties worth defending: a day with no coverage read is skipped and never
counted as zero, and the summary's sums can be checked by hand.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scorecard_pipeline.rt_coverage_history import (
    CoverageDay,
    coverage_day,
    coverage_series,
    summarize,
)


def _artifact(date: str, scheduled: Any, covered: Any) -> dict[str, Any]:
    return {
        "snapshot_date": date,
        "categories": {
            "realtime": {
                "details": {"scheduled_trips_in_window": scheduled, "covered_trips": covered}
            }
        },
    }


def test_a_day_with_a_read_reports_its_counts() -> None:
    day = coverage_day(_artifact("2026-06-12", 22, 16))
    assert day == CoverageDay("2026-06-12", 22, 16)
    assert day is not None
    assert day.uncovered == 6
    assert day.pct == 72.7


def test_a_day_without_a_read_is_skipped_not_zero() -> None:
    assert coverage_day({"snapshot_date": "2026-06-12", "categories": {}}) is None
    assert coverage_day(_artifact("2026-06-12", None, None)) is None
    assert coverage_day(_artifact("2026-06-12", 0, 0)) is None
    assert coverage_day(_artifact("2026-06-12", 5, 9)) is None
    assert coverage_day(_artifact("2026-06-12", True, True)) is None
    assert coverage_day({"categories": _artifact("x", 5, 4)["categories"]}) is None


def test_series_reads_only_dated_artifacts(tmp_path: Path) -> None:
    (tmp_path / "2026-06-12.json").write_text(json.dumps(_artifact("2026-06-12", 22, 16)))
    (tmp_path / "2026-06-13.json").write_text(json.dumps(_artifact("2026-06-13", 8, 8)))
    (tmp_path / "2026-06-14.json").write_text(json.dumps({"snapshot_date": "2026-06-14"}))
    (tmp_path / "2026-06-15.json").write_text("{not json")
    (tmp_path / "2026-06-16.json").write_text("[]")
    (tmp_path / "latest.json").write_text(json.dumps(_artifact("2026-06-13", 8, 8)))
    assert [day.date for day in coverage_series(tmp_path)] == ["2026-06-12", "2026-06-13"]


def test_summary_sums_can_be_checked_by_hand() -> None:
    days = [
        CoverageDay("2026-06-12", 22, 16),
        CoverageDay("2026-06-13", 8, 8),
        CoverageDay("2026-06-14", 8, 5),
    ]
    summary = summarize(days)
    assert summary == {
        "days_with_a_read": 3,
        "first_date": "2026-06-12",
        "last_date": "2026-06-14",
        "days_below_full_coverage": 2,
        "median_coverage_pct": 72.7,
        "lowest_coverage_pct": 62.5,
        "median_trips_in_window": 8,
        "trips_sampled": 38,
        "trips_uncovered": 9,
    }


def test_empty_series_has_no_summary() -> None:
    assert summarize([]) is None
