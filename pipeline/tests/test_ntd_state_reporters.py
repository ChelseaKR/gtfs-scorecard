"""Per-state NTD reporter worklists (/ntd/states/<slug>/#reporters).

The state section regroups the committed national reporter snapshot. The
properties worth defending: the rows publish only when they reproduce the
counts file exactly, the page prints counts and never a reporter's name, and
the CSV carries plain-language statuses, not bare tier codes.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from scorecard_pipeline.ntd import StateFeedRow
from scorecard_pipeline.ntd_coverage import (
    REPORTER_STATUS_LABELS,
    ROWS_NAME,
    SNAPSHOT_NAME,
    TIER_ORDER,
    StateReporter,
    published_reporter_coverage,
    reporter_status,
    state_reporter_counts,
    state_reporter_csv,
    state_reporters,
)
from scorecard_pipeline.render_site import _render_ntd_state_page, _state_reporters_section

# The autouse `isolated_repo_root` fixture points SCORECARD_ROOT at a throwaway
# directory, so the committed files are named by repository path.
_NTD_DIR = Path(__file__).resolve().parents[2] / "data" / "ntd"

_HEADER = "ntd_id,agency_name,doing_business_as,state,reporter_type,match_tier\n"


def _snapshot(tmp_path: Path, by_tier: dict[str, int]) -> Path:
    tiers = dict.fromkeys(TIER_ORDER, 0) | by_tier
    path = tmp_path / "coverage.json"
    path.write_text(
        json.dumps(
            {
                "unit": "ntd_reporters",
                "report_year": "2024",
                "retrieved_utc": "2026-08-15T19:59:28Z",
                "obligated_reporters": sum(tiers.values()),
                "by_tier": tiers,
                "fta_weblinks": {"read": True, "retrieved": "2026-10-23"},
            }
        )
    )
    return path


def _rows(tmp_path: Path, lines: list[str]) -> Path:
    path = tmp_path / "rows.csv"
    path.write_text(_HEADER + "".join(line + "\n" for line in lines))
    return path


_LINES = [
    "1,Alpha Transit,,OH,Full Reporter,registry_name_exact",
    "2,Beta County,Beta Bus,OH,Rural Reporter,ntd_weblink_ntd_id",
    "3,Gamma City,,OH,Reduced Reporter,no_candidate",
    "4,Delta Transit,,ZZ,Rural Reporter,ntd_weblink_ntd_id",
]
_TIERS = {"registry_name_exact": 1, "ntd_weblink_ntd_id": 2, "no_candidate": 1}


def test_rows_group_by_state_when_they_reproduce_the_counts(tmp_path: Path) -> None:
    grouped = state_reporters(_rows(tmp_path, _LINES), _snapshot(tmp_path, _TIERS))
    assert grouped is not None
    # The unknown abbreviation is left out, never grouped under a guessed state.
    assert list(grouped) == ["Ohio"]
    assert [r.name for r in grouped["Ohio"]] == ["Alpha Transit", "Beta County", "Gamma City"]


def test_rows_that_disagree_with_the_counts_publish_nothing(tmp_path: Path) -> None:
    snapshot = _snapshot(tmp_path, _TIERS)
    # One reporter short of the stated population.
    assert state_reporters(_rows(tmp_path, _LINES[:3]), snapshot) is None
    # Right total, wrong tiers.
    moved = [*_LINES[:3], "4,Delta Transit,,ZZ,Rural Reporter,no_candidate"]
    assert state_reporters(_rows(tmp_path, moved), snapshot) is None


def test_missing_rows_or_unreconciled_snapshot_publish_nothing(tmp_path: Path) -> None:
    assert state_reporters(tmp_path / "absent.csv", _snapshot(tmp_path, _TIERS)) is None
    broken = tmp_path / "broken.json"
    broken.write_text("{}")
    assert state_reporters(_rows(tmp_path, _LINES), broken) is None


def test_every_tier_has_a_status_and_a_label() -> None:
    for tier in TIER_ORDER:
        assert reporter_status(tier) in REPORTER_STATUS_LABELS
    assert all("has no feed" not in label.lower() for label in REPORTER_STATUS_LABELS.values())


def _ohio() -> list[StateReporter]:
    return [
        StateReporter("1", "Alpha Transit", "", "Full Reporter", "registry_name_exact"),
        StateReporter("2", "Beta County", "Beta Bus", "Rural Reporter", "ntd_weblink_ntd_id"),
        StateReporter("3", "Gamma City", "", "Reduced Reporter", "no_candidate"),
    ]


def test_counts_cover_every_status_and_type() -> None:
    counts = state_reporter_counts(_ohio())
    assert counts["tracked"]["Full Reporter"] == 1
    assert counts["fta_link"]["Rural Reporter"] == 1
    assert counts["none"]["Reduced Reporter"] == 1
    assert sum(sum(by_type.values()) for by_type in counts.values()) == 3


def test_csv_uses_plain_language_statuses() -> None:
    parsed = list(csv.DictReader(io.StringIO(state_reporter_csv(_ohio(), report_year="2024"))))
    assert [row["agency_name"] for row in parsed] == ["Alpha Transit", "Beta County", "Gamma City"]
    assert parsed[1]["match_status"] == REPORTER_STATUS_LABELS["fta_link"]
    assert all(row["report_year"] == "2024" for row in parsed)
    assert "no_candidate" not in state_reporter_csv(_ohio(), report_year="2024")


_COVERAGE = {"report_year": "2024", "retrieved_utc": "2026-08-15T19:59:28Z", "fta_links_read": True}


def test_section_prints_counts_and_no_reporter_names() -> None:
    html = _state_reporters_section("Ohio", _ohio(), _COVERAGE)
    assert "3 Ohio reporters" in html
    assert 'href="reporters.csv"' in html
    assert "2 of the 3" in html  # reduced and rural reporters
    for reporter in _ohio():
        assert reporter.name not in html
    assert "not a finding about that agency" in html


def test_section_omits_the_fta_row_when_the_link_table_was_not_read() -> None:
    html = _state_reporters_section("Ohio", _ohio(), _COVERAGE | {"fta_links_read": False})
    assert REPORTER_STATUS_LABELS["fta_link"] not in html
    assert "self-reported" not in html


def test_section_renders_nothing_without_reconciled_rows() -> None:
    assert _state_reporters_section("Ohio", None, _COVERAGE) == ""
    assert _state_reporters_section("Ohio", _ohio(), None) == ""


def test_state_page_is_unchanged_without_reporters() -> None:
    rows = [StateFeedRow("a", "Agency a", "ready", 5, 5, "ready")]
    assert 'id="reporters"' not in _render_ntd_state_page("Ohio", rows)
    assert 'id="reporters"' in _render_ntd_state_page("Ohio", rows, _ohio(), _COVERAGE)


def test_committed_rows_reproduce_the_committed_counts() -> None:
    coverage = published_reporter_coverage(_NTD_DIR / SNAPSHOT_NAME)
    grouped = state_reporters(_NTD_DIR / ROWS_NAME, _NTD_DIR / SNAPSHOT_NAME)
    assert coverage is not None
    assert grouped is not None
    assert sum(len(reporters) for reporters in grouped.values()) <= coverage["obligated_reporters"]
    assert "Ohio" in grouped
