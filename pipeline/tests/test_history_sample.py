"""The free sample on /data/history/.

The page tells a reader what the sample holds before they open it. The
properties worth defending: the links resolve to committed files, the files hold
only the named records, their columns are the ones the data dictionary lists,
and the counts and dates on the page are generated from the files, so a
refreshed sample cannot sit under last month's numbers.
"""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

import pytest

from scorecard_pipeline.history_export import render_dictionary_csv
from scorecard_pipeline.history_sample import (
    CHECKS_NAME,
    DICTIONARY_NAME,
    END,
    FINDINGS_NAME,
    FREE_ARCHIVE_LAST,
    RECORDS,
    START,
    SampleSummary,
    free_sentence,
    main,
    render_region,
    summarize,
    synced_page,
)

_WEB = Path(__file__).resolve().parents[2] / "web" / "data" / "history"
_SAMPLE = _WEB / "sample"
_PAGE = _WEB / "index.html"


def _rows(name: str) -> list[dict[str, str]]:
    with (_SAMPLE / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _columns(table: str) -> list[str]:
    dictionary = csv.DictReader(render_dictionary_csv().splitlines())
    return [row["column_name"] for row in dictionary if row["table_name"] == table]


def test_page_links_resolve_to_committed_files() -> None:
    page = _PAGE.read_text(encoding="utf-8")
    for name in (CHECKS_NAME, FINDINGS_NAME, DICTIONARY_NAME):
        assert f'href="sample/{name}"' in page
        assert (_SAMPLE / name).stat().st_size > 0


def test_sample_columns_are_the_dictionary_columns() -> None:
    assert list(_rows(CHECKS_NAME)[0]) == _columns("checks")
    assert list(_rows(FINDINGS_NAME)[0]) == _columns("findings")


def test_committed_page_states_the_committed_files() -> None:
    page = _PAGE.read_text(encoding="utf-8")
    assert synced_page(page, summarize(_SAMPLE)) == page


def test_sample_carries_no_credential_in_a_url() -> None:
    for row in _rows(CHECKS_NAME):
        for column in ("feed_static_url", "fetch_final_url"):
            value = row[column].lower()
            assert "key=" not in value and "token=" not in value and "@" not in value


def _write(directory: Path, checks: list[tuple[str, str]], findings: list[str]) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / CHECKS_NAME).write_text(
        "agency_id,snapshot_date\n" + "".join(f"{a},{d}\n" for a, d in checks)
    )
    (directory / FINDINGS_NAME).write_text("agency_id\n" + "".join(f"{a}\n" for a in findings))
    return directory


def _full(directory: Path) -> Path:
    checks = [(record, "2026-11-0" + str(i + 1)) for i, record in enumerate(RECORDS)]
    return _write(directory, checks, [RECORDS[0], RECORDS[1]])


def test_summary_counts_rows_and_dates(tmp_path: Path) -> None:
    assert summarize(_full(tmp_path)) == SampleSummary(3, 2, "2026-11-01", "2026-11-03")


def test_summary_refuses_a_sample_the_page_does_not_describe(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="empty"):
        summarize(_write(tmp_path / "a", [], []))
    with pytest.raises(ValueError, match="exactly the named records"):
        summarize(_write(tmp_path / "b", [(RECORDS[0], "2026-11-01")], [RECORDS[0]]))
    extra = [(record, "2026-11-01") for record in RECORDS]
    with pytest.raises(ValueError, match="not named"):
        summarize(_write(tmp_path / "c", extra, ["someone-else"]))


def test_region_states_the_summary_between_its_markers() -> None:
    region = render_region(SampleSummary(1234, 56789, "2026-06-16", "2026-12-04"))
    assert region.startswith(START) and region.endswith(END)
    assert "1,234 dated checks" in region
    assert "56,789 findings from those checks" in region
    assert "from 2026-06-16 to 2026-12-04" in region


def test_free_sentence_claims_free_only_through_the_committed_archive() -> None:
    """index.json keeps only each record's newest checks, so the sample's numbers
    are free in the repository's committed archive, and only through its last
    date. A refresh past that date must not say the later checks are free."""
    inside = free_sentence(SampleSummary(1, 1, "2026-06-16", FREE_ARCHIVE_LAST))
    assert inside.startswith("For these dates, every number in the sample comes from")
    assert "public GitHub repository</a>" in inside
    assert "scorecard pages" not in inside
    spanning = free_sentence(SampleSummary(1, 1, "2026-06-16", "2027-01-03"))
    assert f"The checks through {FREE_ARCHIVE_LAST} come from" in spanning
    assert "most later checks are kept in full only in the monthly history build" in spanning
    assert "every number" not in spanning
    after = free_sentence(SampleSummary(1, 1, "2026-09-01", "2027-01-03"))
    assert after == "Most of these checks are kept in full only in the monthly history build."
    assert free_sentence(SampleSummary(1, 1, "2026-06-16", "2027-01-03")) in render_region(
        SampleSummary(1, 1, "2026-06-16", "2027-01-03")
    )


def test_sync_replaces_only_the_region() -> None:
    page = f"before\n{START}\nold\n{END}\nafter\n"
    synced = synced_page(page, SampleSummary(3, 2, "2026-11-01", "2026-11-03"))
    assert synced.startswith("before\n") and synced.endswith("\nafter\n")
    assert "old" not in synced
    assert synced_page(synced, SampleSummary(3, 2, "2026-11-01", "2026-11-03")) == synced
    with pytest.raises(ValueError, match="exactly one"):
        synced_page("no markers", SampleSummary(3, 2, "a", "b"))


def test_cli_checks_then_syncs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sample = _full(tmp_path / "sample")
    page = tmp_path / "index.html"
    shutil.copy(_PAGE, page)
    args = ["history_sample", "--sample", str(sample), "--page", str(page)]
    monkeypatch.setattr("sys.argv", [*args, "--check"])
    assert main() == 1
    monkeypatch.setattr("sys.argv", args)
    assert main() == 0
    assert "from 2026-11-01 to 2026-11-03" in page.read_text(encoding="utf-8")
    monkeypatch.setattr("sys.argv", [*args, "--check"])
    assert main() == 0
    monkeypatch.setattr("sys.argv", ["history_sample", "--ids"])
    assert main() == 0
    assert capsys.readouterr().out.strip().endswith(" ".join(RECORDS))
    monkeypatch.setattr("sys.argv", ["history_sample"])
    with pytest.raises(SystemExit):
        main()
