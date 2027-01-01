"""Digest, rollup, rendering, bundle, dataset/history maintenance, canary, reproduce,
and explain CLI commands.

Extracted from cli.py while preserving monkeypatch compatibility on cli.AGENCIES.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

from .config import Agency

log = logging.getLogger(__name__)


def _agencies() -> dict[str, Agency]:
    from . import cli

    return cli.AGENCIES


def _cmd_alerts(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .alerts import build_digest, render_digest

    digest = build_digest(today=args.date, expiry_days=args.expiry_days)
    text = render_digest(digest)
    if args.out:
        Path(args.out).write_text(text)
        log.info("Wrote alert digest (%d items) to %s", len(digest.items), args.out)
    else:
        print(text, end="")
    return 0


def _cmd_trend(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Read a private workspace history as a trend, with its alerts (#362).

    Exit 2 when there is nothing to read: no history under the directory, or a
    named feed without one. A line the history cannot read is named in the
    output and in the log, never dropped silently.
    """
    from .workspace import RENDERERS, WorkspaceError, build_trend

    try:
        trend = build_trend(Path(args.history), feeds=args.feed, expiry_days=args.expiry_days)
    except WorkspaceError as exc:
        log.error("%s", exc)
        return 2
    for skipped in trend.skipped:
        log.warning("%s", skipped.message())
    text = RENDERERS[args.format](trend)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)
        log.info("Wrote the workspace trend for %d feed(s) to %s", len(trend.feeds), out)
    else:
        print(text, end="")
    return 0


def _send_digests(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    emails: list[Any],
    webhooks: list[Any],
) -> int:
    """Send the rendered digests. One recipient SES refuses does not stop the
    others and is never named (see notify.send_via_ses); the step still fails, so
    an operator looks, and the log carries counts and error codes only."""
    from .notify import send_via_ses, send_webhooks

    email_failures = 0
    if emails:
        sender = args.sender or os.environ.get("SES_FROM")
        if not sender:
            parser.error("--send requires --from or the SES_FROM environment variable")
        region = os.environ.get("AWS_REGION", "us-west-2")
        report = send_via_ses(emails, sender, region=region)
        log.info("Sent %d of %d digest email(s) via SES.", report.sent, len(emails))
        email_failures = report.failed
    if webhooks:
        sent_hooks = send_webhooks(webhooks)
        log.info("Posted %d digest webhook(s) of %d configured.", sent_hooks, len(webhooks))
    if email_failures:
        log.error("%d digest email(s) could not be sent; see the warnings above.", email_failures)
        return 1
    return 0


