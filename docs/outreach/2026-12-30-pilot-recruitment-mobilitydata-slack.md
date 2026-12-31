# Outreach draft: 90-day small-agency GTFS alert-to-closure pilot recruitment

- **Prepared date:** `2026-12-30`
- **Destination:** MobilityData public Slack (`#gtfs` channel) and state DOT / RTAP transit data technical-assistance mailing contacts
- **Status:** Draft (one-click-ready; awaiting human maintainer sign-off)
- **Approved by:** PENDING human maintainer review (replace with `<name>, YYYY-MM-DD` before sending)

## Text as prepared

Hi `#gtfs`,

We just published an empirical check across 2,174 public GTFS Schedule feeds on GTFS Scorecard (https://gtfsscorecard.org): 77.7% (1,689 feeds) pass MobilityData `gtfs-validator` `8.0.1` with zero `ERROR` notices, yet 23.5% of those zero-error feeds are already expired or within 27 days of expiring, 29.5% have orphan stops or single-stop trips, and 71.3% leave wheelchair accessibility unstated (`0%`) across stops and trips.

To make pre-publish acceptance easier for non-developer transit staff and state liaisons, we shipped a client-side draft comparator at https://gtfsscorecard.org/check/ (also linked on every agency scorecard as `/check/?agency=<slug>`). An agency manager or vendor can drop a candidate zip into the browser before uploading it to their public URL; the zip stays on their device, checks SHA-256 bytes against the live published feed so unchanged exports are caught right away, diffs calendar horizon and wheelchair coverage against the current scorecard, and copies a plain-text acceptance summary.

We are opening a free **90-day alert-to-closure pilot** for 5 to 10 small or rural transit agencies (or state DOT / RTAP liaisons working with them):

1. We generate a dated baseline evidence receipt (feed URL, SHA-256, validator `8.0.1` + rubric `1.3` findings, and plain-language top fixes) for each participating feed.
2. Your team or vendor uses `/check/?agency=<slug>` to verify the updated export locally before publishing.
3. Once the updated zip is live at your canonical URL, our daily run (or an immediate manual recheck) records the after-SHA-256 receipt confirming which rider-facing gaps closed.

There is no account, no cost, and no vendor or agency leaderboard. If you manage a small-agency feed or support agencies through a regional program and want to join the 90-day cohort, reply in thread or reach out via https://github.com/ChelseaKR/gtfs-scorecard/issues.

Full reproducible study and SQL/Python scripts: `docs/research/2026-08-07-valid-spec-broken-for-riders.md` in https://github.com/ChelseaKR/gtfs-scorecard.

## Verification notes before human approval

- Confirm `https://gtfsscorecard.org/check/?agency=unitrans` and the research brief link resolve on `main` after the Pages deploy completes.
- Confirm `#gtfs` channel posting guidelines on MobilityData Slack (single thread, non-promotional civic open-source framing).
