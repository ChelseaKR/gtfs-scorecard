"""Download what the free sample is cut from: three records' recent scorecards.

Usage (from pipeline/):

    uv run python scripts/refresh_history_sample.py --dest ../sample-artifacts

Reads the public site only, through the project's guarded HTTP client. The
caller then runs ``scorecard history-export --artifacts`` over ``--dest`` and
cuts the sample from that export (docs/history-tables.md).
"""

from __future__ import annotations

import argparse
from pathlib import Path

from scorecard_pipeline.history_sample import WINDOW_DAYS, fetch_artifacts
from scorecard_pipeline.net import safe_get

DEFAULT_BASE_URL = "https://gtfsscorecard.org/data/artifacts"


def _get(url: str) -> bytes:
    return safe_get(url, timeout=(10, 60), retries=2)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dest", type=Path, required=True, help="a new or empty directory")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--days", type=int, default=WINDOW_DAYS)
    args = parser.parse_args()
    if args.dest.exists() and any(args.dest.iterdir()):
        parser.error(f"{args.dest} is not empty")
    written = fetch_artifacts(_get, args.base_url, args.dest, days=args.days)
    print(f"wrote {written} dated scorecards under {args.dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
