# Scoring rubric

How the scorecard turns raw feed data into category scores, an overall
grade, and the "top 3 things to fix". Code in
`pipeline/src/scorecard_pipeline/metrics.py` and `score.py` must stay in
sync with this page; every metric's docstring links back here.

## Sources the rubric maps to

This is a project-authored scoring profile, identified in artifacts as
`gtfs-scorecard-1.5`. Its weights, deductions, thresholds, grade bands, and fix
ranking are GTFS Scorecard choices. California guidance informed those choices
and is the normative quality bar for California agencies; it is not worldwide
authority. A score outside California is a feed-quality assessment under this
published profile, not a local compliance determination.

1. **California Transit Data Guidelines v4.0** (Caltrans, December 2024) —
   the normative quality bar for California agencies.
   https://dot.ca.gov/cal-itp/california-transit-data-guidelines-v4_0
   v4.0 groups expectations into compliance tiers (NTD Mandate, Caltrans
   Check, Recommended, Experimental).
2. **MobilityData gtfs-validator** (v9.0.1, the canonical validator) and its
   notice taxonomy: https://gtfs-validator.mobilitydata.org/rules.html
   Severities: ERROR (spec violations), WARNING (spec recommendations and
   GTFS Best Practices), INFO (worth attention).
3. **Cal-ITP monthly GTFS quality reports** (reports.calitp.org, mirrored at
   reports.dds.dot.ca.gov) — the existing statewide check, built on the same
   validator. Their compliance language: a feed should produce no critical
   validator errors in the previous month.
4. **MobilityData GTFS Grading Scheme** (github.com/MobilityData/gtfs-grading-scheme)
   — the canonical qualitative scheme for rider-facing accuracy. The scorecard
   automates a proxy for all seven of its fields; the field-by-field mapping is in
   [docs/crosswalk.md](crosswalk.md).

## Ecosystem boundary

GTFS Scorecard is downstream of MobilityData's validator, not an alternative to
it. The validator owns specification and best-practice notices as GTFS evolves.
The scorecard consumes those notice codes for correctness and links users back
to their canonical rule documentation.

This project owns the separate `gtfs-scorecard-1.5` policy layer: category
weights, deductions, thresholds, grade bands, fix ordering, freshness and
rider-facing completeness measures, and optional realtime observations. Those
choices are versioned and inspectable, but they are not presented as an
official MobilityData grade or a context-free quality standard.

When a scorecard check overlaps a canonical validator concept, the canonical
notice and rule remain authoritative. Reusable measurement should be consumed
or contributed upstream where practical; presentation or scoring surface that a
maintained ecosystem project already provides better should be retired rather
than duplicated.

## Overall grade

Four categories with fixed weights:

| Category | Weight | Status |
|---|---|---|
| Correctness | 35% | Scored |
| Freshness | 20% | Scored |
| Rider experience completeness | 25% | Scored |
| Realtime quality | 20% | Scored where the agency publishes open RT feeds |

Categories not yet computed are excluded and the remaining weights
renormalized, so an agency is never penalized for a category the scorecard
hasn't measured. The same rule will apply per-agency when an agency has no
realtime feed: "Not yet published" is a neutral status, not a zero.

Freshness and rider experience read the feed's own contents, so an archive that
describes no service — no stops and no trips — cannot be measured for either.
Such a feed is **not graded at all**. Correctness could still score it, because
the validator has notices to report about what is missing, but a letter built on
correctness alone would describe a feed nobody read: an empty archive raises few
notices, so it would earn a *high* grade rather than a low one. "Could not be
read" is the only true answer, and it is the one published — the same refusal a
response body that is not a GTFS zip already gets. A feed with stops and trips
but no calendar at all is still a feed, and is still graded on what could be
measured.

Letter grades: A ≥ 90, B ≥ 80, C ≥ 70, D ≥ 60, F below.

### Linking findings to their canonical rule

Every finding that has a fix page is linked to its authoritative rule so the
Cal-ITP / state-DOT reader lands on the same source their statewide reports cite.
The mapping lives in `pipeline/src/scorecard_pipeline/rule_links.py` (one entry
per `docs/fixes/<code>.md`, kept in sync by `tests/test_rule_links.py`) and
points each finding at one of three authorities:

