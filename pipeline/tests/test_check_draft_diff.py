"""Tests for the client-side Draft vs. Live scorecard pre-publish comparison on /check/."""

from __future__ import annotations

from scorecard_pipeline.pages_tools import _render_check_page
from scorecard_pipeline.render_site import _render_agency


def test_check_page_includes_accessible_agency_comparison_controls() -> None:
    catalog = [
        {"id": "unitrans", "name": "Unitrans", "state": "California"},
        {"id": "yolobus", "name": "Yolobus", "state": "California"},
    ]
    html = _render_check_page(catalog)
    assert 'id="check-agency-filter"' in html
    assert 'for="check-agency-filter"' in html
    assert 'id="check-agency"' in html
    assert 'for="check-agency"' in html
    assert '<option value="unitrans">Unitrans (California)</option>' in html
    assert '<option value="yolobus">Yolobus (California)</option>' in html
    assert 'id="check-diff-result"' in html
    assert "/compare/agencies.json" in html
    assert "Draft vs. currently published scorecard" in html
    assert "Copy acceptance summary" in html
    assert "Same file alert:" in html
    assert "nothing is uploaded" in html.lower()


def test_agency_scorecard_links_preselected_draft_zip_check() -> None:
    artifact = {
        "agency": {"id": "yolobus", "name": "Yolobus", "country": "US"},
        "snapshot_date": "2026-08-07",
        "validator_version": "7.1.0",
        "rubric_version": "1.6",
        "overall": {"grade": "B", "score": 84.0},
        "feed": {"static_url": "https://example.org/gtfs.zip", "sha256": "a" * 64},
        "categories": {
            "correctness": {"status": "measured", "score": 90.0, "findings": []},
            "freshness": {
                "status": "measured",
                "score": 80.0,
                "details": {"days_until_expiry": 45},
                "findings": [],
            },
            "completeness": {"status": "measured", "score": 82.0, "details": {}, "findings": []},
            "realtime": {"status": "not_measured", "findings": []},
        },
        "top_fixes": [],
    }
    html = _render_agency(artifact)
    assert 'href="/check/?agency=yolobus">Check draft zip</a>' in html
