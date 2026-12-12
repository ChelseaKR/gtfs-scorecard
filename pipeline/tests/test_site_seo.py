"""Subprocess tests for the deterministic structural SEO gate."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "pipeline" / "scripts" / "check_site_seo.py"
ORIGIN = "https://example.test"
# The site-measurement contract (ADR 0055): one declared script on every page,
# one destination host, nothing else naming a telemetry host.
MEASURE_HOST = "https://measure.example.test"
MEASURE_TAG = '<script src="/src/measure.js" defer></script>'


def _with_not_found_page(tmp_path: Path, *, noindex: bool) -> tuple[Path, Path]:
    """The valid fixture plus a root-level 404.html the config names as noindex."""
    site, config = _write_fixture(tmp_path)
    _write_text(
        site,
        "404.html",
        _page(
            "/404.html",
            "Page not found",
            "Nothing is published at this address.",
            body='<a href="/">Home</a>',
            noindex=noindex,
        ),
    )
    raw = json.loads(config.read_text(encoding="utf-8"))
    raw["noindex_path_patterns"].append("/404.html")
    config.write_text(json.dumps(raw), encoding="utf-8")
    return site, config


def test_a_noindex_pattern_can_name_one_html_file_at_the_site_root(tmp_path: Path) -> None:
    """The host's missing-address page is a file, `/404.html`, not a folder.

    A pattern had to end in `/`, so that page could not be listed as noindex,
    and an unlisted page carrying a robots meta is itself a finding.
    """
    site, config = _with_not_found_page(tmp_path, noindex=True)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["summary"]["noindex_pages"] == 3
    assert payload["summary"]["indexable_pages"] == 5


def test_a_listed_html_file_that_is_indexable_is_a_finding(tmp_path: Path) -> None:
    site, config = _with_not_found_page(tmp_path, noindex=False)
    report = tmp_path / "report.json"

    assert _run(site, config, report).returncode == 1
    assert "noindex.missing" in _codes(report)


@pytest.mark.parametrize(
    "pattern",
    ["/404", "/404.htm", "/*.html", "/drafts/*.html", "/notes.txt", "/404.html/extra"],
)
def test_a_file_pattern_is_one_html_file_and_nothing_looser(tmp_path: Path, pattern: str) -> None:
    """The one new form is a fixed `.html` path. No wildcard file names."""
    site, config = _write_fixture(tmp_path)
    raw = json.loads(config.read_text(encoding="utf-8"))
    raw["noindex_path_patterns"].append(pattern)
    config.write_text(json.dumps(raw), encoding="utf-8")

    result = _run(site, config, tmp_path / "report.json")

    assert result.returncode == 2
    assert "invalid path pattern" in (result.stdout + result.stderr)


# ADR 0056: every measured page carries the footer opt-out control.
OPT_OUT = "<span data-analytics-toggle>Opt out of analytics</span>"
MEASURE_SHIM = f'/* fixture shim */\nvar HOST = "{MEASURE_HOST}";\n'
# ADR 0056: the one other host the declared script may name.
GA4_LOADER_HOST = "https://www.googletagmanager.com"


def _page(
    public_path: str,
    title: str,
    description: str,
    *,
    body: str,
    canonical_path: str | None = None,
    extra_head: str = "",
    h1: str | None = "Page heading",
    language: str = "en",
    noindex: bool = False,
    og_url: str | None = None,
    measured: bool = True,
) -> str:
    canonical = f"{ORIGIN}{canonical_path or public_path}"
    social_url = og_url or canonical
    robots = '<meta name="robots" content="noindex,follow">' if noindex else ""
    heading = f"<h1>{h1}</h1>" if h1 is not None else ""
    measure = MEASURE_TAG if measured else ""
    return f"""<!doctype html>
<html lang="{language}">
<head>
  <meta charset="utf-8">
  <title>{title}</title>
  <meta name="description" content="{description}">
  <link rel="canonical" href="{canonical}">
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{description}">
  <meta property="og:type" content="website">
  <meta property="og:url" content="{social_url}">
  <meta property="og:image" content="{ORIGIN}/og.png">
  {robots}
  {measure}
  {extra_head}
</head>
<body>{heading}{body}{OPT_OUT if measured else ""}</body>
</html>
"""


def _write_text(site: Path, relative: str, content: str) -> None:
    path = site / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _config() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "site_origin": ORIGIN,
        "sitemap_path": "sitemap.xml",
        "robots_path": "robots.txt",
        "retained_redirects_path": "_meta/retained-agency-redirects.json",
        "fragment_exempt_prefixes": ["/app/"],
        "noindex_path_patterns": [
            "/agency/*/board/",
            "/agency/*/brief/",
        ],
        "canonical_aliases": {"/app/": "/agencies/"},
        "hreflang_groups": [{"en": "/", "es": "/es/"}],
        "required_json_ld_types": {"/agency/*/": ["Dataset"]},
        "title_length": [5, 60],
        "description_length": [10, 155],
        "redirect_aliases": {
            "/old/": "/target/?view=all#section",
        },
        "measurement_script": "/src/measure.js",
        "measurement_host": MEASURE_HOST,
        "measurement_ga4_host": GA4_LOADER_HOST,
        "measurement_ga4_id": "",
    }


def _write_fixture(tmp_path: Path) -> tuple[Path, Path]:
    site = tmp_path / "site"
    en_alternates = (
        f'<link rel="alternate" hreflang="en" href="{ORIGIN}/">'
        f'<link rel="alternate" hreflang="es" href="{ORIGIN}/es/">'
    )
    es_alternates = (
        f'<link rel="alternate" hreflang="en" href="{ORIGIN}/">'
        f'<link rel="alternate" hreflang="es" href="{ORIGIN}/es/">'
    )
    _write_text(
        site,
        "index.html",
        _page(
            "/",
            "Home title",
            "Home description",
            extra_head=(
                en_alternates + '<script type="application/ld+json">'
                '{"@context":"https://schema.org","@type":"WebSite",'
                '"dateModified":"2026-07-29"}</script>'
            ),
            body=(
                '<a href="/target/#section">Target section</a>'
                '<a href="/app/#/agency/demo">SPA route</a>'
                '<form action="/target/?from=form"></form>'
                '<script src="/app.js"></script>'
            ),
        ),
    )
    _write_text(
        site,
        "es/index.html",
        _page(
            "/es/",
            "Inicio",
            "Descripción en español",
            extra_head=es_alternates,
            body='<a href="/">English</a>',
            language="es",
        ),
    )
    _write_text(
        site,
        "agencies/index.html",
        _page(
            "/agencies/",
            "Agency directory",
            "Agency directory description",
            body='<a href="/agency/demo/">Demo agency</a>',
        ),
    )
    _write_text(
        site,
        "app/index.html",
        _page(
            "/app/",
            "Interactive agency search",
            "Interactive search description",
            canonical_path="/agencies/",
            og_url=f"{ORIGIN}/agencies/",
            h1=None,
            body='<a href="/app/#/agency/demo">Open demo</a>',
        ),
    )
    for relative, public_path, noindex in (
        ("agency/demo/index.html", "/agency/demo/", False),
        ("agency/demo/board/index.html", "/agency/demo/board/", True),
        ("agency/demo/brief/index.html", "/agency/demo/brief/", True),
    ):
        _write_text(
            site,
            relative,
            _page(
                public_path,
                "Repeated agency metadata",
                "Repeated agency description",
                noindex=noindex,
                extra_head=(
                    ""
                    if noindex
                    else (
                        '<script type="application/ld+json">'
                        '{"@context":"https://schema.org","@type":"Dataset",'
                        f'"url":"{ORIGIN}/agency/demo/",'
                        '"distribution":{"@type":"DataDownload",'
                        f'"contentUrl":"{ORIGIN}/data/demo.json"'
                        "}}</script>"
                    )
                ),
                body='<a href="/agencies/">Directory</a>',
            ),
        )
    _write_text(
        site,
        "target/index.html",
        _page(
            "/target/",
            "Target title",
            "Target description",
            body=(
                '<section id="section">Target</section><svg><title>Inline map feature</title></svg>'
            ),
        ),
    )
    redirect_target = "/target/?view=all#section"
    _write_text(
        site,
        "old/index.html",
        f"""<!doctype html>