- a canonical **gtfs-validator notice** on the validator rules page, for findings
  that are validator notices (the link is `rules.html#<notice>-rule`);
- a **GTFS Best Practice** (gtfs.org), for scorecard completeness checks the
  validator does not flag because the field is valid GTFS when left empty;
- a **GTFS Schedule reference** section, where only the spec field defines the
  expectation.

Scorecard-computed findings that re-detect a validator concept name the canonical
notice as an alias (`scorecard_missing_feed_info_dates` →
`missing_feed_info_date`, `scorecard_no_feed_contact` →
`missing_feed_contact_email_and_url`). The links surface on each `/fix/<code>/`
page and on the agency findings list. See ADR 0024 for the verification record.

### Top 3 fixes

All findings across categories are ranked by score impact (the points the
finding deducts), tie-broken by how many feed rows it touches. The top three
are presented in imperative plain language with an effort hint. Wording for
each validator notice code lives in `notices.py`; codes without curated
wording fall back to a generic line that links the validator's rule
documentation, and the test suite pins that every code observed in the pilot
feeds has curated wording.

## Correctness (35%)

What it measures: how cleanly the feed passes the canonical MobilityData
validator. This is the same check Caltrans applies ("regularly yields no
errors in the GTFS Schedule Validator", an NTD Mandate / Caltrans Check item
in v4.0) and the same validator behind Cal-ITP's monthly reports.

Scoring: start at 100 and deduct per distinct notice code:

| Severity | Base deduction |
|---|---|
| ERROR | 12 |
| WARNING | 4 |
| INFO | 0.5 |

The deduction scales with how widespread the notice is: x1 for up to 5
instances, x1.5 up to 50, x2 beyond. Score floors at 0.

Why per-code rather than per-instance: small-agency notices usually share one
systemic cause (an export setting, a vendor default). Five hundred instances
of one warning is one fix, and should not zero the score; ten distinct error
codes is a genuinely worse feed than one. The gentle count multiplier keeps
widespread issues ranked above isolated ones.

The same rule bounds style notices. `mixed_case_recommended_field`, the
validator's capitalization recommendation, is a WARNING, so it costs at most 8
correctness points however many names it flags. That is 2.8 overall points with
all four categories measured, or 3.5 when realtime is not. VTA's published
2026-08-07 artifact shows the bound holding: 9,620 mixed-case instances cost
8.0 of the 60.5 correctness points it lost, and the F 49.4 came mainly from
freshness (3.3, two days of runway). Removing the mixed-case notice entirely
would have left that feed at F 52.9. No separate cap is applied to style
notices; ADR 0062 records why.

### Errors hidden by a file the validator could not read (rubric 1.6)

The validator skips every check that needs a file it could not fully read.
One short row in `stops.txt` is reported, and the errors that need stops
leave the report although nothing about them changed. Before rubric 1.6 those
errors stopped costing points, so a new mistake could raise the grade. Nassau
Inter-County Express went from F 48.4 to D 61.5 on such a day.

Each run now compares the validator's report with the agency's previous
record. A finding that record carried is still counted when this check does
not report it and a file the finding's check reads became unreadable since the
check that last reported it. Which files each check reads comes from the
validator's own source (`scripts/build_validator_dependencies.py` writes
`validator_dependencies.json`), and which file became unreadable comes from
the new unreadable-file notice. A notice raised while rows are loaded, such as
`mixed_case_recommended_field`, belongs to no check, so it is carried only when
a whole file could not be read (a missing file, an empty file, or an unreadable
header). A carried finding is deducted at the severity and count last
reported, and marked `not_rechecked` with that date. It stays until a check
can look again, and then it is either reported again or gone. The scorecard's
own findings (`scorecard_*`) read the feed directly and are never carried.

