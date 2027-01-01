"""Tests for the reproducible corpus empirical study script and committed brief."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "pipeline" / "scripts" / "corpus_empirical_brief.py"
BRIEF_DOC_PATH = REPO_ROOT / "docs" / "research" / "2026-08-07-valid-spec-broken-for-riders.md"


def _load_script_module() -> Any:
    spec = importlib.util.spec_from_file_location("corpus_empirical_brief", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _synthetic_artifact(
    slug: str,
    *,
    errors: int = 0,
    days_until_expiry: int | None = 45,
    horizon_status: str = "within_review_threshold",
    orphan_stops: int = 0,
    stops_wc_pct: float = 100.0,
    trips_wc_pct: float = 100.0,
    has_fares: bool = True,
    fare_free: bool = False,
) -> dict[str, Any]:
    freshness: dict[str, Any]
    if days_until_expiry is None:
        freshness = {"status": "unmeasured", "details": {}}
    else:
        freshness = {
            "status": "measured",
            "details": {
                "days_until_expiry": days_until_expiry,
                "service_horizon_status": horizon_status,
            },
        }
    return {
        "agency": {"id": slug, "name": slug.title()},
        "snapshot_date": "2026-08-07",
        "categories": {
            "correctness": {
                "status": "measured",
                "details": {"instances_by_severity": {"ERROR": errors, "WARNING": 1}},
            },
            "freshness": freshness,
            "completeness": {
                "status": "measured",
                "details": {
                    "accessibility": {
                        "stops_stated_pct": stops_wc_pct,
                        "trips_stated_pct": trips_wc_pct,
                    },
                    "has_fares": has_fares,
                    "fare_free": fare_free,
                },
            },
        },
        "routability": {
            "orphan_stops": orphan_stops,
            "single_stop_trips": 0,
            "findings": [{"code": "scorecard_orphan_stops"}] if orphan_stops > 0 else [],
        },
    }


def test_compute_corpus_brief_over_synthetic_snapshot(tmp_path: Path) -> None:
    mod = _load_script_module()
    records = {
        "clean-feed": _synthetic_artifact("clean-feed"),
        "expired-zero-err": _synthetic_artifact(
            "expired-zero-err",
            days_until_expiry=-10,
            stops_wc_pct=0.0,
            trips_wc_pct=0.0,
            has_fares=False,
        ),
        "short-horizon-rout": _synthetic_artifact(
            "short-horizon-rout",
            days_until_expiry=18,
            orphan_stops=3,
        ),
        "placeholder-horizon": _synthetic_artifact(
            "placeholder-horizon",
            days_until_expiry=9500,
            horizon_status="unusually_distant",
        ),
        "has-validator-error": _synthetic_artifact(
            "has-validator-error",
            errors=4,
            days_until_expiry=-5,
        ),
    }
    (tmp_path / "index.json").write_text(
        json.dumps({"agencies": {slug: {} for slug in records}}),
        encoding="utf-8",
    )
    for slug, payload in records.items():
        agency_dir = tmp_path / slug
        agency_dir.mkdir()
        (agency_dir / "latest.json").write_text(json.dumps(payload), encoding="utf-8")

    loaded = mod.load_snapshot_artifacts(tmp_path)
    stats = mod.compute_corpus_brief(loaded)
    assert stats.total_feeds == 5
    assert stats.correctness_measured == 5
    assert stats.zero_error_feeds == 4
    assert stats.zero_error_expired == 1
    assert stats.zero_error_under_28_days == 1
    assert stats.zero_error_expired_or_under_28 == 2
    assert stats.zero_error_routability_gap == 1
    assert stats.zero_error_zero_wheelchair == 1
    assert stats.zero_error_missing_fares == 1
    assert stats.zero_error_any_four_gaps == 2
    assert stats.horizon_counts["unusually_distant"] == 1
    assert mod.main(["--artifacts-root", str(tmp_path), "--json"]) == 0


def test_committed_research_brief_matches_corpus_snapshot() -> None:
    mod = _load_script_module()
    assert BRIEF_DOC_PATH.is_file()
    rc = mod.main(["--check-doc", str(BRIEF_DOC_PATH)])
    assert rc == 0
