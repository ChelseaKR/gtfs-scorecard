#!/usr/bin/env python3
"""Prepare and verify DISC-07 human-approval-gated outreach packets.

Builds reproducible before-evidence remediation drafts from committed scorecard
artifacts (via ``scorecard_pipeline.evidence_packet``) and checks committed
``docs/outreach/YYYY-MM-DD-*.md`` records for required ``DISC-07`` metadata.

An agent or script may prepare an outreach draft to one-click-ready; it never
dispatches an external send. Every draft defaults to ``PENDING`` human sign-off.

Usage (from ``pipeline/``):

    uv run python scripts/prepare_pilot_outreach.py --agency city-of-wasco
    uv run python scripts/prepare_pilot_outreach.py --verify-dir ../docs/outreach
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "pipeline" / "src"))

from scorecard_pipeline.evidence_packet import build_evidence_packet  # noqa: E402

DEFAULT_ARTIFACTS_ROOT = REPO_ROOT / "data" / "artifacts"
DEFAULT_OUTREACH_DIR = REPO_ROOT / "docs" / "outreach"
DATED_OUTREACH_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.md$")
PENDING_APPROVAL_LINE = (
    "PENDING human maintainer review (replace with `<name>, YYYY-MM-DD` before sending)"
)


def load_agency_artifact(artifacts_root: Path, agency_id: str) -> dict[str, Any]:
    """Read ``<artifacts_root>/<agency_id>/latest.json``."""
    artifact_path = artifacts_root / agency_id / "latest.json"
    if not artifact_path.is_file():
        raise FileNotFoundError(f"No latest.json artifact found at {artifact_path}")
    loaded = json.loads(artifact_path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"Expected JSON object in {artifact_path}")
    return loaded


def _format_work_item_lines(work_items: list[dict[str, Any]]) -> list[str]:
    if not work_items:
        return ["- No open top-fix items are recorded on this baseline."]
    lines: list[str] = []
    for item in work_items:
        priority = item.get("priority", "?")
        code = item.get("notice_code", "unknown")
        observed = str(item.get("observed", "")).replace("\u2014", "-")
        change = str(item.get("requested_change", "")).replace("\u2014", "-")
        acceptance = item.get("acceptance_test") or {}
        category = acceptance.get("category") or "measured"
        lines.extend(
            [
                f"{priority}. **`{code}`** ({category}): {observed}",
                f"   - Fix: {change}",
                f"   - Retest condition: `{category}` stays measured and `{code}` has "
                f"`{acceptance.get('expected_instances', 0)}` instances under the same "
                "rubric and validator baseline.",
            ]
        )
    return lines


def render_pilot_outreach_draft(
    artifact: dict[str, Any],
    *,
    destination: str,
    prepared_date: str = "2026-12-30",
) -> str:
    """Render a DISC-07 outreach record with an embedded reproducible baseline receipt."""
    packet = build_evidence_packet(artifact)
    agency = packet["agency"]
    baseline = packet["baseline"]
    agency_id = str(agency["id"])
    agency_name = str(agency["name"]).replace("\u2014", "-")
    check_url = f"https://gtfsscorecard.org/check/?agency={agency_id}"
    measured = ", ".join(baseline.get("measured_categories") or []) or "none"

    lines = [
        f"# Outreach draft: 90-day GTFS remediation support for {agency_name}",
        "",
        f"- **Prepared date:** `{prepared_date}`",
        f"- **Destination:** {destination}",
        "- **Status:** Draft (one-click-ready; awaiting human maintainer sign-off)",
        f"- **Approved by:** {PENDING_APPROVAL_LINE}",
        "",
        "## Text as prepared",
        "",
        f"Subject: Free GTFS feed check and pre-publish verification for {agency_name}",
        "",
        "Hello,",
        "",
        f"I maintain GTFS Scorecard ({packet['scorecard_url']}), an open-source transit data "
        "quality check built for small and rural agencies and the regional staff who support "
        "them. Everything for an agency's own feed is free and requires no account.",
        "",
        f"On our `{baseline.get('snapshot_date')}` check of the public GTFS zip for "
        f"{agency_name} (`{baseline.get('feed_url')}`), we recorded a baseline receipt "
        f"(Packet ID `{packet['packet_id']}`, SHA-256 `{baseline.get('feed_sha256')}`) with "
        "concrete fixes that would restore or improve how consumer trip planners read the "
        "schedule:",
        "",
        *_format_work_item_lines(packet["work_items"]),
        "",
        "Before publishing an updated zip to your live URL, you or your scheduling vendor can "
        f"test a draft file privately in the browser at {check_url}. The file stays on your "
        "computer, compares directly against your current published baseline, checks whether "
        "the zip bytes actually changed, and generates a plain-text acceptance summary.",
        "",
        "We are running a 90-day remediation pilot to document real before-and-after GTFS "
        "repairs for small systems. If a short walkthrough or a fresh retest receipt after "
        "your next export would help, reply here and we will run an immediate verification "
        "pass as soon as the updated zip is live.",
        "",
        "Best regards,",
        "<Maintainer signature added upon human approval>",
        "",
        "## Reproducible baseline receipt (committed before-evidence)",
        "",
        f"- **Packet ID:** `{packet['packet_id']}`",
        f"- **Agency slug:** `{agency_id}`",
        f"- **Scorecard URL:** {packet['scorecard_url']}",
        f"- **Pre-publish draft checker:** {check_url}",
        f"- **Snapshot date:** `{baseline.get('snapshot_date')}`",
        f"- **Baseline grade and score:** `{baseline.get('grade')}` "
        f"(`{baseline.get('score')}` / 100)",
        f"- **Feed URL:** `{baseline.get('feed_url')}`",
        f"- **Feed SHA-256:** `{baseline.get('feed_sha256')}`",
        f"- **Validator version:** `{baseline.get('validator_version')}`",
        f"- **Rubric / scoring profile:** `{baseline.get('rubric_version')}` / "
        f"`{baseline.get('scoring_profile_id')}`",
        f"- **Reader archive profile:** `{baseline.get('reader_archive_profile')}`",
        f"- **Measured categories:** `{measured}`",
        "",
    ]
    return "\n".join(lines)


def verify_outreach_file(path: Path) -> list[str]:
    """Check one dated outreach Markdown artifact against DISC-07 shape rules."""
    problems: list[str] = []
    if not DATED_OUTREACH_NAME.match(path.name):
        problems.append(f"{path.name}: filename must match YYYY-MM-DD-<slug>.md")
    text = path.read_text(encoding="utf-8")
    if "**Destination:**" not in text and "Destination:" not in text:
        problems.append(f"{path.name}: missing Destination declaration")
    if "**Approved by:**" not in text and "Approved by:" not in text:
        problems.append(f"{path.name}: missing Approved by declaration (DISC-07)")
    if "## Text as prepared" not in text and "## Text as sent" not in text:
        problems.append(f"{path.name}: missing '## Text as prepared' or '## Text as sent' section")
    if "\u2014" in text:
        problems.append(f"{path.name}: contains em dash (U+2014); house style requires zero")
    return problems


def verify_outreach_directory(outreach_dir: Path) -> list[str]:
    """Verify all dated outreach drafts in ``outreach_dir``."""
    if not outreach_dir.is_dir():
        return [f"{outreach_dir}: outreach directory does not exist"]
    candidates = sorted(p for p in outreach_dir.glob("*.md") if p.name.lower() != "readme.md")
    if not candidates:
        return [f"{outreach_dir}: contains no dated outreach records"]
    problems: list[str] = []
    for path in candidates:
        problems.extend(verify_outreach_file(path))
    return problems


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--agency",
        type=str,
        default=None,
        help="Agency slug under data/artifacts/ to build a remediation outreach draft for",
    )
    parser.add_argument(
        "--destination",
        type=str,
        default="Agency transit contact or regional technical-assistance liaison (email)",
        help="Target channel or recipient role recorded under DISC-07 Destination",
    )
    parser.add_argument(
        "--prepared-date",
        type=str,
        default="2026-12-30",
        help="ISO date string recorded on the prepared draft",
    )
    parser.add_argument(
        "--artifacts-root",
        type=Path,
        default=DEFAULT_ARTIFACTS_ROOT,
        help="Path to data/artifacts directory",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional output Markdown path (prints to stdout when omitted)",
    )
    parser.add_argument(
        "--verify-dir",
        type=Path,
        default=None,
        help="Verify all dated outreach files in the given directory against DISC-07",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.verify_dir is not None:
        problems = verify_outreach_directory(args.verify_dir)
        if problems:
            for item in problems:
                print(f"FAIL: {item}", file=sys.stderr)
            return 1
        print(f"OK: verified DISC-07 outreach records in {args.verify_dir}")
        return 0

    if not args.agency:
        parser.error("Pass either --agency <slug> or --verify-dir <dir>")

    artifact = load_agency_artifact(args.artifacts_root, args.agency)
    rendered = render_pilot_outreach_draft(
        artifact,
        destination=args.destination,
        prepared_date=args.prepared_date,
    )
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(rendered, encoding="utf-8")
        return 0
    print(rendered, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