<html lang="en"><head>
<title>Moved page</title>
<meta http-equiv="refresh" content="0; url={redirect_target}">
<link rel="canonical" href="{ORIGIN}/target/?view=all">
</head><body><h1>Moved</h1><a href="{redirect_target}">Continue</a></body></html>
""",
    )
    (site / "app.js").write_text("/* fixture */\n", encoding="utf-8")
    _write_text(site, "src/measure.js", MEASURE_SHIM)
    (site / "og.png").write_bytes(b"png")
    # The file the agency Dataset advertises as its download. A structured
    # block is the one place a URL appears that no link or asset check reads,
    # so the valid fixture has to carry one for the checks below to mean
    # anything.
    _write_text(site, "data/demo.json", '{"demo": true}\n')
    sitemap_urls = (
        "/",
        "/agencies/",
        "/agency/demo/",
        "/es/",
        "/target/",
    )
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join(
            f"<url><loc>{ORIGIN}{url}</loc><lastmod>2026-07-29</lastmod></url>"
            for url in sitemap_urls
        )
        + "</urlset>\n"
    )
    (site / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (site / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {ORIGIN}/sitemap.xml\n",
        encoding="utf-8",
    )
    _write_text(
        site,
        "_meta/retained-agency-redirects.json",
        json.dumps({"schema_version": 1, "redirects": {}}),
    )
    config = tmp_path / "site-seo.json"
    config.write_text(json.dumps(_config()), encoding="utf-8")
    return site, config


def _run(
    site: Path,
    config: Path,
    report: Path,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed interpreter and test-owned paths
        [
            sys.executable,
            str(CHECKER),
            "--site-root",
            str(site),
            "--config",
            str(config),
            "--report",
            str(report),
        ],
        check=False,
        capture_output=True,
        text=True,
    )


def _codes(report: Path) -> set[str]:
    payload = json.loads(report.read_text(encoding="utf-8"))
    return {item["code"] for item in payload["findings"]}


def _replace(path: Path, old: str, new: str) -> None:
    content = path.read_text(encoding="utf-8")
    assert old in content
    path.write_text(content.replace(old, new), encoding="utf-8")


def _write_redirect_page(
    site: Path,
    relative_path: str,
    target: str,
    *,
    canonical_path: str = "/agency/demo/",
) -> None:
    _write_text(
        site,
        relative_path,
        f"""<!doctype html>
