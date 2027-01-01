# Standards conformance: applicability and review items

This repo is governed by the shared portfolio standards vendored at
[`docs/standards/`](standards/) and pinned by
[`docs/standards/.standards-version`](standards/.standards-version). The
`standards-pin` required check verifies every vendored byte against the reviewed
v3.0.1 manifest. Vendored files are not edited locally.

This is the applicability declaration required by the standards. It records
honest review items, not an aspirational percentage. Evidence lives in the
linked artifacts and required workflows.

## Re-assessment against v3.0.1 (2026-12-30)

The standards pin moved from v2.0.0 to v3.0.1 on 2026-10-02, adding a
seventeenth document ([`DISCOVERY-AND-ADOPTION-STANDARD.md`](standards/DISCOVERY-AND-ADOPTION-STANDARD.md)),
a stable-identifier contract register (`DOC-23`), and mechanical release-trigger
controls (`REL-29`, `REL-30`, `REL-31`).

**Previously open repo-level gaps closed in the 2026-12-30 pass:**

1. **`release_workflow` (`REL-29`, `REL-30`, `REL-31`) — closed.**
   [`.github/workflows/release-sign.yml`](../.github/workflows/release-sign.yml)
   now triggers exclusively on `workflow_dispatch` with a required `tag` input
   (`REL-29`), enforces `github.ref == 'refs/heads/main'`, rejects lightweight
   tags via `git cat-file -t`, verifies the SSH tag signature against trusted
   `main`'s committed `.github/release-signers`, proves reachability from
   `origin/main` via `git merge-base --is-ancestor` (`REL-30`), mints build
   provenance attestations (`REL-31`) in a read-only `verify` job, and uploads
   assets in a separate checkout-free `publish` job that re-reads the live tag
   object SHA through the GitHub API immediately before upload.
2. **`DOC-21` (capability claim ledger) — closed.**
   [`docs/capabilities.md`](capabilities.md) binds every public capability claim
   to repository-local evidence and explicit real-world gaps using the standard
   status vocabulary (`Shipped`, `Partial`, `Planned`, `Externally unvalidated`),
   keeping the human screen-reader pass visibly marked `Externally unvalidated`.
3. **`DOC-23` (persisted and published identifier register) — closed.**
   [`CONTRACTS.md`](../CONTRACTS.md) declares the published JSON artifact
   schemas, `/api/v1/` endpoints, public URL routes, browser `localStorage`
   keys, GitHub Action interface, and PyPI/MCP identifiers with owners and
   change policies.
4. **Discovery & Adoption (`DISC-07`, `DISC-08`, README table) — wired.**
   `README.md` declares `Discovery & Adoption`, [`.github/workflows/links.yml`](../.github/workflows/links.yml)
   enforces `DISC-08` over `README.md`, `SUPPORT.md`, `docs/support.md`, and
   `web/support/index.html`, and [`docs/outreach/`](outreach/README.md) holds
   `DISC-07` human-approval-gated outreach records verified by
   `pipeline/scripts/prepare_pilot_outreach.py`.
5. **Scheduled-monitor git churn and `/compare/` HTML payload — resolved.**
   `rt-monitor.yml` now hydrates, unions, and syncs `data/rt-health/*.json` to
   S3 via OIDC without pushing commits to `main`, and `/compare/` was reduced to
   lazy hydration with its `site-budgets.json` ceiling tightened from 128 KiB
   to 48 KiB.

**Two checker-scoping notes remain unchanged from the v2.0.0 assessment**
(recorded so a future reader does not chase a phantom):

- `tests_directory` in the standalone checker looks only for root `tests/` or
  `test/`. This repo's merge-blocking suite lives at `pipeline/tests/` behind a
  92% branch-coverage floor.
- `adr_log` counts `docs/adr/` (1 seed record) while this repo's decision
  records live in `docs/decisions/`.

**What is not enforced in CI.** `standards-pin.yml` verifies vendored bytes
against the pinned tag; running `conformance_check.py` directly in CI remains
an owner decision.

