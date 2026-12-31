# Outreach Records (`DISC-07`)

Every outward-facing send associated with GTFS Scorecard (community posts, agency remediation pilot invitations, upstream open-data portal bug reports, or external pull requests and issues) is prepared and committed in this directory as `YYYY-MM-DD-<slug>.md` before it goes out, per [`docs/standards/DISCOVERY-AND-ADOPTION-STANDARD.md`](../standards/DISCOVERY-AND-ADOPTION-STANDARD.md) section 6 (`DISC-07`).

## Human approval gate

An automated script or coding agent may prepare an outreach draft to one-click-ready, including reproducible SHA-256 baseline evidence from `data/artifacts/<agency>/latest.json`. Automation never clicks send.

Before dispatching any message recorded here, the human maintainer:

1. Verifies the recipient address or channel, every quoted URL, and every SHA-256 or finding claim against the current live feed.
2. Replaces `Approved by: PENDING ...` with `Approved by: <name>, <YYYY-MM-DD>` and updates `## Text as prepared` to `## Text as sent` if any wording changed.
3. Commits that approval record before sending.

## Generating or verifying drafts

From `pipeline/`:

```bash
uv run python scripts/prepare_pilot_outreach.py --agency city-of-wasco
uv run python scripts/prepare_pilot_outreach.py --verify-dir ../docs/outreach
```

## Current records

- [`2026-12-30-pilot-recruitment-mobilitydata-slack.md`](2026-12-30-pilot-recruitment-mobilitydata-slack.md): 90-day small-agency GTFS alert-to-closure remediation pilot invitation for MobilityData Slack (`#gtfs`) and regional technical-assistance liaisons.
- [`2026-12-30-pilot-lead-city-of-wasco.md`](2026-12-30-pilot-lead-city-of-wasco.md): Reproducible baseline receipt and concierge remediation support draft for City of Wasco (`city-of-wasco`, Caltrans DDS archive).
- [`2026-12-30-upstream-portal-tls-waterloo-yamaguchi.md`](2026-12-30-upstream-portal-tls-waterloo-yamaguchi.md): Constructive upstream TLS configuration notices for Region of Waterloo (`webapps.regionofwaterloo.ca`) and Yamaguchi Prefecture (`yamaguchi-opendata.jp`).
