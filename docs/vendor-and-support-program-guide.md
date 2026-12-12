# For feed vendors and support programs

A feed vendor, a technical-assistance center, or a consultancy that maintains
GTFS for many agencies already does the work this project measures. This page
lists what is shipped for that reader, in one place. Nothing here is new; each
item links to its own document.

## Catch a bad export before it ships

The [GitHub Action](ci-action.md) scores a feed inside a build and fails it when
the grade drops below a threshold or the feed is about to expire. `scorecard
try` runs the same gate from a terminal.

## Hand a maintainer one clear request

An [evidence packet](vendor-evidence-packets.md) turns one published scorecard
into a work order: the exact feed checked, each finding, the change requested,
and a retest condition. `scorecard retest` runs that condition against a
corrected export before it is published.

## See when one export tool breaks many feeds at once

`scorecard vendor-radar` scans a day's artifacts by detected producing tool and
flags a finding that appeared across an unusual share of one tool's feeds. The
public digest names the tool and the scale and never an agency. The private
worklist names agencies and is not for publication.

## Work from the whole record

The [history tables](history-tables.md) hold every dated check and every finding
as two Parquet tables, rebuilt monthly and licensed to one organization. The
price is on the [history tables page](https://gtfsscorecard.org/data/history/).
The same data is free one feed at a time through the [read API](api.md).

## Report on every agency you support

Program rollups at `/program/<state>/` are free. The paid
[program report bundle](program-plan.md) packages a board report for each agency
a program names. State pages at `/ntd/states/<state>/` list tracked feeds
against the Report Year 2026 `shapes.txt` and `agency_id` checks, with a
downloadable worklist of the state's NTD reporters.

## What none of this is

A scorecard states what a published feed contains. It does not certify a feed,
rank a vendor, or decide whether a contract was met. A purchase buys no
influence over a grade, the method, or which feeds are listed.
