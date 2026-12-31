"""Tests for DISC-07 outreach packet preparation and committed outreach drafts."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "pipeline" / "scripts" / "prepare_pilot_outreach.py"
OUTREACH_DIR = REPO_ROOT / "docs" / "outreach"


def _load_script_module() -> Any:
    spec = importlib.util.spec_from_file_location("prepare_pilot_outreach", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_prepare_pilot_outreach_for_city_of_wasco(tmp_path: Path) -> None:
    mod = _load_script_module()
    out_file = tmp_path / "2026-12-30-pilot-lead-city-of-wasco.md"
    rc = mod.main(
        [
            "--agency",
            "city-of-wasco",
            "--destination",
            "City of Wasco Transit / Caltrans District 6 / Cal-ITP technical-assistance liaison",
            "--prepared-date",
            "2026-12-30",
            "--out",
            str(out_file),
        ]
    )
    assert rc == 0
    rendered = out_file.read_text(encoding="utf-8")
    assert "City of Wasco" in rendered
    assert "e76586afd61a0b881edbbb7170dfb7493d2591a3458d201687bca799598b8852" in rendered
    assert "https://gtfsscorecard.org/check/?agency=city-of-wasco" in rendered
    assert "scorecard_feed_expired" in rendered
    assert "PENDING human maintainer review" in rendered
    assert mod.verify_outreach_file(out_file) == []


def test_committed_outreach_records_pass_disc07_gate() -> None:
    mod = _load_script_module()
    assert OUTREACH_DIR.is_dir()
    problems = mod.verify_outreach_directory(OUTREACH_DIR)
    assert problems == [], f"Outreach DISC-07 verification failed: {problems}"
    expected_files = {
        "2026-12-30-pilot-recruitment-mobilitydata-slack.md",
        "2026-12-30-pilot-lead-city-of-wasco.md",
        "2026-12-30-upstream-portal-tls-waterloo-yamaguchi.md",
    }
    present = {p.name for p in OUTREACH_DIR.glob("*.md")}
    assert expected_files.issubset(present)


def test_verify_outreach_file_flags_missing_metadata_and_em_dash(tmp_path: Path) -> None:
    mod = _load_script_module()
    bad = tmp_path / "bad_name.md"
    bad.write_text("# Missing headers\n\nBody with em dash \u2014 here.\n", encoding="utf-8")
    problems = mod.verify_outreach_file(bad)
    assert len(problems) == 5
