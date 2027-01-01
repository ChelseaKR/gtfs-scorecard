# CI Action: gate a build on feed quality

Run the scorecard inside any GitHub Actions workflow and fail the build when a
GTFS Schedule feed drops below a grade or is about to expire. This is the same
`scorecard try` gate the project uses, packaged so a vendor or agency can catch
a bad export before it ships.

## What it does

The action downloads the feed, runs the MobilityData gtfs-validator, scores it
against the rubric, and exits non-zero when a threshold you set is breached.
Nothing is published; the feed is scored in place and the result is the build's
pass or fail.

## Quick start

Add a step to a workflow. This example fails the build if a nightly export
grades below B or has under 14 days of service left:

```yaml
name: Check the GTFS feed
on:
  schedule:
    - cron: "0 8 * * *"
  workflow_dispatch:

jobs:
  gtfs-quality:
    runs-on: ubuntu-latest
    steps:
      - uses: ChelseaKR/gtfs-scorecard@v1.6.1
        with:
          feed-url: https://example.org/gtfs/feed.zip
          name: Example Transit
          country: CA
          min-grade: B
          min-days-to-expiry: 14
```

### Which ref to pin

Name a full release tag, as the example does, or a commit SHA. `v1.6.1` is the
newest published Action release, so a workflow that pins it runs a build whose
behavior is written down on this page and cannot change underneath it.

**The floating major `@v1` is not recommended.** The Marketplace convention
offers it, and this repository keeps it for the consumers who already use it,
but it is a single mutable pointer: it moves to the newest `v1.x.y` on release
day, so a workflow naming it changes what it runs with no commit, no review and
no diff on your side. On 2026-10-09 it moved from `v1.4.0` to `v1.5.0`, a jump
of 821 commits made silently in every workflow that names it. On 2026-10-11 it
moved again, to `v1.5.1`, and on 2026-11-21 to `v1.6.1`, and it moves with each
release. Pin a release and upgrade on purpose.

**What `1.7.0` changes from `v1.6.1` (once tagged).** Until the `1.7.0` tag is
cut and published, keep pinning `v1.6.1` as shown above. The `1.7.0` release
upgrades the bundled MobilityData `gtfs-validator` from `8.0.1` to `9.0.1`
(pinned by SHA-256) and advances from rubric `1.5` and artifact schema `1.20`
to rubric `1.6` and schema `1.21`, where errors hidden by a newly unreadable
file continue counting as `not_rechecked` rather than silently disappearing.
The Action's inputs and outputs are unchanged. The `1.7.0` section of
`CHANGELOG.md` lists every change.