<html lang="en"><head>
<title>Moved agency</title>
<meta http-equiv="refresh" content="0; url={target}">
<link rel="canonical" href="{ORIGIN}{canonical_path}">
</head><body><h1>Moved</h1><a href="{target}">Continue</a></body></html>
""",
    )


def _set_retained_redirects(site: Path, redirects: dict[str, str]) -> None:
    _write_text(
        site,
        "_meta/retained-agency-redirects.json",
        json.dumps({"schema_version": 1, "redirects": redirects}),
    )


def test_valid_site_passes_with_deterministic_report_and_canonical_alias(
    tmp_path: Path,
) -> None:
    site, config = _write_fixture(tmp_path)
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"

    first_result = _run(site, config, first)
    second_result = _run(site, config, second)

    assert first_result.returncode == second_result.returncode == 0
    assert first.read_bytes() == second.read_bytes()
    payload = json.loads(first.read_text(encoding="utf-8"))
    assert payload["schema_version"] == 1
    assert payload["status"] == "pass"
    assert payload["summary"] == {
        "canonical_aliases": 1,
        "errors": 0,
        "findings": 0,
        "html_files": 9,
        "indexable_pages": 5,
        "measured_pages": 8,
        "noindex_pages": 2,
        "redirect_aliases": 1,
    }


def test_manifest_authorized_agency_redirect_is_excluded_from_sitemap(
    tmp_path: Path,
) -> None:
    site, config = _write_fixture(tmp_path)
    _write_redirect_page(
        site,
        "agency/demo-retired/index.html",
        "/agency/demo/",
    )
    _set_retained_redirects(site, {"/agency/demo-retired/": "/agency/demo/"})
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 0
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["summary"] == {
        "canonical_aliases": 1,
        "errors": 0,
        "findings": 0,
        "html_files": 10,
        "indexable_pages": 5,
        "measured_pages": 8,
        "noindex_pages": 2,
        "redirect_aliases": 2,
    }


def test_current_agency_redirect_without_manifest_authority_fails(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _write_text(
        site,
        "agency/current/index.html",
        _page(
            "/agency/current/",
            "Current agency",
            "Current agency description",
            extra_head=(
                '<script type="application/ld+json">'
                '{"@context":"https://schema.org","@type":"Dataset",'
                f'"url":"{ORIGIN}/agency/current/"'
                "}</script>"
            ),
            body='<a href="/agencies/">Directory</a>',
        ),
    )
    _replace(
        site / "sitemap.xml",
        "</urlset>",
        f"<url><loc>{ORIGIN}/agency/current/</loc></url></urlset>",
    )
    _write_redirect_page(
        site,
        "agency/demo/index.html",
        "/agency/current/",
        canonical_path="/agency/current/",
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "redirect.unconfigured" in _codes(report)


@pytest.mark.parametrize(
    ("relative_path", "target"),
    [
        ("retired/index.html", "/agency/demo/"),
        ("agency/demo-retired/index.html", "https://other.test/agency/demo/"),
        ("agency/demo-retired/index.html", "/agency/missing/"),
        ("agency/demo-retired/index.html", "/agency/demo/?from=retired"),
        ("agency/demo-retired/index.html", "/agency/demo-retired/"),
    ],
    ids=["non-agency", "external", "missing-target", "query", "self"],
)
def test_untrusted_dynamic_redirects_remain_unconfigured(
    tmp_path: Path,
    relative_path: str,
    target: str,
) -> None:
    site, config = _write_fixture(tmp_path)
    _write_redirect_page(site, relative_path, target)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "redirect.unconfigured" in _codes(report)


def test_manifest_authorized_redirect_target_must_be_indexable(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _write_redirect_page(site, "agency/demo-retired/index.html", "/agency/demo/")
    _set_retained_redirects(site, {"/agency/demo-retired/": "/agency/demo/"})
    _replace(
        site / "agency/demo/index.html",
        "</head>",
        '<meta name="robots" content="noindex,follow"></head>',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "alias.target_noindex" in _codes(report)


def test_manifest_authorized_redirect_is_rejected_from_sitemap(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _write_redirect_page(site, "agency/demo-retired/index.html", "/agency/demo/")
    _set_retained_redirects(site, {"/agency/demo-retired/": "/agency/demo/"})
    _replace(
        site / "sitemap.xml",
        "</urlset>",
        f"<url><loc>{ORIGIN}/agency/demo-retired/</loc></url></urlset>",
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "sitemap.unexpected_url" in _codes(report)


@pytest.mark.parametrize(
    "payload",
    [
        '{"schema_version":1,"redirects":{},"unknown":true}',
        '{"schema_version":true,"redirects":{}}',
        '{"schema_version":1,"redirects":[]}',
        '{"schema_version":1,"redirects":{"/agency/BAD/":"/agency/demo/"}}',
        (
            '{"schema_version":1,"redirects":{'
            '"/agency/demo-retired/":"/agency/demo/",'
            '"/agency/demo-retired/":"/agency/demo/"}}'
        ),
    ],
    ids=["unknown-key", "bool-version", "non-object", "unsafe-id", "duplicate-key"],
)
def test_retained_redirect_manifest_is_strict_and_fails_closed(
    tmp_path: Path,
    payload: str,
) -> None:
    site, config = _write_fixture(tmp_path)
    _write_text(site, "_meta/retained-agency-redirects.json", payload)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert {"redirect.manifest_invalid", "redirect.manifest_unreadable"} & _codes(report)


def test_retained_redirect_manifest_rejects_canonical_alias_overlap(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["canonical_aliases"]["/agency/demo/"] = "/agencies/"
    config.write_text(json.dumps(payload), encoding="utf-8")
    _write_redirect_page(site, "agency/demo-retired/index.html", "/agency/demo/")
    _set_retained_redirects(site, {"/agency/demo-retired/": "/agency/demo/"})
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "redirect.manifest_invalid" in _codes(report)


def test_retained_agency_redirect_target_must_be_terminal(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _write_redirect_page(
        site,
        "agency/demo-retired/index.html",
        "/agency/demo-older/",
        canonical_path="/agency/demo-older/",
    )
    _write_redirect_page(
        site,
        "agency/demo-older/index.html",
        "/agency/demo/",
    )
    _set_retained_redirects(
        site,
        {
            "/agency/demo-retired/": "/agency/demo-older/",
            "/agency/demo-older/": "/agency/demo/",
        },
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert {"redirect.manifest_invalid", "redirect.unconfigured"} <= _codes(report)


def test_reports_local_references_fragments_and_duplicate_ids(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "index.html",
        "</body>",
        (
            '<a href="/missing/">Broken link</a>'
            '<a href="/target/#absent">Broken fragment</a>'
            '<form action="/missing-form/"></form>'
            '<script src="/missing.js"></script>'
            '<div id="duplicate"></div><span id="duplicate"></span></body>'
        ),
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert {
        "asset.missing_target",
        "form.missing_target",
        "fragment.missing",
        "html.duplicate_id",
        "link.missing_target",
    } <= _codes(report)


def test_a_failed_run_names_its_findings_in_the_log(tmp_path: Path) -> None:
    # A stopped deploy is read from its log first; the report is a run artifact.
    site, config = _write_fixture(tmp_path)
    _replace(site / "index.html", "</body>", '<a href="/missing/">Broken link</a></body>')

    result = _run(site, config, tmp_path / "report.json")

    assert result.returncode == 1
    assert "Structural SEO checks failed (1 findings)." in result.stdout
    assert "  link.missing_target  index.html: " in result.stdout
    assert "/missing/" in result.stdout


def test_a_failed_run_caps_the_findings_it_logs(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    links = "".join(f'<a href="/missing-{n}/">x</a>' for n in range(30))
    _replace(site / "index.html", "</body>", links + "</body>")

    result = _run(site, config, tmp_path / "report.json")

    assert result.returncode == 1
    assert result.stdout.count("link.missing_target") == 25
    assert "... and 5 more in the report." in result.stdout


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test/app.js",
        "http://example.test:80/app.js",
    ],
)
def test_same_site_http_asset_is_rejected(tmp_path: Path, url: str) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "index.html",
        '<script src="/app.js"></script>',
        f'<script src="{url}"></script>',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "asset.insecure_same_site" in _codes(report)


def test_non_hreflang_alternate_link_remains_an_asset_check(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "index.html",
        "</head>",
        '<link rel="alternate" type="application/atom+xml" href="/missing-feed.xml"></head>',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "asset.missing_target" in _codes(report)


def test_srcset_data_url_does_not_create_a_bogus_local_asset(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "index.html",
        "</body>",
        '<img alt="" srcset="data:image/png;base64,AAAA 1x, /og.png 2x"></body>',
    )
    report = tmp_path / "report.json"

    assert _run(site, config, report).returncode == 0


def test_srcset_still_checks_non_data_candidates(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "index.html",
        "</body>",
        '<img alt="" srcset="/og.png 1x, /missing.png 2x"></body>',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "asset.missing_target" in _codes(report)


def test_measurement_contract_requires_exactly_one_script_on_every_page(
    tmp_path: Path,
) -> None:
    """A page without the script is one the disclosure does not describe; a
    page with two reports every view twice; a redirect stub is not a page a
    reader is on. Each is its own finding so the report says which."""
    site, config = _write_fixture(tmp_path)
    _replace(site / "agencies/index.html", MEASURE_TAG, "")
    _replace(site / "index.html", MEASURE_TAG, MEASURE_TAG + MEASURE_TAG)
    _replace(site / "old/index.html", "</head>", MEASURE_TAG + "</head>")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    payload = json.loads(report.read_text(encoding="utf-8"))
    by_code = {(item["code"], item["path"]) for item in payload["findings"]}
    assert ("measurement.missing", "agencies/index.html") in by_code
    assert ("measurement.duplicate", "index.html") in by_code
    assert ("measurement.on_redirect", "old/index.html") in by_code
    # The count beside html_files is of pages that hold the contract, so it
    # excludes all three and is printed even when the run fails.
    assert payload["summary"]["measured_pages"] == 6


def test_measurement_contract_requires_the_opt_out_on_every_measured_page(
    tmp_path: Path,
) -> None:
    site, config = _write_fixture(tmp_path)
    report = tmp_path / "report.json"
    assert _run(site, config, report).returncode == 0, report.read_text(encoding="utf-8")

    # Negative control: strip the control from one page, assert it is gone,
    # and the gate names that page.
    _replace(site / "agencies/index.html", OPT_OUT, "")
    assert "data-analytics-toggle" not in (site / "agencies/index.html").read_text(encoding="utf-8")

    result = _run(site, config, report)

    assert result.returncode == 1
    payload = json.loads(report.read_text(encoding="utf-8"))
    missing = [i["path"] for i in payload["findings"] if i["code"] == "measurement.opt_out_missing"]
    assert missing == ["agencies/index.html"]


def test_measurement_contract_holds_the_script_to_its_one_declared_host(
    tmp_path: Path,
) -> None:
    site, config = _write_fixture(tmp_path)
    _write_text(
        site,
        "src/measure.js",
        MEASURE_SHIM + 'var MIRROR = "https://collector.example.org/e";\n',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    payload = json.loads(report.read_text(encoding="utf-8"))
    findings = [
        item for item in payload["findings"] if item["code"] == "measurement.undeclared_host"
    ]
    assert [item["path"] for item in findings] == ["src/measure.js"]
    assert findings[0]["message"] == (
        "the measurement script names 'collector.example.org'; only "
        "'measure.example.test' and 'www.googletagmanager.com' are declared for it"
    )


def test_the_declared_script_may_load_ga4_and_nothing_else_may(tmp_path: Path) -> None:
    """ADR 0056: GA4 reaches a page only through the declared script. The
    same loader URL that passes inside it is a finding on a page, in an inline
    script, or in any other JavaScript file, and so is a GA4 collection host."""
    site, config = _write_fixture(tmp_path)
    loader = f'var LOADER = "{GA4_LOADER_HOST}/gtag/js?id=";\n'
    _write_text(site, "src/measure.js", MEASURE_SHIM + loader)
    report = tmp_path / "report.json"

    assert _run(site, config, report).returncode == 0, report.read_text(encoding="utf-8")

    # Negative control: the same loader anywhere else fails, and the sabotage
    # is asserted to have landed before the verdict is read.
    _replace(
        site / "index.html",
        "</head>",
        f'<script async src="{GA4_LOADER_HOST}/gtag/js?id=G-TEST1234"></script></head>',
    )
    _write_text(site, "other.js", "fetch('https://region1.analytics.google.com/g/collect');\n")
    assert f"{GA4_LOADER_HOST}/gtag/js" in (site / "index.html").read_text(encoding="utf-8")

    result = _run(site, config, report)

    assert result.returncode == 1
    payload = json.loads(report.read_text(encoding="utf-8"))
    by_code = {(item["code"], item["path"]) for item in payload["findings"]}
    assert ("privacy.telemetry_asset", "index.html") in by_code
    assert ("privacy.telemetry_script", "other.js") in by_code
    assert not any(item["path"] == "src/measure.js" for item in payload["findings"])


def test_measurement_contract_fails_when_the_declared_script_is_absent(
    tmp_path: Path,
) -> None:
    site, config = _write_fixture(tmp_path)
    (site / "src" / "measure.js").unlink()
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    codes = _codes(report)
    assert "measurement.script_missing" in codes
    # The pages still reference it, so the existing asset check fires too.
    assert "asset.missing_target" in codes


def test_measurement_may_come_only_from_the_declared_script(tmp_path: Path) -> None:
    """The host is allowed in one file. An inline script naming it, a second
    script naming it, or the vendor SDK loader itself is each a finding."""
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "index.html",
        "</head>",
        (
            f"<script>fetch('{MEASURE_HOST}/i/v0/e/')</script>"
            '<script src="https://us-assets.i.posthog.com/static/array.js"></script>'
            "</head>"
        ),
    )
    _write_text(site, "app.js", f'fetch("{MEASURE_HOST}/i/v0/e/");\n')
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    payload = json.loads(report.read_text(encoding="utf-8"))
    by_code = {(item["code"], item["path"]) for item in payload["findings"]}
    assert ("privacy.telemetry_script", "index.html") in by_code
    assert ("privacy.telemetry_script", "app.js") in by_code
    assert ("privacy.telemetry_asset", "index.html") in by_code


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("measurement_script", "src/measure.js"),
        ("measurement_script", "/src/measure.css"),
        ("measurement_script", "//evil.example/measure.js"),
        ("measurement_host", "http://measure.example.test"),
        ("measurement_host", "https://measure.example.test/collect"),
        ("measurement_host", "https://user@measure.example.test"),
        ("measurement_host", 7),
        ("measurement_ga4_host", "http://www.googletagmanager.com"),
        ("measurement_ga4_host", "https://www.googletagmanager.com/gtag/js"),
        ("measurement_ga4_id", "UA-12345-1"),
        ("measurement_ga4_id", 'G-ABC123"; alert(1); //'),
        ("measurement_ga4_id", "g-abc123"),
        ("measurement_ga4_id", None),
    ],
)
def test_measurement_settings_are_validated_strictly(
    tmp_path: Path, key: str, value: object
) -> None:
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload[key] = value
    config.write_text(json.dumps(payload), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 2
    assert json.loads(report.read_text(encoding="utf-8"))["errors"][0]["code"] == "config.invalid"


def test_no_tracking_contract_rejects_known_telemetry_hosts(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "index.html",
        "</head>",
        (
            '<script src="https://www.googletagmanager.com/gtag/js?id=G-TEST"></script>'
            "<script>fetch('https://www.google-analytics.com/collect')</script>"
            "</head>"
        ),
    )
    _write_text(
        site,
        "telemetry.js",
        'fetch("https://region1.google-analytics.com/collect");\n',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert {
        "privacy.telemetry_asset",
        "privacy.telemetry_script",
    } <= _codes(report)


def test_metadata_noindex_and_duplicate_metadata_findings(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "agencies/index.html",
        "<title>Agency directory</title>",
        "<title>Home title</title>",
    )
    _replace(
        site / "agencies/index.html",
        'content="Agency directory">',
        'content="Home title">',
    )
    _replace(
        site / "agencies/index.html",
        "Agency directory description",
        "Home description",
    )
    _replace(
        site / "agency/demo/board/index.html",
        '<meta name="robots" content="noindex,follow">',
        "",
    )
    _replace(
        site / "app/index.html",
        f'<meta property="og:url" content="{ORIGIN}/agencies/">',
        f'<meta property="og:url" content="{ORIGIN}/app/">',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert {
        "metadata.duplicate_description",
        "metadata.duplicate_title",
        "metadata.og_url_mismatch",
        "noindex.missing",
    } <= _codes(report)


@pytest.mark.parametrize("omit_head_close", [False, True])
def test_seo_elements_outside_head_are_rejected(
    tmp_path: Path,
    omit_head_close: bool,
) -> None:
    site, config = _write_fixture(tmp_path)
    misplaced = (
        '<meta http-equiv="refresh" content="0; url=/target/">'
        f'<link rel="canonical" href="{ORIGIN}/target/">'
        '<meta name="robots" content="noindex,follow">'
        f'<link rel="alternate" hreflang="en" href="{ORIGIN}/">'
    )
    if omit_head_close:
        _replace(site / "index.html", "</head>\n<body>", f"<body>{misplaced}")
    else:
        _replace(site / "index.html", "</body>", f"{misplaced}</body>")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "html.seo_outside_head" in _codes(report)


def test_second_head_inside_body_cannot_satisfy_metadata_contract(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    page = site / "index.html"
    content = page.read_text(encoding="utf-8")
    content = content.replace("<head>", "<head></head><body><head>", 1)
    content = content.replace("</head>\n<body>", "</head>", 1)
    page.write_text(content, encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    codes = _codes(report)
    assert "html.seo_outside_head" in codes
    assert "metadata.canonical_missing" in codes
    assert "metadata.description_missing" in codes
    assert "metadata.title_missing" in codes


def test_redirect_canonical_preserves_query_but_drops_fragment(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    passing_report = tmp_path / "passing.json"
    assert _run(site, config, passing_report).returncode == 0

    _replace(
        site / "old/index.html",
        f'<link rel="canonical" href="{ORIGIN}/target/?view=all">',
        f'<link rel="canonical" href="{ORIGIN}/target/">',
    )
    report = tmp_path / "report.json"
    result = _run(site, config, report)

    assert result.returncode == 1
    assert "redirect.canonical_target" in _codes(report)


def test_redirect_refresh_and_fallback_keep_full_target(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "old/index.html",
        'content="0; url=/target/?view=all#section"',
        'content="0; url=/target/?view=all"',
    )
    _replace(
        site / "old/index.html",
        'href="/target/?view=all#section">Continue',
        'href="/target/?view=all">Continue',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert {"redirect.fallback_target", "redirect.refresh_target"} <= _codes(report)


@pytest.mark.parametrize(
    ("relative_path", "old", "new", "expected_code"),
    [
        (
            "index.html",
            "</head>",
            '<script type="application/ld+json">{"value":NaN}</script></head>',
            "jsonld.malformed",
        ),
        (
            "index.html",
            "</head>",
            '<script type="application/ld+json">{not-json}</script></head>',
            "jsonld.malformed",
        ),
        (
            "index.html",
            "</head>",
            ('<script type="application/ld+json">{"dateModified":"2026-02-30"}</script></head>'),
            "jsonld.invalid_date",
        ),
        (
            "sitemap.xml",
            "<lastmod>2026-07-29</lastmod>",
            "<lastmod>2026-02-30</lastmod>",
            "sitemap.invalid_lastmod",
        ),
        (
            "robots.txt",
            f"Sitemap: {ORIGIN}/sitemap.xml",
            f"Sitemap: {ORIGIN}/wrong.xml",
            "robots.sitemap_pointer",
        ),
        (
            "es/index.html",
            f'<link rel="alternate" hreflang="en" href="{ORIGIN}/">',
            "",
            "hreflang.not_reciprocal",
        ),
    ],
)
def test_structured_metadata_and_discovery_failures(
    tmp_path: Path,
    relative_path: str,
    old: str,
    new: str,
    expected_code: str,
) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(site / relative_path, old, new)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert expected_code in _codes(report)


def test_sitemap_requires_exact_indexable_canonical_parity(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "sitemap.xml",
        f"<url><loc>{ORIGIN}/target/</loc><lastmod>2026-07-29</lastmod></url>",
        f"<url><loc>{ORIGIN}/old/</loc><lastmod>2026-07-29</lastmod></url>",
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert {"sitemap.missing_url", "sitemap.unexpected_url"} <= _codes(report)


@pytest.mark.parametrize(
    "namespace",
    ["", "https://example.test/not-the-sitemap-protocol"],
)
def test_sitemap_requires_protocol_namespace(
    tmp_path: Path,
    namespace: str,
) -> None:
    site, config = _write_fixture(tmp_path)
    declaration = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'
    replacement = f'xmlns="{namespace}"' if namespace else ""
    _replace(site / "sitemap.xml", declaration, replacement)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "sitemap.root" in _codes(report)


def test_sitemap_rejects_entity_declarations(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    (site / "sitemap.xml").write_text(
        """<?xml version="1.0"?>
