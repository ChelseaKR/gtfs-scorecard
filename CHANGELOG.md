# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog 1.1.0](https://keepachangelog.com/en/1.1.0/); this project
uses [SemVer](https://semver.org/) (see `README.md`'s Versioning section for
the declared public surface).

> **Known gap, found while writing this file (2026-07-05):** the `v1.0.0`
> and `v1` tags point at a commit (`0d8778530c...`, "make the scorer ref
> track the action version for the Marketplace") that is **not an ancestor
> of `main`'s current history** — `git merge-base --is-ancestor v1.0.0 HEAD`
> returns false, and a tree diff between the tag and `HEAD` touches over
> 28,000 files. The branch was evidently rewritten (rebased or
> history-squashed) at some point after the tag was cut, orphaning it. This
> is a real REL-07/REL-08 problem beyond what the 2026-07-05 audit named
> (lightweight/unsigned tags) — the tag doesn't just lack a signature, it no
> longer corresponds to reachable history. Recommended fix, for a human to
> decide and execute (not done here — retagging is a real git operation
> this remediation pass does not perform): cut a new annotated, signed point
> release (e.g. `v1.0.1` or `v1.1.0`) against current `main` as part of
> landing the real release pipeline (remediation P1-10), and treat `v1.0.0`
> as a permanently historical marker rather than trying to move it.
>
> **Resolved 2026-07-11:** done as recommended. `v1.1.0` is an annotated,
> signed tag on current `main`; the floating `v1` tag was moved to it;
> `v1.0.0` stays as a historical marker.

## [Unreleased]

## [1.7.0] - 2027-01-01

Everything merged since v1.6.1 (2026-11-21). It is a minor release because the
declared public surface grows additively while existing Action inputs, CLI
flags, and MCP tool signatures stay backward-compatible:

- **Rubric 1.5 to 1.6, artifact schema 1.20 to 1.21, and MobilityData
  gtfs-validator 8.0.1 to 9.0.1.** Errors hidden by a file the validator could
  not read remain counted as `not_rechecked` until rechecked, and container CVE
  exceptions drop from 12 to 1.
- **Practitioner workflows and empirical evidence.** Browser-local Draft vs.
  Published comparator and copyable acceptance summary on `/check/`, rider
  consequence leads above "Top things to fix" on agency scorecards, a guide to
  the five most common validator findings, and the reproducible 2,174-feed
  empirical corpus study (`docs/research/2026-08-07-valid-spec-broken-for-riders.md`).
- **Operational, standards, and code-quality hardening.** `rt-monitor.yml`
  publishes realtime health history to S3 via AWS OIDC instead of committing to
  `main`; `infra/submit` reads its GitHub token from SSM Parameter Store
  (`SecureString`); `lighthouserc.routes.json` asserts performance budgets with
  true `median` aggregation; portfolio standards `v3.0.1` capability
  (`docs/capabilities.md`), contract (`CONTRACTS.md`), outreach
  (`docs/outreach/`), and `release-sign.yml` (`REL-29` through `REL-31`)
  controls are wired; and all refactorable `C901` complexity debt is retired
  below `max-complexity = 10`.

### Added

- **Query the history sample in the browser.** `/query/` loads the history
  tables' free sample beside the `agencies` table, as `sample_checks` and
  `sample_findings`, with three example queries (each check's grade and expiry,
  checks where something changed, how long each finding lasted). The columns
  are the full tables' columns, so a query written there runs on the full
  build. If the sample does not load, the status line says so and `agencies`
  still works. Date and timestamp columns now print as ISO dates rather than
  epoch numbers.
- **Pre-publish draft-vs-published comparator on `/check/` and rider consequence
  lead.** `/check/` gains an optional agency selector (`?agency=<id>`, linked as
  "Check draft zip" on agency scorecards), Web Crypto SHA-256 duplicate-file
  detection against the live `feed.sha256`, a side-by-side Draft vs. Published
  comparison table, top-fix checks, and a copyable plain-text acceptance
  summary. Agency scorecards lead above "Top things to fix" with concrete
  trip-planner consequences (`_rider_reality_lead` / `riderRealityLead`) when a
  feed has expired or `< 28`-day calendars, routability gaps, unreachable live
  feeds, or `0%` stated wheelchair coverage.
- **A guide to the five most common validator findings**
  (`/fix/common-validator-findings/`, from `docs/common-validator-findings.md`).
  It ranks the five gtfs-validator notices in the most comparable feed records
  as of 2026-12-19, with counts, and gives the usual fix for each, adapted from
  the gtfs-quality-workshop self-study guide (CC BY-SA 4.0). The guides index
  links to it, and so do agency findings for those five codes.
- **Reproducible empirical corpus study and `DISC-07` outreach packets.**
  `pipeline/scripts/corpus_empirical_brief.py` reproduces the "Valid Spec,
  Rider-Facing Gaps" analysis across the committed 2,174-feed snapshot
  (`docs/research/2026-08-07-valid-spec-broken-for-riders.md`), and
  `pipeline/scripts/prepare_pilot_outreach.py` builds and verifies
  human-approval-gated remediation and upstream portal TLS drafts under
  `docs/outreach/`.
- **Portfolio standards `v3.0.1` capability and contract registers.** Added
  `docs/capabilities.md` (`DOC-21`), `CONTRACTS.md` (`DOC-23`), the Discovery
  and Adoption conformance declaration, a 15-minute VoiceOver + Safari protocol
  in `docs/accessibility-testing.md`, and hardened `release-sign.yml`
  (`REL-29`, `REL-30`, `REL-31`) to `workflow_dispatch`-only with trusted-main
  annotated tag verification and checkout-free publication.
- **Realtime health history publishes to S3 instead of committing to `main`.**
  `rt-monitor.yml` now hydrates, unions, and syncs `data/rt-health/*.json` to
  S3 via AWS OIDC (with `pages.yml`, `scorecard.yml`, and `refresh.yml`
  hydrating from S3 and `compare/index.html`'s page-size budget tightened to
  48 KiB).
- **Errors hidden by a file the validator could not read keep counting
  (rubric 1.6).** When a new mistake stops the validator from reading a file,
  every check that reads that file is skipped, and its old errors used to stop
  costing points. Each run now compares with the agency's previous record and
  keeps those errors at the severity and count last reported, marked
  `not_rechecked` with that date, until a check can see them again. Which
  files each check reads comes from the validator 8.0.1 source
  (`scripts/build_validator_dependencies.py`). Fix receipts, the feed diff,
  retests and evidence-packet acceptance treat a carried error as not checked.
  Artifact schema 1.21; typed clients and goldens regenerated.
- **The history tables page offers a free sample.** `/data/history/` links two
  CSV files holding every row of both tables for three feed records whose
  publishers state CC BY 4.0 or CC0 terms, beside the data dictionary, so a
  reader can open the tables before paying. The files are committed under
  `web/data/history/sample/`, and the row counts and date range on the page
  are generated from the files.
- **State NTD pages list the state's reporters by match status.** Each
  `/ntd/states/<state>/` page gains an "NTD reporters in <state>" table: the
  reporters on FTA's roster for the state, by reporter type, split into those
  matched to a tracked feed, found in another catalog, known only through the
  link reported to FTA, matched on name overlap alone, and not placed. The page
  prints counts only. A `reporters.csv` beside it carries one row per reporter
  with the same plain-language status, for a state program checking its own
  list. The rows publish only when they reproduce the committed counts file
  exactly, so a state page and `/ntd/` cannot show different denominators.
- `scorecard_pipeline.rt_coverage_history` and
  `scripts/rt_coverage_history.py` read a feed's sampled trip coverage back
  from its dated artifacts. Read-only, not wired into the site or any score.
  The first use is written up in
  `docs/findings/2026-12-11-sampled-trip-coverage-over-time.md`.
- `docs/feed-vendor-guide.md` lists the shipped surfaces a feed vendor or
  consultancy uses, in one place.

### Changed

- **`scorecard discover` verifies candidate replacement URLs before proposing or
  applying them.** `mobilitydb.probe_replacement_candidate` and
  `mobilitydb.hold_unreachable_replacements` perform a robots-guarded `HEAD`
  check (falling back to a 4-byte ranged `GET` on HTTP 405 or 501 and rejecting
  `text/html` error pages) so dead catalog replacement links are reported under
  "Unreachable catalog candidates" and never overwrite a working tracked feed.
- **Retired all remaining `C901` complexity debt and decomposed `render_site.py`
  and `cli.py`.** Extracted `pages_programs.py`, `pages_docs.py`, and
  `pages_coverage.py` from `render_site.py`, and `cli_catalog.py`,
  `cli_outputs.py`, and `cli_parser.py` from `cli.py`, with PEP 484 re-exports
  preserving existing imports. Refactored `parse_agencies`,
  `propose_agencies_with_dispositions`, `render_digest`, `parse_subscribers`,
  `completeness`, `parse_ridership_csv`, `compute_drift`, `render_site`,
  `_render_brief`, `_render_agency`, `_board_hero`, `_cmd_liveness`, and
  `run_agency` below `max-complexity = 10`, leaving zero refactorable debt in
  `docs/lint-complexity-ratchet.md` (only the permanent GTFS route-type spec
  range-mapping exemption in `modes.py` remains).
- **Moved `infra/submit` GitHub token to SSM Parameter Store (`SecureString`).**
  `infra/submit/main.tf` and `infra/submit/handler.py` now grant
  `ssm:GetParameter` on one configured parameter ARN and cache the decrypted
  token once per cold start instead of storing a raw token in Lambda
  environment variables or Terraform state.
- **Tightened representative-route Lighthouse assertions to true `median`.**
  Following `/compare/`'s reduction under a 48 KiB HTML ceiling,
  `lighthouserc.routes.json` now asserts `categories:performance` (keeping the
  `0.80` floor), `largest-contentful-paint`, `cumulative-layout-shift`, and
  `total-blocking-time` with `aggregationMethod: "median"` ([ADR 0045](docs/decisions/0045-lighthouse-lcp-budget-and-warmup-run.md)).
- **The validator is now MobilityData gtfs-validator 9.0.1 (was 8.0.1).**
  The jar is pinned by its published SHA-256 in `validate.py` and both
  Dockerfiles. A canary over the 100-agency sample (79 scored) moved the median
  score by -0.9 points and six agencies down one band, mostly from two new
  warnings: stops less than 2 meters apart, and a request for `trip_headsign`
  (`docs/validator-canary-8.0.1-vs-9.0.1.md`, METHODOLOGY_CHANGELOG
  2026-12-19). The 19 new notices have plain-language wording in
  `notices.py`, and the `missing_recommended_file` wording now covers
  `shapes.txt`. The check-to-file table behind rubric 1.6 is rebuilt from the
  9.0.1 source. The container CVE exceptions drop from 12 to 1: 9.0.1 ships
  fixed Gson, BeanUtils, Commons Compress, HttpComponents and Guava, and the
  one left (jsoup, CVE-2026-75140) was measured again on the 9.0.1 jar and
  renewed to 2027-03-19.
- **A finding hidden by an unreadable file is no longer called cleared.** The
  validator skips every check that needs a file it could not read, so one new bad
  row can make old errors leave the report. The fix log, the agency page, the
  `diff` and `retest` commands, the feed story, the timing data, and the MCP
  server now report those findings as not checked until a later check can look
  again. Receipts already published in error are dropped when the index is
  rebuilt, if both dated artifacts are still there. Scores are unchanged. The
  evidence is in `docs/findings/2026-12-17-errors-hidden-by-unreadable-files.md`.
- `check_site_seo.py` names its findings in the log when it fails, up to 25,
  so a stopped deploy shows its cause without downloading the report.
- **The free sample is cut from the monthly history build.** The separate
  `history-sample.yml` workflow is removed: its first run failed, because the
  public site serves only a record's committed history and newest two dated
  scorecards, not ninety days. `history-export.yml` now cuts the sample after
  the paid object is written and hands the three sample files to a
  credential-free job that opens the pull request. The sample is the workflow's
  only run artifact, and the two tests that forbade any upload now hold it to
  the sample directory.
- Sales copy names no government buyer. The vendor guide and
  `docs/support.md` describe the same features and offers without naming who
  buys them.
- The history tables' buyer list reads "a vendor, a consultancy, or a
  researcher" in `README.md`, `llms.txt` and the support page, and the history
  page's pointer to free board reports no longer names who asks for them. The
  vendor guide says the report bundle is closed, and `docs/support.md` drops
  its pointer to it.
- The Action examples in `README.md` and `docs/ci-action.md` pin `@v1.6.1`,
  the newest published Action release, and `docs/ci-action.md` says the
  floating `v1` moved to it on 2026-11-21. `README.md` says `gtfs-scorecard`
  1.6.1 is on PyPI and listed in the MCP Registry.
- American English style for reader-facing text. The six example names in
  the stop-name, route-name and mixed-case finding text use double quotes
  instead of single quotes. Timestamps on the status page (the freshness commitment and
  the run summary) and in the agency report read "Nov 19, 2026, 1:23 PM UTC" instead of
  "2026-11-19 13:23 UTC" (one shared `site_shell.utc_stamp` formatter, still
  in UTC).

### Removed

- **Program report bundles, the monthly refresh, and purchase by invoice are
  closed** ([ADR 0086](docs/decisions/0086-close-the-program-report-bundle.md)).
  `/bundle/` and `/invoice/` now say the offer is closed, point at the free board
  report, and carry no price, form, or checkout link. Both are `noindex,follow`
  and out of the sitemap and `llms.txt`. The shared footer, the home page,
  `/support/`, the tool list, `/about/`, `/data/`, the rollup pages, and the app
  no longer send anyone to buy a bundle. `web/bundle/plan.json` says payments are
  off and carries no Payment Link. The scorecard history tables are unchanged.

### Fixed

- **Withdrawn deprecated-mirror grades stay suppressed across freshness
  recomputes, unblocking the monthly dataset release.** `corrections.suppresses_current`
  and `scorecard freshness-sweep` now keep `deprecated_catalog_mirror`
  withdrawals in effect against post-withdrawal freshness recomputes of the same
  bytes (closing the `2026-12-13` re-stamp of Birmingham MAX), `xpress-2355`'s
  `2026-11-09` deprecated-mirror grade (`mdb-2355`) is withdrawn as
  `not_measured` while its successor URL returns 404, and `dataset_release.py`
  names every mismatching `agency_id` when `catalog.json` disagrees with the
  registry.
- Five Virginia records no longer cite `virginia-gtfs.com` for their data
  terms. That domain's current registration dates from October 2025, and it
  carries a copy of the state's page beside freight marketing. Four records now
  quote Virginia DRPT's own clearinghouse, and the fifth says no terms were
  found.

- **Container images clear five fixable HIGH CVEs that failed the Trivy scan
  on 2026-12-12.** All are Amazon Linux 2023 base packages, not code in
  this repository: glibc CVE-2026-136270 (fixed in `2.34-231.amzn2023.0.8`,
  reported across the glibc packages) and libyaml CVE-2026-44842 (fixed in
  `0.2.5-5.amzn2023.0.3`). `AL2023_REPO_GUID` in both Dockerfiles moves from
  `88b759cd...ed1f6d` to the current snapshot on Amazon's mirror list,
  `f0ef0ea1...2739a31`, read on 2026-12-12 for x86_64 and aarch64. Its x86_64
  repodata (revision 1796945671) was read and serves both fixed builds; the old
  snapshot stops at glibc `0.7` and libyaml `0.2`.
- **A program page no longer links a scorecard that is not rendered.** Rollup
  members now follow `index.json` as well as the presence of `latest.json`,
  the same pair the site uses to decide which agencies get a page. Deploys
  stopped on 2026-12-12 when a withdrawn grade left the index while its
  `latest.json` was still in the hydrated tree: `/program/alabama/` and
  `/program/all/` linked a page that did not exist, and the structural SEO
  check refused the build.
- **The monthly dataset release no longer refuses its own `dataset.json`.**
  Every cut since 2026-11-10 stopped at "dataset.json does not equal the
  canonical dataset rebuilt from the index" (the 2026-12-01, 12-02 and 12-03
  runs). The cause was the publish boundary change of 2026-11-10 (#575): it
  removes `feed_sha256` and `service_horizon_status` from every history point
  in the published `index.json`, but `dataset.json` is built before that pass
  and carries both, and the release validator rebuilt the dataset from the
  slimmed index. All 2,493 rows differed in `feed_sha256` and four in
  `comparison_eligible`. The validator now restores those two fields on each
  record's current point from the full `latest.json` it already requires, and
  the existing check still requires every field of that point to agree with the
  same artifact. A feed hash that disagrees with `latest.json` is still refused.
  Open at the time of writing: the live catalog row for
  `birmingham-jefferson-county-transit-authority-max-2263` still names the
  feed URL the registry replaced on 2026-10-19, because its newest artifact is
  from 2026-11-09, so a cut refuses on "catalog.json feed URL disagrees with
  the registry" until that record is scored again.
- **Birmingham MAX's grade is withdrawn as not measured**
  (`corrections.yaml`). Its F 46.4 of 2026-11-09 was scored from the hosted
  copy of deprecated Mobility Database record mdb-2263, not MAX's own feed,
  and the feed at the registry's current URL has no stops and no trips, so a
  targeted run on 2026-12-10 could not score it. The next daily reindex removes
  the record's current scorecard, which also takes it out of the catalog and
  ends the dataset release's feed URL refusal. The dated artifacts stay.
- Two tests no longer depend on the date they run. The Google Maps coverage line
  tests used a service end date of 2027-01-01 against the real clock, so they
  failed from 2026-12-05, when fewer than 28 days of service remained. They now
  pass a fixed instant.
- **Container images clear fifteen fixable HIGH CVEs that failed the Trivy
  scan on 2026-12-08.** All are Amazon Linux 2023 base packages: glibc
  CVE-2026-84243 (fixed in `2.34-231.amzn2023.0.7`, reported across `glibc`,
  `glibc-common`, `glibc-langpack-en` and `glibc-minimal-langpack`), gpgme
  CVE-2026-129975 (`1.23.2-183.amzn2023`), krb5 CVE-2026-107364,
  CVE-2026-112319 through CVE-2026-112323, CVE-2026-119079, CVE-2026-71199
  and CVE-2026-71200 (`1.21.3-8.amzn2023.0.3`), and sqlite CVE-2026-119586
  (`3.40.0-1.amzn2023.0.10`). `AL2023_REPO_GUID` in both Dockerfiles moves from
  `707b7dfd...eefb6523` to the current snapshot on Amazon's mirror list,
  `88b759cd...ed1f6d`, whose repodata was read and serves every one of those
  fixed builds. No `.trivyignore.yaml` change: these are real, fixable CVEs.
- The TypeScript client's dev-only `minimatch` override moves from 11.0.1 to
  11.0.10, clearing GHSA-cf2h-pxjq-68xw (high, fixed in 11.0.7) and
  GHSA-c859-jr93-m5j4 (medium, fixed in 11.0.8) that failed the security job,
  and the later GHSA-3924-r96c-gp9w (low, 11.0.6 through 11.0.9). The lockfile
  also moves `@isaacs/nonrecursive-glob-match` to 1.1.0, which 11.0.10 needs.

## [1.6.1] - 2026-11-21

### Changed

- **1.6.1 re-releases 1.6.0's code, with no code changes.** The v1.6.0
  GitHub release was published before `release-sign.yml` could attach its
  signed manifest, SBOM and VEX. This repository's releases are immutable, so
  the upload was refused (HTTP 422) and the v1.6.0 release carries none of
  them. Its PyPI run was cancelled before the upload, so `gtfs-scorecard`
  1.6.0 is not on PyPI. 1.6.1 is the same code under a new tag, released with
  those assets and uploaded to PyPI; pin `v1.6.1`. The version declarations
  say 1.6.1, `docs/ci-action.md` says what `v1.6.1` is, and
  `docs/release-checklist.md` now says to create the GitHub release as a
  draft and publish it only after `release-sign.yml` has attached its assets.
  The 1.6.0 section below lists every change since 1.5.1.

## [1.6.0] - 2026-11-21

**Not published to PyPI, and its GitHub release has no signed manifest, SBOM
or VEX; use 1.6.1, which carries the same code.**

Everything merged since v1.5.1 (2026-10-09). It is a minor release, not a
patch, because the declared public surface (README "Versioning": the JSON
schema, the Action's inputs and the CLI) grew. The entries below keep their
wording; in short:

- **Breaking for `scorecard canary` only:** `--candidate-sha256` is now
  required, so a call without it fails. `validator-canary.yml` has the
  matching required input (ADR 0079). No other command loses or changes an
  argument.
- **Artifact schema 1.19 to 1.20 and rubric 1.4 to 1.5.** A grade whose
  freshness was not measured is marked partial (`overall.grade_qualifier`);
  the change is additive. Padded CSV headers no longer hide columns, so some
  grades change. Nothing is graded from a Mobility Database mirror copy any
  more (ADR 0075).
- **The Action.** A feed it refuses no longer reports an earlier step's grade,
  score, days-to-expiry or job summary (#601). Its feed download sends
  `gtfs-scorecard/<version> (+https://gtfsscorecard.org)` as the User-Agent
  and reads robots.txt first, so a feed whose host disallows it, or answers
  `/robots.txt` with an error, a redirect or an HTML page, is not fetched
  (ADR 0070). The validator jar is checked against a pinned SHA-256 before it
  runs. Its inputs and outputs are unchanged.
- **New CLI subcommands:** `scorecard rescore-history` (earlier-rubric records
  rescored offline, published as their own series) and `scorecard
  backfill-index-history` (restores index rows from the stored records).
  `scorecard bundle-email --send` exits 1 when SES refuses the email.
- **Security:** published feed URLs no longer carry credentials, input
  hardening at four boundaries (ADR 0079), and container CVE fixes.
- **The site:** free alerts on agency pages, agency search as you type, a
  WCAG 2.2 A and AA conformance report and its fixes, a site 404 page, NTD
  Report Year 2026 state pages, invoice and purchase-order buying, and search
  and performance work.

### Changed

- **Alerts and About pages: breadcrumbs, agency first, who it is for.** Both
  pages trade their back links for a breadcrumb (the alerts page's pointed at
  `/app/`). The alerts form asks which agency before the email address, and a
  reader arriving with `?agency=` is told the agency came from the scorecard
  they were on. About opens with "Who it is for" and "How the grade works",
  which link the methodology and run status rather than repeat them. The
  `#privacy` and `#privacy-opt-out` anchors are unchanged.
- **A shorter home page.** It now reads "GTFS feed quality, graded daily."
  and offers the agency search, "Browse by place" (the state and country
  pages with the most scorecards, written by the site render), three doors
  for agency staff, people who support several agencies, and data users, the
  example scorecard with its fix trace, and "What the score does not
  establish". The check-to-recheck workflow, "Where it fits" and the
  remediation pilot moved to /how-to-read/, text unchanged, with the same
  anchors (`#workflow-run-h`, `#ecosystem`, `#pilot`). The page title and
  description are unchanged.
- **Clearance logs lead with the scorecard.** The first line of each
  `/agency/<id>/fixes/` page now reads "Feed URL and current grade: <agency>
  scorecard" and links the scorecard, in place of "Back to the full
  scorecard". The log outranks the scorecard for a few "<agency> gtfs"
  searches whose readers want the feed URL and the grade.
- **Program pages put the member list first.** Each state, country and
  group page now lists its feed scorecards right after the summary, under a
  free "Watch these feeds" card that links the alerts form. Shared fixes,
  expired feeds, realtime, shapes and the state-report match follow. A state
  or country page's breadcrumb reads Home, Agencies, then the place. The
  program panel (ADR 0064) is unchanged and stays last.
- **The agency directory lists current feeds first.** Every directory page
  opens with the agency search from the home page and "Browse by place", which
  links the existing state and country pages. Current feeds follow, A to Z,
  and the expired feeds come after them in their own section, reached by one
  "Jump to expired feeds" link. The 32 page URLs and the page count are
  unchanged; which feed lands on which page changes. The search loads its
  script only when the field gets focus.
- **The primary nav is six tasks, and every page shares one footer.** The bar
  reads Find an agency, Feed alerts, Fix a feed, For programs, Data and About,
  each an existing page. Coverage, Feed features and How it works move to the
  footer and to the Data and About sections, and each page inside a section
  still lights its hub. The footer is regrouped the same way (Find an agency,
  Act on a feed, For programs, Data, About), and the home page now carries it
  too, styled inline so its first paint loads no stylesheet. No URL changed.
- **Agency pages open with an answer block.** The grade card says, under the
  grade, that the grade is not a count of validator errors, with a link to how
  the grade works. It now sits beside a "Feed file" card with the feed URL, a
  Copy URL button and the Mobility Database version history; a failed address
  says "Failed at last check" there and links the newest saved copy. "Watch
  this feed" is the one primary button, and the other actions are text links.
  The breadcrumb gains the state or country page and loses the duplicate
  backlink. The liveness, confidence and disclaimer notes move, unchanged,
  into "How we measured this" after the evidence, and "About this feed"
  follows the fixes and opens with one line for riders looking for times.
  Presses of Watch this feed and Copy URL are counted without cookies, and the
  privacy statement says so. ADR 0085.
- **Search titles and descriptions for three agency pages.** PID Prague and GO
  Transit get "<agency> GTFS feed: source URL and quality report" titles and
  descriptions that name the feed the way people search for it. Greensboro
  Transit Authority keeps its title and gets a description that no longer cuts
  its name short. The grade, score and date in each stay generated from the
  page's own artifact. A `_SEARCH_INTENT_COPY` entry with an empty identity
  now replaces the description only. PID Prague and GO Transit leave the
  ADR 0078 source-feed title test, as every hand-written entry does.
- **A confirmed alert signup can be counted.** Pressing "Confirm my alerts"
  for the first time now ends on the site's alerts page
  (`/subscribe.html#confirmed`), which shows the same "You are subscribed"
  note, instead of the alerts API's plain page. GA4 receives two events by
  name only, `alert_signup_requested` when the form is accepted and
  `alert_signup_confirmed` on that return, with no address and no link token.
  Neither measurement tool loads in a browser that reports
  `navigator.webdriver`. Needs `infra/alerts` re-applied. ADR 0083.
- **Agency pages offer the free alert under the grade.** One line, "Watch
  this feed for free", opens the alerts form with the agency chosen. A page
  whose feed address failed at the last check (HTTP 4xx) now opens with one
  sentence that says so, links the Mobility Database's newest saved copy when
  the grade came from one, and points to the correction form for the new
  address. ADR 0084 (proposed).
- **The home page search opens the agency's page.** Typing in "Find a
  published feed" now suggests agencies as you type. Choosing one, or pressing
  Enter on a name only one agency has, goes straight to `/agency/<id>/`
  instead of loading it into the example card. A broader search, or a name two
  feeds share, still opens the results list in the app, and without
  JavaScript the form still submits there. Suggestions come from a new small
  index (`/data/agency-index.json`, about 250 KB for the full corpus before
  compression) that loads on first keystroke, not with the page. Matching
  ignores case, accents and punctuation and knows the abbreviations agencies
  carry in parentheses, so "BART" finds Bay Area Rapid Transit first. ADR 0082.
- **The alerts form's agency field is a find-as-you-type box.** It replaces a
  `<select>` that downloaded and unpacked the full history index (84 MB in
  production) just to list names, and that defaulted to "All agencies", so a
  form sent before the list loaded followed every feed. Nothing is chosen
  until you pick an agency or "All agencies"; an untouched field is now an
  error that names the fix. Both pickers share one WAI-ARIA 1.2 combobox
  (`web/src/agency-combobox.js`) and announce how many agencies match.
- **"Watch this feed" on an agency page opens the alerts form with that agency
  already chosen** (`/subscribe.html?agency=<id>`), instead of a blank form.
- **The alerts form sends one request at a time.** While a request is out the
  button stays disabled and shows a spinner, and the form is marked busy.
  Pressing the button again after a request was accepted repeats the answer
  instead of asking for a second confirmation email, which the API refuses
  for 15 minutes. The form no longer clears itself after a success, so the
  address it was sent to stays visible.
- **The alerts form catches an address like `you@agency` itself.** The API
  needs a dot and an ending after the @, which the browser does not check, so
  such an address waited out the API round trip (up to 7 seconds on a cold
  start) to come back as a terse server error. It now gets the form's own
  "Enter a complete email address" message at once.
- **Mail scanners can no longer use up alert links.** Agency and .gov mail
  often runs a link scanner that opens every link before the person does.
  Opening a confirm or unsubscribe link now shows a page with one button
  ("Confirm my alerts", "Unsubscribe"), and only pressing it changes anything.
  Before, a scanner confirmed the address on its own, so the person then saw
  "Link not valid" although they were subscribed, and a scanner opening a
  digest could unsubscribe its reader. A confirm link opened again after it
  was used now says "You are subscribed". Each digest also carries the
  RFC 8058 one-click unsubscribe headers (`List-Unsubscribe`,
  `List-Unsubscribe-Post`), so mail providers can offer their own unsubscribe
  button. Needs `infra/alerts` applied before the next digest (ADR 0004
  amendment of 2026-11-20).
- **The alerts form shows its own sentences when the API refuses a request**,
  and marks and focuses the field the refusal is about, instead of printing
  the API's text ("invalid agency id: 'x'"). A second request for the same
  address within 15 minutes now says a confirmation was just sent and to check
  the spam folder.
- **Without JavaScript the alerts form no longer puts the address in the page
  address.** It used to reload as `subscribe.html?email=...`, which sent
  nothing and left the address in browser history and server logs. It now
  posts, and a note above the button says the form needs JavaScript.
- **The alerts API has 512 MB instead of 128 MB**, which shortens the 6 to 7
  second wait on the first request after a quiet spell (`infra/alerts`,
  takes effect on the next apply).

- **Half the agency pages name the source feed URL in search results, as a
  test.** The queries that reach agency pages are "<agency> gtfs", the feed's
  own URL and "official", and each page already shows its source feed link.
  On half the pages, chosen by a hash of the agency id, the title ends
  "GTFS feed: source URL, grade and fixes" (or a shorter form that fits) and
  the description ends "Source feed URL, validator findings, service dates
  and fixes." A page gets it only when it links a source feed and shows a
  grade. The other half is unchanged, so the two can be compared in Search
  Console 28 and 56 days after this deploys. A title still never carries the
  grade itself (ADR 0078).
- **Three page titles name what their searchers type.** `/program/all/` is
  titled "GTFS feed list: quality grades for N transit feeds", with N and the
  count needing attention taken from the rollup the page shows.
  `/gtfs-validator/` is titled "GTFS validator: check a feed and read the
  results", and `/about/`, `/how-to-read/`, `/check/` and `/focus/` each link
  it once as the "GTFS validator guide". NTD state pages are titled
  "<state> transit GTFS for NTD: shapes.txt and agency_id", or
  "...: shapes.txt check" for a long state name. State and country rollup
  titles and the home title are unchanged (ADR 0081).
- **The sitemap lists a clearance log only once it has earned a search
  impression.** 812 of the 1,171 clearance logs in the sitemap had no
  impression in the 90 days to 2026-11-15. A log is now listed when it is
  indexable and on `data/clearance-logs-in-sitemap.json`, which
  `pipeline/scripts/clearance_log_sitemap_list.py` writes from a Search
  Console export. Every other log stays indexable and linked; nothing is
  noindexed. The structural SEO check gains `sitemap_optional_path_patterns`
  so the deploy accepts an indexable page that is left out, and accepts an
  empty `canonical_aliases` map (ADR 0080).
- **The two WMATA scorecards say which feed they are.** They are WMATA's bus
  feed and its rail feed, and both titles read "Washington Metropolitan
  Area… [MDB 184x]". They now read "[Bus]" and "[Rail]". No score changes.
- **`/app/` names itself as its canonical address.** It declared `/agencies/`,
  which Google ignored. It is now in the sitemap, and readers without
  JavaScript get a heading above the link to the static directory.
- **The corpus average chart on the coverage overview has axes.** The chart
  under "Covered-corpus average score" on `/pulse/` was a bare line stretched
  to its own minimum and maximum, so a move of 0.8 points filled the whole
  plot and no number could be read from it. It now draws a whole-number score
  axis at least four points tall, a date axis with points placed by calendar
  date (a gap between checks shows as a gap), and the first and last values.
  The numbers on the chart are text, so they keep their size on a phone. The
  image label, the hover readout for each date and the by-date table are
  unchanged, and no score or grade changes.
- **`scorecard canary` takes the candidate jar's digest.** `--candidate-sha256`
  is required, and `validator-canary.yml` has a matching required input. The
  candidate's jar runs only if its SHA-256 matches (ADR 0079). The steps for
  moving the validator pin are in `docs/rubric.md` under "Governed upgrades".
- **The registry loader refuses a name or URL that is not one line.** A name
  holding a control character, a line or paragraph separator, `<` or `>`, and a
  URL holding a control character or a space, now fail `parse_agencies` with
  the field named. No current entry is affected. A Mobility Database catalog
  cell is read as one line, so a name that spans two CSV lines now carries a
  space where the line break was.
- **The self-serve form states its limits.** It accepts 3 submissions per
  client and 20 in total per UTC day, a request body up to 8 KB, and feed URLs
  on a public host name over `http` or `https`. Past a limit, or when the
  limits cannot be checked, the reply says so and links the manual
  walkthrough. Submitted values appear in the pull request body as code spans,
  and the commit message names the derived id. The two limits are Terraform
  variables on `infra/submit`, which needs a rebuild and apply to take effect
  (`docs/deploy.md`, section 3).
- **The compare table now shows when each scorecard was checked.**
  `pages_tools.COMPARE_SHOWS_CHECK_DATES` is on: a "Last checked" row sits
  beside "Days of service left", and when the two dates differ a sentence under
  the table says each day count runs from its own check.
- 49 records scored from a Mobility Database mirror copy now track the feed their
  agency publishes today, each checked by reading the file, and 5 retire into the
  record already publishing that feed. A move between a mirror copy and the
  agency's URL is no longer a comparable transition, so it claims no improvement
  and clears no finding. The page now names the day a mirror copy was downloaded.
  Discovery no longer moves a record onto a frozen archive file (ADR 0076).
- 4 more of those records and 9 Licence Ouverte records in France track a current
  file, `advance-transit-at` retires into `advance-transit`, and `NOTICE` and
  `/fetcher/` credit Transitland Atlas.

### Fixed

- **The Action no longer reports an earlier step's grade for a feed it could
  not score.** Since `v1.5.0` the scorer refuses an archive with no stops and
  no trips, and on a fresh runner the step then leaves `grade`, `score` and
  `days-to-expiry` blank with `passed=false`, which is what
  ChelseaKR/gtfs-scorecard-action-smoke#11 asks for (that pull request ran
  against `v1.4.0`, which predates the refusal). The outputs and the job
  summary are read from the result file, though, and the step removed a file
  left at that path by an earlier step only when `evidence-packet` was set.
  With `json` unset every step in a job writes to the same temporary path, so
  a job that checked two feeds and got a refusal on the second published the
  first feed's grade, score and days-to-expiry for it, wrote the first feed's
  summary, and annotated it as "GTFS gate did not pass: grade F, score 33.7"
  instead of "could not be scored". Replayed against the `v1.5.1` code with
  `unitrans_trimmed.zip` then the smoke repository's README-only zip. The
  step now removes that file before every run. A threshold failure still
  publishes its own result, and the runs that write no stale file are
  unchanged, byte for byte, against the recorded transcripts.

- **The home page is back under its Largest Contentful Paint budget.** The
  agency picker script (`web/src/agency-combobox.js`) was a deferred script in
  the head of the home page, so it was fetched before the first paint and the
  simulated LCP in `lighthouserc.json` came in at about 2,885 ms against
  2,750 ms; the Deploy site workflow has failed on it since the picker
  shipped. `landing-scorecard.js` now loads the picker once the page has
  loaded and painted, or at once when the search form gets focus. The search
  box reads and works the same: it is a combobox as soon as the page has
  loaded, and text typed while the script is on its way still gets
  suggestions.
  A browser test checks that the script is fetched after the first paint.

- **A WCAG 2.2 A and AA conformance report, and three fixes it found.**
  `docs/vpat.md` is now an Accessibility Conformance Report on the VPAT 2.5
  Rev WCAG edition, written from an axe, keyboard, 320 px reflow, text-spacing
  and contrast pass over one page per template in light and dark. It reports
  2.1.1 Keyboard and 2.5.7 Dragging Movements as Partially Supports for the
  `/routes/` map, and marks every row a screen reader still has to confirm.
  The fixes: the alert confirm and unsubscribe pages and the bundle download
  page now declare their language, a phone viewport and a `main` landmark;
  `/bundle/setup/` reads each hint with its field and, when a required field
  is empty or the list is too long, marks that field invalid and moves focus
  to it; and the accessibility page calls the report a "WCAG-edition VPAT
  report" instead of a "508-edition VPAT".
- **`scorecard bundle-email --send` exits 1 when SES refuses the email.** It
  printed a sent line and exited 0 whatever SES did. It now says how many
  delivery emails were not sent and exits 1, as the workflow's send step
  already fails. On success it prints the count, not the recipient.
- **A missing address now gets the site's own page.** GitHub Pages was serving
  its stock "404 File not found" page, with no site navigation and no page
  language. `render_site` now writes `404.html` on the shared shell: "Page not
  found.", one sentence, and links to the agency directory, the search and the
  home page. It is `noindex` and not in the sitemap. The landing page's skip
  link now reads "Skip to main content", as it does on every other page.
- **The open menu no longer closes when a script moves focus.** Since the
  sweep fixes, the menu closed whenever focus left the header. On `/app/` the
  app moves focus to the main region when its data arrives, so a menu opened
  before then snapped shut. It now closes only when the reader tabs out.
- **Keyboard, zoom and contrast fixes from an accessibility sweep of the live
  site (2026-11-17).** None changes a score, a grade, a URL or a sentence on a
  page.
  - The sticky header no longer hides what a keyboard reader is on: the skip
    link is drawn above it, and a control reached with Shift+Tab or an in-page
    link stops below it.
  - On a narrow screen the open menu closes when focus moves past it.
  - The landing page's focus ring shows on the pine "Where the scorecard fits"
    band and on the light pilot band.
  - The status dot on a scorecard blinks twice and then holds steady.
  - On the three forms, hints and error messages are read with the fields they
    are about.
  - Placeholder text and the edges of text fields clear their contrast bars in
    the light and dark themes. `check_contrast.py` now also holds field edges
    to 3:1.
  - At 320px a long address no longer widens the page, and the scorecard's
    finding picker shows its links in full.
  - The by-date table on `/pulse/` has a name and scoped headers, and two
    tables that scroll sideways on a narrow screen can be reached from the
    keyboard.
  - On `/es/`, the English link text and the theme control are marked as
    English.
- **The compare table reads a feed's service window the way its scorecard does.**
  "Days of service left" printed the raw countdown, so a feed published to an
  end date more than ten years out showed a five-digit day count where its
  scorecard says "Review service end date", and a feed with 0 days left showed
  "0 days" where the scorecard says it has expired. Both now match the status
  chip, and one day reads "1 day". The overall grade cell also carries the
  partial-grade qualifier, as every other surface does. 39 feeds in the
  committed snapshot have an unusually distant end date.
- **A compare link that fails to load names the agency.** A 200 response that
  was not JSON, or JSON that was not a scorecard, put a JSON parser error into
  "We couldn't load a scorecard for ..." in place of the agency id.
- **The scorecard hero shows a letter-grade move in both directions.** The
  trend line under the score showed "B → C"-style moves only when the score
  rose, and printed "B → B" when it rose within one grade. It now shows the
  move whenever the letter changed, up or down, matching `/changes/` and the
  board report. In the committed snapshot that is 11 feeds whose fall to a
  lower grade was not shown and 30 whose rise showed an unchanged letter.
- **The support page and `docs/support.md` no longer quote the September 2026 S3
  charge ($28.35) as the running cost.** The runs that caused most of it changed
  between 2026-10-23 and 2026-11-05. Both pages now give the rate AWS Cost
  Explorer showed for November 1 to 5, 2026 (about $9 to $10.50 a month), say it
  is a five-day rate and not a month's bill, and give October 2026, the last full
  month ($43.66, $29.88 of it data transfer out). They still state no total.
  `pipeline/tests/test_support_cost_claim.py` pins the new wording and fails if
  the September figure returns.
- robots.txt is now read before every redirect hop of a feed request, and the daily
  liveness check reads it at all. A record refused this way says "not fetched" beside
  its last measured grade. 86 records stop refreshing: 70 disallowed and 16 with
  robots.txt refused or unreadable. One Azure host joins the robots.txt allowlist for
  its 400 answer (ADR 0077).

### Added

- **A "Last checked" row for the compare table, off by default.**
  `pages_tools.COMPARE_SHOWS_CHECK_DATES` adds each scorecard's check date
  beside "Days of service left", and one sentence under the table when the two
  dates differ, since each day count runs from its own check. While the flag is
  off the page carries none of this copy.
- **New and changed pages are announced to IndexNow after each deploy**
  ([ADR 0073](docs/decisions/0073-indexnow-after-deploy.md)). The Deploy site
  workflow compares the new sitemap with the live one and sends only the URLs
  that are new or whose `lastmod` moved, after the production smoke check
  passes. A deploy with no content change sends nothing. The IndexNow key file
  at the site root is public by design.
- **Sitemap `lastmod` for clearance logs, directory pages and NTD pages.** The
  1,183 sitemap URLs that carried none now get one derived from the data the page
  shows: a clearance log takes its newest `cleared` date, an `/agencies/` page the
  newest "checked" date on a card it lists, and `/ntd/`, `/ntd/shapes/` and each
  state page the newest scoring run behind them. Never the build date; a page with
  no usable date still has none, and hand-authored pages are unchanged. The
  structural SEO check now fails a `lastmod` in the future, one missing from those
  classes, or one a clearance log or directory page does not itself print
  (`sitemap.future_lastmod`, `sitemap.missing_lastmod`, `sitemap.lastmod_not_on_page`).
  No URL is added, removed or noindexed. Resubmit the sitemap in Search Console.
- **Inbound links to the clearance logs and the NTD state pages.** Each
  `/agencies/` card whose agency has an indexable clearance log (three or more
  verified clearances, the same test the sitemap uses) now links to
  `/agency/<id>/fixes/`, and a state's `/program/<state>/` page links to that
  state's `/ntd/states/<state>/` page when one exists. Until now a clearance log
  had one inbound link, from its agency page, and Search Console reported 7 of 18
  sampled logs as discovered but never crawled. No page is added, removed or
  noindexed and the sitemap is unchanged.
- **NTD Report Year 2026 state pages and a rewrite of the fix guides.** Each
  state with at least five tracked feeds measured for shapes.txt gets
  `/ntd/states/<state>/`: every tracked feed in the state with its shapes.txt
  and agency_id checks, worst first. A feed the check did not run for is listed
  as not checked and left out of every count; a state below the threshold has no
  page. The 41 `/fix/<code>/` guides now open with a search-phrase heading and a
  one-line "short answer" under the code. The NTD pages also stop saying two
  things the sources do not support: that FTA estimated "just over a third" when
  it finalized the rule (the estimate, "over one-third of all reporters", is in
  the October 2024 proposal and the final notice does not repeat it), and that
  an agency can request a one-year waiver today (FTA proposed that in 2022; the
  2023 final notice does not mention it). Review the Search Console data for
  these pages on 2027-06-30.
- **Retired feeds follow the catalog to their successor.** `scorecard
  supersessions` now proposes a repoint when a tracked record's catalog record
  is retired into one current record nobody tracks: the record keeps its page
  and history, and its feed URL and catalog id move to the successor. Each
  proposal is held, with the reason, when the successor is ambiguous, keyed,
  looks like a different agency, is pinned by a curator note, or sits on a host
  whose robots.txt the project's policy refuses (ADR 0070: an explicit
  Disallow, an error, a redirect or an HTML page at `/robots.txt`; the
  successor URL is checked with the same `robots_policy` the daily fetch
  uses). A retired alias of the same record does not
  block the move, which fixes Stanislaus Regional Transit being graded on a
  feed that expired in 2020 while its alias held the current one. Applied once
  by hand for Kansas City, Chattanooga, Richmond, Virginia Breeze, Monroe
  County, Birmingham, Stanislaus and Thousand Oaks. ADR 0069.
- **23 more US feed records**, all public operators no record tracked: 16
  Pennsylvania NTD reporters from the Transitland Atlas, plus Manchester,
  Charlottesville, Danville's fixed-route feed, two Golden Crescent feeds,
  Jefferson County NY and Jackson County IL. Each host's robots.txt was read
  before the record was added, and each feed was valid and current when
  fetched. ADR 0069.
- **Feed requests identify the project and follow robots.txt.** Every
  schedule, realtime, liveness and publisher request sends
  `gtfs-scorecard/<version> (+https://gtfsscorecard.org)` instead of a
  browser's User-Agent, and reads the host's robots.txt first. A disallowed
  feed is "not fetched: robots disallows", shown with its last measured grade
  and never as a zero; an error, redirect or HTML page at robots.txt is
  off-limits too, except a 403 on the listed object-store and API hosts where
  403 means "no such file". `/status/` names and counts these apart from
  outages. About 450 of 2,495 active records stop refreshing as a result,
  242 of them on `www.data.gouv.fr`. ADR 0070.
- **The catalog is read through the Mobility Database API.**
  `files.mobilitydatabase.org`, whose robots.txt disallows everything, is no
  longer read: no mirror fallback, and a catalog URL on it is refused. The
  weekly discover job reads the API with `MOBILITY_FEED_API_TOKEN` and pauses,
  saying so, until the token is set. ADR 0070.
- **A guard for the Pages deploy role's read list.** The role's S3 policy
  names readable keys one by one, and PR #522 added `rescored-history.json` to
  the deploy's sync without adding it, so every deploy from 2026-10-13 failed
  with AccessDenied and the live data went stale. The policy now lists the key,
  and a test reads `pages.yml` and the Terraform policy and fails when a key
  the deploy syncs or copies, or a prefix it lists, is not covered, matching
  patterns the way IAM does.
- **Buy by invoice or purchase order.** `/invoice/` lets a public agency or
  program that cannot use a card link ask for a quote by email, accept it with a
  purchase order, and receive an invoice. The form composes a `mailto:` link in the
  browser and sends nothing. A blank quote, with line items and prices generated
  from `web/bundle/plan.json` by `make sync-invoice-docs`, is in
  `docs/invoice/`. The Stripe links and `paymentsAvailable` are unchanged.

- **Earlier records rescored under the current rubric, shown as their own
  series.** `scorecard rescore-history` rescores rubric 1.1 to 1.3 records from
  what each record stored, without downloading any feed again, and writes
  `rescored-history.json` beside `index.json`. `api/v1/trend.json` gains an
  additive `rescored` block (method, coverage by reason, the native
  reproduction control, and the series). The coverage page shows it apart from
  the native series unless rescoring reproduces every native record exactly.
  ADR 0068.

- The history tables can be listed on AWS Data Exchange as a second storefront
  (ADR 0065, `docs/data-marketplace.md`). Built and off: an owned data set and a
  least-privilege publishing role behind `marketplace_enabled` in
  `infra/artifacts`, and a `marketplace` job in `history-export.yml` that
  publishes each monthly build as a new revision once `ADX_DATA_SET_ID` is set.
  The listing's CSV data dictionary is generated from the export's column list.

- **A visible "Source feed" line on each agency scorecard.** Under the hero,
  the feed URL on file links the publisher's own download, and a second link
  opens that feed's version history on the Mobility Database when the record
  carries an id the site has verified the shape of. The scorecard links and
  never hosts a copy. A local zip, a credentialed fetch, a URL with user-info
  or a credential-like query parameter (redacted or not, ADR 0066), a
  publisher in `history-export-exclusions.yaml`, or a license block that
  forbids redistribution renders no line, and the JSON-LD `isBasedOn` follows
  the same rule.

### Changed

- **Rubric 1.5: a grade whose freshness was not measured is marked partial.**
  When the feed URL on file failed and a Mobility Database mirror copy was
  scored instead, freshness is held out of the grade (see Fixed).
  The letter is kept, but it is now marked "partial: freshness not measured"
  everywhere it appears: the agency page, board one-pager, call brief, paid
  board report and bundle, both badges, search snippets, directory and program
  lists, the map table, citations, the MCP tools, and the API, dataset, CSV,
  parquet, and history exports (`overall.grade_qualifier` and a
  `grade_qualifier` column, `null` or empty for a full grade). Unmeasured
  freshness is never shown as 0 or as fresh. `RUBRIC_VERSION` is `1.5`, the
  artifact schema is `1.20`, flat exports are `1.7` (`1.8` with
  `license_notice`), and history tables are `1.2`. The bump rebuilds every
  unchanged feed's artifact once, and the national trend restarts at 1.5 for
  any record that cannot be rescored.

- **No more mirror copies, and one honest User-Agent on every request
  (ADR 0075).** When a feed's own URL fails, the feed is now "couldn't
  download" and nothing is graded from a Mobility Database hosted copy. The
  64 published grades still scored from such a copy keep their correctness
  and completeness, but their freshness is held out of the grade as not
  measured, never 0 and never current. Earlier changes (#560 and #566) hold
  53 of them, copies whose service has ended; this change holds 9 more, which
  changes 9 scores and 1 letter grade (San Clemente Trolley, C to D). These
  are the 2026-11-13 figures; the ADR also keeps the 2026-11-05 measurement
  (133 grades), taken before #567 and #569 moved most of those records back
  to the agency's own URL.
  Every HTTP client now sends `gtfs-scorecard/<version>
  (+https://gtfsscorecard.org/fetcher/)`: `net` fills it in and refuses a
  browser-like or anonymous one, and the test suite fails any request written
  with a browser string. The weekly catalog check reads the
  storage.googleapis.com export instead of the Mobility Database API, whose
  robots.txt redirects to a sign-in page, and every catalog and equity
  overlay read now checks robots.txt first. The OTP QA feed download goes
  through the pipeline's client instead of plain `curl`.
- **The Daily collect job lists the artifact archive once instead of five or
  six times.** Each recursive copy under `data/artifacts/` lists all of its
  roughly 332,000 keys (0.11 GB of S3 egress), whatever the filters. The
  hydrate step made one copy for `latest.json`, one per authoritative date (four
  on 2026-10-31) and one sync for rollup state. It now makes one copy for all of
  them, syncs `rollups/` from its own prefix and looks up `coverage-baseline.json`
  by its exact key. The files downloaded are the same.
- **The intraday refresh no longer runs on a schedule** (2026-10-31, ADR
  0010). `refresh.yml` keeps `workflow_dispatch` and has no cron, so the Daily
  scorecard is the one scheduled data run and deploy a day. On 2026-10-31 the
  refresh and its deploy read about 1.2 GB from S3 and rewrote almost every
  `latest.json` twelve hours before the Daily did; the cost audit puts the
  saving at about $4.50/month. The refresh's two unique jobs move into the
  Daily: a new `liveness` job checks every feed URL beside the score shards and
  publishes `data/liveness.json`, and collect runs the freshness sweep for
  feeds the day's scoring missed. `/status/` and `api/v1/status.json` now name
  the Daily's cron for both liveness tiers ("one direct liveness check each
  day"). Watchdog's deployed-data staleness bound moves from 28h to 30h and its
  duration check no longer reads the refresh. The fetcher page, `docs/deploy.md`
  and the history-table docs say the same.
- **The intraday refresh runs once a day instead of every three hours**
  (2026-10-30, ADR 0010). `refresh.yml` now fires at `23 1 * * *`, twelve
  hours from the Daily scorecard, and redeploys the site on every run. Almost
  all of the project's S3 egress was its own workflows reading the bucket, and
  eight refresh cycles a day pushed the month past S3's free 100 GB; one cycle
  a day keeps it under, which saves about $16/month. `REFRESH_STEP_HOURS` and
  the standard-tier period are now 24, so every feed gets one direct liveness
  check a day, and `/status/` publishes that. `UNREACHABLE_STREAK_CHECKS` goes
  from 30 to 7 so "unreachable" still means roughly a week of failed checks.
  Watchdog's deployed-data staleness bound moves from 14h to 28h (one missed
  deploy plus jitter) and its duration check reads one refresh run instead of
  three.
- **The index can be stored compressed, and the history jobs keep a mirror.**
  `data/artifacts/index.json` carries every agency's full history (151,374,557
  bytes on 2026-10-22; 4,903,301 gzipped) and every refresh, deploy, collect and
  report run read all of it from S3. All reads and writes now go through
  `scripts/s3-index.sh`, which accepts the object plain or gzip and, when the
  repository variable `INDEX_GZIP` is `1`, writes gzip with
  `Content-Encoding: gzip`. The key is unchanged, so there is still one index
  object and no IAM change. With the variable unset nothing stored changes.
  History export and Trend history repair also sync the dated records into a
  mirror in the Actions cache (`--exact-timestamps --delete`) instead of
  downloading about 10 GB on every run. See `docs/deploy.md`.

