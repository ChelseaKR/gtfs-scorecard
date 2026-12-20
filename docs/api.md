# Read API and data contract

The scorecard publishes static JSON, and that JSON is a public read API. Other
tools, dashboards, and an agency's own website can pull a grade without scraping
the page. This document is the contract those consumers depend on. The roadmap
(docs/roadmap.md, Year 3) makes it an intentional, versioned interface; this
file is the start of that.

## Where the data lives

On the deployed site, artifacts are served under `data/artifacts/`. When the
CloudFront origin is configured (ADR 0002), the same paths sit under the CDN
domain. A path below without a leading slash is relative to that base; a path
with one is served from the site root.

| Path | What it is |
| --- | --- |
| `index.json` | Every published feed record with its score/grade history. Powers the picker and trends. Each agency's `history` is its newest 120 points, oldest first (older checks stay in the dated archive and the history export). Index points carry no `feed_sha256` or `service_horizon_status`; read those from `latest.json`. |
| `directory.json` | Slim covered-set directory: per-scorecard grade, portable location, size tier, plus guarded corpus-wide, country/subdivision, and legacy place summaries. Individual percentiles are not published. |
| `changes/latest.json` | Canonical feed records whose grade or score moved under the same current producer contract since their last check. Auditable dated copies are retained at `changes/<date>.json`. |
| `<agency>/latest.json` | The most recent full scorecard for one agency. |
| `<agency>/<date>.json` | The scorecard for one agency on one date (`YYYY-MM-DD`). The publish rule allows at most the last 90 days before that agency's newest snapshot, plus its previous snapshot however old; in practice the site build carries only the committed history and the last two days from the bucket, so expect the newest two dates. Older dates are not served, and an `index.json` history date without a file is normal. |
| `<agency>/badge.svg` | Embeddable grade badge (see below). |
| `<agency>/badge.json` | The same grade in the Shields.io endpoint format, for custom badges. |
| `rollups/index.json` | Every published program rollup, summarized. |
| `rollups/<id>.json` | One rollup across many agencies. |
| `rollups/<id>.csv` | The same rollup's members as a spreadsheet (grade, score, expiry status, top fix) for a liaison's report. |
| `/catalog.json` | Flat list of every agency with grade, feed URL, freshness, identity, and provenance, in one request. |
| `/catalog.csv` | The same catalog as CSV. |
| `scoring.json` | Machine-readable methodology: category weights, grade bands, and the correctness severity deductions. |
| `/api/v1/coverage.json` | Separately named registry, organization-key, published-page, and scored-row counts. |
| `/schemas/artifact.schema.json`, `/schemas/catalog.schema.json`, `/schemas/directory.schema.json`, `/schemas/coverage.schema.json`, `/schemas/rollup.schema.json`, `/schemas/rollup-index.schema.json`, `/schemas/by-location.schema.json`, `/schemas/global-coverage.schema.json` | JSON Schemas (Draft 2020-12) for validating, in CI, the per-agency artifact, the catalog, the directory, the coverage counts, one rollup, the rollup index, the location rollups, and the global-coverage gate. |
| `/schemas/sync-source-metadata-1.1.schema.json`, `/schemas/sync-source-metadata-1.2.schema.json` | Immutable contracts for catalog-sync provenance sidecars. The original unversioned path remains the frozen 1.1 compatibility schema; new sidecars carry their exact versioned URL and schema digest. |

## License and attribution

The published scorecard data is offered under **CC-BY-4.0**. Reuse it, including
commercially, with attribution: "GTFS Scorecard (gtfsscorecard.org), scored on
top of the MobilityData gtfs-validator." The `catalog.json` and `directory.json`
documents carry `license` and `attribution` fields so the grant travels with the
data. The grade is a derived data-quality signal, not a compliance
determination.

