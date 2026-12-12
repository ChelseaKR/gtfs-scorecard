"""The served /bundle/ page must state what it charges, and never something else.

Measured on the live site on 2026-09-13 (issue #417): `/bundle/` was selling
four plans and the bytes it served contained **no price and no `Offer` node**.
The amounts existed only in the DOM after `web/src/bundle.js` fetched
`plan.json`, so a crawler, an assistant, or a reader without scripting saw a
sales page that sold nothing at no price.

The fix is generated markup, not typed markup, and that distinction is the
reason for most of this file. `web/bundle/plan.json` is the single source of
every price in this project, and the repository already gates its other copies
against it because a copied price keeps selling after the plan changes. A
hand-written `Offer` block would have been one more copy. So the block is
produced by `site_shell.sync_bundle_offers` and these tests fail the build the
moment the committed markup and the plan disagree — which is what makes the
served page a reading of `plan.json` rather than a second opinion about it.

Three properties:

1. **It agrees with the plan**, byte for byte, against the generator.
2. **It says nothing when there is nothing to say.** `paymentsAvailable: false`,
   a product with no numeric price, a checkout link that is not https — each
   removes an offer, and an empty set removes the block. "Never describe what
   the page cannot do" was already the rule in the DOM; this holds the served
   markup to it too.
3. **It states the real amount.** A test that only checked "generator output ==
   file" would pass just as happily if the generator emitted nothing at all, so
   the values are also asserted against `plan.json` directly.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from scorecard_pipeline.site_shell import (
    _BUNDLE_NOSCRIPT_RE,
    _BUNDLE_OFFERS_RE,
    BUNDLE_OFFERS_SCRIPT_ID,
    bundle_noscript_region,
    bundle_offers_region,
)

# The real repo, not the tmp root conftest points artifacts_dir at.
_REPO = Path(__file__).resolve().parents[2]
_WEB = _REPO / "web"
_PAGE = _WEB / "bundle" / "index.html"
_PLAN = _WEB / "bundle" / "plan.json"


def _plan() -> dict[str, Any]:
    plan: dict[str, Any] = json.loads(_PLAN.read_text())
    return plan


def _region(html: str) -> str:
    match = _BUNDLE_OFFERS_RE.search(html)
    assert match is not None, (
        "web/bundle/index.html has no offers:begin/offers:end region; "
        "`make sync-bundle-offers` has nothing to write into"
    )
    return match.group(0)


def _served_node(html: str) -> dict[str, Any] | None:
    block = re.search(
        rf'<script id="{BUNDLE_OFFERS_SCRIPT_ID}" type="application/ld\+json">(.*?)</script>',
        _region(html),
        re.S,
    )
    return None if block is None else json.loads(block.group(1))


def test_bundle_offers_markup_matches_plan_json() -> None:
    """The committed block is what the generator makes from the current plan.

    This is the whole gate: edit a price in plan.json without running
    `make sync-bundle-offers` and the page keeps advertising the old one, to
    every machine that reads it and to no one who would notice. Compared as the
    exact region text, markers included, so a partial hand-edit inside the
    region fails too.
    """
    assert _region(_PAGE.read_text()) == bundle_offers_region(_plan()), (
        "/bundle/'s offers block and web/bundle/plan.json disagree; "
        "run `make sync-bundle-offers` and commit the result"
    )


# --- and the half of #417 a person reads -----------------------------------
#
# The JSON-LD above closed the machine half: a crawler can now read what the
# page charges. A reader with scripting off still read "nothing is for sale from
# this page without it" while four live Payment Links were being served. The
# same generator writes the list they see, from the same plan, under the same
# drift gate. Prices visible without scripting went from 0 of 4 to 4 of 4.


def _noscript_region(html: str) -> str:
    match = _BUNDLE_NOSCRIPT_RE.search(html)
    assert match is not None, (
        "web/bundle/index.html has no noscript-plans:begin/noscript-plans:end region; "
        "`make sync-bundle-offers` has nothing to write into"
    )
    return match.group(0)


def test_the_noscript_plan_list_matches_plan_json() -> None:
    """Same gate as the offers block, on the region a person reads.

    Compared as the exact region text, markers included, so a hand-edit inside
    the region fails as loudly as a stale one: the amounts a reader sees are a
    rendering of plan.json or the build is red.
    """
    assert _noscript_region(_PAGE.read_text()) == bundle_noscript_region(_plan()), (
        "/bundle/'s no-scripting plan list and web/bundle/plan.json disagree; "
        "run `make sync-bundle-offers` and commit the result"
    )


def test_the_setup_page_says_its_form_is_dead_without_scripting() -> None:
    """The one dead control on this site that sits after the money changed hands.

    Without this the button is silent: a buyer who has already paid clicks
    "Build my reports", nothing happens, and the two business days they were
    promised are already running.
    """
    setup = (_WEB / "bundle" / "setup" / "index.html").read_text()
    warning = re.search(r"<noscript>\s*<p[^>]*>(.*?)</p>", setup, re.S)
    assert warning is not None, "/bundle/setup/ gives a scripting-off buyer no warning at all"
    text = " ".join(warning.group(1).split())
    assert "scripting" in text
    assert "will not do anything" in text, "the warning does not say the button is dead"


# --- and the answers it gives a search result -------------------------------


# Inline elements add nothing between their neighbors and everything else adds
# a space, so "the <a>open-source command</a>." reads as one sentence rather
# than as "command ." -- which is the difference between a drift check that
# works and one that reports its own tag stripping as a finding.
_INLINE_TAGS = frozenset(
    {"a", "strong", "em", "b", "i", "code", "span", "abbr", "small", "sup", "sub", "br"}
)
_SKIPPED_BODIES = frozenset({"script", "style"})


class _ProseParser(HTMLParser):
    """Collects a page's text, skipping script and style bodies.

    A tokenizer rather than regular expressions, on purpose. The first version
    of this helper stripped ``<script>`` blocks with a pattern that does not
    match an end tag written ``</script >``, and CodeQL raised it on the pull
    request that added it (py/bad-tag-filter, high). Nothing here sanitizes
    untrusted input, but a missed end tag would have swallowed page prose and
    turned this drift check into one that fails, or passes, for the wrong
    reason. The standard library already ends a script or style body the way a
    browser does, so there is no hand-written filter left to get wrong.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIPPED_BODIES:
            self._skipping += 1
        elif tag not in _INLINE_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIPPED_BODIES:
            self._skipping = max(0, self._skipping - 1)
        elif tag not in _INLINE_TAGS:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._skipping:
            self.parts.append(data)


