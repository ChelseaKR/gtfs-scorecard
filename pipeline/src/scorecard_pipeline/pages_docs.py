"""Fix guides, methodology/how-to-read, crosswalk, status, accessibility, press,
procurement, corrections, claim, and Spanish lookup page renderers.

Extracted from render_site.py to keep documentation and governance page
families modular.
"""

from __future__ import annotations

# ruff: noqa: E501
import datetime as dt
import html as html_lib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from markdown_it import MarkdownIt
from yaml.nodes import MappingNode, ScalarNode

from .i18n import load_catalog
from .instance import ORG_NAME
from .mobilitydb import canonical_state
from .pages_programs import _bundle_pointer
from .rule_links import (
    rule_link_for,
)
from .site_shell import (
    _SOCIAL_IMAGE_HEIGHT,
    _SOCIAL_IMAGE_URL,
    _SOCIAL_IMAGE_WIDTH,
    BASE_URL,
    _breadcrumb,
    _grade_class,
    _page,
    _repo_root,
    esc,
    utc_stamp,
)
from .site_shell import (
    SEO_TITLE_MAX_LENGTH as _TITLE_MAX,
)


def _route_rule() -> str:
    from . import render_site as _rs

    return _rs._route_rule()


def _fix_rule_reference(code: str) -> str:
    from . import render_site as _rs

    return _rs._fix_rule_reference(code)


def _service_bar_chart(*args: Any, **kwargs: Any) -> str:
    from . import render_site as _rs

    return _rs._service_bar_chart(*args, **kwargs)


def _bucket_chart(*args: Any, **kwargs: Any) -> str:
    from . import render_site as _rs

    return _rs._bucket_chart(*args, **kwargs)


def _ago(now: dt.datetime, then: dt.datetime) -> str:
    from . import render_site as _rs

    return _rs._ago(now, then)


def _finding_context_script() -> str:
    from . import render_site as _rs

    return _rs._FINDING_CONTEXT_SCRIPT


def _common_findings_path() -> str:
    from . import render_site as _rs

    return _rs.COMMON_FINDINGS_PATH


def _enable_common_findings_links() -> None:
    from . import render_site as _rs

    _rs.COMMON_FINDINGS_LINKED.update(_rs.COMMON_VALIDATOR_FINDINGS)


# --- CommonMark rendering for the fix knowledge base ---------------------------

_FIX_MARKDOWN = MarkdownIt("commonmark", {"html": False, "linkify": False}).enable("table")
_AUTHORED_FRONT_MATTER = re.compile(
    r"\A---\r?\n(?P<header>.*?)(?:\r?\n)---(?:\r?\n|\Z)",
    flags=re.DOTALL,
)
_AUTHORED_DATE_KEYS = frozenset({"date_published", "date_modified"})
_MONTH_NAMES = (
    "",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


@dataclass(frozen=True)
class _AuthoredMarkdown:
    """Markdown body with dates supplied and reviewed by its author."""

    body: str
    date_published: str
    date_modified: str


def _parse_authored_date(value: object, *, field: str, source: str) -> str:
    if isinstance(value, dt.datetime):
        raise ValueError(f"{source}: {field} must be an ISO date, not a timestamp")
    if isinstance(value, dt.date):
        return value.isoformat()
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError(f"{source}: {field} must use YYYY-MM-DD")
    try:
        parsed = dt.date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{source}: {field} is not a valid calendar date") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{source}: {field} must use canonical YYYY-MM-DD")
    return value


def _load_authored_metadata(header: str, source: str) -> dict[str, object]:
    try:
        node = yaml.compose(header)
    except yaml.YAMLError as exc:
        raise ValueError(f"{source}: authored front matter is invalid YAML") from exc
    if not isinstance(node, MappingNode):
        raise ValueError(f"{source}: authored front matter must be a mapping")

    keys: list[str] = []
    for key_node, _value_node in node.value:
        if not isinstance(key_node, ScalarNode) or key_node.tag != "tag:yaml.org,2002:str":
            raise ValueError(f"{source}: authored front matter keys must be strings")
        key = key_node.value
        if key in keys:
            raise ValueError(f"{source}: duplicate authored front matter key {key!r}")
        keys.append(key)

    actual_keys = set(keys)
    unknown = sorted(actual_keys - _AUTHORED_DATE_KEYS)
    missing = sorted(_AUTHORED_DATE_KEYS - actual_keys)
    if unknown:
        raise ValueError(f"{source}: unknown authored front matter keys: {', '.join(unknown)}")
    if missing:
        raise ValueError(f"{source}: missing authored front matter keys: {', '.join(missing)}")
    try:
        metadata = yaml.safe_load(header)
    except yaml.YAMLError as exc:
        raise ValueError(f"{source}: authored front matter is invalid YAML") from exc
    if not isinstance(metadata, dict):
        raise ValueError(f"{source}: authored front matter must be a mapping")
    return {key: metadata[key] for key in keys}


def _parse_authored_markdown(text: str, source: str) -> _AuthoredMarkdown:
    """Parse strict leading YAML dates without leaking metadata into article prose."""
    match = _AUTHORED_FRONT_MATTER.match(text)
    if match is None:
        if text.startswith("---"):
            raise ValueError(f"{source}: authored front matter has no exact closing delimiter")
        raise ValueError(f"{source}: authored Markdown must start with YAML front matter")

    metadata = _load_authored_metadata(match.group("header"), source)
    date_published = _parse_authored_date(
        metadata["date_published"],
        field="date_published",
        source=source,
    )
    date_modified = _parse_authored_date(
        metadata["date_modified"],
        field="date_modified",
        source=source,
    )
    if date_modified < date_published:
        raise ValueError(f"{source}: date_modified cannot be before date_published")
    return _AuthoredMarkdown(
        body=text[match.end() :],
        date_published=date_published,
        date_modified=date_modified,
    )


def _authored_dates_html(document: _AuthoredMarkdown) -> str:
    def visible_date(value: str) -> str:
        date = dt.date.fromisoformat(value)
        return f"{date.day} {_MONTH_NAMES[date.month]} {date.year}"

    return (
        '<p class="fineprint article-dates">Published: '
        f'<time datetime="{document.date_published}">'
        f"{visible_date(document.date_published)}</time>. "
        "Last reviewed: "
        f'<time datetime="{document.date_modified}">'
        f"{visible_date(document.date_modified)}</time>.</p>"
    )


def _insert_authored_dates(body_html: str, document: _AuthoredMarkdown) -> str:
    dates = _authored_dates_html(document)
    if "</h1>" not in body_html:
        return dates + body_html
    return body_html.replace("</h1>", f"</h1>{dates}", 1)


def _plain_html_text(fragment: str) -> str:
    text = html_lib.unescape(re.sub(r"<[^>]+>", "", fragment))
    return re.sub(r"\s+", " ", text).strip()


def _md_to_html(md: str) -> tuple[str, str]:
    """Render trusted authored Markdown and return the body plus its first H1.

    CommonMark preserves wrapped paragraphs and list continuation lines. Raw
    HTML stays disabled so a guide cannot inject arbitrary page markup.
    """
    md = re.sub(r"\]\(([a-z0-9_]+)\.md\)", r"](/fix/\1/)", md)
    tokens = _FIX_MARKDOWN.parse(md)
    title = ""
    for index, token in enumerate(tokens[:-1]):
        next_token = tokens[index + 1]
        if token.type == "heading_open" and token.tag == "h1" and next_token.type == "inline":
            title = next_token.content.strip()
            break
    body = _FIX_MARKDOWN.render(md).strip()
    body = body.replace("<h2>", '<h2 class="section-title">')
    body = body.replace("<h3>", '<h3 class="section-subtitle">')
    body = body.replace("<table>", '<table class="leaderboard">')
    return body, title


def _fix_description(body_html: str, code: str) -> str:
    """Use the first explanatory paragraph, never the finding-code line."""
    for paragraph in re.findall(r"<p>(.*?)</p>", body_html, flags=re.DOTALL):
        text = _plain_html_text(paragraph)
        if not text or text.lower().startswith("code:"):
            continue
        if len(text) > 155:
            text = text[:152].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
        return text
    return f"What the GTFS data-quality finding {code} means and how to fix it."


def _fix_article_about(code: str) -> dict[str, str]:
    """Describe a fix article without overstating the finding's provenance."""
    link = rule_link_for(code)
    if link is not None and link.is_validator:
        notice = link.canonical or code
        name = f"GTFS validator notice {notice}"
    else:
        name = f"GTFS data-quality finding {code}"
    return {"@type": "Thing", "name": name}


def _fix_category(code: str) -> str:
    if any(term in code for term in ("calendar", "service", "feed_expiration", "feed_info")):
        return "Service dates and freshness"
    if any(term in code for term in ("wheelchair", "pathway", "accessible")):
        return "Accessibility"
    if any(term in code for term in ("shape", "stop", "route", "trip", "travel")):
        return "Routes, stops, and shapes"
    if any(term in code for term in ("fare", "currency")):
        return "Fares"
    return "Feed structure and publishing"


