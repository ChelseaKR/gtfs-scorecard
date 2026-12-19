---
date_published: "2026-12-19"
date_modified: "2026-12-19"
---

# Fix the five most common validator findings

These five MobilityData gtfs-validator notices appeared in the most feeds the scorecard tracks as of December 19, 2026. Each usually has one cause, so one change to your export settings or source data often clears every instance.

## The five, with counts

The counts come from the scorecard's published problem counts, generated on December 19, 2026 at 14:53 UTC. They cover 1,644 feed records that can be compared fairly: the same rubric (1.6), the same validator version (8.0.1), and duplicates removed. The directory lists 2,493 feed records in all. The other 849 were left out of these counts, so nothing here says whether they carry these notices.

A feed record counts once per notice, however many rows the notice flags. The numbers change with each daily run. [Common problems](/problems/) has the current counts, and the same data is in the [problems API](/api/v1/problems.json).

| Rank | Notice | Severity | Feed records | Share of 1,644 |
|---|---|---|---|---|
| 1 | `unknown_column` | INFO | 900 | 54.7% |
| 2 | `mixed_case_recommended_field` | WARNING | 885 | 53.8% |
| 3 | `missing_feed_contact_email_and_url` | WARNING | 643 | 39.1% |
| 4 | `non_ascii_or_non_printable_char` | WARNING | 541 | 32.9% |
| 5 | `missing_recommended_field` | WARNING | 499 | 30.4% |

Only validator notices are ranked here. The scorecard's own checks, such as stops with no wheelchair boarding value, are listed on [common problems](/problems/).

All five notice names were checked against the gtfs-validator 9.0.1 rules. Each exists in 9.0.1 with the same name and severity. One rule changed, and its section below says how.

## Before you start

Count distinct problems, not instances. A report with 500 instances of one notice looks alarming, but those rows almost always share one cause, such as an export setting or a vendor default. One change fixes all of them.

Group the findings by who can fix them. Most of these five live in the same place: the export settings or the source data in your scheduling tool. If a vendor runs your export, they can go in one written request.

## 1. Columns the GTFS spec does not define

Notice: `unknown_column` (INFO). A file in the feed has a column that is not part of the GTFS spec. Apps ignore it. INFO means worth a look, not urgent.

How to fix it:

- Check each flagged column name against the field names in the GTFS reference. A typo is usually one or two letters off a real field, and fixing it lets apps read that data again.
- If the column is a vendor extra, it is safe to leave. Many tools have a setting to export only standard fields, which keeps the next reviewer from wondering.

How long it takes: a quick look at the flagged files. Full guide: [unknown_column](unknown_column.md). Validator rule: [unknown_column](https://gtfs-validator.mobilitydata.org/rules.html#unknown_column-rule).

## 2. Names in ALL CAPS or all lowercase

Notice: `mixed_case_recommended_field` (WARNING). Rider-facing text, usually stop names or headsigns, is in a single case. All-caps text is harder to read in apps, and screen readers can read it awkwardly.

How to fix it:

- ALL CAPS is usually a convention in an upstream system, not a choice anyone made. Most scheduling tools can convert case in bulk in one pass.
- Fix it in the source data, so it stays fixed on every future export.
- Review the result. Keep real acronyms (such as `UC Davis`) and names known by their initials as they are.

What changed in 9.0.1: the validator now splits text into words of letters only. A name that is one all-caps word, such as `MAIN`, is no longer flagged. A name with two or more words is flagged only when none of its words is in mixed case. Some feeds counted above under 8.0.1 may not get this notice under 9.0.1.

How long it takes: often one bulk change, plus a review of acronyms and proper nouns. Full guide: [mixed_case_recommended_field](mixed_case_recommended_field.md). Validator rule: [mixed_case_recommended_field](https://gtfs-validator.mobilitydata.org/rules.html#mixed_case_recommended_field-rule).

## 3. No contact in feed_info.txt

Notice: `missing_feed_contact_email_and_url` (WARNING). `feed_info.txt` has neither `feed_contact_email` nor `feed_contact_url`. When an app maker or state program finds a problem in your feed, they have nobody to tell.

How to fix it:

- Add `feed_contact_email` with a monitored role inbox, such as `gtfs@youragency.org`, so it survives staff changes.
- Or add `feed_contact_url`, a page or form where people can report issues. Either one clears the notice.
- Set it in the same export settings that write the rest of `feed_info.txt`, so every export carries it.

How long it takes: one field, set once. Full guide: [missing_feed_contact_email_and_url](missing_feed_contact_email_and_url.md). Validator rule: [missing_feed_contact_email_and_url](https://gtfs-validator.mobilitydata.org/rules.html#missing_feed_contact_email_and_url-rule).

## 4. Special characters in ID fields

Notice: `non_ascii_or_non_printable_char` (WARNING). A value in an ID field, such as a `stop_id`, uses characters outside basic ASCII. These IDs are valid UTF-8 data. The warning is only about support in older apps. It does not apply to names, and it does not mean names in other languages are wrong.

How to fix it:

- Change the flagged IDs only if an app you rely on needs basic ASCII values.
- If you change an ID, update every file that refers to it. A `stop_id` also appears in `stop_times.txt`, for example.
- Keep stop names and headsigns in their original language.
- In a 9.0.1 report, the flagged column is listed as `fieldName`. In 8.0.1 it was `columnName`.

How long it takes: a planned ID change, not a quick text cleanup. Validator rule: [non_ascii_or_non_printable_char](https://gtfs-validator.mobilitydata.org/rules.html#non_ascii_or_non_printable_char-rule).

## 5. Recommended fields left empty

Notice: `missing_recommended_field` (WARNING). Some rows leave out a field that GTFS recommends but does not require. The notice names the file and the field.

How to fix it:

- Read the notice for the exact file and field. The fix is filling that field.
- Most scheduling tools have a home for these values, such as the agency profile, feed settings, or stop attributes. Fill it there so every future export carries it.
- If your tool has no place for the value, edit the exported file once, and ask your vendor to carry the value so it survives the next export.

How long it takes: minutes per field once you find where your tool stores it. Full guide: [missing_recommended_field](missing_recommended_field.md). Validator rule: [missing_recommended_field](https://gtfs-validator.mobilitydata.org/rules.html#missing_recommended_field-rule).

## After you republish

The next scorecard run checks the published feed again. Your agency's scorecard lists the findings still open for that feed, and [GTFS errors and fixes](/fix/) has a guide for many other notices.

## Credits and license

The triage steps and the ALL CAPS fix on this page are adapted from the self-study edition of the workshop "GTFS quality for small agencies," © 2026 Chelsea Kelly-Reif, licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Changes: the July 2026 list was replaced with the December 19, 2026 counts above, and notice names were checked against gtfs-validator 9.0.1. This page is shared under the same license, CC BY-SA 4.0.