def _cmd_notify(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .alerts import build_digest
    from .notify import (
        build_emails,
        build_webhook_notifications,
        load_subscribers,
        load_subscribers_from_dynamo,
        mask_lines,
    )

    table = args.table or os.environ.get("SUBSCRIPTIONS_TABLE")
    if table:
        region = os.environ.get("AWS_REGION", "us-west-2")
        subscribers = load_subscribers_from_dynamo(table, region=region)
    else:
        subs_path = Path(args.subscriptions) if args.subscriptions else None
        subscribers = load_subscribers(subs_path)
    if os.environ.get("GITHUB_ACTIONS") == "true":
        # This repository is public, so its run logs are a publication. Register
        # a mask for every address, webhook URL and token before anything that
        # could print one runs: the dry-run listing below, a library error that
        # quotes a recipient, or a future log line.
        for command in mask_lines(subscribers, args.sender or os.environ.get("SES_FROM", "")):
            print(command, flush=True)
    digest = build_digest(today=args.date, expiry_days=args.expiry_days)
    unsubscribe_base = os.environ.get("ALERTS_API_BASE")
    emails = build_emails(subscribers, digest, unsubscribe_base=unsubscribe_base)
    webhooks = build_webhook_notifications(subscribers, digest)

    if not emails and not webhooks:
        log.info(
            "Nothing to send: %d subscriber(s), no followed feed needs attention.", len(subscribers)
        )
        return 0

    if args.send:
        return _send_digests(args, parser, emails, webhooks)

    for email in emails:
        print(f"=== To: {email.to}\nSubject: {email.subject}\n\n{email.body}")
    for hook in webhooks:
        print(f"=== Webhook: {hook.url}\n\n{hook.payload['text']}")
    log.info(
        "%d email(s), %d webhook(s) would be sent (dry run; pass --send to send).",
        len(emails),
        len(webhooks),
    )
    return 0


def _cmd_portfolio_digest(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .portfolio_digest import (
        build_portfolio_digest,
        load_snapshot,
        render_portfolio_digest,
        save_snapshot,
    )
    from .rollups import load_rollups

    rollups = load_rollups()
    if args.rollup:
        rollups = [r for r in rollups if r.id == args.rollup]
        if not rollups:
            parser.error(f"no rollup with id {args.rollup!r}")

    sections: list[str] = []
    for rollup in rollups:
        previous = load_snapshot(rollup)
        digest = build_portfolio_digest(rollup, today=args.date, previous_snapshot=previous)
        sections.append(render_portfolio_digest(digest))
        if args.save:
            # Advance the baseline so next week diffs against this run. Off by
            # default: a preview or re-run must not consume movement the next
            # real weekly run should report. The scheduled send passes --save.
            save_snapshot(rollup, digest.snapshot, digest.as_of)

    text = "\n".join(sections)
    if args.out:
        Path(args.out).write_text(text)
        log.info("Wrote portfolio digest for %d rollup(s) to %s", len(rollups), args.out)
    else:
        print(text, end="" if text.endswith("\n") else "\n")
    return 0


def _cmd_coverage_check(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """FIX-08's weekly advisory: warn when plain-language coverage drops.

    Computes instance-weighted coverage over every latest.json the same way
    the /problems/ render does, compares it to the saved baseline, and prints
    either an OK line or a COVERAGE DROP advisory (always exit 0 — the check
    warns, it never blocks a run). --save advances the baseline, the same
    preview-vs-persist split as portfolio-digest.
    """
    from .config import artifacts_dir
    from .findings_national import (
        agency_findings,
        coverage_regression,
        national_problems,
        plain_language_coverage,
    )
    from .publish import registered_agency_dirs

    root = artifacts_dir()
    per_agency: list[list[dict[str, Any]]] = []
    scored = 0
    if root.exists():
        for agency_dir in registered_agency_dirs(root):
            latest = agency_dir / "latest.json"
            if not latest.exists():
                continue
            try:
                artifact = json.loads(latest.read_text())
            except (OSError, ValueError):
                # One unreadable artifact must not abort the advisory; the
                # render loop makes the same call.
                continue
            scored += 1
            per_agency.append(agency_findings(artifact))
    current = plain_language_coverage(national_problems(per_agency, total_agencies=scored))

    baseline_path = root / "coverage-baseline.json"
    previous: dict[str, Any] | None = None
    if baseline_path.exists():
        previous = json.loads(baseline_path.read_text())

    message = coverage_regression(previous, current)
    measured = current["instance_weighted_coverage"] is not None
    if message:
        print(message)
    elif not measured:
        print(
            f"NOT MEASURED  no finding instances in the covered corpus "
            f"({scored} scored agencies), so there is no coverage share to report"
        )
    else:
        print(
            f"OK  instance-weighted plain-language coverage "
            f"{current['instance_weighted_coverage']}% "
            f"({current['curated_codes']}/{current['total_codes']} codes curated, "
            f"{scored} scored agencies)"
        )
    if args.save and not measured:
        # Refused rather than swallowed. Saving would replace a real bar with a
        # reading nobody took, and every later week would be measured against
        # it. Same instinct as refusing to overwrite a corrupt rt-health record.
        print("NOT SAVED  refusing to overwrite the baseline with an unmeasured reading")
    elif args.save:
        _save_coverage_baseline(baseline_path, current, args.date)
    return 0


def _save_coverage_baseline(path: Path, current: dict[str, Any], as_of: dt.date) -> None:
    """Persist the coverage baseline every later week is measured against."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "as_of": as_of.isoformat(),
                "distinct_code_coverage": current["distinct_code_coverage"],
                "instance_weighted_coverage": current["instance_weighted_coverage"],
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )


def _cmd_rollups(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .rollups import publish_rollups

    paths = publish_rollups()
    for path in paths:
        print(path)
    return 0


def _cmd_campaign(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Build one fix-themed support campaign for a configured rollup."""
    from .campaigns import build_program_campaign, render_program_campaign_markdown
    from .rollups import _load_latest, load_rollups, resolve_member_ids

    rollup = next((candidate for candidate in load_rollups() if candidate.id == args.rollup), None)
    if rollup is None:
        parser.error(f"no rollup with id {args.rollup!r}")
    artifacts = [
        artifact
        for agency_id in resolve_member_ids(rollup)
        if (artifact := _load_latest(agency_id)) is not None
    ]
    campaign = build_program_campaign(
        rollup_id=rollup.id,
        rollup_name=rollup.name,
        kind=args.kind,
        artifacts=artifacts,
        as_of=args.date,
    )
    output = (
        render_program_campaign_markdown(campaign)
        if args.format == "markdown"
        else json.dumps(campaign, indent=2, sort_keys=True) + "\n"
    )
    if args.out:
        Path(args.out).write_text(output)
        log.info("Wrote %s campaign for %s to %s", args.kind, rollup.id, args.out)
    else:
        print(output, end="")
    return 0


def _cmd_reindex(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .publish import rebuild_index

    print(rebuild_index())
    return 0


def _cmd_render_site(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .constants_export import write_constants
    from .render_site import render_site

    # Refresh the generated presentation constants first, so a full site render
    # never ships an app whose labels or grade bands drifted from the pipeline.
    write_constants()
    written = render_site()
    log.info("rendered %d static pages/files under web/", len(written))
    return 0


def _cmd_render_constants(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .constants_export import write_constants, write_strings

    print(write_constants())
    print(write_strings())
    return 0


def _cmd_render_measure(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .site_shell import (
        GA4_ID_SETTING,
        MEASURE_KEY_ENV,
        ga4_measurement_id,
        write_measure_script,
    )

    # The deploy's one chance to turn measurement on. An unset or empty secret
    # writes the committed no-op shim; a malformed one fails the deploy with
    # the reason, rather than shipping a broken file (ADR 0055). The GA4 id
    # comes from site-seo.json, not the environment, and is held to the same
    # rule (ADR 0056).
    try:
        ga4_id = ga4_measurement_id()
        on = write_measure_script(Path(args.out), os.environ.get(MEASURE_KEY_ENV), ga4_id=ga4_id)
    except ValueError as exc:
        parser.error(str(exc))
    state = "on" if on else f"off ({MEASURE_KEY_ENV} is not set; nothing will be sent)"
    ga4_state = (
        f"on ({ga4_id})"
        if ga4_id
        else f"off ({GA4_ID_SETTING} in site-seo.json is empty; nothing will load)"
    )
    print(f"wrote {args.out}: site measurement {state}; Google Analytics {ga4_state}")
    return 0


def _cmd_report(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .report import ReportError, generate_report, load_brand

    try:
        brand = load_brand(args.brand) if args.brand else None
        path = generate_report(args.agency, brand=brand, out=args.out)
    except ReportError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    print(path)
    return 0


def _cmd_bundle(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Program report bundle (docs/program-plan.md): validate a request, and
    either print the build plan (--plan) or render the zip + manifest."""
    from .bundle import MAX_AGENCIES, BundleError, build_bundle, parse_request, plan

    try:
        raw = json.loads(Path(args.request).read_text())
    except (OSError, ValueError) as err:
        print(f"error: could not read request {args.request}: {err}", file=sys.stderr)
        return 2
    try:
        request = parse_request(
            raw if isinstance(raw, dict) else {},
            max_agencies=args.max_agencies or MAX_AGENCIES,
        )
        if args.plan is not None:
            args.plan.parent.mkdir(parents=True, exist_ok=True)
            args.plan.write_text(json.dumps(plan(request), indent=2) + "\n")
            print(args.plan)
            return 0
        if args.out is None:
            parser.error("--out is required unless --plan is given")
        manifest = build_bundle(request, args.out)
    except BundleError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    if args.manifest is not None:
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{args.out}: {manifest['included']} of {manifest['requested']} agencies included")
    return 0


def _cmd_bundle_sample(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Render the on-site sample of a Program Report Bundle cover
    (bundle_sample.py): one real, currently published agency, rendered
    through the exact path a paid build uses, with placeholder branding and
    marked SAMPLE throughout. Wired into pages.yml so it regenerates on
    every deploy; see web/bundle/index.html's "See a sample report" link."""
    from .bundle_sample import build_bundle_sample
    from .report import ReportError

    try:
        path = build_bundle_sample(args.out)
    except ReportError as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    print(path)
    return 0


def _cmd_bundle_email(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Render (and with --send, send through SES) the delivery email for a
    built bundle. Rendering never touches the network; --send needs boto3.

    send_via_ses reports a refusal instead of raising, so a send SES refused
    exits 1 with the count, as the workflow path (bundle_order.py email) fails.
    Neither outcome prints the buyer's address: the repository is public, and a
    run log of this command would be a publication. --out keeps the To: line,
    in the operator's own file."""
    from .bundle import BundleError, delivery_email, parse_request
    from .notify import send_via_ses

    try:
        request = parse_request(json.loads(Path(args.request).read_text()))
        manifest = json.loads(Path(args.manifest).read_text())
    except (OSError, ValueError, BundleError) as err:
        print(f"error: {err}", file=sys.stderr)
        return 2
    email = delivery_email(request, manifest, args.download_url, args.expires_on, args.promised_by)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(f"To: {email.to}\nSubject: {email.subject}\n\n{email.body}")
        print(args.out)
    if args.send:
        if not args.sender:
            parser.error("--send needs --from (a verified SES sender)")
        report = send_via_ses([email], args.sender)
        if report.failed:
            print(
                f"error: {report.failed} of {report.sent + report.failed} delivery email(s) "
                "not sent; see the warning above (the recipient is not printed)",
                file=sys.stderr,
            )
            return 1
        print(f"sent {report.sent} delivery email")
    return 0


def _cmd_program_refunds(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """List paid program orders past the two-business-day delivery promise.

    Runs on the operator's machine with the operator's own AWS credentials.
    The public reconciler issue carries counts only, because the repository is
    public and a bundle id is a download capability; this is where the detail
    lives. It reads DynamoDB and S3, prints the Stripe reference and the
    commands that would refund each order, and **refunds nothing**: no Stripe
    credential is used and no Stripe call is made.

    Exit 1 when there is at least one breach, so it can gate a script.
    """
    import boto3  # type: ignore[import-not-found]

    from .program_refunds import breached_orders, render

    table = boto3.resource("dynamodb", region_name=args.region).Table(args.table)
    s3 = boto3.client("s3", region_name=args.region)

    rows: list[dict[str, object]] = []
    scan: dict[str, object] = {}
    while True:
        page = table.scan(**scan)
        rows.extend(page.get("Items") or [])
        start = page.get("LastEvaluatedKey")
        if not start:
            break
        scan = {"ExclusiveStartKey": start}

    def present(bundle_id: str) -> bool:
        from .bundle import archive_key

        try:
            s3.head_object(Bucket=args.bucket, Key=archive_key(bundle_id))
        except Exception:  # botocore ClientError: absent, or unreadable
            return False
        return True

    orders = breached_orders(rows, archive_present=present)
    if args.json:
        print(json.dumps(orders, indent=2, sort_keys=True))
    else:
        print(render(orders), end="")
    return 1 if orders else 0


def _cmd_canary(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .canary import run_canary
    from .validate import VALIDATOR_VERSION

    if args.candidate_version == VALIDATOR_VERSION:
        parser.error(f"--candidate-version {args.candidate_version} is already the pinned version")
    md_path, json_path = run_canary(
        args.candidate_version,
        sample_size=args.sample_size,
        seed=args.seed,
        date=args.date,
        out_dir=Path(args.out) if args.out else None,
        candidate_sha256=args.candidate_sha256,
    )
    print(md_path)
    print(json_path)
    return 0


def _cmd_backfill_index_history(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Restore index.json rows that bounded checkouts dropped (see publish.py)."""
    from .config import artifacts_dir
    from .publish import _write_json, backfill_index_history

    index_path = Path(args.index) if args.index else artifacts_dir() / "index.json"
    mirror = Path(args.mirror)
    if not mirror.is_dir():
        parser.error(f"mirror directory not found: {mirror}")
    index = json.loads(index_path.read_text())
    counts = backfill_index_history(index, mirror)
    print(json.dumps(counts, indent=2, sort_keys=True))
    if args.write:
        _write_json(index_path, index)
        print(f"wrote {index_path}")
    else:
        print("dry run: pass --write to update the index")
    return 0


def _cmd_rescore_history(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Rescore stored earlier-rubric records under the current rubric (offline)."""
    from .config import artifacts_dir
    from .rescore_history import RESCORED_HISTORY_FILENAME, build_rescored_history

    mirror = Path(args.mirror)
    if not mirror.is_dir():
        parser.error(f"mirror directory not found: {mirror}")
    index_path = Path(args.index) if args.index else artifacts_dir() / "index.json"
    index = json.loads(index_path.read_text())
    agencies = index.get("agencies") or {}
    through = {
        str(agency_id): str(entry["history"][-1]["date"])
        for agency_id, entry in agencies.items()
        if entry.get("history")
    }
    document = build_rescored_history(mirror, through, through=through)
    out = Path(args.out) if args.out else index_path.parent / RESCORED_HISTORY_FILENAME
    # Compact on purpose: ~150,000 rows. The file is a derived input to the
    # trend, not a page anyone reads by eye.
    out.write_text(json.dumps(document, sort_keys=True, separators=(",", ":")) + "\n")
    print(json.dumps(document["coverage"], indent=2, sort_keys=True))
    print(f"wrote {out}")
    return 0


def _cmd_reproduce(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .reproduce import ReproduceError, reproduce

    agency = _agencies().get(args.agency)
    if agency is None:
        parser.error(f"unknown agency: {args.agency}")
        return 2
    try:
        result = reproduce(agency, args.date)
    except ReproduceError as exc:
        log.error("%s", exc)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    if result["identical"]:
        print(
            f"\nidentical: {agency.id}/{args.date} reproduces byte-for-byte against feed "
            f"{result['sha256'][:12]} with validator {result['validator_version']}."
        )
        return 0
    print(f"\nDIFFERS from the published artifact ({len(result['differences'])} field(s)):")
    for line in result["differences"]:
        print(f"  - {line}")
    return 1


def _cmd_explain(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Print the deduction-by-deduction trail behind one artifact's grade.

    Exit 2 covers everything this command could not judge: an unreadable file
    and an artifact from a rubric version whose constants this build does not
    carry. Both are refusals rather than verdicts, so neither shares exit 1
    with a real disagreement.
    """
    from .explain import RENDERERS, UnknownRubricVersion, build_trail

    path = Path(args.artifact)
    try:
        artifact = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        log.error("could not read %s: %s", path, exc)
        return 2
    if not isinstance(artifact, dict):
        log.error("%s is not a scorecard artifact", path)
        return 2
    try:
        trail = build_trail(artifact)
    except UnknownRubricVersion as exc:
        log.error("%s", exc)
        return 2
    print(RENDERERS[args.format](trail), end="")
    return 0
