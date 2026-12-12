"""Program report bundles, monthly refreshes, and purchase by invoice are closed.

ADR 0086. The history tables are a separate product and stay for sale, so
nothing here touches ``/data/history/``. What this file holds is the closed
state itself: the served plan sells nothing and names no Payment Link, the two
pages that used to take an order say so and carry no price or form, and no
crawler-facing list (the sitemap, llms.txt) advertises either page.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_WEB = _REPO / "web"

_PRICE = re.compile(r"\$\s?\d")
_ORDER_CONTROLS = ("<form", "<button", "<input", "<select", "<textarea", "mailto:")


def _page(relative: str) -> str:
    return (_WEB / relative).read_text(encoding="utf-8")


def test_the_served_plan_sells_nothing_and_links_nowhere() -> None:
    plan = json.loads(_page("bundle/plan.json"))
    assert plan["paymentsAvailable"] is False
    assert all(product["checkout_url"] is None for product in plan["products"].values())
    assert "buy.stripe.com" not in _page("bundle/plan.json")


def test_the_bundle_and_invoice_pages_say_closed_and_take_no_order() -> None:
    for relative in ("bundle/index.html", "invoice/index.html"):
        html = _page(relative)
        main = html[html.index("<main") : html.index("</main>")]
        assert "closed" in main, relative
        assert not _PRICE.search(main), f"{relative} states a price"
        for control in _ORDER_CONTROLS:
            assert control not in main, f"{relative} still carries {control}"
        assert "buy.stripe.com" not in html, relative
        assert 'src="/src/bundle.js"' not in html and 'src="/src/invoice.js"' not in html, relative
        assert '<meta name="robots" content="noindex,follow">' in html, relative
        assert '"offers"' not in html and "FAQPage" not in html, relative


def test_the_closed_bundle_page_keeps_the_free_report_and_the_history_tables_in_reach() -> None:
    main = _page("bundle/index.html")
    assert 'href="/agency/unitrans/board/"' in main
    assert 'href="/bundle/sample/"' in main
    assert 'href="/data/history/"' in main
    assert "board-report.md" in main


def test_neither_page_is_in_the_sitemap_or_llms_txt() -> None:
    sitemap = _page("sitemap.xml")
    assert "/bundle/</loc>" not in sitemap
    assert "/invoice/</loc>" not in sitemap
    llms = _page("llms.txt")
    assert "gtfsscorecard.org/bundle/" not in llms
    assert "gtfsscorecard.org/invoice/" not in llms
    assert "Closed: the program report bundle" in llms


def test_the_seo_config_marks_both_pages_noindex() -> None:
    config = json.loads((_REPO / "site-seo.json").read_text(encoding="utf-8"))
    assert {"/bundle/", "/invoice/"} <= set(config["noindex_path_patterns"])
    assert "/bundle/" not in config["required_json_ld_types"]


def test_no_hand_authored_page_sends_a_reader_to_buy_a_bundle() -> None:
    offenders = []
    for path in sorted(_WEB.rglob("*.html")):
        relative = path.relative_to(_WEB).as_posix()
        if relative.startswith(("agency/", "es/", "bundle/", "invoice/")):
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        if 'href="/invoice/"' in text or "Board report bundle (paid)" in text:
            offenders.append(relative)
    assert offenders == []