| Standard | Applies? | Current evidence and remaining review items (re-assessed against v3.0.1 on 2026-12-30) |
|---|---|---|
| [CODE-QUALITY](standards/CODE-QUALITY-STANDARD.md) | Applies (Python and a no-build vanilla-JS frontend) | Ruff, mypy, pytest (92% branch coverage floor), golden rendering, browser tests, and the main-branch ruleset are enforced. All refactorable `C901` complexity debt in [`docs/lint-complexity-ratchet.md`](lint-complexity-ratchet.md) has been retired below `max-complexity = 10` as of 2026-12-31, leaving only the single permanent GTFS spec range-mapping exemption (`route_type_family` in `modes.py`). |
| [SECURITY & SUPPLY-CHAIN](standards/SECURITY-AND-SUPPLY-CHAIN-STANDARD.md) | Applies (ASVS L1 shape: no auth or PII store) | pip-audit, CodeQL, container scanning, archive preflight limits, CycloneDX 1.7 SBOM + VEX, signed release manifest, and provenance attestations are wired. **Narrowing (declared 2026-08-10):** the scheduled TruffleHog gate (SEC-19) passes `--exclude-detectors=Lob` (see [ADR 0044](decisions/0044-trufflehog-lob-detector-exclusion.md)). **Widened (declared 2026-09-06):** SEC-19 runs two lanes pinned to `3.97.1` covering all result tiers alongside verified-only (see [ADR 0053](decisions/0053-secret-scan-reports-every-result-tier.md)). |
| [CI/CD](standards/CI-CD-STANDARD.md) | Applies | Required checks, dependency review, CodeQL, zizmor, OpenSSF Scorecard, SHA-pinned actions, least-privilege permissions, concurrency controls, and deployment smoke checks are present. Terraform modules are format-checked and validated offline in CI (`iac.yml`). |
| [OBSERVABILITY](standards/OBSERVABILITY-STANDARD.md) | Applies as Tier B frontend + Tier C batch; see [ADR 0031](decisions/0031-observability-tier.md) | Lighthouse gates performance, accessibility, LCP, CLS, and total blocking time across both `lighthouserc.json` and `lighthouserc.routes.json` using true `median` aggregation on performance budgets. Batch run summaries and failure artifacts provide the Tier C operational record. **Divergence (declared 2026-08-10, updated 2026-12-31):** core Lighthouse LCP budget is 2750 ms (median of 5 runs with a 2000 ms FCP gate) rather than 2500 ms due to cold-Chrome runner variance ([ADR 0045](decisions/0045-lighthouse-lcp-budget-and-warmup-run.md)), and the representative-routes performance floor is 0.80 (true median of 3 post-warmup runs after tightening `/compare/` under a 48 KiB HTML budget) rather than 0.90 because `/map/` loads MapLibre GL tiles and vector geometry. |
| [ACCESSIBILITY](standards/ACCESSIBILITY-STANDARD.md) | Applies fully; the public target is WCAG 2.2 AAA | Axe, contrast, keyboard, 320px reflow, reduced motion, forced colors, target size, and Lighthouse are automated. A step-by-step 15-minute VoiceOver + Safari protocol is ready in [`docs/accessibility-testing.md`](accessibility-testing.md). **Open review-gate item:** a dated human VoiceOver or NVDA walkthrough; automation is never represented as that attestation ([VPAT](vpat.md)). |
| [INTERNATIONALIZATION](standards/INTERNATIONALIZATION-STANDARD.md) | Applies | Reviewed `en`/`es` catalogs have key-parity tests and `/es/` provides a Spanish-first agency lookup with explicit scope. Full technical finding-body localization remains steward-gated work, not a claim made by this release ([`docs/capabilities.md`](capabilities.md)). |
| AI-EVALUATION | **N/A** | No model inference exists in a user-facing or decision-making path. The MCP server retrieves read-only data and does not use an LLM SDK. Reassess on first model integration. |
| [QUALITY & METRICS](standards/QUALITY-AND-METRICS-STANDARD.md) | Applies | Data lineage, validation, test gates, CWV budgets, page-size budgets (`site-budgets.json`), rollback steps, and the [release checklist](release-checklist.md) are documented and enforced where automatable. |
| [DOCUMENTATION](standards/DOCUMENTATION-STANDARD.md) | Applies | README conformance table (`DOC-11`), visitor-first quickstart (`DOC-17`), agent instructions separated into `CLAUDE.md` (`DOC-18`), capability claim ledger [`docs/capabilities.md`](capabilities.md) (`DOC-21`), stable identifier contracts [`CONTRACTS.md`](../CONTRACTS.md) (`DOC-23`), ADRs, runbooks, API docs, and `standards-pin` are present and enforced. |
| [RELEASE & VERSIONING](standards/RELEASE-AND-VERSIONING-STANDARD.md) | Applies | Versions are cross-checked (`check_versions.py`); changelog generation, CycloneDX 1.7 SBOM + VEX, keyless Sigstore manifest signing, and build-provenance attestations are wired. `release-sign.yml` enforces `workflow_dispatch`-only triggering (`REL-29`), trusted-main ref + annotated SSH-signed tag + `origin/main` ancestry verification (`REL-30`), provenance attestation (`REL-31`), and checkout-free asset publication. Protected stable tags remain a repository-administration control. |
| [RESPONSIBLE-TECH](standards/RESPONSIBLE-TECH-FRAMEWORK.md) | Applies; AI-governance rows are N/A | The [audit register](RESPONSIBLE-TECH-AUDITS.md), consequence scan, bias review, DPIA-lite, and threat model are committed under `docs/audits/`. |
| [DISCOVERY & ADOPTION](standards/DISCOVERY-AND-ADOPTION-STANDARD.md) | Applies (advisory controls per v3.0.1) | Open Graph tags (`1200x630`), source backlink, runnable command in the README's first 50 lines (`DISC-03`), PyPI `gtfs-scorecard` ownership (`DISC-05`), money-page external link checks in `links.yml` (`DISC-08`), and `DISC-07` human-approval-gated outreach artifacts under [`docs/outreach/`](outreach/README.md) are in place. |

One experiential review-gate item remains deliberately human-owned: a dated
VoiceOver or NVDA walkthrough logged in [`docs/accessibility-testing.md`](accessibility-testing.md).
It is truth-labeled as `Externally unvalidated` in [`docs/capabilities.md`](capabilities.md)
and is never silently treated as complete.
