---
date_published: "2026-07-03"
date_modified: "2026-12-19"
---

# missing_recommended_field: recommended fields left empty

Code: `missing_recommended_field` (MobilityData validator)

## The short answer

The notice names a file and column the spec recommends but your feed leaves empty. Fix: fill that column in your export settings.

## What this means

A file in the feed is missing a field the spec recommends, one apps rely on
even though the feed still loads without it. Common examples: `agency_lang`,
`stop_desc` alternatives, or `feed_info` contact fields. The validator's
notice names the exact file and field for your feed, row by row. The
validator's
[rules page](https://gtfs-validator.mobilitydata.org/rules.html#missing_recommended_field-rule)
describes the notice.

## trip_headsign in validator 9

Starting with version 9, the validator also asks for `trip_headsign` in
`trips.txt`. It reports this notice once for each trip whose `trip_headsign` is
empty. A feed that never got this notice under version 8.0.1 can show many
rows of it now, one per trip, with no change to the feed.

GTFS gives a trip's destination text two homes. `trip_headsign` holds it for
the whole trip, and `stop_headsign` in `stop_times.txt` holds it stop by stop,
replacing the trip value where the sign changes partway through. The validator
looks only at `trip_headsign`. A trip that carries `stop_headsign` at every
stop is still reported when its `trip_headsign` is empty.

The scorecard handles the two checks separately:

- **Headsigns (rider experience).** The scorecard's own check credits a trip
  that has `trip_headsign`, or `stop_headsign` on every one of its stop times.
  See the guide to [trips with no headsign](scorecard_missing_headsigns.md).
- **Correctness.** This validator warning counts like any other warning, as the
  validator reports it. A trip covered only by `stop_headsign` passes the
  Headsigns check but still adds to this warning.

To clear the warning, set `trip_headsign` to the destination riders see for
most of the trip, usually its final destination. Keep `stop_headsign`
where the sign changes along the way, since it overrides the trip value at
those stops. Do not copy the route name into `trip_headsign`. GTFS Best
Practices asks feeds not to repeat it there.

## Why it matters

Recommended fields are where rider experience lives. The feed works without
them, but apps show less: no contact link when a rider needs help, wrong
language assumptions, poorer stop descriptions. Filling them costs little and
each one shows up directly in what riders see.

## How to fix it

- **Read the notice for the exact field.** The validator names the file and
  column; the fix is filling that column.
- **Most scheduling tools have a home for these values** (agency profile,
  feed settings, stop attributes); fill it there so every future export
  carries it.
- **If the tool has no home for it**, a one-time edit of the exported file
  works, but push your vendor to carry the value so it survives the next
  export.

## How long it usually takes

Minutes per field once you find where your tool stores it. The value usually
already exists somewhere in your agency; this is copying it into the export.
For `trip_headsign`, it is usually one value per route pattern, set once in the
scheduling tool.