Limits: the file comes from the first five examples of each notice, so a
notice spread over more files may name only some of them. A notice that names
no file counts as the whole feed. Errors already hidden when rubric 1.6 took
effect are not recovered, because the record before them did not list them.
When the previous record cannot be read, nothing is carried. The table of
files is for validator 9.0.1 (rebuilt 2026-12-19) and must be rebuilt with every validator upgrade. The evidence is in
`docs/findings/2026-12-17-errors-hidden-by-unreadable-files.md`.

## Freshness (20%)

What it measures: how far into the future the feed remains usable, the
classic silent failure for small agencies. Caltrans v4.0 requires active
service at least 30 days into the future at all times (a Caltrans Check
item); the validator warns at 30 and 7 days out
(`feed_expiration_date30_days`, `feed_expiration_date7_days`).

Effective expiry = the earlier of `feed_info.feed_end_date` and the last
service date found in `calendar.txt` / `calendar_dates.txt` added service.
Using the earlier of the two catches both failure shapes: a feed_info window
that outlives actual service, and service that outlives a stale feed_info.
The second shape follows the GTFS reference, which says consumers should treat
schedule data outside the `feed_start_date` to `feed_end_date` window as not
authoritative. Freshness therefore scores the declared window.

The rule is not silent about which date it used. `expiry_limited_by` in the
freshness details names it (`feed_end_date`, `service_calendar`, or `both`).
When `feed_end_date` is the earlier date, the calendar runs past it, and the
feed has expired or has under 30 days left, the finding is
`scorecard_feed_end_date_before_calendar` in place of the expired or expiring
finding. It names both dates and asks the agency to correct `feed_end_date`,
since the service data is already published. Severity and points match the
finding it replaces, so the score and the fix order are unchanged. A short
`feed_end_date` with 30 or more days left raises nothing: GTFS recommends
publishing service past the window as a preview (ADR 0061).

Scoring:
- 60 or more days of runway: 100. Sixty days is double the Caltrans
  30-day floor, enough headroom for an agency that exports quarterly.
- 0 to 60 days: linear, so the score itself becomes the early warning
  (30 days of runway scores 50).
- Expired or no determinable end date: 0.
- Recently lapsed intermittent service is softened (floored at 50 with
  planned-transition framing), not zeroed. This applies when the service is
  declared seasonal or on-demand, and also when the calendars themselves
  encode distinct service periods — two or more spans separated by 14+
  service-free days — and the expiry lands exactly on one span's end
  (an academic-term feed pausing for break). The detected case carries its
  own finding code (`scorecard_planned_service_boundary`) with a "confirm
  your next service period is published" nudge. A feed expired more than a
  year is never softened, so this cannot hide a genuinely abandoned feed.
- Missing `feed_info` validity dates: minus 15, because without stated dates
  no app (and no scorecard) can warn the agency before riders notice.

**Only the agency's own feed is dated.** Freshness is measured from a feed
downloaded from the URL on file. When that URL cannot be downloaded, the feed
is "couldn't download" and its freshness is not measured; nothing is scored
from a copy held elsewhere. Grades scored before 2026-11-05 from a Mobility
Database mirror copy have freshness held out of the grade (`not_yet_measured`,
weight redistributed over the measured categories, as for unmeasured
realtime), never scored as 0 or as current, until the feed's own URL answers
again (ADR 0075).

**Open policy question: one curve for every publisher.** The 60-day curve is
anchored on the Caltrans 30-day rule and applies to every feed, everywhere.
It measures runway, not habit. An agency that republishes every two weeks
with a rolling 30-to-45-day window never lapses, yet it scores 50 to 75 here
on every snapshot, while an agency that exports once a quarter scores 100 for
most of the quarter and then falls off a cliff. Two published options would
address this: credit an observed republishing cadence, or keep the curve and
label it as the California rule when it is applied outside California. Both
change grades across the corpus, so neither is taken by an ordinary fix. A
change here goes through the governed rubric path below with a canary impact
report. Until then the curve stays as written.