<!DOCTYPE urlset [<!ENTITY injected "https://example.test/">]>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>&injected;</loc></url>
</urlset>
""",
        encoding="utf-8",
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "sitemap.malformed" in _codes(report)


@pytest.mark.parametrize(
    ("old", "new", "expected_code"),
    [
        (
            (
                f'<link rel="alternate" hreflang="en" href="{ORIGIN}/">'
                f'<link rel="alternate" hreflang="es" href="{ORIGIN}/es/">'
            ),
            "",
            "hreflang.required_alternate",
        ),
        (
            "</head>",
            f'<link rel="alternate" hreflang="fr" href="{ORIGIN}/"></head>',
            "hreflang.unexpected_alternate",
        ),
        (
            "</head>",
            f'<link rel="alternate" hreflang="es" href="{ORIGIN}/"></head>',
            "hreflang.required_alternate",
        ),
        (
            f'hreflang="es" href="{ORIGIN}/es/"',
            'hreflang="es" href="/es/"',
            "hreflang.required_alternate",
        ),
        (
            f'hreflang="es" href="{ORIGIN}/es/"',
            'hreflang="es" href="http://example.test/es/"',
            "hreflang.required_alternate",
        ),
    ],
)
def test_configured_hreflang_cluster_is_exact(
    tmp_path: Path,
    old: str,
    new: str,
    expected_code: str,
) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(site / "index.html", old, new)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert expected_code in _codes(report)


@pytest.mark.parametrize(
    ("old", "new", "expected_code"),
    [
        (
            (
                '<script type="application/ld+json">'
                '{"@context":"https://schema.org","@type":"Dataset",'
                f'"url":"{ORIGIN}/agency/demo/",'
                '"distribution":{"@type":"DataDownload",'
                f'"contentUrl":"{ORIGIN}/data/demo.json"'
                "}}</script>"
            ),
            "",
            "jsonld.required_type_missing",
        ),
        (
            '"@context":"https://schema.org"',
            '"@context":"https://example.org"',
            "jsonld.required_context",
        ),
        (
            f'"url":"{ORIGIN}/agency/demo/"',
            f'"url":"{ORIGIN}/agency/wrong/"',
            "jsonld.required_url",
        ),
    ],
)
def test_required_agency_dataset_has_schema_identity(
    tmp_path: Path,
    old: str,
    new: str,
    expected_code: str,
) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(site / "agency/demo/index.html", old, new)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert expected_code in _codes(report)


def test_a_required_type_must_be_the_page_own_top_level_node(tmp_path: Path) -> None:
    """Mentioning an entity of the required type is not declaring one.

    The Dataset moved inside another node's ``isBasedOn``: the page now refers
    to a dataset instead of being one, which is exactly the state the
    requirement exists to catch, and the old whole-document walk accepted it.
    """
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "agency/demo/index.html",
        '{"@context":"https://schema.org","@type":"Dataset",',
        '{"@context":"https://schema.org","@type":"WebPage",'
        f'"url":"{ORIGIN}/agency/demo/","isBasedOn":{{"@type":"Dataset",',
    )
    _replace(site / "agency/demo/index.html", "}}</script>", "}}}</script>")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "jsonld.required_type_missing" in _codes(report)


def test_a_nested_node_of_a_required_type_is_not_asked_for_this_page_url(
    tmp_path: Path,
) -> None:
    """A reference to another entity keeps that entity's URL, not this page's.

    /bundle/ names the site Organization and the free single-agency scorecard
    inside its own Service node so a crawler reading only that page knows who
    the provider is. Both are Services or Organizations that live elsewhere,
    and demanding they carry /bundle/'s canonical would make naming them
    impossible.
    """
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "agency/demo/index.html",
        '"distribution":{"@type":"DataDownload",',
        '"isBasedOn":{"@type":"Dataset","url":"https://example.org/upstream/"},'
        '"distribution":{"@type":"DataDownload",',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _codes(report) == set()


@pytest.mark.parametrize(
    ("new_url", "expected_code"),
    [
        (f"{ORIGIN}/data/gone.json", "jsonld.missing_distribution"),
        (f"{ORIGIN.replace('https://', 'http://')}/data/demo.json", "jsonld.insecure_distribution"),
    ],
)
def test_a_same_site_jsonld_download_must_exist_and_be_secure(
    tmp_path: Path,
    new_url: str,
    expected_code: str,
) -> None:
    """A DataDownload is a promise about a file, and nothing else checks it.

    ``<a href>`` and ``<img src>`` are resolved against the rendered tree; a URL
    that appears only inside a JSON-LD block is invisible to those collectors,
    so a dataset could advertise a 404 on every page of a family with the whole
    SEO contract green.
    """
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "agency/demo/index.html",
        f'"contentUrl":"{ORIGIN}/data/demo.json"',
        f'"contentUrl":"{new_url}"',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert expected_code in _codes(report)


def test_a_malformed_jsonld_download_url_is_reported_not_swallowed(tmp_path: Path) -> None:
    """A URL the parser cannot split is a finding, not a silent skip.

    The resolver returns None for anything off-origin, so a URL that raises on
    parse would otherwise take the same quiet path as a legitimate external
    mirror and never be reported.
    """
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "agency/demo/index.html",
        f'"contentUrl":"{ORIGIN}/data/demo.json"',
        '"contentUrl":"https://[invalid"',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "jsonld.malformed_distribution" in _codes(report)


def test_an_offsite_jsonld_download_is_left_alone(tmp_path: Path) -> None:
    """This check resolves files; it does not reach the network.

    An upstream feed or a mirror on another host is a legitimate ``contentUrl``
    and cannot be resolved here, so it is not a finding. Paired with the test
    above so the same fixture proves the check fires on one and not the other.
    """
    site, config = _write_fixture(tmp_path)
    _replace(
        site / "agency/demo/index.html",
        f'"contentUrl":"{ORIGIN}/data/demo.json"',
        '"contentUrl":"https://data.example.org/feed.zip"',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _codes(report) == set()


def test_required_json_ld_pattern_must_match_a_page(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["required_json_ld_types"] = {"/agenciez/*/": ["Dataset"]}
    config.write_text(json.dumps(payload), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "jsonld.pattern_unmatched" in _codes(report)


def test_indexable_agency_pages_are_checked_for_duplicate_metadata(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _write_text(
        site,
        "agency/twin/index.html",
        _page(
            "/agency/twin/",
            "Repeated agency metadata",
            "Repeated agency description",
            extra_head=(
                '<script type="application/ld+json">'
                '{"@context":"https://schema.org","@type":"Dataset",'
                f'"url":"{ORIGIN}/agency/twin/"'
                "}</script>"
            ),
            body='<a href="/agencies/">Directory</a>',
        ),
    )
    _replace(
        site / "sitemap.xml",
        "</urlset>",
        (f"<url><loc>{ORIGIN}/agency/twin/</loc><lastmod>2026-07-29</lastmod></url></urlset>"),
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert {
        "metadata.duplicate_description",
        "metadata.duplicate_title",
    } <= _codes(report)


@pytest.mark.parametrize("cycle", [False, True], ids=["chain", "cycle"])
def test_alias_targets_must_be_terminal_in_config(tmp_path: Path, cycle: bool) -> None:
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["canonical_aliases"]["/app/"] = "/old/"
    if cycle:
        payload["redirect_aliases"]["/old/"] = "/app/"
    config.write_text(json.dumps(payload), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 2
    error_report = json.loads(report.read_text(encoding="utf-8"))
    assert error_report["errors"][0]["code"] == "config.invalid"


@pytest.mark.parametrize(
    ("insertion", "expected_code"),
    [
        ('<meta name="robots" content="noindex,follow">', "alias.target_noindex"),
        ('<meta http-equiv="refresh" content="0; url=/target/">', "alias.target_redirect"),
    ],
)
def test_alias_target_must_be_indexable_and_terminal_in_rendered_site(
    tmp_path: Path,
    insertion: str,
    expected_code: str,
) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(site / "agencies/index.html", "</head>", f"{insertion}</head>")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert expected_code in _codes(report)


@pytest.mark.parametrize("target", ["/app/index.html", "/agencies"])
def test_alias_target_must_use_exact_rendered_public_path(
    tmp_path: Path,
    target: str,
) -> None:
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["canonical_aliases"]["/app/"] = target
    config.write_text(json.dumps(payload), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "alias.target_noncanonical_path" in _codes(report)


@pytest.mark.parametrize("disallow", ["/", "/*", "/*$"])
def test_robots_must_not_disallow_the_whole_site(
    tmp_path: Path,
    disallow: str,
) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(site / "robots.txt", "Allow: /", f"Disallow: {disallow}")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "robots.disallow_all" in _codes(report)


def test_robots_equal_allow_rule_wins(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(site / "robots.txt", "Allow: /", "Disallow: /\nAllow: /")
    report = tmp_path / "report.json"

    assert _run(site, config, report).returncode == 0


def test_only_ids_and_legacy_anchor_names_define_fragments(tmp_path: Path) -> None:
    bad_site, bad_config = _write_fixture(tmp_path / "bad")
    _replace(
        bad_site / "target/index.html",
        "</body>",
        '<meta name="ghost"><a href="#ghost">Ghost</a></body>',
    )
    bad_report = tmp_path / "bad-report.json"

    bad_result = _run(bad_site, bad_config, bad_report)

    assert bad_result.returncode == 1
    assert "fragment.missing" in _codes(bad_report)

    good_site, good_config = _write_fixture(tmp_path / "good")
    _replace(
        good_site / "target/index.html",
        "</body>",
        '<a name="legacy"></a><a href="#legacy">Legacy</a></body>',
    )
    good_report = tmp_path / "good-report.json"

    assert _run(good_site, good_config, good_report).returncode == 0


_FINDING_TARGET_IDS = '<section id="finding-handoff"></section><h2 id="trend-h">Over time</h2>'


def test_a_finding_fragment_is_page_state_checked_by_its_scroll_target(tmp_path: Path) -> None:
    """``#finding=<code>`` is read by the page script, not matched to an id (ADR 0074).

    The script scrolls to ``at`` when the link names one and to the finding
    handoff otherwise, so that element is what the target page must carry.
    Reading the whole fragment as an id reported every finding link on the
    site (84,658 of them on 2026-11-05).
    """
    site, config = _write_fixture(tmp_path)
    _replace(site / "target/index.html", "</body>", f"{_FINDING_TARGET_IDS}</body>")
    _replace(
        site / "index.html",
        "</body>",
        (
            '<a href="/target/#finding=unused_shape">Finding</a>'
            '<a href="/target/#finding=unused_shape&amp;agency=demo-agency">Fix guide</a>'
            '<a href="/target/#finding=unused_shape&amp;at=trend-h">History</a></body>'
        ),
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    ("target_ids", "href", "missing"),
    [
        # The page the link opens has no handoff to select the finding in.
        pytest.param("", "/target/#finding=unused_shape", "#finding-handoff", id="no-handoff"),
        # The link names an element to scroll to that the page does not have.
        pytest.param(
            _FINDING_TARGET_IDS,
            "/target/#finding=unused_shape&amp;at=absent",
            "#absent",
            id="at-absent",
        ),
        # Not the finding form: an ordinary anchor, and no element has this id.
        pytest.param(_FINDING_TARGET_IDS, "/target/#finding=", "#finding=", id="no-code"),
        pytest.param(
            _FINDING_TARGET_IDS,
            "/target/#view=unused_shape",
            "#view=unused_shape",
            id="other-key",
        ),
    ],
)
def test_a_finding_fragment_without_its_scroll_target_is_still_reported(
    tmp_path: Path, target_ids: str, href: str, missing: str
) -> None:
    site, config = _write_fixture(tmp_path)
    _replace(site / "target/index.html", "</body>", f"{target_ids}</body>")
    _replace(site / "index.html", "</body>", f'<a href="{href}">Finding</a></body>')
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    findings = json.loads(report.read_text(encoding="utf-8"))["findings"]
    messages = [item["message"] for item in findings if item["code"] == "fragment.missing"]
    assert len(messages) == 1, findings
    assert missing in messages[0]


def test_strict_config_error_writes_schema_v1_report(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["unknown"] = True
    config.write_text(json.dumps(payload), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 2
    error_report = json.loads(report.read_text(encoding="utf-8"))
    assert error_report["schema_version"] == 1
    assert error_report["status"] == "error"
    assert error_report["errors"][0]["code"] == "config.invalid"


def test_the_repository_config_is_one_the_checker_accepts(tmp_path: Path) -> None:
    """The committed site-seo.json must load. A config error exits 2 and stops
    the deploy before any page is checked, and no PR check renders with it."""
    site = tmp_path / "site"
    site.mkdir()
    report = tmp_path / "report.json"

    result = _run(site, ROOT / "site-seo.json", report)

    payload = json.loads(report.read_text(encoding="utf-8"))
    assert result.returncode != 2, result.stderr + result.stdout
    assert payload["status"] != "error"


def test_a_site_may_have_no_canonical_alias(tmp_path: Path) -> None:
    """ADR 0080: /app/ was the only alias. An empty map is valid, and a page
    that still points its canonical elsewhere is then a mismatch."""
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["canonical_aliases"] = {}
    config.write_text(json.dumps(payload), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "metadata.canonical_mismatch" in _codes(report)


def test_a_self_canonical_app_shell_passes_with_its_noscript_heading(tmp_path: Path) -> None:
    """ADR 0080: /app/ names itself, is listed in the sitemap, and carries its
    one h1 in <noscript>, since the app writes its own heading at runtime."""
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["canonical_aliases"] = {}
    config.write_text(json.dumps(payload), encoding="utf-8")
    _write_text(
        site,
        "app/index.html",
        _page(
            "/app/",
            "Interactive agency search",
            "Interactive search description",
            h1=None,
            body=(
                "<main><noscript><h1>Search the agency scorecards</h1></noscript>"
                '<a href="/app/#/agency/demo">Open demo</a></main>'
            ),
        ),
    )
    _replace(
        site / "sitemap.xml",
        f"<url><loc>{ORIGIN}/target/</loc>",
        f"<url><loc>{ORIGIN}/app/</loc></url><url><loc>{ORIGIN}/target/</loc>",
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 0, report.read_text(encoding="utf-8")
    # Negative control: without the heading the same page is reported.
    _replace(site / "app/index.html", "<h1>Search the agency scorecards</h1>", "")
    assert _run(site, config, report).returncode == 1
    assert any(code.endswith(".h1_missing") for code in _codes(report))


@pytest.mark.parametrize(
    ("key", "value"),
    [("redirect_aliases", {}), ("canonical_aliases", []), ("canonical_aliases", None)],
)
def test_alias_maps_are_still_validated(tmp_path: Path, key: str, value: Any) -> None:
    """Negative control: only an empty canonical alias object is allowed."""
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload[key] = value
    config.write_text(json.dumps(payload), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 2


def test_hreflang_config_rejects_casefolded_duplicate_languages(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["hreflang_groups"] = [{"en": "/", "EN": "/es/"}]
    config.write_text(json.dumps(payload), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 2
    assert json.loads(report.read_text(encoding="utf-8"))["errors"][0]["code"] == "config.invalid"


@pytest.mark.parametrize(
    "origin",
    [
        "https://[",
        "https://example.test:notaport",
        "https://:443",
        "https://bad host.example",
    ],
)
def test_malformed_site_origin_is_a_reported_config_error(
    tmp_path: Path,
    origin: str,
) -> None:
    site, config = _write_fixture(tmp_path)
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["site_origin"] = origin
    config.write_text(json.dumps(payload), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 2
    assert "Traceback" not in result.stderr
    error_report = json.loads(report.read_text(encoding="utf-8"))
    assert error_report["errors"][0]["code"] == "config.invalid"


def test_invalid_root_writes_error_report_and_report_write_error_exits_two(
    tmp_path: Path,
) -> None:
    site, config = _write_fixture(tmp_path)
    missing_root_report = tmp_path / "missing-root.json"

    invalid_root = _run(tmp_path / "missing", config, missing_root_report)

    assert invalid_root.returncode == 2
    assert json.loads(missing_root_report.read_text(encoding="utf-8"))["status"] == "error"

    report_directory = tmp_path / "report-directory"
    report_directory.mkdir()
    report_error = _run(site, config, report_directory)
    assert report_error.returncode == 2
    assert "Could not write SEO report" in report_error.stderr


def test_repository_config_keeps_aliases_and_exemptions_narrow() -> None:
    config = json.loads((ROOT / "site-seo.json").read_text(encoding="utf-8"))

    assert "duplicate_metadata_exempt_prefixes" not in config
    assert config["fragment_exempt_prefixes"] == ["/app/"]
    assert config["retained_redirects_path"] == "_meta/retained-agency-redirects.json"
    # ADR 0080: /app/ names itself as canonical, so no page is an alias now.
    assert config["canonical_aliases"] == {}
    # ADR 0080: an indexable clearance log may be left out of the sitemap
    # until it earns an impression. No other page family may be.
    assert config["sitemap_optional_path_patterns"] == ["/agency/*/fixes/"]
    assert config["hreflang_groups"] == [{"en": "/", "es": "/es/"}]
    # Every page family whose structured data is load-bearing, and no other.
    # Widened deliberately: a rollup publishes a Dataset and the page it lists
    # from, /bundle/ a Service and also a Product -- Google's Product
    # structured data, which a pure Service node is not eligible for -- and
    # each of those could stop being published with no code change and no
    # other test noticing. The full reasoning, and the check that each entry
    # is still required, is in tests/test_program_discoverability.py.
    # /data/history/ (ADR 0063) sells one thing the same way /bundle/ does. Its
    # Product node is the offers block `make sync-bundle-offers` writes from
    # its plan file, emitted only while the plan says payments are available.
    # The plan is on, so the page carries a Service and a Product and the
    # deploy gate requires both, as it does for /bundle/.
    # tests/test_history_plan_contract.py derives this entry from the plan
    # file, so turning the plan off again means dropping "Product" here too.
    assert config["required_json_ld_types"] == {
        "/agency/*/": ["Dataset"],
        "/data/history/": ["Service", "Product"],
        "/program/": ["CollectionPage"],
        "/program/*/": ["CollectionPage", "Dataset"],
    }
    # /api/ is not a retired URL but a guessed one: the read API lives under
    # /api/v1/ and the open-data page's "Get the data" section is the only
    # page listing its endpoints, so the directory answers with the same
    # meta-refresh stub the retired URLs use. tests/test_program_discoverability.py
    # holds the stub, its target's fragment, and its absence from the sitemap.
    assert config["redirect_aliases"] == {
        "/access/": "/adoption/#access",
        "/api/": "/data/#get-h",
        "/changes/": "/pulse/#changes",
        "/concept/": "/how-to-read/",
        "/leaderboard/": "/pulse/#changes",
        "/trends/": "/pulse/#trend",
    }


@pytest.mark.parametrize(
    ("old", "new", "code"),
    [
        ("<title>Home title</title>", f"<title>{'T' * 61}</title>", "metadata.title_too_long"),
        ("<title>Home title</title>", "<title>Home</title>", "metadata.title_too_short"),
        (
            '<meta name="description" content="Home description">',
            f'<meta name="description" content="{"D" * 156}">',
            "metadata.description_too_long",
        ),
        (
            '<meta name="description" content="Home description">',
            '<meta name="description" content="Too short">',
            "metadata.description_too_short",
        ),
    ],
)
def test_metadata_length_bounds_fail_the_gate(
    tmp_path: Path, old: str, new: str, code: str
) -> None:
    """Each bound has to be able to fail, in both directions, on its own."""
    site, config = _write_fixture(tmp_path)
    report = tmp_path / "report.json"
    assert _run(site, config, report).returncode == 0

    _replace(site / "index.html", old, new)

    result = _run(site, config, report)
    assert result.returncode == 1
    assert code in _codes(report)


def test_length_bounds_skip_pages_no_search_result_can_show(tmp_path: Path) -> None:
    """A noindex page and a canonical alias are excluded, like everywhere else."""
    site, config = _write_fixture(tmp_path)
    report = tmp_path / "report.json"

    for relative in ("agency/demo/board/index.html", "app/index.html"):
        _replace(
            site / relative,
            '"Repeated agency description"' if "board" in relative else "Interactive agency search",
            f'"{"D" * 200}"' if "board" in relative else "A" * 80,
        )

    result = _run(site, config, report)
    assert result.returncode == 0, result.stdout


def test_heading_outline_must_not_skip_a_level(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    report = tmp_path / "report.json"
    assert _run(site, config, report).returncode == 0

    _replace(
        site / "target/index.html",
        "<section id=",
        "<h2>Section</h2><h4>Deep</h4><section id=",
    )

    result = _run(site, config, report)
    assert result.returncode == 1
    assert "html.heading_level_skipped" in _codes(report)
    message = next(
        item["message"]
        for item in json.loads(report.read_text(encoding="utf-8"))["findings"]
        if item["code"] == "html.heading_level_skipped"
    )
    assert "h4 follows h2" in message


def test_first_heading_must_be_h1_unless_the_page_is_a_canonical_alias(
    tmp_path: Path,
) -> None:
    site, config = _write_fixture(tmp_path)
    report = tmp_path / "report.json"

    # The app shell writes its h1 at runtime, so its outline may open at h2.
    _replace(site / "app/index.html", "<body>", "<body><h2>Results</h2>")
    assert _run(site, config, report).returncode == 0

    # Any other page opening at h2 is a skipped level.
    _replace(site / "target/index.html", "<h1>Page heading</h1>", "<h2>Page heading</h2>")
    result = _run(site, config, report)
    assert result.returncode == 1
    assert "html.heading_level_skipped" in _codes(report)


def test_heading_inside_a_hidden_subtree_stays_out_of_the_outline(tmp_path: Path) -> None:
    """axe's heading-order rule ignores hidden content, and so does this one.

    A panel the page reveals later is not part of the outline a reader is
    handed, so counting it here would contradict the axe gate that already
    runs over the same markup.
    """
    site, config = _write_fixture(tmp_path)
    report = tmp_path / "report.json"

    _replace(
        site / "target/index.html",
        "<h1>Page heading</h1>",
        "<aside hidden><h2>Selected</h2></aside><h1>Page heading</h1>",
    )
    assert _run(site, config, report).returncode == 0

    # The same markup without the hidden attribute is a real skipped level.
    _replace(site / "target/index.html", "<aside hidden>", "<aside>")
    result = _run(site, config, report)
    assert result.returncode == 1
    assert "html.heading_level_skipped" in _codes(report)


@pytest.mark.parametrize(
    "bounds",
    [60, [60], [15, 60, 70], ["15", "60"], [0, 60], [61, 60], [True, 60]],
)
def test_length_bounds_configuration_is_strict(tmp_path: Path, bounds: Any) -> None:
    site, config = _write_fixture(tmp_path)
    report = tmp_path / "report.json"
    payload = json.loads(config.read_text(encoding="utf-8"))
    payload["title_length"] = bounds
    config.write_text(json.dumps(payload), encoding="utf-8")

    result = _run(site, config, report)

    assert result.returncode == 2
    assert "Traceback" not in result.stderr
    assert json.loads(report.read_text(encoding="utf-8"))["errors"][0]["code"] == "config.invalid"


def test_repository_config_publishes_the_length_bounds_the_renderer_targets() -> None:
    """The gate's bound and the renderer's title budget are the same number."""
    from scorecard_pipeline.site_shell import SEO_TITLE_MAX_LENGTH

    config = json.loads((ROOT / "site-seo.json").read_text(encoding="utf-8"))

    assert config["title_length"] == [15, 60]
    assert config["description_length"] == [50, 155]
    assert config["title_length"][1] == SEO_TITLE_MAX_LENGTH


def _write_clearance_logs(site: Path, config: Path) -> None:
    """Two clearance logs under a conditional noindex path: one full (indexable,
    in the sitemap) and one thin (noindex,follow, out of the sitemap)."""
    _write_text(
        site,
        "agency/demo/fixes/index.html",
        _page(
            "/agency/demo/fixes/",
            "Demo clearance log",
            "Demo clearance log description",
            body='<a href="/agency/demo/">Scorecard</a>',
        ),
    )
    _write_text(
        site,
        "agency/other/fixes/index.html",
        _page(
            "/agency/other/fixes/",
            "Other clearance log",
            "Other clearance log description",
            noindex=True,
            body='<a href="/agency/demo/">Scorecard</a>',
        ),
    )
    _replace(
        site / "sitemap.xml",
        f"<url><loc>{ORIGIN}/target/</loc>",
        f"<url><loc>{ORIGIN}/agency/demo/fixes/</loc><lastmod>2026-07-29</lastmod></url>"
        f"<url><loc>{ORIGIN}/target/</loc>",
    )
    raw = json.loads(config.read_text(encoding="utf-8"))
    raw["conditional_noindex_path_patterns"] = ["/agency/*/fixes/"]
    config.write_text(json.dumps(raw), encoding="utf-8")


def test_conditional_noindex_pages_follow_their_own_robots_meta(tmp_path: Path) -> None:
    """A thin clearance log is noindex and out of the sitemap; a full one is
    indexable and in it. Neither is an unconfigured robots meta."""
    site, config = _write_fixture(tmp_path)
    _write_clearance_logs(site, config)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 0, report.read_text(encoding="utf-8")
    assert _codes(report) == set()
    assert json.loads(report.read_text(encoding="utf-8"))["summary"]["noindex_pages"] == 3


def test_conditional_noindex_pages_must_still_agree_with_the_sitemap(tmp_path: Path) -> None:
    """The conditional pattern is not a free pass: the sitemap has to match
    what each page says, and the robots meta has to be exactly noindex,follow."""
    site, config = _write_fixture(tmp_path)
    _write_clearance_logs(site, config)
    # Swap the two logs in the sitemap: the thin one listed, the full one missing.
    _replace(
        site / "sitemap.xml",
        f"<loc>{ORIGIN}/agency/demo/fixes/</loc>",
        f"<loc>{ORIGIN}/agency/other/fixes/</loc>",
    )
    _replace(
        site / "agency/other/fixes/index.html",
        '<meta name="robots" content="noindex,follow">',
        '<meta name="robots" content="noindex">',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert {
        "noindex.directives",
        "sitemap.missing_url",
        "sitemap.unexpected_url",
    } <= _codes(report)
    assert "noindex.unexpected" not in _codes(report)


def test_robots_meta_outside_any_pattern_is_still_unexpected(tmp_path: Path) -> None:
    """The conditional pattern covers only its own paths."""
    site, config = _write_fixture(tmp_path)
    _write_clearance_logs(site, config)
    _replace(
        site / "target/index.html",
        "</head>",
        '<meta name="robots" content="noindex,follow"></head>',
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "noindex.unexpected" in _codes(report)


def _make_clearance_logs_sitemap_optional(config: Path) -> None:
    raw = json.loads(config.read_text(encoding="utf-8"))
    raw["sitemap_optional_path_patterns"] = ["/agency/*/fixes/"]
    config.write_text(json.dumps(raw), encoding="utf-8")


def _drop_full_log_from_sitemap(site: Path) -> None:
    _replace(
        site / "sitemap.xml",
        f"<url><loc>{ORIGIN}/agency/demo/fixes/</loc><lastmod>2026-07-29</lastmod></url>",
        "",
    )


def test_a_sitemap_optional_page_may_be_left_out_of_the_sitemap(tmp_path: Path) -> None:
    """ADR 0080: an indexable clearance log without an impression is not listed."""
    site, config = _write_fixture(tmp_path)
    _write_clearance_logs(site, config)
    _make_clearance_logs_sitemap_optional(config)
    _drop_full_log_from_sitemap(site)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 0, report.read_text(encoding="utf-8")
    assert _codes(report) == set()


def test_negative_control_without_the_rule_a_missing_log_fails(tmp_path: Path) -> None:
    """The same site without the optional rule is the 2026-10-06 freeze."""
    site, config = _write_fixture(tmp_path)
    _write_clearance_logs(site, config)
    _drop_full_log_from_sitemap(site)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "sitemap.missing_url" in _codes(report)


def test_a_sitemap_optional_page_still_listed_is_accepted(tmp_path: Path) -> None:
    """Listing an optional page is fine; leaving it out is fine too."""
    site, config = _write_fixture(tmp_path)
    _write_clearance_logs(site, config)
    _make_clearance_logs_sitemap_optional(config)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 0, report.read_text(encoding="utf-8")


def test_sitemap_optional_never_lets_a_noindex_page_into_the_sitemap(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    _write_clearance_logs(site, config)
    _make_clearance_logs_sitemap_optional(config)
    _replace(
        site / "sitemap.xml",
        f"<loc>{ORIGIN}/agency/demo/fixes/</loc>",
        f"<loc>{ORIGIN}/agency/other/fixes/</loc>",
    )
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "sitemap.unexpected_url" in _codes(report)
    assert "sitemap.missing_url" not in _codes(report)


def test_sitemap_optional_patterns_are_validated(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    raw = json.loads(config.read_text(encoding="utf-8"))
    raw["sitemap_optional_path_patterns"] = ["agency/*/fixes/"]
    config.write_text(json.dumps(raw), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode != 0


def test_conditional_noindex_pattern_cannot_also_be_a_noindex_pattern(tmp_path: Path) -> None:
    site, config = _write_fixture(tmp_path)
    raw = json.loads(config.read_text(encoding="utf-8"))
    raw["conditional_noindex_path_patterns"] = ["/agency/*/board/"]
    config.write_text(json.dumps(raw), encoding="utf-8")
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode != 0
    assert "conditional_noindex_path_patterns" in (result.stderr + result.stdout)


def _write_moved_brief(site: Path, *, robots: str = "") -> None:
    """A retired id's scorecard and call-prep brief, both redirected to the
    successor's scorecard."""
    _write_redirect_page(site, "agency/demo-retired/index.html", "/agency/demo/")
    _write_text(
        site,
        "agency/demo-retired/brief/index.html",
        f"""<!doctype html>
<html lang="en"><head>
<title>Demo call-prep brief moved</title>
{robots}
<meta http-equiv="refresh" content="0; url=/agency/demo/">
<link rel="canonical" href="{ORIGIN}/agency/demo/">
</head><body><h1>Moved</h1><a href="/agency/demo/">Continue</a></body></html>
""",
    )
    _set_retained_redirects(
        site,
        {
            "/agency/demo-retired/": "/agency/demo/",
            "/agency/demo-retired/brief/": "/agency/demo/",
        },
    )


