"""A finding hidden by an unreadable file is never reported as cleared."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from scorecard_pipeline import RUBRIC_VERSION, SCORING_PROFILE_ID
from scorecard_pipeline.clearance import absence_was_checked
from scorecard_pipeline.effort_calibration import agency_episodes
from scorecard_pipeline.evidence_packet import build_evidence_packet
from scorecard_pipeline.feeddiff import diff_json, render_diff_markdown, render_diff_text
from scorecard_pipeline.fixlog import collect_receipts, diff_receipts, reconcile_receipts
from scorecard_pipeline.render_site import _cleared_findings, _feeddiff_section
from scorecard_pipeline.retest import build_retest_record
from scorecard_pipeline.validate import VALIDATOR_VERSION

HIDDEN = "trip_distance_exceeds_shape_distance"
BLOCKER = "missing_required_column"


def _check(day: int, **counts: int) -> dict[str, Any]:
    """One dated artifact. Keyword names are notice codes, values are counts."""
    findings = [
        {"code": code, "what": f"About {code}.", "severity": "ERROR", "count": count}
        for code, count in counts.items()
    ]
    return {
        "snapshot_date": f"2026-11-{day:02}",
        "agency": {"id": "demo", "name": "Demo Transit"},
        "overall": {"grade": "D", "score": 61.5},
        "feed": {"sha256": str(day)},
        "rubric_version": RUBRIC_VERSION,
        "scoring_profile": {"id": SCORING_PROFILE_ID, "rubric_version": RUBRIC_VERSION},
        "validator_version": VALIDATOR_VERSION,
        "categories": {"correctness": {"status": "measured", "findings": findings}},
        "top_fixes": [{**f, "rank": n} for n, f in enumerate(findings, 1)],
    }


BEFORE = _check(15, **{HIDDEN: 212})
BROKEN = _check(16, **{BLOCKER: 1})
CLEAN = _check(17)


def _receipts(*artifacts: dict[str, Any]) -> list[tuple[str, str, str]]:
    return [(r["code"], r["last_seen"], r["cleared"]) for r in collect_receipts(list(artifacts))]


def test_the_rule() -> None:
    assert absence_was_checked(HIDDEN, BEFORE, CLEAN)
    assert not absence_was_checked(HIDDEN, BEFORE, BROKEN)
    already_there = _check(15, **{HIDDEN: 212, BLOCKER: 1})
    assert absence_was_checked(HIDDEN, already_there, BROKEN)
    assert not absence_was_checked(HIDDEN, already_there, _check(16, **{BLOCKER: 2}))
    assert absence_was_checked("scorecard_feed_expired", BEFORE, BROKEN)


def test_an_unmeasured_category_or_odd_count_does_not_break_the_rule() -> None:
    odd = copy.deepcopy(BROKEN)
    odd["categories"]["correctness"]["findings"][0]["count"] = None
    odd["categories"]["realtime"] = {"status": "not_yet_measured"}
    assert not absence_was_checked(HIDDEN, BEFORE, odd)


def test_no_receipt_while_the_file_cannot_be_read() -> None:
    assert diff_receipts(BEFORE, BROKEN) == []
    assert _receipts(BEFORE, BROKEN) == []


def test_receipt_comes_once_the_file_can_be_read_again() -> None:
    assert _receipts(BEFORE, BROKEN, CLEAN) == [
        (HIDDEN, "2026-11-15", "2026-11-17"),
        (BLOCKER, "2026-11-16", "2026-11-17"),
    ]


def test_no_receipt_when_the_hidden_finding_comes_back() -> None:
    back = _check(17, **{HIDDEN: 218})
    assert _receipts(BEFORE, BROKEN, back) == [(BLOCKER, "2026-11-16", "2026-11-17")]
    assert (HIDDEN, "2026-11-17", "2026-11-18") in _receipts(BEFORE, BROKEN, back, _check(18))


def test_a_pending_receipt_does_not_cross_a_producer_change() -> None:
    other = _check(17, **{BLOCKER: 1}) | {"validator_version": "0.0.0"}
    assert _receipts(BEFORE, BROKEN, other, _check(18) | {"validator_version": "0.0.0"}) == [
        (BLOCKER, "2026-11-17", "2026-11-18")
    ]


def test_a_receipt_already_published_in_error_is_dropped() -> None:
    wrong = diff_receipts(BEFORE, CLEAN)[0] | {"cleared": "2026-11-16"}
    by_date = {a["snapshot_date"]: a for a in (BEFORE, BROKEN)}
    assert reconcile_receipts([wrong], by_date) == []


def test_a_late_receipt_survives_reconciliation() -> None:
    artifacts = [BEFORE, BROKEN, CLEAN]
    receipts = collect_receipts(artifacts)
    again = reconcile_receipts(receipts, {a["snapshot_date"]: a for a in artifacts})
    assert {r["code"] for r in again} == {HIDDEN, BLOCKER}


def test_the_agency_page_says_not_checked() -> None:
    assert _cleared_findings(BEFORE, BROKEN) == []
    page = _feeddiff_section(BEFORE, BROKEN, "demo")
    assert "Not checked this time (1 finding)" in page
    assert "No longer reported" not in page
    assert "Not checked this time" not in _feeddiff_section(BEFORE, CLEAN, "demo")


def test_the_diff_command_says_not_checked() -> None:
    findings = diff_json(BEFORE, BROKEN)["findings"]
    assert findings["cleared"] == []
    assert [c["code"] for c in findings["not_checked"]] == [HIDDEN]
    for text in (render_diff_text(BEFORE, BROKEN), render_diff_markdown(BEFORE, BROKEN)):
        assert "Not checked" in text and "Cleared findings" not in text


def test_timing_data_keeps_the_finding_open_until_it_can_be_checked() -> None:
    def closed(*artifacts: dict[str, Any]) -> dict[str, str | None]:
        return {e.code: e.cleared for e in agency_episodes(list(artifacts))}

    assert closed(BEFORE, BROKEN)[HIDDEN] is None
    assert closed(BEFORE, BROKEN, CLEAN)[HIDDEN] == "2026-11-17"


@pytest.mark.parametrize(("retest", "verdict"), [(BROKEN, "non_comparable"), (CLEAN, "cleared")])
def test_a_vendor_retest_is_not_passed_by_breaking_a_file(
    retest: dict[str, Any], verdict: str
) -> None:
    record = build_retest_record(build_evidence_packet(BEFORE), retest, retest_source="x")
    (finding,) = record["findings"]
    assert finding["verdict"] == verdict
    assert (BLOCKER in str(finding["reason"])) == (verdict == "non_comparable")
