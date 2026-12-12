"""Sampled trip coverage over time, read back from dated artifacts.

The realtime category records, for each daily run, how many trips were scheduled
during the sampling window and how many of them appeared in TripUpdates
(``rt._trip_coverage``). One day's figure says little: the window is about a
minute long and often holds a handful of trips. The dated artifacts already hold
that figure for every day a feed was scored, so the series can be read back
without sampling anything again.

This module only reads. It answers one question for one feed: across the days
that have a coverage read, how often were some scheduled trips missing from
TripUpdates, and how many. It does not say why. A trip can be missing because it
was cancelled and never removed (the rider's "ghost bus"), because the realtime
system uses a different trip_id from the schedule, or because the vehicle had
not logged in yet. Telling those apart needs the trip ids, which the artifact
does not keep.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any

_DATED = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")


@dataclass(frozen=True)
class CoverageDay:
    """One scoring day's sampled trip coverage for one feed."""

    date: str
    scheduled: int
    covered: int

    @property
    def uncovered(self) -> int:
        return self.scheduled - self.covered

    @property
    def pct(self) -> float:
        return round(self.covered / self.scheduled * 100, 1)


def coverage_day(artifact: dict[str, Any]) -> CoverageDay | None:
    """The day's coverage read, or None when the run did not produce one.

    A run with no realtime category, no TripUpdates, or no trips scheduled in
    the window has no coverage figure. It is skipped, never counted as zero.
    """
    realtime = (artifact.get("categories") or {}).get("realtime") or {}
    details = realtime.get("details") or {}
    scheduled = details.get("scheduled_trips_in_window")
    covered = details.get("covered_trips")
    date = artifact.get("snapshot_date")
    if not isinstance(scheduled, int) or not isinstance(covered, int) or not isinstance(date, str):
        return None
    if isinstance(scheduled, bool) or isinstance(covered, bool):
        return None
    if scheduled <= 0 or not 0 <= covered <= scheduled:
        return None
    return CoverageDay(date=date, scheduled=scheduled, covered=covered)


def coverage_series(agency_dir: Path) -> list[CoverageDay]:
    """Every dated artifact in a feed's directory that carries a coverage read."""
    days: list[CoverageDay] = []
    for path in sorted(agency_dir.iterdir()):
        if not _DATED.match(path.name):
            continue
        try:
            artifact = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        day = coverage_day(artifact) if isinstance(artifact, dict) else None
        if day is not None:
            days.append(day)
    return days


def summarize(days: list[CoverageDay]) -> dict[str, Any] | None:
    """Counts a reader can check by hand, or None for an empty series.

    ``trips_sampled`` and ``trips_uncovered`` are sums over days, so a trip that
    runs every day is counted once per day it fell in a window.
    """
    if not days:
        return None
    short = [day for day in days if day.uncovered]
    return {
        "days_with_a_read": len(days),
        "first_date": days[0].date,
        "last_date": days[-1].date,
        "days_below_full_coverage": len(short),
        "median_coverage_pct": round(median(day.pct for day in days), 1),
        "lowest_coverage_pct": min(day.pct for day in days),
        "median_trips_in_window": median(day.scheduled for day in days),
        "trips_sampled": sum(day.scheduled for day in days),
        "trips_uncovered": sum(day.uncovered for day in days),
    }
