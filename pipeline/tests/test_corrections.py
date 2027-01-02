"""A grade taken back has to stay taken back, and has to be said out loud.

The refusal that landed on 2026-09-01 stopped the scorer minting a grade for a
feed it could not read. It did nothing about the nineteen already published, and
it made them permanent: a refused agency writes no artifact, so the daily run
leaves the old letter exactly where it was and warns into a log. Nineteen named
transit agencies stayed publicly graded F on data nobody had read.

Deleting the files is not enough on its own. ``publish.reindex`` rebuilds
``latest.json`` from the newest dated artifact beside it, so a retraction made by
hand comes back on the next run. The withdrawal has to be something the pipeline
knows about, which is what ``corrections.yaml`` is.

These tests pin four things:

* the record parses strictly, because it names real agencies and a malformed
  entry must fail loudly rather than silently withdraw nothing;
* a withdrawal suppresses the current pointers and survives a reindex;
* it lifts by itself when a real measurement arrives, so the correction never
  becomes a permanent gag on an agency whose feed later reads;
* the corpus has no published grade over an empty feed that the record does not
  cover, in either direction.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from scorecard_pipeline import corrections
from scorecard_pipeline.artifact_lifecycle import (
    MUTABLE_PUBLIC_ARTIFACT_NAMES,
    reconcile_retired_current_artifacts,
)
from scorecard_pipeline.corrections import (
    CAUSES,
    OUTCOMES,
    CorrectionsError,
    correction_problems,
    grades_a_feed_with_nothing_in_it,
    parse_corrections,
    read_corrections,
    withdrawn_now,
)

REPO_ROOT = Path(__file__).resolve().parents[2]

SHA = "8f4b6006ba4eb0742185b7c934d5596e0ddf287fd171aaa6f7c8089ba7439b16"

ONE_ENTRY = f"""
schema_version: 1
corrections:
  - agency_id: santa-clarita-transit
    agency_name: Santa Clarita Transit
    snapshot_date: "2026-07-16"
    feed_sha256: {SHA}
    grade: F
    score: 26.2
    published_from: "2026-06-16"
    published_until: "2026-09-05"
    cause: tables_in_a_subfolder
    outcome: not_measured
    evidence: >-
      The archive wraps its tables two folders down and holds 364 real stops.
