"""Where the paid tier may appear, where it may not, and who checks it.

The program report bundle (ADR 0049) is the only thing on this site that costs
money, and the site's credibility rests on two claims that a visibility change
is the easiest way to break:

1. **Agency-facing scoring is free.** An agency's scorecard, its call brief,
   its board one-pager, and the self-contained report it hands a board carry
   no offer above the shared footer. From 2026-09-18 the scorecard carried one
   program panel (ADR 0058); 0 of 2,945 sessions that landed on an agency page
   reached /bundle/, and ADR 0064 moved the panel to the program rollup pages,
   where the people it addresses already look. These tests assert the
   absences and the panel's new shape, because an absence is exactly what no
   accessibility scan, golden diff, or link checker will notice going away.
2. **A price lives in web/bundle/plan.json and nowhere else.** A price copied
   into a template is a price that keeps selling after the plan changes. A
   price *generated* from that file into a delimited region, by
   ``make sync-bundle-offers``, and compared byte for byte against the
   generator on every run, is not a copy — it is a rendering, and it changes
   when the plan changes or the build fails. The sweep below subtracts exactly
   those regions and nothing else.

The positive half is here too: the tier is meant to be *findable*, so the
pages a reader actually lands on must reach it, and the accessibility gate must
cover every page that renders a purchase surface rather than only the two that
had one when the tier launched.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, cast

import yaml

from scorecard_pipeline.site_shell import (
    _NAV_ITEMS,
    BUNDLE_GENERATED_REGION_RES,
    FOOTER_HTML,
    FOOTER_HTML_ES,
    FOOTER_HTML_WITHOUT_US_TOOLS,
    bundle_noscript_region,
    bundle_offers_region,
    history_noscript_region,
    history_offers_region,
)

# pipeline/tests/test_paid_tier_visibility.py -> parents[2] is the repo root.
_REPO = Path(__file__).resolve().parents[2]
_WEB = _REPO / "web"
_GOLDENS = _REPO / "pipeline" / "tests" / "goldens"

_BUNDLE_HREF = 'href="/bundle/"'
# The second paid tier, the scorecard history tables (ADR 0063).
_HISTORY_HREF = 'href="/data/history/"'
# The sentence /support/, /bundle/, and ADR 0049 all use, verbatim.
_INDEPENDENCE = "buys no influence over grades, methodology, or which agencies are listed"
_FOOTER_TAG = '<footer class="site-footer">'
# A page the crawler is told not to index is not an inbound route to anything.
# Read off the page's own robots tag rather than a path list, so a page that
# changes its mind is counted correctly on the same render.
_NOINDEX_RE = re.compile(r'<meta name="robots"[^>]*noindex')
_PROGRAM_HREF_RE = re.compile(r'href="/program/([a-z0-9-]+)/"')


def _plan() -> dict[str, Any]:
    return cast(dict[str, Any], json.loads((_WEB / "bundle" / "plan.json").read_text()))


def _configured_rollup_ids() -> set[str]:
    """Every rollup slug rollups.yaml declares.

    Derived, never listed here: a hand-maintained copy goes stale the next time
    a rollup is added, and a gate reading a stale list is a gate that cannot
    fail.
    """
    document = yaml.safe_load((_REPO / "rollups.yaml").read_text())
    return {str(entry["id"]) for entry in (document or {}).get("rollups", [])}


def _published_rollup_ids() -> set[str]:
    """Every rollup the render actually wrote a page for, from the goldens."""
    program = _GOLDENS / "program"
    return {
        child.name
        for child in program.iterdir()
        if child.is_dir() and (child / "index.html").is_file()
    }


def _program_links_from_indexable_pages(root: Path | None = None) -> tuple[set[str], int]:
    """Rollup slugs linked from a rendered page's own content, and pages swept.

    Two rules decide what counts, and both are the difference between a gate and
    a decoration:

    * **Split at the shared footer.** Every page on the site carries
      /program/all/ down there, so a sweep over whole documents would call every
      rollup reachable forever on the strength of one footer link. Only the
      content above the footer counts as a route. A page with no footer at all
      must prove it is one of the retired-URL redirect stubs, which carry no
      chrome; otherwise the split found nothing and the caller would be reading
      a whole document while believing it read a body.
    * **Skip noindex pages.** The call brief already links its state rollup and
      is `noindex,follow`. Counting it would report the rollups reachable while
      no indexable page named one, which is exactly the state measured on
      2026-09-12.

    Neither rule is exercised by the committed fixture -- its three agencies
    carry no state, so no golden brief links a rollup at all, and the fixture is
    exactly where both failures are impossible. ``root`` exists so the rules
    themselves can be tested against pages built to break them; see
    ``test_the_reach_sweep_counts_only_a_page_own_content``.
    """
    root = root or _GOLDENS
    linked: set[str] = set()
    swept = 0
    for path in sorted(root.rglob("*.html")):
        relative = path.relative_to(root)
        if relative.parts[0] == "report":
            continue  # the board report is a document, not a page on this site
        html = path.read_text()
        if _NOINDEX_RE.search(html):
            continue
        head, separator, _footer = html.partition(_FOOTER_TAG)
        if not separator:
            assert 'http-equiv="refresh"' in html, (
                f"{relative}: no shared footer and not a redirect stub, so the "
                "split below would read the whole document as page content"
            )
            continue
        swept += 1
        linked.update(_PROGRAM_HREF_RE.findall(head))
    return linked, swept


# --- the tier is findable -------------------------------------------------


def test_the_shared_footer_no_longer_sells_the_closed_bundle() -> None:
    """Program report bundles are closed (ADR 0086): the footer that reaches
    every page carries no link to /bundle/ or /invoice/ and no "paid" bundle
    label, and still says that a purchase buys no influence."""
    for footer in (FOOTER_HTML, FOOTER_HTML_WITHOUT_US_TOOLS):
        assert _BUNDLE_HREF not in footer
        assert 'href="/invoice/"' not in footer
        assert "Board report bundle" not in footer
        assert _INDEPENDENCE in footer


def test_the_spanish_footer_deliberately_does_not_sell_anything() -> None:
    """/es/ is the site's only rider-facing page, and its footer is a short strip
    of the few destinations a Spanish reader can act on.

    The bundle is an English-only purchase made by program staff, so it is left
    out on purpose rather than by oversight. Recorded as a test because the
    absence is the decision: adding the link should be a deliberate edit here,
    not a footer tidy-up. Discovery does not depend on it either way, since
    /bundle/ is linked from every English page and listed in the sitemap.
    """
    assert "/bundle/" not in FOOTER_HTML_ES
    assert "bundle" not in FOOTER_HTML_ES.lower()


def test_the_footer_carries_no_price() -> None:
    """Prices come from plan.json at view time; the footer is static HTML on
    every page, so it can only ever carry a stale one."""
    products = _plan()["products"]
    assert isinstance(products, dict)
    for product in products.values():
        assert f"${product['price']}" not in FOOTER_HTML


def test_no_landing_surface_offers_the_closed_bundle() -> None:
    """The pages a reader arrives on do not send anyone to buy a bundle. About
    and the data page may still name the closed bundle in a sentence, and say
    where the free board report is."""
    for rel in ("index.html", "support/index.html"):
        text = (_WEB / rel).read_text()
        assert _BUNDLE_HREF not in text, rel
        assert 'href="/invoice/"' not in text, rel
    for rel in ("about/index.html", "data/index.html"):
        text = (_WEB / rel).read_text()
        assert "closed" in text, rel
        assert 'href="/invoice/"' not in text, rel

    # /tools/ and the program rollups are generated; assert the shipped output.
    assert _BUNDLE_HREF not in (_GOLDENS / "tools" / "index.html").read_text()
    rollup = (_GOLDENS / "program" / "california" / "index.html").read_text()
    assert _BUNDLE_HREF not in rollup
    assert "Program report bundles are closed" in rollup


def test_each_landing_surface_reaches_the_history_tables_too() -> None:
    """The second paid tier (ADR 0063) is reached the way the first is: from
    the pages a reader arrives on, in each page's own content above the shared
    footer, so a footer-only route cannot satisfy this.

    Measured on the live site on 2026-10-06, before these pointers landed:
    only /data/ and /support/ linked /data/history/; the home page linked
    /bundle/ three times and the history tables never; /tools/ did not list
    it; and the two paid pages did not cross-link. The owner's decision was
    passive pointers on exactly these surfaces, and nothing in the shared nav
    or footer and nothing on an agency page (the test two below).
    """
    # Every one of these carries the shared footer; split on it.
    for rel, footer_tag in (
        ("index.html", _FOOTER_TAG),
        ("data/index.html", _FOOTER_TAG),
        ("support/index.html", _FOOTER_TAG),
        ("bundle/index.html", _FOOTER_TAG),
    ):
        head, separator, _footer = (_WEB / rel).read_text().partition(footer_tag)
        assert separator, f"{rel}: no footer found; the split below proves nothing"
        assert _HISTORY_HREF in head, f"{rel}: reaches the history tables only through the footer"
    tools = (_GOLDENS / "tools" / "index.html").read_text().partition(_FOOTER_TAG)[0]
    assert _HISTORY_HREF in tools, "/tools/ does not list the history tables"
    # The bundle is closed (ADR 0086), so the history page no longer points at it
    # for the reader who needs board reports rather than tables.
    history = (_WEB / "data" / "history" / "index.html").read_text().partition(_FOOTER_TAG)[0]
    assert "sold separately" not in history, "/data/history/ still offers the closed bundle"


def test_the_free_history_sample_is_reachable_without_the_price_page() -> None:
    """The history tables' free sample sat only on the price page, below the
    plan, so a reader had to land on a price to find it. The open-data page,
    llms.txt, the README, and the API reference link it directly, and the
    anchor they name is the sample section the page really carries."""
    sample_anchor = "/data/history/#sample-h"
    history = (_WEB / "data" / "history" / "index.html").read_text()
    assert 'id="sample-h"' in history, "the anchor the pointers name is gone"

    data_head, separator, _footer = (
        (_WEB / "data" / "index.html").read_text().partition(_FOOTER_TAG)
    )
    assert separator, "data/index.html: no footer found; the split proves nothing"
    assert f'href="{sample_anchor}"' in data_head
    assert 'href="/data/history/sample/DATA-DICTIONARY.md"' in data_head
    assert (_WEB / "data" / "history" / "sample" / "DATA-DICTIONARY.md").is_file()

    for path in (_WEB / "llms.txt", _REPO / "README.md", _REPO / "docs" / "api.md"):
        assert f"https://gtfsscorecard.org{sample_anchor}" in path.read_text(), path.name


def test_the_tools_page_marks_every_paid_entry_and_no_free_one() -> None:
    """/tools/ states what each entry costs beside its link. Both paid tiers
    carry "Paid" there and no free entry does, so the list cannot describe a
    purchase as free by default, which is how the bundle was once listed."""
    tools = (_GOLDENS / "tools" / "index.html").read_text().partition(_FOOTER_TAG)[0]
    entries = re.findall(r'<li class="finding">.*?</li>', tools, re.S)
    assert len(entries) > 10, "the tools list collapsed; this test would prove nothing"
    paid = set()
    for entry in entries:
        href = re.search(r'href="([^"]+)"', entry)
        assert href is not None, entry
        if '<span class="availability">Paid</span>' in entry:
            paid.add(href.group(1))
    assert paid == {"/data/history/"}


def test_the_history_tables_stay_out_of_the_shared_chrome_and_off_agency_pages() -> None:
    """The decision, recorded: the pointers above are the whole set.

    The shared nav and footer reach every page at once and stay as they were.
    An agency's scorecard, call brief, board one-pager, and clearance log name
    nothing about this tier, the way they name nothing about the bundle
    (ADR 0064 moved the program panel to the rollup pages). Swept over every agency
    golden rather than a list, so a new agency page family is covered the day
    it renders.
    """
    for footer in (FOOTER_HTML, FOOTER_HTML_WITHOUT_US_TOOLS, FOOTER_HTML_ES):
        assert "/data/history/" not in footer
    assert all("/data/history/" not in href for _label, href in _NAV_ITEMS)

    swept = 0
    for path in sorted((_GOLDENS / "agency").rglob("*.html")):
        relative = path.relative_to(_GOLDENS)
        html = path.read_text()
        head, separator, _footer = html.partition(_FOOTER_TAG)
        if not separator:
            assert 'http-equiv="refresh"' in html, (
                f"{relative}: no shared footer and not a redirect stub; the split proves nothing"
            )
            continue
        assert "/data/history/" not in head, f"{relative}: names the history tables"
        swept += 1
    assert swept >= 9, f"only {swept} agency pages were swept; this gate would prove little"


def test_the_program_audience_pages_say_the_bundle_is_closed_above_the_footer() -> None:
    """The program-audience pages (/procurement/, /pulse/, /program/all/) used to
    point at the paid bundle. They now say the board reports are free and carry
    the independence promise, and none of them sends a reader to buy.

    Split on the shared footer, so a footer-only mention does not count.
    """
    for rel in ("procurement/index.html", "pulse/index.html", "program/all/index.html"):
        html = (_GOLDENS / rel).read_text()
        head, sep, _footer = html.partition('<footer class="site-footer">')
        assert sep, f"{rel}: no shared footer found; the split below proves nothing"
        assert _BUNDLE_HREF not in head, f"{rel}: still points at the closed bundle"
        assert _INDEPENDENCE in head, f"{rel}: lost the independence sentence."

    tools = (_GOLDENS / "tools" / "index.html").read_text()
    assert _BUNDLE_HREF not in tools.partition('<footer class="site-footer">')[0]


def test_the_reach_sweep_counts_only_a_page_own_content(tmp_path: Path) -> None:
    """The two rules the gate below stands on, against pages built to break them.

    The committed fixture cannot exercise either: its agencies carry no state,
    so no golden call brief links a rollup, and the shared footer links only
    `all`, which is published anyway. A guard whose failure mode is unreachable
    from the fixture is a guard nobody has measured, so these pages are written
    here on purpose:

    * a footer-only link, which is how every page on the real site mentions
      /program/all/ and must never count as a route;
    * a `noindex` page with the link in its body, which is the call brief;
    * an indexable page with the link in its body, which is the only thing that
      does count;
    * a page with neither a footer nor a meta refresh, which means the split
      found nothing and the sweep must refuse rather than read the whole
      document as though it were page content.
    """
    footer = _FOOTER_TAG + '<a href="/program/in-the-footer/">rollups</a></footer>'

    (tmp_path / "footer-only").mkdir()
    (tmp_path / "footer-only" / "index.html").write_text(f"<main>nothing here</main>{footer}")
    (tmp_path / "brief").mkdir()
    (tmp_path / "brief" / "index.html").write_text(
        '<meta name="robots" content="noindex,follow">'
        '<main><a href="/program/noindex-only/">portfolio</a></main>' + footer
    )
    (tmp_path / "real").mkdir()
    (tmp_path / "real" / "index.html").write_text(
        '<main><a href="/program/counted/">portfolio</a></main>' + footer
    )
    (tmp_path / "stub").mkdir()
    (tmp_path / "stub" / "index.html").write_text(
        '<meta http-equiv="refresh" content="0; url=/pulse/">'
    )

    linked, swept = _program_links_from_indexable_pages(tmp_path)
    assert linked == {"counted"}
    # Two of the four: the noindex brief and the redirect stub are not routes.
    assert swept == 2

    (tmp_path / "chromeless").mkdir()
    (tmp_path / "chromeless" / "index.html").write_text(
        '<main><a href="/program/uncounted/">portfolio</a></main>'
    )
    try:
        _program_links_from_indexable_pages(tmp_path)
    except AssertionError as failure:
        assert "not a redirect stub" in str(failure)
    else:  # pragma: no cover - the sweep must refuse this page
        raise AssertionError("a page with no footer was swept as though it had one")


def test_every_published_program_rollup_is_reachable_from_an_indexable_page() -> None:
    """The reach metric, and the one that read **zero** the day it was written.

    Measured against the deployed site on 2026-09-12: 67 program rollups were in
    the sitemap, and the only /program/ link any page emitted was
    /program/all/, inside the shared footer. The other 66 had no inbound link
    from any indexable page at all. The index of them existed only inside the
    JavaScript app at /app/#/programs, which no crawler and no reader without
    JavaScript can follow, and /program/ itself returned 404.

    That is worth a gate precisely because presence was already solved: the
    offer reached 6,177 of 6,355 rendered pages, on the one page family nothing
    linked. A page in the sitemap that nothing links is a page a reader arrives
    at by guessing a URL.

    Both id sets are derived — one from rollups.yaml, one from what the render
    wrote — and the sweep asserts it found pages before concluding anything from
    them.
    """
    configured = _configured_rollup_ids()
    assert configured, "rollups.yaml declares no rollups; this gate would pass vacuously"

    published = _published_rollup_ids()
    assert published, "no rollup pages were rendered; this gate would pass vacuously"
    assert published <= configured, (
        f"rollup pages were rendered for ids rollups.yaml does not declare: "
        f"{sorted(published - configured)}"
    )

    linked, swept = _program_links_from_indexable_pages()
    assert swept > 20, f"the page sweep collapsed at {swept} pages; it would prove nothing"

    orphans = published - linked
    assert not orphans, (
        f"these rollups have no inbound link from any indexable page's own "
        f"content: {sorted(orphans)}. The shared footer does not count — it "
        "carries one rollup on every page and would make this gate unfailable."
    )


def test_the_program_index_is_itself_reachable_from_the_agency_directory() -> None:
    """The index gives 66 rollups their only route, so it needs one of its own.

    /agencies/ is the "Find an agency" nav stop and the obvious place to start
    for someone who supports many of them. Its own wayfinding line offered four
    other views of the same scorecards and did not mention the per-program one,
    which is how a reader serving forty agencies was told about a map and never
    about the page for their job.
    """
    head, separator, _footer = (
        (_GOLDENS / "agencies" / "index.html").read_text().partition(_FOOTER_TAG)
    )
    assert separator, "no shared footer found; the split below proves nothing"
    assert 'href="/program/"' in head, (
        "/agencies/ does not offer the program view among its other views of "
        "the same scorecards, so the rollup index is reachable only by guessing"
    )


def test_the_program_index_publishes_no_average_its_own_rollup_page_withholds() -> None:
    """One guard, two surfaces, and no number the data does not support.

    A rollup with no comparison cohort prints "average unavailable" on its own
    page. The index lists the same rollups in one line each, which is exactly
    the shape where a missing measurement gets rendered as a confident number:
    a bare `average_score` read straight out of the artifact would have printed
    one for every rollup whose page declines to. Both surfaces call
    ``_rollup_guarded_summary``; this asserts they agree on the output.
    """
    index_html = (_GOLDENS / "program" / "index.html").read_text()
    rows = re.findall(r'<li class="agency-card">.*?</li>', index_html, re.S)
    assert rows, "the program index rendered no rows; this test would prove nothing"

    published = _published_rollup_ids()
    listed = set(_PROGRAM_HREF_RE.findall(index_html))
    assert listed == published, (
        f"the index lists {sorted(listed)} but the render published {sorted(published)}"
    )

    for rollup_id in sorted(published):
        page = (_GOLDENS / "program" / rollup_id / "index.html").read_text()
        row = next(r for r in rows if f'href="/program/{rollup_id}/"' in r)
        assert ("average unavailable" in page) == ("average unavailable" in row), (
            f"{rollup_id}: the index and the rollup page disagree about whether "
            "this group has a publishable average"
        )


def test_the_paid_tier_pointer_is_one_shared_string_not_four_paraphrases() -> None:
    """Two promises ("free for every agency", "buys no influence") are the whole
    basis for selling anything here, so every generated surface says them the
    same way. Constants, checked through the rendered pages: a copy-pasted
    variant that drifts one word fails the assertions above, and a second
    constant that says it differently fails this one.
    """
    from scorecard_pipeline.render_site import (
        _BUNDLE_FREE_NOTE,
        _BUNDLE_INDEPENDENCE,
        _bundle_pointer,
    )

    assert _INDEPENDENCE in _BUNDLE_INDEPENDENCE
    assert "free" in _BUNDLE_FREE_NOTE

    pointer = _bundle_pointer("Lead sentence?")
    assert "/bundle/" not in pointer, "the bundle is closed; nothing here sends a reader to buy"
    assert _BUNDLE_FREE_NOTE in pointer
    assert _BUNDLE_INDEPENDENCE in pointer
    assert "open-source command" in pointer

    # The four generated pages that carry the pointer all say the same free thing.
    for rel in (
        "procurement/index.html",
        "pulse/index.html",
        "program/all/index.html",
        "program/index.html",
    ):
        head = (_GOLDENS / rel).read_text().partition('<footer class="site-footer">')[0]
        assert _BUNDLE_HREF not in head, rel
        assert "board one-pager" in head, rel


def test_the_app_says_what_its_static_twin_says_about_the_paid_tier() -> None:
    """web/src/app.js renders the same rollups the static site publishes.

    #/program/<id> is the app's drawing of /program/<id>/, the page whose static
    twin carries the offer, and #/programs is the index the static site now
    publishes at /program/. Until this landed, app.js contained the string
    "bundle" zero times: one view of one page named the tier and the other did
    not, which is a defect regardless of whether anyone buys anything.

    The two promises are pinned against the Python constants rather than a copy
    of them, so a reworded promise fails here instead of quietly shipping two
    versions of the same sentence. The app must not quote a price: plan.json
    owns those, and the sweep below would catch it anyway.
    """
    from scorecard_pipeline.render_site import _BUNDLE_FREE_NOTE, _BUNDLE_INDEPENDENCE

    app = (_WEB / "src" / "app.js").read_text()
    assert _BUNDLE_INDEPENDENCE in app
    assert _BUNDLE_FREE_NOTE in app
    assert app.count(_BUNDLE_INDEPENDENCE) == 1, (
        "the independence promise is written twice in app.js; it is a constant"
    )
    assert 'href="/bundle/"' not in app, "the bundle is closed; the app must not send anyone to buy"

    # And only on the two group views. A per-agency view in the app is the same
    # reader as /agency/<id>/, where the tier stays out of the body, and
    # #/cohort is a reader's own followed list -- an owner call, deliberately
    # not taken here.
    bodies = dict(
        zip(
            re.findall(r"^(?:async )?function (\w+)\(", app, re.M),
            re.split(r"^(?:async )?function \w+\(", app, flags=re.M)[1:],
            strict=True,
        )
    )
    for view in ("renderScorecard", "renderCohort"):
        assert view in bodies, f"{view} was renamed; this absence test now checks nothing"
        body = bodies[view]
        assert "bundlePointer(" not in body and "BUNDLE_INDEPENDENCE" not in body, (
            f"{view} names the closed tier"
        )
    for view in ("renderPrograms", "renderProgram"):
        body = bodies[view]
        assert "BUNDLE_INDEPENDENCE" in body or "bundlePointer(" in body, (
            f"{view} renders a page whose static twin says the bundle is closed, and says nothing"
        )


def test_the_app_rollup_offer_reads_word_for_word_like_the_static_rollup() -> None:
    """#/program/<id> and /program/<id>/ are two renderings of one page.

    The offer block is authored twice, once in Python and once in JavaScript,
    which is the shape where two surfaces drift into saying different things
    about the same purchase. Compared as text rather than as markup, so the
    `reveal` class and the template interpolation do not count as a difference
    and a changed sentence does.
    """
    from scorecard_pipeline.render_site import (
        _BOARD_REPORT_DOC_URL,
        _BUNDLE_INDEPENDENCE,
        _ROLLUP_BUNDLE_SECTION,
    )

    def visible(markup: str) -> str:
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup)).strip()

    app = (_WEB / "src" / "app.js").read_text()
    start = app.index('<section aria-labelledby="bundle-h"')
    end = app.index("</section>", start) + len("</section>")
    rendered = (
        app[start:end]
        .replace("${BUNDLE_INDEPENDENCE}", _BUNDLE_INDEPENDENCE)
        .replace("${BOARD_REPORT_DOC_URL}", _BOARD_REPORT_DOC_URL)
    )
    assert "${" not in rendered, "an unsubstituted interpolation would compare as literal text"

    assert visible(rendered) == visible(_ROLLUP_BUNDLE_SECTION)


def test_the_home_page_has_no_program_tier_section_for_the_closed_bundle() -> None:
    html = (_WEB / "index.html").read_text()
    assert 'id="program-tier-h"' not in html
    assert "data-plan-summary" not in html
    assert 'src="/src/plan-summary.js"' not in html


# --- and it stays away from a specific agency's grade ----------------------


_PROGRAM_PANEL_RE = re.compile(
    r'<section class="action-panel program-offer" aria-labelledby="bundle-h">.*?</section>',
    re.S,
)


def test_agency_pages_name_nothing_paid_above_the_footer() -> None:
    """The scorecard, the call brief, and the on-site board one-pager are the
    free product. Since ADR 0064 none of them names the paid tier above the
    shared footer: the program panel the scorecard carried under ADR 0058 now
    lives on the program rollup pages (the next test pins it there).

    Split on the footer rather than searching the whole document, or this test
    would pass the moment the footer link were moved into the page body. Swept
    over every agency golden, so a new agency page family is covered the day
    it renders.
    """
    swept = 0
    scorecards = 0
    for path in sorted((_GOLDENS / "agency").rglob("*.html")):
        rel = path.relative_to(_GOLDENS).as_posix()
        html = path.read_text()
        head, sep, _footer = html.partition(_FOOTER_TAG)
        if not sep:
            assert 'http-equiv="refresh"' in html, (
                f"{rel}: no shared footer and not a redirect stub; the split proves nothing"
            )
            continue
        swept += 1
        assert "/bundle/" not in head, (
            f"{rel}: the paid tier is named on an agency page. The program panel "
            "lives on the program rollup pages (ADR 0064)."
        )
        assert "program-offer" not in head, f"{rel}: carries the program panel"
        # The primary nav's "For programs" stop (the 2026-11 IA) links the free
        # /program/ hub from every page's header. What this guards is the page
        # itself: nothing between <main> and the report body names a program stop.
        page_head = head.partition("<main")[2].partition('class="report-content"')[0]
        assert page_head, f"{rel}: no <main> found; the check below proves nothing"
        assert "For programs" not in page_head, (
            f"{rel}: the report route still lists a program stop"
        )
        if rel.count("/") == 2:
            scorecards += 1
    assert scorecards >= 3, f"only {scorecards} scorecard pages were swept"
    assert swept >= 9, f"only {swept} agency pages were swept; this gate would prove little"


def test_the_rollup_pages_say_the_bundle_is_closed_after_the_member_list() -> None:
    """ADR 0086 replaces the program panel (ADR 0064) with one short section on
    every rollup page, after the member list: the board reports are free, the
    bundle is closed, and a purchase buys no influence. No price, no counted
    purchase link, no sample link."""
    rollups = sorted((_GOLDENS / "program").glob("*/index.html"))
    assert {p.parent.name for p in rollups} >= {"all", "california"}, (
        "the rollup goldens moved; this test would sweep nothing"
    )
    for path in rollups:
        rel = path.relative_to(_GOLDENS).as_posix()
        head, sep, _footer = path.read_text().partition(_FOOTER_TAG)
        assert sep, f"{rel}: no shared footer found; the split below proves nothing"
        assert head.count('id="bundle-h"') == 1, f"{rel}: expected exactly one bundle section"
        assert "Program report bundles are closed." in head, rel
        assert _INDEPENDENCE in head, f"{rel}: dropped the independence promise"
        assert 'data-measure="bundle_panel_click"' not in head, rel
        assert _BUNDLE_HREF not in head, rel
        assert head.index('id="members-h"') < head.index('id="bundle-h"'), (
            f"{rel}: the bundle section moved above the member list"
        )


def test_the_self_contained_board_report_carries_no_purchase_link() -> None:
    """report.py's document travels off this site: it is emailed, printed, and
    put in board packets, and it is also the thing the bundle sells. A purchase
    link in its methodology footer would advertise the bundle inside the very
    artifact a program bought, to the agency whose grade it carries.

    Deliberate owner-visible policy: the footer is unchanged, and this test is
    the record of that decision rather than an accident waiting to be undone.
    """
    for golden in sorted((_GOLDENS / "report").glob("*.html")):
        text = golden.read_text()
        assert "/bundle/" not in text, golden.name
        assert "buy" not in text.lower(), golden.name


def test_the_printed_one_pager_drops_the_footer_entirely() -> None:
    """On paper the shared footer is not rendered at all, so the board packet
    an agency prints from its own page carries no link to anything paid."""
    css = (_WEB / "src" / "styles.css").read_text()
    print_block = re.search(r"@media print \{(.*?)\n\}", css, re.S)
    assert print_block is not None
    assert re.search(r"\.site-footer[^{]*\{[^}]*display:\s*none", print_block.group(1))


def test_the_program_rollup_names_the_tier_after_the_member_list() -> None:
    """The one generated page family that names the tier in its body. It is a
    group view, read by the people the tier is for, and the offer sits after
    the member list rather than beside any one grade."""
    html = (_GOLDENS / "program" / "california" / "index.html").read_text()
    assert html.index('id="members-h"') < html.index('id="bundle-h"')
    assert _INDEPENDENCE in html
    assert "free, printable board one-pager on its own page" in html


# --- every price comes from plan.json -------------------------------------


def _generated_regions(text: str) -> list[str]:
    """Every ``make sync-bundle-offers`` region in ``text``, in file order."""
    return [
        match.group(0)
        for pattern in BUNDLE_GENERATED_REGION_RES
        for match in pattern.finditer(text)
    ]


def _without_generated_regions(text: str) -> str:
    """``text`` with those regions removed, so a sweep sees only typed markup."""
    for pattern in BUNDLE_GENERATED_REGION_RES:
        text = pattern.sub(" ", text)
    return text


def test_no_template_carries_a_price_that_plan_json_owns() -> None:
    """The design rule from ADR 0049: "/bundle/ and /bundle/setup/ read every
    price from web/bundle/plan.json". Every new surface reads it the same way,
    so switching the tier off stays a data change.

    Searched as the rendered amount ("$149"), which is the form that would
    actually mislead a reader, rather than the bare digits.

    **The one exemption, and why it is not a hole.** ``/bundle/`` states its
    prices in the served bytes -- issue #417 measured a page selling four plans
    whose HTML contained no amount at all, which is how a crawler, an assistant,
    and a reader with scripting off all saw a sales page that sold nothing.
    Those amounts are generated into two marker-delimited regions by
    ``make sync-bundle-offers`` and are re-derived from ``plan.json`` here on
    every run: a hand-edit inside the markers fails just as a hand-typed price
    outside them does, and a price changed in ``plan.json`` without a re-sync
    fails too. The sweep therefore subtracts the regions rather than the file,
    and asserts which file was allowed to have any -- so the exemption cannot
    widen to a second page, or to the rest of this one, without failing here.
    """
    plan = _plan()
    products = plan["products"]
    assert isinstance(products, dict)
    # The history tables (ADR 0063) own their price in a second plan file,
    # swept the same way: an amount from either file typed anywhere fails.
    history_plan = json.loads((_WEB / "data" / "history" / "plan.json").read_text())
    history_products = history_plan["products"]
    assert isinstance(history_products, dict)
    amounts = [
        f"${product['price']}"
        for product in (*products.values(), *history_products.values())
        if isinstance(product.get("price"), (int, float))
    ]
    assert amounts, "plan.json lists no products; this test would pass vacuously"

    searched = [
        *(path for path in _WEB.rglob("*.html") if "/agency/" not in path.as_posix()),
        *(_WEB / "src").glob("*.js"),
        *(_REPO / "pipeline" / "src" / "scorecard_pipeline").glob("*.py"),
    ]
    assert len(searched) > 100, "the file sweep collapsed; it would prove nothing"

    exempted: dict[str, list[str]] = {}
    for path in searched:
        text = path.read_text(errors="ignore")
        # A generated region is a markup construct. The subtraction applies only
        # to markup, so the generator's own source -- which necessarily contains
        # the marker strings it writes -- is still swept in full. It is, and it
        # caught two prices typed into docstrings while this was being written.
        if path.suffix == ".html":
            regions = _generated_regions(text)
            if regions:
                exempted[path.relative_to(_REPO).as_posix()] = regions
            text = _without_generated_regions(text)
        for amount in amounts:
            assert amount not in text, (
                f"{path}: carries the literal price {amount} outside any generated region"
            )

    # Exactly one file may hold generated regions, and its regions must be what
    # the generator produces from the plan as it stands right now. Without this
    # the subtraction above would be blanket permission to type anything between
    # two comment markers.
    assert sorted(exempted) == ["web/bundle/index.html", "web/data/history/index.html"], (
        f"generated price regions appeared in {sorted(exempted)}; only /bundle/ and "
        "/data/history/ may carry them"
    )
    assert exempted["web/bundle/index.html"] == [
        bundle_offers_region(plan),
        bundle_noscript_region(plan),
    ], "the exempted regions are not what `make sync-bundle-offers` writes from plan.json"
    assert exempted["web/data/history/index.html"] == [
        history_offers_region(history_plan),
        history_noscript_region(history_plan),
    ], "the history page's regions are not what `make sync-bundle-offers` writes from its plan"


# --- and the accessibility gate sees what was added -----------------------


def test_the_a11y_gate_covers_every_page_that_renders_a_purchase_surface() -> None:
    """A purchase control rendered after a fetch is invisible to a scan that
    does not wait for it, and a page that is not in the config is not scanned
    at all. Derive the page set from the markup instead of maintaining a list:
    adding a plan summary to a sixth page fails here until the gate covers it.
    """
    config = json.loads((_REPO / ".pa11yci.json").read_text())
    waits = {}
    for entry in config["urls"]:
        url = entry["url"] if isinstance(entry, dict) else entry
        waits[url.replace("http://127.0.0.1:8080", "")] = (
            entry.get("wait", 0) if isinstance(entry, dict) else 0
        )

    rendered_from_plan_json = set()
    for path in _WEB.rglob("*.html"):
        text = path.read_text(errors="ignore")
        if "data-plan-summary" in text or 'id="plan-grid"' in text:
            served = "/" + path.relative_to(_WEB).as_posix().removesuffix("index.html")
            rendered_from_plan_json.add(served.replace("/index.html", "/"))

    # The bundle is closed: neither the bundle page, the home page, nor /support/
    # renders a plan any more. Whatever still does must be opened by the gate.
    assert not rendered_from_plan_json & {"/", "/bundle/", "/support/"}
    for served in sorted(rendered_from_plan_json):
        assert served in waits, f"{served} renders a plan but the axe gate never opens it"
        assert waits[served] >= 1000, (
            f"{served} renders its plan after a fetch; without a wait the scan "
            "examines a page that has no purchase surface on it yet"
        )
