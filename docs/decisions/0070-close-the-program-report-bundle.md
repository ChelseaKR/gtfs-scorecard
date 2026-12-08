# ADR 0070: Close the program report bundle, the monthly refresh, and the invoice path

**Status:** Accepted (2026-12-07). Amends [ADR 0049](0049-a-checkout-is-the-named-user.md)
and [ADR 0064](0064-program-offer-moves-to-program-pages.md).

## Context

The program report bundle opened on 2026-09-12 with four Stripe Payment Links
(two one-time sizes, a monthly refresh, and a yearly refresh) and, later, a page
to buy by invoice or purchase order for public agencies and programs that could
not use a card link.

The day-90 review of 2026-12-07 found no demand. Revenue was $0, and the Stripe
webhook function had no invocations from 2026-10-08. Over the previous 28 days
the page `/bundle/` recorded 0 checkouts started. Of 100 users who ever reached
it, 89 arrived on 2026-09-18, the day of a paid advertising burst, and the other
days added about 15. The decision rule in `docs/program-plan.md` says to halve
the price once above about 50 visitors; without the advertising day the count is
about 15, and a price cut cannot be tested on a page that gets about three
visitors a month.

Separately, the invoice page is written for public agencies and programs, and
the first buyer the bundle names is a state program. The owner's rule of
2026-11-07 is no side products sold to government buyers.

Winding down saves nothing on the AWS bill. The reasons are the buyer rule and
the lack of demand, not cost.

## Decision

- **Closed:** the one-time bundles (up to 25 and up to 100 agencies), the monthly
  and yearly refresh, and purchase by invoice or purchase order.
- **Stays:** the free site, every agency's own board report, the open-source
  command that builds a board report for any agency, the sample cover at
  `/bundle/sample/`, and the scorecard history tables ([ADR 0063](0063-history-tables-paid-tier.md)),
  which are a card purchase for researchers and vendors and carry their own
  review date, about 2027-01-05.
- **Pages:** `/bundle/` and `/invoice/` stay at their addresses so old links land
  on a plain notice. Each says the offer is closed, says what is still free, and
  says how to reach the maintainer about an order placed before the close. Both
  are `noindex,follow`, out of the sitemap, out of `llms.txt`, and out of the
  shared footer, the tool list, the home page, `/support/`, and the rollup pages.
  Neither carries a price, a form, a checkout link, or a script.
- **Plan file:** `web/bundle/plan.json` says `paymentsAvailable: false` and every
  `checkout_url` is null. The prices stay in the file as the record, so the
  three-way price agreement test (`docs/program-plan.md`, `scripts/stripe-setup.sh`,
  the plan) keeps its meaning. With payments off, the offers markup and the
  no-scripting plan list render nothing, which `make sync-bundle-offers` produces.
- **Rollup pages and the app:** the program panel of ADR 0064 gives way to one
  short section, "Board reports for this group", that says the reports are free,
  links the open-source command, says the bundle is closed, and repeats that a
  purchase buys no influence. Program-audience pages that pointed at the bundle
  say the same thing about the free report.

## What was left in place on purpose

The fulfillment stack (`infra/program-bundle`, the report-bundle workflow, the
bundle CLI, the invoice quote generator, `bundle.js`, `invoice.js`, and
`plan-summary.js`) is unchanged and unreferenced by any live page. The history
tables are delivered by the same stack, so it cannot be removed with this change.
Reopening the offer is a data change plus rewriting the closed wording; the
guards that held the open state (price agreement, offers markup, visibility
sweeps) were rewritten here to hold the closed state, and the ones that tested
only an open page were removed.

## Owner steps outside this change

Deactivating the four bundle Payment Links in the Stripe Dashboard, and checking
that no subscription is active, are done by the owner. They must come after this
change is live, so a visitor never reaches a dead link. The history link is not
touched. Nothing in this change calls Stripe or AWS.

## Consequences

- A visitor who bookmarked a price is told plainly that nothing is for sale.
- The `/about/` privacy statement now says the one extra measured event is a
  checkout link on a page that sells something, and names the history tables page
  for the three purchase steps.
- `docs/invoice/quote-template.*` is not published on the site and is left as
  written; it describes a closed offer and can be deleted with the dormant stack.
