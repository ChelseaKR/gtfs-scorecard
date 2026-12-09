"""The closed /bundle/ page, as a reader with scripting actually meets it (ADR 0070).

The program report bundle, the monthly refresh, and purchase by invoice are closed.
``web/bundle/index.html`` stays at its address so old links land on a plain notice, and it no
longer loads ``web/src/bundle.js``, so nothing on the page is built from ``/bundle/plan.json``.
``tests/test_program_offers_closed.py`` holds the closed state in the committed markup; these
tests hold it in the rendered DOM, after every script the page does load has run.

The tests that described the open page (four "Buy through Stripe" links, the
payments-off "Not yet available" cards, and the fail-closed notice for an unreadable plan)
exercised ``bundle.js`` rendering into ``#plan-grid``. The page no longer has either, so
those three states no longer exist on it. Reopening the offer is a data change plus
rewriting the closed wording (ADR 0070), and that change would bring its own tests back.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("playwright.sync_api", reason="the e2e dependency group is not installed")

from playwright.sync_api import Page, Request, Route, expect

pytestmark = pytest.mark.e2e

# This file is pipeline/tests/e2e/test_bundle_checkout.py, so parents[3] is the repo root.
REPO_ROOT = Path(__file__).resolve().parents[3]
PLAN_PATH = REPO_ROOT / "web" / "bundle" / "plan.json"
PLAN_ROUTE = "**/bundle/plan.json"
BUY_LABEL = "Buy through Stripe"
PRICE = re.compile(r"\$\s?\d")


def _plan() -> dict[str, Any]:
    plan: dict[str, Any] = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    return plan


def test_the_closed_bundle_page_says_so_and_offers_nothing_to_buy(
    page: Page, base_url: str
) -> None:
    """The committed plan is off, and the page a reader sees takes no order."""
    plan = _plan()
    assert plan["paymentsAvailable"] is False
    assert all(product["checkout_url"] is None for product in plan["products"].values())

    page.goto(f"{base_url}/bundle/")

    expect(page.get_by_role("heading", level=1)).to_have_text("Program report bundles are closed")
    expect(page.get_by_role("link", name=BUY_LABEL)).to_have_count(0)
    expect(page.locator('a[href*="buy.stripe.com"]')).to_have_count(0)
    expect(page.locator("#plan-grid")).to_have_count(0)
    expect(page.locator("main form, main button, main input")).to_have_count(0)
    assert not PRICE.search(page.locator("main").inner_text())

    # What stays free is still one click away.
    main = page.locator("main")
    expect(main.locator('a[href="/agency/unitrans/board/"]')).to_have_count(1)
    expect(main.locator('a[href="/bundle/sample/"]')).to_have_count(1)
    expect(main.locator('a[href="/data/history/"]')).to_have_count(1)


def test_a_plan_that_says_open_still_sells_nothing_from_the_closed_page(
    page: Page, base_url: str
) -> None:
    """Flipping plan.json alone must not reopen the page: it no longer reads the plan.

    A served plan with payments on and a checkout link on every product is the state
    that used to render four buy controls. The closed page neither requests the file
    nor shows anything from it.
    """
    plan = _plan()
    plan["paymentsAvailable"] = True
    for key, product in plan["products"].items():
        product["checkout_url"] = f"https://buy.stripe.com/test_{key}"

    plan_requests: list[str] = []

    def _fulfill(route: Route) -> None:
        route.fulfill(status=200, content_type="application/json", body=json.dumps(plan))

    def _record(request: Request) -> None:
        if request.url.endswith("/bundle/plan.json") or request.url.endswith("/src/bundle.js"):
            plan_requests.append(request.url)

    page.route(PLAN_ROUTE, _fulfill)
    page.on("request", _record)
    page.goto(f"{base_url}/bundle/")
    page.wait_for_load_state("networkidle")

    assert plan_requests == []
    expect(page.get_by_role("link", name=BUY_LABEL)).to_have_count(0)
    expect(page.locator('a[href*="buy.stripe.com"]')).to_have_count(0)
    assert not PRICE.search(page.locator("main").inner_text())
