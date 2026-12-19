"""Rubric 1.6: an error hidden by an unreadable file keeps counting."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from scorecard_pipeline.clearance import (
    HiddenFinding,
    hidden_from_report,
    previous_record,
    still_hidden,
    unreadable_counts,
)
from scorecard_pipeline.evidence_packet import observe_notice
from scorecard_pipeline.feeddiff import diff_json
from scorecard_pipeline.fixlog import collect_receipts, finding_codes
from scorecard_pipeline.metrics import correctness
from scorecard_pipeline.render_site import _not_rechecked_note
from scorecard_pipeline.rescore_history import _correctness
from scorecard_pipeline.sweep import _category_from_json
from scorecard_pipeline.validate import NoticeGroup, ValidationReport

HIDDEN = "trip_distance_exceeds_shape_distance"  # its check reads stops.txt
BLOCKER = "missing_required_column"

#: The file each unreadable-file notice names in these tests.
FILES = {
    BLOCKER: "stops.txt",
    "invalid_time": "stop_times.txt",
    "missing_required_file": "trips.txt",
}


def _report(**counts: int) -> ValidationReport:
    severity = {BLOCKER: "ERROR", HIDDEN: "ERROR"}
    return ValidationReport(
        validator_version="8.0.1",
        notices=[
            NoticeGroup(
                code=code,
                severity=severity.get(code, "WARNING"),
                total=count,
                sample_notices=[{"filename": FILES[code]}] if code in FILES else [],
            )
            for code, count in counts.items()
        ],
    )


def _record(
    day: int, report: ValidationReport, prior: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The record a daily run would publish for ``report`` after ``prior``."""
    category = correctness(report, hidden_from_report(prior, report)).to_json()
    return {
        "snapshot_date": f"2026-11-{day:02}",
        "categories": {"correctness": category},
    }


def test_a_newly_hidden_error_keeps_its_points() -> None:
    before = _record(15, _report(**{HIDDEN: 212}))
    broken = _report(**{BLOCKER: 1})
    hidden = hidden_from_report(before, broken)
    assert [(h.code, h.count, h.last_reported) for h in hidden] == [(HIDDEN, 212, "2026-11-15")]

    carried = correctness(broken, hidden)
    plain = correctness(broken)
    # 212 instances: 12 x 2.0 = 24 points, the same as when it was reported.
    assert plain.score - carried.score == 24.0
    assert carried.score == correctness(_report(**{BLOCKER: 1, HIDDEN: 212})).score
    finding = next(f for f in carried.to_json()["findings"] if f["code"] == HIDDEN)
    assert finding["not_rechecked"] == {
        "last_reported": "2026-11-15",
        "unreadable_then": {},
    }
    assert carried.details["distinct_codes"] == 1
    assert carried.details["not_rechecked_codes"] == 1
    assert "still counted" in carried.summary


def test_no_new_unreadable_notice_means_the_absence_was_checked() -> None:
    before = _record(15, _report(**{HIDDEN: 212}))
    assert hidden_from_report(before, _report()) == []
    # The blocker was already there when the error was reported, so it did not
    # hide it then and is no reason to doubt the absence now.
    both = _record(15, _report(**{HIDDEN: 212, BLOCKER: 1}))
    assert hidden_from_report(both, _report(**{BLOCKER: 1})) == []
    assert [h.code for h in hidden_from_report(both, _report(**{BLOCKER: 3}))] == [HIDDEN]


def test_a_reported_error_is_never_carried() -> None:
    before = _record(15, _report(**{HIDDEN: 212}))
    assert hidden_from_report(before, _report(**{BLOCKER: 1, HIDDEN: 5})) == []


def test_carrying_lasts_until_a_check_can_see_again() -> None:
    day15 = _record(15, _report(**{HIDDEN: 212}))
    day16 = _record(16, _report(**{BLOCKER: 1}), day15)
    day17 = _record(17, _report(**{BLOCKER: 1}), day16)
    carried = next(f for f in day17["categories"]["correctness"]["findings"] if f["code"] == HIDDEN)
    # Day 17 has nothing new since day 16, but it is compared with day 15.
    assert carried["not_rechecked"]["last_reported"] == "2026-11-15"
    day18 = _record(18, _report(), day17)
    assert [f["code"] for f in day18["categories"]["correctness"]["findings"]] == []


def test_carried_findings_are_not_read_as_unreadable_or_seen() -> None:
    day15 = _record(15, _report(**{HIDDEN: 212, "invalid_time": 2}))
    day16 = _record(16, _report(**{"missing_required_file": 1}), day15)
    codes = {f["code"] for f in day16["categories"]["correctness"]["findings"]}
    assert codes == {HIDDEN, "invalid_time", "missing_required_file"}
    assert unreadable_counts(day16) == {"missing_required_file": 1}
    assert set(finding_codes(day16)) == {"missing_required_file"}
    assert observe_notice(day16["categories"]["correctness"], HIDDEN) is None