- **Less S3 data transfer out for the refresh and the deploy.** The Intraday
  refresh and Deploy site now keep the public per-agency artifact set (every
  `latest.json`, today's and yesterday's dated snapshots, badges) in the
  Actions cache and transfer only the objects S3 changed, instead of
  re-downloading all of it on every run. Published bytes are unchanged
  (`scripts/overlay-s3-mirror.sh`, `tests/test_overlay_s3_mirror.py`). A
  draft, unapplied lifecycle rule is in `docs/s3-feeds-lifecycle-draft.md`.

- **The all-agencies rollup page is well under half the size.** `/program/all/` listed
  every agency as a full card, each with its own heading, grade chip, snapshot
  date and a second "Open next finding" link to the same agency page with a
  `?finding=` query, which made the page over a megabyte with thousands of
  duplicate-canonical links. Rollups with more than 500 members now list each
  agency once, with one name link, its score and its needs-attention note,
  under one heading per grade; the expired and shapes.txt worklists use the
  same compact rows. State and country rollups keep today's cards, every agency
  stays linked from the page, and titles, descriptions, canonicals and
  structured data are unchanged. A tighter page-weight budget pins the result.

- **The install wording leads with PyPI, because 1.5.1 is there.** The v1.5.1
  run of `pypi-publish.yml` uploaded `gtfs-scorecard` 1.5.1 and read it back,
  and the MCP Registry lists `io.github.ChelseaKR/gtfs-scorecard` 1.5.1 with
  the package `pypi:gtfs-scorecard@1.5.1`. `server.json` records
  `pypi_first_upload: "1.5.1"`; `README.md`, `docs/api.md`, `docs/mcp.md` and
  `pipeline/README.md` drop the "Once gtfs-scorecard is on PyPI" hedge and lead
  with `uvx gtfs-scorecard`, keeping the source-tree install for code on
  `main` that is not released yet. `docs/mcp.md`'s publishing steps say that
  1.5.1 went to PyPI and then to the registry, in that order.
  `pipeline/tests/test_distribution_claims.py` now also fails if the recorded
  first upload goes back to `null` or names another version.
- The Action examples in `README.md` and `docs/ci-action.md` pin `@v1.5.1`,
  the newest published Action release. `docs/ci-action.md` says that
  `v1.5.1` changes nothing the Action does and that the floating `v1` moved to
  it on 2026-10-11.
