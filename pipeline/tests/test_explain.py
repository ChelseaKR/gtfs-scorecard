"""`scorecard explain` shows the arithmetic, and says so when it does not add up.

Issue #364. The value of a printed audit trail is entirely in whether a reader
can trust it, so these tests are mostly about the trail's honesty rather than
its formatting: it must refuse a rubric it has no constants for, it must never
silently absorb a leftover, and it must not claim the published overall score
is reproducible from the published category scores when it is not.

Every expected number here is written as a literal. Importing the weights and
bands from `score.py` would make a test that passes whatever those constants
become, which is the opposite of a gate.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from scorecard_pipeline.cli import main
from scorecard_pipeline.explain import (
    UnknownRubricVersion,
    build_trail,
    render_json,
    render_markdown,
    render_text,
)
from scorecard_pipeline.score import published_score

REPO_ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = REPO_ROOT / "data" / "artifacts"


def _artifact(**overrides: Any) -> dict[str, Any]:
    """A minimal rubric-1.3 artifact whose numbers are checkable by hand.

    correctness 80.0 x (0.35/0.80) + freshness 90.0 x (0.20/0.80)
    + completeness 64.0 x (0.25/0.80)
    = 35.0 + 22.5 + 20.0 = 77.5 exactly, so the fixture never leans on how
    Python rounds a value sitting halfway between two published decimals.
    """
    base: dict[str, Any] = {
        "rubric_version": "1.3",
        "validator_version": "8.0.1",
        "snapshot_date": "2026-09-01",
        "agency": {"id": "example-transit"},
        "scoring_profile": {"id": "gtfs-scorecard-1.3"},
        "overall": {
            "score": 77.5,
            "grade": "C",
            "margin_to_next_band": 2.5,
            "margin_to_lower_band": 7.5,
        },
        "categories": {
            "correctness": {
                "name": "correctness",
                "status": "measured",
                "score": 80.0,
                "weight": 0.35,
                "findings": [
                    {"code": "unused_shape", "severity": "WARNING", "count": 9, "points": 20.0}
                ],
                "details": {"distinct_codes": 1, "instances_by_severity": {"WARNING": 9}},
            },
            "freshness": {
                "name": "freshness",
                "status": "measured",
                "score": 90.0,
                "weight": 0.20,
                "findings": [],
                "details": {"days_until_expiry": 120, "effective_expiry_date": "2027-01-01"},
            },
            "completeness": {
                "name": "completeness",
                "status": "measured",
                "score": 64.0,
                "weight": 0.25,
                "findings": [
                    {
                        "code": "scorecard_wheelchair_boarding_unknown",
                        "severity": "WARNING",
                        "count": 40,
                        "points": 36.0,
                    }
                ],
                "details": {"components": {"contact": 15.0, "wheelchair_stops": 0.0}},
            },
            "realtime": {"name": "realtime", "status": "not_yet_measured", "weight": 0.20},
        },
    }
    base.update(overrides)
    return base


# --------------------------------------------------------------------------
# The refusal. This is the criterion the whole module exists to protect.
# --------------------------------------------------------------------------


@pytest.mark.parametrize("declared", ["1.1", "1.2", "0.9", "2.0", ""])
def test_an_artifact_from_another_rubric_is_refused(declared: str) -> None:
    """No fallback to today's constants, for any other version."""
    art = _artifact()
    art["rubric_version"] = declared
    with pytest.raises(UnknownRubricVersion):
        build_trail(art)


@pytest.mark.parametrize("declared", ["1.3", "1.4"])
def test_a_rubric_with_identical_constants_is_explained(declared: str) -> None:
    """Rubric 1.4 changed what the headsign component counts, not a constant."""
    art = _artifact()
    art["rubric_version"] = declared
    assert build_trail(art, rubric_version="1.4").rubric_version == declared


def test_the_refusal_names_both_versions() -> None:
    art = _artifact()
    art["rubric_version"] = "1.1"
    with pytest.raises(UnknownRubricVersion, match=r"1\.1"):
        build_trail(art)


def test_the_cli_refuses_an_old_rubric_with_exit_2(tmp_path: Path) -> None:
    """Exit 2 is "could not judge", distinct from a real disagreement."""
    art = _artifact()
    art["rubric_version"] = "1.1"
    path = tmp_path / "old.json"
    path.write_text(json.dumps(art))
    assert main(["explain", str(path)]) == 2