def test_scorecard_findings_are_never_carried() -> None:
    previous = {
        "snapshot_date": "2026-11-15",
        "categories": {
            "correctness": {
                "status": "measured",
                "findings": [{"code": "scorecard_x", "severity": "ERROR", "count": 1}],
            }
        },
    }
    groups = _report(**{BLOCKER: 1}).notices
    assert still_hidden(previous, groups) == []
    assert still_hidden(None, groups) == []


def test_only_a_check_that_reads_the_unreadable_file_is_hidden() -> None:
    # Fil Bleu Tours, 2026-09-09: one bad time in stop_times.txt came back. The
    # calendar checks do not read stop_times.txt, so their absence was checked.
    before = _record(
        8, _report(expired_calendar=1, unsorted_stop_times=3, mixed_case_recommended_field=4)
    )
    hidden = hidden_from_report(before, _report(invalid_time=1))
    assert [h.code for h in hidden] == ["unsorted_stop_times"]
    # A file the validator read no row of hides the notices raised while rows
    # load, whichever file they were in. The stop_times check does not read
    # trips.txt, so it is not hidden by it.
    whole = hidden_from_report(before, _report(missing_required_file=1))
    assert [h.code for h in whole] == ["mixed_case_recommended_field"]


def test_a_notice_that_names_no_file_counts_as_the_whole_feed() -> None:
    before = _record(8, _report(expired_calendar=1))
    nameless = ValidationReport(
        validator_version="8.0.1",
        notices=[NoticeGroup(code="invalid_url", severity="ERROR", total=1)],
    )
    assert [h.code for h in hidden_from_report(before, nameless)] == ["expired_calendar"]


def _contract(record: dict[str, Any]) -> dict[str, Any]:
    from scorecard_pipeline import RUBRIC_VERSION, SCORING_PROFILE_ID
    from scorecard_pipeline.validate import VALIDATOR_VERSION

    return {
        **record,
        "agency": {"id": "demo", "name": "Demo Transit"},
        "feed": {"sha256": record["snapshot_date"]},
        "rubric_version": RUBRIC_VERSION,
        "scoring_profile": {"id": SCORING_PROFILE_ID, "rubric_version": RUBRIC_VERSION},
        "validator_version": VALIDATOR_VERSION,
    }


def test_receipts_and_diffs_date_a_carried_error_from_its_last_report() -> None:
    day15 = _contract(_record(15, _report(**{HIDDEN: 212})))
    day16 = _contract(_record(16, _report(**{BLOCKER: 1}), day15))
    day17 = _contract(_record(17, _report(**{BLOCKER: 1}), day16))
    day18 = _contract(_record(18, _report(), day17))
    receipts = [
        (r["code"], r["last_seen"], r["cleared"])
        for r in collect_receipts([day15, day16, day17, day18])
    ]
    assert (HIDDEN, "2026-11-15", "2026-11-18") in receipts
    assert not any(r[0] == HIDDEN and r[2] in {"2026-11-16", "2026-11-17"} for r in receipts)
    findings = diff_json(day15, day16)["findings"]
    assert [c["code"] for c in findings["not_checked"]] == [HIDDEN]
    assert findings["cleared"] == []


def test_previous_record_is_strictly_before_the_run(tmp_path: Path) -> None:
    def write(name: str, date: str) -> None:
        (tmp_path / name).write_text(json.dumps({"snapshot_date": date}))

    write("2026-11-14.json", "2026-11-14")
    write("2026-11-15.json", "2026-11-15")
    write("latest.json", "2026-11-16")
    for run, found in (("2026-11-16", "2026-11-15"), ("2026-11-17", "2026-11-16")):
        record = previous_record(tmp_path, dt.date.fromisoformat(run))
        assert record is not None
        assert record["snapshot_date"] == found
    assert previous_record(tmp_path, dt.date(2026, 11, 14)) is None
    assert previous_record(tmp_path / "missing", dt.date(2026, 11, 14)) is None


def test_stored_records_rebuild_with_the_carried_error() -> None:
    day15 = _record(15, _report(**{HIDDEN: 212}))
    stored = {
        **_record(16, _report(**{BLOCKER: 1}), day15)["categories"]["correctness"],
        "name": "correctness",
    }
    rescored = _correctness(stored)
    assert rescored is not None
    assert round(rescored.score, 1) == stored["score"]
    swept = _category_from_json(stored)
    assert any(f.not_rechecked for f in swept.findings)
    assert [f["code"] for f in swept.to_json()["findings"] if "not_rechecked" in f] == [HIDDEN]


def test_the_page_says_it_was_not_checked_again() -> None:
    carried = HiddenFinding(HIDDEN, "ERROR", 212, "2026-11-15", {}).to_json()
    note = _not_rechecked_note({"code": HIDDEN, "not_rechecked": carried})
    assert "Not checked again since 2026-11-15" in note
    assert _not_rechecked_note({"code": HIDDEN}) == ""