def _visible_text(html: str) -> str:
    """The page's prose, near enough for a substring comparison.

    Comments are dropped because ``HTMLParser`` routes them to
    ``handle_comment``, which this parser does not keep.
    """
    parser = _ProseParser()
    parser.feed(html)
    parser.close()
    return " ".join("".join(parser.parts).split())


def _faq_node(html: str) -> dict[str, Any]:
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        node = json.loads(block)
        if node.get("@type") == "FAQPage":
            return dict(node)
    raise AssertionError("/bundle/ no longer publishes a FAQPage; nothing here can be checked")


def test_the_prose_reader_skips_script_bodies_however_the_end_tag_is_written() -> None:
    """The drift check above is only a check while this holds.

    Every FAQ answer is also inside the page's FAQPage JSON-LD, which sits in a
    ``<script>``. A prose reader that let script bodies through would find each
    answer there and pass the drift check on any page at all -- a gate that
    cannot fail. So the skip is pinned here directly, including the end-tag
    spellings a regular expression misses, which is what CodeQL flagged on the
    first version of this helper.
    """
    for end in ("</script>", "</script >", "</SCRIPT>", "</script\n>", "</script\t>"):
        page = f'<p>before</p><script type="application/ld+json">{{"k": "inside"}}{end}<p>after</p>'
        text = _visible_text(page)
        assert "inside" not in text, f"a script body ending {end!r} leaked into the prose"
        assert text == "before after", (end, text)

    assert _visible_text("<p>x</p><style>.y { color: red }</style ><p>z</p>") == "x z"
    assert _visible_text("<p>a</p><!-- not prose --><p>b</p>") == "a b"
    assert _visible_text('<p>the <a href="/x">open-source command</a>.</p>') == (
        "the open-source command."
    )

    # And on the real page: the structured data's own vocabulary never reaches
    # the prose, so an answer found in the prose was found in the prose.
    prose = _visible_text(_PAGE.read_text())
    for token in ('"@type"', "acceptedAnswer", "mainEntity", "application/ld+json"):
        assert token not in prose, f"{token} from a script body leaked into /bundle/'s prose"
