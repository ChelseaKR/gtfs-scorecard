# Outreach draft: 90-day GTFS remediation support for City of Wasco

- **Prepared date:** `2026-12-30`
- **Destination:** City of Wasco Transit / Caltrans District 6 / Cal-ITP technical-assistance liaison
- **Status:** Draft (one-click-ready; awaiting human maintainer sign-off)
- **Approved by:** PENDING human maintainer review (replace with `<name>, YYYY-MM-DD` before sending)

## Text as prepared

Subject: Free GTFS feed check and pre-publish verification for City of Wasco

Hello,

I maintain GTFS Scorecard (https://gtfsscorecard.org/agency/city-of-wasco/), an open-source transit data quality check built for small and rural agencies and the regional staff who support them. Everything for an agency's own feed is free and requires no account.

On our `2026-08-07` check of the public GTFS zip for City of Wasco (`https://gtfs.dds.dot.ca.gov/gtfs_files/WascoDialaRideFlex.zip`), we recorded a baseline receipt (Packet ID `c9e2a1ad58e3cdf2`, SHA-256 `e76586afd61a0b881edbbb7170dfb7493d2591a3458d201687bca799598b8852`) with concrete fixes that would restore or improve how consumer trip planners read the schedule:

1. **`scorecard_feed_expired`** (freshness): Service data ended 1315 day(s) ago.
   - Fix: Re-export the feed with a calendar that reaches further out, and set feed_info feed_end_date past your next service change.
   - Retest condition: `freshness` stays measured and `scorecard_feed_expired` has `0` instances under the same rubric and validator baseline.
2. **`missing_required_file`** (correctness): Missing required file (flagged by the MobilityData validator).
   - Fix: Review the rule documentation for 'missing_required_file' at https://gtfs-validator.mobilitydata.org/rules.html and check the flagged rows in your feed.
   - Retest condition: `correctness` stays measured and `missing_required_file` has `0` instances under the same rubric and validator baseline.
3. **`invalid_input_files_in_subfolder`** (correctness): Invalid input files in subfolder (flagged by the MobilityData validator).
   - Fix: Review the rule documentation for 'invalid_input_files_in_subfolder' at https://gtfs-validator.mobilitydata.org/rules.html and check the flagged rows in your feed.
   - Retest condition: `correctness` stays measured and `invalid_input_files_in_subfolder` has `0` instances under the same rubric and validator baseline.

Before publishing an updated zip to your live URL, you or your scheduling vendor can test a draft file privately in the browser at https://gtfsscorecard.org/check/?agency=city-of-wasco. The file stays on your computer, compares directly against your current published baseline, checks whether the zip bytes actually changed, and generates a plain-text acceptance summary.

We are running a 90-day remediation pilot to document real before-and-after GTFS repairs for small systems. If a short walkthrough or a fresh retest receipt after your next export would help, reply here and we will run an immediate verification pass as soon as the updated zip is live.

Best regards,
<Maintainer signature added upon human approval>

## Reproducible baseline receipt (committed before-evidence)

- **Packet ID:** `c9e2a1ad58e3cdf2`
- **Agency slug:** `city-of-wasco`
- **Scorecard URL:** https://gtfsscorecard.org/agency/city-of-wasco/
- **Pre-publish draft checker:** https://gtfsscorecard.org/check/?agency=city-of-wasco
- **Snapshot date:** `2026-08-07`
- **Baseline grade and score:** `F` (`30.9` / 100)
- **Feed URL:** `https://gtfs.dds.dot.ca.gov/gtfs_files/WascoDialaRideFlex.zip`
- **Feed SHA-256:** `e76586afd61a0b881edbbb7170dfb7493d2591a3458d201687bca799598b8852`
- **Validator version:** `8.0.1`
- **Rubric / scoring profile:** `1.3` / `gtfs-scorecard-1.3`
- **Reader archive profile:** `flat-single-root-v1`
- **Measured categories:** `correctness, freshness, completeness`