A packaged export of the corpus's check-level and finding-level history, built
by `scorecard history-export` and licensed separately to the organization that
buys it, is described in [history-tables.md](history-tables.md). It is on sale
at [/data/history/](https://gtfsscorecard.org/data/history/), with a
[free sample](https://gtfsscorecard.org/data/history/#sample-h) of both tables
for three feed records, and nothing listed on this page changes because of it.

## Coverage and sampling frame

The scorecard scores feeds discovered through the Mobility Database plus a
curated set. An agency that publishes no GTFS, or that appears in no catalog, is
not scored and simply does not appear. Absence therefore means "not covered,"
never "failing." Do not infer a national denominator from the row count; it is
the covered set, not the universe of US agencies.

`/api/v1/coverage.json` makes the service's internal denominators explicit.
`configured_feed_records` and `active_canonical_feed_records` describe the
curated registry. `distinct_organization_keys` includes feed-ID fallbacks;
`provisional_organization_keys` says how many of those fallbacks still need
curation. `published_scorecard_pages` counts entries retained in the artifact
index, while `scored_latest_rows` counts latest rows with a numeric score.
These values can differ because removing a feed from the registry does not
erase its published history. The older `/api/v1/stats.json` `agency_count`
field remains for API v1 consumers and counts every row in that endpoint's
published score dataset. `comparison_eligible_count` names the narrower
producer-, methodology-, category-, and identity-safe denominator used for
score aggregates. Use `coverage.json` for registry, organization, and rendered
page counts.

## Versioning

Every artifact carries a `schema_version` (currently `1.20`). The rule for
consumers: tolerate added fields, and treat a change in the major version as a
breaking change worth pinning against. New fields are additive within a major
version. When a field's meaning changes or a field is removed, the major
version increments and the change is noted in the rubric changelog.

A JSON Schema for the per-agency artifact (`latest.json`, `<date>.json`),
`catalog.json`, and `directory.json` is published under `/schemas/`, so a
consumer can validate against it in CI and catch a breaking change as a test
failure. The pipeline enforces the artifact schema on its own output: every
artifact is validated against `artifact.schema.json` before it is written, so a
shape change cannot reach production without a schema update. `scoring.json`
exposes the category weights, grade bands, and severity deductions, so the
grade is reproducible rather than opaque.

The raw feed bytes behind a grade are archived too, deduplicated by the
`feed.sha256` every artifact already carries (content-addressed: one copy per
distinct hash, not per agency per day). The score job writes each new hash to
a local dedup store and, when a durable bucket is configured
(`RAW_ARCHIVE_BUCKET`, falling back to `ARTIFACTS_BUCKET`), to S3 as the
second, durable tier (`archive.py`). `scorecard reproduce <agency> <date>`
pulls the archived bytes for a published snapshot, re-runs the validator
version that artifact recorded, rescores it, and diffs the result against the
published grade, score, and category scores: the mechanism a disputed grade
or a validator-upgrade study cites. The archive is private to the pipeline;
public redistribution of a re-served copy is a separate, license-gated
decision (see `docs/ideation/02-large-scale-fixes.md`, FIX-02).

The flat analysis exports (`dataset.json`, `dataset.csv`,
`api/v1/agencies.parquet`) carry two version fields: `schema_version` is the
version of the flat export's own shape, and `pipeline_schema_version` is the
artifact schema (the `1.x` documented here) the export was derived from. A
citation should pin the release tag, which fixes both.

Flat export schema `1.2` adds `rubric_version`, `scoring_profile_id`,
`scoring_profile_rubric_version`, `validator_version`, and `feed_sha256`.
Together with the category columns, these fields let consumers build the same
single-producer, single-category-set, deduplicated comparison cohort as the
public summaries.

Flat export schema `1.3` adds `reader_archive_profile`. Legacy or absent values
resolve to `raw-v1`. Rows scored through `flat-single-root-v1` remain public
and filterable, but the default cross-feed aggregate cohort requires `raw-v1`
so a reader-view change cannot manufacture a trend or clearance claim.

Flat export schema `1.5` adds `expiry_status`, right after
`service_horizon_status`: the same bucket `catalog.json` publishes, derived from
the row's `days_until_expiry` (see Freshness fields below). It reaches
`dataset.json`, `dataset.csv`, `api/v1/agencies.json`, and
`api/v1/agencies.parquet`. Schema `1.6` is `1.5` plus `license_notice`, in the
same way `1.4` was `1.3` plus `license_notice`, so the version alone names the
column set.

Flat export schema `1.7` adds `grade_qualifier`, right after `grade`: `null`
(an empty cell in CSV) for a full grade, or `"partial: freshness not
measured"` when freshness was not measured (rubric 1.5). It reaches
`dataset.json`, `dataset.csv`, `api/v1/agencies.json`, and
`api/v1/agencies.parquet`. Schema `1.8` is `1.7` plus `license_notice`.

Flat export schema `1.4` adds `license_notice`, the last column. It appears only
in a build where at least one record's recorded license requires share-alike;
until then the exports have no such column. From flat export `1.5`, a build
with the column is schema `1.6` and one without it is schema `1.5`. On an affected
record it holds a short, plain-language reuse notice: it names the license and
says what share-alike asks of anyone who copies, adapts, or builds on the data
and shares the result (share it under the same license and credit the source).
An empty value means only that no share-alike license is recorded for that
record. It does not mean the license is known, and it does not mean the data is
free of conditions: a record whose license is unknown or unrecorded has an empty
`license_notice` too. Read the publisher's terms before reusing any feed's data.
The same notice appears on that record's scorecard page.

For citation, do not cite the live site: it changes daily. A monthly
`dataset-YYYY-MM` release (the `Dataset release` workflow) pins the flat
exports, the parquet file, the NTD rollup, this data dictionary, and
`CITATION.cff` to an immutable tag, so a paper's reference resolves to exactly
the bytes analyzed. Releases:
<https://github.com/ChelseaKR/gtfs-scorecard/releases>.

Changelog:

- `1.20` adds `overall.grade_qualifier` under rubric 1.5. It is present only
  when the grade is partial, and its one value today is
  `"partial: freshness not measured"`. The rule is one rule on every surface:
  the qualifier is present whenever the `freshness` category is not measured,
  whatever the reason. Usually the feed URL on file could not be downloaded
  and a Mobility Database mirror copy was scored instead, so freshness was
  held out of the grade rather than scored from that copy's dates; the held
  category then carries `reason` (`mirror_copy_expired` or `mirror_copy`) and
  the copy's own dates as `mirror_copy`, never a countdown. It is also present when the feed's calendar could not be read. The
  letter is still published, but it describes less of the
  feed than a full grade, so show it with the qualifier. The same value rides
  as `grade_qualifier` on index history points, `catalog.json` and
  `directory.json` rows, rollup members, the MCP search rows, and the flat
  exports, where it is `null` (empty in CSV) for a full grade. Unmeasured
  freshness is never published as a number: the `freshness` category score is
  absent and `days_until_expiry` is `null`. Additive.
  A freshness category held for a mirror copy has
  `status: "not_yet_measured"`, a `reason` (`"mirror_copy_expired"` when the
  copy's service has ended, `"mirror_copy"` otherwise), and a
  `mirror_copy` block with the copy's `service_start` and `service_end`, each a
  date or `null`. Those dates describe the copy, not the agency's feed, and no
  other category can carry them.
- `1.19` adds an optional `consequence` block to every category finding and
  `top_fixes` entry: the finding's network reach, plus annual rider-trips and
  served-area need as values or as `null` with a reason. The per-agency
  writer does not read the ridership snapshot or the need overlays, so
  those two carry `not_joined_here` there. See "Consequence block" below.
  The version bump rebuilds each unchanged feed's artifact once. Additive;
  grades, fix order, and the scoring profile are unchanged.
- `1.16` adds `reachable_kinds` to Realtime details and flattens exact
  TripUpdates, VehiclePositions, and ServiceAlerts latest-sample reachability
  into `api/v1/features.json`. It also exposes `realtime_fresh`, which is true
  only when the newest measured TripUpdates or VehiclePositions header was no
  more than 60 seconds old. These are sample observations, not uptime, content,
  accuracy, or trip-coverage guarantees. Additive; grades and the scoring
  profile are unchanged.
- `1.15` adds the versioned `fetch.reader_archive_profile` contract. `raw-v1`
  means Scorecard readers used the producer archive directly;
  `flat-single-root-v1` means they flattened one common root folder and trimmed
  surrounding filename whitespace. The optional
  `fetch.reader_archive_normalized` flag remains a simple disclosure for the
  latter. The feed hash, raw archive, and canonical validator input remain the
  producer's exact bytes.
- `1.14` adds `ferry_profile` to every ferry-serving feed. The ungraded block
  measures the ferry subset's terminal hierarchy, `stop_access`, published
  wheelchair fields, and bicycle and car carriage fields. It labels fare and
  configured realtime facts as whole-feed. Blank enum values remain unknown.
  Selected fields are also flattened into `api/v1/features.json`. Additive;
  grades and the scoring profile are unchanged.
- `1.13` adds a descriptive `mode_profile` to every current artifact. It
  reports route and trip counts by GTFS `route_type`, the trip-weighted primary
  mode, mixed-mode status, and ferry membership. The block is explicitly
  ungraded. The version bump rebuilds unchanged feeds once so mode filters do
  not confuse an older unknown measurement with an absent mode. Additive;
  grades and the scoring profile are unchanged.
- `1.12` adds the `translations` detail block to measured rider-experience
  completeness artifacts. The version bump makes unchanged-feed reuse rebuild
  each current artifact once, so translation availability does not remain
  unknown after deployment. Additive; grades and the scoring profile are
  unchanged.
- `1.11` adds `configured_kinds` and `kinds_configured` to Realtime category
  details. Together with `kinds_reachable`, they state the exact denominator
  behind capability-aware reachability scoring for partial GTFS-Realtime
  publishers. Additive.
- `1.10` adds `effective_expiry_date`, `service_horizon_review_years`, and
  `service_horizon_status` to freshness details; the status is also copied to
  catalog rows and the open dataset/API, and to index history in the bucket
  (the published `index.json` omits it from history points since 2026-11). An
  unusually distant service end date is a display and trust advisory, not a
  GTFS error, finding, or score deduction. Readers derive the same status for
  legacy rows when the field is absent but snapshot date and expiry evidence
  are present, so an existing artifact is safe on the first deployment.
  The downloadable dataset shape was `1.1` with the added status column.
  Additive.
- `1.9` broadens portable country fields from the initial US/Canada values to
  every assigned ISO 3166-1 alpha-2 country. Published schemas validate the
  stable alpha-2 shape; the generated global ISO vocabulary remains the
  stricter admission boundary for country and subdivision codes. Scores and
  the scoring profile are unchanged. Additive.
- `1.8` adds the required `scoring_profile` block to every per-agency
  artifact. It identifies the scoring contract independently from the API
  schema and states that its weights, deductions, thresholds, grade bands,
  and fix ranking are project choices, not worldwide authority. No existing
  score, category, grade, or top-fix field moved or changed. Additive.
- `1.7` adds portable agency location fields: ISO 3166-1 `country`, ISO 3166-2
  `subdivision_code`, and practitioner-facing `subdivision_name`. The legacy
  `state` field remains available for existing US consumers. The initial
  published values were `US` and `CA`. Additive.
- `1.7` introduced `state_percentile` on per-state rollups. Public percentile
  claims were subsequently retired. Current rollup payloads retain the field as
  `null` for compatibility and expose guarded comparison-cohort metadata
  instead. Historical 1.x documents may still contain the former integer.
- `1.6` adds a `confidence` block to every scorecard: a `level`
  (`provisional`, `medium`, or `high`) reading how much of the grade this run
  could measure, plus the measured category count, fetch source, realtime
  sampling depth, and snapshot age behind it. A legibility layer on the one
  grade, never a second grade. Additive.
- `1.5` adds `shapes_readiness` to every US agency artifact: shapes.txt
  coverage of trips, mapped onto FTA's July 2025 shapes.txt requirement
  (Full Reporters RY2025; Reduced, Rural, and Tribal Reporters RY2026).
  Additive.
- `1.4` carries identity and provenance on every catalog and directory row
  (`mdb_id`, `validator_version`, `rubric_version`, `retrieved_at`,
  `feed_sha256`) and a `license`/`attribution` on the catalog and directory
  documents. Additive.
- `1.3` exposed the freshness fields described below (`days_until_expiry` in
  index history, `expiry_status` in the catalog and rollup members). Additive.

## Scorecard shape (`latest.json`, `<date>.json`)

```jsonc
{
  "schema_version": "1.19",
  "rubric_version": "1.3",
  "scoring_profile": {
    "id": "gtfs-scorecard-1.3",
    "rubric_version": "1.3",
    "provenance": "GTFS Scorecard's project-authored weights, deductions, thresholds, grade bands, and fix ranking, informed by the California Transit Data Guidelines and the MobilityData gtfs-validator. It is not a worldwide standard or a compliance determination."
  },
  "validator_version": "9.0.1",       // the MobilityData gtfs-validator release used
  "agency": { "id": "barrie-transit", "name": "Barrie Transit (Ontario)",
              "country": "CA", "subdivision_code": "CA-ON",
              "subdivision_name": "Ontario",
              "operating_note": "optional curator-verified status; absent if unset" },
  "generated_at": "2026-06-12T13:25:01+00:00",   // when this grade was produced (retrieved_at in the catalog)
  "snapshot_date": "2026-06-12",
  "feed": { "static_url": "...", // the configured feed URL; credential-like query values read REDACTED
            "sha256": "...", "size_bytes": 0, "license_note": "...",
            "source_provenance": "official" }, // or archive, third_party, unverified
  "mode_profile": {
    "measured": true, "graded": false,
    "primary_mode": "ferry", "primary_mode_label": "Ferry",
    "modes": [
      { "key": "ferry", "label": "Ferry", "route_count": 2,
        "trip_count": 38, "trip_share_pct": 100.0 }
    ],
    "route_count": 2, "trip_count": 38, "is_multimodal": false,
    "has_ferry": true, "ferry_only": true
  },
  "ferry_profile": {
    "measured": true, "graded": false, "scope": "ferry_routes_and_trips",
    "route_count": 2, "trip_count": 38,
    "terminal_hierarchy": {
      "boarding_location_count": 8,
      "parented_boarding_location_count": 6,
      "parented_boarding_location_pct": 75.0,
      "referenced_station_count": 3
    },
    "stop_access": {
      "eligible_terminal_count": 6, "stated_count": 4, "stated_pct": 66.7,
      "direct_count": 2, "through_station_count": 2
    },
    "accessibility": {
      "terminals": { "total_count": 8, "stated_count": 6, "stated_pct": 75.0,
                     "allowed_count": 5, "allowed_pct": 62.5,
                     "not_allowed_count": 1, "not_allowed_pct": 12.5 },
      "trips": { "total_count": 38, "stated_count": 30, "stated_pct": 78.9,
                 "allowed_count": 28, "allowed_pct": 73.7,
                 "not_allowed_count": 2, "not_allowed_pct": 5.3 },
      "measures": "published_values_not_physical_usability"
    },
    "bikes": { "...": "same yes/no/unknown coverage shape over ferry trips" },
    "cars": { "...": "same yes/no/unknown coverage shape over ferry trips" },
    "fares": { "scope": "whole_feed", "fare_free": false,
               "model": "legacy", "applied": true },
    "realtime": { "scope": "whole_feed", "configured_kinds": ["trip_updates"],
                  "kinds_configured": 1 }
  },
  "overall": { "score": 84.1, "grade": "B",
               // distance to the grade-band edges: points up to the next letter's
               // floor (null for an A) and points above this band's own floor
               "margin_to_next_band": 5.9, "margin_to_lower_band": 4.1 },
  "fetch": { "source": "origin",      // "mirror" only before 2026-11-05 (ADR 0075); "unknown" for
                                      // snapshots downloaded before provenance recording
                                      // (fetch policy itself: gtfsscorecard.org/fetcher/)
             "final_url": "...",      // the URL that actually served the graded bytes; a
                                      // credential-like query value (a key, token, or
                                      // presigned signature) reads REDACTED (ADR 0066)
             "user_agent": "...",     // the User-Agent presented to that server
             "max_attempts": 4,       // configured attempt ceiling; omitted when unknown
             "origin_error": "...",  // exception that forced the mirror; only on older mirror fetches
             "auth": "env-ref",       // only when the feed URL needed a credential (registry
             "auth_kind": "header",   // fetch_auth): header, query, or basic. Never the
                                      // credential; final_url then carries no query string
             "reader_archive_profile": "flat-single-root-v1",
             "reader_archive_normalized": true }, // optional; Scorecard readers flattened one
                                                   // root folder/trimmed filename whitespace
  "confidence": { "level": "high",          // "provisional", "medium", or "high" — a word, never a letter or a number
                  "measured_categories": 4, "total_categories": 4,
                  "fetch_source": "origin", "rt_windows": 1, "feed_age_days": 0,
                  "notes": [ "All four score categories were measured this run.", "..." ] },
  "shapes_readiness": { "status": "ready",   // or "at_risk" / "not_ready"; US agencies only
                        "detail": "plain language", "fix": "present unless ready",
                        "total_trips": 0, "trips_with_shape": 0 },
  "categories": {
    "correctness":  { "name": "...", "status": "measured", "score": 0, "weight": 0.35,
                      "summary": "plain language", "findings": [ /* see below */ ],
                      "details": { /* category-specific */ } },
    "freshness":    { "...": "..." },
    "completeness": { "...": "..." },
    "realtime":     { "status": "not_yet_measured", "summary": "neutral note", "weight": 0.20 }
  },
  "top_fixes": [ { "rank": 1, "code": "...", "what": "...", "why": "...", "fix": "...",
                   "effort": "...", "severity": "WARNING", "count": 0 } ]
}
```

`scoring_profile.id` is the stable identifier consumers should use when they
need to compare like-for-like grades. It changes when the scoring contract
changes, while `schema_version` changes when the artifact shape changes. The
duplicated `rubric_version` makes the relationship explicit without requiring
consumers to parse the profile identifier. This block describes the one shared
profile only; it does not select or apply a jurisdiction overlay.

In a scorecard's `agency` block, an omitted `country` means the legacy `US`
default. The portable subdivision fields are optional when the primary
subdivision is not known. US artifacts may also carry `state` as a compatibility
alias; non-US artifacts do not use it. Consumers must treat `country` as an open
ISO 3166-1 alpha-2 value rather than an enum of the countries covered today. A
new country can appear within API v1 without changing the field's meaning or
type. The agency registry determines which countries currently have scorecards;
it does not determine which assigned ISO locations the data model can represent.
The write boundary validates codes against the packaged global ISO vocabulary.

A category is either `"status": "measured"` (has `score`, `summary`,
`findings`, `details`) or not measured (`"status": "not_yet_measured"` with a
neutral `summary` and no score). An agency without realtime is never a zero.

`feed.source_provenance` states the registry-backed relationship between the
configured URL and its publisher: `official`, `third_party`, `archive`, or
`unverified`. A recognized TransitFeeds URL is classified as an archive;
otherwise the registry's tri-state `is_official` evidence determines the value,
and absence stays unverified. A successful request is never ownership evidence.
This field is required on schema 1.18 artifacts and absent on older snapshots.

The `fetch` block states how the graded bytes were obtained. Every fetch since
2026-11-05 is `"source": "origin"`: when the feed URL on file fails, the run
records the feed as unreachable and publishes no new grade (ADR 0075).
`"mirror"` appears only on older artifacts scored from a MobilityData hosted
copy. On those, the freshness sweep holds freshness out of the grade
(`status: "not_yet_measured"`), since the copy's calendar is not the agency's;
the remaining categories are graded as before. `user_agent` records what was
sent: `gtfs-scorecard/<version> (+https://gtfsscorecard.org/fetcher/)` now, and
a desktop Chrome string on artifacts last downloaded on or before 2026-10-19.
The block is additive within schema 1.4 (consumers tolerate added fields, per
the versioning rule above).

The `confidence` block states how much of this grade the pipeline could
measure this run, not a second grade on top of it: `level` is always a word
(`provisional`, `medium`, or `high`), never a letter or a number, so it cannot
be mistaken for a second score. `measured_categories` and `total_categories`
state the breadth measured; `fetch_source` mirrors `fetch.source` above;
`rt_windows` is `1` when realtime was sampled this run; `feed_age_days` is how
old the scored snapshot was at scoring time; `notes` are the same
plain-language sentences shown in the scorecard page's "How we measured this"
panel. Absent on artifacts published before schema 1.6. Additive within schema
1.6.

The `shapes_readiness` block (US agencies only, schema 1.5) reads the feed's
shapes.txt coverage against FTA's NTD shapes requirement: `status` is `ready`
(every trip has a shape), `at_risk` (partial coverage), or `not_ready` (no
shapes), with a plain-language `detail` and, when not ready, a concrete `fix`.
Like `ntd_ready`, it is a data-quality heads-up, never an official
determination.

## Consequence block

From schema 1.19, every category finding and every `top_fixes` entry carries a
`consequence` block. It says what the finding costs, not only what is wrong,
and it states each number it does not have instead of filling one in.

```jsonc
"consequence": {
  "code": "scorecard_wheelchair_boarding_unknown",
  "reach": {
    "basis": "stops", "basis_label": "stops",
    "affected": 296, "total": 296, "share": 1.0,
    "total_source": "geo.stop_count", "reason": ""
  },
  "ridership": { "annual_rider_trips": null, "ntd_id": "90142", "reason": "not_joined_here" },
  "served_area_need": { "tier": null, "scale": "us_acs", "reason": "not_joined_here" },
  "line": "Fixing this covers all 296 stops in the feed.",
  "absences": ["This record does not store annual rider-trips. ...", "..."]
}
```

- `reach` divides the finding's `count` by the one published total that the
  finding is actually counted against (`basis`). A finding with no countable
  share has `basis: "none"` and a `reason` such as `feed_level`,
  `sampled_window`, or `validator_notice`. A count larger than its total is
  reported as `inconsistent_counts`, never as a share above 1.
- `ridership` is the feed's National Transit Database reporter's annual
  rider-trips. The NTD covers United States reporters only, so a feed
  elsewhere carries `outside_ridership_scope`: unknown, not zero. When more
  than one registry record claims the same reporter, each carries
  `duplicate_ntd_reporter` instead of the reporter's whole count.
- `served_area_need` is a need tier with the within-country `scale` that
  produced it (`us_acs` or `ca_cimd`). Tiers from different scales are not
  comparable, so no comparison is made across them.

Each of the three is either a value with an empty `reason` or `null` with a
non-empty one, and the schema rejects any other combination. An identifier or
label that does not apply (`ntd_id`, `scale`, `basis_label`, `total_source`) is
`null`, never an empty string, and a finding with `basis: "none"` never carries
a share. A consumer should read `null` as "not known here", never as zero.

`not_joined_here` means the step that wrote the record does not read that
input. It does not mean the data does not exist. Per-agency records are written
in the daily score shards, the daily freshness sweep, and a hand-run intraday
refresh. The ridership snapshot is
fetched later in the daily run, and the need overlays are built by their own
workflows, so every United States and Canadian record states those two as
`not_joined_here`. Absent on artifacts published before schema 1.19.

Ridership and need are joined when the agency page, call brief, board
one-pager, and evidence packet are built (issue #367). Each joined number names
its source and the date of its snapshot. The ridership snapshot records its NTD
report year and fetch date in `data/ntd-ridership.meta.json`, and the two need
overlays record `generated_on` (with `acs_year` for `equity.json` and `source`
for `canada-equity.json`). A snapshot that does not record its date is not
joined, and the page says so. The US tier comes from the state-level ACS
overlay (ADR 0015), so the page labels it as a statewide reading, not one for
the feed's service area. The joined values are a description of one feed. They
never rank agencies and never change a grade or the order of the fixes.

The app's scorecard page (`#/agency/<id>`) shows each finding's reach and the
reason for each of the other two, and it does not join the snapshots itself. It
words a share only when the block says it is known: an empty `reason`, a
`share` between 0 and 1, and counts that agree with it. Anything else, and any
`ridership` or `served_area_need` value that arrives without a source and date
beside it, reads as its reason in words. It links the agency page for the
joined figures. Its wording comes from `CONSEQUENCE_COPY` in
`web/src/generated/constants.js`, generated from `consequence.py`.

## Freshness fields

The `freshness` category's `details` carry the feed's validity window, and two
fields are surfaced for consumers:

- `details.days_until_expiry` (integer, or `null` when the feed states no end
  date): days until the feed's service window closes. Negative means it already
  expired that many days ago. Also copied onto each `index.json` history point.
- `details.effective_expiry_date` (ISO date, or `null`): the exact earlier date
  used from `feed_info` and scheduled service.
- `details.service_horizon_review_years` (integer): the documented ten-year
  review threshold used for this artifact.
- `details.service_horizon_status` (string, also on catalog and open-dataset
  rows; not on published `index.json` history points): `within_review_threshold`,
  `unusually_distant`, or `unknown`. Unusually distant means the effective end
  date is strictly more than ten calendar years after the check. The exact
  boundary stays within the threshold. This advisory is outside category
  findings, Top 3 fixes, finding prevalence, and finding diffs; it changes no
  score. It only detects an implausibly distant end date and says nothing
  about expiry: an expired feed reads `within_review_threshold` too, so do not
  read that value as "current". Read `expiry_status` for that. For legacy artifacts and rows without this field, consumers can derive
  it from the snapshot/date plus `effective_expiry_date` or
  `days_until_expiry`. Missing date evidence remains `unknown`.
- `expiry_status` (string): a stable bucket derived from `days_until_expiry`,
  published on `catalog.json` agencies and rollup members, on open-dataset rows
  (`dataset.json`, `dataset.csv`, `api/v1/agencies.json`, and
  `api/v1/agencies.parquet`, from flat export schema `1.5`), and in the MCP
  `get_scorecard` freshness block. Every surface computes it with the same
  function from the same day count. This is the field that says whether a feed
  has expired. One of:

  | Value | Meaning |
  | --- | --- |
  | `current` | 30+ days of service left |
  | `expiring_soon` | 1 to 30 days left |
  | `lapsed` | expired within the last year (likely still running) |
  | `stale` | expired over a year ago (source went quiet) |
  | `unknown` | no end date in the feed |

## Catalog (`catalog.json`)

One document listing every published feed record, for consumers that want the
whole picture in a single request rather than fetching each `latest.json`.

```jsonc
{
  "source": "https://gtfsscorecard.org",
  "schema_version": "1.19",
  "rubric_version": "1.3",
  "license": "CC-BY-4.0",
  "attribution": "GTFS Scorecard (gtfsscorecard.org), scored on top of the MobilityData gtfs-validator",
  "agencies": [
    { "id": "yolobus", "name": "Yolobus (...)", "country": "US",
      "subdivision_code": "US-CA", "subdivision_name": "California",
      "state": "California", "grade": "B", "grade_qualifier": null, "score": 84.1,
      "correctness": 90, "freshness": 85, "completeness": 72,
      "realtime": 88, "size_tier": "small",
      "national_percentile": null, "peer_percentile": null,
      "snapshot_date": "2026-06-12", "days_until_expiry": 120,
      "service_horizon_status": "within_review_threshold", "expiry_status": "current",
      "ntd_ready": "ready", "google_gate": "pass", "stops": 312,
      "mdb_id": "1234", "validator_version": "9.0.1", "rubric_version": "1.3",
      "scoring_profile_id": "gtfs-scorecard-1.3",
      "scoring_profile_rubric_version": "1.3",
      "retrieved_at": "2026-06-12T13:25:01+00:00", "feed_sha256": "...",
      "feed_url": "...", "top_fix": "...", "scorecard_url": "https://..." }
  ]
}
```

`catalog.csv` carries the key columns (including `mdb_id`, `country`,
`subdivision_code`, `subdivision_name`, and
`validator_version`). Use `mdb_id` to join a row to the Mobility Database rather
than matching on the scorecard's own slug or on the feed URL.

Three readiness fields ride on every catalog and directory row and are worth
consuming directly rather than re-deriving:

- `ntd_ready` (string): readiness for the FTA NTD GTFS requirement, rolled up
  from the published/valid/current/agency_id pillars. One of `ready` (all four
  pillars hold), `at_risk` (a recoverable gap: validator errors, service running
  out soon, or identity not checked), `not_ready` (unreachable, lapsed, no
  readable end date, or no nonblank agency_id). A
  data-quality heads-up, never an official determination; the agency's own
  D-10 certification is the official one.
- `google_gate` (string): whether the feed clears the Google/Apple Maps
  four-week service-coverage bar. One of `pass` (four or more weeks of service
  ahead), `at_risk` (under four weeks), `fail` (expired).
- `stops` (integer or null): boardable stop count read from the feed's
  stops.txt, a rough size signal alongside `size_tier`.
- `country` (string): ISO 3166-1 alpha-2 country code. It defaults to `US` for
  registry entries that predate the international location fields. The schema
  validates the portable alpha-2 shape, not a closed list of countries; clients
  should preserve unfamiliar valid codes.
- `subdivision_code` (string or null): ISO 3166-2 code for the agency's state,
  province, or territory, such as `US-CA` or `CA-ON`.
- `subdivision_name` (string or null): practitioner-facing subdivision name,
  such as `California` or `Ontario`. Use it for display; use
  `subdivision_code` for joins and grouping.
- `state` (string or null): legacy US display field retained for compatibility.
  Existing US consumers may keep reading it. New consumers should use
  `subdivision_code` and `subdivision_name`; do not treat a null `state` on a
  non-US agency as unlocated.

## Directory (`directory.json`)

The covered-set document the web app's overview reads: one record per published feed with
the same fields as a catalog row (identity, grade, freshness, readiness,
provenance, and size tier) plus a `summary` block with expiring and expired
counts, size-tier counts, and guarded score aggregates. The `comparison` object
states the required rubric, scoring profile, validator, `raw-v1` reader archive
profile, measured category set, and exclusions; unresolved duplicate feed identities do not influence medians
or grade distributions. `feed_records` counts every published row,
`scored_feed_records` counts the subset with a numeric score, and
`comparison_eligible_count` states the still-narrower score-aggregate
denominator. The legacy
`national_percentile` and `peer_percentile` keys remain present as `null`; no
individual percentile is published. It carries the same `license` and
`attribution` as the catalog. Prefer it over `index.json` when you want the
current coverage picture without the full per-feed history.

## Versioned cross-agency API (`api/v1/`)

The paths above are per-agency or whole-catalog. The `api/v1/` endpoints add the
cross-agency views a state program or app developer asks for, as small flat JSON
files under a versioned path. `v1` is a stability contract: fields may be added,
but existing fields keep their meaning and type, and a breaking change lands at
`api/v2`. Built from the same index, so the numbers match the pages (ADR 0013).

| Path | What it is |
| --- | --- |
| `api/v1/index.json` | The API's self-description: version, endpoint list, license, attribution. |
| `api/v1/openapi.yaml` | An OpenAPI 3.1 description of the paths in this document, referencing the JSON Schemas above where one exists. See the OpenAPI section below. |
| `api/v1/agencies.json` | Every published feed record's latest check in one list (id, name, date, grade, score, rubric and scoring-profile fields, validator version, reader archive profile, feed hash, category scores, days to expiry, service-horizon review status, and `expiry_status`). `realtime` is null when not measured. Read `expiry_status`, not the horizon status, to tell whether a feed has expired. |
| `api/v1/leaderboard.json` | Compatibility path for named changes. `top` and `bottom` are always empty; `most_improved` and `most_declined` compare a canonical feed only with its own prior check under the same rubric, scoring profile, validator, reader archive profile, and measured category set. |
| `api/v1/by-state.json` | Legacy U.S.-state rollups. `count` covers every U.S. published row in the state; `comparison_eligible_count`, median score, and grade distribution use the guarded comparison cohort. U.S. feeds without a known state group under `Unlocated`. |
| `api/v1/by-location.json` | Portable country rollups with nested ISO 3166-2 subdivisions. Each `count` covers every published row in that location; `comparison_eligible_count`, median score, and grade distribution use the guarded comparison cohort. Null codes collect rows whose curated location is unknown. |
| `api/v1/stats.json` | Covered-row count and current-feed share over every published row, plus average score, median score, and grade distribution over the guarded cohort. `comparison_eligible_count` and the `comparison` block state that narrower denominator and its exclusions. |
| `api/v1/equity.json` | United States-only state ACS need tiers (poverty, zero-vehicle, disability) joined to agency grades. Refreshed weekly from U.S. Census ACS; `acs_year` and `generated_on` date the overlay. |
| `api/v1/ids.json` | Identity crosswalk: every agency's scorecard slug joined to its Mobility Database id, NTD id, and feed URL, so grades join to either registry (or FTA data) without fuzzy matching. |
| `api/v1/ridership-impact.json` | United States-only quality context weighted by NTD annual rider-trips (ADR 0021). Weighting uses the guarded comparison cohort and only unique, unambiguous NTD reporter matches. `matched_ntd_reporters`, `total_feed_records`, and the duplicate-reporter exclusion fields disclose coverage; legacy `matched_agencies` and `total_agencies` keys remain as aliases. Present when the daily NTD fetch succeeded. |
| `api/v1/scoring.json` | The same machine-readable methodology as `scoring.json` at the artifact base (weights, grade bands, deductions), served under the versioned path. |
| `api/v1/accessibility.json` | Covered-set accessibility-data completeness: how many feeds populate wheelchair fields, overall and by portable country/subdivision. Backs the coverage section at `/adoption/#access`. |
| `api/v1/adoption.json` | Which optional GTFS capabilities (Flex, Fares v2, pathways, cEMV, and rider-facing translations) feeds publish, overall and by portable country/subdivision. Backs `/adoption/`. |
| `api/v1/features.json` | Every current feed record with filterable service modes, capability flags, translation languages, stop- and trip-level wheelchair-field completeness, ferry-subset capability measurements, latest-sample realtime endpoint-kind reachability and header freshness, portable location, identity, scorecard URL, and comparison eligibility. Unknown measurements are `null`, never `false`. Backs the consumer filters and CSV export in `/app/`. |
| `api/v1/global-coverage.json` | Auditable readiness gate for a bounded European GTFS Schedule beta. It lists the reviewed feed-record cohort, source and terms evidence, current-versus-threshold criteria, country balance, freshness and measurement exceptions, and explicit limits. `not_ready` is a valid result, not an API failure. |
| `api/v1/realtime.json` | Realtime reliability over sampled windows, overall and by portable country/subdivision. Backs `/realtime/`. Its `observed` block states when the observations behind it were taken — `newest_last_observation`, `median_last_observation` and `oldest_last_observation` across the monitored feed records, plus `feed_records_dated` and `feed_records_undated`. Read that, not `generated_at`, to judge how current the numbers are: `generated_at` is the build time and is rewritten at every render whether or not the monitor recorded anything. The three dates are null when no member records one, never the build date and never a zero. |
| `api/v1/problems.json` | The most common validator findings across the covered corpus, with prevalence counts. Its input contains findings without agency identity, so this endpoint has no geographic rows. Backs `/problems/`. |
| `api/v1/trend.json` | The covered-set quality time series. Backs the trend section at `/pulse/#trend`. `points` uses records the current rubric produced. An additive `rescored` block, present when `rescored-history.json` is published, carries a second series in which earlier-rubric records are rescored under the current rubric from stored data, with its method, coverage by reason, and reproduction control (ADR 0068). |
| `ntd.json` (linked from `api/v1/index.json` as `ntd_readiness`) | FTA NTD GTFS-readiness rolled up over tracked feed records, plus an additive `reporter_coverage` block counting **NTD reporters**, a different unit that must never be added to a feed-record count. `reporter_coverage` states its own denominator (`obligated_reporters`), how many reporters match a tracked feed, how many have a feed only in another open catalog, how many report a GTFS link to FTA that no catalog matched (`fta_link_reported`, self-reported and never fetched; `fta_links_read` says whether FTA's link table was read for the snapshot), and the low and high ends of the range with no GTFS link reported to FTA and no catalog match (with no catalog match alone when `fta_links_read` is false). Absent entirely when the committed snapshot does not declare `unit: ntd_reporters` or its tiers do not sum to its own denominator (ADR 0052). |
| `api/v1/status.json` | Intended cadence plus liveness outcomes restricted to the current published artifact index. Its `scope` block discloses included and excluded liveness records. |
| `api/v1/run-status.json` | Latest completed-run evidence. Aggregate counts retain that run's historical attempted set; named unreachable records are restricted to the current published catalog, with older records counted but not named. |
| `api/v1/canada-equity.json` | Canada served-area equity overlay (StatCan CIMD, ADR 0027), refreshed monthly. Appears once the monthly job has run; `source` and `generated_on` date the overlay. |

`features.json` keeps the feature-measurement denominator separate from the
score-comparison denominator. `capability_measured_count` and
`accessibility_measured_count` cover every current feed record with those
measurements. `translation_measured_count` counts rows rescored with the
translation detector; older rows keep `has_translations`, `translation_count`,
`translation_languages`, and `translated_tables` null. `mode_measured_count`
counts rows with the ungraded `route_type` profile; older rows keep
`primary_mode`, `modes`, `has_ferry`, and `ferry_only` null.
`ferry_profile_measured_count` counts ferry-serving rows carrying the ungraded
ferry profile. Its flat fields include ferry route, trip, and terminal counts;
`stop_access`, wheelchair, bicycle, and car completeness percentages; explicit
allowed percentages; the feed-level fare model; and configured realtime kinds.
Schedule fields use ferry routes and trips only. Fare and realtime fields
describe the whole feed, matching the scope labels in the artifact.
`realtime_trip_updates_reachable`, `realtime_vehicle_positions_reachable`, and
`realtime_service_alerts_reachable` are true only when that configured endpoint
kind responded in the latest scorecard sample. `realtime_reachable_kinds_list`
names those kinds. `realtime_fresh` describes the latest measured
TripUpdates/VehiclePositions header threshold, not ServiceAlerts content or an
uptime SLA. Legacy partial-count rows remain null per kind unless the exact
answer can be recovered without guessing.
`comparison_eligible_count` only describes whether scores share
the current producer contract, including the required `raw-v1` reader archive
profile; it does not control feature filtering. Combine
feature flags with AND logic. A wheelchair completeness threshold is inclusive,
except the `any` option in the web app, which means greater than zero. A null
value does not match a filter. Published accessibility metadata describes the
GTFS feed, not verified physical accessibility. Translation metadata describes
usable rows and language tags in `translations.txt`; it does not assess
linguistic accuracy or complete coverage of every customer-facing value.
Translation-language filters match an exact BCP 47 tag case-insensitively, so
`fr` does not imply a match for `fr-CA`.

`global-coverage.json` counts active canonical feed records whose structured
registry evidence was reviewed and approved for GTFS Schedule reuse. It does
not infer permission from free-form notes, catalog flags, or proposed metadata.
The European scope is the EU27 plus the United Kingdom, Switzerland, Norway,
Iceland, and Liechtenstein. The gate requires 250 reviewed records across 12
countries, no country above 40%, at least 95% of scorecards retrieved within
seven days, and complete translation-measurement, portable-location, identity,
and feature-denominator checks. Percentages over an empty cohort are `null` and
unmet. This is not a claim about all European transit, distinct agencies,
NeTEx, or service-calendar freshness. Provider terms remain attached to each
record; the endpoint's CC BY notice applies to the derived gate output.

In `api/v1/status.json`, `currently_clean_pct` is the current share of feed
records with no consecutive failed direct check. The legacy
`success_rate_pct` field remains as an equal-valued compatibility alias; it is
not a historical request-success rate. Its denominator is the records that
carry a direct-check result: a record with no failure count is reported under
`not_measured` and left out of the share, rather than counted as clean. When no
record carries one, the share is `null`. Neither direct liveness nor the daily
scoring run uses a mirror (ADR 0075).

Per-agency detail stays the published artifact (`<agency>/latest.json`); the API
does not duplicate it. Human-readable named changes and the corpus trend render
on [the coverage overview](https://gtfsscorecard.org/pulse/). Absolute score
rankings and individual percentiles are not published.

The `comparison` block on aggregate endpoints pins the required rubric,
scoring-profile id, validator version, `raw-v1` reader archive profile, and
measured category set. Overall scores
that use three categories are not mixed with scores that also measure Realtime.
The block also reports exclusion counts and the selected category-set cohort, so
consumers can audit why `comparison_eligible_count` is smaller than `count` or
`agency_count`.

### Portable geography on aggregate endpoints

`accessibility.json`, `adoption.json`, and `realtime.json` each add a
`countries` array. Every country row carries `country_code`, `country_name`,
that endpoint's metric fields, and a nested `subdivisions` array. Subdivision
rows carry `subdivision_code` (null when unknown), `subdivision_name`, and the
same metric fields. An unknown subdivision is retained as `Unlocated`; it is
never inferred from an agency name.

Their existing `states` arrays remain U.S.-only compatibility views with the
same row shapes and metric meanings. New consumers should use `countries`.
Historical source records that omit `country` remain U.S. records by the v1
contract. The additive country rows do not change overall counts, scores,
bands, samples, or grades.

`problems.json` is intentionally the exception. Its aggregation input contains
only finding lists after agency identity has been removed, so a geographic
split would require guessing or changing the upstream contract. It remains a
covered-corpus prevalence view until identity-carrying inputs are available.

### Bulk table and SQL (`api/v1/agencies.parquet`)

For arbitrary filters and joins, the same covered-set table is published as Parquet
at `api/v1/agencies.parquet`. A DuckDB or Athena user queries it directly with no
server:

```sql
SELECT grade, count(*) FROM 'https://gtfsscorecard.org/api/v1/agencies.parquet'
GROUP BY grade ORDER BY grade;
```

The pipeline ships the same engine: `scorecard query "<sql>"` runs DuckDB over
the dataset locally (the table is named `agencies`), and `scorecard query
--export agencies.parquet` writes the file. Install the query extra first:
`pip install 'gtfs-scorecard[query]'`.

### Scaling

The static JSON serves the bounded cross-agency reads; the Parquet table serves
arbitrary SQL over the covered dataset, both from object storage with no query
server (ADR 0013). A managed database follows only if interactive multi-tenant
queries genuinely appear. The decision and trigger are in
`docs/decisions/0013-static-public-api.md`.

### OpenAPI description (`api/v1/openapi.yaml`)

`api/v1/openapi.yaml` describes the paths in this document in OpenAPI 3.1, so a
client generator or an API catalog can read them without parsing prose. It
describes files, not a server: every operation is a `GET` of a static file,
and its one server entry is relative, so a fork's copy describes the fork.
Where a path has a JSON Schema under `/schemas/`, the operation references it
rather than repeating it. Where none exists, the operation says only that the
response is a JSON object, and this page stays the contract for its fields.

CI holds the description to this page in both directions: a path documented
here and not described there fails, and so does a path described there and
not documented here. CI also checks the description against the official
OpenAPI 3.1 schema, and checks the golden site's copy of each schema-backed
path against the schema the description names for it.

Deprecation follows the `v1` rule above, applied to paths. A path the
description lists is not removed within `v1`. A path being retired is first
marked `deprecated: true` in the description, with a note naming what
replaces it, and its removal is a breaking change that lands at `api/v2`. A
single file under a templated path can still disappear for the reasons the
HTTP contract below gives, such as a retired agency alias; that is not a
deprecation.

Typed Python and TypeScript clients generated from this description live under
`clients/`; see [typed-clients.md](typed-clients.md). They are not yet published
to PyPI or npm.

## Change feed (`changes/latest.json`)

For consumers that ingest transitions rather than diffing the whole catalog each
day. Lists active canonical feed records whose grade or score moved between two
checks under the same rubric, scoring profile, validator, reader archive
profile, and measured category set. Records with unresolved duplicate identities are omitted. Regressions come
first, then the largest move.
`changes/<date>.json` is an immutable dated copy only when it carries the full
comparison contract. Pre-contract snapshots were withdrawn because their named
moves could not be audited against rubric, scoring-profile, validator, reader-
archive-profile, measured-category, and canonical-identity boundaries.

This JSON contract covers grade and score moves only. The Atom feed at
`/changes/feed.xml` (the site root, not the artifact base) is deliberately wider: it also carries `export_change`
entries, meaning the feed file's own structure moved (a route left the export,
stops moved past 100 m, the service span shifted) whether or not that changed
the grade. Those entries are not in this JSON, so a consumer ingesting
`changes/latest.json` alone will not see them. Adding them here would widen a
published contract, which is a separate decision; the difference is stated
rather than left for a consumer to discover.

```jsonc
{
  "schema_version": "1.19",
  "license": "CC-BY-4.0",
  "generated_at": "2026-06-20T13:25:01+00:00",
  "feed_record_count": 1128,
  "comparison_eligible_count": 1000,
  "comparison": {
    "eligible_count": 1000,
    "required_rubric_version": "1.3",
    "required_scoring_profile_id": "gtfs-scorecard-1.3",
    "required_validator_version": "9.0.1",
    "required_reader_archive_profile": "raw-v1",
    "required_measured_categories": ["correctness", "freshness", "completeness"]
  },
  "count": 2,
  "changes": [
    { "id": "...", "name": "...", "from_grade": "B", "to_grade": "D",
      "from_score": 85.0, "to_score": 62.0, "score_delta": -23.0,
      "regressed": true, "since": "2026-06-18", "date": "2026-06-19" }
  ]
}
```

## Rollup shape (`rollups/<id>.json`)

```jsonc
{
  "schema_version": "1.19",
  "rollup": { "id": "california", "name": "California agencies" },
  "agency_count": 2,
  "average_score": 78.2,
  "grade_distribution": { "B": 1, "C": 1 },
  "comparison": { "eligible_count": 2, "excluded_count": 0,
                  "required_rubric_version": "1.3",
                  "required_scoring_profile_id": "gtfs-scorecard-1.3",
                  "required_validator_version": "9.0.1",
                  "required_reader_archive_profile": "raw-v1",
                  "required_measured_categories":
                    ["correctness", "freshness", "completeness"] },
  "state_percentile": null,
  "needs_attention": 1,
  "expired": { "lapsed": 1, "stale": 0, "total": 1 },
  "members": [ { "id": "...", "name": "...", "score": 0, "grade": "C",
                 "snapshot_date": "...", "needs_attention": true,
                 "days_until_expiry": -30, "expiry_status": "lapsed", "top_fix": "..." } ],
  "common_fixes": [ { "code": "...", "fix": "...", "agencies": 2 } ]
}
```

Members needing attention come first, ordered by rider impact when known and
then by name; other members are alphabetical. `average_score` and
`grade_distribution` use only the canonical, non-duplicate cohort under the
single rubric, scoring profile, validator, and measured-category set described
by `comparison`, including its required `raw-v1` reader archive profile.
`state_percentile` is retained as null for v1 compatibility.
Country rollups (ids like `country-ca`) additionally carry `country_code`
(ISO 3166-1 alpha-2) and `country_name` inside `rollup`; both are absent on
every other rollup. Additive. A country rollup's cohort is the reviewed feed
records tracked in that country, not the country's operators, routes, or
public transport network, and it is not a claim of country coverage.
`expired` counts the members whose feed
has run out, split into recently lapsed and long stale. `common_fixes` lists
fixes shared by more than one comparison-eligible member, so excluded legacy or
duplicate records cannot inflate a program-wide fix count.
`annual_trips` is `null` for every member when multiple feed records claim the
same NTD reporter id, so a reporter's rider count is never assigned twice or
used to break the worklist order ambiguously.

## Badge

`<agency>/badge.svg` is a self-contained SVG grade badge. Embed it as an image
that links back to the scorecard, using the canonical domain so it stays stable
for whoever embeds it:

```markdown
[![GTFS quality](https://gtfsscorecard.org/data/artifacts/yolobus/badge.svg)](https://gtfsscorecard.org/agency/yolobus/)
```

The badge regenerates each day with the rest of the artifacts, so it always
shows the current grade. Its accessible name is "GTFS quality: <grade> <score>".
When the feed has expired or is expiring, the badge appends a status segment
("feed expired" or "expires soon") and its accessible name gains the status in
parentheses, so a stale feed reads at a glance, not only by its letter.

### Named badge for an agency's own site

`https://gtfsscorecard.org/agency/<agency>/badge.svg` is a larger badge
(320 by 58 pixels) served beside each scorecard page. It names the agency and
shows the grade letter, the score out of 100, and the date of the check, the
same values the scorecard shows. Each agency page offers it as a copy-paste
HTML or Markdown snippet that links back to that page:

```html
<a href="https://gtfsscorecard.org/agency/yolobus/"><img src="https://gtfsscorecard.org/agency/yolobus/badge.svg" width="320" height="58" alt="Yolobus: current GTFS data quality score from GTFS Scorecard"></a>
```

When the record has no usable grade and score, or its last check is more than
14 days old, the badge says "No current score" and, when known, the date of
the last check. It never shows a letter or a number in that case. The snippet's
alt text names the agency but no grade, because pasted markup is never updated.
The file is static: no script, cookie, external resource, or tracking
parameter. It regenerates with each site render and is served with the site's
normal caching.

`<agency>/badge.json` carries the same grade in the
[Shields.io endpoint format](https://shields.io/badges/endpoint-badge)
(`{ "schemaVersion": 1, "label": "GTFS quality", "message": "B 84.1", "color": "green" }`),
so a consumer can render a custom-styled badge:

```
https://img.shields.io/endpoint?url=https://gtfsscorecard.org/data/artifacts/yolobus/badge.json
```

## Gate a feed in CI

A feed-deployment repository can score a candidate feed before publishing and
fail the build on a low grade or an imminent expiry, using the same scoring the
site uses (no on-demand public endpoint; it runs in your own CI):

```bash
uvx --from gtfs-scorecard scorecard try "$FEED_URL" --country CA \
  --min-grade B --min-days-to-expiry 30
```

That is the whole install: `uvx` fetches
[`gtfs-scorecard`](https://pypi.org/project/gtfs-scorecard/) from PyPI. To run
code on `main` that is not released yet, point `--from` at the repository
instead:
`uvx --from "git+https://github.com/ChelseaKR/gtfs-scorecard#subdirectory=pipeline" scorecard try ...`.

Add `--sarif out.sarif` to also write the validator's notices as SARIF 2.1.0,
one result per notice code, with the file and row for as many instances as the
validator sampled and the true instance total in the message. A feed that could
not be read writes a SARIF with an unsuccessful invocation and the reason, never
an empty successful one — an empty SARIF is indistinguishable from a clean feed.
`--sarif-base` prefixes the member path when the feed lives in a subdirectory of
the repository being annotated.

`--country` accepts an assigned ISO 3166-1 alpha-2 code and defaults to `US` so
existing commands retain their behavior. It is passed to the MobilityData
validator and written into the ad-hoc artifact. The command prints the grade,
category bars, and top fixes, and exits non-zero
when a threshold is not met. `--min-grade` and `--min-days-to-expiry` are
optional; with neither, it just reports.

## Compare two artifacts (`scorecard diff`)

Two dated artifacts can be compared directly, and the comparison decides
whether the pair is the same measurement before it reports anything:

```bash
uvx --from gtfs-scorecard scorecard diff \
  https://gtfsscorecard.org/data/artifacts/yolobus/2026-06-01.json \
  https://gtfsscorecard.org/data/artifacts/yolobus/latest.json \
  --format json
```

Each operand is a file path, an `https` URL, or `agency@YYYY-MM-DD` /
`agency@latest` resolved against a local artifacts directory.

A pair is comparable only when both artifacts agree on **all** of
`rubric_version`, `scoring_profile.id`, the scoring profile's own
`rubric_version`, `validator_version`, the reader archive profile, and the set
of categories whose `status` is `measured`. This is the same producer contract
`changes/latest.json` and the site's "What changed" section use, and it is
stated in prose in `docs/comparison-policy.md`. A field an artifact does not
state is **not** treated as agreement: absent is not equal, and reading it as
equal is how a methodology change gets published as a change in a feed.

Exit codes: `0` no regression, `1` regressed, `2` not comparable, `3` an operand
could not be read. `3` is deliberately separate from `2`, because "these are
different measurements" is a verdict about two artifacts and "I never got one of
them" is not a verdict at all.

The JSON payload always carries `comparable`, `reasons`, `explanations`, `prev`,
and `curr`. When `comparable` is `false` it carries **no** `overall` and **no**
`findings` object — an empty findings object would read as "nothing changed",
which is the one thing that must not be said across a contract boundary. It
carries `no_longer_measured` instead, listing findings whose category the newer
run did not measure. Those did not clear; nobody looked at them.

## HTTP contract

- Served over HTTPS as `application/json` with `Access-Control-Allow-Origin: *`,
  so the artifacts are fetchable directly from a browser or an edge function.
- Dated artifacts (`<agency>/<date>.json`) are immutable once written, so a
  consumer can pin a specific date as a stable reference. The publish rule
  allows at most the last 90 days before the agency's newest snapshot, plus its
  previous snapshot however old; in practice the site build carries only the
  committed history and the last two days from the bucket, so the newest two
  dates are served and older dates return not found (GitHub Pages limits a site
  to 1 GB). The committed history is not deleted.
- Published JSON is compact, with no indentation: the same objects as the
  bucket's pretty-printed copies, in the same key order. `index.json` carries
  each agency's newest 120 history points, without `feed_sha256` or
  `service_horizon_status`; both stay on `latest.json` and every dated snapshot.
  `latest.json`, `catalog.json`, and `directory.json` are rewritten when a
  scoring run completes; `/api/v1/status.json` and `/api/v1/run-status.json`
  disclose the observed freshness and latest completed run.
- When a feed record becomes a retired alias, its unversioned current files
  (`latest.json`, badges, conformance files, and route geometry) are removed
  and return not found. Its date-shaped score snapshots remain historical
  evidence under the normal retention policy. Consumers must use the current
  index rather than treating an old agency slug as a standing current record.
- Each row's `retrieved_at` (and a scorecard's `generated_at`) is the authority
  on freshness; read it rather than re-fetching on a loop.

## Etiquette

The data is scheduled to refresh once a day. There is no value in polling it
more often than that, and the CDN caches for a few minutes regardless.
Consumers should read `generated_at`/`retrieved_at` and the status endpoints
rather than assuming the schedule completed or re-fetching on a tight loop.
