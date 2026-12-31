"""Tests for the top-of-scorecard Rider reality check lead ("valid spec, broken for riders")."""

from __future__ import annotations

from typing import Any

from scorecard_pipeline.consequence import (
    FeedContext,
    Ridership,
    ServedAreaNeed,
    SourceStamp,
)
from scorecard_pipeline.render_site import _render_agency, _rider_reality_lead


def _base_artifact() -> dict[str, Any]:
    return {
        "agency": {"id": "demo", "name": "Demo Transit", "country": "US"},
        "snapshot_date": "2026-08-07",
        "validator_version": "7.1.0",
        "rubric_version": "1.6",
        "overall": {"grade": "B", "score": 82.0},
        "feed": {"static_url": "https://example.org/gtfs.zip", "sha256": "b" * 64},
        "mode_profile": {"measured": True, "route_count": 14, "trip_count": 310, "modes": []},
        "categories": {
            "correctness": {"status": "measured", "score": 95.0, "findings": []},
            "freshness": {
                "status": "measured",
                "score": 95.0,
                "details": {"days_until_expiry": 90},
                "findings": [],
            },
            "completeness": {
                "status": "measured",
                "score": 88.0,
                "details": {"accessibility": {"stops_stated_pct": 95.0, "trips_stated_pct": 95.0}},
                "findings": [],
            },
            "realtime": {"status": "not_measured", "findings": []},
        },
        "top_fixes": [],
    }


def test_clean_feed_without_realtime_renders_no_rider_reality_lead() -> None:
    assert _rider_reality_lead(_base_artifact()) == ""


def test_spec_clean_feed_with_expiring_calendar_and_routability_leads_with_rider_gaps() -> None:
    art = _base_artifact()
    art["categories"]["freshness"]["details"]["days_until_expiry"] = -5
    art["routability"] = {
        "measured": True,
        "findings": [
            {
                "code": "scorecard_orphan_stops",
                "what": "12 stops are not served by any scheduled trip.",
                "why": "Riders see stops with no departures.",
                "fix": "Connect or remove unused stops.",
            }
        ],
    }
    ctx = FeedContext(
        ridership=Ridership(ntd_id="90142", annual_rider_trips=1250000, reason=""),
        need=ServedAreaNeed(tier=None, scale="", reason="not_joined_here"),
        ridership_source=SourceStamp(source="FTA NTD RY2024", as_of="2026-07-15"),
    )
    html = _rider_reality_lead(art, ctx)
    assert "Valid file, rider-facing gaps" in html
    assert "zero critical GTFS validator errors" in html
    assert "Service calendar ended 5 days ago (14 published routes)" in html
    assert "1,250,000 rider trips in a year" in html
    assert "Source: FTA NTD RY2024, as of 2026-07-15." in html
    assert "12 stops are not served by any scheduled trip." in html


def test_rider_reality_lead_sits_above_top_fixes_when_present() -> None:
    art = _base_artifact()
    art["categories"]["freshness"]["details"]["days_until_expiry"] = 9
    art["categories"]["completeness"]["details"]["accessibility"] = {
        "stops_stated_pct": 0.0,
        "trips_stated_pct": 0.0,
    }
    page = _render_agency(art)
    assert page.index('id="rider-reality-h"') < page.index('id="fixes-h"')
    assert "Under the 28-day trip-planner coverage bar: 9 days" in page
    assert "Wheelchair access is unstated across stops and trips" in page