"""


def _artifact(
    agency_id: str = "santa-clarita-transit",
    *,
    date: str = "2026-07-16",
    sha: str = SHA,
    stops: int = 0,
    trips: int = 0,
    grade: str = "F",
) -> dict[str, Any]:
    return {
        "agency": {"id": agency_id, "name": "Santa Clarita Transit"},
        "snapshot_date": date,
        "feed": {"sha256": sha},
        "overall": {"grade": grade, "score": 26.2},
        "categories": {
            "completeness": {
                "status": "measured",
                "score": 0.0,
                "details": {"stops": stops, "trips": trips},
            }
        },
    }


# --- the record parses strictly ----------------------------------------------


def test_one_entry_round_trips() -> None:
    entry = parse_corrections(ONE_ENTRY).withdrawn["santa-clarita-transit"]
    assert entry.grade == "F"
    assert entry.score == 26.2
    assert entry.cause in CAUSES
    assert entry.outcome in OUTCOMES
    assert "364 real stops" in entry.evidence


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("cause: tables_in_a_subfolder", "cause"),
        ("outcome: not_measured", "outcome"),
        ("feed_sha256: " + SHA, "feed_sha256"),
        ('snapshot_date: "2026-07-16"', "snapshot_date"),
    ],
)
def test_a_malformed_field_is_refused_not_ignored(mutation: str, message: str) -> None:
    """A withdrawal that parses to nothing is worse than one that fails."""
    field = mutation.split(":", 1)[0]
    broken = ONE_ENTRY.replace(mutation, f"{field}: not-a-valid-value")
    with pytest.raises(CorrectionsError, match=message):
        parse_corrections(broken)


def test_an_entry_with_no_evidence_is_refused() -> None:
    """These name real agencies. A withdrawal with no stated reason is not reviewable."""
    broken = "\n".join(
        line for line in ONE_ENTRY.splitlines() if "evidence" not in line and "364" not in line
    )
    with pytest.raises(CorrectionsError, match="evidence"):
        parse_corrections(broken)


def test_an_unknown_field_is_refused() -> None:
    with pytest.raises(CorrectionsError, match="unknown field"):
        parse_corrections(ONE_ENTRY + "    notes: something\n")


def test_the_same_agency_cannot_be_withdrawn_twice() -> None:
    doubled = ONE_ENTRY + ONE_ENTRY.split("corrections:", 1)[1]
    with pytest.raises(CorrectionsError, match="withdrawn twice"):
        parse_corrections(doubled)


def test_a_missing_file_is_no_withdrawals_not_an_error(tmp_path: Path) -> None:
    record = read_corrections(tmp_path)
    assert record.withdrawn == {} and record.pending == {}


# --- a withdrawal suppresses, and lifts by itself ----------------------------


def test_the_withdrawal_matches_only_the_record_it_names() -> None:
    entry = parse_corrections(ONE_ENTRY).withdrawn["santa-clarita-transit"]
    assert entry.withdraws(_artifact()) is True
    assert entry.withdraws(_artifact(date="2026-09-04")) is False
    assert entry.withdraws(_artifact(sha="0" * 64)) is False


def test_a_withdrawn_agency_is_named_while_the_old_record_is_newest(tmp_path: Path) -> None:
    agency_dir = tmp_path / "santa-clarita-transit"
    agency_dir.mkdir()
    (agency_dir / "2026-07-16.json").write_text(json.dumps(_artifact()))
    (agency_dir / "latest.json").write_text(json.dumps(_artifact()))
    assert withdrawn_now(parse_corrections(ONE_ENTRY).withdrawn, tmp_path) == (
        "santa-clarita-transit",
    )


def test_the_withdrawal_lifts_when_a_real_measurement_arrives(tmp_path: Path) -> None:
    """The point of scoping it to one record.

    A correction is not a permanent gag. When a run reads the feed and writes a
    newer artifact, that measurement publishes and the correction stays beside
    it as the public record of the change.
    """
    agency_dir = tmp_path / "santa-clarita-transit"
    agency_dir.mkdir()
    (agency_dir / "2026-07-16.json").write_text(json.dumps(_artifact()))
    (agency_dir / "2026-09-10.json").write_text(
        json.dumps(_artifact(date="2026-09-10", sha="a" * 64, stops=364, trips=898, grade="C"))
    )
    assert withdrawn_now(parse_corrections(ONE_ENTRY).withdrawn, tmp_path) == ()


def test_the_withdrawal_does_not_lift_for_the_same_unread_bytes_on_a_later_date(
    tmp_path: Path,
) -> None:
    """The escape that kept two withdrawn F grades publicly published.

    `beloit-transit` and `massachusetts-area-express-max` were withdrawn on
    2026-09-06, and both were still served a week later. Each had been
    re-scored on 2026-08-10 from the exact bytes its entry names, so the newest
    artifact on file matched the correction on hash but not on date. Matching
    on both together read that as a new measurement. Nothing was read either
    time: 0 stops and 0 trips, before and after.
    """
    agency_dir = tmp_path / "santa-clarita-transit"
    agency_dir.mkdir()
    redated = _artifact(date="2026-08-10")
    (agency_dir / "2026-07-16.json").write_text(json.dumps(_artifact()))
    (agency_dir / "2026-08-10.json").write_text(json.dumps(redated))
    (agency_dir / "latest.json").write_text(json.dumps(redated))

    entry = parse_corrections(ONE_ENTRY).withdrawn["santa-clarita-transit"]
    # The record it names is still exactly that one record.
    assert entry.withdraws(redated) is False
    # But the withdrawal holds, because a re-stamp is not a reading.
    assert corrections.suppresses_current(entry, redated) is True
    assert withdrawn_now(parse_corrections(ONE_ENTRY).withdrawn, tmp_path) == (
        "santa-clarita-transit",
    )


def test_the_withdrawal_still_lifts_when_the_same_bytes_are_finally_read(
    tmp_path: Path,
) -> None:
    """The case the narrow rule must not catch.

    Eleven of the nineteen wrap their tables in a folder. The reader fix (#353)
    reads those same bytes and finds real stops and trips, so the same
    `feed_sha256` on a later date is a genuine measurement and must publish.
    """
    agency_dir = tmp_path / "santa-clarita-transit"
    agency_dir.mkdir()
    read_at_last = _artifact(date="2026-09-10", stops=364, trips=898, grade="C")
    (agency_dir / "2026-07-16.json").write_text(json.dumps(_artifact()))
    (agency_dir / "2026-09-10.json").write_text(json.dumps(read_at_last))

    entry = parse_corrections(ONE_ENTRY).withdrawn["santa-clarita-transit"]
    assert corrections.suppresses_current(entry, read_at_last) is False
    assert withdrawn_now(parse_corrections(ONE_ENTRY).withdrawn, tmp_path) == ()


def test_a_different_feed_still_supersedes_the_withdrawal(tmp_path: Path) -> None:
    """Different bytes are a different feed, whatever they score."""
    entry = parse_corrections(ONE_ENTRY).withdrawn["santa-clarita-transit"]
    other_bytes = _artifact(date="2026-09-10", sha="a" * 64)
    assert corrections.suppresses_current(entry, other_bytes) is False


def test_reconcile_removes_a_withdrawn_agency_current_pointers(tmp_path: Path) -> None:
    """The file operation, with no registry loaded at all.

    Twelve of the nineteen are in no registry, which is exactly why the
    withdrawal cannot be derived from registry membership.
    """
    agency_dir = tmp_path / "santa-clarita-transit"
    agency_dir.mkdir()
    for name in MUTABLE_PUBLIC_ARTIFACT_NAMES:
        (agency_dir / name).write_text("{}")
    (agency_dir / "2026-07-16.json").write_text(json.dumps(_artifact()))

    plan = reconcile_retired_current_artifacts(tmp_path, {}, ("santa-clarita-transit",))

    assert plan.agency_ids == ("santa-clarita-transit",)
    assert plan.removed_files == len(MUTABLE_PUBLIC_ARTIFACT_NAMES)
    assert not any((agency_dir / name).exists() for name in MUTABLE_PUBLIC_ARTIFACT_NAMES)
    # Dated evidence is untouched.
    assert (agency_dir / "2026-07-16.json").is_file()
    assert json.loads(plan.manifest_path.read_text())["agency_ids"] == ["santa-clarita-transit"]


def test_reconcile_without_a_registry_still_withdraws_nothing_else(tmp_path: Path) -> None:
    """Narrowness. An empty registry must not turn every directory into a deletion."""
    for name in ("santa-clarita-transit", "some-other-agency"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "latest.json").write_text("{}")

    reconcile_retired_current_artifacts(tmp_path, {}, ("santa-clarita-transit",))

    assert not (tmp_path / "santa-clarita-transit" / "latest.json").exists()
    assert (tmp_path / "some-other-agency" / "latest.json").is_file()


def test_a_reserved_namespace_can_never_be_withdrawn(tmp_path: Path) -> None:
    assert reconcile_retired_current_artifacts(tmp_path, {}, ("rollups", "..")).agency_ids == ()


# --- the corpus, in both directions ------------------------------------------


def test_the_shipped_record_parses() -> None:
    record = read_corrections(REPO_ROOT)
    assert record.withdrawn, "corrections.yaml records no withdrawals"
    assert all(entry.evidence for entry in record.withdrawn.values())
    assert all(reason for reason in record.pending.values())


def test_no_published_grade_over_an_empty_feed_is_left_uncorrected() -> None:
    """The ratchet, in the direction that matters to an agency.

    A published ``latest.json`` that grades a feed with no stops and no trips is
    a letter derived from a feed nobody read. ``score_feed_content`` refuses to
    produce one now, so any that remain arrived before that refusal and must be
    named in ``corrections.yaml`` rather than left standing.
    """
    artifacts = REPO_ROOT / "data" / "artifacts"
    record = read_corrections(REPO_ROOT)
    stranded = sorted(
        path.parent.name
        for path in artifacts.glob("*/latest.json")
        if not record.covers(path.parent.name)
        and grades_a_feed_with_nothing_in_it(json.loads(path.read_text()))
    )
    assert not stranded, (
        f"{len(stranded)} published scorecard(s) grade a feed with no stops and no "
        "trips and appear nowhere in corrections.yaml: " + ", ".join(stranded)
    )


def test_a_withdrawal_that_does_not_reach_what_is_published_is_a_problem(
    tmp_path: Path,
) -> None:
    """The hole that hid two published F grades for a week.

    beloit-transit and massachusetts-area-express-max were withdrawn, and each
    was then re-scored from the same unread bytes on a later date. The entry no
    longer named the published record, so the "still publishes the withdrawn
    grade" check passed; the id was covered, so the stranded-grade check skipped
    it. Nothing in the file's own gate could say that a named agency was still
    publicly graded F over an archive with 0 stops and 0 trips.

    The re-dating half of that is now closed upstream: #432 made `withdraws()`
    match on the feed hash alone, so the same bytes under a later date are still
    withdrawn. What this gate still has to catch is the other half, which no
    hash match can reach — a covered id publishing a grade over a DIFFERENT
    archive the entry never described. The id being named in corrections.yaml
    is what makes it invisible: it is excluded from the stranded-grade scan.
    """
    agency_dir = tmp_path / "santa-clarita-transit"
    agency_dir.mkdir()
    (agency_dir / "latest.json").write_text(json.dumps(_artifact(date="2026-08-10", sha="f" * 64)))

    problems = correction_problems(parse_corrections(ONE_ENTRY), tmp_path)

    assert len(problems) == 1
    assert "does not reach what is published" in problems[0]
    assert "santa-clarita-transit" in problems[0]


def test_a_withdrawal_whose_record_is_gone_is_not_a_problem(tmp_path: Path) -> None:
    """The completed withdrawal stays silent: no current pointer at all."""
    agency_dir = tmp_path / "santa-clarita-transit"
    agency_dir.mkdir()
    (agency_dir / "2026-07-16.json").write_text(json.dumps(_artifact()))
    assert correction_problems(parse_corrections(ONE_ENTRY), tmp_path) == []


def test_a_real_measurement_under_a_withdrawn_id_is_not_a_problem(tmp_path: Path) -> None:
    """A feed that was finally read publishes normally, and the gate says nothing."""
    agency_dir = tmp_path / "santa-clarita-transit"
    agency_dir.mkdir()
    (agency_dir / "latest.json").write_text(
        json.dumps(_artifact(date="2026-09-10", stops=364, trips=898, grade="C"))
    )
    assert correction_problems(parse_corrections(ONE_ENTRY), tmp_path) == []


def test_every_withdrawn_grade_is_actually_gone_from_the_published_corpus() -> None:
    """The other direction. A record that says withdrawn while the file is still
    there is worse than no record at all."""
    problems = correction_problems(read_corrections(REPO_ROOT), REPO_ROOT / "data" / "artifacts")
    assert problems == []


def test_the_index_does_not_still_list_a_withdrawn_grade() -> None:
    """Deleting latest.json is only half a withdrawal; the index is the other half.

    ``rebuild_index`` leaves a withdrawn id out of ``index.json`` on purpose
    (``publish._indexable_agency_dirs``), so the committed snapshot must agree.
    An id that stays in the index with its current pointers gone is not a
    quieter version of a withdrawal, it is a corpus that contradicts itself:
    ``activation.materialize_local_current_artifacts`` walks the index and reads
    each id's ``latest.json``, so a stale entry aborts the site build with
    "authoritative current artifact is malformed" -- the deploy and
    accessibility workflows both run that materializer before rendering.

    The question is asked the way ``rebuild_index`` asks it, through
    ``withdrawn_now``: an id is held out while its newest artifact on file is
    the withdrawn record. A withdrawal newer than this committed snapshot
    names a record the snapshot does not hold (SacRT's 2026-10-02 grade,
    against a snapshot that ends 2026-08-07), so in the snapshot the agency's
    current scorecard is an earlier reading, and reindex correctly keeps it
    indexed. Testing every withdrawn id instead would demand the snapshot drop
    a scorecard the pipeline itself would publish.
    """
    artifacts = REPO_ROOT / "data" / "artifacts"
    indexed = set(json.loads((artifacts / "index.json").read_text())["agencies"])
    in_effect = withdrawn_now(read_corrections(REPO_ROOT).withdrawn, artifacts)
    still_listed = sorted(indexed & set(in_effect))
    assert not still_listed, (
        f"{len(still_listed)} withdrawn grade(s) are still in index.json: "
        + ", ".join(still_listed)
    )


def test_every_indexed_agency_still_has_a_current_scorecard() -> None:
    """The same parity, stated without reference to why an id might be missing.

    Whatever removed the file -- a withdrawal, a retirement, a hand edit -- an
    index entry with no ``latest.json`` behind it fails the materializer, and it
    fails it in a job that runs long after the change that caused it.
    """
    artifacts = REPO_ROOT / "data" / "artifacts"
    indexed = json.loads((artifacts / "index.json").read_text())["agencies"]
    assert len(indexed) > 1000, "the index was not read; this check is not running"
    orphaned = sorted(a for a in indexed if not (artifacts / a / "latest.json").exists())
    assert not orphaned, (
        f"{len(orphaned)} agency id(s) are in index.json with no latest.json beside "
        "them: " + ", ".join(orphaned)
    )


def test_the_corpus_check_is_actually_reading_artifacts() -> None:
    """Guard on the two ratchets above: neither can pass by reading nothing."""
    artifacts = REPO_ROOT / "data" / "artifacts"
    assert sum(1 for _ in artifacts.glob("*/latest.json")) > 1000


def test_a_not_measured_entry_that_lost_its_evidence_is_reported(tmp_path: Path) -> None:
    """A record that is still a listing keeps its dated artifacts.

    `not_measured` says the feed cannot be read *yet*: the listing stands and a
    later run supersedes the withdrawal. Its dated artifacts are the evidence of
    what was published while it was wrong, and they are deliberately not deleted,
    so their absence means something removed them that should not have.
    """
    problems = correction_problems(parse_corrections(ONE_ENTRY), tmp_path)
    assert problems and "artifact directory is gone" in problems[0]


def test_a_delisted_entry_may_have_no_artifact_directory_left(tmp_path: Path) -> None:
    """The completed state of the twelve, and it must not read as a stale entry.

    Twelve of the nineteen withdrawn records are in no registry, and their
    directories held nothing but the four current pointers the withdrawal
    removes: no dated artifact was ever written for them. So a completed
    withdrawal takes the directory with it, and git does not carry an empty
    directory, so the id leaves the tree.

    This is the shape that passed on the machine the change was written on and
    failed in CI, because the local checkout still had the emptied directories
    sitting on disk. `tmp_path` has no directory at all, which is what a fresh
    clone sees.
    """
    delisted = ONE_ENTRY.replace("outcome: not_measured", "outcome: delisted")
    assert correction_problems(parse_corrections(delisted), tmp_path) == []


def test_grades_a_feed_with_nothing_in_it_is_narrow() -> None:
    """It must not catch a real feed that scored badly for real reasons."""
    assert grades_a_feed_with_nothing_in_it(_artifact()) is True
    assert grades_a_feed_with_nothing_in_it(_artifact(stops=364, trips=898)) is False
    assert grades_a_feed_with_nothing_in_it({"categories": {}, "overall": {}}) is False


def test_every_cause_and_outcome_has_reader_facing_wording() -> None:
    """These strings reach a page an agency may read about itself."""
    for entry in read_corrections(REPO_ROOT).withdrawn.values():
        assert entry.cause_text and entry.cause_text[0].islower()
        assert entry.outcome_text
    assert set(CAUSES) == {
        corrections.TABLES_IN_A_SUBFOLDER,
        corrections.NO_SCHEDULE_TABLES,
        corrections.DEPRECATED_CATALOG_MIRROR,
    }
    assert set(OUTCOMES) == {corrections.NOT_MEASURED, corrections.DELISTED}


# --- a withdrawal newer than the committed snapshot ---------------------------

#: The identifying fields of SacRT's published 2026-10-02 artifact, as served
#: at data/artifacts/sacramento-regional-transit-sacrt/2026-10-02.json. The
#: committed snapshot ends 2026-08-07 and does not hold it, so the corpus
#: ratchets above cannot see this record; these fields are what the entry has
#: to match on the published store.
SACRT_PUBLISHED_2026_10_02: dict[str, Any] = {
    "agency": {"id": "sacramento-regional-transit-sacrt"},
    "snapshot_date": "2026-10-02",
    "feed": {"sha256": "14b96b9834dfa8912e029fa8bbc500ff6b525859d9f852e590dee4ac2cdb2632"},
    "fetch": {
        "source": "mirror",
        "origin_error": "SSLError",
        "final_url": "https://files.mobilitydatabase.org/mdb-1296/latest.zip",
    },
    "overall": {"grade": "F", "score": 51.1},
}


def test_the_sacrt_entry_names_the_published_mirror_record(tmp_path: Path) -> None:
    """The entry reaches the record that was published, and only that record.

    Matched on date and hash, so it withdraws the 2026-10-02 mirror grade and
    reindex holds back SacRT's current pointers while that record is the newest
    on file. The earlier reading in the committed snapshot is a different
    record and is untouched, and the first artifact scored from SacRT's own
    feed supersedes the withdrawal.
    """
    record = read_corrections(REPO_ROOT)
    entry = record.withdrawn["sacramento-regional-transit-sacrt"]
    assert entry.cause == corrections.DEPRECATED_CATALOG_MIRROR
    assert entry.outcome == corrections.NOT_MEASURED
    assert (entry.grade, entry.score) == ("F", 51.1)
    assert entry.withdraws(SACRT_PUBLISHED_2026_10_02)

    agency_dir = tmp_path / "sacramento-regional-transit-sacrt"
    agency_dir.mkdir()
    (agency_dir / "2026-10-02.json").write_text(json.dumps(SACRT_PUBLISHED_2026_10_02))
    (agency_dir / "latest.json").write_text(json.dumps(SACRT_PUBLISHED_2026_10_02))
    assert withdrawn_now(record.withdrawn, tmp_path) == ("sacramento-regional-transit-sacrt",)
    assert any("still publishes the grade" in p for p in correction_problems(record, tmp_path))

    own_feed = {
        **SACRT_PUBLISHED_2026_10_02,
        "snapshot_date": "2026-10-09",
        "feed": {"sha256": "b" * 64},
        "fetch": {"source": "origin"},
    }
    (agency_dir / "2026-10-09.json").write_text(json.dumps(own_feed))
    (agency_dir / "latest.json").write_text(json.dumps(own_feed))
    assert withdrawn_now(record.withdrawn, tmp_path) == ()


def test_the_snapshot_reading_of_sacrt_is_not_the_withdrawn_record() -> None:
    """The committed snapshot predates the withdrawal, and the entry leaves it alone."""
    entry = read_corrections(REPO_ROOT).withdrawn["sacramento-regional-transit-sacrt"]
    current = json.loads(
        (REPO_ROOT / "data/artifacts/sacramento-regional-transit-sacrt/latest.json").read_text()
    )
    assert current["snapshot_date"] < entry.snapshot_date
    assert entry.withdraws(current) is False
    assert corrections.suppresses_current(entry, current) is False


#: The identifying fields of MAX's published current scorecard, as served at
#: data/artifacts/birmingham-jefferson-county-transit-authority-max-2263/latest.json
#: and 2026-11-09.json on 2026-12-09. The committed snapshot ends 2026-08-07
#: and holds earlier readings of the same bytes, not this record.
BIRMINGHAM_MAX = "birmingham-jefferson-county-transit-authority-max-2263"
BIRMINGHAM_MAX_PUBLISHED_2026_11_09: dict[str, Any] = {
    "agency": {"id": BIRMINGHAM_MAX},
    "snapshot_date": "2026-11-09",
    "feed": {"sha256": "83765f26fd1213e3f5bbd473c40eb1037b9c5d63b727f46c4107edf82b6151f0"},
    "fetch": {
        "source": "mirror",
        "origin_error": "HTTPError",
        "final_url": "https://files.mobilitydatabase.org/mdb-2263/latest.zip",
    },
    "overall": {"grade": "F", "score": 46.4},
}


def test_the_birmingham_max_entry_names_the_published_mirror_record(tmp_path: Path) -> None:
    """MAX's current scorecard is withdrawn, and a reading of its own feed lifts it.

    The record was scored from deprecated mdb-2263's hosted copy, and the feed
    at the registry's current URL has no stops and no trips, so the answer is
    not measured rather than a grade.
    """
    record = read_corrections(REPO_ROOT)
    entry = record.withdrawn[BIRMINGHAM_MAX]
    assert entry.cause == corrections.DEPRECATED_CATALOG_MIRROR
    assert entry.outcome == corrections.NOT_MEASURED
    assert (entry.grade, entry.score) == ("F", 46.4)
    assert entry.withdraws(BIRMINGHAM_MAX_PUBLISHED_2026_11_09)

    agency_dir = tmp_path / BIRMINGHAM_MAX
    agency_dir.mkdir()
    published = json.dumps(BIRMINGHAM_MAX_PUBLISHED_2026_11_09)
    (agency_dir / "2026-11-09.json").write_text(published)
    (agency_dir / "latest.json").write_text(published)
    assert withdrawn_now(record.withdrawn, tmp_path) == (BIRMINGHAM_MAX,)
    assert any("still publishes the grade" in p for p in correction_problems(record, tmp_path))

    own_feed = {
        **BIRMINGHAM_MAX_PUBLISHED_2026_11_09,
        "snapshot_date": "2026-12-15",
        "feed": {"sha256": "c" * 64},
        "fetch": {"source": "origin"},
    }
    (agency_dir / "2026-12-15.json").write_text(json.dumps(own_feed))
    (agency_dir / "latest.json").write_text(json.dumps(own_feed))
    assert withdrawn_now(record.withdrawn, tmp_path) == ()


def test_the_snapshot_readings_of_birmingham_max_are_not_the_withdrawn_record() -> None:
    """The committed snapshot predates the withdrawn record, and the entry leaves it alone."""
    entry = read_corrections(REPO_ROOT).withdrawn[BIRMINGHAM_MAX]
    current = json.loads(
        (REPO_ROOT / "data/artifacts" / BIRMINGHAM_MAX / "latest.json").read_text()
    )
    assert current["snapshot_date"] < entry.snapshot_date
    assert entry.withdraws(current) is False
    assert corrections.suppresses_current(entry, current) is False


def test_a_deprecated_mirror_withdrawal_holds_against_a_later_recompute(
    tmp_path: Path,
) -> None:
    """A freshness-sweep restamp of withdrawn mirror bytes must not lift the withdrawal.

    On 2026-12-13, a freshness recompute re-dated Birmingham MAX's 2026-11-09
    deprecated mirror bytes (`83765f26fd12`) without fetching anything new,
    which previously escaped `entry.withdraws()` and blocked `dataset-2027-01`.
    """
    from scorecard_pipeline.cli import _current_artifact_for_sweep

    record = read_corrections(REPO_ROOT)
    entry = record.withdrawn[BIRMINGHAM_MAX]
    recomputed = {
        **BIRMINGHAM_MAX_PUBLISHED_2026_11_09,
        "snapshot_date": "2026-12-13",
        "recompute": {
            "as_of": "2026-12-13",
            "feed_fetched_date": "2026-08-06",
            "kind": "freshness",
        },
    }
    assert entry.withdraws(recomputed) is False
    assert corrections.suppresses_current(entry, recomputed) is True

    agency_dir = tmp_path / BIRMINGHAM_MAX
    agency_dir.mkdir()
    payload = json.dumps(recomputed)
    (agency_dir / "2026-12-13.json").write_text(payload)
    (agency_dir / "latest.json").write_text(payload)
    assert withdrawn_now(record.withdrawn, tmp_path) == (BIRMINGHAM_MAX,)
    assert _current_artifact_for_sweep(agency_dir, record.withdrawn) is None


XPRESS_PUBLISHED_2026_11_09: dict[str, Any] = {
    "agency": {"id": "xpress-2355"},
    "snapshot_date": "2026-11-09",
    "recompute": {"as_of": "2026-11-09", "feed_fetched_date": "2026-10-02", "kind": "freshness"},
    "feed": {"sha256": "9116a4abc7d5f944c147f209b6f964011a227cb1bf3ea8621f57ebbdc8093c5a"},
    "fetch": {
        "source": "mirror",
        "origin_error": "HTTPError",
        "final_url": "https://files.mobilitydatabase.org/mdb-2355/latest.zip",
    },
    "overall": {"grade": "C", "score": 76.7},
}


def test_the_xpress_entry_withdraws_the_live_deprecated_mirror_record(tmp_path: Path) -> None:
    record = read_corrections(REPO_ROOT)
    entry = record.withdrawn["xpress-2355"]
    assert entry.cause == corrections.DEPRECATED_CATALOG_MIRROR
    assert entry.outcome == corrections.NOT_MEASURED
    assert (entry.grade, entry.score) == ("C", 76.7)
    assert entry.withdraws(XPRESS_PUBLISHED_2026_11_09) is True

    agency_dir = tmp_path / "xpress-2355"
    agency_dir.mkdir()
    published = json.dumps(XPRESS_PUBLISHED_2026_11_09)
    (agency_dir / "2026-11-09.json").write_text(published)
    (agency_dir / "latest.json").write_text(published)
    assert withdrawn_now(record.withdrawn, tmp_path) == ("xpress-2355",)

    own_feed = {
        **XPRESS_PUBLISHED_2026_11_09,
        "snapshot_date": "2027-01-10",
        "recompute": None,
        "feed": {"sha256": "d" * 64},
        "fetch": {"source": "origin"},
    }
    own_feed.pop("recompute")
    (agency_dir / "2027-01-10.json").write_text(json.dumps(own_feed))
    (agency_dir / "latest.json").write_text(json.dumps(own_feed))
    assert withdrawn_now(record.withdrawn, tmp_path) == ()


# --- the page a reader who saw the old grade lands on ------------------------


def test_the_corrections_page_names_the_agency_the_grade_and_the_period() -> None:
    """The owner's requirement, checked as output rather than as intent.

    A reader who saw the F has to be able to find out what happened to it. Names
    the site never prints are names nobody can look up, so the page is asserted
    against the shipped record rather than a fixture.
    """
    from scorecard_pipeline.render_site import _render_corrections
    from scorecard_pipeline.site_shell import esc

    record = read_corrections(REPO_ROOT)
    entries = sorted(record.withdrawn.values(), key=lambda entry: entry.agency_name)
    html = _render_corrections(entries)

    santa_clarita = record.withdrawn["santa-clarita-transit"]
    assert "Santa Clarita Transit" in html
    assert santa_clarita.published_from in html and santa_clarita.published_until in html
    assert "26.2" in html
    assert esc(santa_clarita.cause_text) in html
    assert esc(santa_clarita.outcome_text) in html
    assert esc(santa_clarita.evidence) in html
    # Every withdrawn agency is named, not just a count.
    for entry in entries:
        assert esc(entry.agency_name) in html
    # And the page says what to do about it.
    assert "listing-policy.md" in html


def test_the_corrections_page_renders_with_nothing_withdrawn() -> None:
    """A standing commitment, not a page that appears after a bad enough mistake."""
    from scorecard_pipeline.render_site import _render_corrections

    html = _render_corrections([])
    assert "No published grade has been withdrawn" in html