**Mirror copies.** When the feed URL on file cannot be downloaded, the daily
run scores the Mobility Database's hosted copy instead. That copy can be months
or years old, so its calendar says nothing about the feed the agency publishes
today. A mirror copy's freshness is not graded, whether its service has ended,
is still current, or has no readable end date ([ADR 0075](decisions/0075-no-mirror-fallback-and-one-identifying-user-agent.md)):
it is shown as not measured, with the copy's service dates, and it does not
count against the grade, the same way unmeasured realtime is handled.
The first fix becomes the failed download itself (`scorecard_feed_download_failed`),
worded for the error the run saw, for example an expired HTTPS certificate.
Since ADR 0075 the daily run no longer reads mirror copies at all; the freshness
sweep holds the ones already published the same way. Every page and board
report scored from a mirror copy says so and prints the copy's service dates.

**Partial grades (rubric 1.5).** A grade whose freshness was held out this way,
or was not measured for any other reason (for example, a calendar that could
not be read), keeps its letter, computed from the categories that were measured, but it is
never shown bare. Every surface that prints the grade marks it "partial:
freshness not measured": agency pages, board one-pagers, call briefs, the paid
board report and bundle, both badges, search snippets, directory, program, and
map lists, citations, the MCP tools, and the API, dataset, CSV, parquet, and
history exports. Machine-readable surfaces carry it as `overall.grade_qualifier`
on the artifact and as a `grade_qualifier` field or column on flat rows, `null`
or empty for a full grade. Unmeasured freshness is never published as a number
or as "fresh": the freshness score is absent and `days_until_expiry` is null.
A partial grade is left out of cross-feed comparisons, which require measured
freshness.

An effective end date more than ten calendar years after the check is reported
as unusually distant. Ten years is a conservative review threshold chosen to
leave ordinary multi-year planning alone while surfacing sentinel-like dates
such as 2100. GTFS does not set this maximum, so this sits outside category
findings as a display and trust advisory. It does not change the freshness
score, grade, top-three fixes, finding prevalence, finding diffs, or fix
receipts. The scorecard keeps the exact end date and raw day count in the
artifact and adds `service_horizon_status` so pages and API consumers can avoid
presenting a very large countdown as evidence that the feed is actively
maintained. Presentation and API builders derive the same status from dated
legacy records whose explicit status is absent; records without usable date
evidence remain unknown. This status only detects an implausibly distant end
date. It says nothing about expiry: a feed that ran out years ago still reads
`within_review_threshold`. Whether a feed has expired is `expiry_status`
(`current`, `expiring_soon`, `lapsed`, `stale`, or `unknown`), published beside
it on catalog rows, the open dataset, the `api/v1/agencies.json` list, and the
MCP scorecard's freshness block.

## Rider experience completeness (25%)

What it measures: the fields riders feel directly, anchored to v4.0
Recommended items. Six components sum to 100; the two accessibility
components carry the most weight (40 together) on purpose — they are both
a values statement and the most common real gap in small-agency feeds.