- History tables version 1.1: a credential-like query value (an API key, a
  token, or a presigned URL's signature and temporary credentials) in
  `feed_static_url` or `fetch_final_url` reads `REDACTED`, and a user-info part
  is dropped. The free site applies its own rule for the same values (ADR 0066,
  under Security below).
- **The program offer moved from agency scorecards to the program rollup
  pages (ADR 0064, amending ADR 0058).** In 23 days 0 of 2,945 sessions that
  landed on an agency page reached `/bundle/`. Each `/program/<id>/` page,
  `/program/all/` included, now carries the panel with the plan's price and
  the counted `bundle_panel_click` link; agency scorecards name nothing paid
  above the footer.

### Security

- **Input and supply-chain hardening at four boundaries (ADR 0079).**
  - JSON written into a `<script>` element (JSON-LD and the values inline
    scripts read) goes through one serializer, `site_shell.json_for_script`,
    which writes `<`, `>`, `&`, U+2028 and U+2029 as `\u` escapes. Rendered
    output is otherwise unchanged.
  - Registry blocks proposed by discovery and by the self-serve form are
    written with PyYAML scalars, so every value stays a single scalar on one
    line, and each block is parsed back and compared with its source before it
    is returned.
  - The gtfs-validator jar is verified against a SHA-256 pinned beside
    `VALIDATOR_VERSION` before it is run, in the daily job and in the Action.
    A mismatch, or a version with no pinned digest, stops the run. The check
    reaches people using the Action with the next tagged release.
  - The self-serve endpoint validates every submitted field (type, length,
    allowed characters, URL scheme and host), caps the request size, and
    applies a per-client and a global daily limit before it uses its GitHub
    token. Its API Gateway throttle is one request per second.

- **Container images clear ten fixable HIGH CVEs that failed the Trivy
  scan at 01:03 UTC on 2026-11-14.** All ten are Amazon Linux 2023 base
  packages, not code in this repository: rpm CVE-2026-95520 and
  CVE-2026-95521 (fixed in `4.16.1.3-29.amzn2023.0.10`) reported in both
  `rpm` and `rpm-libs`, and sqlite CVE-2026-119371, CVE-2026-119372,
  CVE-2026-119373, CVE-2026-119375, CVE-2026-119376, and CVE-2026-119378
  (fixed in `3.40.0-1.amzn2023.0.9`) reported in `sqlite-libs`.
  `AL2023_REPO_GUID` in both Dockerfiles moves
  from `b1757122...c71cee19` (release 2023.12.20261109) to the current
  snapshot on Amazon's mirror list, `707b7dfd...eefb6523` (release
  2023.12.20261112), whose repodata was read and serves exactly those fixed
  builds (the old snapshot stops at rpm `0.9` and sqlite-libs `0.8`). No
  `.trivyignore.yaml` change: these are real, fixable CVEs, not exceptions.

- **Container images clear ten fixable HIGH CVEs that failed the Trivy
  scan on 2026-11-10.** All ten are Amazon Linux 2023 base packages, not
  code in this repository: glibc CVE-2026-86805 (TOCTOU race, fixed in
  `2.34-231.amzn2023.0.6`) reported across `glibc`, `glibc-common`,
  `glibc-langpack-en`, and `glibc-minimal-langpack`, and rpm CVE-2026-103242,
  CVE-2026-84837, and CVE-2026-95519 (fixed in `4.16.1.3-29.amzn2023.0.9`)
  reported in both `rpm` and `rpm-libs`. `AL2023_REPO_GUID` in both
  Dockerfiles moves from `c5eb6613...a009e57f60` to the current snapshot on
  Amazon's mirror list, `b1757122...c71cee19`, whose repodata was read and
  serves exactly those fixed builds (the old snapshot stops at glibc `0.5`
  and rpm `0.8`). No `.trivyignore.yaml` change: these are real, fixable
  CVEs, not exceptions.

- **Container images clear two fixable HIGH CVEs that failed the Trivy
  scan on 2026-10-30.** `libbrotli` CVE-2026-111497 (out-of-bounds write in
  the Brotli decoder, fixed in `1.1.0-1.amzn2023.0.2`): `AL2023_REPO_GUID` in
  both Dockerfiles moves from `9abd7b42...c240343` to the current snapshot
  on Amazon's mirror list, `c5eb6613...a009e57f60`, whose repodata was
  checked to serve the fixed build (the old snapshot stops at `0.1`). Guava
  CVE-2026-102554 (GHSA-xxph-c9ww-hj94, heap exhaustion when
  `CompactHashMap`/`CompactHashSet`/`MapMakerInternalMap` are Java-
  deserialized) is in the shaded gtfs-validator 8.0.1 jar, and no
  MobilityData release carries the fixed Guava 33.7.2, so it joins the
  time-bounded exceptions in `.trivyignore.yaml` (expires 2027-01-04) with a
  measured `code_not_reachable` entry in `vex.json`: no `org.mobilitydata`
  class references `ObjectInputStream`, and a `-verbose:class` run of the
  validator loads none of the three classes. A new test pins that entry to
  its measurement.

- **Published feed URLs no longer carry credentials.** An artifact's
  `fetch.final_url` and `feed.static_url` were published exactly as fetched.
  When a feed redirects to a presigned object in someone else's bucket, the
  recorded URL carried that object's temporary credential and signature
  (`AWSAccessKeyId`, `Signature`, `x-amz-security-token`, `X-Amz-*`, `sig`,
  `jwt`), and a few publishers put an API key in the download URL. One rule,
  `pipeline/src/scorecard_pipeline/url_redaction.py`, now replaces those
  query values with `REDACTED` and drops a `user:password@` part, from an
  explicit, case-insensitive list. It runs where artifacts are written
  (`publish.py`), where the site renderer reads them (so the catalog,
  directory, API files, scorecard pages and JSON-LD `isBasedOn` inherit it),
  in the dataset and global-coverage exports, and on every JSON file
  `assemble_public_artifacts.sh` copies into the deployed site, which covers
  artifacts written before this change. What the pipeline fetches is
  unchanged. ADR 0066 records why committed history is not rewritten.

### Fixed

- **An empty Atom feed no longer says it was updated in 1970.** `/changes/feed.xml`
  and the agency feeds with no entries now carry the date of the newest check
  behind them, and leave the element out if there is no usable date.
- **A returning browser no longer shows old "checked" dates.** The service worker
  served every JSON file from its saved copy first, so a reader back after weeks
  away saw weeks-old data on the first load with no notice. JSON is now network
  first and falls back to the saved copy only when the network fails, and the
  offline note names the date that copy was saved. The note stays after the
  network returns until the page is reloaded. The 173 MB `index.json` and any
  JSON over 16 MiB are no longer saved on the device, so views that need
  `index.json` (`/app/#/cohort`, `/app/#/agency/<id>`) now need a connection. The
  cache moves to `scorecard-offline-v3`, which clears the old copies.
- **The Daily scorecard no longer stops on an expired mirror copy.** Holding
  freshness out of the grade wrote `reason` and `mirror_copy` on the freshness
  category, and the artifact schema refused both. The first such feed the sweep
  reached failed `collect` on 2026-11-07 and 2026-11-08, and the site stayed at
  2026-11-06. The schema now allows them on freshness only, in that one held
  shape, and the same record passes through publish in both the sweep and the
  full run. A record the sweep holds also stops saying "Measured 4 of 4": its
  confidence count, level, and note now match the partial grade beside them.
- **Padded CSV headers no longer hide columns.** Metra writes `service_id, monday`
  (comma-space) and Renfe pads every line with trailing spaces, so lookups such
  as `end_date` and `wheelchair_boarding` missed columns that were there. Metra
  read as F 37.7 with "no service end date" and 0% wheelchair data. Column names
  are now stripped of whitespace and byte-order marks when a table is read.
- **An expired Mobility Database mirror copy is no longer graded as the
  agency's lapse.** When the feed URL on file fails and the copy scored instead
  has already ended, freshness is held out of the grade as not measured, the
  failed download leads the fixes, and the agency page, board one-pager, call
  brief, paid board report, and bundle manifest name the copy and its service
  dates. CDTA, Grand Valley Transit, and Blacksburg Transit now use the https
  form of their feed URLs, and SacRT uses its portal's apps.sacrt.com URL,
  each checked on 2026-11-05. The freshness sweep holds any published mirror
  copy's freshness out the same way, current, lapsed or with no readable end
  date (ADR 0075), so the grade turns partial instead of reading as current;
  the held category's `reason` and `mirror_copy` dates are now in the artifact
  schema. Every surface, the artifact's own `overall` included,
  marks a grade partial on one rule: freshness not measured, for any reason.
- **`/ntd/` no longer reports a limit of the catalogs read as a count.** The
  reporter join matched 1,253 Report Year 2024 reporters against three catalogs
  and printed "473 to 641 have no feed discoverable in any open catalog", without
  reading the GTFS link each agency reports to FTA (NTD GTFS weblinks, Socrata
  `2u7n-ub22`). That table is now the fifth source, joined by NTD ID as the last
  strong tier (`ntd_weblink_ntd_id`), so no existing tier count moves and 593
  reporters leave the two unmatched tiers. The range is 35 to 48 reporters with
  no GTFS link reported to FTA and no catalog match. A reported link is
  self-reported and is never fetched or validated, and the page says so; when the
  table is missing the page says it was not read instead of printing the old
  range. Provenance and edge-case rules are in `data/ntd/PROVENANCE.md`.
- **The support page and `docs/support.md` no longer say the core costs
  "single-digit dollars a month".** AWS Cost Explorer shows $28.35 of Amazon S3
  charges in us-west-2 for September 2026 ($17.26 data transfer out, $8.80
  requests, $2.29 storage). Both pages now state that figure and its month, say
  the cause by requester is not yet measured, give the Stage 0 target (under
  $10 a month by 2027-03-31), and state no total because the AWS account is
  shared. `pipeline/tests/test_support_cost_claim.py` pins the wording.

- **The intraday expiry sweep no longer runs out the job's clock.** Once the
  fix below restored every agency's history to `index.json` (148 MB, 224,890
  rows on 2026-10-22), each of the ~2,489 feeds the first sweep after UTC
  midnight re-dates parsed and rewrote the whole file, 3.2 s a feed, so the
  "Refresh expiry from calendar data" step ran 134 to 167 minutes and was
  cancelled at the job's 175-minute bound on most days from 2026-10-14; a
  cancelled job publishes nothing, so the next cycle repeated it and
  scorecards stayed stale for up to ten hours. `publish()` now takes an
  `index_batch`, and the sweep writes the index once after its loop
  (`publish.flush_index`), byte-identical to the per-feed result. The sweep
  also takes `--budget-seconds` (2400 in the workflow): past it no new agency
  starts, the rest are named in the log and a warning annotation, each keeps
  its last published record, and the step exits 0. The step carries
  `timeout-minutes: 50` as the backstop for a wedged runner.
- **The national trend kept two days of history.** "Is transit data getting
  better?" (`/pulse/#trend`, `api/v1/trend.json`) showed only 2026-10-11 and
  2026-10-12. Every intraday re-score and freshness sweep rebuilt a feed's
  `index.json` history from the dated files in the CI checkout alone, so each
  one dropped every row whose dated record lived only in S3 (173,581 rows by
  2026-10-12). `publish._update_index` now keeps those rows, as
  `rebuild_index` already did, through one shared `merge_index_history`.
  `scorecard backfill-index-history` restores the lost rows from the stored
  records, and the dispatch-only `trend-history-repair.yml` runs it against the
  store. ADR 0068.

- **The open dataset, `api/v1/agencies.json`, and the MCP scorecard say when a
  feed has expired.** `service_horizon_status` only flags an end date more than
  ten years out, so an expired feed reads `within_review_threshold`. On those
  surfaces it was the only status shown: 348 of the 2,477 rows in the live
  `agencies.json` on 2026-10-02 were lapsed or stale and carried that value,
  Santa Rosa CityBus among them at 2,381 days past its end date. Rows in
  `dataset.json`, `dataset.csv`, `api/v1/agencies.json`, and
  `api/v1/agencies.parquet` now carry `expiry_status`, the same bucket
  `catalog.json` already publishes, computed by the same function from the same
  day count. That is flat export schema `1.5` (`1.6` when the `license_notice`
  column is present). The MCP `get_scorecard` freshness block adds it too.
  `scorecard explain` prints the expiry status beside the horizon line and
  labels the horizon as a distant end-date check only. `docs/api.md`, the
  rubric, and the catalog schema now say the horizon status does not describe
  expiry. Nothing was renamed and no value was added to the horizon status, so
  existing clients keep working. No score or grade changes.

## [1.5.1] - 2026-10-09

### Changed

- **The Python distribution is named `gtfs-scorecard` on PyPI.** It was
  `scorecard-pipeline` through v1.5.0, and that tag's run of the publish
  workflow was the first to reach the upload: PyPI refused the name as too
  similar to the existing, unrelated project `scorecardpipeline`, so no
  pending publisher could be registered for it and nothing was uploaded.
  `pipeline/pyproject.toml`, `server.json`, the publish workflow's name checks
  and read-back, the CI wheel smoke test, and the install lines in the README,
  `docs/api.md`, `docs/mcp.md` and `pipeline/README.md` now say
  `gtfs-scorecard`: `uvx gtfs-scorecard` starts the MCP server (the executable
  alias that was `scorecard-pipeline` is now `gtfs-scorecard`, which is what
  registry clients run), `uvx --from gtfs-scorecard scorecard` runs the
  command-line tool, and `pip install 'gtfs-scorecard[query]'` adds DuckDB.
  The import package `scorecard_pipeline`, the `scorecard` and `scorecard-mcp`
  commands, the MCP server name `io.github.ChelseaKR/gtfs-scorecard` and the
  Action are unchanged. The sync receipt's `tool.package` keeps the constant
  `scorecard-pipeline` that the frozen 1.2 receipt schema requires; a later
  schema version is where that label would change. Nothing else differs from
  v1.5.0.
- The Action examples in `README.md` and `docs/ci-action.md` pin `@v1.5.0`,
  and `docs/ci-action.md` says what that release includes that `v1.4.0` did
  not.

## [1.5.0] - 2026-10-09

### Added

- **The scorecard history tables (ADR 0063), the release notes for the tag
  that ships them.** A second paid tier beside the program report bundle:
  every dated check of every covered feed record and every finding in each,
  as two Parquet tables (`checks`, `findings`) with a data dictionary, a
  provenance file, and a license, built by the open-source
  `scorecard history-export` command and rebuilt monthly. Licensed to one
  organization; the dated scorecards it is built from, the flat exports, the
  read API, and the monthly dataset release stay free and unchanged. A
  publisher can ask to be left out of the sold tables through
  `history-export-exclusions.yaml`, and the free site is untouched by that
  request. Delivery rides the bundle's checkout path: a Stripe Payment Link,
  a 30-day capability link to the newest monthly object, and an email, with
  no build per order and no new always-on resource. The tier is described at
  `/data/history/`, pointed to from the open-data page, the support page,
  `llms.txt`, and this README, and is on sale only once its plan file says
  so. Grades, methodology, and which agencies are listed are never for sale.
- **Phase 3 of ADR 0063: the pointers and the pricing copy.** `/data/` gains
  a section pointing a reader who needs the corpus over time to
  `/data/history/`; `/support/` gains a second paid card; `llms.txt` and the
  README describe two paid things instead of one; the history page gains the
  buyer's questions in the bundle's shape (what arrives, when, how long the
  link lives, what if it is wrong, what if no build exists, what a purchase
  does not change, what stays free) and a matching FAQ node; and the price is
  still only ever read from `web/data/history/plan.json` through the
  generated regions. `docs/history-tables.md` records the price knob and the
  day-90 rule.
- **The scorecard history tables are open for purchase at $99 (ADR 0063,
  the plan flip).** `web/data/history/plan.json` now says payments are
  available and names the live Stripe Payment Link for `history_once`, so
  `/data/history/` states the price in its two generated regions: the
  offers block in the head, which is the page's Product node with one
  Offer at 99 USD, one time, and the no-scripting plan list. The amount
  lives only in that plan file; `make sync-bundle-offers` writes both
  regions from it, and the page's own copy and scripts type no amount.
  With the plan on, `site-seo.json` requires the Product node on
  `/data/history/` the way it does on `/bundle/`, so the deploy-time
  structural SEO check fails the page if the offers block ever goes
  missing while the tier is open.
- **The history tables are findable (ADR 0063, the findability pass).**
  Measured on the live site on 2026-10-06, only `/data/` and `/support/`
  linked `/data/history/`: the home page linked `/bundle/` three times and
  the history tables never, the two paid pages did not cross-link, `/tools/`
  did not list the tier, and `/api/` returned 404. Now the home page's "Use
  the public data" card carries one sentence pointing at it, `/tools/` lists
  it as a paid entry beside the bundle's, `/bundle/` carries one line for
  the reader who needs tables rather than board reports and `/data/history/`
  one line back, and `/api/` is a redirect alias to the open-data page's
  endpoint list through the same stub mechanism that serves `/access/`. No
  surface types the amount, the shared nav and footer are unchanged, and no
  agency page names the tier; the tests pin each of those.

- **Delivery for the scorecard history tables, built and closed (ADR 0063,
  phase 2).** `history-export.yml` writes one zip a month to the private
  `history/<YYYY-MM>/` prefix under its own least-privilege OIDC role; the
  program-bundle setup route recognizes the `history_once` plan and answers a
  paid checkout with a 30-day capability link to the newest monthly object,
  emailed from `SES_FROM`, with the checkout left unused while the tier is
  closed, the store unreadable, or no build exists yet; the download route
  presigns only the one key a row names. `/data/history/` and
  `/data/history/setup/` are published with their plan file saying payments
  are off, so nothing is for sale until the owner follows the runbook in
  `docs/history-tables.md`. No free output changes.

- **The scorecard history tables, the paid data tier's build step (ADR 0063).**
  `scorecard history-export` writes `checks.parquet` (one row per feed record per
  dated check) and `findings.parquet` (one row per finding per check) from the
  dated artifacts, with a data dictionary, a provenance file, and the license the
  tables are sold under, packed into one zip with fixed timestamps. Output is
  byte-stable for a fixed artifact tree and the build streams one artifact at a
  time. Each row carries the registry's license block, the publisher's credit
  line, and the share-alike reuse notice; `history-export-exclusions.yaml` lists
  publishers who asked to be left out, and the export drops their rows and keeps
  only the count. Nothing on the site, in the Lambda, or in Stripe changes; the
  tier is not yet on sale. `docs/history-tables.md` is the contract.
- **A reviewed PyPI publish path for `scorecard-pipeline`, and a registry
  manifest that names it.** `.github/workflows/pypi-publish.yml` runs on a
  signed release tag and uploads through PyPI Trusted Publishing, from a job in
  the `pypi` environment that waits for a required reviewer; the build job
  refuses to continue if that environment has no reviewer, and a last job
  compares what PyPI serves with what was built. Nothing has been uploaded:
  PyPI needs a pending publisher registered first, and the README and
  `docs/mcp.md` say "once scorecard-pipeline is on PyPI" until
  `server.json` records the first upload (`tests/test_distribution_claims.py`
  holds the wording to that field in both states). `server.json` declares the
  `registryType: pypi` package again, now that there is a path to make it true,
  and is submitted to the MCP Registry only after the upload. Fixed on the way:
  the server name's namespace is now `io.github.ChelseaKR`, because the
  registry's namespace check is case-sensitive and would have refused
  `chelseakr`; the description was cut to the registry's 100-character limit,
  which the old one failed; the package now builds from its own sdist (a
  schema force-included from `../web` made `uv build` fail, so the package
  carries a byte copy, held identical by a test); `uvx scorecard-pipeline` now
  starts the MCP server, which is the command registry clients run; and the
  package has a README and project links for its PyPI page.

- **The rubric states how far one style notice can move a grade (ADR 0062).**
  Correctness deducts per notice code, so `mixed_case_recommended_field` costs
  at most 8 correctness points however many names it flags. A review read
  VTA's F 49.4 as driven by 9,620 mixed-case notices; the published artifact
  shows they cost 8.0 of 60.5 points and the F came from two days of freshness
  runway. No separate cap on style notices was added, and the ADR records the
  numbers and the alternatives checked.

