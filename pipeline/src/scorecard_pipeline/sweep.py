"""Freshness sweep: refresh the time-based freshness category between full scores.

Freshness is a pure function of a feed's calendar dates and today's date (see
metrics.freshness), so once a feed has been fetched and scored, its expiry
countdown can be recomputed cheaply without re-downloading or re-validating.

Why this exists: the classic small-agency failure is a feed that silently
expires. A full score runs the Java validator and is comparatively expensive, so
if it is delayed or skipped (the kind of gap that let a feed's expiry go
unnoticed for a couple of days), the published expiry clock goes stale with it.
This sweep is cheap and has no network or Java dependency, so it can run far more
often and keep the expiry countdown and grade current on its own.

It carries forward the last full score's correctness, completeness, and realtime
(those need a re-fetch to change) and recomputes only freshness for the sweep
date, then re-derives the overall grade, the top fixes, and the two verdicts
that read the expiry countdown (the conformance mark and NTD readiness) the same
way scoring does. The result is written as a new dated artifact marked `recompute`, so it never
rewrites a past snapshot's freshness (which must stay fixed at that snapshot's
date) and trend history stays honest.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from .corrections import grades_a_feed_with_nothing_in_it
from .gtfs import FeedDates
from .metrics import CategoryResult, Finding, freshness
from .score import CATEGORY_WEIGHTS, build_scorecard, hold_mirror_freshness


def _date(value: str | None) -> dt.date | None:
    return dt.date.fromisoformat(value) if value else None


def _finding_from_json(d: dict[str, Any]) -> Finding:
    # `points` is the serialized deduction (metrics.Finding.to_json); older
    # artifacts predate it, so fall back to 0 — only the relative ordering of
    # same-tier fixes depends on it, and the next full score restores it.
    return Finding(
        code=d["code"],
        severity=d.get("severity", "INFO"),
        count=int(d.get("count", 1)),
        what=d.get("what", ""),
        why=d.get("why", ""),
        fix=d.get("fix", ""),
        effort=d.get("effort", ""),
        deduction=float(d.get("points", 0.0)),
        not_rechecked=d["not_rechecked"] if isinstance(d.get("not_rechecked"), dict) else None,
    )


def _category_from_json(d: dict[str, Any]) -> CategoryResult:
    return CategoryResult(
        name=d["name"],
        score=float(d.get("score", 0.0)),
        summary=d.get("summary", ""),
        findings=[_finding_from_json(f) for f in d.get("findings", [])],
        details=dict(d.get("details", {})),
    )


def last_fetched_date(artifact: dict[str, Any]) -> str | None:
    """The date the feed behind ``artifact`` was last actually downloaded.

    A full score's ``snapshot_date`` is that date. A sweep's is not: the sweep
    stamps the day it recomputed freshness, having fetched nothing. So the
    answer for a swept artifact is the fetch date it already carries, and
    reading ``snapshot_date`` off it instead reports the previous sweep.

    That is what the field did, and sweeps run every cycle, so the claim was
    almost always "fetched yesterday". Measured against the published store on
    2026-09-13: of 472 records published as freshness recomputes, 468 named
    ``feed_fetched_date: 2026-09-12`` while their feeds had not been downloaded
    since 2026-08-10 -- unchanged ``feed_sha256`` across the whole window. The
    field exists so a consumer "never mistakes it for a fresh validation"; a
    date one day old says exactly that.
    """
    prior = artifact.get("recompute")
    if isinstance(prior, dict) and prior.get("kind") == "freshness":
        fetched = prior.get("feed_fetched_date")
        if isinstance(fetched, str) and fetched:
            return fetched
    snapshot = artifact.get("snapshot_date")
    return snapshot if isinstance(snapshot, str) else None


def _feed_dates(details: dict[str, Any]) -> FeedDates:
    # feed_publisher_name is not stored and not read by freshness(), so None.
    # seasonal_boundary round-trips through details (freshness() records it);
    # artifacts from before it existed default to False, the conservative read.
    return FeedDates(
        has_feed_info=bool(details.get("has_feed_info")),
        feed_publisher_name=None,
        feed_version=details.get("feed_version"),
        feed_start_date=_date(details.get("feed_start_date")),
        feed_end_date=_date(details.get("feed_end_date")),
        last_service_date=_date(details.get("last_service_date")),
        seasonal_boundary=bool(details.get("seasonal_boundary")),
    )


def is_mirror_copy(artifact: dict[str, Any]) -> bool:
    """True when the artifact's bytes came from the Mobility Database mirror."""
    fetch = artifact.get("fetch")
    return isinstance(fetch, dict) and fetch.get("source") == "mirror"