| Component | Points | How scored |
|---|---|---|
| `wheelchair_boarding` on stops | 25 | share of stops marked 1 or 2 (blank/0 = unknown earns nothing) |
| `wheelchair_accessible` on trips | 15 | share of trips marked 1 or 2 |
| Fare data present | 15 | fare_attributes.txt or Fares v2 files non-empty; an agency marked fare-free is credited here, not docked |
| Readable stop names | 15 | share of stop names not written in ALL CAPS (4+ letter words; short tokens like "4 & B" don't count) |
| Headsigns | 15 | share of trips with a headsign: `trip_headsign`, or `stop_headsign` on every one of the trip's stop times; single-pattern, single-direction loops are credited when every trip on the route omits it and one stop pattern and shape show there is nothing to distinguish |
| Contact | 15 | half for a working agency_url, half for feed_contact_email/url in feed_info (v4.0 Recommended) |

GTFS gives a trip's destination text two homes. `trip_headsign` holds it for
the whole trip, and `stop_times.stop_headsign` holds it stop by stop, overriding
the trip value where the sign changes. A `stop_headsign` applies only to its own
row, so the scorecard credits a trip through `stop_headsign` only when every one
of its stop times carries one: then a rider sees a destination at every stop.
California's guidelines ask that "trip headsigns" match the signs riders see
without naming a field, so either home satisfies them. This pass streams
`stop_times.txt` and keeps only trip IDs, so it runs on feeds of any size
(ADR 0060). Artifacts keep `headsign_pct` as the literal `trip_headsign` share
and add `headsign_stop_headsign_trips`.

Loop applicability is optional, conservative analysis. The scorecard streams
`stop_times.txt` and only retains patterns for candidate trips. If the table is
more than 64 MiB uncompressed, the analysis is skipped and the ordinary
headsign check remains; a large feed never fails scoring or receives an
exemption without complete evidence.

### Reported but not graded

Seven further signals are computed and shown on the agency page, but carry no
points in this version, so they never move the grade. They surface real,
rider-facing detail and are framed as fixes. Each stays ungraded on purpose until
there are enough real feeds to calibrate a fair weight, and each has an ADR.

- **Accessibility sub-score** (ADR 0006). The two accessibility components above
  are also reported as their own 0-100 sub-score, so a reader sees accessibility
  on its own rather than blended into completeness. It reflects the same graded
  points and adds none; the chip and the sub-score key off it directly. The
  number states what the feed publishes, not whether a stop is physically usable.
- **Accessibility depth signals** (EXP-05, `pipeline/src/scorecard_pipeline/accessibility.py`).
  A second lens on the same category, modeled on the BlinkTag
  `gtfs-accessibility-validator`, that looks past whether an accessibility field
  is populated and asks whether it holds together: route-color/text-color
  contrast against the WCAG 4.5:1 bar, stop names a screen reader is likely to
  mispronounce with no `tts_stop_name` override, and whether a feed that models
  stations or entrances also carries `pathways.txt`/`levels.txt` so a wheelchair
  user's step-free route inside the station is describable. Shown as a small,
  zero-deduction "accessibility depth signals" list nested inside the
  accessibility sub-score above, framed as progress to make, never as a
  deduction or a failing grade for a small agency. Same "states it, does not
  certify usability" caveat as the sub-score above it.
- **Fare-free** (docs/add-your-agency.md). An agency that runs fare-free by policy
  is credited for the fare component and shown a neutral note in place of the
  "no fare data" finding. A deliberate policy is not a gap, the same way a missing
  realtime feed is shown neutrally.
- **Flexible service** (ADR 0007). Demand-responsive service (dial-a-ride, zones,
  on-request) is detected from the flex files, and the feed is checked for whether
  a rider can actually book a trip (a real-time rule, or a phone, link, or message
  saying how). A flex feed with no booking rules, or rules that never say how to
  book, gets a finding. Shown with a "Flexible service" chip.
- **Fares model** (ADR 0008). The fare model is classified as none, legacy (Fares
  v1), or Fares v2, and v2 feeds are checked for whether products are applied to
  trips via leg rules. A feed that publishes fare products but no leg rules shows
  riders no fare even though the validator passes it, so it gets a finding.
- **Station pathways and levels** (ADR 0009). For feeds that model stations or
  entrances, whether pathways and levels are present, including a step-free
  (elevator) route. A station feed with no pathways gets a finding; a flat
  stop-only feed, which is most small agencies, is never flagged. Shown with a
  "Station pathways" chip.
- **Shapes readiness** (US agencies, schema 1.5). Whether every trip carries a
  shape in shapes.txt, read against FTA's NTD shapes requirement (Full
  Reporters RY2025; Reduced, Rural, and Tribal Reporters RY2026). Like the
  NTD-readiness pillars, it is a data-quality heads-up, never an official
  determination.


## Realtime quality (20%)

Scored for agencies that publish openly accessible GTFS-Realtime feeds;
agencies without them keep the category out of their weighting entirely
(see Overall grade). The pipeline samples each endpoint a few times, at
least 30 seconds apart (docs/feeds.md polling etiquette), archiving the
raw protobufs.