- **A structured `license` block for registry records, an advisory lint, a
  dry-run migration, and a reuse notice for share-alike feeds
  ([#372](https://github.com/ChelseaKR/gtfs-scorecard/issues/372), part 2).**
  A record may now carry a `license` block beside its `license_note`: the
  license class (SPDX ids where they exist), whether attribution is required,
  whether redistribution is allowed, whether the license is share-alike, the
  terms link, the day the terms were read, and a review status. Every term is
  `true`, `false` or `unknown` with no default, so an unread license cannot read
  as a permissive one. The loader validates the block strictly, and
  `registry/license.schema.json` states the same shape as a JSON Schema that a
  test holds to the parser's verdict. `scorecard license-lint` reports records
  with no block, an `unknown` license, or a block that contradicts itself or its
  note; it says in its own output that it is advisory and exits 0, and it never
  reports a share-alike license as a problem. `scorecard license-migrate`
  proposes blocks from the existing notes, one line per record, and writes
  nothing unless given `--apply`; a note that is ambiguous becomes `unknown` and
  `needs_review`, never a guess, and the migration never records a review.
  Owner decision, 2026-09-19: a feed whose license requires share-alike is
  admitted, with a notice. A record whose block says `share_alike: true` for a
  license it names now gets a plain-language reuse notice on its scorecard page
  (a headed section that names the license and says what share-alike asks of
  anyone who reuses the data) and a `license_notice` field in `dataset.json`,
  `dataset.csv` and `agencies.parquet` (flat export schema `1.4`, present only
  once some record has a notice). An unknown, absent, `false`, or contradictory
  block gets no notice and is never treated as share-alike or as permissive.
  No registry record was changed, so no scorecard and no export carries a notice
  yet, and no published file changes until a reviewed migration is applied; the
  test suite proves the rendering and the export field on a fixture. What
  remains of #372: the reviewed migration, curator review of each block, and an
  admission rule.
- **Typed Python and TypeScript clients for the read API, generated and drift-checked
  ([#370](https://github.com/ChelseaKR/gtfs-scorecard/issues/370)).**
  `clients/python` (`gtfs-scorecard-client`) and `clients/typescript`
  (`@gtfs-scorecard/client`) are generated from `web/api/v1/openapi.yaml` with
  `openapi-python-client` and `openapi-typescript`, pinned by exact version and
  installed as dev tooling only. `pipeline/tests/test_clients_drift.py` runs in
  `make verify` and fails when the description or a schema changes and the
  committed bundle does not; `make clients-check` (the `Clients` workflow)
  regenerates and diffs every derived file, and `make clients-control` proves it
  fails on a stale description, a stale schema and a hand edit. Contract tests
  run both clients against recorded responses for every described path and
  assert that an unmeasured value stays absent or null and is never a zero. A
  `schema_version` guard rejects a major version the client was not generated
  for. Nothing is published: `docs/typed-clients.md` lists the owner steps for
  PyPI and npm. One defect in the pinned Python generator (a property named
  `d` shadowing its local, which broke `by-location.json` and every rollup) is
  patched at generation time.
- **A published schema for `scorecard explain --format json`
  ([#364](https://github.com/ChelseaKR/gtfs-scorecard/issues/364)).**
  `web/schemas/explain.schema.json` describes the audit trail behind a grade:
  each category with its rubric weight, the weight actually applied, its
  contribution and its listed deductions, and the overall block with its
  reconciliation note and band margins. A category that was not measured must
  carry null for every figure and no deductions, so a missing category cannot
  be read as a zero. The trail has no `schema_version` field, and adding one
  would change public output, so the schema describes the shape as it is and
  a change to that shape changes the file in the same commit. Every
  explainable artifact in the committed corpus validates against it,
  including the ones that do not reconcile and the ones with a renormalized
  weight set, and fourteen mutations are each rejected. Still open in #364:
  the "Show the arithmetic" link from the agency page's confidence section.

- **A program panel on every agency scorecard (ADR 0058).** Agency pages
  carried 97% of the site's search impressions, and until now their only route
  to the paid bundle was the footer. Each `/agency/<id>/` page now ends its
  report, after the standards section, with one panel for programs that
  support several agencies. It says first that the scorecard and the board
  one-pager stay free. It then lists what this agency's report in a bundle
  would hold, from the page's own artifact: grade, score, and check date,
  category scores, top fixes when there are any, and score history once there
  are two checks. The cheapest one-time plan and the delivery promise are read
  from `web/bundle/plan.json`. One button leads to `/bundle/`, and a text link
  leads to the real sample. The panel renders nothing when the plan sells
  nothing or the artifact lacks a measured grade, score, or check date. It is
  hidden in print, and the call brief, the board one-pager, and the
  self-contained report still name nothing paid. The rubric stamp beside each
  grade now links the methodology section of `/how-to-read/`.

- **A consequence block on every published finding (artifact schema 1.19,
  part of [#367](https://github.com/ChelseaKR/gtfs-scorecard/issues/367)).**
  `publish()` now attaches `consequence.py`'s block to each category finding
  and each `top_fixes` entry, so both the full score and the freshness sweep
  write it. Reach is computed from the artifact itself. Ridership and
  served-area need are stated as absences with a reason. A non-US feed carries
  `outside_ridership_scope`, and a record sharing an NTD reporter with another
  carries `duplicate_ntd_reporter`. A US or Canadian feed otherwise carries
  the new `not_joined_here`: the writer never reads the ridership snapshot or
  the need overlays, and saying "no snapshot was supplied" would have been
  false about the project. The schema accepts a value with an empty reason or
  `null` with a reason, and nothing else, so an absence cannot be published
  as zero. The agency page, call brief, board one-pager, and evidence packet
  (schema 1.2) show each fix's reach and join rider-trips and need when they
  are built, each with its source and snapshot date, or the plain reason there
  is none. The ridership fetch and both need overlays now record the date the
  pages cite, and an undated snapshot is not joined. The US tier is labeled
  as statewide, because the ACS overlay is state-level. Fix order and grades
  are unchanged.

- **The scorecard in the app now shows each finding's consequence
  ([#367](https://github.com/ChelseaKR/gtfs-scorecard/issues/367)).** Under each
  top fix and each finding in "Everything we checked", the app states how much
  of the network the finding covers, in the same words as the agency page. Under
  the fixes, a "Riders and need behind these fixes" block gives the reason each
  of annual rider-trips and transit need is not shown in the app, and links the
  agency page, which joins dated snapshots when it renders. Nothing in the app
  is worded as a number unless the record says it is known: a null share, a
  share that sits beside a reason, counts that disagree, and a value with no
  source or date all read as words. A scorecard published before schema 1.19
  says so once instead of going quiet. The wording now lives in one place,
  `consequence.py`, and reaches the app through `web/src/generated/constants.js`
  (`CONSEQUENCE_COPY`), so the two surfaces cannot drift. Static page output is
  byte-identical. Fix order and grades are unchanged.

- **The Action's `evidence-packet` input, and `scorecard retest --artifact`
  (#366).** Set `evidence-packet` to a packet from `scorecard evidence-packet
  --format json` and the Action retests the feed it has just scored against
  the packet's acceptance tests, failing the build unless every finding is
  cleared. It reads the run's own `result-json` through the new `retest
  --artifact RESULT`, so the validator runs once. A packet or result the
  retest cannot read or judge fails the build with the reason in the
  annotation, and is never read as nothing still present; an artifact scored
  under a different `--country` is refused. New outputs `retest-outcome` and
  `retest-json`. With the input unset the step is byte-identical to before:
  the same commands and arguments, outputs, summary, annotations, files and
  exit code, checked against transcripts captured from the step before this
  change. The input is on `main` only; it is not in `v1.4.0`.

- **Google Analytics 4 beside PostHog, loaded from the same script
  (2026-09-17, [ADR 0056](docs/decisions/0056-google-analytics-4.md)).**
  `web/src/measure.js` gains a second, separate block that loads GA4 for the
  measurement id committed as `measurement_ga4_id` in `site-seo.json`
  (`G-45H8Q9H93F`). `scorecard render-measure` writes it into the assembled
  site at deploy; the committed script carries no id, and an empty value loads
  nothing. The block loads nothing under Global Privacy Control, Do Not Track,
  or on `localhost`. Consent Mode v2 denies ad storage, ad user data and ad
  personalization everywhere and analytics storage in the EEA, the UK and
  Switzerland. The config turns off Google signals and ad personalization
  signals, and sends the page path and the referring origin only, so the
  Stripe order reference on `/bundle/setup/` never reaches Google.
  `check_site_seo.py` declares the GA4 loader origin (`measurement_ga4_host`)
  as the one other host the declared script may name, and forbids every Google
  Analytics host everywhere else. `tests/test_measure_ga4.py` runs the rendered
  script in Node against a stub page, with negative controls that assert their
  sabotage landed. `/about/#privacy`, `README.md`, `docs/listing-policy.md`,
  `docs/deploy.md`, `docs/release-checklist.md`, `docs/audits/dpia-lite.md`,
  and ADRs 0031 and 0055 now describe GA4, its `_ga` cookies and its 14-month
  retention. Every page footer gains an "Opt out of analytics" link. The
  choice is remembered on the device, stops both PostHog and GA4, expires the
  GA4 cookies, and toggles to "Opt back in to analytics". The PostHog block
  gains only the check for that choice. `check_site_seo.py` fails a measured
  page without the control.

- **Credentialed feed sources, the mechanism half (#371).** A registry record
  can now carry `fetch_auth: {kind: header|query|basic, name, secret}`, where
  `secret` names an environment variable in the `SCORECARD_FEED_AUTH_`
  namespace and never holds the key (`feed_auth.py`, `registry/README.md`).
  Fail-closed is the load-bearing part: an unset or empty variable raises
  before any request, records the run outcome as unreachable with the reason
  `credential not configured`, writes no artifact, and never falls back to the
  Mobility Database mirror. With the variable set, the credential goes only to
  the configured URL's own origin (a cross-host redirect does not receive it),
  the artifact's `fetch` block adds `auth: env-ref` and `auth_kind`, the
  published `final_url` drops its query string, and a failed request is
  reported by exception class and HTTP status only. `scorecard lint --strict`
  refuses a literal credential in the record as `literal_credential`, and the
  keyless liveness check skips these records. No credential and no Austria or
  New York record is added; admitting one still needs an owner-registered key
  and a terms review, and the issue stays open for that.

- **`scorecard license-audit` (part of
  [#372](https://github.com/ChelseaKR/gtfs-scorecard/issues/372)).** Counts
  every registry record by the one license its `license_note` names, from a
  closed vocabulary of SPDX ids. A note naming two licenses, only a link, or
  terms outside the vocabulary is `unknown` with the reason, never a guess.
  The share-alike count is reported against the open owner decision in
  `docs/follow-ups.md` as `undecided`. On today's registry it reads 126
  records, not the 160 that document quotes, plus six whose notes name a
  share-alike license beside another and are listed for a curator. Text or
  `--json`. A report only: it exits 0 and gates nothing.

- **Google Ads conversion upload job (2026-09-15,
  [docs/google-ads-upload-setup.md](docs/google-ads-upload-setup.md)).** A
  real conversion action now exists
  (`customers/2688527650/conversionActions/7769927171`), so the upload job
  `docs/paid-search-readiness.md` §3/step 10 deferred is built:
  `infra/program-bundle/ads_conversion_upload_handler.py`, a Lambda
  EventBridge invokes daily, uploads every pending conversion event via the
  `google-ads` client library's `ConversionUploadService`, and writes each
  row's own outcome back. `conversion_tracking.emit` now also writes to a
  new small DynamoDB table (`gtfs-scorecard-program-ad-conversions`) rather
  than only printing to CloudWatch, keyed by Stripe checkout session id so
  a webhook retry cannot double-report a sale; see that module's docstring
  for why a table and not the CloudWatch Logs Insights query originally
  sketched. Five new `google_ads_*` Terraform variables (four required, one
  optional -- Google sunset the developer token as an access-control
  mechanism 2026-09-09) carry the credentials, blank by default, never
  committed. Written, not yet applied, and the daily schedule stays
  `DISABLED` until `google_ads_upload_ready` is set `true`.

- **28 reviewed US feed records from an NTD-matched `scorecard sync` pass
  (2026-09-14).** `scorecard sync --country US` against the live Mobility
  Database catalog returned 202 untracked candidates; this pass kept only
  the 35 flagged `is_official` in the source catalog with a matching
  National Transit Database id, then excluded seven by hand after they
  turned out to duplicate an already-tracked operator under a different
  name or feed URL (Champaign-Urbana MTD, the Centre County CATABUS feed,
  a consolidated Trailways feed covering four already-separately-tracked
  New York Trailways entries, and four candidates the sync tool itself
  flagged with an `-ntd-NNNNN` id suffix because the name already existed).
  The 28 that remained span 20 states and add Wyoming's first tracked feed
  (Wind River Transportation Authority), all small systems in line with the
  product's stated audience. The registry moves to 2,671 records; see
  `docs/global-coverage-roadmap.md` for why this project reviews sync
  output by hand rather than admitting it automatically.

- **Cookieless site measurement, disclosed on the page it measures
  (2026-09-13, [ADR 0055](docs/decisions/0055-cookieless-site-measurement.md)).**
  The site recorded nothing about a visit until now, and could not say whether
  anyone reached `/bundle/` or followed a checkout link. One first-party script,
  `web/src/measure.js`, now sends a page view (path only, page family,
  referring domain) and a `bundle_checkout_click` with the plan id to PostHog
  Cloud US: no SDK, no cookie, a visit id that dies with the tab,
  `$process_person_profile: false`, off under Global Privacy Control or Do Not
  Track, and off entirely unless the deploy writes a `POSTHOG_KEY` into the
  script (`scorecard render-measure`, a new `pages.yml` step; the committed copy
  has no key). `/about/#privacy` states what is sent, linked from every footer.
  `check_site_seo.py` replaces the no-tracking contract with the site-measurement
  one: exactly one `/src/measure.js` on every page, none on a redirect stub, the
  PostHog SDK loader hosts forbidden alongside Google's, the measurement host
  named nowhere but the declared script, and that script naming no other host;
  `measured_pages` is reported beside `html_files`. `tests/test_measure.py`
  holds the script's own promises, the `ph-no-capture` marker on the
  post-checkout form and its email field, and that the board report a buyer
  receives never carries the script. `docs/listing-policy.md`, `README.md`,
  `docs/deploy.md`, `docs/release-checklist.md`, `docs/audits/dpia-lite.md`,
  and ADR 0031 say the same thing the site does.

### Fixed

- **The monthly dataset cut can verify the tag it signs.** `dataset-release.yml`
  signs `dataset-YYYY-MM` with `SCHEDULED_WRITER_SSH_KEY` and then runs
  `git verify-tag` against an allowed-signers file. #258 pointed it, and the
  owner promotion script, at `.github/release-signers`, which holds only the
  owner's release key, and nothing compared the two. The first cuts to reach
  the step, 2026-10-02 and 2026-10-03, stopped at "No principal matched"
  before the push, so no `dataset-2026-09` or `dataset-2026-10` exists.
  Dataset tags now verify against a new `.github/dataset-signers` that lists
  the writer's public key (the repository deploy key of the same name) and
  nothing else; `release-signers` is unchanged, so `release-sign.yml` still
  accepts the owner's key alone for `vX.Y.Z` tags. A test pins both
  fingerprints, checks which file each workflow reads, and exercises the new
  file with `ssh-keygen -Y find-principals`. September cannot be recovered
  (its source artifact is gone); October can be cut by a manual dispatch
  before November 1 UTC.
- **SacRT's F 51.1 from 2026-10-02 is withdrawn.** It was graded from
  Mobility Database mdb-1296's hosted copy, SacRT's September 2024 export,
  after the download from iportal.sacrt.com failed on its expired certificate.
  The fix above stops the next one; `corrections.yaml` now takes back the one
  already published, under a new cause, `deprecated_catalog_mirror`, with
  outcome `not_measured` until a run downloads SacRT's own feed (feed_version
  "SEP26 GTFS" as of 2026-10-02). The index-parity test now asks
  `withdrawn_now`, as `rebuild_index` does, because the committed snapshot ends
  2026-08-07 and does not hold the withdrawn record.
- **Rīgas satiksme pins the catalog record that replaced its old one.** The
  registry pinned Mobility Database mdb-884, which the catalog deprecated in
  favor of mdb-3502. Since a deprecated row no longer supplies a mirror, the
  old pin left Rīga with no fallback when saraksti.rigassatiksme.lv times out,
  as it did on 2026-10-02. Two more records whose catalog successor downloads
  their own registry URL are repointed the same way: Pasažieru vilciens (Vivi),
  mdb-2015 to mdb-3385, and Zoom (Le Grand Chalon), mdb-658 to tdg-82664.

- **A deprecated catalog record's hosted copy is no longer scored in place of
  an unreachable feed.** When iportal.sacrt.com's certificate expired on
  2026-09-20, the fallback scored Mobility Database mdb-1296's hosted copy and
  published it as SacRT's feed on 2026-10-02: F 51.1, "service data ended 636
  days ago". That copy is SacRT's September 2024 export, last refreshed on
  2024-10-17, because the catalog deprecated mdb-1296 in favor of mdb-2137.
  SacRT's own feed runs to 2027-01-02. A row the catalog marks `deprecated` now
  never supplies a mirror, so the run records the origin as unreachable and
  publishes no new grade. Mirrors of active and inactive rows are unchanged.

- **A feed check that failed without an HTTP status now says so on the agency
  page.** An expired certificate, a refused connection, or a timeout left the
  monitoring line reading "Checked for changes 35 minutes ago; last changed 103
  days ago", which looks like a clean check. It now adds "the last N checks
  could not download the feed".

- **A `feed_end_date` earlier than the service calendar is named as its own
  fix (ADR 0061).** Freshness takes the earlier of `feed_info.feed_end_date`
  and the last calendar date, and said nothing about which one it used. BART's
  feed says it ends 2026-08-30 while its weekday service runs to 2027-01-08,
  so its top fix read "service data ended 32 days ago, re-export the feed".
  When `feed_end_date` sets an expiry that has passed or is under 30 days away
  and the calendar runs past it, the finding is now
  `scorecard_feed_end_date_before_calendar`: it names both dates and asks for
  `feed_end_date` to be corrected. The score still reads the declared date, as
  the GTFS reference directs, so no grade moves. Freshness details add
  `expiry_limited_by`.

- **A `stop_headsign` at every stop now counts as a headsign (rubric 1.4,
  ADR 0060).** The headsign component read `trip_headsign` only. TriMet
  publishes no `trip_headsign` and a `stop_headsign` on every stop time, so it
  scored 0% headsigns and lost 15 rider-experience points for destinations its
  riders do see. A trip now counts when it has `trip_headsign` or a
  `stop_headsign` on every one of its stop times. The pass streams
  `stop_times.txt` keeping only trip IDs, so it runs on feeds of any size.
  Artifacts keep `headsign_pct` as the literal `trip_headsign` share and add
  `headsign_stop_headsign_trips`.

- **Program bundle Payment Links now offer card and Link only.**
  `scripts/stripe-setup.sh` creates its Payment Links with an explicit
  `payment_method_types` of `card` and `link`. Without it a link follows the
  account's default payment method configuration, which offered Cash App Pay
  and Amazon Pay to an organizational buyer; the only live checkout attempt
  (2026-09-18) used Cash App Pay and expired unpaid. Card still carries
  Apple Pay and Google Pay. The four live links in `web/bundle/plan.json`
  predate this and are updated in the Stripe account by the owner, not by
  this script, which never touches a link that is already selling.

- **A freshness sweep now rebuilds the conformance mark and NTD readiness
  along with the top fixes, so one record cannot state two expiry counts.**
  `resweep()` recomputed freshness, `overall` and `top_fixes` but copied the
  `conformance` and `ntd_readiness` blocks forward from the last full score.
  SacRT's committed record for 2026-08-07 leads with "Service data runs out in
  8 day(s)" while both blocks say 21 days. `publish()` already re-derived
  conformance on write; `ntd_readiness` was never re-derived, and the sweep's
  own return value carried both stale. Both are now rebuilt in the sweep, and
  NTD readiness only where the full score attached it (US feeds, ADR 0026).

- **Sacramento and Bay Area agencies are graded on the feeds they publish
  now.** Several records pointed at files their agencies stopped updating, and
  in two cases the live record was the retired one. SacRT's current iportal
  feed is canonical again, with the January 2025 wp-content copy retired into
  it. The dead Yolobus mdb-1295 record is retired into `yolobus`, Elk Grove
  reads SacRT's Elk Grove feed instead of a URL that now leads to an unrelated
  site, AC Transit gains a record for its own feed, SamTrans' keyless file is
  canonical instead of the keyed 511 record, and the duplicate Marin Transit
  and Santa Rosa CityBus records are retired. Santa Rosa and Petaluma say on
  the page that the file graded is an old export. BART's URLs use https.
  The iportal.sacrt.com certificate expired on 2026-09-20; the affected
  records say so, and certificate checking stays on. The registry moves to
  2,672 records.

- **The Daily's slowest score shard no longer runs within two minutes of its
  bound, and the Watchdog now measures it.** The `ovapi-netherlands` runner
  death last occurred on 2026-09-05; every daily run since has finished its
  validator. What the daily lost since was elsewhere (a publish-slot eviction
  on 2026-09-14, and the retirement-guard false positive on 2026-09-15 to
  2026-09-17, fixed in #456 and #464). Reading the run history for the cause
  found a near miss: the shard holding `autolinee-toscane` ran 47 to 53 of its
  55 minutes on eight of 11 daily runs, because that one record takes about 20
  minutes to score, and the workflow comment still said the slowest shard
  took about 32. A shard stopped at its bound loses every record it had
  scored. The registry gains an `own_shard` field, which isolates a record on
  its own shard the way `large_feed` does but raises no size ceiling, and
  `autolinee-toscane` carries it. The Watchdog's bound check, which could
  only see `refresh` and `collect` because the shards' job names are matrix
  labels, now reads the longest `score (...)` shard of each Daily run and
  fails at 90% of the bound. The incident record for #297 gains a dated
  status section with the evidence.

- **The bundle Lambdas deploy again: the package outgrew Lambda's direct
  upload.** Adding the ads-conversion handler pulled the google-ads
  dependency tree into the shared zip, which reached 82 MB against Lambda's
  70,167,211-byte direct-upload cap; the 2026-09-18 program-bundle apply
  returned 413 for every function and the five Lambdas kept their 09-13
  code. Terraform now uploads the same archive (still built by
  `scripts/build-lambda-package.sh`) to the private artifacts bucket under
  `lambda-packages/` and points every function at it; S3 accepts up to
  250 MB. The object carries no secrets (tokens and Stripe keys stay in
  Lambda environment variables), nothing serves it, and no lifecycle rule
  expires it.

- **The daily feed-health digest can no longer print a subscriber's address
  into a public run log, and one refused address no longer skips everyone
  after it.** This repository is public, so each run log is a publication, and
  the digest step is the one scheduled step that reads real subscribers.
  Amazon SES quotes the recipient in its own error text when it will not send
  to an address, and the send loop let that exception escape: the message
  landed in the log and every later recipient was skipped. `notify` now
  registers an `::add-mask::` for each address, webhook URL and unsubscribe
  token before it sends anything, reports a failed send by position and error
  code only, keeps sending to the rest, and still exits non-zero so the step
  turns red. The sender address travels through the environment rather than
  being expanded into the script text the log prints. Nothing had leaked: the
  digest step's log for the daily runs from 2026-09-08 through 2026-09-18
  shows counts and the sender address only, and the one email sent in that
  window (2026-09-18) went through cleanly. The exposure was the next refused
  address, not a past one. Tests cover the refusal, the masks-first ordering,
  and a workflow lint on the step.

- **The intraday refresh overlaps its waiting instead of timing out on it.**
  The watchdog's bound check failed on 2026-09-18: Intraday refresh run
  35316236534 took 160 of its 175 minutes. That run was the tail of four days
  in which every refresh's publish was refused (fixed by #464), so no cycle
  saved its liveness state and each one re-scored the same growing backlog
  until the rescore deadline. Under it sat two serial steps that were mostly
  waiting: the liveness sweep (44-45 minutes a cycle for ~1,500 due feeds)
  and the rescore (48 minutes for 91 feeds in run 35345841643, of which 16.5
  were validating and scoring). `scorecard liveness --workers` now checks
  hosts side by side, one request per host at a time. The rescore loop moved
  into `scorecard rescore`, which keeps four `scorecard run`s in flight that
  take turns validating and scoring through a lock file (`worklock.py`), runs
  a `large_feed` alone, and never overlaps two feeds that share a host.
  Replaying eight measured cycles through it took their rescore from 33-94
  minutes to 10-49. The 175-minute bound and the watchdog's 90% line are
  unchanged. A feed the rescore defers to its deadline now has its liveness
  record put back, so its next check reads it as changed; the old warning
  said such feeds "stay due next cycle", and nothing re-scored them before the
  next daily run.

- **The secret scan skipped registry YAML entirely, so no rule could fire there (#371).**
  `.gitleaks.toml` allowlisted `^registry/.*\.ya?ml$` by path, and gitleaks
  skips a path-allowlisted file for every rule without reading it, so a rule
  aimed at the registry reported nothing. The allowlist now matches the shape
  of the line instead: the six YAML fields that hold a feed URL, which is where
  all six public feed-URL keys the default rules find in `registry/` sit. A new
  rule, `scorecard-fetch-auth-literal-secret`, refuses any `fetch_auth.secret`
  value that is not a `SCORECARD_FEED_AUTH_` name. A full-tree scan is clean
  before and after the change.

- **Advance the AL2023 snapshot pin past 18 HIGH openssl CVEs (2026-09-16).**
  Both Lambda images (`infra/compute`, `infra/instant-score`) `dnf upgrade`
  against an immutable Amazon Linux 2023 repository snapshot GUID, pinned
  rather than left floating so a CVE fix lands only when this repo deliberately
  advances it (see the 2026-08-18 precedent in this file). The GUID last moved
  on 2026-09-01; `container-scan.yml`'s Monday run found 18 HIGH CVEs
  (CVE-2026-14457, CVE-2026-18798, CVE-2026-54874, CVE-2026-63072 through
  CVE-2026-63076, and CVE-2026-75803, each once in `openssl-fips-provider-latest`
  and once in `openssl-snapsafe-libs`) fixed in `1:3.5.8-1.amzn2023.0.1`, one
  version past the pinned `1:3.5.7-2.amzn2023.0.2`. `AL2023_REPO_GUID` in both
  Dockerfiles now points at the current snapshot from Amazon's mirror list
  (`6ac5adb4...b0f869e`), verified directly before this change: its repodata
  serves the fixed 0.1 openssl builds, and a `--platform linux/amd64` rebuild
  of both images (matching the `ubuntu-latest` runner Trivy scans on) reproduced
  the 18-finding baseline first, then confirmed `trivy image --severity
  HIGH,CRITICAL --ignore-unfixed` reports 0 findings against the advanced pin,
  with `rpm -q` in the built image showing both packages at `3.5.8-1.amzn2023.0.1`.
  No change to `.trivyignore.yaml`: these were real, fixable CVEs, not false
  positives.
- **The embeddable grade badge's own text failed the AAA bar it visibly
  claims to meet (2026-09-16).** `badge.py` writes `badge.svg` and `mark.svg`
  as white text on a colored fill, and the site's merge-blocking contrast
  gate (`check_contrast.py`, `make verify`) enforces AAA (7:1) on every other
  text/background pair on the site. It never measured these two SVGs, because
  they are Python-built strings, not CSS: grade C's white text measured
  3.95:1 against its fill and grade D's 4.34:1, both below even AA (4.5:1);
  grades A and B cleared AA (5.32:1, 5.04:1) but not AAA; only F passed. The
  five grade colors and the unknown-grade fallback are now the closest shade
  of the same hue that clears 7:1 (grade C: `#9a7d0a` to `#695607`; grade D:
  `#b5651d` to `#834915`; similarly for A, B, and the fallback gray), and the
  feed-status segment and the conformance mark now reuse those same checked
  colors instead of carrying their own. `check_contrast.py` imports
  `badge.py`'s color dicts directly and checks each against white, so a
  future color change that drops back below 7:1 fails `make verify` instead
  of shipping unmeasured.

- **Two scheduled publish bounds that nothing measured (2026-09-13).**
  `refresh.yml`'s `timeout-minutes: 240` sat above the job's own 180-minute
  cron, and was argued from "~70 to ~137 minutes", a runtime written once and
  then outgrown. The longest of 100 scheduled runs measured 2026-09-01..13 took
  170.1 minutes. A bound above the cadence cannot mean "this run has lost its
  schedule", because the serial `artifacts-publish` group has already queued the
  next cycle. It is now 175: above every recorded run, below the cadence. The
  comment says plainly what no number fixes: scheduled fires were as little as
  114.2 minutes apart, and nothing sits under that and above a 154-minute run.
  `scorecard.yml`'s `collect` took up to 56.7 of its 60 minutes (2026-07-28), and
  a killed collect drops the day's publish. It is now 90, which is under the
  tightest refresh gap, so one collect can hold back at most one refresh.
  Watchdog gains "No scheduled publish job is running up against its own bound".
  It reads each recent run's job duration, not its conclusion, and fails at 90%
  of the bound, on a job killed at its bound, and on a reading that measured
  nothing. `test_workflow_safety.py` holds both bounds between their measured
  runtime and their ceiling, and holds the watchdog's copies of the bounds to
  the workflows ([#390](https://github.com/ChelseaKR/gtfs-scorecard/issues/390)).
- **A realtime monitor run whose push was rejected threw its observations away
  (2026-09-13).** `rt-monitor.yml` samples every agency for over two hours and
  commits at the end, so `main` has usually moved to another monitor run's
  observations by then: the concurrency queue releases the next run within
  seconds of this one's push, and that run's checkout can precede it. The retry
  rebased, and a rebase cannot resolve this — both sides appended different
  readings to the same per-agency records, so every file conflicted and the loop
  ran `git rebase --abort; exit 1`. Measured over the 30 days to 2026-09-13,
  that cost one scheduled run a day from 09-09 onward (the 03:31 UTC run, six
  days running), each one a full three-hour sampling cycle for every agency,
  and each one also reddening Watchdog's realtime check. The two runs are not in
  disagreement, so the retry now unions the two histories by capture timestamp
  (`pipeline/scripts/merge_rt_health.py`), recomputes each summary from the
  merged list, caps it the way an append does, and re-commits. A record present
  only on the other side is left alone, a shared timestamp keeps the published
  copy, and a corrupt published record still refuses to be read as an empty
  history.
- **`/realtime/` and `api/v1/realtime.json` carried the build date where a data
  date belongs (2026-09-13).** The only date either document held was
  `generated_at`, written at every render, so a reader took it for when the
  observations were current. They need not be: `rt-monitor.yml` recorded nothing
  between 2026-09-05 and 2026-09-08 while both were rebuilt on the intraday
  cadence and stamped with the build date. Each member already carried its own
  `last_ts`; `rt_national.observed_vintage` now states it at the level a reader
  looks at. The rollup gains an `observed` block — the newest, median and oldest
  of the members' own last-observation dates — and the page carries the same
  three dates in prose. A national rollup has as many vintages as it has
  members, so all three are published rather than one: the newest alone would
  hide a long tail of stale members behind one fresh one. No threshold is
  introduced, matching the per-agency window that names the date it ends. Every
  published date is a date a feed record was actually observed on — an even
  count takes the older of the two middle dates rather than their mean. Members
  recording no date are counted in `feed_records_undated` and named on the page,
  not dropped from the denominator, and a corpus where nobody recorded a date
  publishes nulls and says so rather than falling back to the build date
  ([#389](https://github.com/ChelseaKR/gtfs-scorecard/issues/389)).
- **The monthly dataset cut had one attempt a month, and 2026-09 spent it
  (2026-09-13).** Run 33553673342 (2026-09-01) failed in "Assemble the release
  bundle": `expected-latest-ids` and `actual-latest-ids` differed at line 294,
  the index/latest straddle `pages.yml` now re-reads through. `dataset-2026-09`
  does not exist, the citable release for that month was never cut, and nothing
  said so — this workflow publishes no page and has no cadence to go stale
  against, so a failed cut is invisible until somebody opens the Actions tab.
  It now fires on days 1, 2 and 3, and a new `decide` job keeps a healthy month
  at exactly one run by asking whether a run of this workflow started in this
  month and succeeded. That question is deliberately not "does the tag exist":
  the tag is written two thirds of the way through the job, so a run that
  tagged and then failed to stage its release would read as done and never be
  retried. An unreadable run history fails the guard rather than being turned
  into an empty answer, and the release job is skipped outright on a spent
  fire rather than started and short-circuited.
- **`scorecard try` on a local zip wrote the machine's absolute path into the
  files people forward (2026-09-13).** A single-feed run recorded a local feed
  as `file:///…` of its resolved path, so a user name and a folder layout
  landed in `feed.static_url` and `fetch.final_url` of the `--json-out`
  artifact, in the JSON-LD of the `--html` scorecard, and in the terminal
  summary — three of the six outputs a `try` can produce. Those are exactly the
  files that get attached to a ticket or emailed to a vendor. A local feed is
  now recorded by its file name only, the way `try --batch` and
  `scorecard retest` already record one; the resolved path stays in the scratch
  key, which is never published, so two feeds that share a name still cannot
  overwrite each other's download. `tests/test_adhoc.py` now runs a `try` with
  every output flag and searches all six for the path, its `file://` form and
  its containing folder. Schema.org `isBasedOn` is omitted rather than filled
  with a file name, since only a fetchable link belongs in a URL slot
  ([#398](https://github.com/ChelseaKR/gtfs-scorecard/issues/398)).
- **A Pages platform blip cost a whole publish cycle, twice in six days
  (2026-09-13).** Neither loss came from anything this repository produced. Run
  34245244731 (2026-09-08) uploaded all 204,351,632 bytes of the site artifact
  and then failed on `Failed to FinalizeArtifact: ... (403) Forbidden`; run
  34461157937 (2026-09-10) read `Current status: updating_pages` from a healthy
  backend for the full 10 minutes `actions/deploy-pages` defaults to and then
  *canceled its own deployment* (`Timeout reached, aborting!`). Both were
  Intraday refresh deploys, so in both the refreshed data reached S3 and the
  live site kept serving the previous generation until the next cycle three
  hours later, with a red scheduled run to read. The upload is now attempted
  twice — the first attempt tolerates its own failure so the second can run, and
  the second carries no `continue-on-error`, so two failures still fail the job
  — and the deploy waits 20 minutes, above the action's default and inside the
  job's own 30-minute bound. `test_pages_deploy_resilience.py` holds that shape:
  exactly one tolerated failure, a retry tied to the first attempt's outcome
  that can itself fail, and a wait that stays shorter than the job containing
  it.
- **The delivery-breach rule could not read the type DynamoDB returns, so no
  paid order has ever been reported as owing a refund (2026-09-13).**
  `/bundle/` promises delivery within two business days "or the purchase is
  refunded". `common.bundle_row` writes `deliver_by_epoch` as an `int`; boto3's
  DynamoDB resource stores that as `{"N": "..."}` and hands it back as a
  `decimal.Decimal`, for which `isinstance(value, int | float)` is `False`.
  `deadline.is_breached` and `deadline.days_late` were written exactly that
  way, so every real row read as one that had made no promise:
  `deadline_breached` could never fire, the reconciler's issue title could
  never escalate to `REFUND DUE`, and `scorecard program-refunds` printed "no
  orders past the promise" however many there were. Every test passed, because
  the table fakes hand back the Python object they were given. Both readers now
  go through one `deadline.promised_epoch`, which takes any shape the field can
  arrive as and refuses `bool` (an `int`, and `True` would breach on sight).
- **The refund report named a day the buyer was never told (2026-09-13).**
  `deadline_epoch` is the last second of the promised day in
  America/Los_Angeles, which is the following morning in UTC, and
  `program_refunds` read it back with `.date()` in UTC — so an order the buyer
  was told was due Wednesday 16 September printed as "promised by 2026-09-17"
  on the one document that settles whether that promise was kept. It now reads
  back through `deadline.promised_day`, in the promise's own zone.
- **The documented baseline example pinned a floating major, and it had `main`
  red since it merged (2026-09-09).** `docs/ci-action.md`'s "Comparing against
  a baseline" snippet read `uses: ChelseaKR/gtfs-scorecard@v1`. That section
  arrived on a branch cut 28 minutes before the gate forbidding the floating
  form landed, so it carried the older convention past a check that did not yet
  exist when it was written. From the merge onward, three tests in
  `pipeline/tests/test_documented_action_ref.py` failed on `main`
  (`test_no_public_example_names_a_floating_major`,
  `test_every_documented_ref_agrees`,
  `test_the_documented_pin_has_a_changelog_entry`), and because the branch
  protection here requires branches to be current with `main`, every open pull
  request inherited the failure with nothing wrong in its own diff. Measured on
  unmodified `main`: 3 failed, 4 passed on that file; with the pin corrected,
  7 passed. The pin is `v1.4.0` and not the higher `1.5.0`, which has a
  changelog section dated 2026-08-18 and no tag: it would satisfy the
  changelog check and fail `test_the_documented_pin_is_a_tag_that_exists`.
  The other three examples in the file were already pinned; only this one
  was not.

- **The weekly history secret scan could not fail on a credential that had
  been revoked (2026-09-06).** `trufflehog.yml` ran `--results=verified`,
  which reports a finding only when TruffleHog presents the credential to the
  provider and the provider says it is live. A credential that leaked and was
  then revoked answers "no", so it is filed under `unverified` and never under
  `verified` -- and revocation is the normal end state of a real incident.
  A sweep whose whole purpose is to find what was committed and later taken
  back out therefore could not fail on the one case it exists for, and went
  green for it every week. Measured on a throwaway clone with a real-shaped
  AWS key planted in one commit and deleted in the next (present in history,
  absent at HEAD, both confirmed first; the key was deliberately not AWS's
  documented example, which is filtered under every tier): `--only-verified`,
  `--results=verified` and `--results=verified,unknown` all exited 0 reporting
  nothing, and `--results=verified,unknown,unverified` exited 183.

  The job now runs two lanes over the full history. Lane 1 reports every tier
  with `Lob,URI,AWSSessionKey,AzureSasToken,RailwayApp` excluded; lane 2 is the
  previous gate unchanged -- verified results, every detector but Lob, over
  every path -- under `if: ${{ !cancelled() }}`. The pair is a strict superset
  of what the job checked before, which is what makes lane 1's four extra
  exclusions free.

  Those four are excluded because re-scanning all 931 commits of `main` under
  the widened tier reported 34 unverified findings and no verified ones, and
  every one is somebody else's fact or a synthetic fixture: 31 are presigned
  download URLs recorded verbatim as `fetch.final_url` provenance under
  `data/artifacts/` when the pipeline fetched a public feed from Japan's
  open-data portals (`AWSAccessKeyId=ASIA...` on S3, `sig=...` on Azure Blob
  with SAS windows as short as two minutes, plus feed UUIDs RailwayApp reads as
  tokens), and 3 are synthetic `example.org` DSNs in `pipeline/tests/`. Path
  exclusion was rejected again, on ADR 0044's reasoning.

  Neither step had a `version:` input. That input selects the image that scans
  (`ghcr.io/trufflesecurity/trufflehog:${VERSION}`) and defaults to `latest`,
  so the `uses:` SHA pinned only the wrapper: the gate was pinned at v3.95.8
  and running whatever upstream had published most recently. The ref is
  resolved **forward** to v3.97.1 and both lanes pin `version: "3.97.1"`, so
  nothing is downgraded.

  `pipeline/tests/test_trufflehog_workflow.py` holds the tier contract, the
  pin contract, `fetch-depth: 0`, the scan root, and the property that every
  detector lane 1 excludes stays armed in lane 2. Run against the pre-change
  workflow it fails four of its six assertions. Rationale and the full finding
  table: `docs/decisions/0053-secret-scan-reports-every-result-tier.md`;
  the SEC-19 declaration is updated in `docs/standards-conformance-gaps.md`.

- **A connection reset while downloading a scanner failed a required check
  before anything was scanned (2026-09-11).** `security.yml` fetches the
  gitleaks release and `container-scan.yml` fetches the validator jar with
  `curl --retry 3`, and curl retries only what it counts as transient: a
  timeout, an FTP 4xx, or HTTP 408, 429, 500, 502, 503 or 504. A TLS
  connection reset (exit 35) is none of those. On PR #395 that failed
  `Secret scan (gitleaks)`, one of the 15 required checks on `main`, on the
  first attempt and before gitleaks ran, so a merge would have waited on a
  manual re-run. All three `curl --retry` commands in `.github/workflows/`
  (the third is `otp-qa.yml`'s feed download) now also pass
  `--retry-all-errors`, and `test_workflow_download_retry.py` holds that for
  every workflow.

### Removed

- **The committed `web/dataset.csv`, a frozen 2026-07-10 copy.** Data commits
  stopped at the S3 cutover (ADR 0002, ADR 0030); since then `render-site`
  writes `dataset.csv` in the Pages, a11y and e2e jobs from the S3 artifacts,
  and the deployed file is current (2,477 rows dated 2026-10-02 on
  2026-10-01). The repository copy still listed 1,128 rows, the retired `mta`
  Metro-North record, and NJ Transit's bare "Bus" and "Rail" names, so it
  misled anyone who read the checkout as the dataset. Nothing reads it from a
  checkout: the dataset release reads the Pages artifact or the deployed
  site, and the tests render into a temporary root. It is now ignored so a
  local render does not add it back.

### Added

- **Coverage for the delivery pipeline behind `/bundle/`, measured rather than
  asserted (2026-09-13).** The purchase page is well covered; the machinery
  that has to turn a payment into an archive was not covered to the same
  standard, and that is where the money goes. Each behavior was measured by
  sabotaging the property and running the suite, which found four things no
  test could see: the breach rule's blindness to DynamoDB's number type and the
  refund report's off-by-a-day date (both in Fixed above); an entitlement row
  carrying nobody's email address, which would have granted its cap to whoever
  asked and cost a Stripe call to settle; and three `scan` loops — the
  reconciler's, the entitlement read's and the weekly refresh's — none of which
  had ever been made to follow a `LastEvaluatedKey`, so a bundles table past one
  DynamoDB page would have silently stopped reporting undelivered orders,
  refused real buyers, and stopped refreshing paying subscribers.
  New tests also pin the ambiguous dispatch failure (a socket that timed out
  after GitHub queued the run: one capability row, one claim, one archive key,
  one run group, one unmoved promise), that a subscription refresh writes no
  `deliver_by_epoch` and so cannot breach a date nobody quoted it, that an
  agency id refused by the character rule is named to the buyer and leaves the
  checkout unclaimed so the same one can be corrected and resent, and the two
  legs that carry the promised date into the buyer's delivery email — the
  workflow step and the email body — neither of which had been checked at all.
- **The table fake now evaluates what it is asked, not just what it holds
  (2026-09-13).** `FakeTable.scan` ignored `FilterExpression` and returned every
  row in one page, so the DynamoDB-side filter in
  `setup_handler._purchase_rows` was unexaminable: narrowing it to `session#`
  alone — which in production stops a refresh ever finding a bundle recorded
  only by the webhook, the exact case the entitlement rule exists to serve —
  left all 169 tests green. The fake now evaluates the filter (the condition
  parser grew `begins_with`) and can page, and that one repair turned nine
  existing tests into checks of the filter they had always been about.
- **A contract for `/bundle/plan.json`, and checks that read what the page
  actually renders (2026-09-12).** `/bundle/` started taking real money the day
  the payment rail was turned on, and the only gate with new exposure was the
  `axe` accessibility scan. `web/src/bundle.js` builds the price lines and the
  "Buy through Stripe" controls client-side out of `web/bundle/plan.json`, so
  the served HTML carries no price and no link, and nothing static can see a
  malformed plan. A `null` `checkout_url`, a test-mode Payment Link, an
  interval on a one-off bundle, a fifth product nothing on Stripe backs, or
  `paymentsAvailable: true` over any of those, all shipped green on the one
  page that charges a card.

  `web/schemas/program-bundle-plan.schema.json` closes the document: exactly
  the four product keys `bundle_25`, `bundle_100`, `refresh_mo` and
  `refresh_yr`; `interval` pinned to `null`, `"month"` and `"year"` per key so
  a swap cannot advertise a cadence the Stripe price does not charge;
  `checkout_url` restricted to a `https://buy.stripe.com/` Payment Link that is
  not a test-mode one; and a conditional making `paymentsAvailable: true` a
  claim about every product, each of which must then carry a numeric price and
  a non-null link. It uses no `format` keyword, and a test keeps it that way:
  `format` is an annotation unless the validator was built with a
  `format_checker`, and a contract that looks enforced and is not is worse than
  none. The live file validates unchanged.

  The prices stay hand-written in three places — the table in
  `docs/program-plan.md`, the cents constants in `scripts/stripe-setup.sh`, and
  the dollars in `plan.json` — and their *agreement* is what is gated, in
  `pipeline/tests/test_bundle_plan_contract.py`. None of the three is
  downstream of another; the authoritative price lives in the Stripe account,
  which no offline gate can read. Deriving one from another would delete the
  transcription error the check exists to catch, and would empty the document's
  own argument, which is the rule `docs/lint-complexity-ratchet.md` already
  sets for a hand-maintained number carrying a human justification. The cents
  constant is bound to a product through the `prices create` line that spends
  it, so pointing `BUNDLE_25_CENTS` at the 100-agency price is a disagreement
  the check can see, and each of the three readers asserts it found all four
  keys before anything is compared.

  `pipeline/tests/e2e/test_bundle_checkout.py` asserts the rendered DOM in all
  three states the renderer has: four buy controls with `buy.stripe.com` hrefs
  and each card printing its own plan's price when payments are on; four cards
  reading "Not yet available" and no buy control when they are off; and no card
  at all, under an announced error, when the plan cannot be read. Expectations
  are read from the same `plan.json` the page reads, so a price change moves
  the page and the test together.

  `site-budgets.json` now lists `bundle/index.html` and
  `bundle/setup/index.html` as `required` pages. Both were covered only by the
  `**/index.html` pattern at 3,407,872 bytes, a ceiling over three hundred
  times their size that matches whatever files happen to be present — so a
  deploy that dropped the page taking the money, or the page Stripe redirects
  the buyer to afterwards, passed every gate in the repository. A missing
  `required` page exits 2 and always blocks.

  `/bundle/` was deliberately **not** added to `lighthouserc.routes.json`;
  `docs/follow-ups.md` records why and what would change the answer.

- **`scorecard retest`: check a new export against an evidence packet
  (#366).** `scorecard retest PACKET FEED --country CC` scores the feed the
  way `scorecard try` does and reports each packet finding as cleared, still
  present, or not comparable, in a record carrying both feed hashes and both
  producer contracts (`--json-out`, `--markdown-out`). Exit 0 when every
  finding is cleared, 1 when any is still present, 2 when it could not judge.
  The packet is validated before anything is fetched. A different rubric,
  scoring profile, validator or reader archive profile makes every finding not
  comparable; a category the retest did not measure makes only its own
  finding not comparable.

  Building it found the packet's acceptance test passing on unchanged bytes.
  Over the committed `data/artifacts` snapshot (2,496 packets, 7,412 work
  items), 8 work items name a notice raised with a count of 0, such as "0 of
  0 stops don't say whether a wheelchair user can board there", and
  `acceptance_test_passes` compared that count with the expected 0 and
  passed. It now requires the notice to be absent, which is what the packet's
  own method text says. The Action input and the closure receipt are not
  part of this change.

- **Five more MCP tools, and three things they refuse to say (2026-09-06).**
  `scorecard-mcp` exposed search, one scorecard, and coverage stats; the
  question `docs/mcp.md` opens with — *"why did my grade drop and what do I tell
  my vendor"* — needed history, the fix knowledge base, and packets, so
  `get_history`, `explain_finding`, `get_rollup`, `get_evidence_packet` and
  `coverage_for` are added. Still read-only, still stdlib-only, still no
  language model anywhere in the server. The refusals are carried in the
  payloads rather than in the docs, because an assistant paraphrases what it is
  handed and a caveat that is not in the data does not survive the paraphrase:
  `get_history` marks every measurement-contract boundary and makes no change
  claim across one, returning a stated reason rather than an empty change list
  so "nothing moved" cannot be read off a refusal; `explain_finding` returns the
  rule link alone for a code with no written recipe, deliberately not the
  generated fallback wording that is honest beside a real count on a scorecard
  page but would be a made-up sentence handed to an assistant as knowledge, and
  an unrecognized producing tool gets no guidance and a list of the keys that
  are recognized rather than the nearest vendor's name; and `coverage_for`
  reports an untracked place as not covered rather than as zero feeds, because
  "this scorecard tracks nothing here" and "there is nothing here" are different
  statements. Every response is bounded and says so (`returned`, `available`,
  `truncated`). `call_tool` now dispatches through a table, and a test asserts
  that table and the advertised `TOOLS` name the same set. Closes #369.

- **Workspace history: `scorecard try --history DIR` and `scorecard trend`
  (#362).** A feed that is not in the public registry can now keep a private
  history. Each `try --history` run appends one record to
  `DIR/<feed>/history.jsonl`, counts and codes only, in the published
  `workspace-history.schema.json` shape, and `scorecard trend --history DIR`
  renders it as text, Markdown or a self-contained HTML file, with the alerts
  `scorecard alerts` would raise for a registered feed. Both call one
  function, `alerts.feed_alert_items`, which `build_digest` now uses for every
  registered feed, so the two cannot drift apart. A record measured
  differently from the one before it is shown as a boundary and never
  compared, a line the history cannot read is skipped and named, and a run is
  refused rather than added to a folder that already holds a different feed.
  The Action gains a `history-path` input on `main`; it is not in `v1.4.0`.
  `--history` records one feed, so `try --batch` refuses it alongside the
  other single-feed options. That refusal is added here rather than with the
  batch verb because the two landed in the same week and neither list could
  name a flag the other branch had not merged yet: measured on the merge of
  the two, `try --batch … --history DIR` was accepted and wrote no history at
  all, and no test failed.

- **Program report bundle, built and not launched (2026-09-01).** The
  program tier the sustainability plan allows (gtfs-scorecard-plans/07:
  agency-facing stays free; only tools for the people who manage many
  agencies may carry a price) now exists as code, behind a gate that is
  closed. `scorecard bundle` renders one program's branded board reports for
  a cohort of up to 100 agencies as one archive with a manifest that names
  every id asked for and what happened to it; `report-bundle.yml` is the
  on-demand fulfillment; `infra/program-bundle` (written, not applied) is the
  post-checkout form, the capability download route, the Stripe webhook, and
  the weekly refresh, with plan-failing preconditions that keep
  `payments_enabled` at "0" until the Stripe configuration is complete;
  `/bundle/` and `/bundle/setup/` are unlinked, `noindex`, out of the
  sitemap, and read every price from `web/bundle/plan.json`, which says
  `paymentsAvailable: false`. ADR 0049 records the decision: a checkout is
  the "named user at the table" the plan required before building this
  tier. The runbook and the day-90 gate are in `docs/program-plan.md`.

- **`scorecard explain`: the arithmetic behind a published grade (#364).** A
  reader who wants to contest a score can now see every step that produced it
  rather than reading `score.py`. `scorecard explain ARTIFACT
  [--format text|markdown|json]` reads one artifact and prints each category's
  published score, the line items behind it, the rubric weight and the weight
  actually applied after renormalization, each category's contribution, the
  total, the published rounding, and the grade band edges. It is pure: no
  fetch, no rescoring, and no published value changes.

  Two refusals rather than approximations. An artifact from a rubric version
  this build has no constants for is refused with exit 2 instead of being
  scored with today's constants, and a leftover the trail cannot attribute to
  a documented cause is printed as `unexplained` instead of being rounded
  away. Exit 2 also covers an unreadable file, keeping "could not judge"
  distinct from a real disagreement.

  Writing it measured something worth recording. Over the 2,166 rubric-1.3
  artifacts in `data/artifacts` carrying a measured category, 36 (1.66%) have
  an `overall.score` that cannot be reproduced by applying the published
  weights to the published category scores: the pipeline weights the unrounded
  category scores while the artifact publishes them rounded to one decimal.
  None of those 36 crosses a grade band. Counting the 320 artifacts still on
  rubric 1.1 as well, the figure is 45 of 2,494, and one of those does cross a
  band — `cape-ann-transportation-authority-cata-447` publishes 80.0 and a B
  where the published category scores give 79.9, a C. `explain` reports the
  gap wherever it occurs and names the cause; whether the overall should
  instead be derived from the published category scores is a scoring decision
  and is not taken here.

- **14 French feed records from the rentrée recheck pass (2026-09-01).** The
  2026-08-30 exhaustion left 100 candidates excluded only for short
  calendars. Two days later, fourteen had refreshed past the 60-day gate and
  passed the same license, identity, validator, and calendar path — SETRAM
  (Le Mans bus and tramway) and Linead (Dreux) among them, plus five Tarn
  networks from the Gaillac-Graulhet agglomeration. Saint-Sulpice-la-Pointe
  went from zero days of remaining service to 304 across those two days,
  which is the recheck queue doing its job. Dataset-slug matching joined the
  pool dedupe so tracked datasets whose portal resource URL rotated are
  excluded mechanically. Seventy-eight candidates remain queued on short
  calendars as September exports land; the registry moves to 2,275 records
  and the European sample to 618. The pass log is in `docs/feeds.md`.

- **`scorecard try --batch`: score a CSV of untracked feeds into a private
  cohort rollup (#363).** `scorecard try --batch feeds.csv --out DIR` scores
  each row the way `scorecard try` scores one feed, writes each scorecard as
  JSON and HTML, and writes one rollup as Markdown, HTML and CSV: every feed
  in CSV order, the feeds whose service ends within 30 days or has ended, the
  fixes shared across the cohort (counted by the published rollup's own
  function, now `rollups.count_shared_fixes`), and the campaign worklists,
  which omit grades. The CSV contract is published at
  `/schemas/batch-feeds.schema.json` and is checked before anything is
  fetched. A feed that cannot be fetched or read is a row with its reason,
  never a grade, and makes the run exit non-zero only with `--strict`. A
  local feed is recorded by file name only, and the same CSV with the same
  `--date` gives byte-identical files. Nothing is published and nothing
  enters the registry.

- **76 reviewed French feed records from a second National Access Point
  exhaustion pass (2026-08-30).** Five weeks after the July exhaustion, the
  transport.data.gouv.fr API snapshot yielded 206 still-untracked datasets
  under Licence Ouverte 2.0 or ODbL. Every admission passed the same gates as
  the first pass: portal license and named legal-owner attribution recorded as
  reuse evidence, identity review against the tracked registry, the pinned
  canonical MobilityData validator and complete scorecard path, and at least
  60 days of effective service. The pass adds records in twelve metropolitan
  regions plus Guadeloupe, Martinique, and La Réunion, 43 of them with
  official keyless GTFS-Realtime endpoints, and admits Naolib
  (Nantes Métropole tramway/bus/ferry) as the first French record on the
  bounded large-feed tier — its `stop_times.txt` expands past the standard
  512 MiB per-entry cap, and it completed a full local score under the raised
  limits (B, 83 days of service). The exclusion ledger (100 near-expiry
  candidates awaiting the September rentrée refresh, eight regional
  aggregates, seven alternate publications, six tracked datasets on rotated
  resource URLs, five unreachable producer hosts, two 9999-12-31 calendars
  that overflow the freshness date arithmetic, and the "Licence mobilités"
  holdouts including Île-de-France Mobilités and TCL Lyon) is recorded in
  `docs/feeds.md`. The European registry sample moves to 604 records; France
  is now about 56% of it, further above the European beta gate's 40%
  largest-country ceiling, which that gate continues to report honestly as
  unmet.

- **An OpenAPI 3.1 description of the static read API (part of #370).**
  `web/api/v1/openapi.yaml`, which `pages.yml` already copies to
  `/api/v1/openapi.yaml` with the rest of `web/`, describes 51 paths: the 46
  in `docs/api.md`'s two endpoint tables and the 5 its prose names. Each is a
  `GET` of a static file. The 9 operations with a published JSON Schema
  reference it; the rest say only that the response is a JSON object and leave
  `docs/api.md` as the contract for their fields, rather than carrying a schema
  written for the occasion. The one server entry is relative, so a fork's copy
  describes the fork.

  Nothing generates the file, so `tests/test_openapi_contract.py` is what keeps
  it true. It checks the document against the official OpenAPI 3.1
  meta-schema, vendored and pinned by digest, and holds it to `docs/api.md` in
  both directions with a floor under each. It resolves 45 of the 51 paths to a
  file in the golden site and names why the other 6 cannot be there, a list
  that must equal the unresolved set. It also validates each schema-backed
  path's golden file against the schema the description names, so a reference
  to the wrong schema fails. The PyPI and npm clients #370 also asks for need a
  publishing credential and are not part of this change.

  Writing it corrected two places where `docs/api.md` put a path under the
  wrong base. `catalog.json` and `catalog.csv` are served from the site root,
  and their `data/artifacts/` paths return 404. The Atom feed is at
  `/changes/feed.xml`, and the artifact base does not serve it either. The
  schema row now lists all eight published schemas rather than four.

- **`scorecard diff`, and an Action baseline that fails closed
  (2026-09-06).** `scorecard diff OLD NEW` compares any two scorecard
  artifacts — file paths, `https` URLs, or `agency@YYYY-MM-DD` /
  `agency@latest` — and decides whether the pair is the same measurement
  before it reports anything. Two artifacts that disagree on rubric version,
  scoring profile, validator version, reader archive profile, or measured
  category set are different measurements, so the difference between them is
  not a statement about the feed: the command says `NOT COMPARABLE`, names
  the field, and its JSON carries no `overall` and no `findings` object at
  all, because an empty findings object reads as "nothing changed". A field an
  artifact does not state is not read as agreement. Exit codes are `0` no
  regression, `1` regressed, `2` not comparable, and `3` an operand could not
  be read — `3` kept apart because "I never got one of them" is not a verdict
  about two artifacts, and a gate that files a broken input under the feed's
  methodology is reporting a fabricated cause. The Marketplace Action gains
  `baseline` and `fail-on-regression` inputs plus `comparable` and
  `regressed` outputs; an unreadable baseline fails the build whatever
  `fail-on-regression` says, and a non-comparable pair fails a regression gate
  rather than passing it. Alongside it, `feeddiff.diff_artifacts` no longer
  reports a finding as *cleared* when the category it lived in simply stopped
  being measured; those are listed as not measured, because nobody looked at
  them, which is not the same as their being fixed. Closes #361.

- **SARIF output, and a refused feed that does not look clean in it
  (2026-09-06).** `scorecard try --sarif out.sarif` writes the validator's
  notices as SARIF 2.1.0, and the Action gains `sarif` and `sarif-base` inputs
  plus a `sarif` output, so a maintainer who keeps GTFS in git sees each notice
  as a code-scanning alert annotated on the line in `stops.txt` or `trips.txt`.
  Rule metadata carries the plain-language `what`/`why` the scorecard page shows
  and the `helpUri` from `rule_links.py`, so the Security tab says the same
  thing the site says rather than repeating a rule id. Three deliberate
  properties: one result per notice **code**, carrying the true instance total
  and saying how many of them it could locate, because the validator samples its
  examples and emitting one result per sampled row would publish "5 problems"
  about a code with 23 instances; fingerprints built from the code, file, field
  and first row but **not** the count, so a partly-fixed finding stays the same
  alert instead of resurfacing as a new one; and a feed that could not be read
  writes an `executionSuccessful: false` invocation with the reason attached
  rather than an empty successful run — SARIF has no shape for "I did not run",
  and an empty `results` array renders exactly like a feed with nothing wrong.
  `cli.run_adhoc_detailed` was split out to carry the parsed validator report
  alongside the artifact: the per-notice file and row samples exist only there,
  because `build_artifact` aggregates each code to a count. Closes #368.

### Changed

- **The money page no longer links to a page that does not exist
  (2026-09-01).** `/support/`, `docs/support.md`, `SUPPORT.md`, and the
  README all pointed at `chelseakr.com/consulting/`, which returns 404; the
  consulting offer is withdrawn and every reference to it is gone. The
  featured "Professional help" card on `/support/` is now a free card for the
  board report the site already ships. The GitHub Sponsors tiers are now
  explained on the page and in the docs, each sized to a real cost line from
  the sustainability plan (the static core, the per-request edges, a month of
  on-demand scoring) with the caveat that the money is one pot and the caps
  hold regardless. A Sponsor badge joins the README header. The test that
  asserted the consulting link *present* on every public surface, which is
  how the dead link survived, is replaced by its inverse plus a check that
  every money page reaches the one payment rail that exists. A new
  `links.yml` workflow (lychee) checks the external links on those four
  files on every pull request and weekly, so the next dead link fails a
  build instead of waiting for a reader.

### Fixed

- **The realtime monitor had been killed by its own timeout on every run
  since 2026-09-05, and nothing said so.** `rt-monitor.yml` was given
  `timeout-minutes: 45` by the portfolio-wide job-timeout pass, without that
  number being measured against this job. It has never been achievable: the
  sampling burst walks every configured realtime endpoint in turn, so the run
  grows with the registry, and its own history reads 116.8 minutes at the
  shortest (2026-08-30) and 162.9 at the longest (2026-09-05). Every
  scheduled run since was stopped part-way through `Sample realtime feeds`,
  `Commit observations` was skipped, and no observation was recorded:
  `data/rt-health`'s newest commit is 2026-09-05 and the eleven runs after it
  are eleven of eleven `cancelled`. That conclusion is the reason it went
  unnoticed — GitHub records a job hitting its own bound as `cancelled`, not
  as `timed_out` or `failure`, and a canceled run reads as no verdict rather
  than as a broken one. The bound is now 170 minutes, above every run this
  workflow has recorded and below its own 180-minute cron interval, which is
  the real ceiling because the concurrency group is serial. `Watchdog` now
  asks the same question about the realtime monitor that it already asks
  about the daily run, and both questions now count `cancelled` as an answer.
  The runtime is not flat — 117 to 163 minutes in six days — so the next
  decision is whether to shard the burst or lengthen the cron, and that is
  the owner's.

- **`boxcar`'s published C is withdrawn; the reason it was held back was not
  true of the code it was written beside.** The 2026-09-05 withdrawal left three
  grades standing under `not_yet_corrected`, and `boxcar` was held back on the
  stated ground that its 89 calendar rows make freshness a genuine measurement,
  that `score_feed_content` therefore does not refuse the feed, and that
  withdrawing the C would let the next run publish an A for a feed with no stops,
  no routes and no trips. Checked on 2026-09-06 against the same commit: it does
  refuse. `FeedDates.has_service_content` had already landed four days earlier
  (2026-09-02) and gates freshness on stops and trips, not on calendars — the
  `freshness` docstring names this exact feed as the case it was added for. So no
  run could publish an A here, or anything else; the scoring decision the
  hold-back was waiting on had already shipped, and only the withdrawal was
  outstanding. Because the scorer refuses the archive it writes no artifact, so
  the stale letter would have stood indefinitely — the same permanence the
  nineteen withdrawals were about. What was published is worth naming: the same
  feed scored D (70.0) on 2026-07-10 with 84 stops and 94 trips, and on
  2026-08-06 its tables emptied and the grade went **up**, to C (73.0), because an
  archive with nothing in it gives the deduction rules almost nothing to deduct
  for. Re-fetched from the agency's own URL on 2026-09-06 to confirm the archive
  is still header-only (HTTP 200, 5,544 bytes). `corrections.yaml` carries the
  entry with its evidence, the current pointers and the `index.json` entry are
  removed, and the 23 dated artifacts are kept, so a run that reads a real feed
  here supersedes the withdrawal on its own. A regression test now pins the
  refusal against `boxcar`'s exact archive shape — 89 calendar rows and a valid
  `feed_info` window over header-only tables. The existing refusal test could not
  have caught the false claim: it uses a zip with no GTFS members at all, which
  trips `has_date_tables` and `has_service_content` together and so says nothing
  about the combination that actually reached the public site.

- **`scorecard lint` reported and never said whether it passed.**
  `docs/add-your-agency.md` sends a first-time contributor to
  `uv run scorecard lint --strict` and tells them a green result there means a
  green check on their pull request. There was no green result to see. The two
  advisory kinds, `non_https_url` and `missing_mdb_id`, stand at well over a
  thousand rows across the whole registry, so adding one correct entry printed
  a screenful of tab-separated lines about other people's agencies and then
  exited 0 in silence. The summary that would have explained it went to
  `log.info`, which the CLI does not display, so the only signal was an exit
  status nobody reads. Walked from a clean checkout: every malformed entry the
  document names does fail with exactly the one line it promises, so the failure
  path was already right and only the success path said nothing. The report is
  unchanged and still goes to stdout, one row per issue, so anything parsing it
  is unaffected; the verdict now goes to stderr, naming the counts by kind and
  either `PASSED --strict`, the blocking kinds when it failed, or that a run
  without `--strict` is advisory and not the gate. The walkthrough shows what a
  passing run looks like instead of implying it looks like nothing.

- **"Over the last N days" was a claim about now, from a window that need not
  end now.** Every agency page with a realtime record carries a "Realtime
  reliability" section reading "the realtime feed responded on X% of N checks
  over the last D days". `D` is the span between the oldest and newest recorded
  observation; the page is rebuilt on the intraday cadence whether or not the
  monitor recorded anything. So a monitor that stops leaves the sentence
  standing, on a page dated today, about a window that closed whenever the last
  observation landed. It is not hypothetical: `rt-monitor.yml` recorded nothing
  between 2026-09-05 and 2026-09-08, and this repository's own committed golden
  renders "over the last 9 days" for a record whose newest observation is
  2026-07-01. The window now names the day it ends -- "in the 9 days to
  2026-07-01" -- and the fineprint says the window belongs to the record rather
  than to the build. A single observation is dated instead of being given no
  time reference at all, which is what it had. Naming the end date needs no
  staleness threshold and reads no clock, so it cannot drift and there is no
  judgment in it to get wrong.

- **Nineteen published F grades have been withdrawn, and the site now says so.**
  The refusal that shipped on 2026-09-01 stopped the scorer minting a grade for
  an archive it could not read. It did nothing about the ones already published,
  and it made them permanent: a refused agency writes no artifact, so the daily
  run leaves the old letter exactly where it was and warns into a log. Nineteen
  named transit agencies stayed publicly graded F on feeds nobody had read, and
  twelve of the nineteen are in no registry at all, so no run would ever have
  looked at them again.

  The cause was established per feed rather than assumed. Eleven of the nineteen
  carry the validator's own `invalid_input_files_in_subfolder` notice in their
  published artifact: the archive wraps its GTFS tables in a folder and the
  reader looked at the top level. Several of those are healthy feeds.
  `santa-clarita-transit` was graded F on an archive holding 364 stops and 898
  trips; `miami-dade-transit-331` on one holding 6,973 stops and 24,285 trips.
  The other eight are archives that really do describe no service, confirmed by
  re-reading the same bytes where the feed is still reachable.

  `corrections.yaml` is the reviewed record: for each withdrawn grade, the
  agency, the snapshot and feed hash it was computed from, what was published,
  the period it was public, the verified cause, the evidence, and what stands in
  its place. Neither outcome is a number. A grade taken back because nothing was
  read is not corrected to a different reading of the same nothing; where the
  feed cannot be read the answer is that it is not measured, and where the
  record is no longer a current listing the scorecard is withdrawn and not
  replaced. A later run that does read the feed supersedes the withdrawal on its
  own and publishes its own measurement.

  Deleting the files would not have held. `publish.reindex` re-derives
  `latest.json` from the newest dated artifact beside it, so a retraction made by
  hand comes back on the next run. The withdrawal is enforced in the pipeline:
  reindex removes the current pointers, keeps the id out of the index, and folds
  it into the same S3 deletion plan retirement already uses, and `publish`
  refuses to write a current pointer for a record the file withdraws. Dated
  artifacts are untouched.

  A new `/corrections/` page carries the public record, linked from
  `/how-to-read/` and documented in `docs/listing-policy.md`. Three more
  published grades carry the same defect and are listed in the same file under
  `not_yet_corrected` with the reason each is held back, so the gate cannot be
  satisfied by narrowing what it looks at. One of them, `boxcar`, needs a
  scoring decision first: its archive has no stops, no routes and no trips, but
  its calendar has 89 real rows, so freshness is a genuine measurement and
  `score_feed_content` does not refuse the feed. The next run would publish an A.

- **Ten workflows canceled the previous commit's CI run on every push to `main`.**
  Each was keyed `<name>-${{ github.ref }}` with `cancel-in-progress: true`. On a pull
  request `github.ref` is `refs/pull/N/merge`, so that cancels superseded runs of the
  same pull request, which is the intent and the saving. On a push it is
  `refs/heads/main` for *every* commit, so two pushes in quick succession shared one
  group and the second canceled the first outright. Flipping `cancel-in-progress` to
  `false` does not fix it and is the trap worth naming: the second run then queues, and a
  third evicts the queued one from the pending slot. Both roads end at a commit on `main`
  whose only check-run is `cancelled`. Two commits reached `main` that way on 2026-09-06.

  What makes it worse than a missing tick is that `cancelled` is *no signal at all* — not
  a pass, not a failure — and it renders in `gh run list` beside real conclusions, so a
  reader reconstructing whether a commit was ever tested gets a confident wrong answer in
  either direction. A push is now grouped by its own `github.sha` and cancels nothing:
  one commit, one verdict. Pull-request cancellation is unchanged.

  Affected: `a11y`, `ci`, `codeql`, `container-scan`, `e2e`, `iac`, `links`,
  `openssf-scorecard`, `security`, `standards-pin`. `codeql` has no `push` trigger today
  (CICD §11e) but carried the same key and is fixed with the rest, so the defect cannot
  come back with the trigger. Fixed-name groups — `artifacts-publish`, `pages`,
  `rt-monitor` and the other publish serializers — are deliberately untouched: queueing is
  the point of those. `tests/test_workflow_concurrency.py` holds the rule, and was checked
  by putting the defect back and watching it fail.

- **A stops.txt with classic-Mac line endings read as a feed describing no
  service.** `gtfs._has_data_row` decides `FeedDates.has_service_content`, the
  flag that says whether an archive describes any service at all, and it read
  the table as raw bytes. Iterating bytes splits on `\n` only, so a table whose
  rows end in a bare carriage return is one long line: the header consumed the
  whole file, nothing was left to be a data row, and an archive carrying stops
  published `has_service_content: false`. It now decodes through a
  `TextIOWrapper` with `encoding="utf-8-sig"` and `newline=""`, the same
  decoding `_read_table` and `iter_table_rows` already use, so CR, LF and CRLF
  all split into rows and a UTF-8 BOM is stripped rather than counted as
  content. Reported and fixed by @ghzhost in #336; the regression test is the
  carriage-return case, with the BOM cases kept and labeled as passing either
  way.

- **Six more places where an absence was published as a number.** The same
  defect as the validator-report fix below, found in six other measurements the
  site publishes. In each one a value that means "we could not measure this"
  was written where a measured value goes, so a reader cannot tell the two
  apart. None of them invented a new vocabulary: every fix reuses the
  not-measured convention the project already has.

  - **A realtime fetch that failed inside our own fetcher was published as the
    agency's outage.** `rt.fetch_sample` caught every exception into
    `ok=False`, and that flag is not neutral: it becomes an ERROR finding on the
    agency's page, a deduction from their realtime score, and a "down" reading
    in the uptime record `/realtime/` publishes. Our SSRF guard refusing a URL,
    and any unexpected exception in our own code, were published under an
    agency's name as "your feed is down". `rt.measures_the_endpoint` now decides
    whose failure it was. A `requests` failure, `UnresolvableHostError` (which
    `net.py` already classifies as an origin availability failure) and a body
    that is not a parseable GTFS-Realtime protobuf remain the agency's outage.
    Everything else marks the sample not measured; the feed kind drops out of
    reachability and the rest renormalize, and a window with nothing measurable
    in it publishes no realtime category and records no uptime observation. A
    configured feed kind with no sample record at all keeps its deliberate
    fail-closed reading.

  - **A feed with no trips was failing the NTD shapes check rather than
    unmeasurable by it.** `assess_shapes_readiness` answered `not_ready` when
    `trips.txt` has no rows, while its own detail line beside it said the
    coverage could not be checked. The prose was right and the status was not: a
    stops-only feed sat in the failing bucket of `pct_ready` on every NTD rollup
    and wore a "Not ready" badge. `NOT_CHECKED` already existed for exactly
    this — with a rendered label, a badge class, and a deliberate absence from
    `_RANK`, where membership is what "we measured it" means — and is now used.

  - **A recommendation check that crashed read as a clean bill of health.**
    `recommend._safe` returned `[]` for a crash, which is the value a check
    returns when it ran and found nothing to suggest. An accessibility audit
    that died on a malformed table published the same page as a feed with no
    accessibility gaps at all. The sandbox stays — one broken table must not
    cost an agency its score — but `_safe` now returns `None`, the artifact
    carries `recommendations_not_measured` when a check could not run, and both
    renderers say so instead of falling silent.

  - **A liveness record that says nothing was counted as a healthy feed.**
    `refresh_success_record` read `int(record.get("consecutive_failures") or 0)`,
    so a record missing the field, or carrying null, or carrying anything that
    is not a count, read as a zero-failure record and joined the numerator of
    the public uptime figure on `/status/` and in `api/v1/status.json`. Only a
    non-negative int is a streak now; the rest are reported under a new
    `not_measured` field and leave the share's denominator, and the page names
    the denominator it used.

  - **A ridership impact with no weighted trips published a 0.0% expired
    share.** `expired_trips_pct` returned 0.0 on a zero denominator, one line
    above `weighted_average_score`, which returns `None` on the same
    denominator. 0.0% reads as the best possible answer — none of these trips
    ride on an expired feed — where the truth was that there were no trips to
    take a share of. Both are absent together now.

  - **An empty findings corpus reported 100% plain-language coverage.**
    `plain_language_coverage` returned 100.0 for a share with no denominator and
    called it vacuously fully covered. 100.0 is the number a fully curated
    corpus earns, and `scorecard coverage --save` writes this figure to
    `coverage-baseline.json` as the bar every later week is measured against, so
    the first real reading would land as a drop from a number nobody took. Both
    shares are `None` when there is nothing to divide by, `--save` refuses to
    overwrite a real baseline with an unmeasured one, and the regression check
    reports nothing when either side has no reading.

- **The release-tag ruleset locked everyone out, including the owner.**
  `.github/rulesets/tags.json` shipped with `"bypass_actors": []` while
  `.github/rulesets/main.json`, in the same directory, carried the repository-admin
  bypass. An empty list is not a stricter version of the rule; it is a different one.
  Applied, nobody can move or delete a tag matching `refs/tags/v*.*.*` — not the owner,
  not with an admin token, not from the web UI. That is live rather than theoretical here:
  `v1.4.0` matches the pattern and points at a 2026-07-25 commit `main` has since left
  hundreds of commits behind, so a mistagged release has no remedy short of burning the
  version number or opening a support ticket. The floating `v1` tag is unaffected either
  way — the glob needs two literal dots and never matched it. `tags.json` now carries the
  same admin bypass `main.json` has, ADR 0033 records the correction, and
  `pipeline/tests/test_ruleset_bypass.py` fails the build if either file loses its bypass
  or if the two stop agreeing. **The committed file is not the live ruleset:** applying it
  is `gh api repos/ChelseaKR/gtfs-scorecard/rulesets/{id} -X PUT`, an owner action, the
  same as for `main.json`'s required-checks list.

- **The scoring path no longer loads `stop_times.txt` into memory, which is
  what killed the OVapi Netherlands shard for three weeks.** The
  `score (ovapi-netherlands)` job had been dying with "The runner has received
  a shutdown signal" since 2026-08-07, after the validator had already
  succeeded and the JVM had already exited. With no JVM on the box, memory
  climbed from about 2 GB to 15.9 GB in roughly 45 seconds, swap filled,
  available memory reached 88 MB, and the runner was killed. Disk was flat at
  86 GB free the whole time.

  The trigger was the whole-table reader's per-table cap, and specifically the
  side of it the feed landed on. `MAX_MEMBER_BYTES` is 1 GiB: above it a table
  is skipped, below it the table is read into `list[dict[str, str]]`. OVapi's
  `stop_times.txt` is 1,011,976,627 bytes — 62 MB **under** the cap — and
  17,099,889 rows. Measured on the live archive, a row of that table costs 754
  bytes as a Python dict, so reading it whole comes to about 12.9 GB on a 15.6
  GiB runner. Every earlier export had been *over* the cap and was therefore
  skipped; the feed oscillates across the line, and the day it came in under,
  the shard died. A bigger feed was safer.

  So the fix is not a different number. Bytes on disk do not predict bytes in
  memory, the multiplier moves with row width, and any fixed byte cap is a
  cliff a feed can cross between exports. Lowering it would only skip more
  tables, which buys safety by measuring less. Both whole-table consumers of
  `stop_times.txt` on the daily scoring path now stream it instead, because
  what each one takes from the table is a bounded aggregate rather than the
  table: `routability` folds it into the trips with at least two serviced
  locations plus the served stop and location-group ids (855 thousand trips and
  57 thousand stops on OVapi, against 17 million rows), and `ferry_profile`
  folds it into the stop ids the ferry trips call at — and, being handed a lazy
  reader, returns without opening the table at all for a feed with no ferry
  route. `iter_table_rows` now accepts `max_member_bytes=None` for exactly this
  case: the cap is not lowered, it is inapplicable, because there is no whole
  table in memory for it to bound. Archive-shape safety — entry count,
  compression ratio, per-entry and whole-archive size — was always enforced in
  `fetch.py` before any reader opens the bytes, and remains the real zip-bomb
  guard and the ceiling on how much there can be to stream.

  `MAX_MEMBER_BYTES` itself is unchanged and still governs every table read
  whole, including these two modules' reads of `trips.txt` and `stops.txt`. If
  one of those trips it, routability still publishes `measured: false` with
  reason `table_too_large`; an unread table never reaches the artifact as a
  count of zero.

  Both checks now run to completion on the live OVapi archive in 68.6 seconds
  at a peak of 1.38 GB resident — against roughly 13 GB and a killed runner —
  and report what three weeks of shutdown signals could not: 854,910 trips, 35
  of them with fewer than two stops, 58,953 boardable stops, 1,981 of them
  served by no trip, and a ferry profile over 11,532 ferry trips.

  **This changes published output for four feeds, and no grade.** OVapi
  Netherlands, the Swiss national timetable, gtfs.de local transit and Carris
  Metropolitana have all been publishing `routability: {"measured": false,
  "reason": "table_too_large"}` and no `ferry_profile`. They will now publish
  real routability counts, and a ferry profile where the feed has ferry routes.
  Both blocks are zero-deduction, so no category score, overall score, grade,
  or conformance verdict moves for any feed. Output for feeds under the cap is
  byte-identical: verified by running the old and new readers over a
  300-feed synthetic corpus covering flex location groups, the GeoJSON
  `location_id` header typo, ferry and non-ferry routes, missing and
  header-only tables, and trips with zero, one and many stops.

  `gtfs.py` also logs any table of 64 MiB or more, with its uncompressed size
  and whether it was read whole, streamed, or skipped. The three-week diagnosis
  needed an instrumented re-run to learn which table was being read and how big
  it was; the next incident carries that evidence in its own log.

- **A validator report nobody could read is no longer scored as a clean feed.**
  The upward twin of the fabricated F above, and the one that lasted longer,
  because a flattering number invites no complaint. `ValidationReport` had one
  shape for "the validator found nothing wrong" and the same shape for "there
  was no report to read": an empty list of notices. Correctness starts at 100
  and deducts per notice, so the second case scored `Correctness 100.0 / 100`
  and published "The validator found no problems in this feed. That is rare and
  worth celebrating." about a feed whose report had never been read.

  Four payloads reached that sentence through `validate.parse_report_data` or
  `vcache._report_from_json`, the only two functions in the package that build a
  `ValidationReport`: an empty JSON object, a dict of an entirely different
  shape, a report truncated after its `summary`, and a report whose `notices`
  were null. Correctness was also the only scored category with no way to say
  "not measured" at all: freshness and rider experience return no category and
  are dropped, realtime is never appended for an agency that publishes none, and
  all three render as "Not yet measured" with no number.

  Both builders now refuse. A gtfs-validator report always carries `notices` as
  a list, empty when the feed is clean, so the list's presence is what separates
  the two cases; a payload without one raises `UnreadableValidatorReportError`,
  a `ValueError` that travels the path a non-zip response body already travels.
  A report with `"notices": []` is a real measurement of a genuinely clean feed
  and still scores 100.

  Where the same report can be obtained another way, the refusal is a miss
  rather than a stop. An unreadable validator-cache entry re-validates, because
  the honest cost of a cache entry we cannot read is one Java run. An unreadable
  hosted report from the Mobility Feed API falls back to a local validator run,
  which is what every other mismatch there already does. Only our own
  `report.json` has no second source, and that one raises: the agency is not
  re-scored that day and the run reports it, which is what "we could not read
  it" looks like from outside.

- **A feed with no stops and no trips is no longer given a letter grade.**
  Reported downstream against the published `gtfs-scorecard@v1.4.0` Action: a
  well-formed zip containing no GTFS files was scored `F (31.3/100)` with
  `Freshness 0.0` and `Rider experience 0.0` beside `Realtime -- not yet
  measured`, and `scorecard try` exited 0, so the Action reported
  `passed=true`.

  Two of those categories printed a floor for a measurement nobody made; the
  third, in the same table, printed the honest thing. A 0.0 says a real feed was
  read and found to leave riders with nothing, and no reader could tell it from
  an archive that had nothing to read. `freshness` now returns no category when
  the archive carries no table that can hold a service date, or describes no
  service at all, and `completeness` returns none when there are no stops and no
  trips.

  Withdrawing those two is necessary but not sufficient, and shipping it alone
  would have been worse than the bug. Correctness starts at 100 and deducts per
  distinct validator notice code, and an empty archive raises very few, so with
  the other two categories gone correctness alone becomes the whole overall and
  every such grade *rises*. Measured against the 2,515 committed artifacts: 22
  published scorecards score a feed with zero stops and zero trips, all 22 would
  have risen and 20 crossed a letter boundary -- `beloit-transit` F to B,
  `boxcar` C to A. Today's F is fabricated and that B is fabricated too.

  So the scorer now refuses. `score_feed_content` raises `UnreadableFeedError`
  when neither feed-content category could be measured, and no scorecard is
  built at all. This is the same refusal a response body that is not a zip
  already gets -- the error subclasses `ValueError` and travels the same path,
  so `scorecard try` reports `could not score <url>: ...` and exits 1 with no
  new handling, and the daily run records the feed as not scored rather than
  publishing a letter for it. One refusal, two causes.

  The rule is deliberately narrow, and both directions are pinned by tests. A
  feed that ships `calendar.txt` with no usable end date is still measured and
  still scores 0 with its finding; an empty-but-present `calendar.txt` is still
  a claim the feed made; and a feed with stops and trips but no calendar at all
  is still graded on its rider experience. Only the total absence of every
  stop and every trip is refused.

  The prose went the same way as the number. `boxcar` published "Service data
  covers the next 365 days" and "0% of stops state wheelchair accessibility"
  about an archive whose `stops.txt` and `trips.txt` hold a header row and
  nothing else (verified against the live feed, not inferred). Freshness read
  that 365 out of a `feed_info.txt` end date, which is a claim about data that
  is not in the archive; with no service to be the end of, the sentence and the
  100.0 were both about nothing, and both are now withheld.

  **The published Action still carries the old behavior.** This fix is
  unreleased. `v1.4.0` and the floating `v1` both point at `d800e0b4`
  (2026-07-25), which predates the refusal, so a workflow on
  `uses: ChelseaKR/gtfs-scorecard@v1` -- the form the README and
  `docs/ci-action.md` recommend -- still scores a well-formed zip with no GTFS
  files as `F (31.3/100)` and still reports `passed=true`. `main` refuses it,
  and `pipeline/tests/test_action_v2.py` pins the composite action's outputs for
  a refused feed as well as the scorer's own refusal. Closing the gap for
  callers is a release, not a code change.

  **Not done here, and it needs an owner decision.** The 22 already-published
  scorecards still carry their old letters. The scorer can no longer refresh
  them -- each daily run now refuses and keeps the last artifact -- and it
  cannot rewrite them either, because publishing "could not be read" in place of
  a grade means `overall` without a `score` or `grade`, which 5 JSON schemas
  require and roughly 17 load-bearing call sites read unguarded. Three of those
  would actively misreport: `web/src/app.js` renders a missing grade as a large
  split-flap **F** (`String(grade || "F")`), `publish._history_entry` would
  abort the whole reindex, and `feeddiff` defaults a missing score to `0.0` and
  would publish a fabricated 73-point regression to Atom subscribers.
  Withdrawing the 22 instead -- removing the current pointers and keeping the
  dated evidence, the way a retired feed is handled today
  (`artifact_lifecycle.MUTABLE_PUBLIC_ARTIFACT_NAMES`) -- is a listing-policy
  call, not a scoring one. Until then the set is named and ratcheted by
  `test_no_new_scorecard_grades_a_feed_with_no_stops_and_no_trips`, which may
  only shrink.

- **The weekly discovery job no longer overwrites a curator's pinned feed
  host.** `city-of-wasco` is tracked on the Caltrans DDS ZIP; its
  `license_note` names that index and its `operating_note` records that the DDS
  packaging is "stale and noncanonical as packaged" and that we track it
  anyway. `scorecard discover --apply` proposed the calitp.org listing the
  catalog holds for the same `mdb_id`, and had no way to see that a person had
  already compared the two. PR #312 was closed on 2026-08-29 for exactly this,
  with `docs/PR-TRIAGE.md` recording that it "reverts a deliberate curatorial
  decision, and in the same diff deletes the paragraph that recorded why".
  Closing the pull request did not change the job, so the next scheduled run
  opened #327 with the same edit, it merged, and `main`'s CI went red on
  2026-09-01 with `test_repo_registry_tracks_calitp_hosting_migration` as the
  only surviving trace of the decision. The URL is restored, and `discover` now
  holds any replacement whose agency notes name the host already tracked
  instead of applying it. Held is not dropped: the report gives them their own
  section, with the note that pinned each one and the URL that was not applied,
  and counts them separately from the replacements it did apply, so the report
  never implies an edit it did not make.

### Changed

- **The structural SEO gate now measures title and description length, and the
  heading outline.** `check_site_seo.py` has been merge-blocking in `a11y.yml`
  and `pages.yml` since it landed, and it checked that a title, a description
  and a canonical were present, unique and self-referencing. It never checked
  how long they were, so 27 generated titles and 9 descriptions were running
  past the length a search result shows without anything noticing: the worst
  title was 91 characters on `/ntd/shapes/`, the worst description 192 on
  `/guide/disappeared-from-trip-planners/`. Nearly all the long titles were
  `/fix/<code>/` pages, where a 17-character site suffix was appended to a
  notice name that was already a full sentence.

  `site-seo.json` now carries `title_length` and `description_length`, and
  `site_shell.fit_seo_title` drops the site suffix instead of the page's own
  name when a title would overrun the bound, so the notice a practitioner is
  scanning for stays legible. Three fix headings and the `/ntd/shapes/` title
  were still too long with the suffix gone and were shortened at the source.
  Eight descriptions were trimmed; every published claim in them was kept and
  none was added, including the scoping words on `/adoption/`, `/data/` and
  `/status/`. `html.heading_level_skipped` reports an outline that jumps a
  level. Headings inside a hidden subtree stay out of it, matching axe.

  The agency-page `Dataset` omission found alongside these was checked and is
  correct: the 173 agency paths without JSON-LD are all retained redirect
  stubs, which should not advertise a dataset they only point at.

- **The plain-language gate now reads every finding the scorecard publishes.**
  `make verify` has run `scripts/check_readability.py` since FIX-08 landed on
  2026-07-02, and it measured `notices.TRANSLATIONS` only. That is one of two
  families of finding copy. The other is written inline at each `Finding(...)`
  site in the scorers themselves, reaches the same paragraph of the same agency
  page, and had never been measured: 40 construction sites, 118 strings, 23 of
  which missed the bars the gate already enforced. The two worst were the
  seasonal-boundary sentence shipped the same week (a 32-word sentence at Flesch
  36.9) and the step-free-route finding a wheelchair user's agency reads.
  `scorecard_pipeline.reader_copy` now enumerates both families, reading the
  `Finding(...)` sites from source rather than from a fixture run, and refuses a
  site whose copy it cannot account for instead of skipping it. Deferred fields
  are printed with their reason. No threshold moved: every breaching string was
  rewritten (ADR 0048).
- **A render failure now says which feed it happened to.** A TypeError in
  `_accessibility_score` took down four pipeline runs over roughly 20 hours, and
  every traceback named the function, the line and the type without naming the
  agency whose artifact was being rendered (#308). `render_site` logs nothing per
  agency, so the diagnosis had to be reasoned backwards from `completeness.py`.
  The per-feed body of the render loop now runs inside a context manager that
  re-raises with the slug attached, so the failure notification carries it. The
  exception is not swallowed: a feed that cannot be rendered still fails the run,
  and whether one bad artifact should abort the whole site render stays a
  separate product call, deliberately not made here.
- **Two controls that read as enforcement can now fail.** The complexity
  register in `docs/lint-complexity-ratchet.md` was maintained by hand and
  drifted twice in seven days (#309); it is now compared with ruff on every run,
  and a failure prints the regenerated table. Its first run found the file's own
  prose still calling `render_site` complexity 54 against a table corrected to
  55 the same day. And the published weight-sensitivity study graded the raw
  weighted average, outside the `publish._validate_published_overall` guard that
  exists to stop exactly that (#310): for a feed renormalizing to 79.96875, which
  publishes as 80.0/B, both perturbations were counted the wrong way round. Every
  letter outside `score.py` now comes from `published_score(...)`, and a
  structural check keeps it that way (ADR 0050).
- **The corpus average now says it excludes the feeds that publish realtime.**
  The cohort rule picks the largest homogeneous measured-category set, which is
  the one without realtime, so 145 of 1,783 comparable feeds sat outside the
  `/pulse/` average, `api/v1/trend.json` and the change lists, and zero of the 24
  agencies linked from `/pulse/` on 2026-08-06 had measured realtime (#248). The
  rule is right; the disclosure was missing, and it pointed against this
  project's reader: an agency that adds a realtime feed disappears from the
  headline number on the day they do it. `/pulse/` and `comparison-policy.md` now
  state it, derived from the comparison block rather than hardcoded, and say a
  feed leaves the average by publishing realtime rather than by getting worse.
  Re-basing the aggregates stays an owner decision on the methodology path
  (ADR 0051).
- **`/ntd/` publishes the reporter denominator, not only the feed one.** The
  page answered "45.0% of 1,125 tracked feeds", over this project's registry,
  and could not answer the question an FTA reviewer asks first: how many
  obligated reporters have nothing discoverable at all (#278). The inverted join
  and its RY2024 snapshot had existed since 2026-08-15, and
  `data/ntd/PROVENANCE.md` recorded that nothing read them. They are now
  published, in reporter units, stating that 1,253 reporters and 1,125 feed
  records are different denominators that are never added, and giving the
  no-discoverable-feed range at both ends (473 to 641) rather than averaging a
  name-based join. A reporter with no discoverable feed is shown as a limit of
  what open catalogs can see, never as a zero and never as a finding about
  that agency. The section publishes nothing at all if the snapshot does not
  declare its unit, if its tiers do not sum to its own denominator, or if it
  cannot say which report year it is from and when it was retrieved -- the fine
  print dates the denominator, and an undated one rendered "Report Year ,
  retrieved " beside counts that were real (ADR 0052).

- **An alert about a seasonal feed now says what its scorecard page says.**
  `metrics.freshness` has read a feed's own calendars since EXP-04 landed on
  2026-07-02: when a feed encodes distinct service periods and its expiry falls
  on one of those boundaries, the page calls it a planned transition and asks
  the agency to publish the next period. The alert stack never read that
  signal. So on the morning after a university system's term ended, its page
  said "confirm your next service period is published" and the email sent the
  same morning said "the schedule stopped covering service 12 day(s) ago. Trip
  planners may have already dropped this agency." The weekly cohort digest told
  a liaison the same feed "expired this week".

  A new `service_periods` module answers that question once for every alert
  surface, from what the published artifact already states, and `alerts` and
  `portfolio_digest` both read it. The daily digest, the subscriber email, the
  webhook payload, and the weekly cohort digest now describe a planned boundary
  as one, name a registry-declared seasonal or on-demand service in its own
  words, and ask for the next period's calendar instead of a longer one.

  Wording is all that changes. The lead-time tier, the sort order, the
  `days_until_expiry`, the alert kind, the scorecard link, and whether an
  agency or a liaison is told anything at all are identical either way, and the
  item still says riders cannot plan a trip until the next period is published.
  Four limits keep the softer sentence from becoming a hiding place: after a
  calendar closes it requires the finding the scoring path already published;
  before it closes it uses only the artifact's own `service_type` and
  `seasonal_boundary` values; a feed lapsed a year or more is never softened
  (the `STALE_FEED_DAYS` floor, applied first); and a feed with no readable end
  date never is either. Anything unreadable falls through to the existing lapse
  wording. See [ADR 0047](docs/decisions/0047-seasonal-boundary-alert-wording.md);
  this closes the "RR:R3 alert-tier wiring remains open" note EXP-04 left behind.

  No score, grade, category, weight, threshold, or public page moved.

### Added

- **The repository now says how to support the project.** A root `SUPPORT.md`
  populates GitHub's community-health Support surface and separates getting
  help with a feed from funding the project; the homepage footer gains the
  `/support/` link it alone lacked (it carries its own footer rather than the
  shared one); and the README points at both near the top instead of from
  line 278 of about 390. The live GitHub Sponsors rail is wired through
  `.github/FUNDING.yml`, which now states the rule that a channel is listed
  only once the account behind it actually exists. The consulting offer
  hidden on 2026-07-14 is restored on `/support/`, the README, and
  `docs/support.md` — the link target was verified live before restoring —
  and the guard test now asserts the offer is present in all three rather
  than absent, because a paid offer that quietly disappears from every entry
  point is the failure worth guarding against now. Support copy no longer
  implies agencies embed the badges or submit receipts. Paid help sits
  alongside the free tool, never replaces it, and never changes a grade.
- **Continuous realtime health for the California cohort.** Realtime is a
  compliance area in the California Transit Data Guidelines, and the state's
  monthly reports check realtime presence at most twice a month; the monitor
  here already samples reachability, header freshness, and trip coverage on
  a schedule, but almost no Californian record outside the pilots had a
  realtime endpoint configured, so there was nothing for it to sample.
  Endpoints are taken from each agency's own monthly report and attached
  only to registry records whose organization match the crosswalk confirms,
  and every candidate had to answer with a parseable GTFS-Realtime message
  before being configured. Of 362 listed endpoints, 179 verified across 63
  agencies; the 183 excluded are recorded per endpoint with their reason in
  `data/california-realtime-sources.yaml` — 90 behind a Bay Area 511 API
  key, 71 behind a Swiftly key, and 22 that did not answer with a readable
  message. The program page renders the rollup least reliable first, reusing
  the national reliability bands rather than inventing a second model. A
  feed publishing no header timestamp is described that way instead of being
  scored stale, and nothing here changes a grade.
- **Findings now carry what they cost, not only what is wrong.** A pure
  consequence layer computes reach, rider-trips (National Transit Database,
  US-scoped per ADR 0026), and served-area need (North America, ADRs 0015
  and 0027) for published findings. Denominators are derived from each
  producer's arithmetic and checked against the published corpus —
  `orphan_stops` must divide by boardable stops, not all stops — and a
  finding with no honest denominator says so with the reason instead of
  printing a share. Reach is never multiplied into rider-trips, because
  boardings are not spread evenly across stops and the product would read as
  a measurement while being an invention. Across 3,547 published top fixes
  nothing came back unmapped, and a test fails if a new finding arrives
  without a reviewed basis. Nothing reads the layer yet: no artifact field
  changes and `SCHEMA_VERSION` is untouched.
- **`/focus/` groups the checks a validator does not run** — the four-week
  Maps availability bar, whether sampled trips complete, whether the
  realtime feed answers, and whether the feed URL still resolves — and
  `/how-to-read/` and the homepage workflow step now point at that group,
  which previously existed as one phrase inside the routability lede.
  Presentation only: no rule, weight, score, or grade moves.
- **The fresh site must pass a blocking structural quality gate before it
  deploys**: local links and fragments, duplicate IDs, metadata, canonical
  aliases, sitemap and robots parity, required structured-data identity and
  dates, and representative-page performance budgets. The same pass repaired
  what the gate and a production crawl then surfaced — glossary fragment
  links, fragments in redirect canonicals, overlong location metadata,
  curated agency identity, published article dates, and bounded rendering
  for the largest directory pages.
- **`check_doc_stats.py` now also reads the documents backwards**, so a corpus
  figure nobody registered cannot enter a live-facing doc unnoticed. The rule
  list only ever checked claims someone remembered to register, which is
  precisely why CLAUDE.md's 1,286 survived the registry doubling while every
  registered claim stayed correct. The sweep finds corpus-shaped figures across
  66 live-facing documents and fails on any that no rule covers and no
  `POINT_IN_TIME` declaration excuses; each declaration states its reason and
  must still match, so an exemption cannot outlive the figure it excuses.
  Deliberately not a completeness claim: it matches "<number> <corpus noun>",
  so a figure separated from its noun by an unexpected word slips through, and
  it is a net under the registration discipline rather than a replacement for
  it. Dated records (`CHANGELOG.md`, the `docs/` subdirectories) are not swept,
  and `*.local.md` private notes are never read.
- Gate `AGENTS.md`'s corpus figures. The file is excluded from the repo, so a
  normal rule naming it would fail every clean CI checkout, which is exactly why
  it went ungated and carried the same stale 1,286 CLAUDE.md did. `OPTIONAL_RULES`
  enforces it when the file is present and skips it when it is not, so a local
  `make verify` catches drift at the moment someone edits it.
- Deliver the structural export diff (EXP-18) through the alert channels, not
  just the agency page. A run whose export changed shape now produces an
  `export_change` item in the email digest (its own section, deliverable to
  webhooks), an `export_change` entry in the site-wide Atom feed, and one in
  that agency's own Atom feed. Subscribers can opt into or out of the kind by
  name in `subscriptions.yaml`. Site-wide entries are gated to the same
  comparison-eligible cohort as grade-change entries, so a duplicate feed
  identity cannot announce one change twice. `changes/latest.json` is
  unchanged and still carries grade and score moves only; `docs/api.md` states
  the difference.
- Move proposal-only `scorecard sync` intake to Mobility Database
  `feeds_v2.csv`, while keeping mirror recovery and replacement discovery on
  the legacy catalog. Normalize numeric Mobility Database identities across
  both forms, reject unsafe V2 schema drift, prefer HTTPS endpoint spellings,
  and leave ambiguous Realtime endpoints unattached with a review note.
- Add `scorecard sync --source-metadata-out` receipts that bind the exact
  source bytes, header, filters, registry identity inputs, rendered proposal
  bytes, and proposal-tool source tree. Proposal outputs cannot overwrite their
  catalog input or the curated registry, and an empty run clears stale output.
- Extend the sync receipt with a versioned candidate-disposition ledger that
  accounts for every recognized Mobility Database Schedule row without
  publishing raw endpoints or contact data. Proposal selection is
  deterministic, existing registry matches are named, and conflicting catalog
  ids fail closed.

### Changed

- **The California cohort is reconciled against the Caltrans report
  directory.** The program page counted feed records, and a feed record is
  not an agency, so one operator with two feed URLs could be listed as two
  expired agencies. Every California registry record is now crosswalked
  against a committed, dated snapshot of the state's monthly GTFS quality
  report directory, strongest evidence first; a case the evidence does not
  settle is recorded as uncertain and never counted as agreement. Of the 133
  feed records the page carries, 112 match an agency in that directory, 3
  are uncertain, and 18 have no counterpart there, mostly park, campus, and
  private shuttles; they describe 108 distinct organizations, and 29
  agencies in the state's directory have no feed record here yet. Five exact
  duplicates retire as aliases, and remaining repeats group under
  `organization_id` with labeled variants. Nothing is deleted.
- **Re-materialize the committed artifact fallback snapshot from the live S3
  corpus (2026-08-07), moving the doc-stats denominator instead of weakening the
  gate.** The previous entry made `check_doc_stats.py` name its frozen snapshot
  honestly; this one refreshes the snapshot itself, using the same bounded flow
  the Pages build runs (`aws s3 sync` of the documented public set, then
  `scripts/materialize_current_artifacts.py` to validate index/latest parity).
  `data/artifacts/index.json` now carries the corpus the service actually
  publishes — 2,182 pages with 2,182 numeric latest scores, newest scoring date
  2026-08-07, schema 1.17 — against the cutover snapshot's 1,128 pages frozen at
  2026-07-10. With the denominator refreshed, the unchanged `floor` gate itself
  forced every "more than 1,100" claim up to "more than 2,100" (README,
  CLAUDE.md, `docs/roadmap.md`, `docs/product-roadmap.md`,
  `docs/feature-roadmap.md`) and the landing page's static "1,100+" published
  count up to "2,100+". The snapshot still only moves when it is deliberately
  re-materialized — automation stopped committing generated data at the S3
  cutover and still does not — so the gate's output keeps printing the
  snapshot's own date beside the counts.
- Cap oversized per-agency route tables at 500 rows while preserving the total
  route count and linking the complete current JSON record. Normal agency pages
  remain unchanged; national aggregates no longer produce multi-megabyte HTML.
- Move the Alice Springs registry source to the Northern Territory publisher's
  current canonical download. The retired URL now takes six redirects across a
  renamed department and filenames, beyond the scorer's guarded redirect cap.
- Treat a vanished public publisher hostname as an availability failure eligible
  for an identity-pinned mirror. Private, malformed, and otherwise unsafe URLs
  still fail closed and can never route through fallback infrastructure.
- Resolve legacy numeric Mobility Database mirror records through the current
  `files.mobilitydatabase.org/mdb-N/latest.zip` endpoint. The retired GCS
  object path no longer blocks recovery when a publisher endpoint is offline.
  Track Danville Mass Transit's latest first-party document URL even though its
  host currently rejects unattended fetches.
- Recover the final missing coverage cohort with current first-party Schedule
  downloads for DCTA, Rockford Mass Transit, and SamTrans. Their retired,
  archived, or key-gated registry URLs now point to the agencies' public GTFS
  downloads; feeds whose publisher is still unavailable continue to use the
  explicitly disclosed Mobility Database mirror fallback.
- Retry lifecycle tagging after transient S3 connection failures in both daily
  and targeted publication. A single dropped response no longer leaves an
  otherwise successful daily corpus refresh red or triggers the watchdog.
- Keep reviewed national aggregates scoreable when `stop_times.txt` exceeds
  the 1 GiB whole-table reader cap. The graded scorecard now publishes while
  the zero-deduction routability block says it was not measured, instead of
  failing the entire feed. Nullable contact fields are also treated as missing
  data rather than a pipeline error. Mark the OVapi national aggregate for the
  reviewed large-feed tier and move Cache Valley, Greenlink, and Jacksonville
  to their current catalog-confirmed Schedule sources.
- Make the contributor-facing failures in `docs/add-your-agency.md` plain
  messages instead of Python tracebacks (#188). Walking that walkthrough from a
  clean fork, both cases the doc promises "fail immediately with a plain
  message" — a malformed registry entry and an unreachable feed URL — produced
  an uncaught twenty-frame traceback. The underlying messages were already
  precise; they were just buried. `main` now reports `AgencyConfigError`,
  `UnsafeURLError`, and `requests` failures as one line and exits 1, and a
  single-agency `scorecard run` logs the failure without a stack (a `--all`
  batch keeps the stack, because whoever is debugging 900 feeds wants it).
  `SCORECARD_TRACEBACK=1` restores the full traceback for either audience.
  The walkthrough now also names `scorecard lint --strict` — the registry gate
  CI actually runs on the pull request — as a fast, Java-free first check.
- Harden the newly published sync-receipt contract as schema 1.2. The 1.1
  schema stays frozen at its existing URL and both versions have stable,
  retrievable schema references. New receipts validate before either output
  is written. Registry provenance binds each external identity to the public
  registry record that currently carries it. Tool evidence also binds the
  packaged jurisdiction data and exact schema bytes. Scope, count, and decision
  contradictions are rejected, while Mobility Database-only receipt runs reuse
  one proposer evaluation.
- Move the `feeds/` reproducibility archive to S3 Glacier Instant Retrieval
  after 30 days. Retrieval stays millisecond-class, so
  `scorecard reproduce <agency> <date>` is unchanged, at roughly a sixth of
  the storage price; the recent tail stays in Standard, where a fresh grade
  is most likely to be questioned.
- Run the intraday refresh every three hours instead of hourly, stop
  re-downloading the artifact corpus every build, and publish only artifacts
  whose content actually changed.
- Stop shipping the whole registry inside `/compare/`. The page
  interpolated one option per catalog record into both selects — 399,514
  bytes raw at 2,176 records, growing with every coverage wave — and had
  fallen below the Lighthouse performance floor. It now ships a bounded
  window and fetches `compare/agencies.json`, the shape `/map/` already
  uses, only when someone reaches for the picker.

### Fixed

- **Nine agencies were published with a letter grade that contradicted their own
  printed score.** The overall score is published rounded to one decimal, but
  the letter and the band margins were computed from the unrounded value behind
  it, so a raw 79.96875 printed as `80.0` and was graded **C** against a
  published rubric that says 80 is a B. Bus Eireann, Express Bus IE, Slieve
  Bloom Coach Tours, Cape Ann Transportation Authority and Sandy Area Metro read
  `Grade C - 80.0 / 100`; Regional Transportation Commission read D at 70.0; and
  Reseau Stan (Nancy), Ukmerge and Vilnius District read **F** at 60.0 - each
  with a `margin_to_next_band` of `0.0`. A consumer joining the published
  `scoring.json` bands to a published artifact got a different letter than the
  artifact carried. The grade, the margins, and the score now all come from
  `published_score()`, the one place the published number is produced. The grade
  bands are unchanged, so this is a defect fix rather than a rubric change; the
  nine move up to the letter their published score already earned.
  A sweep of all 36,121 committed JSON files then found the same contradiction
  on 111 published letters across the rewritable current surfaces, not nine:
  `index.json`'s trend points (82), `directory.json` (8), five rollups (14), and
  `web/catalog.json`, `web/dataset.json`, `web/api/v1/agencies.json` and
  `web/api/v1/features.json` (3 each). All are corrected in place. The letter is
  now re-derived on the way out to every current surface, the way the
  conformance credential already was, so a `latest.json` rebuilt from a dated
  snapshot written before the fix still shows the right letter. The 82
  contradicting letters inside `<agency>/<date>.json` are left alone: `docs/api.md`
  promises dated artifacts are immutable once written.
  `validate_artifact` now refuses to write an `overall` block that contradicts
  its own score, and two new gates check the committed corpus, because
  `artifact.schema.json` can require the grade to be one of A-F but cannot
  require it to be the right one — the existing conformance test walked all nine
  wrong artifacts and passed.
- **325 embeddable badges disagreed with the artifact beside them.** `badge.json`
  and `badge.svg` are pure functions of `latest.json`, written next to it, and
  nothing compared the two. 268 showed a score `latest.json` no longer carried
  and 20 showed a different letter: Anchorage People Mover's artifact read
  `C 73.5` next to a badge reading `D 65.8`. All regenerated from the artifacts
  through the pipeline's own badge writer, and now gated.
- **Three checks the site's positioning depends on were measuring the wrong
  thing.** The Maps availability gate read `last_service_date`, the calendar
  tail, while every other surface uses `effective_expiry_date`; the two
  disagree on 136 published feeds, and one scorecard published
  `days_until_expiry: -1135` beside a passing gate. 48 of 2,515 feeds change
  verdict. Realtime drift anchored stop times to local midnight instead of
  the GTFS service day (noon minus twelve hours), so on the two
  daylight-saving transition days a punctual bus read 3,600 seconds off and
  every realtime agency in a transition zone could receive a false
  implausible-predictions finding. And the anomaly detector compared
  adjacent history rows as if they were adjacent days — 1,114 published
  steps span 27 days — so a month-long regression could be labeled a
  one-day glitch and both the dip and its recovery suppressed; neighboring
  rows must now be within two days. No grade moves in any of the three: the
  gate is advisory, drift is not a score component, and no published
  history contained a gap-spanning dip.
- **A screen reader is told which page it is on, not which section.** The
  primary nav put `aria-current="page"` on a section's hub link from every
  page inside that section, so a screen-reader user on `/ntd/` heard
  "Coverage, current page" about a link that navigates elsewhere — wrong on
  17 of 26 top-level pages and on every agency page. `page` is now emitted
  only for the page being rendered and `true` for the containing hub, per
  ARIA 1.2's distinction between the two.
- **Published dates come from UTC, not from whichever machine runs the
  job.** A sweep found every remaining bare `date.today()` — nineteen of
  them deciding something that outlives the process, including snapshot
  dates, the as-of date expiry alerts are graded against, and dates stamped
  into committed files — and routed them through `config.utc_today()`, the
  aware clock the rest of the pipeline already read. The publisher-snapshot
  script's `retrieved_on` stamp follows the same rule.
- Repair the apex `gtfsscorecard.com` redirect and serve
  `www.gtfsscorecard.com` from its own redirect bucket, so both spellings
  reach `gtfsscorecard.org` again.
- **A StatCan outage could unpublish every Canadian need tier under a green
  run.** Each per-agency failure in `scorecard canada-equity` is a `continue`
  and the command then returned 0 and wrote whatever it had, so a total outage
  wrote `{"agencies": {}}` and the monthly workflow committed and pushed it. The
  command now refuses to write an overlay that has no tiers at all, or that
  drops an agency the current overlay already publishes and the registry still
  tracks - the same rule `equity.yml` already states for the ACS path - with
  `--allow-empty` as the deliberate override.
- **`web/llms.txt` described the project as US-only and quoted a stale count.**
  It said it scores "2,083 US transit agencies" while 1,030 of the committed
  artifacts are non-US across 45 declared countries. It now reads as a gated
  floor against the same denominator the README uses, and it is swept by
  `check_doc_stats.py`, which had missed it because it is neither Markdown nor a
  nav page.
- **The AAA contrast gate measured its own copy of the palette.**
  `check_contrast.py` never read `web/src/styles.css`, and axe's `color-contrast`
  rule is disabled on the grounds that this gate owns contrast, so a token could
  be darkened below AAA with every gate green. A new test ties the gate's
  `THEMES` table to the shipped CSS in all three themes.
- **Fix requests named the company hosting a feed rather than the one that built
  it.** Producing-tool detection read the host out of the feed URL, so a feed
  served from a vendor's delivery host was credited to that vendor. Every
  `rapid.nationalrtap.org` feed URL is a file-upload path, and
  `data.trilliumtransit.com` carries feeds whose own `feed_info.txt` names GMV
  Syncromatics or Optibus as publisher. Attribution now reads each feed's own
  publisher declaration, kept in `data/feed-publishers.json`, and falls back to
  the host only where the URL is a tool's own generated export. Where the
  producer cannot be established the copy stays generic instead of naming
  anyone. 70 of 2,515 published scorecards change tool: 57 stop naming a vendor
  the evidence does not support and 13 gain one the host could not see. Vendor
  regression cohorts follow the same evidence, so a host's cohort no longer
  mixes feeds it built with feeds it only serves. No score, grade, or metric
  reads this. See [ADR 0045](docs/decisions/0046-producer-attribution-from-the-feed.md).
- **Conformance guidance called every non-awarded feed “close,” including feeds
  meeting none of the three requirements (#246).** Summaries now state progress
  from the actual 0/1/2/3 criteria met. The machine-readable credential carries
  an independent version, publication always re-derives it from scored facts,
  and reindex migrates mutable `latest.json`/`conformance.json` views without
  rewriting dated historical evidence, so unchanged or unreachable feeds do
  not preserve the old wording indefinitely.
- **Retiring a feed alias removed it from the catalog but left its mutable
  artifact URLs live.** Reindex skipped noncanonical directories without
  removing `latest.json`, badges, conformance credentials, or route geometry;
  the additive S3 publisher then preserved those objects, and an explicit
  historical rescore could refresh them. Retirement now keeps only
  date-shaped score evidence, removes every current-looking file locally, and
  emits an id-only deletion manifest that all three production publishers
  apply. The S3 cleanup expands only the fixed public filename allowlist, rejects
  canonical ids and conflicting local files, and cannot delete dated history.
  Targeted activation also rejects retired ids before scoring.
- **Scorecard provenance copy inferred agency ownership from a successful
  configured-URL fetch (#245).** The registry already records `is_official` as
  true, false, or unknown, but artifact publication dropped it and both page
  renderers said "the agency's own URL" or "the feed this agency publishes"
  based only on `fetch.source == "origin"`. Schema 1.18 now carries the
  conservative `feed.source_provenance` classification (`official`, `archive`,
  `third_party`, or `unverified`). TransitFeeds is recognized as an archive;
  every other unknown remains unverified. Confidence notes, the static agency
  page, and the interactive view compose that evidence with the separate
  origin/mirror/local retrieval record and never claim agency ownership when
  the registry has not established it. Board and printable-report scope copy
  now refers to the feed scored here, not data the agency publishes. Legacy
  artifacts also render with unverified wording until the published corpus is
  regenerated.
- **The published rollup schema never learned the country identity fields the
  pipeline has emitted since the country program pages shipped (#121).**
  `rollups.py`'s `_rollup_identity` adds `country_code` and `country_name` to
  every country rollup, but `web/schemas/rollup.schema.json` still closed the
  `rollup` block over `id` and `name` alone — so every published
  `rollups/country-*.json` violated its own advertised contract.
  `test_every_published_rollup_conforms` could not catch it because the
  committed artifact snapshot predated country rollups entirely; the first
  re-materialized snapshot (below) put one in front of the test and it failed
  immediately. The schema now declares both fields as optional, per its own
  "additive within a major schema_version" rule; the top level and the
  `rollup` block stay closed.
- **The gate that exists to stop corpus figures going stale was itself reading
  a frozen number.** `check_doc_stats.py` measures its `pages` and `scored`
  denominators from `data/artifacts/index.json`, and automation stopped writing
  that file at the S3 cutover (`docs/follow-ups.md`, "Stop committing generated
  data and pages"). What git carries is the fallback snapshot taken that day —
  1,128 pages, newest scoring date 2026-07-10 — while the deployed service kept
  growing. Every claim gated on those two denominators was therefore a claim
  about the snapshot, read by everyone as a claim about gtfsscorecard.org. On
  2026-08-06 the live `/api/v1/stats.json` reported 2,182 scored feed records
  against the snapshot's 1,128, so the README understated the service by
  roughly half, and `floor` mode's `quoted + FLOOR_BUCKET` ceiling would have
  *rejected* the true figure had anyone tried to write it. The mechanism is
  unchanged and still correct for what it can see: an offline `make verify`
  cannot read the live corpus. What changed is that it now says so. Both output
  branches print one shared line naming the snapshot and its date, the module
  docstring states the blind spot next to the CLAUDE.md failure that motivated
  the sweep, and the README no longer presents the snapshot count as the
  service's scale — it points at `/status/` for the live number, which is where
  the exact count has always actually lived. `registry`, `europe_records`, and
  `europe_countries` read the registry YAML and were never affected.
- **The README claimed an MCP registry entry the registry does not have.** The
  Versioning section listed "an MCP registry entry (`server.json`)" among the
  releases this repo produces, and the standards table repeated it. `server.json`
  is written and version-checked, but publishing it needs an interactive
  operator login that has not been run, and it still carries no `packages[]`
  entry (removed 2026-07-05 rather than leave a false `registryType: pypi`
  standing). A search of `registry.modelcontextprotocol.io` on 2026-08-06
  returns nothing for `gtfs-scorecard` or `io.github.chelseakr`, while
  `scorecard` returns 17 other servers — so the name does not resolve there.
  `docs/mcp.md` was already accurate about this; the README was not, and now
  says the manifest is written but unpublished and links to the install recipe
  that does work.
- **Three notice codes had a published fix guide and no plain-language entry**,
  so every scorecard showed the generic "flagged by the MobilityData validator"
  fallback for them while the wording sat finished in `docs/fixes/`:
  `missing_timepoint_value`, `fast_travel_between_far_stops`, and
  `invalid_currency_amount`. `missing_timepoint_value` alone is 58.4% of all
  finding instances in the national corpus, so the line agencies met most often
  was the one the translation table exists to replace. Adding a fix page and
  adding a translation were separate acts with nothing checking they agreed;
  `test_every_published_fix_page_has_a_curated_translation` is now that check,
  scoped to validator codes since `scorecard_*` findings carry their own
  wording. Instance-weighted plain-language coverage moves 36.2% to 94.6% as a
  result, on 57 to 60 of 118 codes curated — a jump that is real but
  concentrated, and `docs/ideation/02-large-scale-fixes.md` now states why that
  number must never be reported without naming the codes that moved it.
- **Correction to published behavior: the subscribe form recorded a narrower
  consent than it appeared to offer.** `subscriptions.yaml` documents that
  omitting `kinds` means every kind, and the YAML path honors that. The form
  path inverted it: the subscribe Lambda held
  `ALERT_KINDS = ("expiry", "regression")`, and a payload that omitted `kinds`
  was stored as that explicit closed two-item list rather than as a
  "wants everything" marker. A form-created subscriber was therefore
  permanently opted out of `lapse_risk`, `export_change`, and `anomaly`, was
  never told, and could not have discovered it from the form, which only ever
  showed two checkboxes. The Lambda now accepts all five kinds and the form
  offers all five, checked by default, so consent is explicit rather than
  inferred. No subscriber was affected: the subscriptions table was empty and
  no address in `subscriptions.yaml` was verified when this was found, so this
  is a correction made before anyone relied on it, not a remediation.
  The two lists live in separate deployables and the Lambda cannot import the
  pipeline package, so nothing but a test stops them drifting again; one now
  imports both and compares them. A test that had pinned the old two-item
  default — asserting the bug — was corrected in the same change.
  *Requires a Lambda deploy; code correctness alone does not change live
  behavior.*
- **A published registry figure that would have gone stale, corrected before it
  did.** `docs/global-coverage-roadmap.md` said "The current registry contains
  2,185 feed records" in the present tense and the next paragraph multiplied
  that exact figure by 100 to reach 218,500. Both were accurate when written and
  neither was gated, so both would have decayed on the next curation wave — the
  identical shape of the CLAUDE.md 1,286 error. Both are now floors ("more than
  2,100", "more than 200,000"), which is all the surrounding order-of-magnitude
  argument needs, and the first is gated.
- Date the planning figures that are legitimately fixed in time rather than
  refreshing them, which would falsify the reasoning they support, or leaving
  them bare, which invites a reader to take them as current.
  `docs/global-expansion.md`'s "Current baseline" is now "Baseline as of
  2026-07-18" and says outright that it is frozen and where the generated counts
  live; its 2x/5x storage model names 2026-07-18 as the measurement date and
  labels 2,300 and 5,800 as projections, not counts.
  `docs/global-coverage-roadmap.md`'s phase-3 outcome now carries its date.
- Gate the README's European cohort figures ("a 528-record reviewed European
  cohort across 26 countries") against the registry and the Europe beta gate's
  own country list. Both numbers were correct when checked, but they are the
  only public figures quoted exactly rather than as a floor, so they go stale
  on the next admitted European record. `check_doc_stats.py` gains an `exact`
  mode for them.
- Correct a stale registry figure in `CLAUDE.md`. Its status banner claimed
  1,286 curated feed records; the registry holds 2,185, so the published
  number understated the corpus by roughly half. The count is now stated as a
  floor ("more than 2,100") in line with the README, and `check_doc_stats.py`
  gates it. Every figure that already had a rule in that script stayed
  correct through the same period, which is why the missing rule, not the
  wrong number, is the actual defect being fixed.
- Stop citing a nonexistent rule as authority for where agent instructions
  live. `CLAUDE.md` attributed its "agent-facing instructions live here, not
  in the README" note to "DOCUMENTATION-STANDARD §9 [DOC-18]"; the pinned
  v1.0.1 standard has eight sections and no `DOC-18`, and its §2 and §7 place
  the agent entrypoint in the README. The arrangement is unchanged and still
  deliberate, but it is now declared as a divergence in
  `docs/standards-conformance-gaps.md` rather than presented as conformance.

### Security

- **Both Lambda worker images now delete the AWS Runtime Interface Emulator.**
  `/usr/local/bin/aws-lambda-rie` is a local-testing shim the base image ships,
  it is the only Go binary in either image, and its vendored Go standard library
  carried eight fixable HIGH CVEs with no rebuilt base image available. Both
  images deploy only as `package_type = "Image"` Lambdas, where the managed
  runtime never invokes it. The delete is gated on the base entrypoint still
  testing `AWS_LAMBDA_RUNTIME_API`, so a base image that changes that fails the
  build rather than shipping an image with no entrypoint. `docker run` of these
  images no longer emulates the Lambda API locally.
- **CVE-2026-54399 and CVE-2026-54428** (Apache HttpComponents Core, inside the
  shaded MobilityData gtfs-validator 8.0.1 jar) are recorded in `vex.json` as
  `code_not_reachable` on measured grounds: in the built image the validator
  loads no `org.apache.hc.*` class when given a local zip, and 140 of them when
  given `-u`. The pipeline only ever gives it a local zip, and
  `test_validator_is_never_handed_a_url` fails if that changes. `CVE-2026-39822`
  drops out with the binary it was about.
- **The container CVE scan now runs on every change that alters an image** -
  the handlers, the schema, and all of `pipeline/`, not just the Dockerfiles and
  the lockfile the images never read.
- **`web/src/` is scanned again.** ~6,600 lines of hand-written browser
  JavaScript, including 24 `innerHTML` assignment sites, were excluded from
  Semgrep (`.semgrepignore`) and gitleaks (`.gitleaks.toml`) and never analyzed
  by CodeQL, which covers python and actions only — so the only code in this
  repository that runs in a rider's browser had no SAST and no secret scanning
  from any of the three. Both exclusions existed for the public GTFS feed-URL
  keys that appear in *generated* pages under `web/`, and both now name the
  generated trees instead of the whole directory. Measured first: with `^web/`
  removed, gitleaks reports 77 findings and every one is a feed-URL key under
  `web/agency/`, `web/api/` or `web/catalog.json`, none in `web/src/`. Semgrep
  now also runs `p/javascript`, since `p/python` over browser code was running
  almost no rules on it. Adding `javascript` to CodeQL remains open (#288).
- **Five pull-request checks could not block a merge**, contrary to ADR 0033's
  rule that a new gate joins the ruleset "in the same change that adds the
  workflow": both `Trivy image CVE scan` matrix jobs, `terraform fmt + validate`,
  `zizmor (workflow security lint)` and `Dependency review (PRs only)`.
  `container-scan` caught ten HIGH CVEs in the shipped Lambda images this month
  because it happened to run, not because anything required it to pass. All five
  are added to `.github/rulesets/main.json`, and a new test compares the
  workflows to the ruleset so a job can no longer run while blocking nothing.
  **The live ruleset is the enforcement source and still needs
  `gh api .../rulesets/{id} -X PUT`; this change only updates the file.**

## [1.4.0] - 2026-07-25

### Added
- Grow reviewed coverage by 123 records to 1,734 by deepening countries already
  in the registry. A sixth gtfs-data.jp pass adds 40 first-party Japanese
  operators across 15 prefectures under CC BY 4.0, CC0, and CC BY 2.1 JP, taking
  Japan to 225. A United States small and rural pass adds 14 feeds under a
  confirmable reuse basis: Caltrans DDS California agency feeds (CC BY 4.0) and
  National Park Service park shuttles and ferries (US Government works). A Canada
  and Australia pass adds 69, including BC Transit regional systems, Québec exo
  and RTC networks, Queensland qconnect towns, and Ontario operators such as the
  TTC and GO Transit. European counts are unchanged. Every record carries a live
  license check, a current-calendar preflight, and a closed reuse-evidence block;
  rejections are recorded in `docs/feeds.md`.
- Raise the archive-shape ceiling for opted-in large feeds. A few national and
  regional feeds unzip past the standard limits (a national `stop_times.txt` can
  reach 2.4 GiB), so the standard tier rejected them before the validator ran.
  These now carry `large_feed: true`, and the large-tier per-entry ceiling rises
  from 2 GiB to 3 GiB. Verkehrsverbund Rhein-Neckar now scores. The two larger
  aggregates, the gtfs.de Germany-wide feed and the Swiss national timetable,
  clear this guard but remain unscored because a separate per-table reader cap
  still applies (see below).
- Stop an oversized table from failing a whole feed's score. Scorecard's own
  reader caps a single table at 1 GiB, and the ungraded ferry profile reads
  `stop_times.txt` whole; on a national aggregate whose `stop_times.txt` runs to
  1.9 GiB or more, that raised an error and failed the entire feed. The ferry
  profile now skips a table it cannot read and reports no profile. This is a
  partial step: the same aggregates still hit the cap in another whole-table
  reader (routability), so gtfs.de and the Swiss national timetable stay
  unscored. Fully scoring national feeds of this size needs a streaming reader,
  tracked in `docs/follow-ups.md`. The European beta gate stands at 99.2% of its
  reviewed cohort measured for translation and portable location, not 100%.
- Grow reviewed coverage by 91 records to 1,609 and reach the European beta
  gate's 250 reviewed-feed-record threshold. Two more waves: a fifth gtfs-data.jp
  pass takes Japan from 145 to 185 records, and an eighth European wave adds 51
  non-UK-led records that lift the European cohort to 251 across 22 countries.
  France stays the largest single country at 27% and the United Kingdom fell to
  14%, both under the 40% concentration limit, so the cohort now meets the gate's
  count, country-spread, and concentration criteria. The European additions lean
  on France's Licence Ouverte networks and Norway's Entur operators under NLOD
  2.0; the Netherlands, Romania, and Belgium produced nothing that clears an
  explicit first-party open license, and those rejections are recorded in
  `docs/feeds.md`.
- Add local-zip support to `scorecard try`, so a maintainer can apply the
  conservative autofix to a copy and rescore original and corrected bytes
  without uploading either file. Local runs preserve the SHA-256 and state
  their provenance in the confidence notes.
- Preserve a machine-readable and narrative Davis–Yolo repair rehearsal with
  dated source hashes, before/after measurements, explicit unknowns, and the
  failed first attempt that exposed an autofix mismatch. Agency feed bytes are
  not redistributed because reuse terms are not stated.
- Make the conservative route-case autofix clear the validator finding it
  claims to address by recasing uppercase `route_desc` values as well as
  `route_long_name`. A local Yolobus before/after rehearsal exposed the prior
  mismatch: the first corrected copy changed names but left all 15
  `mixed_case_recommended_field` notices intact.
- Correct the Unitrans realtime record after its March 2026 move from UmoIQ to
  Swiftly. The registry and source notes no longer point maintainers at the
  retired provider; because Unitrans does not publicly document a Swiftly
  GTFS-Realtime endpoint or credential path, realtime remains explicitly
  unmeasured and does not affect the grade.
- Grow reviewed coverage by 95 records to 1,518 through a Japanese deepening and
  a seventh European wave. Two more passes over the national gtfs-data.jp
  repository take Japan from 65 to 145 records, going deeper into its 40
  prefectures with more first-party private bus and rail operators under CC BY
  4.0, CC0, and CC BY 2.1 JP. The seventh European wave adds 15 non-UK-led
  records and takes the European cohort from 185 to 200 across 22 countries:
  Norway joins with eleven county-authority Entur feeds under NLOD 2.0, Slovakia
  with Bratislava, and Latvia and Plzeň deepen countries already present. The
  United Kingdom share fell to 17% and France, the largest single country, to
  20.5%, both well under the 40% concentration limit. Every record carries a live
  license check, a current-calendar preflight, and a closed reuse-evidence block;
  rejections are documented in `docs/feeds.md`.
- Grow reviewed coverage by 64 records to 1,423 across three more parallel waves.
  A deeper Japanese pass over the national gtfs-data.jp repository adds 38
  first-party records and takes Japan from 27 to 65 across 40 prefectures, now
  admitting the CC BY 2.1 JP license alongside CC BY 4.0 and CC0 with the exact
  version stated in each record. A Transitland Atlas sweep of the regions the
  Mobility Database is thin in adds the first Malaysian coverage: six data.gov.my
  records under CC BY 4.0 for KTMB national rail and Prasarana's Rapid networks
  in Kuala Lumpur, Penang, and Kuantan. A sixth European wave adds 20 non-UK-led
  records and takes the European cohort to 185 across 20 countries as Bulgaria
  (Sofia) and Croatia (Zagreb) join and additions in France, Spain, Italy, and
  Germany open Occitanie and Saxony; no United Kingdom feed was added, so its
  share fell to 18% and France stays the largest single country at 22%, both
  under the 40% concentration limit the beta gate sets. Every record carries a
  live license check, a current-calendar preflight, and a closed reuse-evidence
  block; rejections are documented in `docs/feeds.md`.
- Translate the most common untranslated validator notices into plain-language
  fixes. Every notice was ranked by the number of scored feeds it affects, and
  the twelve most frequent untranslated codes now carry a curated explanation and
  a concrete fix rather than an auto-humanized label. The most common of them
  shows up in about half the scored feeds. Each new entry clears the same
  readability bars as the existing translations.
- Grow reviewed coverage by 35 records to 1,359 across three parallel waves.
  Eighteen official Japanese GTFS-JP feeds from the national gtfs-data.jp
  repository (one flagship municipal network across eighteen new prefectures,
  CC BY 4.0 or CC0), a fifth European wave of sixteen non-UK-led feeds that
  takes the European cohort to 165 records across eighteen countries with the
  United Kingdom at 20.6% (well under the 40% ceiling) — opening Bavaria,
  Slovenia, Emilia-Romagna, and a Portuguese CC0 record — and one genuinely-new
  California agency (SacRT's SCT/Link) after a fail-closed pass confirmed the
  other untracked US candidates were dead sources already carried via mirrors.
  Every record carries a live license check, a current-calendar preflight, and
  a closed reuse-evidence block; rejections are documented in `docs/feeds.md`.
- Disclose each region's own reviewed-cohort denominator in the finder. When a
  visitor filters the directory to a country or subdivision, a line beside the
  location controls states how many reviewed feed records the cohort holds there
  (for example "19 reviewed feed records in Italy"), read from the directory
  summary counts already present, so a region is never read against only the
  US-heavy global denominator. The count is stated as a cohort size, never as a
  census or a claim of complete coverage. Announced as a text status region, no
  color-only meaning, mobile-friendly.
- Let the world coverage map drill down into a country's subdivisions. Selecting
  a country with committed subdivision geometry swaps the world choropleth for
  its states, provinces, or prefectures, each shaded by expired-feed share, each announcing
  its counts in text and filtering the list on selection, with a Back control to
  the world. Subdivision geometry ships as committed per-country assets
  (`web/subdivisions/<cc>.json`) generated by `scripts/build_subdivision_maps.py`
  from public-domain Natural Earth admin-1 data, for the United Kingdom, France,
  Germany, Spain, Italy, Canada, Australia, New Zealand, Japan, Malaysia, and
  Brazil; a country without
  geometry, or a subdivision with none, degrades to the existing chip-and-list
  behavior. Fully keyboard-navigable and mobile-friendly, with no external map
  tiles.
- Wire in the Transitland Atlas as a second feed-discovery source alongside the
  Mobility Database: `scorecard sync --source transitland` (or `all`) reads the
  keyless, CC-BY Atlas DMFR registry and emits the same `CatalogFeed` shape, so
  a Transitland candidate flows through the same proposer, deduplication, and
  curator review as a Mobility Database feed. It is strongest exactly where the
  Mobility Database is thin. DMFR carries no ISO country, so a candidate's
  location is left blank for review rather than guessed; key-gated feeds are
  flagged and skipped as usual.
- Add a large-feed tier so official national and metropolitan feeds that exceed
  the standard ingestion caps can be scored. A record opts in with
  `large_feed: true`; the tier streams the download to disk with a bounded
  memory footprint (`net.safe_download`), raises the size ceilings to a bounded
  larger level (512 MiB download, 2 GiB single entry, 4 GiB total), and gives
  the validator an explicit heap ceiling (`SCORECARD_LARGE_FEED_HEAP`, default
  6g). The zip-bomb shape guards are unchanged. First feeds on the tier: Israel's
  national feed, Melbourne (PTV), HSL Helsinki, Wiener Linien, and Carris
  Metropolitana — the latter two were already tracked but failing the daily run
  as over-cap until now. Verified end to end on HSL, whose `stop_times.txt`
  expands to ~1 GiB.
- Add the first official coverage outside Europe, North America, and Oceania
  (global coverage roadmap Phases 2-3): nine reviewed first-party open-data feed
  records — Belo Horizonte's two networks and Rio de Janeiro (Brazil, CC BY),
  the Tokyo Toei bus and subway networks and Donan Bus (Japan, CC BY via ODPT
  and the Hokkaido platform), the İzmir metro and tram (Turkey, CC BY 4.0), and
  the OTP Namtang Bangkok feed (Thailand, CC BY 4.0). Israel's national feed is
  size-deferred to the large-feed shard; Santiago and Bogotá are deferred on
  rotating dated URLs; and every African candidate is held for the roadmap's
  partnership-gated phase because all catalog-listed African GTFS is
  community- or survey-produced.
- Publish a comprehensive multi-region global coverage roadmap
  (`docs/global-coverage-roadmap.md`) that sequences expansion by
  defensibility: official openly licensed feeds first, a partnership-gated
  phase for the Global South and informal transit that this project will not
  curate without a named local steward, and cross-cutting enablers (large-feed
  sharding, beta-gate generalization, alternative-catalog ingestion). Coverage
  remains explicitly not a success measure.
- Add the first Oceania coverage wave: eleven reviewed Australian and New
  Zealand government open-data feed records (six Queensland TransLink networks
  including Brisbane, Transperth in Perth, the Northern Territory's Darwin and
  Alice Springs networks, and Auckland Transport and Baybus in New Zealand).
  Sydney, Melbourne, Canberra, Tasmania, and Metlink Wellington are deferred
  with recorded reasons (size cap, registration wall, bot block, share-alike,
  or unstated license).
- Add a world coverage choropleth to the app overview: every country with
  tracked feed records is shaded by its expired-feed share using the same
  contrast-gated quintile tokens and text legend as the United States map,
  with each country announcing its counts in text and filtering the list like
  its chip. The geometry ships as a committed 119 KB asset generated by
  `scripts/build_world_map.py` (public-domain Natural Earth source); the map
  degrades silently to the chip grid when the asset is unavailable.
- Add two gate-progress charts to the status page's European beta section in
  the shared route-bar grammar: reviewed records as a share of the release
  threshold, and per-country cohort shares beside the concentration ceiling.
  Thresholds come from the published criteria payload, never a second copy.
- Add a third 75-record European depth wave from every remaining non-Swedish
  queue, reviewed in parallel: twenty in France, twelve each in Italy and
  Finland, eleven in the United Kingdom, nine in Spain, five in Ireland, four in
  Poland, one in Portugal, and Czechia's first two records. The reviewed
  cohort reaches 148 records in 17 countries alongside the parallel Nordic-Baltic and Central Europe waves, with the United Kingdom at 23%.
  Documented rejections include seventeen French ODbL datasets, size-capped
  archives in Austria, Portugal, and Finland, Belgium's source-gated
  operators, Estonia's broken register endpoint, and community rebuilds on
  third-party hosts refused on identity grounds.
- Add a second 21-record European depth wave: twelve more Great Britain
  Passenger-platform operators, five Baden-Württemberg network feeds from
  NVBW's portal, three French networks including the Yeu-Continent ferry and
  a combined realtime stream for Cap Cotentin, and Trenitalia's regional rail
  resource from Regione Toscana. The reviewed cohort reaches 63 records in 13
  countries with the United Kingdom at 36.5% of the cohort; new rejections
  (unstated licenses, uncovered hosts, an unreachable National Access Point
  listing, ODbL with unread special conditions) are documented alongside the
  first wave's.
- Add 27 source-, reuse-, and identity-reviewed European depth-wave records
  from the named review queues: ten Great Britain operators on the Passenger
  open-data platform, seven in Spain, four in Italy, four in Germany (a new
  registry country), and two in France, including two feeds with public
  realtime endpoints. The reviewed cohort now spans 42 feed records in 13
  countries with the United Kingdom the largest at 26%, still explicitly below the
  250-record beta gate; rejected candidates and their reasons are documented
  in `docs/global-expansion.md`.
- Externalize the interactive app's shell copy (loading, fetch errors, the
  error and not-found boxes, compare-picker validation) into a reviewed app
  string catalog rendered as a generated module, with a derived `en-XA`
  pseudolocale behind an explicit `?l10n=en-XA` preview, browser tests for
  expansion overflow, fail-closed English fallback, and right-to-left
  direction, and exact-baseline ratchets on hardcoded strings and directional
  CSS (ADR 0038). English remains the only production interface language and
  the language-steward gate is unchanged.
- Add nine source-, reuse-, and identity-reviewed European feed records across
  Belgium, Switzerland, Denmark, Estonia, Spain, Finland, the United Kingdom,
  Poland, and Portugal. The bounded cohort now spans 15 feed records in 12
  countries while remaining explicitly below the 250-record beta gate.

### Changed
- Record the large-feed tier decision in `docs/decisions/0039-large-feed-tier.md`:
  a per-record `large_feed` opt-in raises only the raw size ceilings to a bounded
  larger level and streams the download to disk, while every zip-bomb shape guard
  stays unchanged.
- Broaden the European canaries beyond a bus-first view with metro, tram,
  national multimodal, ferry, and GTFS-Flex demand-responsive service, while
  keeping multi-operator aggregates counted as one feed record.
- Bump the artifact schema through 1.17 with additive reader-archive,
  endpoint-specific realtime, and headsign-applicability evidence. The
  versioned reader archive profile is `raw-v1` or `flat-single-root-v1`; raw
  hashes, archived bytes, and canonical validator inputs remain exact, and
  flat-profile rows stay outside the default raw-profile comparison cohort.

### Fixed
- Do not recommend `trip_headsign` for a verifiable simple loop when its
  applicable linear trips are already labeled. The exemption requires one
  closed stop pattern, one shape, one direction, no repeated interior stops,
  and complete stop-time evidence. Ambiguous, malformed, or oversized cases
  keep the ordinary finding, and raw headsign coverage remains visible.
- Keep the daily 2,000-plus-feed scoring run inside AWS credential windows by
  defaulting to 32 shards and refreshing OIDC credentials immediately before
  lifecycle tagging. Manual runs can still override the shard count.
- Upgrade both Lambda images to the reviewed Amazon Linux
  `2023.12.20260720` repository snapshot, so fixed `glib2` and `libacl`
  packages replace the vulnerable base-image versions.
- On the first day of a new scoring contract, label the coverage snapshot as
  a baseline instead of claiming that no material changes were detected.
  Same-day rechecks now explain that they update the existing daily point.
- Restore keyboard focus to the country a user drilled from when they leave a
  subdivision map via Back. The focus-return guard tested `HTMLElement`, but SVG
  paths are `SVGElement`, so focus silently fell to the page body (a WCAG 2.4.3
  focus-order regression); the e2e test now asserts focus returns.
- Score Wiener Linien and HSL Helsinki, which the daily run had been rejecting
  as over the single-entry cap since they were added, by moving them to the new
  large-feed tier.
- Read an otherwise unambiguous GTFS export through a deterministic flat view
  when every file is under one root folder or a filename has surrounding
  whitespace. Ambiguous layouts and post-trim collisions remain hard errors.
- Treat stops assigned to a served GTFS-Flex location group as served in the
  router-free usability check. GeoJSON service zones count as trip locations
  without inventing links to unrelated ordinary stops.
- Replace two Cal-ITP-hosted California feed URLs that now redirect to an HTML
  page: Wasco now uses the listed DDS ZIP and Clean Air Express uses its current
  provider-hosted ZIP.

## [1.3.0] - 2026-07-16

### Added
- Publish an auditable European GTFS beta gate in the status page, feature
  finder, and versioned API. Structured provider-source, reuse-terms,
  attribution, review-date, and identity evidence now determines the bounded
  cohort; the initial six-record result is explicitly not ready.
- Add a five-record, source- and reuse-reviewed ferry cohort covering Magnetic
  Island, Brittany Ferries, Transmanche, Sardegna–Corsica, and Sardegna's minor
  islands. Each feed is official, current, and explicitly open for reuse.
- Add an ungraded ferry data profile for ferry-serving feeds. It reports the
  ferry subset's terminal hierarchy, `stop_access`, published accessibility,
  bicycle and car carriage, plus clearly labeled whole-feed fare and realtime
  facts in agency pages, artifacts, and the feature API.
- Publish an ungraded service-mode contract from GTFS `route_type` and trip
  counts. Mode membership and primary mode now flow through artifacts, the
  feature API, finder deep links, and CSV shortlists, including a direct Ferry
  filter and explicit unknown handling.
- Measure rider-facing `translations.txt` adoption, language tags, row counts,
  and translated tables without changing feed grades. Publish the measurements
  through the adoption rollup, feature API, interactive filters, and CSV export.

### Changed
- Make scorecard language follow the measured service mode. Ferry-only feeds
  use vessel and terminal language, mixed feeds use neutral vehicle language,
  and every measured feed identifies its ungraded service mode in the status
  board without changing any score.
- Recorded the public `v1.2.1` Marketplace listing and moved the 90-day roadmap
  from release preparation to participant recruitment.
- Put the consumer feature finder in primary navigation, disclose the current
  U.S.-heavy coverage denominator beside its filters, and document the reviewed
  European GTFS beta gate separately from full interface localization and NeTEx.

### Fixed
- Complete ferry-only terminology in generated rider summaries, accessibility
  sub-scores, conformance copy, and scorecard section navigation while keeping
  GTFS field and file names exact.
- Close the mobile primary menu after following a navigation link and rebalance
  the feature controls across desktop and narrow layouts.
- Make Mobility Database registry proposals fail closed around authenticated
  Schedule feeds and already-tracked feed identities. Strict registry lint now
  blocks duplicate canonical feed URLs and Mobility Database ids, and reviewed
  reuse evidence cannot be dated in the future.
- Repair exact Mobility Database identity pins for the Malaysia, New Zealand,
  France, and Ireland canaries so rediscovery cannot select a redirect alias or
  a prefixed non-catalog identifier.

## [1.2.1] - 2026-07-15

### Changed
- Pinned the Action's uv runtime and disabled its workspace cache. A consuming
  repository no longer receives empty-workspace or missing-cache-input warnings.

### Fixed
- Create parent directories before writing standalone HTML or comment output.
  The first clean downstream `v1.2.0` run exposed this when
  `html: output/scorecard.html` failed after scoring the feed successfully.

## [1.2.0] - 2026-07-15

Superseded by `v1.2.1`: the first clean downstream run found that nested HTML
output paths were not created before writing the report.

### Added
- Marketplace release metadata and a publication runbook for the composite GTFS
  quality gate, prepared for a protected `v1.2.0` tag and the floating `v1` tag.

### Changed
- Replaced parallel expansion queues with one proof-gated 90-day sequence:
  Marketplace release, participant recruitment, six concierge remediation
  requests, audited exact-feed closure receipts, and a pass-or-stop decision.
- Kept deterministic autofix as an explicit local command; scheduled scoring no
  longer generates, hosts, or advertises modified agency feed copies.
- Public coverage pages now focus on feeds that need attention and recent changes
  instead of ranking agencies from best to worst.
- Cross-feed comparisons exclude incompatible scoring profiles and duplicate feed
  records. Agency pages no longer present a national percentile as a performance
  judgment.
- Coverage totals now describe feed records or scorecards rather than implying each
  record is a distinct transit agency.
- Unitrans realtime copy now says its UmoIQ feeds require an API key and remain
  unmeasured here; it no longer says the agency publishes no realtime feed.
- Action documentation is prepared for the v1 line (`@v1` and the planned
  `@v1.2.0` release ref) instead of referencing a nonexistent v2 tag.

### Fixed
- Rubric-version copy no longer implies that every historical scorecard was computed
  with the current methodology.

### Security
- Moved validator results, structural fingerprints, and raw finding-clearance
  state behind private storage paths. Pages and CloudFront now publish from
  positive filename allowlists, and publishers retire legacy public cache,
  structure, fixlog, and corrected-feed objects.

## [1.1.0] - 2026-07-11

Cut from current `main` to re-anchor releases to reachable history:
`v1.0.0` was orphaned by a branch rewrite (see the note above) and stays as
a historical marker. The floating `v1` tag now points at this release. It
prepared the action for Marketplace submission, but the listing remained
unpublished; Marketplace publication is a v1.2.0 release step.

### Added
- Searchable, quality-gated fix library; canonical feed identity ledger;
  reviewed listing-claim/correction workflow; vendor evidence packets; fix
  outcome analytics; program campaign pages; and fair-comparison guardrails.
- GitHub Action gate controls, EXP-16 policy research materials, board-ready
  reports, and transparent project sponsorship documentation.
- Spanish-first `/es/` agency lookup backed by key-parity `en`/`es` locale
  catalogs, with explicit limits on what a scorecard certifies.
- Responsible-technology audit register and consequence, bias, privacy, and
  threat-model reviews; a release checklist; and a reproducible
  `make golden-refresh` command.
- CycloneDX SBOM/VEX release assets and build-provenance attestations.
- `scorecard report` (also `python -m scorecard_pipeline.report`): renders one
  agency's published scorecard as a single self-contained HTML file for a
  board packet or a grant application, printable to PDF, with an optional
  `--brand` YAML (name, logo, accent) so a state program or consultancy can
  put its name on reports for the agencies it supports. See
  `docs/board-report.md`.
- "Fixes shared across this group" section on `/program/<state>/` pages (#23).
- `docs/crosswalk.md` rendered as an on-site `/crosswalk/` page (#22).
- Fix-KB pages and validator rule links for the four highest-prevalence
  realtime gaps (#21).
- California Minimum GTFS Guidelines checklist on agency pages (#19).
- Neutral peer-distribution framing on per-state program pages (#17).
- "Expired over a year" findings split by whether the feed URL itself still
  answers (#16).
- Several more fix-KB gap closures for the most common validator findings
  (#15, #18).
- 2026-07-05 remediation pass (this change): restored the vendored
  `docs/standards/ACCESSIBILITY-STANDARD.md` to its pinned upstream state;
  added a `## Standards conformance` + `## Observability` + `## Versioning`
  section to `README.md`; reconciled `pipeline/pyproject.toml` /
  `CITATION.cff` / `server.json` to one version number with a `make verify`
  drift check; added dependency-audit (pip-audit + osv-scanner), CodeQL
  (python + actions), zizmor, TruffleHog, and OpenSSF Scorecard workflows;
  authored (not yet applied — see the workflow files) a branch-protection
  ruleset; this CHANGELOG and a wheel-build CI step.

### Fixed
- Container ingestion now rejects oversized or suspiciously compressed GTFS
  archives before Java starts. Both production images pass HIGH/CRITICAL Trivy
  scanning with reviewed, expiring VEX entries for unreachable upstream code.
- Standards pinning is self-contained and merge-blocking; Lighthouse now gates
  performance, LCP, CLS, and responsiveness as well as accessibility.
- Workflow shell lint is clean, generated pages are synchronized with the
  merged feature set, and Docker build context is reduced from roughly 400 MB
  to the source and pinned validator inputs actually needed.
- Badge embed's copied Markdown now names the agency and grade instead of
  the generic "GTFS data quality" (#24, and an earlier partial fix).
- `shapes_readiness` allowed in the artifact schema — was failing 100% of
  runs since the prior release that introduced it (#20).

## [1.0.0] - 2026-06-21

First tagged release (`v1`/`v1.0.0`). Summarized
rather than itemized commit-by-commit: the tag predates a history rewrite on
`main` (see the note above), so an exact commit list can't be reconstructed
from `git log` against current history. As of this tag, the repo shipped:

### Added
- The scoring pipeline (fetch → MobilityData validator → score → publish)
  covering Correctness, Freshness, Rider-experience completeness, and
  Realtime quality, with plain-language findings and "top 3 things to fix."
- The static frontend (agency picker, scorecard pages, trend charts) with a
  WCAG-AAA-targeted accessibility posture.
- The composite GitHub Action (`action.yml`) gating a caller's CI on feed
  grade/expiry, packaged for reuse as `ChelseaKR/gtfs-scorecard@v1`.
- NTD certification-readiness signals and the `agencies.yaml` scale-out path
  (grown to roughly 1,100 agencies nationally by 2026-07).
- Realtime drift/plausibility checks, embeddable grade badges, and rollup
  views across agency cohorts.

[Unreleased]: https://github.com/ChelseaKR/gtfs-scorecard/compare/v1.7.0...HEAD
[1.7.0]: https://github.com/ChelseaKR/gtfs-scorecard/compare/v1.6.1...v1.7.0
[1.6.1]: https://github.com/ChelseaKR/gtfs-scorecard/compare/v1.6.0...v1.6.1
[1.6.0]: https://github.com/ChelseaKR/gtfs-scorecard/compare/v1.5.1...v1.6.0
[1.5.1]: https://github.com/ChelseaKR/gtfs-scorecard/compare/v1.5.0...v1.5.1
[1.5.0]: https://github.com/ChelseaKR/gtfs-scorecard/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/ChelseaKR/gtfs-scorecard/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/ChelseaKR/gtfs-scorecard/releases/tag/v1.3.0
[1.2.1]: https://github.com/ChelseaKR/gtfs-scorecard/releases/tag/v1.2.1
[1.2.0]: https://github.com/ChelseaKR/gtfs-scorecard/releases/tag/v1.2.0
[1.1.0]: https://github.com/ChelseaKR/gtfs-scorecard/releases/tag/v1.1.0
[1.0.0]: https://github.com/ChelseaKR/gtfs-scorecard/releases/tag/v1.0.0