def test_moved_scorecard_companion_page_redirect_passes_under_a_noindex_path(
    tmp_path: Path,
) -> None:
    # The brief path is configured noindex, but a redirect stub there carries
    # no robots meta: it is a redirect, not a page out of the index.
    site, config = _write_fixture(tmp_path)
    _write_moved_brief(site)
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(report.read_text(encoding="utf-8"))
    assert payload["summary"]["findings"] == 0
    # The fixture's own configured redirect, plus the two moved pages.
    assert payload["summary"]["redirect_aliases"] == 3
    # Counted once, as a redirect, not again as a noindex page.
    assert payload["summary"]["noindex_pages"] == 2


def test_moved_companion_page_redirect_with_robots_meta_fails(tmp_path: Path) -> None:
    # Negative control: the same stub with a robots meta is still reported.
    site, config = _write_fixture(tmp_path)
    _write_moved_brief(site, robots='<meta name="robots" content="noindex,follow">')
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "redirect.unexpected_noindex" in _codes(report)


def test_moved_companion_page_redirect_must_be_in_the_manifest(tmp_path: Path) -> None:
    # A brief stub the manifest does not authorize is a noindex page that lost
    # its robots meta, and is reported as one.
    site, config = _write_fixture(tmp_path)
    _write_moved_brief(site)
    _set_retained_redirects(site, {"/agency/demo-retired/": "/agency/demo/"})
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "noindex.missing" in _codes(report)


@pytest.mark.parametrize(
    "source",
    ["/agency/demo-retired/feed/", "/agency/demo-retired/brief/extra/", "/agency/demo-retired"],
)
def test_retained_redirect_manifest_accepts_only_scorecards_and_companion_pages(
    tmp_path: Path, source: str
) -> None:
    site, config = _write_fixture(tmp_path)
    _set_retained_redirects(site, {source: "/agency/demo/"})
    report = tmp_path / "report.json"

    result = _run(site, config, report)

    assert result.returncode == 1
    assert "redirect.manifest_invalid" in _codes(report)