| Component | Points | How scored |
|---|---|---|
| Reachability | 25 | each GTFS-Realtime feed kind configured for the agency is reachable and parseable on every sample; feed kinds the agency does not publish are neutral |
| Freshness | 25 | worst header-timestamp lag across samples; full credit at 60s or less (v4.0 asks for a 20s publish frequency; 60s allows fetch latency), zero at 10 minutes |
| Trip coverage | 35 | when TripUpdates is configured, the share of trips scheduled during the sampling window (agency-local time, including after-midnight service) that appear in it; v4.0 expects 100% |
| Position plausibility | 15 | when VehiclePositions is configured, the share of sampled vehicle positions within 250 m of their assigned trip's published route shape |

Feed kinds an agency does not publish are not treated as outages. Their dependent
components drop out too: a VehiclePositions-only publisher is measured on that
feed's reachability, freshness, and position plausibility, without TripUpdates
coverage deductions. Components a configured feed cannot measure in a window
(no trips scheduled, no vehicles seen, no shapes in the feed) also drop out and
the rest renormalize to 100; the summary says so. The point value shown for
each scored finding uses that same measurable denominator, so it matches the
finding's category-score impact and ranks top fixes consistently. Informational
findings remain worth zero points. If no sample from a configured endpoint
succeeds, dependent measures such as trip coverage are unmeasurable rather than
creating a second deduction for the same outage.

Schedule-vs-RT drift is also computed from each window: every sampled
TripUpdates prediction is compared with the static schedule (direct delay
fields used as-is; absolute predicted times resolved against the sample's
service date and the previous one, with a 6 hour sanity bound). The
distribution — observation count, median, p90 of absolute drift, and the
share inside the standard on-time band of 1 minute early to 5 minutes
late — is published in the category details and summary. Drift describes
operations at least as much as data quality, so it carries no points; it
becomes a finding only when p90 exceeds 30 minutes, which usually means
predictions are keyed to the wrong trips.

Service-alert content is also observed from each window's newest alerts
snapshot: how many published alerts carry plain header text, a description,
a stated cause and effect, and route or stop scoping, and how many ended
more than 30 days before the sample and are still being served. Alerts are
the one realtime payload riders read verbatim, so these observations are
published in the category details, and an ended-weeks-ago alert or a
textless alert appears as a fix with no point deduction. The checks are
mechanical (presence and dates, never style). Content carries no points
today; if a weight is ever proposed it enters through the governed
shadow-scoring path below, announced before it takes effect, like any
other rubric change. An agency publishing no alerts feed, or an empty one
(no current disruptions), is a normal state and is never penalized.

Agencies whose realtime exists but is key-gated show a neutral note in
place of a score until access is arranged.

Note: v4.0 sets no numeric latency threshold for RT staleness; the 20-second
publish frequency is its only numeric RT requirement. Do not cite a latency
number to Caltrans.

## Equity context (overlay, not graded)

The equity overlays add context, never points: the grade is the same whether a
feed serves a high-need area or a low-need one. They answer a different question
than the rubric, namely where weak data meets high transit need.

United States: per-state (and, where built, per-tract) American Community Survey
indicators (poverty rate, zero-vehicle households, and disability), mapped to a
need tier over the areas a feed's stops fall in (ADR 0015).

Canada: the Statistics Canada Canadian Index of Multiple Deprivation (CIMD, 2021,
Open Government Licence) at the Dissemination Area level. The served-area tier is
the stop-weighted quintile of the two transit-relevant CIMD dimensions, economic
dependency and situational vulnerability; the other two (residential instability
and ethno-cultural composition) are not treated as need, to avoid conflating
demographic composition with disadvantage. It is a within-Canada measure and is
not comparable to the US ACS tier (ADR 0027). The CIMD excludes the territories,
so a feed in Yukon, the Northwest Territories, or Nunavut reads as no-coverage
rather than a low score. Source: Statistics Canada, product 45-20-0001.

## Governed upgrades (validator and rubric changes)