def _tech_article_jsonld(
    *,
    headline: str,
    description: str,
    canonical: str,
    about: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Build the stable identity shared by crawlable practitioner articles.

    Publication dates are intentionally outside this helper so their
    provenance and lifecycle stay with the authored-content renderer.
    """
    article: dict[str, Any] = {
        "@context": "https://schema.org",
        "@type": "TechArticle",
        "headline": headline,
        "description": description,
        "url": canonical,
        "image": {
            "@type": "ImageObject",
            "url": _SOCIAL_IMAGE_URL,
            "width": _SOCIAL_IMAGE_WIDTH,
            "height": _SOCIAL_IMAGE_HEIGHT,
        },
        "author": {"@type": "Organization", "name": ORG_NAME, "url": BASE_URL},
        "publisher": {"@type": "Organization", "name": ORG_NAME, "url": BASE_URL},
        "mainEntityOfPage": canonical,
    }
    if about is not None:
        article["about"] = about
    return article


def _render_fix_index(guides: list[dict[str, str]], *, common_guide: bool = False) -> str:
    """Topic hub for the curated GTFS errors and fixes knowledge base."""
    common = (
        f'<p>New to these reports? Start with <a href="{_common_findings_path()}">'
        "Fix the five most common validator findings</a>.</p>"
        if common_guide
        else ""
    )
    grouped: dict[str, list[dict[str, str]]] = {}
    for guide in guides:
        grouped.setdefault(guide["category"], []).append(guide)
    order = [
        "Service dates and freshness",
        "Accessibility",
        "Routes, stops, and shapes",
        "Fares",
        "Feed structure and publishing",
    ]
    sections: list[str] = []
    for category in order:
        entries = grouped.get(category, [])
        if not entries:
            continue
        items = "".join(
            '<li class="finding">'
            f'<p class="what"><a href="/fix/{esc(entry["code"])}/">'
            f"{esc(entry['title'])}</a></p>"
            f'<p class="why">{esc(entry["description"])}</p>'
            f'<p class="code">Finding code: {esc(entry["code"])}</p></li>'
            for entry in entries
        )
        section_id = f"fix-{len(sections)}"
        sections.append(
            f'<section aria-labelledby="{section_id}"><h2 class="section-title" '
            f'id="{section_id}">{esc(category)}</h2><ul class="findings">{items}</ul></section>'
        )
    canonical = f"{BASE_URL}/fix/"
    body = f"""    {_breadcrumb([("Home", "/"), ("GTFS errors and fixes", None)])}
    <a class="backlink" href="/problems/">&larr; Common problems</a>
    <h1 class="page-title">GTFS errors and fixes.</h1>
    <p class="page-lede">Plain-language guides to GTFS findings and data gaps that
    affect riders most. Start with the code on your scorecard, then follow the steps and
    republish the feed.</p>
    {common}{"".join(sections)}"""
    jsonld = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "name": "GTFS errors and fixes",
        "description": "Plain-language guides for common GTFS findings.",
        "url": canonical,
        "hasPart": [
            {"@type": "TechArticle", "name": guide["title"], "url": f"{canonical}{guide['code']}/"}
            for guide in guides
        ],
    }
    return _page(
        title="GTFS errors and fixes — GTFS Scorecard",
        description="Plain-language guides for common GTFS findings, with rider impact, repair steps, and what to check after republishing.",
        canonical=canonical,
        body=body,
        jsonld=jsonld,
    )


def _render_fix(code: str, document: _AuthoredMarkdown) -> str:
    canonical = f"{BASE_URL}/fix/{code}/"
    body_html, title_text = _md_to_html(document.body)
    title_text = title_text or f"Fix: {code}"
    desc = _fix_description(body_html, code)
    body_html = _insert_authored_dates(body_html, document)
    crumb = _breadcrumb([("Home", "/"), ("GTFS errors and fixes", "/fix/"), (f"Fix: {code}", None)])
    after_republish = (
        '<section aria-labelledby="afterfix-h"><h2 class="section-title" id="afterfix-h">'
        "After you republish</h2>"
        "<p>Once the changed feed is live at your published URL, the next scorecard run "
        "checks it again. When the same complete producer contract no longer reports this "
        "finding, it can be recorded as a dated finding clearance. That confirms the later "
        "feed state, not who changed the feed or why.</p></section>"
    )
    fix_context = (
        f'<aside class="fix-context" id="finding-handoff" data-fix-context="{esc(code)}" hidden>'
        '<p class="handoff-kicker">Selected finding</p>'
        f"<h2>Keep {esc(code)} attached to the agency record</h2>"
        "<p>Agency record: <code data-context-agency></code>. Use this guide, publish the "
        "changed feed, then return to the selected scorecard for the comparable recheck.</p>"
        '<nav class="handoff-links" aria-label="Selected agency links">'
        '<a data-context-target="scorecard" href="/agencies/">Scorecard</a>'
        '<a data-context-target="brief" href="/agencies/">Call brief</a>'
        '<a data-context-target="board" href="/agencies/">Board view</a>'
        '<a data-context-target="history" href="/agencies/">Feed history</a>'
        "</nav></aside>"
    )
    body = f"""    {crumb}
    <a class="backlink" href="/fix/">&larr; All GTFS fixes</a>
    {fix_context}
    <article class="feed-details">{body_html}{_fix_rule_reference(code)}{after_republish}</article>
    {_finding_context_script()}"""
    jsonld = _tech_article_jsonld(
        headline=title_text,
        description=desc,
        canonical=canonical,
        about=_fix_article_about(code),
    )
    jsonld["datePublished"] = document.date_published
    jsonld["dateModified"] = document.date_modified
    return _page(
        title=f"{title_text} — GTFS Scorecard",
        description=desc,
        canonical=canonical,
        body=body,
        jsonld=jsonld,
    )


def _render_crosswalk_page(document: _AuthoredMarkdown) -> str:
    """The standards crosswalk (docs/crosswalk.md) as a crawlable page.

    Previously linked only as a raw GitHub blob from agency pages; rendering it
    on-site puts it in the sitemap and gives it the same JSON-LD/meta treatment
    as every other page, for the same reason /fix/<code>/ pages exist rather
    than pointing at the Markdown source."""
    canonical = f"{BASE_URL}/crosswalk/"
    body_html, title_text = _md_to_html(document.body)
    title_text = title_text or "How the grade maps to the standards"
    para = next((re.sub("<[^>]+>", "", p) for p in re.findall(r"<p>(.*?)</p>", body_html)), "")
    desc = (
        para[:155]
        or "How the scorecard's categories map to NTD, California's "
        "guidelines, the GTFS Grading Scheme, and Google Transit."
    ).strip()
    body_html = _insert_authored_dates(body_html, document)
    crumb = _breadcrumb([("Home", "/"), ("How to read this", "/how-to-read/"), ("Crosswalk", None)])
    body = f"""    {crumb}
    <article class="feed-details">{body_html}</article>"""
    jsonld = _tech_article_jsonld(
        headline=title_text,
        description=desc,
        canonical=canonical,
    )
    jsonld["datePublished"] = document.date_published
    jsonld["dateModified"] = document.date_modified
    return _page(
        title=f"{title_text} — GTFS Scorecard",
        description=desc,
        canonical=canonical,
        body=body,
        jsonld=jsonld,
    )


#: Meta description for /fix/common-validator-findings/ (50-155 characters).
COMMON_FINDINGS_DESCRIPTION = (
    "The five gtfs-validator notices found in the most feeds on the scorecard, "
    "with counts and the usual fix for each one."
)


def _render_common_findings_page(document: _AuthoredMarkdown) -> str:
    """The five most common validator findings (docs/common-validator-findings.md).

    The counts are authored and dated in the document; /problems/ carries the
    live ones. Like /gtfs-validator/, the H1 is the page title and drops the
    site name when both will not fit the title budget."""
    canonical = f"{BASE_URL}{_common_findings_path()}"
    body_html, title_text = _md_to_html(document.body)
    title_text = title_text or "Fix the five most common validator findings"
    branded = f"{title_text} — GTFS Scorecard"
    page_title = branded if len(branded) <= _TITLE_MAX else title_text
    body_html = _insert_authored_dates(body_html, document)
    crumb = _breadcrumb(
        [("Home", "/"), ("GTFS errors and fixes", "/fix/"), ("Most common findings", None)]
    )
    body = f"""    {crumb}
    <a class="backlink" href="/fix/">&larr; All GTFS fixes</a>
    <article class="feed-details">{body_html}</article>"""
    jsonld = _tech_article_jsonld(
        headline=title_text,
        description=COMMON_FINDINGS_DESCRIPTION,
        canonical=canonical,
    )
    jsonld["datePublished"] = document.date_published
    jsonld["dateModified"] = document.date_modified
    return _page(
        title=page_title,
        description=COMMON_FINDINGS_DESCRIPTION,
        canonical=canonical,
        body=body,
        jsonld=jsonld,
    )


def _write_common_findings_page(root: Path, write: Callable[..., None]) -> bool:
    """Write the common-findings guide when its document exists, list it in the
    sitemap with the authored ``date_modified``, and turn on the finding links
    to it. Returns whether the page was written. Kept out of render_site() so
    the orchestrator gains no branch (docs/lint-complexity-ratchet.md)."""
    common_file = root / "docs" / "common-validator-findings.md"
    if not common_file.exists():
        return False
    document = _parse_authored_markdown(common_file.read_text(), str(common_file))
    write(
        "fix/common-validator-findings/index.html",
        _render_common_findings_page(document),
        f"{BASE_URL}{_common_findings_path()}",
        lastmod=document.date_modified,
    )
    _enable_common_findings_links()
    return True


#: Meta description for /gtfs-validator/ (50-155 characters by site-seo.json).
VALIDATOR_PAGE_DESCRIPTION = (
    "How the MobilityData GTFS validator checks a feed, what its notices mean in plain "
    "English, and what the scorecard grade adds."
)


def _render_validator_page(document: _AuthoredMarkdown) -> str:
    """The GTFS validator explainer (docs/gtfs-validator.md) as a crawlable page.

    Answers the "gtfs validator" / "gtfs feed validator" search intent with what
    the scorecard does with the canonical MobilityData validator. Every claim in
    the Markdown is backed by docs/rubric.md, the About page, the pre-publish
    check, or the one-off score request page (tests/test_validator_page.py pins
    that). The sitemap ``<lastmod>`` is the document's authored ``date_modified``,
    the same rule the crosswalk follows, never the render clock."""
    canonical = f"{BASE_URL}/gtfs-validator/"
    body_html, title_text = _md_to_html(document.body)
    title_text = title_text or "GTFS validator: check a feed and read the results"
    desc = VALIDATOR_PAGE_DESCRIPTION
    # ADR 0081: this is the one page meant to answer "gtfs validator", so its
    # title is the document's H1 and drops the site name when both will not fit.
    branded = f"{title_text} — GTFS Scorecard"
    page_title = branded if len(branded) <= _TITLE_MAX else title_text
    body_html = _insert_authored_dates(body_html, document)
    crumb = _breadcrumb([("Home", "/"), ("Tools", "/tools/"), ("GTFS validator", None)])
    body = f"""    {crumb}
    <article class="feed-details">{body_html}</article>"""
    jsonld = _tech_article_jsonld(
        headline=title_text,
        description=desc,
        canonical=canonical,
    )
    jsonld["datePublished"] = document.date_published
    jsonld["dateModified"] = document.date_modified
    return _page(
        title=page_title,
        description=desc,
        canonical=canonical,
        body=body,
        jsonld=jsonld,
    )


def _write_validator_page(root: Path, write: Callable[..., None]) -> None:
    """Write /gtfs-validator/ and list it in the sitemap with the document's
    authored ``date_modified`` as ``<lastmod>``. A checkout without the document
    renders without the page, as the crosswalk does."""
    validator_file = root / "docs" / "gtfs-validator.md"
    if not validator_file.exists():
        return
    document = _parse_authored_markdown(validator_file.read_text(), str(validator_file))
    write(
        "gtfs-validator/index.html",
        _render_validator_page(document),
        f"{BASE_URL}/gtfs-validator/",
        lastmod=document.date_modified,
    )


def _render_claim_page() -> str:
    """Explain the evidence-backed correction and agency-claim process.

    Claims are deliberately reviewed by a person. Opening an issue proves
    neither employment nor control of a feed, so this page names the accepted
    proof paths and the public status language before collecting a request.
    """
    canonical = f"{BASE_URL}/claim/"
    issue_url = (
        "https://github.com/ChelseaKR/gtfs-scorecard/issues/new"
        "?template=claim-agency.yml&labels=agency-claim"
    )
    body = f"""    {_breadcrumb([("Home", "/"), ("Correct or claim a listing", None)])}
    <a class="backlink" href="/agencies/">&larr; All agencies</a>
    <h1 class="page-title">Correct or claim an agency listing</h1>
    <p class="page-lede">Tell us when a name, feed URL, service status, or other
    listing detail is wrong. Agency staff can also ask to become the verified
    contact for a listing. A request is not treated as proof by itself.</p>

    {_route_rule()}
    <section aria-labelledby="correction-h"><h2 class="section-title" id="correction-h">Corrections do not require a claim</h2>
    <p>Anyone can report a factual error. Link to the agency's official website,
    public feed page, procurement record, or another source that lets a reviewer
    confirm the change. We correct supported facts without requiring the agency
    to create or maintain an account.</p></section>

    <section aria-labelledby="proof-h"><h2 class="section-title" id="proof-h">How an agency claim is verified</h2>
    <p>Use one of these proof paths. Do not put private email addresses, access
    tokens, or credentials in a public issue.</p>
    <ul>
      <li><strong>Official webpage:</strong> publish a short confirmation or the
      scorecard URL on an agency-controlled website.</li>
      <li><strong>Feed-host proof:</strong> place the one-time text supplied by a
      reviewer at the public feed host or in an adjacent public file.</li>
      <li><strong>Official-domain email:</strong> send confirmation privately from
      an agency-controlled domain after opening the issue.</li>
    </ul>
    <p>Until a reviewer checks one of those paths, the request remains
    <strong>unverified</strong>. Verification confirms the contact's relationship
    to the listing; it does not endorse the score or change the rubric.</p></section>

    <section aria-labelledby="review-h"><h2 class="section-title" id="review-h">What happens next</h2>
    <ol>
      <li>Open a request and describe the exact correction or claim.</li>
      <li>A maintainer checks the public evidence and may ask for one missing detail.</li>
      <li>The underlying registry is changed in a reviewed pull request, leaving a public audit trail.</li>
      <li>The next scoring run republishes the listing. Removal requests are handled under the same policy.</li>
    </ol>
    <p><a class="download-btn" id="claim-issue-link" href="{issue_url}">Open a correction or claim request</a></p>
    <p class="fineprint">Public issues are appropriate for public facts only. For
    private proof, open the issue without the private detail and use the maintainer
    contact it provides.</p></section>

    <script>
    (function () {{
      var agency = new URLSearchParams(window.location.search).get("agency");
      if (!agency || !/^[a-z0-9][a-z0-9-]{{0,119}}$/.test(agency)) return;
      var link = document.getElementById("claim-issue-link");
      link.href += "&title=" + encodeURIComponent("Correct or claim: " + agency);
      var note = document.createElement("p");
      note.className = "fineprint";
      note.textContent = "Listing selected: " + agency;
      link.parentNode.insertBefore(note, link);
    }})();
    </script>"""
    return _page(
        title="Correct or claim a transit agency listing | GTFS Scorecard",
        description=(
            "Report a GTFS listing correction or verify an agency contact using "
            "public evidence, feed-host proof, or official-domain email."
        ),
        canonical=canonical,
        body=body,
        jsonld={
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": "Correct or claim a transit agency listing",
            "url": canonical,
            "isPartOf": {"@type": "WebSite", "name": "GTFS Scorecard", "url": BASE_URL},
        },
    )


def _render_not_found_page() -> str:
    """The page the host serves for any address that does not exist.

    GitHub Pages looks for ``404.html`` at the site root and serves it, with a
    404 status, at whatever address was asked for. Without one it serves its
    own stock page, which has none of this site's navigation and no page
    language. This one is the shared shell and three ways to start again.

    Two constraints follow from where it is served. Every address in it must
    be absolute, because a relative one would be resolved against the missing
    path; ``_page`` already writes its stylesheet, scripts and links that way.
    And it is not a search result: ``noindex``, and ``render_site`` writes it
    without a sitemap entry. Its canonical names the file itself.
    """
    lede = (
        "Nothing is published at this address. The link may be out of date, "
        "or the page may have moved."
    )
    body = f"""    <h1 class="page-title">Page not found.</h1>
    <p class="page-lede">{esc(lede)}</p>
    <p class="report-actions">
      <a class="report-action report-action-primary" href="/agencies/">Find an agency</a>
      <a class="report-action" href="/app/">Search scorecards</a>
      <a class="report-action" href="/">Go to the home page</a>
    </p>"""
    return _page(
        title="Page not found — GTFS Scorecard",
        description=lede,
        canonical=f"{BASE_URL}/404.html",
        body=body,
        robots="noindex,follow",
    )


def _render_spanish_rider_page() -> str:
    """Spanish-first agency lookup, the first localized rider-facing surface."""
    text = load_catalog("es")
    canonical = f"{BASE_URL}/es/"
    body = f"""    <nav class="breadcrumb" aria-label="Migas de pan"><ol>
      <li><a href="/">GTFS Scorecard</a></li>
      <li><span aria-current="page">Espa&ntilde;ol</span></li>
    </ol></nav>
    <p><a href="/" hreflang="en" lang="en">Read this site in English</a></p>
    <h1 class="page-title">{esc(text["spanish_page_title"])}</h1>
    <p class="page-lede">{esc(text["spanish_page_lede"])}</p>

    {_route_rule()}
    <section class="feed-details" aria-labelledby="buscar-agencia">
      <h2 class="section-title" id="buscar-agencia">Busca tu agencia</h2>
      <form id="agency-search-es" class="check-form"
            data-ready="{esc(text["agency_search_ready"])}"
            data-error="{esc(text["agency_search_error"])}"
            data-missing="{esc(text["agency_search_missing"])}">
        <label for="agency-es">{esc(text["agency_search_label"])}</label>
        <input id="agency-es" name="agency" list="agency-options-es" autocomplete="off"
               placeholder="{esc(text["agency_search_placeholder"])}" required>
        <datalist id="agency-options-es"></datalist>
        <p><button type="submit" disabled>{esc(text["agency_search_button"])}</button></p>
        <p id="agency-status-es" class="form-status" role="status" aria-live="polite">
          {esc(text["agency_search_loading"])}
        </p>
      </form>
      <noscript><p><a href="/agencies/" hreflang="en">Abre el directorio completo (en ingl&eacute;s)</a>.</p></noscript>
    </section>

    <section aria-labelledby="que-significa">
      <h2 class="section-title" id="que-significa">Qu&eacute; significa la ficha</h2>
      <p>{esc(text["spanish_page_scope"])}</p>
      <ul>
        <li><strong>Vigencia:</strong> si el calendario publicado cubre los pr&oacute;ximos d&iacute;as.</li>
        <li><strong>Experiencia del pasajero:</strong> si el feed incluye nombres, destinos y datos de accesibilidad.</li>
        <li><strong>Correcciones:</strong> acciones concretas que la agencia o su proveedor puede revisar.</li>
      </ul>
      <p>Las fichas detalladas est&aacute;n disponibles actualmente en ingl&eacute;s. Los grados,
      las fechas y los valores num&eacute;ricos no cambian con el idioma.</p>
    </section>"""
    return _page(
        title=f"{text['spanish_page_title']} | GTFS Scorecard",
        description=str(text["spanish_page_lede"]),
        canonical=canonical,
        body=body,
        lang="es",
        head_extra=(
            '<link rel="alternate" hreflang="en" href="https://gtfsscorecard.org/">\n'
            '  <link rel="alternate" hreflang="es" href="https://gtfsscorecard.org/es/">\n'
            '  <script src="/src/es.js" defer></script>'
        ),
    )


def _sitemap(urls: list[str], lastmods: dict[str, str] | None = None) -> str:
    """Render a deduplicated sitemap with truthful per-URL modification dates."""
    modified = lastmods or {}
    items = "".join(
        f"<url><loc>{esc(url)}</loc>"
        f"{f'<lastmod>{esc(modified[url])}</lastmod>' if modified.get(url) else ''}</url>"
        for url in dict.fromkeys(urls)
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{items}</urlset>\n"
    )


def _render_accessibility() -> str:
    """The on-site accessibility statement: what we aim for, how we check, known
    limitations, and a way to report a barrier (the Section 508 / EN 301 549
    feedback mechanism). Detailed evidence lives in docs/accessibility.md (the
    WCAG 2.2 AAA conformance report) and docs/vpat.md (the WCAG 2.2 A/AA ACR,
    on the VPAT 2.5 Rev WCAG edition)."""
    canonical = f"{BASE_URL}/accessibility/"
    repo = "https://github.com/ChelseaKR/gtfs-scorecard"
    body = f"""    {_breadcrumb([("Home", "/"), ("Accessibility", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Accessibility</h1>
    <p class="page-lede">This site is meant to be usable by everyone, including
    people who use a keyboard, a screen reader, a magnifier, or high-contrast
    colors. Here is where we stand and how to tell us when something gets in
    your way.</p>

    {_route_rule()}
    <section><h2 class="section-title">What we aim for</h2>
    <p>We build and test to <abbr title="Web Content Accessibility Guidelines">WCAG</abbr>
    2.2 Level AAA, which goes beyond the Level AA bar that
    <abbr title="Section 508 of the Rehabilitation Act">Section&nbsp;508</abbr> and
    <abbr title="the European accessibility standard">EN&nbsp;301&nbsp;549</abbr> require.
    That covers the landing page, the interactive app, every agency and section page,
    and the printable brief.</p></section>

    <section><h2 class="section-title">How we check</h2>
    <p>Every color pair is verified to clear AAA contrast in all four themes by an
    automated gate. Axe checks a representative set of page families in the accessibility
    workflow, Lighthouse checks the landing page in the publishing workflow, and browser
    tests exercise keyboard and form journeys. We also review with a keyboard. A recorded
    screen-reader walkthrough is still pending, so automated results are not presented as
    an assistive-technology attestation. You can read the full results in the
    <a href="{repo}/blob/main/docs/accessibility.md">conformance report</a> and the
    <a href="{repo}/blob/main/docs/vpat.md">WCAG-edition <abbr title="Voluntary Product Accessibility Template">VPAT</abbr> report</a>.</p></section>

    <section><h2 class="section-title">Known limitations</h2>
    <p>We keep an honest list. The agency map is a convenience layer built on a
    third-party component; everything it shows is also on the fully accessible
    <a href="/agencies/">agency list</a>, so no one is stranded. A few linked external
    documents (federal rules, validator docs) are outside our control; we summarize
    them in plain language on our own pages.</p></section>

    <section><h2 class="section-title">Report a barrier</h2>
    <p>If any part of this site is hard or impossible to use, please tell us. You do
    not need to know the technical standard, just describe what got in your way.</p>
    <p><a class="download-btn" href="{repo}/issues/new?labels=accessibility&amp;template=accessibility.md">Report an accessibility barrier</a></p>
    <p>If you would rather not file a public issue, you can reach the maintainer
    through the contact link on <a href="https://chelseakr.com">chelseakr.com</a>.
    We aim to acknowledge accessibility reports within a few business days.</p></section>

    <p class="page-lede" style="margin-top:2rem">Last reviewed: 13 July 2026.</p>"""
    return _page(
        title="Accessibility | GTFS Scorecard",
        description="How the GTFS Scorecard is built and tested against WCAG 2.2, its known limitations, and how to report an accessibility barrier.",
        canonical=canonical,
        body=body,
    )


def _correction_rows(withdrawn: list[Any]) -> str:
    """One row per withdrawn grade: who, what was published, when, why, what now."""
    rows = []
    for entry in withdrawn:
        period = (
            f"{entry.published_from} to {entry.published_until}"
            if entry.published_until
            else f"from {entry.published_from}"
        )
        score = f" ({entry.score} out of 100)" if entry.score is not None else ""
        rows.append(
            "<tr>"
            # Two records can carry the same agency name (a catalog duplicate
            # published beside the listing), so the row shows the record id too.
            f'<th scope="row">{esc(entry.agency_name)}'
            f'<span class="std-score">{esc(entry.agency_id)}</span></th>'
            f"<td>{esc(entry.grade)}{esc(score)}</td>"
            f"<td>{esc(period)}</td>"
            f"<td>{esc(entry.cause_text)}</td>"
            f"<td>{esc(entry.outcome_text)}</td>"
            "</tr>"
        )
    return "".join(rows)


def _render_corrections(withdrawn: list[Any]) -> str:
    """The public record of grades this project published and has taken back.

    An agency graded in public is owed the correction in public. This page names
    each withdrawn grade, what was published, over what period, why it was
    wrong, and what stands in its place, so a reader who saw the old letter can
    find out what happened to it rather than meeting a missing page.
    """
    canonical = f"{BASE_URL}/corrections/"
    if not withdrawn:
        table = (
            "<p>No published grade has been withdrawn. If one is, it will be listed "
            "here with what it said and why it was wrong.</p>"
        )
    else:
        table = (
            '<div class="table-wrap"><table>'
            "<caption>Withdrawn grades, by agency</caption>"
            '<thead><tr><th scope="col">Agency</th><th scope="col">Grade published</th>'
            '<th scope="col">Period</th><th scope="col">Why it was wrong</th>'
            '<th scope="col">What stands in its place</th></tr></thead>'
            f"<tbody>{_correction_rows(withdrawn)}</tbody></table></div>"
        )
    details = "".join(
        f'<dt>{esc(entry.agency_name)} <span class="std-score">{esc(entry.agency_id)}</span></dt>'
        f"<dd>{esc(entry.evidence)}</dd>"
        for entry in withdrawn
    )
    evidence_block = (
        f'<section><h2 class="section-title">What each one rests on</h2>'
        f'<dl class="standards-list">{details}</dl></section>'
        if details
        else ""
    )
    body = f"""    {_breadcrumb([("Home", "/"), ("Corrections", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Corrections</h1>
    <p class="page-lede">Grades this scorecard published and has taken back. Each one
    is listed with what it said, how long it was up, why it was wrong, and what
    replaces it.</p>

    {_route_rule()}
    <section><h2 class="section-title">What went wrong</h2>
    <p>A grade is built from four categories. Two of them read the feed's own tables.
    When an archive could not be read, those two reported 0.0 rather than reporting
    that they had read nothing, and the letter beside them was computed from those
    zeros. The result was a public F for agencies whose feeds had never actually been
    opened. Some of those feeds are healthy and describe real service.</p>
    <p>The scorer was fixed on 1 September 2026 and no longer produces a grade from an
    archive it cannot read. That stopped the next one. It did not take back the ones
    already published, which is what this page is for.</p>
    <p>A second kind of mistake is listed here too. When an agency's own feed could not
    be downloaded, the scorer could grade an old copy kept by the Mobility Database
    catalog instead, even after the catalog had marked that copy deprecated. The grade
    then described an export the agency had already replaced. That fallback was
    stopped on 2 October 2026.</p></section>

    {_route_rule()}
    <section><h2 class="section-title">The withdrawn grades</h2>
    {table}
    <p>Dated score records from those days stay available as the historical record of
    what this project published, including when it was wrong. They are not presented
    as any agency's current condition.</p></section>

    {_route_rule()}
    {evidence_block}

    {_route_rule()}
    <section><h2 class="section-title">If your agency is on this list</h2>
    <p>Nothing is required of you. Where a feed wraps its files in a folder, that is a
    packaging detail the scorecard should have handled, not a fault in your data.
    Where the scorecard graded a catalog copy in place of your own feed, the copy was
    its choice, not yours. If
    anything here is wrong, or you would rather not be listed at all, the
    <a href="https://github.com/ChelseaKR/gtfs-scorecard/blob/main/docs/listing-policy.md">listing
    and removal policy</a> says how to correct or remove an entry, and we act on those
    without argument.</p></section>"""
    return _page(
        title="Corrections | GTFS Scorecard",
        description=(
            "Grades this scorecard published and has withdrawn: what each one said, "
            "how long it was up, why it was wrong, and what replaces it."
        ),
        canonical=canonical,
        body=body,
    )


def _status_commitment_section(doc: dict[str, Any]) -> str:
    """The monitoring commitment half of /status/ (EXP-10): what
    `api/v1/status.json` says, in prose, so a consumer does not have to parse
    JSON to decide whether to depend on this feed: the cadence tiers, current
    direct-URL liveness, and the degradation policy. Extends
    FIX-11's internal run-summary outward as a stated, checkable commitment.
    Returns a fragment (no page chrome); composed into the combined /status/
    page by `_render_status` alongside `_status_evidence_section`."""
    record = doc["refresh_success_record"]
    policy = doc["degradation_policy"]
    hours = record["hours_since_last_check"]
    unreachable_after = int(policy["unreachable_after_consecutive_checks"])
    clean_pct = record.get("currently_clean_pct", record.get("success_rate_pct"))
    # Records that carry no failure count are in feeds_tracked but in none of
    # the three buckets, so the share below is over the records that do say.
    not_measured = int(record.get("not_measured") or 0)
    measured = int(record["feeds_tracked"]) - not_measured
    if clean_pct is None:
        clean_line = (
            "<p>No feed record carries a direct-check result yet, so there is no "
            "current clean share to report.</p>"
        )
    else:
        of_what = (
            f"{measured} feed records with a direct-check result"
            if not_measured
            else "tracked feed records"
        )
        clean_line = (
            f"<p>Currently checking clean: <strong>{esc(str(clean_pct))}%</strong> "
            f"of {esc(of_what)}.</p>"
        )
    unmeasured_line = (
        f"\n        <p>Not measured: <strong>{not_measured}</strong> feed record"
        f"{'' if not_measured == 1 else 's'} carry no direct-check result yet, so "
        "they are left out of the share above rather than counted as clean.</p>"
        if not_measured
        else ""
    )

    as_of = str(record["as_of"])
    try:
        as_of_label = utc_stamp(dt.datetime.fromisoformat(as_of))
    except ValueError:
        as_of_label = as_of
    as_of_html = f'<time datetime="{esc(as_of)}">{esc(as_of_label)}</time>'

    tier_rows = "".join(
        f"<tr><td>{esc(t['tier'].replace('_', ' ').title())}</td>"
        f"<td>{esc(t['cadence'])}</td>"
        f"<td>{esc(t['applies_to'])}</td></tr>"
        for t in doc["commitment"]["tiers"]
    )

    if record["feeds_tracked"]:
        if all(hours.get(key) is not None for key in ("min", "median", "max")):
            check_age = f"""<p>The latest direct checks range from
        <strong>{esc(str(hours["min"]))}</strong> to
        <strong>{esc(str(hours["max"]))}</strong> hours old. The median is
        <strong>{esc(str(hours["median"]))}</strong> hours.</p>"""
        else:
            check_age = "<p>No valid direct-check timestamps are available yet.</p>"
        record_section = f"""<p>As of {as_of_html}, direct liveness state covers
        <strong>{record["feeds_tracked"]}</strong> current feed records.</p>
        <dl>
          <dt>Checking clean</dt><dd><strong>{record["healthy"]}</strong> (latest direct check succeeded)</dd>
          <dt>Recent check failure</dt><dd><strong>{record["degraded"]}</strong> (1&ndash;{unreachable_after - 1} consecutive direct checks failed)</dd>
          <dt>Flagged unreachable</dt><dd><strong>{record["unreachable"]}</strong> ({unreachable_after} or more consecutive direct checks failed)</dd>
        </dl>
        {clean_line}{unmeasured_line}
        {check_age}
        <p class="fineprint">Direct liveness calls each configured feed URL without a mirror.
        The daily full scoring run can use the Mobility Database mirror, so the liveness counts
        here and the run totals below answer different questions.</p>"""
    else:
        record_section = (
            "<p>No direct liveness state has been recorded yet on this deployment "
            "(the daily liveness check has not run). This section fills in once it has.</p>"
        )

    policy_items = "".join(f"<li>{esc(s)}</li>" for s in policy["statements"])

    return f"""    <h2 class="section-title" id="commitment-h">Monitoring status and schedule</h2>
    <p>The schedule is the service commitment. The liveness record shows what the pipeline
    observed at each configured feed URL. Machine-readable at
    <a href="/api/v1/status.json">/api/v1/status.json</a>.</p>

    <section class="feed-details" aria-labelledby="record-h"><h3 class="section-title" id="record-h">Current feed URL liveness</h3>
    {record_section}</section>

    <section aria-labelledby="cadence-h"><h3 class="section-title" id="cadence-h">Scheduled checks</h3>
    <p>Each feed belongs to one of two direct-liveness tiers, and both are checked once a day.
    A separate full validation is scheduled once daily for every registered feed. The
    latest-run section below records what that daily work completed.</p>
    <div class="table-wrap"><table><thead><tr><th scope="col">Check</th><th scope="col">Cadence</th>
    <th scope="col">Applies to</th></tr></thead><tbody>{tier_rows}</tbody></table></div></section>

    <section aria-labelledby="degradation-h"><h3 class="section-title" id="degradation-h">When a check fails</h3>
    <p>The scorecard keeps the last successful evidence available and makes the degraded state visible:</p>
    <ul>{policy_items}</ul></section>

    <p class="fineprint">This section is generated from the liveness state the daily check
    keeps. It reports only observations the pipeline recorded.</p>"""


def _methodology_versions_section() -> str:
    """A visible validator + rubric version stamp and a dated methodology changelog
    on the public methodology page (RESEARCH-ROADMAP R9). The version stamp already
    rides on each agency page; surfacing it here, with the effective-dated changelog,
    means a reader can see what produced a grade and when the rules last moved without
    reading the artifact JSON. Sourced from score.methodology_changelog so the page and
    scoring.json never drift."""
    from . import RUBRIC_VERSION
    from .score import methodology_changelog
    from .validate import VALIDATOR_VERSION

    repo = "https://github.com/ChelseaKR/gtfs-scorecard"
    rows = "".join(
        f"<dt>Rubric v{esc(entry['rubric_version'])} "
        f'<span class="ntd-status ntd-unknown">Effective {esc(entry["effective_date"])}</span></dt>'
        f"<dd>{esc(entry['summary'])}</dd>"
        for entry in methodology_changelog()
    )
    return f"""    {_route_rule()}
    <section aria-labelledby="methodology-h"><h2 class="section-title" id="methodology-h">Methodology and versions</h2>
    <p>New checks use scorecard rubric <strong>v{esc(RUBRIC_VERSION)}</strong> on top of the
    MobilityData <abbr title="GTFS Schedule Validator">gtfs-validator</abbr> <strong>{esc(VALIDATOR_VERSION)}</strong>,
    using portable GTFS fields and published weights. California guidance informed the first profile and
    remains a local authority for California, not a worldwide compliance standard. The same validator and
    methodology version used for each stored grade is stamped on its scorecard, so older and current
    results remain traceable without implying they are directly comparable. The full method,
    with citations, is in the <a href="{repo}/blob/main/docs/rubric.md">scoring rubric</a>.</p>
    <p>When the rubric changes we log it here with the date it took effect, so a score change is never a
    silent rule change:</p>
    <dl class="standards-list">{rows}</dl></section>"""


def _sensitivity_note() -> str:
    """The latest weight-sensitivity study's headline (FIX-07), or a placeholder
    before the first study has been published. Reads the artifact the
    ``scorecard sensitivity`` command publishes under data/artifacts, the same
    base the other national artifacts are served from; a missing or malformed
    file degrades to the placeholder so the guide renders fine on a fresh
    checkout."""
    from . import RUBRIC_VERSION

    path = _repo_root() / "data" / "artifacts" / "sensitivity.json"
    try:
        study = json.loads(path.read_text())
    except (FileNotFoundError, ValueError, OSError):
        study = None
    link = '<a href="/data/artifacts/sensitivity.json">sensitivity.json</a>'
    comparison = study.get("comparison") if isinstance(study, dict) else None
    valid_current_study = bool(
        isinstance(comparison, dict)
        and comparison.get("eligible_count") == study.get("agency_count")
        and comparison.get("eligible_count")
        and comparison.get("required_rubric_version") == RUBRIC_VERSION
        and comparison.get("required_measured_categories")
    )
    if not valid_current_study:
        return (
            "a current-contract study has not been published yet. When it runs, its headline "
            f"lands here and the full numbers are published at {link}."
        )
    factor_pct = round(float(study.get("factor", 0.2)) * 100)
    date = esc(str(study.get("generated_at", ""))[:10])
    dated = f", studied {date}" if date else ""
    return (
        f"rescoring {int(study['agency_count'])} comparison-eligible feed records under every "
        f"&plusmn;{factor_pct}% single-weight change, at most "
        f"{study.get('max_grade_change_pct', 0)}% of letter grades move{dated}. "
        f"Full numbers, per perturbation: {link}."
    )


# The methodology sandbox (EXP-06): a dependency-free widget on /how-to-read/
# that lets a reader move the four rubric weights and watch, entirely client
# side, how the grade distribution shifts. It fetches the same scoring.json the
# pipeline publishes (weights + grade bands) and the flat agencies.json (each
# agency's measured category scores), so the default weights, the band
# thresholds, and the overall-score formula all come from the published data at
# runtime -- nothing about the rubric is hardcoded here. The recompute mirrors
# score.build_scorecard exactly: overall = weighted average of the *measured*
# categories, with the weights of any unmeasured category (realtime is null for
# most agencies) renormalized out, then mapped to a letter by the grade bands'
# min_score thresholds. Only rows in the published comparison cohort enter the
# sandbox, and at the default weights nothing moves. That is visible proof the
# JS and the pipeline compute the same score without naming hypothetical movers.
_SANDBOX_JS = r"""    <script>
      (function () {
        var root = document.getElementById("sandbox");
        if (!root || !window.fetch || !window.Promise) return;
        var CATS = ["correctness", "freshness", "completeness", "realtime"];
        var GRADES = ["A", "B", "C", "D", "F"];
        var status = document.getElementById("sandbox-status");
        var summary = document.getElementById("sandbox-summary");
        var resetBtn = document.getElementById("sandbox-reset");
        var sliders = {}, outputs = {};
        CATS.forEach(function (c) {
          sliders[c] = root.querySelector('input[data-cat="' + c + '"]');
          outputs[c] = root.querySelector('output[data-cat="' + c + '"]');
        });

        var bands = null, defaults = {}, agencies = [];

        function gradeFor(score) {
          for (var i = 0; i < bands.length; i++) {
            if (score >= bands[i].min_score) return bands[i].grade;
          }
          return bands[bands.length - 1].grade;
        }

        function overallFor(a, w) {
          var num = 0, den = 0;
          for (var i = 0; i < CATS.length; i++) {
            var s = a[CATS[i]];
            if (s === null || s === undefined) continue;
            num += s * w[CATS[i]];
            den += w[CATS[i]];
          }
          return den > 0 ? num / den : 0;
        }

        function currentWeights() {
          var w = {};
          CATS.forEach(function (c) { w[c] = Number(sliders[c].value) / 100; });
          return w;
        }

        function recompute() {
          var w = currentWeights();
          CATS.forEach(function (c) {
            outputs[c].textContent = sliders[c].value + "%";
          });
          var userCounts = {}, pubCounts = {};
          GRADES.forEach(function (g) { userCounts[g] = 0; pubCounts[g] = 0; });
          var changed = 0;
          agencies.forEach(function (a) {
            // Baseline: the same formula run at the published weights, so any
            // difference below is attributable to the user's weights alone, not
            // to rounding of the published category scores. At the default slider
            // positions user weights equal published, so nothing moves -- the
            // visible proof the sandbox and the pipeline compute the same grade.
            var bo = overallFor(a, defaults);
            var pub = gradeFor(bo);
            if (pubCounts[pub] === undefined) pubCounts[pub] = 0;
            pubCounts[pub]++;
            var uo = overallFor(a, w);
            var ug = gradeFor(uo);
            userCounts[ug]++;
            if (ug !== pub) {
              changed++;
            }
          });

          var rows = GRADES.map(function (g) {
            return '<tr><td><span class="grade-chip grade-' + g.toLowerCase() +
              '">' + g + "</span></td><td>" + pubCounts[g] +
              "</td><td>" + userCounts[g] + "</td><td>" +
              (userCounts[g] - pubCounts[g] > 0 ? "+" : "") +
              (userCounts[g] - pubCounts[g]) + "</td></tr>";
          }).join("");
          summary.innerHTML =
            '<p class="sandbox-headline">' +
            (changed === 0
              ? "These are the published weights: no eligible feed record changes band."
              : changed + " of " + agencies.length +
                " eligible feed records change letter grade under these weights.") +
            "</p>" +
            '<div class="sandbox-table-scroll" tabindex="0" role="region" aria-labelledby="sandbox-table-caption"><table class="sandbox-table">' +
            "<caption class=\"visually-hidden\" id=\"sandbox-table-caption\">Comparison-eligible feed records per grade band: the sandbox's baseline at the published weights versus your weights</caption>" +
            "<thead><tr><th scope=\"col\">Grade</th><th scope=\"col\">At published weights</th>" +
            "<th scope=\"col\">Your weights</th><th scope=\"col\">Change</th></tr></thead>" +
            "<tbody>" + rows + "</tbody></table></div>";
        }

        function applyDefaults() {
          CATS.forEach(function (c) {
            sliders[c].value = Math.round((defaults[c] || 0) * 100);
          });
          recompute();
        }

        Promise.all([
          fetch("/api/v1/scoring.json").then(function (r) { return r.json(); }),
          fetch("/api/v1/agencies.json").then(function (r) { return r.json(); }),
        ]).then(function (res) {
          var scoring = res[0], agenciesDoc = res[1];
          bands = (scoring.grade_bands || []).slice().sort(function (a, b) {
            return b.min_score - a.min_score;
          });
          defaults = scoring.category_weights || {};
          agencies = (agenciesDoc.agencies || []).filter(function (a) {
            return a.comparison_eligible === true && typeof a.score === "number";
          });
          if (!agencies.length) {
            if (status) {
              status.textContent =
                "No current-contract comparison cohort is available for the sandbox yet.";
            }
            return;
          }
          CATS.forEach(function (c) {
            sliders[c].disabled = false;
            sliders[c].addEventListener("input", recompute);
          });
          resetBtn.disabled = false;
          resetBtn.addEventListener("click", applyDefaults);
          if (status) status.hidden = true;
          root.querySelector(".sandbox-controls").hidden = false;
          applyDefaults();
        }).catch(function () {
          if (status) {
            status.textContent =
              "The live sandbox could not load the scoring data. " +
              "The weights and grade bands are still described above.";
          }
        });
      })();
    </script>"""


_SANDBOX_STYLE = """    <style>
      #sandbox .sandbox-controls { display: grid; gap: 0.9rem; margin: 1rem 0; }
      #sandbox .sandbox-slider { display: grid; grid-template-columns: 10rem 1fr 3.5rem; align-items: center; gap: 0.75rem; }
      #sandbox .sandbox-slider label { font-weight: 600; }
      #sandbox .sandbox-slider input[type="range"] { width: 100%; min-height: 44px; accent-color: var(--green); }
      #sandbox .sandbox-slider output { font-variant-numeric: tabular-nums; text-align: right; color: var(--ink-soft); }
      #sandbox .sandbox-buttons { display: flex; gap: 0.75rem; align-items: center; flex-wrap: wrap; }
      #sandbox .sandbox-headline { font-weight: 600; margin: 0.75rem 0; }
      #sandbox .sandbox-table-scroll { overflow-x: auto; }
      #sandbox table.sandbox-table { border-collapse: collapse; width: 100%; max-width: 34rem; }
      #sandbox table.sandbox-table th, #sandbox table.sandbox-table td { text-align: left; padding: 0.35rem 0.75rem; border-bottom: 1.5px solid var(--line); font-variant-numeric: tabular-nums; }
      @media (max-width: 40rem) { #sandbox .sandbox-slider { grid-template-columns: 1fr; gap: 0.25rem; } #sandbox .sandbox-slider output { text-align: left; } }
    </style>"""


def _sandbox_section() -> str:
    """The interactive methodology sandbox (EXP-06): four weight sliders, a reset,
    and a live grade-distribution summary, all computed client-side from the
    published scoring.json and agencies.json. Additive to the guide page; degrades
    to the static explanation above when scripting or the data fetch is
    unavailable. The slider labels mirror the four rubric categories; their
    starting positions are placeholders that the inline JS immediately overwrites
    with the published weights it fetches at runtime (the single-source rule)."""
    labels = [
        ("correctness", "Correctness"),
        ("freshness", "Freshness"),
        ("completeness", "Rider experience"),
        ("realtime", "Realtime quality"),
    ]
    sliders = "".join(
        f'      <div class="sandbox-slider">'
        f'<label for="w-{cat}">{label}</label>'
        f'<input type="range" id="w-{cat}" data-cat="{cat}" min="0" max="100" step="1" '
        f'value="0" disabled aria-describedby="w-{cat}-out">'
        f'<output id="w-{cat}-out" data-cat="{cat}" for="w-{cat}">—</output></div>'
        for cat, label in labels
    )
    return f"""    {_route_rule()}
    <section id="sandbox" aria-labelledby="sandbox-h">
    <h2 class="section-title" id="sandbox-h">Methodology sandbox</h2>
    <p>The grade blends the four categories with fixed weights. Curious how much those
    weights matter? Move the sliders to reweight the rubric and watch how the aggregate
    grade distribution changes for the current comparison-eligible cohort. The sandbox
    never names hypothetical winners or losers. Nothing is saved and no grade on the
    site changes; this is a what-if you run in your own browser. Feed records without
    realtime data have that weight spread across the categories they do have, exactly
    as the published score does.</p>
    <p id="sandbox-status" role="status">Loading the live weights and eligible feed scores…</p>
    <div class="sandbox-controls" hidden>
{sliders}
      <div class="sandbox-buttons">
        <button type="button" id="sandbox-reset" class="download-btn" disabled>Reset to published weights</button>
      </div>
    </div>
    <div id="sandbox-summary" aria-live="polite"></div>
    </section>
{_SANDBOX_STYLE}"""


#: Three sections that sat on the home page until the 2026-11 IA shortened it
#: (D6): the check-to-recheck workflow, where the scorecard fits among other
#: tools, and the remediation pilot. They moved here, text unchanged, with the
#: ids they had on the home page (workflow-run-h, ecosystem, pilot), so a link
#: to either section names the same anchor. This page already links the
#: validator guide once (ADR 0081), so the moved sentence names it unlinked.
_GUIDE_WORKFLOW_SECTIONS = """    <section class="guide-workflow" aria-labelledby="workflow-run-h">
    <p class="guide-kicker">Check to recheck</p>
    <h2 class="section-title" id="workflow-run-h">Where the scorecard fits in the work</h2>
    <ol class="guide-steps">
      <li><h3>Identify the intended public feed</h3><p>Keep the source URL and feed identity attached to the record.</p><p class="guide-state">Live</p></li>
      <li><h3>Check the published data</h3><p>Run canonical validation plus freshness, rider-information, and optional realtime checks. A feed can follow the specification and still strand a rider, so <a href="/focus/#beyond-the-validator">some checks run past the validator</a>. New to the validator? Read the GTFS validator guide.</p><p class="guide-state">Live</p></li>
      <li><h3>Choose a concrete action</h3><p>Use the prioritized fix, affected field, rider relevance, and dated evidence.</p><p class="guide-state">Live</p></li>
      <li><h3>Change and publish the feed</h3><p>The agency, vendor, or support program works through its existing tools and channels.</p><p class="guide-state">Your workflow</p></li>
      <li><h3>Recheck the same feed</h3><p>The pilot tests feed identity and measurement comparability before calling a finding cleared.</p><p class="guide-state">Pilot</p></li>
      <li><h3>Preserve a closure receipt</h3><p>A verified closure requires an accepted action and a comparable recheck. This is not yet a proven service.</p><p class="guide-state">Pilot</p></li>
    </ol>
    </section>
    <section class="guide-workflow" id="ecosystem" aria-labelledby="ecosystem-h">
    <p class="guide-kicker">Where it fits</p>
    <h2 class="section-title" id="ecosystem-h">Use the scorecard between discovery and the next feed export.</h2>
    <p>GTFS Scorecard adds dated evidence and prioritized fixes around canonical validation. Agencies, vendors, editors, and support programs still make and publish changes through their existing tools. The accepted-action recheck remains a pilot.</p>
    <ol class="guide-steps">
      <li><p class="guide-kicker">1 / Discover</p><h3>Identify the intended feed</h3><p><a href="https://mobilitydatabase.org/">Mobility Database</a> and <a href="https://www.transit.land/">Transitland</a> help people find public feeds and distinguish their sources or versions.</p></li>
      <li><p class="guide-kicker">2 / Diagnose</p><h3>Apply canonical rules</h3><p>The <a href="https://github.com/MobilityData/gtfs-validator">MobilityData GTFS validator</a> supplies the specification findings used for correctness. The scorecard does not reimplement them.</p></li>
      <li><p class="guide-kicker">3 / Change</p><h3>Fix and publish the feed</h3><p>An agency, vendor, editor, or support program decides what to change and publishes the new export through its existing workflow.</p></li>
      <li><p class="guide-kicker">4 / Verify</p><h3>Pilot the final recheck</h3><p>GTFS Scorecard is testing whether an accepted action can be linked to a comparable recheck of the intended published feed. This is not yet a proven service.</p></li>
    </ol>
    <p class="fineprint">The <a href="https://reports.dds.dot.ca.gov/">California GTFS Quality Dashboard</a> inspired this project's daily scorecard and support-program framing. GTFS Scorecard is independent and is not an official compliance determination.</p>
    </section>
    <section class="guide-workflow" id="pilot" aria-labelledby="movement-h">
    <p class="guide-kicker">Pilot</p>
    <h2 class="section-title" id="movement-h">Remediation workflow</h2>
    <p>A 90-day pilot is testing whether a finding can move through an accepted request and comparable same-feed recheck. This is not yet a proven service.</p>
    <p><a href="https://github.com/ChelseaKR/gtfs-scorecard/issues/194">Pilot details</a></p>
    </section>"""


def _render_guide() -> str:
    """A plain-language 'how to read your scorecard' on-ramp for someone who has
    never seen GTFS, including what the grades mean so 'is a B good?' is answered."""
    canonical = f"{BASE_URL}/how-to-read/"
    legend = "".join(
        f'<li class="legend-row"><span class="grade-chip {_grade_class(g)}">{g}</span> '
        f"<span>{meaning}</span></li>"
        for g, meaning in [
            ("A", "Solid. The feed is current and well filled in."),
            ("B", "Good, with a few optional fields to add."),
            ("C", "Working, but with real gaps worth fixing."),
            ("D", "Several gaps; start with the top fix."),
            (
                "F",
                "Usually the feed has expired or is missing required data, so trip planners may have dropped it. This is the urgent one.",
            ),
        ]
    )
    body = f"""    {_breadcrumb([("Home", "/"), ("All agencies", "/agencies/"), ("How to read your scorecard", None)])}
    <a class="backlink" href="/agencies/">&larr; All agencies</a>
    <h1 class="page-title">How to read your scorecard</h1>
    <p class="page-lede">No jargon. Here is what the page is telling you and what to do about it.</p>

    {_route_rule()}
    <section><h2 class="section-title">What this checks</h2>
    <p>Transit apps and trip planners read a file your agency publishes, called a
    <dfn><abbr title="General Transit Feed Specification">GTFS</abbr></dfn> feed.
    It lists your stops, routes, and schedule. This tool is scheduled to download that feed once a day,
    run the canonical validator used across the GTFS ecosystem, and turn the result into a grade and a
    short list of fixes. The <a href="/gtfs-validator/">GTFS validator guide</a> explains what that
    validator checks and what the grade adds. The <a href="/status/">status page</a> shows when that work actually completed.
    It does not inspect your vehicles or judge your service, only the data file.
    New to the terms? Jump to the <a href="#glossary">glossary</a>.</p>
    <p>The grade blends four things: <strong>Correctness</strong> (does the data follow the rules),
    <strong>Freshness</strong> (is the feed about to expire), <strong>Rider experience</strong>
    (are accessibility, fares, and destinations filled in), and <strong>Realtime quality</strong>
    (if you publish live arrivals, sometimes called
    <abbr title="GTFS Realtime">GTFS-RT</abbr>). If you do not publish realtime, that is fine and
    does not count against you.</p>
    <p>Some checks sit outside that grade. Whether your feed keeps four weeks of service ahead
    for Google and Apple Maps, and whether a rider could actually complete a trip, are reported
    next to the score without changing it.
    <a href="/focus/#beyond-the-validator">See the checks a validator does not run</a>.</p></section>

    {_route_rule()}
    <section><h2 class="section-title">What the grades mean</h2>
    <ul class="legend">{legend}</ul>
    <p class="page-lede">Most small and rural feeds we check land between F and B. A grade is a
    starting point for a conversation, not a verdict on your agency.</p></section>

    {_route_rule()}
    <section><h2 class="section-title">Grade margins and weight sensitivity</h2>
    <p>Letter grades have edges, and a score can sit right next to one: 89.9 is a B and 90.1 is
    an A, yet they are nearly the same feed. So every scorecard artifact states its distance to
    those edges: <code>margin_to_next_band</code> is how many points to the next letter up
    (&ldquo;a B, 0.4 points from an A&rdquo; &mdash; null for an A, which has no higher band), and
    <code>margin_to_lower_band</code> is how far the score sits above the floor of its current
    band. A small upward margin is encouragement, not a warning: it means the next letter is
    within reach, often with a single fix.</p>
    <p>The category weights behind the score are documented judgment calls, so we also measure
    their consequences the same way: {_sensitivity_note()}</p></section>

{_sandbox_section()}

    {_route_rule()}
    <section><h2 class="section-title">What to do</h2>
    <p>Start at the top of "Top things to fix." We put the most rider-affecting fix first. If your
    feed has expired, that will be fix number one, because an expired feed is invisible to riders
    even while service continues. Each fix says roughly how long it takes. You do not have to do them
    all; doing the first one and re-publishing is a real win.</p>
    <p>If you did not make the feed yourself, the agency or vendor that exports your GTFS is who
    makes these changes. Hand them the top fix.</p></section>

    {_route_rule()}
    <section><h2 class="section-title">What this is not</h2>
    <p>This is a data-quality lens to help you improve the feed. It is not an official compliance
    determination from any transit program, and a low grade does not mean your service is bad. See the
    <a href="https://github.com/ChelseaKR/gtfs-scorecard/blob/main/docs/listing-policy.md">listing
    and removal policy</a> for how a listing can be corrected or removed. Grades we have
    published and taken back are listed on the <a href="/corrections/">corrections page</a>.</p></section>

    {_route_rule()}
{_GUIDE_WORKFLOW_SECTIONS}

{_methodology_versions_section()}

    {_route_rule()}
    <section id="glossary" aria-labelledby="glossary-h"><h2 class="section-title" id="glossary-h">Glossary</h2>
    <p class="page-lede">Plain-language definitions for the abbreviations and jargon used across
    the scorecard. Each term is also defined inline the first time it appears on a page.</p>
    <dl class="standards-list">
      <dt><dfn id="g-gtfs"><abbr title="General Transit Feed Specification">GTFS</abbr></dfn></dt>
      <dd>The standard data file an agency publishes so apps can show its stops, routes, and schedule.</dd>
      <dt><dfn id="g-gtfs-rt"><abbr title="GTFS Realtime">GTFS-RT</abbr> (GTFS-Realtime)</dfn></dt>
      <dd>The live companion to GTFS: real-time trip updates, vehicle positions, and service alerts.</dd>
      <dt><dfn id="g-rt"><abbr title="realtime">RT</abbr></dfn></dt>
      <dd>Short for realtime: live arrival and position data, as opposed to the static schedule.</dd>
    </dl>
    <h3 class="section-sub">United States terms</h3>
    <p>These appear only on the site's explicitly U.S.-scoped reporting and equity views.</p>
    <dl class="standards-list">
      <dt><dfn id="g-ntd"><abbr title="National Transit Database">NTD</abbr></dfn></dt>
      <dd>The U.S. Federal Transit Administration's reporting system for transit agencies.</dd>
      <dt><dfn id="g-fta"><abbr title="Federal Transit Administration">FTA</abbr></dfn></dt>
      <dd>The United States federal agency that funds transit and runs the National Transit Database.</dd>
      <dt><dfn id="g-d10"><abbr title="FTA NTD certification form D-10">D-10</abbr></dfn></dt>
      <dd>The annual U.S. NTD form on which an agency certifies its GTFS feed.</dd>
      <dt><dfn id="g-acs"><abbr title="American Community Survey">ACS</abbr></dfn></dt>
      <dd>The U.S. Census Bureau survey used for the U.S. equity overlay's poverty and access indicators.</dd>
    </dl>
    <h3 class="section-sub">Data and implementation terms</h3>
    <dl class="standards-list">
      <dt><dfn id="g-mdb"><abbr title="Mobility Database">MDB</abbr></dfn></dt>
      <dd>The Mobility Database, the open catalog of transit feeds the scorecard discovers feeds from.</dd>
      <dt><dfn id="g-gbfs"><abbr title="General Bikeshare Feed Specification">GBFS</abbr></dfn></dt>
      <dd>A sibling open spec for shared bikes and scooters, related to but separate from GTFS.</dd>
      <dt><dfn id="g-yaml">YAML</dfn></dt>
      <dd>The plain-text config format used to add an agency in the repository (no YAML needed via the form).</dd>
      <dt><dfn id="g-ci"><abbr title="continuous integration">CI</abbr></dfn></dt>
      <dd>Continuous integration: automated checks that run on every change, including the feed grader.</dd>
      <dt><dfn id="g-sha"><abbr title="Secure Hash Algorithm, 256-bit">SHA-256</abbr></dfn></dt>
      <dd>A fingerprint of the exact feed bytes scored, so a grade is reproducible and citeable.</dd>
    </dl></section>
{_SANDBOX_JS}"""
    return _page(
        title="How to read your scorecard — GTFS Scorecard",
        description="A plain-language guide to the GTFS Scorecard: what it checks, what the A-F grades mean, and what to do first.",
        canonical=canonical,
        body=body,
    )


# State normalization lives with the catalog it normalizes (mobilitydb); the
# private alias keeps existing callers and tests unchanged.
_canonical_state = canonical_state


_STALENESS_BUCKETS: tuple[tuple[str, Callable[[float], bool]], ...] = (
    ("under 1 day", lambda d: d < 1),
    ("1-2 days", lambda d: 1 <= d < 3),
    ("3-7 days", lambda d: 3 <= d < 8),
    ("over 7 days", lambda d: d >= 8),
)


def _staleness_distribution(
    catalog: list[dict[str, Any]], now: dt.datetime
) -> list[tuple[str, int]]:
    """Bucket every tracked agency's snapshot age (catalog[i]["retrieved_at"],
    which is the artifact's generated_at) so /status/ can answer "how fresh is
    this dataset right now" without trusting the maintainer's word (FIX-11's
    "excellent looks like" bar). An unparsable or missing timestamp counts as
    "unknown" rather than being silently dropped."""
    counts: dict[str, int] = {label: 0 for label, _ in _STALENESS_BUCKETS}
    unknown = 0
    for row in catalog:
        raw = row.get("retrieved_at")
        try:
            when = dt.datetime.fromisoformat(str(raw))
            if when.tzinfo is None:
                when = when.replace(tzinfo=dt.UTC)
        except (TypeError, ValueError):
            unknown += 1
            continue
        age_days = max(0.0, (now - when).total_seconds() / 86400)
        for label, test in _STALENESS_BUCKETS:
            if test(age_days):
                counts[label] += 1
                break
    result = [(label, counts[label]) for label, _ in _STALENESS_BUCKETS]
    if unknown:
        result.append(("unknown", unknown))
    return result


def _status_shard_rows(shards: list[dict[str, Any]]) -> str:
    rows = []
    for s in shards:
        rows.append(
            "<tr>"
            f"<td>{esc(str(s.get('shard', '')))}</td>"
            f"<td>{s.get('scored', 0)}</td>"
            f"<td>{s.get('reused', 0)}</td>"
            f"<td>{s.get('unreachable', 0)}</td>"
            f"<td>{s.get('mirrored', 0)}</td>"
            f"<td>{s.get('cache_hit', 0)}</td>"
            f"<td>{s.get('wall_clock_seconds', 0):.0f}s</td>"
            "</tr>"
        )
    return "".join(rows)


def _scope_run_summary(
    run_summary: dict[str, Any] | None, catalog: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Bound named run evidence to currently published feed records.

    Aggregate shard counts still describe the historical run's attempted set.
    Removed records are counted, never retained as dead public links or names.
    The transform is idempotent so both the API boundary and HTML helper can
    apply it defensively.
    """
    if run_summary is None:
        return None
    published_ids = {str(row.get("id") or "") for row in catalog}
    published_ids.discard("")

    def _scope_named_unreachable(record: dict[str, Any]) -> dict[str, Any]:
        raw = [str(agency_id) for agency_id in record.get("unreachable_agencies", [])]
        current = [agency_id for agency_id in raw if agency_id in published_ids]
        source = int(record.get("source_unreachable_agency_count", len(raw)))
        outside = int(
            record.get(
                "unreachable_outside_current_published_set",
                max(0, source - len(current)),
            )
        )
        result = dict(record)
        result.update(
            {
                "unreachable_agencies": current,
                "source_unreachable_agency_count": source,
                "current_published_unreachable_count": len(current),
                "unreachable_outside_current_published_set": outside,
            }
        )
        return result

    raw_ids = [str(agency_id) for agency_id in run_summary.get("unreachable_agencies", [])]
    current_ids = [agency_id for agency_id in raw_ids if agency_id in published_ids]
    source_count = int(run_summary.get("source_unreachable_agency_count", len(raw_ids)))
    omitted = int(
        run_summary.get(
            "unreachable_outside_current_published_set",
            max(0, source_count - len(current_ids)),
        )
    )
    scoped = dict(run_summary)
    scoped.update(
        {
            "unreachable_agencies": current_ids,
            "source_unreachable_agency_count": source_count,
            "current_published_unreachable_count": len(current_ids),
            "unreachable_outside_current_published_set": omitted,
            "published_feed_record_count": len(published_ids),
            "shards": [
                _scope_named_unreachable(shard)
                for shard in run_summary.get("shards", [])
                if isinstance(shard, dict)
            ],
            "scope_note": (
                "Aggregate counts describe the feed-record set attempted by that run. "
                "Named unreachable records are restricted to the current published catalog; "
                "records outside that catalog are counted but not named or linked."
            ),
        }
    )
    return scoped


def _status_evidence_section(
    run_summary: dict[str, Any] | None, catalog: list[dict[str, Any]], now: dt.datetime
) -> str:
    """The latest-run-evidence half of /status/ (FIX-11,
    docs/ideation/02-large-scale-fixes.md): what the latest scheduled run did --
    shard outcomes, unreachable feeds, mirror fallbacks, validator cache hits --
    plus how stale the published catalog is right now. Users are asked to trust
    scheduled refreshes happened; the operational evidence used to live only in private
    Actions logs, so one shard failing left ~1/12 of feed records silently showing
    older data with no signal anywhere on the site. This section is that
    signal, built entirely from data/artifacts/run/latest.json (merged by
    `scorecard run-summary merge` in the collect job) and the same catalog the
    directory page reads -- no separate trust required. Returns a fragment (no
    page chrome); composed into the combined /status/ page by `_render_status`
    alongside `_status_commitment_section`."""
    run_summary = _scope_run_summary(run_summary, catalog)
    staleness = _staleness_distribution(catalog, now)
    staleness_rows = "".join(
        f"<tr><td>{esc(label)}</td><td>{count}</td></tr>" for label, count in staleness
    )
    staleness_chart = _bucket_chart(
        staleness,
        title="Snapshot age distribution",
        note=f"All {len(catalog)} tracked feed scorecards, grouped by snapshot age.",
        css_class="staleness-chart",
        accessible_unit="feed scorecard",
    )

    if run_summary is None:
        run_section = """    <section class="feed-details"><h3 class="section-title">Run summary</h3>
    <p>No run-health summary has been published yet. This page fills in the day after the
    first run that writes <code>data/artifacts/run/latest.json</code>.</p></section>"""
    else:
        generated_at = dt.datetime.fromisoformat(run_summary["generated_at"])
        degraded = bool(run_summary.get("degraded"))
        threshold_pct = round(run_summary.get("degraded_threshold", 0) * 100)
        badge_class = "pill-warn" if degraded else "pill-ok"
        badge_text = "Run completed with warnings" if degraded else "Run completed"
        unreachable_agencies = run_summary.get("unreachable_agencies", [])
        omitted_unreachable = int(run_summary.get("unreachable_outside_current_published_set", 0))
        names_by_id = {row["id"]: row["name"] for row in catalog}
        # ADR 0070: a record we chose not to request says why, so a reader can
        # tell "robots.txt asked us not to" from "the publisher was down".
        run_reasons = run_summary.get("unreachable_reasons") or {}
        not_fetched_reasons = {
            str(aid): str(reason)
            for aid, reason in run_reasons.items()
            if str(reason).startswith("not fetched:")
        }

        def _unreachable_item(aid: str) -> str:
            link = f'<a href="/agency/{esc(aid)}/">{esc(names_by_id.get(aid, aid))}</a>'
            note = not_fetched_reasons.get(str(aid))
            return f"<li>{link} ({esc(note)})</li>" if note else f"<li>{link}</li>"

        current_unreachable_list = (
            "<ul>" + "".join(_unreachable_item(aid) for aid in unreachable_agencies) + "</ul>"
            if unreachable_agencies
            else "<p>No currently published feed record was unreachable in this run.</p>"
        )
        omitted_note = (
            f'<p class="fineprint">{omitted_unreachable} additional '
            f"{'record was' if omitted_unreachable == 1 else 'records were'} part of this "
            "run's attempted set but are outside the current published catalog. They remain "
            "in the run totals without being named or linked here.</p>"
            if omitted_unreachable
            else ""
        )
        unreachable_list = current_unreachable_list + omitted_note
        # Older merged artifacts carry only the threshold reason, so fall back to
        # the sentence that reason used to be spelled as rather than going silent.
        reasons = [str(r) for r in run_summary.get("degraded_reasons", []) if str(r).strip()]
        if degraded and not reasons:
            reasons = [
                f"More than {threshold_pct}% of attempted feed records could not be "
                "refreshed, so this run exceeded the warning threshold."
            ]
        degraded_note = (
            "".join(f"<p>{esc(reason)}</p>" for reason in reasons)
            + """<p>Records from the unrefreshed set that remain in the current catalog are
        listed below.</p>"""
            if degraded
            else ""
        )
        shard_count = run_summary.get("shard_count", 0)
        expected_shards = run_summary.get("expected_shard_count")
        # "across 31 shards" reads as a fact about the size of the run. It is
        # only a fact about how many shards came back, so name the denominator
        # when the run recorded one; a reader cannot otherwise see that 31 is
        # short of 32. With a denominator the noun agrees with it, so a single
        # surviving shard still reads "1 of 32 shards".
        if isinstance(expected_shards, int) and expected_shards > 0:
            shard_word = "shard" if expected_shards == 1 else "shards"
            shard_phrase = f"{shard_count} of {expected_shards} {shard_word}"
        else:
            shard_word = "shard" if shard_count == 1 else "shards"
            shard_phrase = f"{shard_count} {shard_word}"
        run_section = f"""    <section class="feed-details"><h3 class="section-title">Run summary</h3>
    <p><span class="{badge_class}">{badge_text}</span> Recorded
    {esc(_ago(now, generated_at))} ({esc(utc_stamp(generated_at))}).
    The run attempted {run_summary.get("agency_count", 0)} feed records across
    {shard_phrase}. The current catalog contains
    {run_summary.get("published_feed_record_count", len(catalog))} feed records.</p>
    <p class="fineprint">The badge describes this scoring run, not agency feed availability.
    Current direct-URL liveness is reported above.</p>
    {degraded_note}
    <dl>
      <dt>Scored (fresh data this run)</dt><dd>{run_summary.get("scored", 0)}</dd>
      <dt>Reused (feed unchanged since last check)</dt><dd>{run_summary.get("reused", 0)}</dd>
      <dt>Unreachable (all attempted records)</dt><dd>{run_summary.get("unreachable", 0)}</dd>
      <dt>Of those, not fetched because of robots.txt</dt><dd>{run_summary.get("not_fetched", 0)}</dd>
      <dt>Unreachable records still in the current catalog</dt><dd>{run_summary.get("current_published_unreachable_count", 0)}</dd>
      <dt>Fell back to the Mobility Database mirror</dt><dd>{run_summary.get("mirrored", 0)}</dd>
      <dt>Validator cache hits</dt><dd>{run_summary.get("cache_hit", 0)}</dd>
    </dl>
    </section>

    <details class="viz-data"><summary>Show per-shard breakdown</summary>
    <div style="overflow-x:auto"><table class="trend-table">
      <caption class="visually-hidden">Outcome counts by CI shard</caption>
      <thead><tr><th scope="col">Shard</th><th scope="col">Scored</th>
      <th scope="col">Reused</th><th scope="col">Unreachable</th><th scope="col">Mirrored</th>
      <th scope="col">Cache hit</th><th scope="col">Wall clock</th></tr></thead>
      <tbody>{_status_shard_rows(run_summary.get("shards", []))}</tbody>
    </table></div>
    </details>

    <section class="feed-details"><h3 class="section-title">Feed records unreachable this run</h3>
    <p>The pipeline could not fetch or validate these currently published feeds in that run;
    each continues to show its last successful scorecard. A feed host outage is one possible
    cause, but this evidence does not diagnose why a check failed.</p>
    {unreachable_list}
    </section>"""

    return f"""    <h2 class="section-title" id="evidence-h">Latest full scoring run</h2>
    <p>This section reports one completed scoring run. It separates all attempted records from
    records that remain in the current catalog and shows the age of each published score.
    Machine-readable at
    <a href="/api/v1/run-status.json">/api/v1/run-status.json</a>.</p>

{run_section}

    <section class="feed-details"><h3 class="section-title">Catalog freshness</h3>
    <p>Age of the most recent successful score behind each current scorecard. A score can be
    older than this run when its source was unchanged or could not be fetched.</p>
    {staleness_chart}
    <details class="viz-data"><summary>Show snapshot-age table</summary>
    <div style="overflow-x:auto"><table class="trend-table">
      <caption class="visually-hidden">Feed scorecard count by snapshot age</caption>
      <thead><tr><th scope="col">Snapshot age</th><th scope="col">Feed scorecards</th></tr></thead>
      <tbody>{staleness_rows}</tbody>
    </table></div></details>
    </section>

    <p class="fineprint">Built from <a href="/api/v1/run-status.json">the run-status API</a>,
    refreshed after each completed scoring run. See <a href="/how-to-read/">how to read a scorecard</a> for what
    the grades themselves mean.</p>"""


def _global_coverage_value(value: object, unit: str = "") -> str:
    """Present one readiness-gate value without making ``null`` look like zero."""
    if value is None:
        return "Not available"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if unit == "percent" and isinstance(value, (int, float)):
        return f"{value:g}%"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def _global_coverage_charts(doc: dict[str, Any], feed_count: object, criteria: list[Any]) -> str:
    """Two chart views of the same gate numbers, in the shared route-bar
    grammar: progress toward the record threshold, and the per-country balance
    the concentration ceiling constrains. Every value stays visible as text;
    the thresholds come from the published criteria, never a second hardcoded
    copy."""

    def threshold_for(key: str) -> float | None:
        for criterion in criteria:
            if isinstance(criterion, dict) and criterion.get("key") == key:
                threshold = criterion.get("threshold")
                if isinstance(threshold, (int, float)) and not isinstance(threshold, bool):
                    return float(threshold)
        return None

    charts_html = ""
    record_threshold = threshold_for("reviewed_feed_records")
    if isinstance(feed_count, int) and record_threshold:
        share = min(100.0, round(feed_count / record_threshold * 100, 1))
        charts_html += _service_bar_chart(
            [("Reviewed feed records", share, f"{feed_count:,} of {int(record_threshold):,}")],
            title="Progress toward the record threshold",
            note="Reviewed European feed records as a share of the release threshold.",
            css_class="coverage-progress",
        )
    raw_countries = doc.get("countries")
    country_rows = [
        row
        for row in (raw_countries if isinstance(raw_countries, list) else [])
        if isinstance(row, dict)
        and isinstance(row.get("feed_record_count"), int)
        and row.get("feed_record_count", 0) > 0
    ]
    if isinstance(feed_count, int) and feed_count > 0 and country_rows:
        ceiling = threshold_for("largest_country_share")
        ceiling_note = (
            f"No single country may hold more than {ceiling:g}% of the cohort."
            if ceiling
            else "Shares of the reviewed cohort by country."
        )
        bars = [
            (
                str(row.get("country_name") or row.get("country_code") or "Unknown"),
                round(row["feed_record_count"] / feed_count * 100, 1),
                f"{row['feed_record_count']:,} records"
                if row["feed_record_count"] != 1
                else "1 record",
            )
            for row in sorted(country_rows, key=lambda r: -int(r.get("feed_record_count", 0)))
        ]
        charts_html += _service_bar_chart(
            bars,
            title="Reviewed records by country",
            note=ceiling_note,
            css_class="coverage-countries",
        )
    return charts_html


def _global_coverage_section(payload: dict[str, Any] | None) -> str:
    """Render the public view of the evidence-gated European beta contract.

    The JSON remains the audit record.  This view gives a non-technical reader
    the same pass/fail criteria, denominators, and exception counts without
    implying that a reviewed GTFS cohort represents all European transport.
    """
    doc = payload if isinstance(payload, dict) else {}
    ready = doc.get("ready") is True and doc.get("status") == "ready"
    badge_class = "pill-ok" if ready else "pill-warn"
    badge_text = "Ready" if ready else "Not ready"

    raw_cohort = doc.get("cohort")
    cohort = raw_cohort if isinstance(raw_cohort, dict) else {}
    feed_count = cohort.get("feed_record_count")
    country_count = cohort.get("country_count")
    if feed_count is None or country_count is None:
        cohort_line = (
            "No coverage-gate payload has been published on this deployment yet. "
            "The beta cannot be marked ready without that evidence."
        )
    else:
        feed_word = "record" if feed_count == 1 else "records"
        country_word = "country" if country_count == 1 else "countries"
        cohort_line = (
            f"The reviewed cohort currently contains <strong>{esc(_global_coverage_value(feed_count))}</strong> "
            f"GTFS Schedule feed {feed_word} across "
            f"<strong>{esc(_global_coverage_value(country_count))}</strong> {country_word}."
        )

    raw_criteria = doc.get("criteria")
    criteria = raw_criteria if isinstance(raw_criteria, list) else []
    charts_html = _global_coverage_charts(doc, feed_count, criteria)

    criterion_rows: list[str] = []
    operator_labels = {">=": "at least", "<=": "at most", "=": "equals"}
    for criterion in criteria:
        if not isinstance(criterion, dict):
            continue
        unit = str(criterion.get("unit") or "")
        current = _global_coverage_value(criterion.get("actual"), unit)
        threshold = _global_coverage_value(criterion.get("threshold"), unit)
        operator = operator_labels.get(
            str(criterion.get("operator") or ""), str(criterion.get("operator") or "")
        )
        met = criterion.get("met") is True
        criterion_rows.append(
            f'<tr><th scope="row">{esc(str(criterion.get("label") or criterion.get("key") or "Criterion"))}</th>'
            f"<td>{esc(current)}</td><td>{esc(operator)} {esc(threshold)}</td>"
            f'<td><span class="{"pill-ok" if met else "pill-warn"}">'
            f"{'Met' if met else 'Not met'}</span></td></tr>"
        )
    if not criterion_rows:
        criterion_rows.append(
            '<tr><th scope="row">Coverage gate payload</th><td>Not available</td>'
            '<td>Published evidence required</td><td><span class="pill-warn">Not met</span></td></tr>'
        )

    raw_exceptions = doc.get("exceptions")
    exceptions = raw_exceptions if isinstance(raw_exceptions, list) else []
    exception_rows: list[str] = []
    for exception in exceptions:
        if not isinstance(exception, dict):
            continue
        count = exception.get("count")
        if not isinstance(count, int) or isinstance(count, bool) or count < 0:
            continue
        exception_rows.append(
            f'<tr><th scope="row">{esc(str(exception.get("label") or exception.get("key") or "Exception"))}</th>'
            f"<td>{count:,}</td></tr>"
        )
    if exception_rows:
        exceptions_html = f"""<div class="table-wrap"><table>
      <caption>Coverage-gate exceptions by reason</caption>
      <thead><tr><th scope="col">Reason</th><th scope="col">Count</th></tr></thead>
      <tbody>{"".join(exception_rows)}</tbody></table></div>
    <p class="fineprint">A feed record can appear under more than one reason. The JSON lists
    the affected record identifiers.</p>"""
    else:
        exceptions_html = "<p>No coverage-gate exceptions are recorded.</p>"

    methodology_url = (
        "https://github.com/ChelseaKR/gtfs-scorecard/blob/main/docs/global-expansion.md"
    )
    return f"""    <h2 class="section-title" id="global-coverage">European beta readiness</h2>
    <p><span class="{badge_class}">{badge_text}</span> {cohort_line}</p>
    <p>This is a bounded European <abbr title="General Transit Feed Specification">GTFS</abbr>
    Schedule beta gate based on feed records with reviewed reuse evidence. It is not a claim
    of coverage for all European public transport, and it does not assess NeTEx coverage.</p>
    {charts_html}
    <section aria-labelledby="global-criteria-h"><h3 class="section-title" id="global-criteria-h">Readiness criteria</h3>
    <div class="table-wrap"><table>
      <caption>Current European beta measures compared with release thresholds</caption>
      <thead><tr><th scope="col">Measure</th><th scope="col">Current</th>
      <th scope="col">Threshold</th><th scope="col">Status</th></tr></thead>
      <tbody>{"".join(criterion_rows)}</tbody></table></div></section>

    <section aria-labelledby="global-exceptions-h"><h3 class="section-title" id="global-exceptions-h">Exceptions</h3>
    {exceptions_html}</section>

    <p class="fineprint">Read the auditable <a href="/api/v1/global-coverage.json">global coverage JSON</a>
    or the <a href="{methodology_url}">global expansion methodology</a>. Counts are feed records,
    not agencies, operators, routes, or services.</p>"""


def _render_status(
    status_doc: dict[str, Any],
    run_summary: dict[str, Any] | None,
    catalog: list[dict[str, Any]],
    now: dt.datetime,
    global_coverage: dict[str, Any] | None = None,
) -> str:
    """The one public /status/ page. EXP-10 (the refresh/liveness commitment)
    and FIX-11 (latest-run evidence) both used to render their own
    full page to this same URL, so whichever `write()` ran last silently
    clobbered the other's file on disk. This composes both instead: the
    commitment (`_status_commitment_section`, sourced from
    `api/v1/status.json`) on top, framed as what we commit to; latest-run
    evidence (`_status_evidence_section`, sourced from
    `api/v1/run-status.json`) below, framed as latest-run evidence; and the
    bounded European GTFS beta gate last. All three JSON endpoints are
    cross-linked from here and from within each section."""
    canonical = f"{BASE_URL}/status/"
    body = f"""    {_breadcrumb([("Home", "/"), ("Status", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Service status</h1>
    <p class="page-lede">This page shows whether configured feed URLs are responding, whether
    scheduled scoring completed, and whether the bounded European beta criteria are met.
    Direct liveness checks and the mirror-assisted daily run are reported separately because
    they measure different things. Machine-readable at
    <a href="/api/v1/status.json">/api/v1/status.json</a>,
    <a href="/api/v1/run-status.json">/api/v1/run-status.json</a>, and
    <a href="/api/v1/global-coverage.json">/api/v1/global-coverage.json</a>.</p>

    {_route_rule()}
{_status_commitment_section(status_doc)}

    {_route_rule()}
{_status_evidence_section(run_summary, catalog, now)}

    {_route_rule()}
{_global_coverage_section(global_coverage)}"""
    return _page(
        title="Status | GTFS Scorecard",
        description=(
            "The scorecard's monitoring schedule, current direct feed-URL liveness, latest "
            "scoring run, catalog freshness, and bounded European GTFS beta readiness."
        ),
        canonical=canonical,
        body=body,
    )


def _render_press_page() -> str:
    """The reporter's page (/press/): how to cite the data, the claims it does
    and does not support, and where the story-ready cuts live. Guards the
    no-shaming principle at the exact moment it is most at risk: a journalist
    reaching for an unfair ranking on deadline. Pure content, no data."""
    canonical = f"{BASE_URL}/press/"
    body = f"""    {_breadcrumb([("Home", "/"), ("For reporters", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Writing about this data.</h1>
    <p class="page-lede">Everything here is free to use with attribution
    (<abbr title="Creative Commons Attribution 4.0">CC BY 4.0</abbr>): "GTFS Scorecard
    (gtfsscorecard.org), scored on top of the MobilityData gtfs-validator." This page says
    what the numbers can and cannot support, so a story built on them holds up.</p>

    <section class="feed-details"><h2 class="section-title">Claims the data supports</h2>
    <ul>
      <li>"Agency X's published schedule data expired on [date], so trip planners like
      Google Maps stop showing its service." Expiry is read directly from the feed.</li>
      <li>"N of the M feeds this site tracks in [country or subdivision] have expired."
      Counts over the covered set, with the exact geographic scope named.</li>
      <li>"Agency X's feed does not say which stops are wheelchair accessible." A statement
      about published data, and usually a one-setting fix in the agency's software.</li>
      <li>"Across the feeds currently covered, [pct]% publish fare data." This is a claim
      about this site's corpus, not about all agencies in the world.</li>
    </ul></section>

    <section class="feed-details"><h2 class="section-title">Claims it does not support</h2>
    <ul>
      <li><strong>"The worst transit agency in [country]."</strong> The scorecard covers a
      curated set of feeds, not every agency in any country; absence means not covered,
      never failing, and a position here is not a national rank.</li>
      <li><strong>"Agency X's vehicles are inaccessible."</strong> The accessibility number
      measures whether the data is published, never whether a stop or vehicle is usable.</li>
      <li><strong>"Agency X is out of compliance."</strong> Nothing here is an official
      determination; the readiness signals map data quality onto requirements, and the
      official checks belong to the agencies and their regulators.</li>
      <li><strong>Grade differences as agency performance.</strong> A grade describes the
      published feed bytes under a disclosed scoring contract, not the agency's capacity or
      service quality. Public absolute rankings and individual peer percentiles are not
      published; direct comparisons appear only for like-for-like scorecards.</li>
    </ul></section>

    <section class="feed-details"><h2 class="section-title">Story-ready data</h2>
    <p>Every number on this site is downloadable. Start with the
    <a href="/pulse/">coverage overview</a>, then use the country and subdivision
    rows in <a href="/api/v1/by-location.json">the location API</a> to state the
    denominator precisely. For a citable snapshot, use a dated
    <a href="https://github.com/ChelseaKR/gtfs-scorecard/releases">dataset release</a>
    rather than the live site, which can change after a completed scoring run. Methodology, rubric weights, and
    the validator version are all published:
    <a href="/how-to-read/">how to read a scorecard</a> and
    <a href="/data/">the open dataset</a>.</p></section>

    <section class="feed-details"><h2 class="section-title">United States reporting context</h2>
    <p>U.S.-only reporting can also use the <a href="/ntd/">FTA NTD readiness</a>
    view, <a href="/ntd/shapes/">Report Year 2026 shapes.txt explainer</a>, state
    program pages, and the compatibility
    <a href="/api/v1/by-state.json">by-state API</a>. These sources support claims
    about the covered U.S. feeds and should not be generalized to other countries.</p></section>

    <p class="fineprint">Questions about a specific number, or a correction? Open an
    issue on <a href="https://github.com/ChelseaKR/gtfs-scorecard">the repository</a>;
    the data and the code that produced it are both public.</p>"""
    return _page(
        title="Writing about this data — GTFS Scorecard",
        description=(
            "How reporters can use GTFS Scorecard data: attribution, the claims the "
            "numbers support and the ones they do not, and story-ready downloads."
        ),
        canonical=canonical,
        body=body,
    )


def _render_procurement() -> str:
    """A short, copy-paste page for an agency manager writing a vendor contract or
    RFP: language that asks a GTFS vendor to deliver a feed that passes the same
    canonical checks this site scores on. Pure content, no data; it turns the
    scorecard into a procurement lever, framed as a requirement an agency can set
    rather than a failure to catch after the fact."""
    canonical = f"{BASE_URL}/procurement/"
    repo = "https://github.com/ChelseaKR/gtfs-scorecard"
    # The reader who writes one contract often writes several: this page is a
    # standard-setting surface for state programs and the consultancies they
    # hire, which is the bundle's audience rather than a single agency's.
    program_pointer = _bundle_pointer(
        "Setting this bar for more than one agency, as a state program, a "
        "technical-assistance center, or a consultancy?"
    )
    clause = (
        "The vendor shall deliver a GTFS Schedule feed that produces zero errors from the "
        "current MobilityData canonical GTFS validator; includes a feed_info.txt with a "
        "service window covering at least the next 30 days at all times; populates "
        "wheelchair_boarding on stops and wheelchair_accessible on trips; and remains "
        "downloadable at a stable public URL. These are the criteria of the GTFS Scorecard "
        "conformance mark (Valid, Current, Accessible); the agency may verify the feed holds "
        "the mark at any time on its public scorecard page, at no cost to either party."
    )
    acceptance = (
        "Before acceptance, the vendor shall demonstrate the delivered feed earns at least "
        "grade B on the GTFS Scorecard rubric, for example by running "
        "`scorecard try <feed-url> --min-grade B` or the equivalent CI check, and shall "
        "provide the resulting report to the agency."
    )
    return _page(
        title="GTFS quality in your vendor contract — GTFS Scorecard",
        description=(
            "Copy-paste contract and RFP language for asking a GTFS vendor to deliver a "
            "feed that passes the canonical validator and stays current."
        ),
        canonical=canonical,
        body=f"""    {_breadcrumb([("Home", "/"), ("For agencies: procurement", None)])}
    <a class="backlink" href="/">&larr; Home</a>
    <h1 class="page-title">Put feed quality in the contract.</h1>
    <p class="page-lede">A vendor builds your GTFS feed. The cleanest time to require it be
    good is before you sign, not after a rider gets routed to the wrong corner. Here is
    language you can paste into a contract or an <abbr title="Request for Proposal">RFP</abbr>.</p>

    <section class="feed-details"><h2 class="section-title">Sample contract clause</h2>
    <blockquote class="plain-summary">{esc(clause)}</blockquote></section>

    <section class="feed-details"><h2 class="section-title">Sample acceptance test</h2>
    <p>Deliverables need a gate a non-developer can hold. This one is a single command the
    vendor runs and hands you the output of:</p>
    <blockquote class="plain-summary">{esc(acceptance)}</blockquote>
    <p>The conformance mark on the agency's scorecard page is the ongoing version of the
    same gate: it appears while the feed is valid, current, and carries accessibility
    fields, and it disappears when any of those lapses, so a contract can reference it as
    a standing condition rather than a one-time check.</p></section>

    <section class="feed-details"><h2 class="section-title">What each part buys you</h2>
    <ul>
      <li><strong>Zero validator errors</strong> is the same baseline publishers and
      trip-planning apps apply, so your feed loads everywhere riders look.</li>
      <li><strong>A 30-day forward window</strong> stops the silent failure where a feed
      quietly expires and trip planners drop your agency.</li>
      <li><strong>Accessibility fields</strong> let a wheelchair user plan a trip at all.</li>
      <li><strong>A stable public URL</strong> lets trip planners refresh the feed
      reliably instead of silently retaining an obsolete copy.</li>
    </ul></section>

    <section class="feed-details"><h2 class="section-title">Verify it cheaply</h2>
    <p>You do not need to take the vendor's word for it. Find your agency on this site to see
    where the feed stands today, add a <a href="{repo}/blob/main/docs/ci-action.md">GTFS
    Scorecard check</a> to a build so a bad feed fails before it publishes, or
    <a href="/try.html">request a one-off score</a> through the GitHub-backed path.</p></section>

    {program_pointer}

    <p class="fineprint">This is sample language to adapt, not legal advice. Check it against
    your agency's procurement rules.</p>""",
    )
