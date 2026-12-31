"""Contract tests for DOC-21 capability claim ledger and DOC-23 identifier register."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CAPABILITIES_PATH = REPO_ROOT / "docs" / "capabilities.md"
CONTRACTS_PATH = REPO_ROOT / "CONTRACTS.md"
ALLOWED_STATUSES = {"Shipped", "Partial", "Planned", "Externally unvalidated"}
MARKDOWN_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)]+)\)")


def _parse_markdown_table(text: str) -> tuple[list[str], list[list[str]]]:
    table_lines = [line.strip() for line in text.splitlines() if line.strip().startswith("|")]
    assert len(table_lines) >= 3, "Expected a markdown table with header, divider, and rows"
    headers = [cell.strip() for cell in table_lines[0].strip("|").split("|")]
    rows = [[cell.strip() for cell in row.strip("|").split("|")] for row in table_lines[2:]]
    return headers, rows


def test_capabilities_ledger_satisfies_doc21_shape_and_local_links() -> None:
    assert CAPABILITIES_PATH.is_file()
    text = CAPABILITIES_PATH.read_text(encoding="utf-8")
    assert "\u2014" not in text
    headers, rows = _parse_markdown_table(text)
    assert headers == ["Capability", "Status", "Current claim", "Evidence", "Explicit gap"]
    assert len(rows) >= 8

    statuses_by_capability: dict[str, str] = {}
    for row in rows:
        assert len(row) == 5, row
        capability, status, claim, evidence, gap = row
        assert capability and claim and evidence and gap
        assert status in ALLOWED_STATUSES, f"Unexpected DOC-21 status {status!r} on {capability}"
        statuses_by_capability[capability] = status
        links = MARKDOWN_LINK_RE.findall(evidence)
        assert links, f"Row {capability!r} must link at least one repo-local evidence file"

    for target in MARKDOWN_LINK_RE.findall(text):
        if target.startswith(("http://", "https://", "#")):
            continue
        clean = target.split("#", 1)[0]
        resolved = (CAPABILITIES_PATH.parent / clean).resolve()
        assert resolved.exists(), f"Broken repo-local link in docs/capabilities.md: {target}"

    at_rows = [
        status
        for cap, status in statuses_by_capability.items()
        if "VoiceOver" in cap or "assistive-technology" in cap
    ]
    assert at_rows == ["Externally unvalidated"]


def test_contracts_register_satisfies_doc23_shape() -> None:
    assert CONTRACTS_PATH.is_file()
    text = CONTRACTS_PATH.read_text(encoding="utf-8")
    assert "\u2014" not in text
    headers, rows = _parse_markdown_table(text)
    assert "Identifier" in headers
    assert "Owner" in headers
    assert "Change policy" in headers
    assert len(rows) >= 5
    for row in rows:
        assert len(row) == len(headers)
        assert all(cell for cell in row)