def can_resweep(artifact: dict[str, Any]) -> bool:
    """True when freshness was scored from real dates we can recompute against.

    A feed with no readable expiry (the `scorecard_no_expiry_date` case) stores
    no dates, so there is nothing to recompute and a full re-score is the only
    way its freshness changes.

    A Mobility Database mirror copy is always reswept, dates or not, because
    :func:`resweep` does not recompute it: it holds freshness out the way
    score.hold_mirror_freshness does (ADR 0075), so the grade turns partial
    rather than counting the copy's calendar, current or lapsed, as the
    agency's. Skipping it froze the copy's countdown at the last full score, a
    stale number standing in for "not re-measured". A copy whose freshness is
    already held is not measured, so it is not reswept again."""
    fresh = artifact.get("categories", {}).get("freshness", {})
    if fresh.get("status") != "measured":
        return False
    if is_mirror_copy(artifact):
        # Held, not recomputed (ADR 0075), so dates are not needed: a mirror
        # copy with no readable end date was scored 0, which is a value too.
        return True
    details = fresh.get("details", {})
    return bool(details.get("feed_end_date") or details.get("last_service_date"))


def carries_a_grade_the_scorer_would_refuse(artifact: dict[str, Any]) -> bool:
    """True when the categories this sweep would carry forward grade nothing.

    The sweep re-measures freshness and carries correctness, rider experience
    and realtime forward untouched, because those need a re-fetch to change.
    That is sound while the carried categories are a measurement. It is not when
    they grade an archive with no stops and no trips: ``score_feed_content``
    refuses to produce such a scorecard at all (``UnreadableFeedError``, #331),
    and a sweep that re-stamps one publishes today what no run today could.

    The two failures compound. A feed the scorer refuses writes no artifact, so
    the run leaves the old letter in place; the sweep then re-dates that letter
    every cycle, so a grade nobody can reproduce reads as current indefinitely
    and the refusal never gets the chance to take it down. Measured against the
    published store on 2026-09-13, ``boxcar`` published B 83.9 and
    ``fr-pan-14652`` D 69.3 this way, both stamped with that day's date over
    archives their own artifacts record as holding 0 stops and 0 trips --
    and ``corrections.yaml`` states of the first that "no run can publish an A,
    or anything else, here".

    Holding the artifact back stops the re-stamping. It does not retract what is
    already published: a withdrawal is a reviewed entry in ``corrections.yaml``,
    which is why the sweep names every record it holds back rather than skipping
    it quietly.
    """
    return grades_a_feed_with_nothing_in_it(artifact)


def needs_sweep(artifact: dict[str, Any], today: dt.date) -> bool:
    """True when a feed can be reswept and its latest score predates `today`.

    A feed already scored on the sweep date (a full run, or an earlier sweep the
    same day) is current, so re-sweeping would only restamp it and, worse, demote
    a full score to a freshness-only recompute. Skipping keeps the sweep safe to
    run alongside and after the daily full score, and makes repeat runs no-ops.

    False also for an artifact whose carried categories grade an archive with
    nothing in it, which the sweep must not re-publish under a new date; see
    :func:`carries_a_grade_the_scorer_would_refuse`."""
    if not can_resweep(artifact):
        return False
    if carries_a_grade_the_scorer_would_refuse(artifact):
        return False
    snapshot = artifact.get("snapshot_date")
    return not (isinstance(snapshot, str) and snapshot >= today.isoformat())


