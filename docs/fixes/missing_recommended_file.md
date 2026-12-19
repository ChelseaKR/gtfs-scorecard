---
date_published: "2026-07-03"
date_modified: "2026-12-19"
---

# missing_recommended_file: a recommended GTFS file is missing

Code: `missing_recommended_file` (MobilityData validator)

## The short answer

A recommended file, feed_info.txt or shapes.txt, is absent from the zip. Fix: turn that file on in your export settings.

## What this means

GTFS has required files and recommended ones. This finding means a recommended
file is absent from the feed. The notice names the file. The validator the
scorecard runs (version 9.0.1) raises it for two files:

- `feed_info.txt`, the file that names the publisher and states the feed's
  validity dates. If the feed has a `translations.txt`, a missing
  `feed_info.txt` is reported as a required file instead.
- `shapes.txt`, the file that traces the path each vehicle drives. A
  demand-response feed whose trips use only service zones or stop groups is
  not asked for one.

Validator 8.0.1 checked only `feed_info.txt`, so a feed with no `shapes.txt` can
show this finding for the first time after the upgrade even though nothing in
the feed changed. The validator's
[rules page](https://gtfs-validator.mobilitydata.org/rules.html#missing_recommended_file-rule)
lists the notice; it names the file in its `filename` field.

## Why it matters

`feed_info.txt` tells apps who publishes the feed, in what language, and when it
expires. Without it, no app can warn a rider that your data is going stale, and
a developer who finds a problem has no stated owner to contact.

`shapes.txt` lets trip planners draw the real path of a route on the map.
Without it, apps draw straight lines from stop to stop, which can cut across
blocks or rivers and confuse a rider about where the bus goes.

## How to fix it

Add the file the notice names.

For `feed_info.txt`, include:

- `feed_publisher_name` and `feed_publisher_url`,
- `feed_lang`,
- `feed_start_date` and `feed_end_date` (the validity window).

Most scheduling tools can write `feed_info.txt` from an export setting once you
enter the publisher details.

For `shapes.txt`, look for a shape or route-path export option in your
scheduling tool. Many tools draw shapes from the stop pattern and a street map,
and some need you to trace each pattern once. Each trip then points to its
shape through `shape_id` in `trips.txt`.

## How long it usually takes

`feed_info.txt` is a one-time setup in export settings. `shapes.txt` is a
one-time setting when your tool can draw shapes, or an hour or two per route
pattern when someone has to trace them.
