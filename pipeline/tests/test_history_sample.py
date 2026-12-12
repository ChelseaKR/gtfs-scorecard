"""The free sample on /data/history/.

The page tells a reader what the sample holds before they open it. The
properties worth defending: the links resolve to committed files, the files hold
only the three named records, their columns are the ones the data dictionary
lists, and the counts and dates the page prints are the files' own.
"""

from __future__ import annotations

import csv
from pathlib import Path

from scorecard_pipeline.history_export import render_dictionary_csv

_WEB = Path(__file__).resolve().parents[2] / "web" / "data" / "history"
_SAMPLE = _WEB / "sample"
_RECORDS = {
    "nevada-county-connects-gold-country-stage",
    "piedmont-authority-for-regional-transportation-part",
    "national-park-service",
}


def _rows(name: str) -> list[dict[str, str]]:
    with (_SAMPLE / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _columns(table: str) -> list[str]:
    dictionary = csv.DictReader(render_dictionary_csv().splitlines())
    return [row["column_name"] for row in dictionary if row["table_name"] == table]


def test_page_links_resolve_to_committed_files() -> None:
    page = (_WEB / "index.html").read_text(encoding="utf-8")
    for name in ("sample-checks.csv", "sample-findings.csv", "DATA-DICTIONARY.md"):
        assert f'href="sample/{name}"' in page
        assert (_SAMPLE / name).stat().st_size > 0


def test_sample_holds_only_the_named_records() -> None:
    assert {row["agency_id"] for row in _rows("sample-checks.csv")} == _RECORDS
    assert {row["agency_id"] for row in _rows("sample-findings.csv")} <= _RECORDS


def test_sample_columns_are_the_dictionary_columns() -> None:
    assert list(_rows("sample-checks.csv")[0]) == _columns("checks")
    assert list(_rows("sample-findings.csv")[0]) == _columns("findings")


def test_page_states_the_files_own_counts_and_dates() -> None:
    page = " ".join((_WEB / "index.html").read_text(encoding="utf-8").split())
    checks = _rows("sample-checks.csv")
    findings = _rows("sample-findings.csv")
    dates = sorted(row["snapshot_date"] for row in checks)
    assert f"{len(checks)} dated checks" in page
    assert f"{len(findings)} findings from those checks" in page
    assert f"from {dates[0]} to {dates[-1]}" in page


def test_sample_carries_no_credential_in_a_url() -> None:
    for row in _rows("sample-checks.csv"):
        for column in ("feed_static_url", "fetch_final_url"):
            value = row[column].lower()
            assert "key=" not in value and "token=" not in value and "@" not in value
