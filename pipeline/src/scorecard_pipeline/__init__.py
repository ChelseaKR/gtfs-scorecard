"""Scoring pipeline for the small-agency GTFS quality scorecard."""

from .instance import BASE_URL as _BASE_URL
from .instance import SITE_NAME as _SITE_NAME

# 1.20: additive overall.grade_qualifier ("partial: freshness not measured")
# when a mirror copy's freshness is held out of the grade (rubric 1.5),
# carried on index history, catalog and directory rows, rollup members, and
# the flat exports as grade_qualifier, so a partial letter is never shown bare.
# 1.19: additive consequence block on every category finding and top fix:
# network reach computed from the artifact, plus annual rider-trips and
# served-area need as values or explicit absences. The per-agency writer
# joins neither of the last two, so it states them as not_joined_here, never
# as zero (issue #367). Grades and the scoring profile are unchanged.
# 1.18: additive feed.source_provenance classification, separating registry
# evidence about an official, third-party, archived, or unverified configured
# source from fetch.source (how this run obtained the bytes), plus a versioned
# conformance credential so derived public guidance can be migrated safely.
# 1.17: additive headsign applicability details: the published share, scored
# share, applicable trip count, and narrowly evidenced loop exemptions.
# 1.16: additive exact reachable_kinds in Realtime details. The feature API
# flattens per-kind reachability and latest-sample header freshness for
# evidence-bounded product filters; no scoring field or threshold changed.
# 1.15: additive versioned reader_archive_profile fetch provenance. raw-v1 is
# the legacy/default producer archive; flat-single-root-v1 is the bounded view
# for one noncanonical root. Raw hash/archive/validator input stay unchanged.
# 1.14: additive ungraded ferry capability profile for ferry-serving feeds,
# including terminal hierarchy, stop_access, accessibility, vehicle carriage,
# fare publication, and configured realtime kinds.
# 1.13: additive ungraded route-mode profile, so unchanged feeds are rebuilt
# once to populate mode filters and establish a shared presentation contract.
# 1.12: additive translations detail in completeness artifacts, so unchanged
# feeds are rebuilt once to populate the feature API's translation measurements.
# 1.11: additive configured_kinds and kinds_configured in Realtime details, so
# machine consumers can interpret kinds_reachable against the exact set an
# agency publishes under capability-aware partial-feed scoring.
# 1.10: additive effective_expiry_date, service_horizon_review_years, and
# service_horizon_status in freshness details; the status also rides on index
# history, catalog rows, and the open dataset/API. It classifies end dates more
# than ten calendar years beyond a check as an advisory outside rubric findings.
# 1.9: country fields accept every assigned ISO 3166-1 alpha-2 jurisdiction;
# schemas describe that portable shape while the generated ISO vocabulary is
# the stricter write boundary. No score or rubric field changed.
# 1.8: additive scoring_profile metadata on every per-agency artifact. The
# profile identifies the project-authored scoring contract independently from
# the artifact schema and states its provenance and limits explicitly.
# 1.7 introduced state_percentile on per-state rollups. Public percentile
# claims are now retired; current rollups retain that key as null for v1
# compatibility and carry guarded comparison cohort metadata instead.
# 1.21: a correctness finding carried from an earlier check because a file
# the validator could not read hides it carries ``not_rechecked`` (rubric 1.6).
# 1.6: additive measurement-confidence read on every artifact (a confidence
# block: level, measured vs total categories, fetch source, realtime sampling
# depth, snapshot age, plain-language notes), so a reader can tell a
# fully-measured grade from a provisional one (EXP-01).
# 1.5: shapes_readiness on every US agency artifact (shapes.txt coverage of
# trips), mapping the feed onto FTA's July 2025 shapes.txt requirement (Full
# Reporters RY2025; Reduced, Rural, and Tribal Reporters RY2026).
# 1.4: provenance and identity carried on every catalog/directory row
# (validator_version, rubric_version, retrieved_at, feed_sha256, mdb_id) and an
# explicit data license on the catalog and directory documents, so a grade is
# reproducible, joinable to the Mobility Database, and reusable.
# 1.3: additive freshness fields exposed to consumers (days_until_expiry in
# index history, expiry_status in the catalog and rollup members).
SCHEMA_VERSION = "1.21"

# The license the public scorecard data is offered under. Carried on the catalog
# and directory documents so a consumer (OSS project, consultant, researcher)
# has an unambiguous reuse grant, which several of them treat as a hard blocker.
DATA_LICENSE = "CC-BY-4.0"
DATA_ATTRIBUTION = (
    f"{_SITE_NAME} ({_BASE_URL.split('://', 1)[-1].rstrip('/')}), "
    "scored on top of the MobilityData gtfs-validator"
)

# Bump when the rubric (weights, deductions, grade bands, or what is measured)
# changes, so a trend can tell a feed change apart from a methodology change.
RUBRIC_VERSION = "1.6"

# Stable identity for the scoring contract. This is deliberately distinct from
# SCHEMA_VERSION: adding an API field must not imply a methodology change.
SCORING_PROFILE_ID = f"gtfs-scorecard-{RUBRIC_VERSION}"
SCORING_PROFILE_PROVENANCE = (
    "GTFS Scorecard's project-authored weights, deductions, thresholds, grade bands, "
    "and fix ranking, informed by the California Transit Data Guidelines and the "
    "MobilityData gtfs-validator. It is not a worldwide standard or a compliance "
    "determination."
)
