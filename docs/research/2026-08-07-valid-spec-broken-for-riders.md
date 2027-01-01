# Valid Spec, Rider-Facing Gaps: Empirical Findings Across 2,174 Public GTFS Feeds

**Snapshot date:** `2026-08-07` (committed corpus snapshot in `data/artifacts/`)  
**Validator baseline:** MobilityData `gtfs-validator` `8.0.1`, GTFS Scorecard rubric `1.3` (`schema_version` `1.17`)  
**Scope note:** Dated practitioner research brief over feed-level structural measurements. This brief contains no agency rankings and no vendor leaderboards.

## Why this study exists

Small and rural transit managers often hear one question when a GTFS Schedule zip is delivered or exported: "Did it pass the validator?" Passing schema validation is necessary, because broken CSV headers, invalid coordinates, or dangling foreign keys can prevent a consumer from parsing a feed at all.

Passing schema validation is not sufficient for a rider trying to plan a trip tomorrow morning. A GTFS zip can produce zero `ERROR`-severity notices in the canonical MobilityData `gtfs-validator` while its service calendar ended months ago, its active calendar covers fewer than the 28 days major consumer trip planners expect, orphan stops sit disconnected from every trip, or every stop and trip leaves wheelchair accessibility unstated (`0` or blank).

To measure how often schema validity diverges from rider usability in practice, we evaluated all 2,174 scored public GTFS Schedule feeds in the committed `2026-08-07` GTFS Scorecard snapshot.

## Headline finding

Out of 2,174 feeds with measured correctness, **1,689 feeds (77.7%) pass MobilityData `gtfs-validator` with zero `ERROR`-severity notices**.

Among those 1,689 zero-error feeds:

- **397 feeds (23.5%)** have a service-horizon problem right now: **269 feeds (15.9%)** are already expired (`days_until_expiry <= 0`), and another **128 feeds (7.6%)** have only `1` to `27` days of scheduled service left.
- **499 feeds (29.5%)** carry at least one graph routability defect (orphan stops that no trip visits, or single-stop trips that cannot carry a rider from an origin to a destination).
- **764 feeds (45.2%)** have either a calendar-horizon gap (expired or under 28 days) or a graph routability defect despite zero validator errors.
- **1,204 feeds (71.3%)** publish `0%` stated wheelchair accessibility across both `stops.txt` and `trips.txt`, leaving riders who use wheelchairs with "accessibility unknown" across trip planners.
- **1,440 feeds (85.3%)** exhibit at least one of those four primary rider-facing gaps (expired calendar, `< 28`-day horizon, routability defect, or `0%` stated wheelchair fields) despite passing `gtfs-validator` with zero `ERROR` notices.

## Table 1: Rider-facing gaps among feeds with zero validator errors

| Condition among zero-error feeds | Feeds | Share of zero-error feeds |
| --- | ---: | ---: |
| Zero `ERROR` notices in MobilityData `gtfs-validator` | 1,689 | 100.0% |
| Service calendar already expired (`days_until_expiry <= 0`) | 269 | 15.9% |
| Active calendar covers `1` to `27` days (below 28-day trip-planner bar) | 128 | 7.6% |
| Expired or under 28 days combined | 397 | 23.5% |
| Graph routability defect (orphan stops or single-stop trips) | 499 | 29.5% |
| Calendar horizon gap or routability defect | 764 | 45.2% |
| `0%` stated wheelchair accessibility on both stops and trips | 1,204 | 71.3% |
| No fare tables published (excluding declared fare-free feeds) | 792 | 46.9% |
| At least one of: expired, `< 28` days, routability defect, or `0%` wheelchair | 1,440 | 85.3% |

## Service-horizon taxonomy across the corpus

Silent calendar expiration remains the single highest-impact failure mode for small transit feeds: buses still run on the street, the URL still returns HTTP 200, and the zip still passes schema validation, yet consumer trip planners drop the agency once active service dates run out.

At the opposite extreme, a smaller group of feeds set `calendar.txt` or `feed_info.txt` end dates decades into the future (for example, `2099-12-31`). Naive freshness checks count those feeds as fresh forever even when underlying schedules have not been touched in years. GTFS Scorecard separates those records under `service_horizon_status = "unusually_distant"` so placeholder dates do not masquerade as maintained schedules.

Across the 2,168 feeds in the snapshot where freshness was measurable (6 feeds lacked parseable calendar tables and failed correctness earlier):

## Table 2: Service-horizon distribution across freshness-measured feeds

| Service horizon bucket | All measured feeds | Share of measured feeds |
| --- | ---: | ---: |
| `28+` days forward (within review threshold) | 1,504 | 69.4% |
| `14` to `27` days forward | 128 | 5.9% |
| `1` to `13` days forward | 27 | 1.2% |
| Expired (`<= 0` days remaining) | 470 | 21.7% |
| Multi-year placeholder (`unusually_distant`) | 39 | 1.8% |
| Total freshness-measured feeds | 2,168 | 100.0% |

More than one in five measured public feeds (21.7%) had already expired as of the snapshot date, and another 7.1% (155 feeds across the `1` to `27` day buckets) sat inside the 28-day renewal window where missed exports turn into dropped service in trip planners.

## What this means for agency staff and state liaisons

1. **Treat "zero validator errors" as gate one, not acceptance.** When reviewing a vendor export or quarterly update, pair schema validation with four acceptance questions: Does active service extend at least 28 to 60 days ahead without a multi-year placeholder date? Can every published stop and trip actually route a rider? Are `wheelchair_boarding` and `wheelchair_accessible` explicitly populated (`1` or `2`) rather than left blank or `0`? Do the bytes differ from the last published archive when a schedule change was expected?
2. **Verify draft zips before overwriting the public URL.** Dropping a candidate zip into the client-side pre-publish checker at `/check/?agency=<id>` compares the draft directly against the agency's live published scorecard in the browser (including SHA-256 duplicate-file detection, calendar horizon delta, wheelchair field coverage, and current top fixes) before anything is uploaded.
3. **Separate presence from physical usability on accessibility fields.** Populating `wheelchair_boarding` in `stops.txt` tells trip planners what the agency states about a stop; it does not certify ADA physical pad dimensions or curb ramps on the ground. Even so, leaving 100% of stops and trips as `0` (unknown) guarantees riders who need step-free boarding receive no guidance at all. Starting with the agency's 10 busiest stops and a fleet-wide default on `trips.wheelchair_accessible` (where every vehicle in service is lift- or ramp-equipped) closes the most common completeness gap fast.

## Reproducing every number in this brief

Every count and percentage above is computed deterministically offline from the committed artifact tree in this repository. Run from `pipeline/`:

```bash
uv run python scripts/corpus_empirical_brief.py
uv run python scripts/corpus_empirical_brief.py --json
uv run python scripts/corpus_empirical_brief.py --check-doc ../docs/research/2026-08-07-valid-spec-broken-for-riders.md
```

For researchers working from the flat Parquet export (`web/api/v1/agencies.parquet`) with DuckDB, the equivalent horizon breakdown over the current catalog snapshot runs in one query:

```sql
SELECT
  CASE
    WHEN days_until_expiry IS NULL THEN 'unmeasured_or_placeholder'
    WHEN days_until_expiry <= 0 THEN 'expired'
    WHEN days_until_expiry < 14 THEN 'days_1_13'
    WHEN days_until_expiry < 28 THEN 'days_14_27'
    ELSE 'days_28_plus'
  END AS horizon_bucket,
  COUNT(*) AS feeds
FROM read_parquet('web/api/v1/agencies.parquet')
GROUP BY 1
ORDER BY feeds DESC;
```