The measuring stick never changes blind. Every validator release adds, removes,
or reclassifies notices, which moves grades for every tracked agency at once —
so a `VALIDATOR_VERSION` bump (or a rubric-weight change) must attach a canary
impact report before it lands. Run `scorecard canary --candidate-version
<X.Y.Z> --candidate-sha256 <digest>` (or dispatch the `validator-canary.yml`
workflow, which asks for the same two values): it dual-scores a
deterministic ~100-agency sample with the pinned and candidate validators over
identical feed bytes, and publishes the grade-shift histogram, the agencies
that changed band, and the notice-code drivers, plus a ready-to-paste
`METHODOLOGY_CHANGELOG` entry (`score.py`). Prepending that dated entry in the
same commit keeps every historical grade discontinuity attributable: a trend
reader can always tell a feed change apart from a methodology change.

The validator jar is pinned by version and by SHA-256 (ADR 0079). The scorer
checks the digest every time before it runs the jar, in the daily job and in
the GitHub Action alike, and stops if the bytes differ or the version has no
pinned digest. Moving the pin to a new release takes three steps:

1. Download `gtfs-validator-<X.Y.Z>-cli.jar` from the MobilityData release page
   and run `shasum -a 256` on it. Compare the result with the `sha256:` digest
   GitHub lists beside the asset on that page.
2. Run the canary with that digest, as above, and attach its report.
3. In the upgrade commit, add the version and digest to `VALIDATOR_JAR_SHA256`
   in `pipeline/src/scorecard_pipeline/validate.py`, set `VALIDATOR_VERSION`,
   and change the jar name and digest in `infra/compute/Dockerfile` and
   `infra/instant-score/Dockerfile`. `pipeline/tests/test_validator_pin.py`
   fails until all three agree.

Keep the digests of versions that published artifacts record, so
`scorecard reproduce` can still run the validator a past grade used.

Rubric 1.2's capability-aware Realtime correction has a checked
[fixed-corpus impact report](rubric-impact-1.2.md): a replay over 31 published
partial-feed artifacts projected 15 letter-band changes, with no downward
changes. The report records the formula, transition table, affected agencies,
and the limits of replaying rounded details instead of resampling live feeds.

Rubric 1.3 corrects a headsign false positive found through feed-producer
feedback in issue
[#180](https://github.com/ChelseaKR/gtfs-scorecard/issues/180). The bounded
before/after evidence and conservative loop-applicability rule are recorded in
[ADR 0041](decisions/0041-context-aware-loop-headsigns.md). The literal field
presence remains published separately from the context-adjusted score.

Rubric 1.4 corrects a second headsign false negative. TriMet's feed of
2026-09-24 publishes no `trip_headsign` on any of its 67,510 trips and a
`stop_headsign` on all 3,402,538 stop times, and the scorecard read that as no
headsigns at all, docking 15 rider-experience points. A trip whose every stop
time carries `stop_headsign` now counts as headed. See
[ADR 0060](decisions/0060-stop-headsign-counts-as-a-headsign.md). Rubric 1.4
also names the date behind an expiry: when `feed_info` ends before a calendar
that runs on, the expiry finding says so and asks for the one-field correction.
That change moves no score ([ADR 0061](decisions/0061-feed-end-date-before-calendar.md)).

Rubric 1.5 stops grading a Mobility Database mirror copy's calendar as the
agency's own, and marks the resulting grade "partial: freshness
not measured" wherever it appears (see Mirror copies and Partial grades under
Freshness). It changes no weight, deduction, or band. On the 2026-11-05 corpus,
99 published grades came from expired mirror copies; those records rescore on
the next run.

The rubric itself is versioned: the current `RUBRIC_VERSION` is `1.5`
(`pipeline/src/scorecard_pipeline/__init__.py`), stamped on every artifact,
and the dated `METHODOLOGY_CHANGELOG` in `score.py` records what each version
changed, so a trend reader can tell a feed change apart from a methodology
change.

Every artifact also carries a `scoring_profile` block with the stable profile
identifier `gtfs-scorecard-1.5`, the rubric version, and this provenance boundary.
The profile metadata is additive: it does not recalculate, rename, or move the
overall score, category scores, grade, or top fixes. Jurisdiction overlays are
not implemented by this contract.

Last verified: 2026-11-05 (guidelines v4.0, validator v8.0.1, rubric v1.5) ·
Recheck cadence: before each phase and before the rubric is cited publicly.
