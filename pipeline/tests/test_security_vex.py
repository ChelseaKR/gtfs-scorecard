"""Keep the time-bounded container CVE exceptions honest and synchronized."""

from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

import pytest
import yaml

from scorecard_pipeline import validate
from scorecard_pipeline.validate import VALIDATOR_VERSION

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_validator_vex_matches_trivy_exceptions_and_pin() -> None:
    root = REPOSITORY_ROOT
    vex = json.loads((root / "vex.json").read_text())
    ignored = yaml.safe_load((root / ".trivyignore.yaml").read_text())["vulnerabilities"]

    vex_ids = {item["id"] for item in vex["vulnerabilities"]}
    ignored_ids = {item["id"] for item in ignored}
    assert ignored_ids == vex_ids
    assert vex["metadata"]["component"]["version"] == VALIDATOR_VERSION
    assert all(item["analysis"]["state"] == "not_affected" for item in vex["vulnerabilities"])

    today = dt.date.today()
    expiries = {dt.date.fromisoformat(str(item["expired_at"])) for item in ignored}
    assert min(expiries) > today
    assert max(expiries) <= today + dt.timedelta(days=90)


def test_container_scan_consumes_the_reviewed_ignore_file() -> None:
    workflow = (REPOSITORY_ROOT / ".github" / "workflows" / "container-scan.yml").read_text()
    assert "trivyignores: .trivyignore.yaml" in workflow


# The gtfs-validator 9.0.1 CLI flags that make it fetch a feed itself:
# `-u/--url` is the download, and `-s/--storage_directory` and `--http_header`
# (new in 9.0.0) only apply alongside it. The 8.0.1 httpcore5 exceptions rested
# on this; 9.0.1 ships httpcore5 5.4.4, so they are gone, but the jsoup
# exception in vex.json still cites this test: a feed that reaches the
# validator only as a local zip is read as CSV, never handed to a parser that
# fetches or reads markup.
VALIDATOR_NETWORK_FLAGS = ("-u", "--url", "-s", "--storage_directory", "--http_header")


def test_validator_is_never_handed_a_url(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The jsoup VEX rests on the validator never fetching anything itself.

    ``run_validator`` is the only place in the package that starts the JVM, so
    if its argv never carries a URL or a URL-fetch flag, the shaded HTTP client
    is unreachable. Adding one to the command breaks this test rather than
    silently invalidating the exception recorded in ``vex.json``.
    """
    jar = tmp_path / "validator.jar"
    jar.write_text("")
    monkeypatch.setattr(validate, "ensure_validator", lambda *a, **k: jar)
    monkeypatch.setattr(validate, "_java_binary", lambda: "java")
    gtfs = tmp_path / "feed.zip"
    gtfs.write_text("")
    out = tmp_path / "out"
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_k: object) -> subprocess.CompletedProcess[str]:
        calls.append(list(cmd))
        out.mkdir(parents=True, exist_ok=True)
        (out / "report.json").write_text("{}")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    validate.run_validator(gtfs, out, country_code="us", large_feed=True)

    assert len(calls) == 1
    cmd = calls[0]
    assert not any(flag in cmd for flag in VALIDATOR_NETWORK_FLAGS), cmd
    assert not any(arg.startswith(("http://", "https://", "ftp://")) for arg in cmd), cmd
    # The feed reaches the validator as a local file that already exists.
    assert "-i" in cmd
    assert Path(cmd[cmd.index("-i") + 1]).is_file()


def test_jsoup_exception_names_the_measurement_that_backs_it() -> None:
    """CVE-2026-75140 is a code_not_reachable claim, so it cites its measurement.

    The advisory is against jsoup's XML tree builder, which reaches the shaded
    jar only through flexmark's HTML-to-Markdown and PDF converters. The VEX
    detail has to name the class the advisory is about and the class-load
    measurement that found none of org.jsoup loaded on the scoring path, and
    that measurement has to have been made on the jar that is pinned now: a
    version bump that carries the claim forward without re-running it fails.
    """
    vex = json.loads((REPOSITORY_ROOT / "vex.json").read_text())
    by_id = {item["id"]: item for item in vex["vulnerabilities"]}
    analysis = by_id["CVE-2026-75140"]["analysis"]
    assert analysis["justification"] == "code_not_reachable"
    assert "org.jsoup.parser.XmlTreeBuilder" in analysis["detail"]
    assert "-verbose:class" in analysis["detail"]
    assert "0 org.jsoup" in analysis["detail"]
    assert f"gtfs-validator-{VALIDATOR_VERSION}-cli.jar" in analysis["detail"]
    assert "test_validator_is_never_handed_a_url" in analysis["detail"]
