# GTFS Scorecard history tables: data dictionary

Tables version 1.2, built from per-agency artifacts of schema 1.20 and earlier. Two tables, joined on agency_id and snapshot_date.

A null means the artifact did not record the value. It never means zero, and it
never means a license is permissive. A row with recompute_kind = freshness is a
freshness sweep: only the calendar dates were re-read that day, and the other
category scores are the previous full score's, carried forward.

Grades are comparable only within one scoring_profile_id, validator_version,
rubric_version, reader_archive_profile, and set of measured categories. The free
site's comparison rules (docs/comparison-policy.md) apply here unchanged.

## checks.parquet

| Column | Type | Meaning |
| --- | --- | --- |
| `agency_id` | VARCHAR | The feed record's id, the last part of its scorecard address. |
| `agency_name` | VARCHAR | The name the scorecard publishes for the record. |
| `country` | VARCHAR | ISO 3166-1 alpha-2 country; US for records that predate the field. |
| `subdivision_code` | VARCHAR | ISO 3166-2 state, province, or territory; null when unknown. |
| `subdivision_name` | VARCHAR | The subdivision's display name; null when unknown. |
| `mdb_id` | VARCHAR | Mobility Database id from the registry; null when none is pinned. |
| `ntd_id` | VARCHAR | FTA National Transit Database reporter id from the registry; null when none. |
| `snapshot_date` | DATE | The date of this check (the dated artifact's name). |
| `generated_at` | VARCHAR | When the artifact was written, ISO 8601 with offset. |
| `recompute_kind` | VARCHAR | freshness when this row is a freshness sweep that re-read only the calendar dates and carried the other categories forward; null for a full score. |
| `feed_fetched_date` | DATE | The date the scored bytes were downloaded; earlier than snapshot_date on a sweep row. |
| `artifact_schema_version` | VARCHAR | The per-agency artifact schema the row was read from. |
| `rubric_version` | VARCHAR | Rubric version the check was scored under. |
| `scoring_profile_id` | VARCHAR | Scoring profile id; compare grades only within one. |
| `scoring_profile_rubric_version` | VARCHAR | The profile's own rubric version. |
| `validator_version` | VARCHAR | MobilityData gtfs-validator release used. |
| `reader_archive_profile` | VARCHAR | How the archive was read: raw-v1 or flat-single-root-v1. |
| `grade` | VARCHAR | Letter grade derived from score, as the public trend derives it. |
| `grade_qualifier` | VARCHAR | 'partial: freshness not measured' when freshness was held out; null for a full grade. |
| `score` | DOUBLE | Overall score, 0 to 100. |
| `correctness` | DOUBLE | Correctness category score; null when not measured. |
| `freshness` | DOUBLE | Freshness category score; null when not measured. |
| `completeness` | DOUBLE | Rider-experience completeness score; null when not measured. |
| `realtime` | DOUBLE | Realtime category score; null when the agency publishes no realtime feed. |
| `categories_measured` | INTEGER | How many of the four categories this check measured. |
| `confidence_level` | VARCHAR | provisional, medium, or high; null before artifact schema 1.6. |
| `days_until_expiry` | INTEGER | Days of service left at the check; negative once expired; null when unknown. |
| `effective_expiry_date` | DATE | The earlier of feed_info end and the last service date; null when unknown. |
| `expiry_status` | VARCHAR | current, expiring_soon, lapsed, stale, or unknown, from days_until_expiry. |
| `service_horizon_status` | VARCHAR | within_review_threshold, unusually_distant, or unknown. |
| `feed_sha256` | VARCHAR | SHA-256 of the scored feed bytes. |
| `feed_size_bytes` | BIGINT | Size of the scored archive; null when not recorded. |
| `feed_static_url` | VARCHAR | The configured feed URL at the time of the check; a credential-like query value (a key, token, or signature) reads REDACTED. |
| `fetch_source` | VARCHAR | origin, mirror, or unknown: where the scored bytes came from. |
| `fetch_final_url` | VARCHAR | The URL that actually served the bytes; null when not recorded. A credential-like query value (a key, token, or signature) reads REDACTED. |
| `source_provenance` | VARCHAR | official, third_party, archive, or unverified; null before schema 1.18. |
| `stop_count` | INTEGER | Boardable stops read from stops.txt; null when not recorded. |
| `primary_mode` | VARCHAR | Trip-weighted primary GTFS mode; null before the mode profile existed. |
| `finding_count` | INTEGER | Rows in the findings table for this check. |
| `top_fix_code` | VARCHAR | The notice code ranked first among the fixes; null when none. |
| `license_id` | VARCHAR | License class from the registry's structured block; null when no block is on file. |
| `license_status` | VARCHAR | unreviewed, needs_review, or reviewed; null when no block. |
| `attribution_required` | VARCHAR | true, false, or unknown as the block records it; null when no block. |
| `redistribution_allowed` | VARCHAR | true, false, or unknown as the block records it; null when no block. |
| `share_alike` | VARCHAR | true, false, or unknown as the block records it; null when no block. |
| `license_terms_url` | VARCHAR | The publisher's terms, when the block links them. |
| `publisher_credit` | VARCHAR | The credit line the publisher asks for, when the block records one. |
| `license_note` | VARCHAR | The registry's prose note on the feed's terms; never a grant. |
| `license_notice` | VARCHAR | The share-alike reuse notice when the block affirms one; null means no share-alike license is recorded, not that the license is known or permissive. |

## findings.parquet

| Column | Type | Meaning |
| --- | --- | --- |
| `agency_id` | VARCHAR | Joins to checks.agency_id. |
| `snapshot_date` | DATE | Joins to checks.snapshot_date. |
| `category` | VARCHAR | correctness, freshness, completeness, or realtime. |
| `finding_index` | INTEGER | Position within the category's finding list, from 0. |
| `code` | VARCHAR | The notice code: a validator notice or a scorecard_ finding. |
| `severity` | VARCHAR | ERROR, WARNING, or INFO as the artifact recorded it. |
| `count` | BIGINT | Instances the finding counted; null when it has no count. |
| `points` | DOUBLE | Points the finding cost in its category; null when not recorded. |
| `owner` | VARCHAR | Who the fix most likely belongs to, as the scorecard words it; null when absent. |
| `top_fix_rank` | INTEGER | 1, 2, or 3 when the finding is one of the check's top fixes; null otherwise. |
| `reach_basis` | VARCHAR | What reach is counted against (stops, trips, routes, none); null before schema 1.19. |
| `reach_affected` | BIGINT | Instances affected; null when no share is countable. |
| `reach_total` | BIGINT | The published total the finding is counted against; null when none. |
| `reach_share` | DOUBLE | affected / total, 0 to 1; null when no share is countable. |
| `reach_reason` | VARCHAR | Why no share is given (feed_level, sampled_window, ...); null when one is. |

Attribution: GTFS Scorecard (gtfsscorecard.org), scored on top of the MobilityData gtfs-validator.