def test_the_cli_refuses_an_unreadable_file_with_exit_2(tmp_path: Path) -> None:
    missing = tmp_path / "nope.json"
    assert main(["explain", str(missing)]) == 2
    broken = tmp_path / "broken.json"
    broken.write_text("{not json")
    assert main(["explain", str(broken)]) == 2


def test_the_cli_prints_a_trail_and_exits_0(tmp_path: Path, capsys: Any) -> None:
    path = tmp_path / "ok.json"
    path.write_text(json.dumps(_artifact()))
    assert main(["explain", str(path)]) == 0
    out = capsys.readouterr().out
    assert "77.5" in out
    assert "example-transit" in out


# --------------------------------------------------------------------------
# The arithmetic.
# --------------------------------------------------------------------------


def test_renormalized_weights_sum_to_one_when_realtime_is_unmeasured() -> None:
    trail = build_trail(_artifact())
    applied = [c.applied_weight for c in trail.categories if c.measured]
    assert len(applied) == 3
    assert round(sum(a for a in applied if a is not None), 6) == 1.0
    assert trail.renormalized is True
    # 0.35 / 0.80, 0.20 / 0.80, 0.25 / 0.80 written out.
    by_name = {c.name: c.applied_weight for c in trail.categories if c.measured}
    assert by_name["correctness"] == pytest.approx(0.4375)
    assert by_name["freshness"] == pytest.approx(0.25)
    assert by_name["completeness"] == pytest.approx(0.3125)


def test_the_unmeasured_category_is_named_and_costs_nothing() -> None:
    trail = build_trail(_artifact())
    realtime = next(c for c in trail.categories if c.name == "realtime")
    assert realtime.measured is False
    assert realtime.applied_weight is None
    assert realtime.contribution is None
    assert any("never counts against the grade" in n for n in realtime.notes)


def test_the_recomputed_total_matches_the_published_score() -> None:
    trail = build_trail(_artifact())
    assert trail.recomputed_score == pytest.approx(77.5)
    assert trail.recomputed_published == 77.5
    assert trail.published_overall_score == 77.5
    assert trail.reconciles is True


def test_all_four_measured_weights_sum_to_one_when_nothing_is_dropped() -> None:
    art = _artifact()
    art["categories"]["realtime"] = {
        "name": "realtime",
        "status": "measured",
        "score": 50.0,
        "weight": 0.20,
        "findings": [],
        "details": {},
    }
    # 80.0*0.35 + 90.0*0.20 + 64.0*0.25 + 50.0*0.20 = 28 + 18 + 16 + 10 = 72.0
    art["overall"]["score"] = 72.0
    trail = build_trail(art)
    assert trail.renormalized is False
    assert trail.recomputed_published == 72.0
    assert trail.reconciles is True


# --------------------------------------------------------------------------
# The residual. A trail that always balances cannot be used to find a defect.
# --------------------------------------------------------------------------


def test_a_category_whose_points_add_up_reports_no_leftover() -> None:
    trail = build_trail(_artifact())
    correctness = next(c for c in trail.categories if c.name == "correctness")
    assert correctness.points_total == 20.0
    assert correctness.score_delta == 20.0
    assert correctness.residual == 0.0
    assert correctness.residual_reason == ""


def test_a_leftover_is_reported_and_never_absorbed() -> None:
    """Sabotage one published point and the trail must show the gap."""
    art = _artifact()
    art["categories"]["correctness"]["findings"][0]["points"] = 12.0
    trail = build_trail(art)
    correctness = next(c for c in trail.categories if c.name == "correctness")
    assert correctness.points_total == 12.0
    assert correctness.score_delta == 20.0
    assert correctness.residual == -8.0
    assert correctness.residual_reason == "unexplained"
    assert "-8.0" in render_text(trail)


def test_freshness_says_it_is_a_curve_rather_than_claiming_a_sum() -> None:
    trail = build_trail(_artifact())
    freshness = next(c for c in trail.categories if c.name == "freshness")
    assert freshness.score_delta == 10.0
    assert freshness.points_total == 0.0
    assert freshness.residual == -10.0
    assert "curve" in freshness.residual_reason


def _freshness_notes(days: int, horizon: str = "within_review_threshold") -> list[str]:
    art = _artifact()
    details = art["categories"]["freshness"]["details"]
    details["days_until_expiry"] = days
    details["service_horizon_status"] = horizon
    trail = build_trail(art)
    return next(c for c in trail.categories if c.name == "freshness").notes


