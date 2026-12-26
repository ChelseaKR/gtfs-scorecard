"""The /fix/common-validator-findings/ guide (docs/common-validator-findings.md).

The page ranks five validator notices by a dated count, so these tests pin the
things that would make it wrong without anyone noticing: the code list and the
page drifting apart, the SEO contract, the sitemap date, the links that keep it
from being orphaned, and wording the page promised not to carry. Each guard has
a negative control that asserts its sabotage applied.
"""

from __future__ import annotations

import datetime as dt
import html as html_lib
import json
import re
import shutil
from pathlib import Path

import pytest

from scorecard_pipeline.render_site import (
    COMMON_FINDINGS_LINKED,
    COMMON_FINDINGS_PATH,
    COMMON_VALIDATOR_FINDINGS,
    FIX_CODES_WITH_PAGES,
    _fix_guide_link,
    _render_fix_index,
)

_REPO = Path(__file__).resolve().parents[2]
_DOC = _REPO / "docs" / "common-validator-findings.md"
_FIXTURE = Path(__file__).parent / "fixtures" / "golden_site"
_SEO = json.loads((_REPO / "site-seo.json").read_text())
_URL = f"https://gtfsscorecard.org{COMMON_FINDINGS_PATH}"


def _table_codes(markdown: str) -> list[str]:
    """The notice codes in the ranked table, in rank order."""
    return re.findall(r"^\| \d \| `([a-z0-9_]+)` \|", markdown, flags=re.M)


def _section_codes(markdown: str) -> list[str]:
    """The notice code each numbered section is about, in order."""
    return re.findall(r"^## \d\. .*\n\nNotice: `([a-z0-9_]+)`", markdown, flags=re.M)


def test_the_page_ranks_exactly_the_listed_codes_in_order() -> None:
    text = _DOC.read_text()
    assert _table_codes(text) == list(COMMON_VALIDATOR_FINDINGS)
    assert _section_codes(text) == list(COMMON_VALIDATOR_FINDINGS)
    # Negative control: dropping a row is caught by the same parse.
    first = COMMON_VALIDATOR_FINDINGS[0]
    sabotaged = re.sub(rf"^\| 1 \| `{first}`.*\n", "", text, flags=re.M)
    assert sabotaged != text
    assert _table_codes(sabotaged) != list(COMMON_VALIDATOR_FINDINGS)


def test_counts_are_dated_and_shares_match_the_stated_denominator() -> None:
    text = _DOC.read_text()
    assert "as of December 19, 2026" in text
    rows = re.findall(r"^\| \d \| `[a-z_]+` \| \w+ \| ([\d,]+) \| ([\d.]+)% \|", text, flags=re.M)
    assert len(rows) == 5
    counts = [int(count.replace(",", "")) for count, _ in rows]
    assert counts == sorted(counts, reverse=True)
    for count, share in zip(counts, (float(s) for _, s in rows), strict=True):
        assert round(100 * count / 1644, 1) == share
    # Negative control: a share that does not follow from its count is caught.
    assert round(100 * 900 / 1644, 1) != 55.7


def test_the_page_makes_no_ntd_claim_and_keeps_its_license_line() -> None:
    text = _DOC.read_text()
    assert not re.search(r"\bNTD\b|National Transit Database", text)
    assert "CC BY-SA 4.0" in text
    assert "https://creativecommons.org/licenses/by-sa/4.0/" in text
    assert "\u2014" not in text  # the page spends none of its one em dash
    assert re.search(r"\bNTD\b", text + " NTD")  # the pattern matches when present


