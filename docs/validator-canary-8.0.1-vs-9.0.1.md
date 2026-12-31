# Validator canary: 8.0.1 → 9.0.1

How this was run: `scorecard canary --candidate-version 9.0.1 --candidate-sha256
59616efa88ea0abe83feb00bc961f925e7ac6ea5629bf5e0ca8a1cc6cc4e2ccb` over the default
100-agency sample (seed 0), on a workstation on 2026-12-19, with the per-agency
loop run four at a time. The sample, the scoring, the diff and this report are
`canary.py`'s own. Both jars were checked against the digests on their
MobilityData release pages before they ran. The 21 skipped agencies failed to
download (robots.txt, a 404, or an archive with no stops and trips), the same
for both versions; none was skipped because of either validator.

The 9.0.1 CLI jar holds the same files as 9.0.0's except
`META-INF/MANIFEST.MF`, whose `Implementation-Version` differs. 9.0.1 fixed
only the desktop installers, so these results stand for 9.0.0 as well.

What moved, read from the two validator reports of each agency:

- Three of the six band moves (charleston-area-regional-transportation-authority-carta,
  kumamoto-bus, saitama-city-rakuraku-go-shared-taxi) come from one new
  warning, `stops_too_close`.
- waltti-kajaani moves on `missing_recommended_field` alone: 3 of its 258 trips
  have no `trip_headsign`, and validator 9 now asks for one.
- belgrade-public-transport moves on `missing_recommended_field`
  (`trip_headsign`), `stops_too_close` and more
  `trip_headsign_matches_intermediate_stop`; mie-kotsu-iga on a missing
  `shapes.txt`, `too_many_consecutive_stop_times_with_same_time` and two
  translation checks.
- 24 of the 79 feeds get the new `trip_headsign` request. At four of them
  (10-15-transit, la-puente-link-2250, hiroden-bus, hd-nishi-hiroshima-bonbus)
  some or all of the flagged trips carry a `stop_headsign` at every stop, which
  rubric 1.4 (ADR 0060) already counts as a headsign. Those four lose 2.6 to 6.1
  points in all (hiroden-bus also gets `stops_too_close`); none changes band. TriMet, the feed behind ADR 0060, was checked
  separately on the same day and scores B 86.3 under both versions.

Shadow run over 79 sampled agencies (2026-12-19). Both versions scored identical feed bytes, so every difference below is validator-driven, not a feed change.

## Verdict

- Median score shift: -0.9 points
- Agencies that changed grade band: 6 of 79
- Notice codes added/removed/reclassified/changed: 12
- Skipped (fetch or validation failed): basmy-kangar, bc-transit-kamloops, birmingham-jefferson-county-transit-authority-max-2263, burbankbus, fr-colibri, fr-moca, fr-pan-72361, fr-pan-80245, fr-pan-81026, fr-pan-81480, fr-pan-82150, fr-pan-82363, fr-pan-83114, fr-pan-83533, fr-pan-83982, fr-setram-le-mans, greensboro-transit-authority-gta, loudoun-county-transit, metropolitan-transit-authority-mta, new-jersey-transit-nj-transit, semo-seine-eure

## Grade-band shift histogram

| Band move | Agencies |
| --- | ---: |
| -1 | 6 |
| 0 | 73 |

## Agencies that changed band

| Agency | Grade | Score |
| --- | --- | --- |
| belgrade-public-transport | B → C | 80.9 → 75.2 |
| charleston-area-regional-transportation-authority-carta | B → C | 81.5 → 79.7 |
| kumamoto-bus | C → D | 70.0 → 68.3 |
| mie-kotsu-iga | C → D | 74.0 → 65.9 |
| saitama-city-rakuraku-go-shared-taxi | B → C | 80.9 → 79.2 |
| waltti-kajaani | D → F | 60.3 → 58.6 |

## Top notice-code drivers

| Code | Change | Severity | Instances | Agencies |
| --- | --- | --- | ---: | ---: |
| missing_recommended_field | changed | WARNING | 4302 → 21215 | 22 → 40 |
| translation_unknown_field_value | added | – → WARNING | 0 → 8440 | 0 → 3 |
| trip_headsign_matches_intermediate_stop | changed | INFO | 2714 → 9273 | 13 → 18 |
| stops_too_close | added | – → WARNING | 0 → 1849 | 0 → 17 |
| duplicate_trips | added | – → WARNING | 0 → 1075 | 0 → 6 |
| too_many_consecutive_stop_times_with_same_time | added | – → INFO | 0 → 73 | 0 → 6 |
| transfer_walking_speed_too_fast | added | – → INFO | 0 → 67 | 0 → 2 |
| stop_too_close_to_non_parent_station | added | – → WARNING | 0 → 40 | 0 → 1 |
| stations_too_close | added | – → WARNING | 0 → 19 | 0 → 1 |
| translation_unknown_field_name | added | – → WARNING | 0 → 14 | 0 → 1 |
| missing_recommended_file | changed | WARNING | 10 → 19 | 10 → 19 |
| child_stop_far_from_parent_station | added | – → INFO | 0 → 1 | 0 → 1 |

## Ready-to-paste METHODOLOGY_CHANGELOG entry

Prepend to `score.py:METHODOLOGY_CHANGELOG` in the same commit that bumps `VALIDATOR_VERSION`, and attach this report to the PR:

```python
{
    "rubric_version": RUBRIC_VERSION,  # unchanged: validator upgrade only
    "effective_date": "2026-12-19",
    "summary": (
        "Validator 8.0.1→9.0.1: median score shift -0.9 points, 6 of 79 sampled agencies changed grade band, driven by missing_recommended_field."
    ),
},
```