def test_an_expired_feed_shows_its_expiry_status_beside_the_horizon() -> None:
    # The horizon check only flags implausibly distant end dates, so an expired
    # feed still reads "within_review_threshold". The trail must not leave that
    # as the only status line: the expiry bucket is printed beside it.
    notes = _freshness_notes(-2381)
    assert "Days until expiry: -2381." in notes
    assert "Expiry status: stale." in notes
    horizon = next(n for n in notes if n.startswith("Service horizon"))
    assert horizon == "Service horizon (distant end-date check only): within_review_threshold."
    assert notes.index("Expiry status: stale.") < notes.index(horizon)
    assert "Expiry status: lapsed." in _freshness_notes(-14)


def test_a_current_feed_shows_current_expiry_status() -> None:
    notes = _freshness_notes(120)
    assert "Expiry status: current." in notes
    assert not any("lapsed" in n or "stale" in n for n in notes)


def test_no_expiry_status_line_without_a_day_count() -> None:
    art = _artifact()
    art["categories"]["freshness"]["details"] = {"days_until_expiry": None}
    trail = build_trail(art)
    notes = next(c for c in trail.categories if c.name == "freshness").notes
    assert not any(n.startswith("Expiry status") for n in notes)


def test_a_small_leftover_is_attributed_to_rounding_not_called_unexplained() -> None:
    art = _artifact()
    art["categories"]["correctness"]["findings"][0]["points"] = 20.1
    trail = build_trail(art)
    correctness = next(c for c in trail.categories if c.name == "correctness")
    assert correctness.residual == pytest.approx(0.1)
    assert correctness.residual_reason == "rounding of each published point to one decimal"


def test_a_correctness_floor_at_zero_is_named_as_the_reason() -> None:
    art = _artifact()
    art["categories"]["correctness"]["score"] = 0.0
    art["categories"]["correctness"]["findings"][0]["points"] = 140.0
    trail = build_trail(art)
    correctness = next(c for c in trail.categories if c.name == "correctness")
    assert correctness.residual == 40.0
    assert "floors at 0" in correctness.residual_reason


# --------------------------------------------------------------------------
# The reconciliation between published category scores and the published total.
# --------------------------------------------------------------------------


def test_a_score_that_cannot_be_rebuilt_from_its_categories_says_so() -> None:
    art = _artifact()
    art["overall"]["score"] = 77.4  # the categories produce 77.5
    trail = build_trail(art)
    assert trail.reconciles is False
    assert "77.5" in trail.reconciliation_note
    assert "77.4" in trail.reconciliation_note
    assert "unrounded category scores" in trail.reconciliation_note
    assert "Recomputing" in render_text(trail)


def test_a_reconciliation_gap_across_a_band_is_called_out() -> None:
    """The case worth shouting about: the two numbers read as different grades."""
    art = _artifact()
    art["categories"]["correctness"]["score"] = 92.0  # 92.0 * 0.4375 = 40.25
    art["categories"]["freshness"]["score"] = 95.0  # 95.0 * 0.25 = 23.75
    art["categories"]["completeness"]["score"] = 51.3  # 51.3 * 0.3125 = 16.03125
    art["overall"]["score"] = 79.9  # the sum is 80.03125, which publishes as 80.0
    art["overall"]["grade"] = "C"
    trail = build_trail(art)
    assert trail.recomputed_published == 80.0
    assert trail.reconciles is False
    assert "crosses a grade band" in trail.reconciliation_note


def test_a_reconciling_artifact_makes_no_band_crossing_claim() -> None:
    """Proof the previous assertion bites: the phrase is not boilerplate."""
    trail = build_trail(_artifact())
    assert trail.reconciles is True
    assert "crosses a grade band" not in trail.reconciliation_note
    assert "crosses a grade band" not in render_text(trail)
    assert "crosses a grade band" not in render_markdown(trail)


# --------------------------------------------------------------------------
# Malformed input fails closed rather than inventing a number.
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "mutate",
    [
        lambda a: a.pop("overall"),
        lambda a: a.__setitem__("overall", {"grade": "C"}),
        lambda a: a.__setitem__("overall", []),
        lambda a: a.__setitem__("categories", {}),
        lambda a: a.__setitem__(
            "categories", {"correctness": {"status": "not_yet_measured", "weight": 0.35}}
        ),
        lambda a: a.__setitem__("overall", {"score": None}),
    ],
)
def test_an_artifact_with_nothing_to_explain_is_refused(mutate: Any) -> None:
    art = _artifact()
    mutate(art)
    with pytest.raises(UnknownRubricVersion):
        build_trail(art)


