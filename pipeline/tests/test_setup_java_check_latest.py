"""Every setup-java step fetches the newest Temurin 17.

gtfs-validator 9.x asks for Java 17.0.21.1 or later (its 9.0.0 release notes,
GHSA-6g7j-4xh3-xq2q). With ``java-version: "17"`` alone, setup-java uses
whatever Temurin 17 the runner already caches, which can be older.
``check-latest: true`` makes it resolve the newest published 17.x instead.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).parents[2]
FILES = [*sorted((REPO_ROOT / ".github" / "workflows").glob("*.yml")), REPO_ROOT / "action.yml"]
SETUP_JAVA = re.compile(r"^(\s*)(?:-\s+)?uses:\s*actions/setup-java@", re.M)


def steps_missing_check_latest(text: str) -> list[int]:
    """Return the line numbers of setup-java steps without check-latest: true."""
    missing: list[int] = []
    lines = text.splitlines()
    for match in SETUP_JAVA.finditer(text):
        start = text.count("\n", 0, match.start())
        indent = len(lines[start]) - len(lines[start].lstrip(" -"))
        block: list[str] = []
        for line in lines[start + 1 :]:
            stripped = line.strip()
            if stripped and len(line) - len(line.lstrip(" ")) < indent:
                break
            if stripped.startswith("- "):
                break
            block.append(stripped)
        if "check-latest: true" not in block:
            missing.append(start + 1)
    return missing


def test_there_are_setup_java_steps() -> None:
    total = sum(len(SETUP_JAVA.findall(p.read_text())) for p in FILES)
    assert total >= 7


def test_every_setup_java_step_checks_latest() -> None:
    offenders = {
        str(p.relative_to(REPO_ROOT)): lines
        for p in FILES
        if (lines := steps_missing_check_latest(p.read_text()))
    }
    assert offenders == {}


def test_negative_control_a_step_without_check_latest_is_caught() -> None:
    text = (REPO_ROOT / "action.yml").read_text()
    sabotaged = text.replace("check-latest: true", "check-latest: false")
    assert sabotaged != text
    assert steps_missing_check_latest(sabotaged)
