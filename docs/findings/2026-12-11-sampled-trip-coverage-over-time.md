# Sampled trip coverage over time: a test on Yolobus

Written 2026-12-11 from the committed artifact snapshot (last refreshed
2026-08-07). Reproduce with
`cd pipeline && uv run python scripts/rt_coverage_history.py ../data/artifacts/yolobus --days`.

## The question

Riders call it a ghost bus: the app shows a trip, and no bus comes. Public
complaints about it are the firmest demand signal for realtime quality work, so
the question was whether data the scorecard already holds can show it for one
agency, before anything new is built.

The daily run already records how many trips were scheduled during its realtime
sampling window and how many of them appeared in TripUpdates. The dated
artifacts keep that figure for every day a feed was scored. Nothing was sampled
again for this test.

## What the Yolobus record shows

| Measure | Value |
| --- | --- |
| Days with a coverage read | 28, from 2026-06-11 to 2026-08-07 |
| Days with at least one scheduled trip missing from TripUpdates | 25 |
| Scheduled trips sampled, summed over days | 321 |
| Of those, missing from TripUpdates | 63 |
| Median coverage on a day | 77.8% |
| Lowest coverage on a day | 62.5% |
| Median trips in the sampling window | 9 |

About one sampled trip in five had no live prediction, on nearly every day
measured.

## Why this is not yet a ghost bus count

The same read across the snapshot argues against taking the Yolobus number at
face value. 121 feeds have at least one coverage read, and 71 of them have ten
or more days. In 64 of those 71, some scheduled trips were missing on at least
half the days. One feed was never short.

A measure that reads below full coverage almost everywhere is telling us about
the measurement as much as about the agencies. Three things can produce a
missing trip, and the artifact cannot tell them apart:

- The trip was cancelled and the feed never said so. This is the ghost bus.
- The realtime system names the trip with a different `trip_id` from the
  schedule, so the two never match.
- The window caught the trip at its first minute or its last, before the
  vehicle logged in or after it logged out.

The window is also small. A median of nine trips means one unmatched trip moves
a day's figure by eleven points.

## What would make it a usable check

Two changes, neither made here:

1. Keep the unmatched trip ids in the artifact for a day that has any. With
   ids, a trip missing on most days it was scheduled reads as a mapping gap,
   and a trip missing once reads as a cancellation or a late login. This is an
   additive artifact field and would need a schema version.
2. Leave out trips within a few minutes of their first departure or last
   arrival when counting the window, so a vehicle that has not logged in yet is
   not counted as missing.

Both are owner decisions. `feature-roadmap.md` keeps deeper realtime work behind
a named program and a funded collection plan, and this test does not change
that. It narrows what the first step would be if that gate opens.

## What was added

`scorecard_pipeline.rt_coverage_history` reads a feed's dated artifacts and
returns the coverage series and the summary above. It is read-only, has no
effect on any score, and is not wired into the site.