**What `v1.6.1` changes from `v1.5.1`.** `v1.6.1` re-releases `v1.6.0`'s code
unchanged. The `v1.6.0` GitHub release was published before its signature,
SBOM and VEX could be attached, and 1.6.0 was never uploaded to PyPI, so pin
`v1.6.1`. Against `v1.5.1`, the Action step has one fix: a feed
the scorer refuses no longer reports an earlier step's grade. `v1.5.1` removed
a result left at the `json` path by an earlier step only when `evidence-packet`
was set, so in a job that checked two feeds without `json`, a refusal on the
second published the first feed's `grade`, `score`, `days-to-expiry` and job
summary. `v1.6.1` removes that file before every run; see
[Outputs and job summary](#outputs-and-job-summary). The scorer the Action
bundles also moves from rubric 1.4 and artifact schema 1.19 to rubric 1.5 and
schema 1.20, so a feed can grade differently than it did under `v1.5.1`: for
one, padded CSV headers no longer hide columns. Its feed download also sends
`gtfs-scorecard/<version> (+https://gtfsscorecard.org)` as the User-Agent and
reads the feed host's robots.txt first, so a feed whose host disallows it, or
answers `/robots.txt` with an error, a redirect or an HTML page, is not
fetched. The validator jar is checked against a pinned SHA-256 before it runs.
The inputs and outputs are unchanged. The 1.6.0 section of `CHANGELOG.md` lists
every change.

**What `v1.5.1` changes from `v1.5.0`.** Nothing the Action does. `v1.5.1`
renamed the Python distribution to `gtfs-scorecard` so it could be uploaded to
PyPI; the Action's inputs, outputs and grading are those of `v1.5.0`.

**What `v1.5.0` includes, and `v1.4.0` does not.** Everything on this page.
The refusal of an unreadable archive described under [Inputs](#inputs), and the
`baseline`, `fail-on-regression`, `sarif`, `sarif-base`, `history-path` and
`evidence-packet` inputs with their outputs, were on `main` only until
`v1.5.0` was published on 2026-10-09. A workflow still pinned to `@v1.4.0`
grades an archive that carries no schedule data rather than refusing it, and
when it sets `history-path` or `evidence-packet` it gets a warning about an
unexpected input and nothing else: no history is kept, no packet is retested,
and the build does not fail on a finding that is still present. Tag namespaces
and what each one promises are in
[docs/release-checklist.md](release-checklist.md#tag-namespaces).

## Inputs

| Input | Required | Default | Meaning |
|-------|----------|---------|---------|
| `feed-url` | yes | | Direct link to a GTFS Schedule zip. |
| `min-grade` | no | _(skip)_ | Fail if the overall grade is below this letter: A, B, C, D, or F. |
| `min-days-to-expiry` | no | _(skip)_ | Fail if the feed expires within this many days. A feed with no expiry date fails this check. |
| `name` | no | feed host | Agency name shown in the printed report. |
| `country` | no | `US` | Assigned ISO 3166-1 alpha-2 feed country passed to the validator. |
| `html` | no | _(skip)_ | Path to also write a standalone HTML scorecard, relative to the workspace. |
| `json` | no | runner temporary file | Path for the complete machine-readable scorecard artifact. |
| `summary` | no | `true` | Write a plain-language scorecard to the GitHub job summary. |
| `baseline` | no | _(skip)_ | A prior scorecard artifact to compare this run against: a file path, an `https` URL, or `agency@YYYY-MM-DD` / `agency@latest`. |
| `fail-on-regression` | no | `false` | Fail the build when the comparison shows a regression, or cannot be made because the two runs are different measurements. |
| `sarif` | no | _(skip)_ | Path to also write validator notices as SARIF 2.1.0, relative to the workspace. |
| `sarif-base` | no | _(root)_ | Directory the feed's files sit in inside the repository being annotated, for example `gtfs/`. |
| `history-path` | no | _(skip)_ | Directory for a private run history: each run appends one record for the feed, read back with `scorecard trend`. Added in `v1.5.0`; see [Keeping a private history](workspace-history.md). |
| `evidence-packet` | no | _(skip)_ | An evidence packet JSON from `scorecard evidence-packet --format json`. The feed this run scored is retested against it, and the build fails unless every finding in the packet is cleared. Added in `v1.5.0`; see [Retesting against an evidence packet](#retesting-against-an-evidence-packet). |
| `ref` | no | _(ignored)_ | Deprecated compatibility input. The scorer is bundled with the Action release and always matches the selected Action ref. |

Leave a threshold blank to skip it. With neither `min-grade` nor
`min-days-to-expiry` set, the action prints the scorecard and always passes,
which is useful as an informational step.

One input fails with no threshold set, because it produces no scorecard to
gate: an archive the scorer could read no schedule data out of — no stops and
no trips — is refused rather than graded, exactly as a response body that is not
a zip is. The step fails with `could not score <url>: ...` and `passed` is
`false`. Before that change such a feed was graded and the default
configuration reported `passed=true` for it. A refused feed leaves `grade`,
`score` and `days-to-expiry` blank and writes no job summary, because there is
no scorecard to report.

**Added in `v1.5.0`.** A workflow pinned to `@v1.4.0` grades such a feed
instead. See [Which ref to pin](#which-ref-to-pin).

## Outputs and job summary

The action exposes `grade`, `score`, `days-to-expiry`, `passed`,
`result-json`, `comparable`, `regressed`, `sarif`, `retest-outcome`, and
`retest-json`. The complete JSON is written before thresholds are applied, so
later steps can upload or inspect it even when the gate fails. A result already
at that path, from an earlier step in the same job, is removed before the feed
is scored. Without `json` every step in a job uses the same temporary path, so
this is what keeps a feed that could not be scored from reporting the previous
feed's grade. (Fixed in `v1.6.1`: `v1.5.1` and earlier remove it only when
`evidence-packet` is set.) `comparable` and
`regressed` are blank unless you set `baseline`; `sarif` is blank unless you set
`sarif`; `retest-outcome` and `retest-json` are blank unless you set
`evidence-packet`.

```yaml
      - id: gtfs
        uses: ChelseaKR/gtfs-scorecard@v1.6.1
        with:
          feed-url: https://example.org/gtfs/feed.zip
          min-grade: B
          json: artifacts/gtfs-scorecard.json

      - if: always()
        run: |
          echo "grade=${{ steps.gtfs.outputs.grade }}"
          echo "passed=${{ steps.gtfs.outputs.passed }}"
          echo "result=${{ steps.gtfs.outputs.result-json }}"
```

By default the job summary includes the grade, service days remaining, and the
top three fixes. Set `summary: "false"` to suppress it. A failed gate also emits
a concise workflow annotation while preserving the full result file.

## Comparing against a baseline

Set `baseline` to compare this run with a previous scorecard, so a pull request
cannot quietly regress a published feed:

```yaml
      - uses: ChelseaKR/gtfs-scorecard@v1.6.1
        with:
          feed-url: https://example.org/gtfs/feed.zip
          baseline: example-transit@latest
          fail-on-regression: true
```

The comparison runs `scorecard diff`, which decides whether the two runs are the
same measurement **before** it reports anything. Two artifacts scored under
different rubric versions, scoring profiles, validator versions, reader archive
profiles, or measured categories are different measurements, and the difference
between them is not a statement about the feed. The job summary names which of
those differs.

What each result does to the build:

| Result | `comparable` | `regressed` | Build |
|---|---|---|---|
| No regression | `true` | `false` | Passes. |
| Regressed: grade dropped, or a finding appeared or grew | `true` | `true` | Fails when `fail-on-regression` is `true`. |
| Not comparable: the two runs are different measurements | `false` | _(blank)_ | Fails when `fail-on-regression` is `true`. |
| The baseline could not be read at all | _(blank)_ | _(blank)_ | **Always fails.** |

The last two rows are the point. "I cannot tell you whether this regressed" is
not a pass, so a regression gate fails closed on it. And a `baseline` the action
could not read is a broken input rather than a fact about the feed, so it fails
whatever `fail-on-regression` is set to: a gate that shrugs at its own missing
baseline is a gate that cannot fail.

When a run stops measuring a category — realtime, say, because the endpoint
stopped answering — the findings in that category disappear from the artifact.
They are listed as **not measured in the newer artifact**, never as cleared.
Nobody looked at them, which is not the same as their being fixed.

## Retesting against an evidence packet

**Added in `v1.5.0`.** A workflow pinned to `@v1.4.0` warns about the
unexpected input and retests nothing. See [Which ref to pin](#which-ref-to-pin).

An [evidence packet](vendor-evidence-packets.md) is the work order an agency
sends to whoever produces its feed. Set `evidence-packet` to check each new
export against it. These are the inputs to add to the Action step once a
release carries the input:

```yaml
        with:
          feed-url: https://example.org/gtfs/feed.zip
          country: US
          evidence-packet: gtfs/example-packet.json
```

The action scores the feed once, as it always does, and then runs
`scorecard retest PACKET --artifact RESULT --country COUNTRY` over the result it
has just written. The validator does not run a second time. Each finding in the
packet is reported as cleared, still present, or not comparable:

| Result | `retest-outcome` | Build |
|---|---|---|
| Every finding in the packet is cleared | `all_cleared` | Passes. |
| Any finding is still present | `still_present` | Fails. |
| A finding could not be compared, for example because the retest ran under a different validator | `non_comparable` | Fails. |
| The packet or the scored result could not be read or retested | _(blank)_ | Fails, and the annotation gives the reason. |

Setting the input is the request for this check, so only the first row passes.
A retest that could not judge the packet never passes as though nothing were
still present.

- **Cleared means absent.** A notice raised with a count of zero, such as
  "0 of 0 stops don't say whether a wheelchair user can board there", is still
  present.
- **Set `country` to the country the packet's scorecard used.** The packet does
  not record it, and a result scored under a different country is refused.
- **The retest runs even when a threshold fails,** because the feed was still
  scored. When the feed could not be scored there is nothing to retest, and the
  step says so rather than skipping the check. A result already at the `json`
  path from an earlier step is removed before the feed is scored, so the packet
  is never judged against another run's result.
- **The job summary includes the retest record.** `retest-json` is the path to
  the record as JSON, for a later step to upload.

A retest record is not a closure receipt. It does not confirm who published the
feed or say who caused or fixed a finding. See
[What a retest record is not](vendor-evidence-packets.md#what-a-retest-record-is-not).

## Findings in the Security tab (SARIF)

Set `sarif` and upload the file to see each validator notice as a code-scanning
alert, annotated on the line in `stops.txt` or `trips.txt` when the feed's text
files are committed:

```yaml
    permissions:
      contents: read
      security-events: write     # upload-sarif only
    steps:
      - uses: actions/checkout@v5
      - uses: ChelseaKR/gtfs-scorecard@v1.6.1
        with:
          feed-url: https://example.org/gtfs/feed.zip
          sarif: gtfs.sarif
          sarif-base: gtfs/       # where the feed's .txt files live in this repo
      - if: always()
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: gtfs.sarif
```

`sarif-base` maps a validator notice's `stops.txt` onto `gtfs/stops.txt` in your
checkout. Leave it blank when the feed is only a zip; results then attach at the
file level and the alert still carries the rule link and the fix.

Three things about the file are worth knowing:

- **One result per notice code, not per row.** The gtfs-validator samples its
  examples, so a code with 23 instances comes back with a handful of rows. The
  result carries the true total in its message and says how many of them it
  could point at. Emitting one result per sampled row would publish "5 problems"
  about a feed with 23.
- **Fingerprints are stable across runs and do not move with the count.** Two
  runs of the same feed dedupe rather than doubling, and a finding you have
  partly fixed stays the same alert instead of resurfacing as a new one.
- **A feed that could not be read is not a clean feed.** SARIF has no way to say
  "I did not run", and an empty `results` array looks exactly like a feed with
  nothing wrong. So a refused feed writes a SARIF whose invocation is
  `executionSuccessful: false` with the reason attached. Keep the `if: always()`
  on the upload step so that file actually reaches the Security tab.

## Saving the HTML report

Set `html` to keep the rendered scorecard as a build artifact:

```yaml
      - uses: ChelseaKR/gtfs-scorecard@v1.6.1
        with:
          feed-url: https://example.org/gtfs/feed.zip
          min-grade: C
          html: scorecard.html
      - uses: actions/upload-artifact@v4
        if: always()
        with:
          name: gtfs-scorecard
          path: scorecard.html
```

The `if: always()` keeps the report even when the gate fails, which is when you
most want to read it.

## How it runs

The action is a composite that sets up Java 17 (the validator is a Java tool)
and `uv`, then runs the bundled `scorecard` CLI from the same immutable Action
release. It does not clone the service repository a second time. Release tags
carry a bounded Action distribution tree rather than the scored artifact corpus.
The first run downloads the validator jar, so expect a slower cold start.

## Notes

- This gates GTFS Schedule feeds. Realtime scoring needs sampling over a window
  and is not part of the build gate.
- Grades follow `docs/rubric.md`. If a grade looks off, read the printed
  findings: the gate reports the same categories the dashboard does.