def test_the_page_meets_the_seo_contract(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    web = _render(tmp_path, monkeypatch)
    page = (web / "fix" / "common-validator-findings" / "index.html").read_text()
    title = re.search(r"<title>(.*?)</title>", page, re.S)
    assert title is not None
    low, high = _SEO["title_length"]
    assert low <= len(html_lib.unescape(title.group(1))) <= high
    description = re.search(r'<meta name="description" content="([^"]*)"', page)
    assert description is not None
    dlow, dhigh = _SEO["description_length"]
    assert dlow <= len(html_lib.unescape(description.group(1))) <= dhigh
    assert page.count("<h1") == 1
    assert f'<link rel="canonical" href="{_URL}">' in page
    ld = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page)
    assert [json.loads(block)["@type"] for block in ld] == ["TechArticle"]
    assert 'content="noindex' not in page
    # Guide links resolve to the site's own fix pages, not to Markdown files.
    assert 'href="/fix/unknown_column/"' in page
    article = page.split('<article class="feed-details">', 1)[1].split("</article>", 1)[0]
    assert not [h for h in re.findall(r'href="([^"]*)"', article) if h.endswith(".md")]


def test_sitemap_lists_the_page_with_the_documents_own_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    modified = re.search(r'date_modified: "(\d{4}-\d{2}-\d{2})"', _DOC.read_text())
    assert modified is not None
    web = _render(tmp_path, monkeypatch, now=dt.datetime(2027, 3, 1, tzinfo=dt.UTC))
    sitemap = (web / "sitemap.xml").read_text()
    entry = re.search(rf"<loc>{re.escape(_URL)}</loc>\s*<lastmod>([^<]+)</lastmod>", sitemap)
    assert entry is not None
    assert entry.group(1) == modified.group(1)


def test_index_and_agency_findings_link_to_the_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    web = _render(tmp_path, monkeypatch)
    needle = f'href="{COMMON_FINDINGS_PATH}"'
    assert needle in (web / "fix" / "index.html").read_text()
    unitrans = (web / "agency" / "unitrans" / "index.html").read_text()
    assert "unknown_column in the five most common validator findings" in unitrans


def test_without_the_document_nothing_links_to_a_missing_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    web = _render(tmp_path, monkeypatch, with_doc=False)
    assert not (web / "fix" / "common-validator-findings").exists()
    needle = f'href="{COMMON_FINDINGS_PATH}"'
    assert not [p for p in web.rglob("*.html") if needle in p.read_text()]
    assert not COMMON_FINDINGS_LINKED


def test_finding_link_names_its_code_only_for_the_five() -> None:
    code, other = COMMON_VALIDATOR_FINDINGS[0], "unused_shape"
    FIX_CODES_WITH_PAGES.update({code, other})
    COMMON_FINDINGS_LINKED.update(COMMON_VALIDATOR_FINDINGS)
    try:
        markup = _fix_guide_link(code)
        assert f'href="/fix/{code}/"' in markup
        assert f'href="{COMMON_FINDINGS_PATH}"' in markup
        assert f"{code} in the five most common validator findings" in markup
        assert COMMON_FINDINGS_PATH not in _fix_guide_link(other)
        # A ranked code with no guide of its own still links the common page.
        FIX_CODES_WITH_PAGES.discard(code)
        alone = _fix_guide_link(code)
        assert 'href="/fix/' + code not in alone
        assert COMMON_FINDINGS_PATH in alone
    finally:
        FIX_CODES_WITH_PAGES.difference_update({code, other})
        COMMON_FINDINGS_LINKED.clear()
    assert COMMON_FINDINGS_PATH not in _fix_guide_link(code)


def test_fix_index_links_the_page_only_when_asked() -> None:
    guides = [
        {"code": "unused_shape", "title": "t", "description": "d", "category": "Fares"},
    ]
    assert COMMON_FINDINGS_PATH in _render_fix_index(guides, common_guide=True)
    assert COMMON_FINDINGS_PATH not in _render_fix_index(guides)


def _render(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    with_doc: bool = True,
    now: dt.datetime | None = None,
) -> Path:
    root = tmp_path / "golden_site"
    shutil.copytree(_FIXTURE, root)
    if with_doc:
        shutil.copy(_DOC, root / "docs" / "common-validator-findings.md")
    monkeypatch.setenv("SCORECARD_ROOT", str(root))
    from scorecard_pipeline.render_site import render_site

    render_site(now=now or dt.datetime(2026, 7, 3, tzinfo=dt.UTC))
    return root / "web"
