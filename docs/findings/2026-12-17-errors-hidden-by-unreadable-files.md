# Errors hidden by unreadable files

2026-12-17

When the validator cannot fully read a file, it skips every check that needs
that file. An agency can therefore make a new mistake and see old errors leave
the report, although nothing about them changed. Until now the scorecard read
that as a clearance.

## What was seen

| Feed record | Date | What broke | What left the report |
|---|---|---|---|
| `npt-lefkosia` | 2026-11-09, and again 2026-12-02 | One short row in `fare_rules.txt` | 4 rows naming routes that do not exist |
| `gloversville-transit-system` | 2026-07-29 | Unquoted commas in `stops.txt` | 12 trips longer than their shapes |
| `nassau-inter-county-express-nice-bus` | 2026-11-16 | `stops.txt` separated by tabs | 212 trips longer than their shapes |

For each one, only the new mistake was repaired in a copy of the feed and
validator 8.0.1 was run again. The old error came back every time.

On 2026-11-16 the third record's overall score went from 48.4 (F) to 61.5 (D).

## Which mistakes do it

Each mistake below was planted in a small feed with one known error, a stop time
that names a missing stop.

- **The error left the report:** `invalid_row_length`, `missing_required_column`,
  `duplicated_column`, `empty_column_name`, `empty_file`, `invalid_float`,
  `number_out_of_range`, `invalid_url`, `invalid_timezone`,
  `missing_required_field`, `invalid_character`, `new_line_in_value`,
  `invalid_time`, `invalid_integer`.
- **The error stayed:** `duplicate_key` and `missing_stop_name` in the same file,
  and bad values in files the check does not need.

`clearance.py` also lists the other notices for unreadable values and files, such
as `invalid_color` and `csv_parsing_failed`. They are raised in the same reading
step. `missing_required_file` is listed because a removed file takes its own
errors with it.

## How often

Measured on the history tables, over pairs of checks made in the same
way:

- 13,281 findings left the report. 86 of them (0.6%) left as a new
  unreadable-file notice arrived, at 28 feed records.
- Of those 86, 34 came back, 21 were still gone once the file could be read, and
  31 have had no readable check since.
- The overall score rose on 9 of the 29 checks involved. The letter grade rose
  on 4, each time from F to D.

## What changed

A finding that leaves the report as a new unreadable-file notice arrives is now
"not checked", never "cleared". Its receipt waits for a check that could have
seen it.

An artifact stores notice codes and counts, not file names. The rule therefore
also withholds some real fixes for a while, when the new mistake is in an
unrelated file.

## Scores and grades (rubric 1.6)

Rubric 1.6 keeps a hidden error counting at the size last reported, but only
when a file its check reads became unreadable. The files each check reads come
from the validator's source. Replayed over history from July to December 2026,
the rule would have counted hidden errors on 362 checks of 31 feed records and
lowered the letter grade on 59 checks of 11. The two Madrid CRTM feeds account
for 34 of those: five required files could not be read for 17 days, and their
published D (60.1) would have been an F (33.9). The file names come from
re-running the validator on 37 of the 43 archived feeds that started a carry;
for the other 6 the notice was treated as covering the whole feed, so those
counts are an upper bound.