def test_a_finding_without_points_is_skipped_not_scored_as_zero() -> None:
    art = _artifact()
    art["categories"]["correctness"]["findings"].append(
        {"code": "no_points_published", "severity": "INFO", "count": 2}
    )
    trail = build_trail(art)
    correctness = next(c for c in trail.categories if c.name == "correctness")
    labels = [d.label for d in correctness.deductions]
    assert "no_points_published" not in labels
    assert correctness.points_total == 20.0


# --------------------------------------------------------------------------
# Renderers.
# --------------------------------------------------------------------------


def test_every_renderer_produces_the_same_numbers() -> None:
    trail = build_trail(_artifact())
    payload = json.loads(render_json(trail))
    assert payload["overall"]["published"] == 77.5
    assert payload["overall"]["recomputed_published"] == 77.5
    assert payload["overall"]["reconciles"] is True
    for text in (render_text(trail), render_markdown(trail)):
        assert "77.5" in text
        assert "unused_shape" in text
        assert "realtime" in text


def test_the_trail_is_deterministic() -> None:
    art = _artifact()
    assert render_json(build_trail(art)) == render_json(build_trail(copy.deepcopy(art)))


# --------------------------------------------------------------------------
# The published corpus. These are the criteria from the issue, run for real.
# --------------------------------------------------------------------------


def _published_artifacts(limit: int = 400) -> list[Path]:
    if not ARTIFACTS.is_dir():  # pragma: no cover - corpus absent in a slim checkout
        return []
    return sorted(ARTIFACTS.glob("*/latest.json"))[:limit]


@pytest.mark.skipif(not ARTIFACTS.is_dir(), reason="published corpus not in this checkout")
def test_the_corpus_is_either_reproducible_or_says_it_is_not() -> None:
    """Never a trail whose bottom line silently disagrees with the artifact.

    Measured on 2026-09-06: 36 of 2,166 rubric-1.3 artifacts (1.66%) do not
    reproduce, every one of them by exactly one rounding step. The point of
    this test is not the count; it is that a non-reproducing artifact is
    reported as such rather than printed as if it added up.
    """
    checked = skipped = flagged = 0
    for path in _published_artifacts():
        try:
            artifact = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):  # pragma: no cover
            continue
        try:
            trail = build_trail(artifact)
        except UnknownRubricVersion:
            skipped += 1
            continue
        checked += 1
        if trail.reconciles:
            assert trail.recomputed_published == trail.published_overall_score
        else:
            flagged += 1
            assert trail.recomputed_published != trail.published_overall_score
            assert "unrounded category scores" in trail.reconciliation_note
            # A gap wider than one rounding step is not this known cause.
            # Rounded before comparing: 57.0 and 57.1 are 0.10000000000000142
            # apart in binary floating point, which is not a wider gap.
            gap = round(abs(trail.recomputed_published - trail.published_overall_score), 6)
            assert gap <= 0.1, f"{path.parent.name} is {gap} away, wider than one rounding step"
    assert checked > 0, "no rubric-1.3 artifact was explained"
    assert skipped > 0, "the refusal path was never exercised against the corpus"
    assert flagged > 0, (
        "no non-reproducing artifact was seen, so the branch that reports one never ran"
    )


@pytest.mark.skipif(not ARTIFACTS.is_dir(), reason="published corpus not in this checkout")
def test_no_published_category_leaves_an_unexplained_residual() -> None:
    """Every leftover in the real corpus matches a documented cause.

    This is the property test from the issue, stated so it can fail: if a
    category's published points stop matching its score for a reason this
    module does not know about, the trail says `unexplained` and this fails
    rather than quietly printing a number.
    """
    offenders: list[str] = []
    for path in _published_artifacts():
        try:
            artifact = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):  # pragma: no cover
            continue
        try:
            trail = build_trail(artifact)
        except UnknownRubricVersion:
            continue
        for category in trail.categories:
            if category.residual_reason == "unexplained":
                offenders.append(f"{path.parent.name}/{category.name} left {category.residual}")
    assert not offenders, "unexplained residuals: " + "; ".join(offenders[:10])


