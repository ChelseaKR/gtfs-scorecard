"""Print one feed's sampled trip coverage over time from its dated artifacts.

Usage (from pipeline/):

    uv run python scripts/rt_coverage_history.py ../data/artifacts/yolobus

Reads only. See ``scorecard_pipeline.rt_coverage_history`` for what the figures
mean and what they cannot show.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scorecard_pipeline.rt_coverage_history import coverage_series, summarize


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("agency_dir", type=Path, help="a directory of dated artifacts")
    parser.add_argument("--days", action="store_true", help="also print one line per day")
    args = parser.parse_args()
    days = coverage_series(args.agency_dir)
    summary = summarize(days)
    if summary is None:
        print(f"{args.agency_dir}: no dated artifact carries a trip coverage read")
        return 1
    print(json.dumps(summary, indent=2))
    if args.days:
        for day in days:
            print(f"{day.date}  {day.covered:>4} of {day.scheduled:<4} trips  {day.pct:>5}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