def resweep(artifact: dict[str, Any], today: dt.date) -> tuple[dict[str, Any], dict[str, Any]]:
    """Recompute freshness for `today` and re-derive the grade.

    Returns the new dated artifact and a summary of what moved. The caller
    decides whether to publish it (see cli `freshness-sweep`).
    """
    cats = artifact.get("categories", {})
    fresh_json = cats["freshness"]
    details = fresh_json.get("details", {})
    service_type = details.get("service_type", "fixed")

    # ADR 0075: a record last scored from a Mobility Database mirror copy was
    # scored that way because its own URL could not be downloaded. The copy's
    # calendar is not the agency's, and nothing fetches mirrors any more, so
    # its freshness is not measured: held out of the grade, never a value.
    hold_freshness = is_mirror_copy(artifact)
    has_dates = bool(details.get("feed_end_date") or details.get("last_service_date"))
    new_fresh = None
    if not hold_freshness or has_dates:
        # For a mirror copy this only dates the copy for the held entry's words
        # (lapsed or not); it is never graded.
        new_fresh = freshness(_feed_dates(details), today, service_type)
    if new_fresh is None and not hold_freshness:  # pragma: no cover
        # `_feed_dates` rebuilds from a published artifact whose freshness was
        # measured, so the date tables were there and freshness re-measures.
        # The guard keeps the sweep from silently rewriting a category into
        # nothing; a measured category cannot unmeasure.
        raise ValueError("re-scoring a measured freshness category produced no measurement")
    measured: list[CategoryResult] = []
    for name, cat in cats.items():
        if cat.get("status") != "measured":
            continue
        if name == "freshness":
            # A mirror copy with no readable end date is not recomputed; its
            # stored category is carried only so hold_mirror_freshness can hold
            # it out below.
            measured.append(new_fresh if new_fresh is not None else _category_from_json(cat))
            continue
        measured.append(_category_from_json(cat))

    new_cats = {name: dict(cat) for name, cat in cats.items()}
    # A mirror copy is held out exactly as the full run holds one
    # (score.build_scorecard_for_fetch): freshness becomes "not graded", the
    # failed download leads the fixes, and the grade is partial. Counting the
    # copy down, past zero or not, would grade its calendar as the agency's.
    hold = None
    if hold_freshness:
        fetch = artifact.get("fetch") or {}
        feed = artifact.get("feed")
        hold = hold_mirror_freshness(
            measured,
            fetch_source="mirror",
            configured_url=str((feed or {}).get("static_url") or ""),
            origin_error=fetch.get("origin_error"),
        )
    if hold is not None:
        kept, held, lead = hold
        card = build_scorecard(kept, held=held, lead_fix=lead).to_json()
        new_cats["freshness"] = card["categories"]["freshness"]
    elif new_fresh is not None and not hold_freshness:
        card = build_scorecard(measured).to_json()
        new_cats["freshness"] = {**new_fresh.to_json(), "weight": CATEGORY_WEIGHTS["freshness"]}
    else:  # pragma: no cover - a measured mirror copy always has a freshness to hold
        raise ValueError("a mirror copy's measured freshness could not be held")

    new_artifact = dict(artifact)
    new_artifact["categories"] = new_cats
    new_artifact["overall"] = card["overall"]
    new_artifact["top_fixes"] = card["top_fixes"]
    new_artifact["snapshot_date"] = today.isoformat()
    # Mark this as a freshness-only recompute, naming the date the feed was last
    # actually fetched, so a consumer never mistakes it for a fresh validation.
    # That date survives a chain of sweeps rather than advancing with each one
    # (last_fetched_date): a sweep downloads nothing, so it cannot be evidence
    # of a download.
    new_artifact["recompute"] = {
        "kind": "freshness",
        "as_of": today.isoformat(),
        "feed_fetched_date": last_fetched_date(artifact),
    }

    _rederive_expiry_verdicts(new_artifact)
    if hold is not None and isinstance(artifact.get("confidence"), dict):
        from .publish import confidence_after_hold

        new_artifact["confidence"] = confidence_after_hold(artifact["confidence"], new_cats)

    old = artifact.get("overall", {})
    summary = {
        "id": artifact.get("agency", {}).get("id"),
        "name": artifact.get("agency", {}).get("name"),
        "old_grade": old.get("grade"),
        "new_grade": card["overall"]["grade"],
        "old_score": old.get("score"),
        "new_score": card["overall"]["score"],
        "old_days": details.get("days_until_expiry"),
        # None once a mirror copy's freshness is held: the countdown is not
        # measured, so it is reported as absent, never as a number.
        "new_days": (new_cats["freshness"].get("details") or {}).get("days_until_expiry"),
        "grade_changed": old.get("grade") != card["overall"]["grade"],
    }
    return new_artifact, summary


def _rederive_expiry_verdicts(artifact: dict[str, Any]) -> None:
    """Re-derive the stored verdicts that quote the expiry countdown, in place.

    ``conformance`` and ``ntd_readiness`` each name the days left on the feed,
    read from the freshness category. Before this, the sweep rebuilt freshness,
    ``overall`` and ``top_fixes`` but copied both blocks forward from the last
    full score, so one record contradicted itself. SacRT's ``latest.json`` for
    2026-08-07 led with "Service data runs out in 8 day(s)" while both blocks
    still said 21 days, the count from the full score two weeks earlier.

    ``ntd_readiness`` is a US-only block (ADR 0026), so it is re-derived only
    where the full score attached it; the sweep must not invent one abroad.
    """
    from .ntd import assess as assess_ntd_readiness
    from .publish import _current_conformance

    artifact["conformance"] = _current_conformance(artifact)
    if isinstance(artifact.get("ntd_readiness"), dict):
        artifact["ntd_readiness"] = assess_ntd_readiness(artifact).to_dict()