@pytest.mark.skipif(not ARTIFACTS.is_dir(), reason="published corpus not in this checkout")
def test_every_explained_artifact_renders_in_all_three_formats() -> None:
    rendered = 0
    for path in _published_artifacts(limit=60):
        try:
            trail = build_trail(json.loads(path.read_text()))
        except (UnknownRubricVersion, OSError, json.JSONDecodeError):
            continue
        assert render_text(trail)
        assert render_markdown(trail)
        json.loads(render_json(trail))
        rendered += 1
    assert rendered > 0


# --------------------------------------------------------------------------
# The published shape: web/schemas/explain.schema.json.
#
# `scorecard explain --format json` is the one output of this module other
# people write code against, and until the schema existed nothing held it to a
# shape. These tests hold the schema to the real output and, just as
# importantly, hold the schema to its own claims: a schema that accepts a
# measured-looking number for a category that was not measured would let
# "no data" read as a value, the defect this project keeps naming.
# --------------------------------------------------------------------------

EXPLAIN_SCHEMA = REPO_ROOT / "web" / "schemas" / "explain.schema.json"


def _explain_validator() -> Any:
    from jsonschema import Draft202012Validator

    schema = json.loads(EXPLAIN_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _trail_json(**overrides: Any) -> dict[str, Any]:
    trail: dict[str, Any] = json.loads(render_json(build_trail(_artifact(**overrides))))
    return trail


def test_the_schema_is_published_under_its_own_id() -> None:
    schema = json.loads(EXPLAIN_SCHEMA.read_text(encoding="utf-8"))
    assert schema["$id"] == "https://gtfsscorecard.org/schemas/explain.schema.json"


def test_a_hand_built_trail_conforms_with_and_without_realtime() -> None:
    validator = _explain_validator()
    renormalized = _trail_json()
    assert renormalized["weights"]["renormalised"] is True
    validator.validate(renormalized)

    artifact = _artifact()
    artifact["categories"]["realtime"] = {
        "name": "realtime",
        "status": "measured",
        "score": 70.0,
        "weight": 0.20,
        "findings": [],
        "details": {},
    }
    artifact["overall"].update(score=76.0, grade="C", margin_to_next_band=4.0)
    four = json.loads(render_json(build_trail(artifact)))
    assert four["weights"]["renormalised"] is False
    validator.validate(four)


@pytest.mark.skipif(not ARTIFACTS.is_dir(), reason="published corpus not in this checkout")
def test_every_explainable_artifact_in_the_corpus_conforms() -> None:
    """The real output, not a fixture: every rubric-1.3 artifact the corpus
    holds, including the ones that do not reconcile and the ones with a
    renormalized weight set."""
    validator = _explain_validator()
    conformed = unreconciled = renormalized = 0
    for path in _published_artifacts(limit=100_000):
        try:
            trail = build_trail(json.loads(path.read_text()))
        except (UnknownRubricVersion, OSError, json.JSONDecodeError):
            continue
        document = json.loads(render_json(trail))
        errors = sorted(validator.iter_errors(document), key=lambda e: list(e.path))
        assert not errors, f"{path.parent.name}: {errors[0].message} at {list(errors[0].path)}"
        conformed += 1
        unreconciled += 0 if trail.reconciles else 1
        renormalized += 1 if trail.renormalized else 0
    assert conformed > 0, "no artifact was explained"
    assert unreconciled > 0, "the schema was never shown a trail that does not reconcile"
    assert renormalized > 0, "the schema was never shown a renormalized weight set"


def _mutate(document: dict[str, Any], apply: Any) -> dict[str, Any]:
    changed = copy.deepcopy(document)
    apply(changed)
    assert changed != document, "the mutation did not apply, so it proves nothing"
    return changed


def _unmeasured_index(document: dict[str, Any]) -> int:
    return next(i for i, c in enumerate(document["categories"]) if not c["measured"])


@pytest.mark.parametrize(
    "apply",
    [
        # An unmeasured category must publish absence, never a number.
        lambda d: d["categories"][_unmeasured_index(d)].update(score=0.0),
        lambda d: d["categories"][_unmeasured_index(d)].update(contribution=0.0),
        lambda d: d["categories"][_unmeasured_index(d)].update(applied_weight=0.2),
        lambda d: d["categories"][_unmeasured_index(d)].update(
            deductions=[{"label": "x", "points": 1.0, "detail": ""}]
        ),
        # A measured category must carry its figures.
        lambda d: d["categories"][0].update(score=None),
        lambda d: d["categories"][0].update(contribution=None),
        lambda d: d["categories"][0].update(applied_weight=None),
        # Shape.
        lambda d: d.update(surprise=1),
        lambda d: d["overall"].update(grade="E"),
        lambda d: d["overall"].pop("reconciliation_note"),
        lambda d: d["categories"][0].update(name="accessibility"),
        lambda d: d["categories"][0].update(score=100.5),
        lambda d: d["weights"].update(renormalised="yes"),
        lambda d: d["categories"][0]["deductions"][0].pop("detail"),
    ],
    ids=[
        "unmeasured-score",
        "unmeasured-contribution",
        "unmeasured-weight",
        "unmeasured-deductions",
        "measured-without-score",
        "measured-without-contribution",
        "measured-without-weight",
        "unknown-top-level-key",
        "grade-outside-A-to-F",
        "missing-reconciliation-note",
        "unknown-category",
        "score-above-100",
        "renormalised-not-boolean",
        "deduction-without-detail",
    ],
)
def test_the_schema_rejects_what_it_claims_to_reject(apply: Any) -> None:
    validator = _explain_validator()
    base = _trail_json()
    validator.validate(base)  # the control: the unmutated trail is valid
    assert not validator.is_valid(_mutate(base, apply))


# --------------------------------------------------------------------------
# Not measured, and why. Absence is never shown as a value: an unmeasured
# category carries no number, and its reason is the artifact's own sentence,
# not a generic line that drops it.
# --------------------------------------------------------------------------


_HELD_FRESHNESS_SUMMARY = (
    "Not graded. The feed URL on file could not be downloaded, and the Mobility "
    "Database mirror copy scored instead ended its service on 2024-11-30."
)


def _held_freshness_artifact() -> dict[str, Any]:
    """Freshness held out from a mirror copy, as score.hold_mirror_freshness writes it.

    correctness 80.0 x (0.35/0.60) + completeness 64.0 x (0.25/0.60)
    = 46.6667 + 26.6667 = 73.3333, published as 73.3.
    """
    art = _artifact()
    art["categories"]["freshness"] = {
        "name": "freshness",
        "status": "not_yet_measured",
        "weight": 0.20,
        "reason": "mirror_copy_expired",
        "summary": _HELD_FRESHNESS_SUMMARY,
        "mirror_copy": {"service_start": "2024-01-01", "service_end": "2024-11-30"},
    }
    art["overall"] = {
        "score": 73.3,
        "grade": "C",
        "margin_to_next_band": 6.7,
        "margin_to_lower_band": 3.3,
    }
    return art


def test_an_unmeasured_category_carries_the_artifacts_own_reason() -> None:
    art = _artifact()
    note = "This agency publishes realtime, but the feed needs a key we do not hold."
    art["categories"]["realtime"]["summary"] = note
    trail = build_trail(art)
    realtime = next(c for c in trail.categories if c.name == "realtime")
    assert realtime.measured is False
    assert realtime.notes[0] == f"Reason recorded in the artifact: {note}"
    text = render_text(trail)
    assert "realtime (weight 20%) - not measured" in text
    assert note in text
    assert note in render_markdown(trail)
    payload = json.loads(render_json(trail))
    rt = next(c for c in payload["categories"] if c["name"] == "realtime")
    assert rt["score"] is None
    assert rt["contribution"] is None
    assert rt["deductions"] == []
    assert any(note in n for n in rt["notes"])


def test_a_held_category_shows_its_reason_code_and_costs_nothing() -> None:
    trail = build_trail(_held_freshness_artifact())
    freshness = next(c for c in trail.categories if c.name == "freshness")
    assert freshness.measured is False
    assert freshness.score is None
    assert freshness.applied_weight is None
    assert freshness.contribution is None
    assert freshness.deductions == []
    assert freshness.notes[0] == (
        f"Reason recorded in the artifact (reason code: mirror_copy_expired): "
        f"{_HELD_FRESHNESS_SUMMARY}"
    )
    # Its weight went to the measured categories, and the total still adds up.
    applied = {c.name: c.applied_weight for c in trail.categories if c.measured}
    assert applied["correctness"] == pytest.approx(0.35 / 0.60)
    assert applied["completeness"] == pytest.approx(0.25 / 0.60)
    assert trail.recomputed_published == 73.3
    assert trail.reconciles


def test_an_unmeasured_category_with_no_recorded_reason_says_so() -> None:
    art = _artifact()
    trail = build_trail(art)
    realtime = next(c for c in trail.categories if c.name == "realtime")
    assert realtime.notes[0] == "The artifact records no reason this category was not measured."
    art["categories"]["realtime"]["reason"] = "no_feed"
    trail = build_trail(art)
    realtime = next(c for c in trail.categories if c.name == "realtime")
    assert realtime.notes[0] == "Reason recorded in the artifact (reason code: no_feed)."


@pytest.mark.skipif(not ARTIFACTS.is_dir(), reason="published corpus not in this checkout")
def test_every_unmeasured_reason_in_the_corpus_reaches_the_trail() -> None:
    """Over the real corpus: no unmeasured category loses its published reason."""
    seen = 0
    for path in _published_artifacts():
        try:
            artifact = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):  # pragma: no cover
            continue
        try:
            trail = build_trail(artifact)
        except UnknownRubricVersion:
            continue
        for category in trail.categories:
            if category.measured:
                continue
            assert category.score is None, path.parent.name
            assert category.contribution is None, path.parent.name
            summary = artifact["categories"].get(category.name, {}).get("summary")
            if isinstance(summary, str) and summary.strip():
                seen += 1
                assert summary.strip() in category.notes[0], path.parent.name
    assert seen > 0, "no unmeasured category with a reason was seen in the corpus"


# --------------------------------------------------------------------------
# Property: over any mix of measured and unmeasured categories, the listed
# deductions sum to each category's drop from 100, and the weighted
# contributions sum to the published overall score.
# --------------------------------------------------------------------------

_WEIGHTS = {"correctness": 0.35, "freshness": 0.20, "completeness": 0.25, "realtime": 0.20}


@st.composite
def _scored_artifacts(draw: Any) -> dict[str, Any]:
    measured = draw(st.sets(st.sampled_from(sorted(_WEIGHTS)), min_size=1, max_size=4).map(sorted))
    art = _artifact()
    categories: dict[str, Any] = {}
    scores: dict[str, float] = {}
    for name in _WEIGHTS:
        if name not in measured:
            categories[name] = {
                "name": name,
                "status": "not_yet_measured",
                "weight": _WEIGHTS[name],
                "summary": f"{name} not measured in this generated case.",
            }
            continue
        # Deductions in tenths of a point, so every figure is exact at one
        # decimal and the score is 100 minus their sum, as score.py publishes it.
        tenths = draw(st.lists(st.integers(min_value=1, max_value=250), max_size=5))
        if sum(tenths) > 1000:
            tenths = [1000]
        score = round(100.0 - sum(tenths) / 10, 1)
        categories[name] = {
            "name": name,
            "status": "measured",
            "score": score,
            "weight": _WEIGHTS[name],
            "findings": [
                {"code": f"generated_{i}", "severity": "WARNING", "count": 1, "points": t / 10}
                for i, t in enumerate(tenths)
            ],
        }
        scores[name] = score
    # The overall exactly as score.build_scorecard forms it, in the same
    # floating-point order, so a halfway value rounds the way the pipeline's does.
    measured_weight = sum(_WEIGHTS[n] for n in measured)
    total = sum(scores[n] * (_WEIGHTS[n] / measured_weight) for n in scores)
    art["categories"] = categories
    art["overall"] = {
        "score": published_score(total),
        "grade": "C",
        "margin_to_next_band": 0.0,
        "margin_to_lower_band": 0.0,
    }
    return art


@settings(max_examples=200, deadline=None)
@given(_scored_artifacts())
def test_deductions_and_contributions_sum_to_the_published_score(art: dict[str, Any]) -> None:
    trail = build_trail(art)
    applied = [c.applied_weight for c in trail.categories if c.measured]
    assert round(sum(a for a in applied if a is not None), 9) == 1.0
    for cat in trail.categories:
        if not cat.measured:
            assert cat.score is None and cat.contribution is None and cat.deductions == []
            assert cat.notes[0].startswith("Reason recorded in the artifact: ")
            continue
        assert cat.points_total == pytest.approx(cat.score_delta, abs=1e-9)
        assert cat.residual == 0.0
    assert trail.recomputed_published == trail.published_overall_score
    assert trail.reconciles
