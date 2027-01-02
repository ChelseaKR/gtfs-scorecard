"""Catalog sync, discovery, supersession, state backfill, and vendor radar CLI commands.

Extracted from cli.py while preserving monkeypatch compatibility on cli.AGENCIES.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import functools
import hashlib
import importlib.metadata
import json
import logging
import urllib.parse
from collections import Counter
from pathlib import Path
from typing import TYPE_CHECKING, Any

import jsonschema

from .catalog_api import CatalogPausedError
from .config import Agency, current_agency_ids, repo_root

if TYPE_CHECKING:
    from .mobilitydb import CatalogFeed, FeedMatch

log = logging.getLogger(__name__)


def _agencies() -> dict[str, Agency]:
    from . import cli

    return cli.AGENCIES


def utc_today() -> dt.date:
    from . import cli

    return cli.utc_today()


_SYNC_SOURCE_METADATA_SCHEMA_VERSION = "1.2"
_SYNC_SOURCE_METADATA_SCHEMA_URL = (
    "https://gtfsscorecard.org/schemas/sync-source-metadata-1.2.schema.json"
)
_SYNC_SOURCE_METADATA_SCHEMA_FILENAME = "sync-source-metadata-1.2.schema.json"
_SYNC_SOURCE_METADATA_SCHEMA_SHA256 = (
    "efe5468c02220fabb99c544b9b47c278f7c242b65ef7ec50dc7739c95e551a96"
)
_SYNC_CANDIDATE_LEDGER_SCHEMA_VERSION = "1.0"
_SYNC_PROPOSAL_CONTRACT_VERSION = "1.1"
_CATALOG_PERMISSION_LIMITATION = (
    "Catalog metadata is evidence for review; it does not grant permission to reuse "
    "or republish a feed."
)
_SYNC_SOURCE_METADATA_FORMAT_CHECKER = jsonschema.FormatChecker()


@_SYNC_SOURCE_METADATA_FORMAT_CHECKER.checks("date-time")
def _is_offset_datetime(value: object) -> bool:
    """RFC 3339-shaped timestamp check without an optional validator dependency."""
    if not isinstance(value, str):
        return True
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return "T" in value and parsed.tzinfo is not None


def _csv_header(raw_bytes: bytes) -> tuple[list[str], bytes]:
    """Ordered CSV columns and the exact header record bytes, without its line ending."""
    lines = raw_bytes.splitlines(keepends=True)
    if not lines:
        return [], b""
    reader = csv.reader(line.decode("utf-8", errors="replace") for line in lines)
    try:
        columns = next(reader)
    except (csv.Error, StopIteration):
        return [], b""
    header = b"".join(lines[: reader.line_num]).rstrip(b"\r\n")
    return columns, header


def _sync_tool_identity() -> dict[str, object]:
    """Bind a proposal run to its executable code, data, and public contract."""
    package_root = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    source_files = sorted(package_root.rglob("*.py"))
    for path in source_files:
        relative = path.relative_to(package_root).as_posix().encode()
        digest.update(relative)
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    try:
        version = importlib.metadata.version("gtfs-scorecard")
    except importlib.metadata.PackageNotFoundError:
        version = "unknown"
    jurisdiction_registry = package_root / "data" / "iso3166.json"
    source_metadata_schema = _sync_source_metadata_schema_bytes()
    return {
        # The 1.2 receipt schema fixes this value as a constant, and that schema
        # is frozen under an immutable public id (tests/test_schemas.py). It is
        # the tool's name under the 1.2 contract, not the PyPI distribution,
        # which has been `gtfs-scorecard` since 1.5.1. A later schema version is
        # where this label would change.
        "package": "scorecard-pipeline",
        "version": version,
        "proposal_contract_version": _SYNC_PROPOSAL_CONTRACT_VERSION,
        "python_source_tree_sha256": digest.hexdigest(),
        "python_source_file_count": len(source_files),
        "jurisdiction_registry_sha256": hashlib.sha256(
            jurisdiction_registry.read_bytes()
        ).hexdigest(),
        "source_metadata_schema_sha256": hashlib.sha256(source_metadata_schema).hexdigest(),
    }


def _sync_registry_identity() -> dict[str, object]:
    """Fingerprint current registry assignments, not only independent value sets."""
    from .identity import normalized_feed_url, normalized_mdb_id

    records = [
        {
            "registry_id": registry_id,
            "agency_id": agency.id,
            "normalized_mdb_id": normalized_mdb_id(agency.mdb_id) if agency.mdb_id else "",
            "normalized_feed_url": normalized_feed_url(agency.static_gtfs_url),
        }
        for registry_id, agency in sorted(_agencies().items())
    ]
    identity = {"records": records}
    canonical = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    return {
        "sha256": hashlib.sha256(canonical).hexdigest(),
        "agency_id_count": len(records),
        "normalized_mdb_id_count": len(
            {record["normalized_mdb_id"] for record in records if record["normalized_mdb_id"]}
        ),
        "normalized_feed_url_count": len(
            {record["normalized_feed_url"] for record in records if record["normalized_feed_url"]}
        ),
        "normalization": "sync-proposal-identity-v2",
    }


def _sync_source_metadata_schema_path() -> Path:
    """Find the versioned receipt schema in a checkout or installed wheel."""
    for root in (repo_root(), Path(__file__).resolve().parents[3]):
        path = root / "web" / "schemas" / _SYNC_SOURCE_METADATA_SCHEMA_FILENAME
        if path.exists():
            return path
    packaged = Path(__file__).resolve().parent / "data" / "schemas"
    packaged /= _SYNC_SOURCE_METADATA_SCHEMA_FILENAME
    if packaged.exists():
        return packaged
    raise FileNotFoundError(_SYNC_SOURCE_METADATA_SCHEMA_FILENAME)


@functools.lru_cache(maxsize=1)
def _sync_source_metadata_schema_bytes() -> bytes:
    """Read one immutable schema snapshot for both hashing and validation."""
    schema_bytes = _sync_source_metadata_schema_path().read_bytes()
    actual_sha256 = hashlib.sha256(schema_bytes).hexdigest()
    if actual_sha256 != _SYNC_SOURCE_METADATA_SCHEMA_SHA256:
        raise ValueError("sync source metadata schema does not match its immutable 1.2 contract")
    return schema_bytes


@functools.lru_cache(maxsize=1)
def _sync_source_metadata_validator() -> jsonschema.Draft202012Validator:
    """Load and check the exact public schema used for fail-closed emission."""
    schema = json.loads(_sync_source_metadata_schema_bytes())
    jsonschema.Draft202012Validator.check_schema(schema)
    return jsonschema.Draft202012Validator(
        schema,
        format_checker=_SYNC_SOURCE_METADATA_FORMAT_CHECKER,
    )


def _validate_sync_source_metadata(metadata: dict[str, object]) -> None:
    """Refuse to emit a source receipt outside its published contract."""
    _sync_source_metadata_validator().validate(metadata)


def _sync_registry_matches() -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """Public registry ids grouped by each catalog and endpoint identity."""
    mdb_matches: dict[str, set[str]] = {}
    url_matches: dict[str, set[str]] = {}
    for agency in _agencies().values():
        if agency.mdb_id:
            mdb_matches.setdefault(agency.mdb_id, set()).add(agency.id)
        url_matches.setdefault(agency.static_gtfs_url, set()).add(agency.id)
    return mdb_matches, url_matches


def _validate_sync_output_paths(
    *,
    out: str | None,
    metadata_out: str | None,
    local_catalog: str | None,
    parser: argparse.ArgumentParser,
) -> None:
    """Keep proposal outputs separate from inputs and the curated registry."""
    outputs = [("--out", out), ("--source-metadata-out", metadata_out)]
    resolved_outputs = [
        (label, Path(value).expanduser().resolve()) for label, value in outputs if value is not None
    ]
    if len(resolved_outputs) == 2 and resolved_outputs[0][1] == resolved_outputs[1][1]:
        parser.error("--source-metadata-out and --out must be different paths")

    catalog_path = Path(local_catalog).expanduser().resolve() if local_catalog else None
    root = repo_root().resolve()
    legacy_registry = root / "agencies.yaml"
    registry_dir = root / "registry"
    for label, path in resolved_outputs:
        if catalog_path is not None and path == catalog_path:
            parser.error(f"{label} must not overwrite the local --catalog input")
        if path == legacy_registry or path.is_relative_to(registry_dir):
            parser.error(
                f"{label} must not target the agency registry; sync only writes "
                "reviewable proposal files"
            )


def _sync_source_reference(source: str) -> dict[str, object]:
    """Record a useful source label without persisting URL credentials or home paths."""
    if not source.startswith(("http://", "https://")):
        return {
            "url_or_path": f"<local>/{Path(source).name}",
            "location_redacted": True,
        }

    parsed = urllib.parse.urlsplit(source)
    hostname = parsed.hostname or ""
    if ":" in hostname:
        hostname = f"[{hostname}]"
    try:
        port = parsed.port
    except ValueError:
        port = None
    netloc = f"{hostname}:{port}" if port is not None else hostname
    query_pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    redacted_pairs = [(key, "REDACTED") for key, _value in query_pairs]
    display = urllib.parse.urlunsplit(
        (
            parsed.scheme,
            netloc,
            parsed.path,
            urllib.parse.urlencode(redacted_pairs),
            "",
        )
    )
    return {
        "url_or_path": display,
        "location_redacted": display != source,
    }


def _sync_source_metadata(
    *,
    raw_bytes: bytes,
    csv_text: str,
    source: str,
    fetched_at: str,
    command_source: str,
    country: str | None,
    subdivision: str | None,
    providers: list[str] | None,
    proposal_count: int,
    proposal_output: str,
    mobilitydb_proposal_output: str,
    candidate_records: list[dict[str, object]],
    catalog_schema: str,
) -> dict[str, object]:
    """Reproducible envelope for one Mobility Database proposal run."""
    from .mobilitydb import catalog_source_counts

    columns, header = _csv_header(raw_bytes)
    limitations = [_CATALOG_PERMISSION_LIMITATION]
    excluded_sources: list[str] = []
    if command_source == "all":
        excluded_sources.append("Transitland Atlas")
        limitations.append(
            "This sidecar covers only the Mobility Database CSV. Transitland Atlas "
            "source rows and per-source counts from --source all are excluded. The "
            "proposal output hash still binds the combined rendered output."
        )
    proposal_bytes = proposal_output.encode()
    mobilitydb_proposal_bytes = mobilitydb_proposal_output.encode()
    source_reference = _sync_source_reference(source)

    def record_values(record: dict[str, object], key: str) -> list[object]:
        values = record.get(key)
        return values if isinstance(values, list) else []

    decision_counts = Counter(str(record["decision"]) for record in candidate_records)
    reason_counts = Counter(
        str(reason)
        for record in candidate_records
        for reason in record_values(record, "reason_codes")
    )
    review_flag_counts = Counter(
        str(flag) for record in candidate_records for flag in record_values(record, "review_flags")
    )
    source_counts = catalog_source_counts(csv_text)
    proposed_records = decision_counts["proposed_for_review"]
    if len(candidate_records) != source_counts["schedule_records"]:
        raise ValueError("candidate ledger does not account for every Schedule source record")
    if (
        sum(record.get("proposal_eligible") is True for record in candidate_records)
        != source_counts["proposal_eligible_schedule_records"]
    ):
        raise ValueError("candidate ledger eligibility count does not match the source envelope")
    if proposed_records != proposal_count:
        raise ValueError("candidate ledger proposal count does not match rendered proposals")
    candidate_ledger = {
        "schema_version": _SYNC_CANDIDATE_LEDGER_SCHEMA_VERSION,
        "scope": "mobilitydatabase_schedule_source_records",
        "decision_layer": "mechanical_proposal_only",
        "cross_source_deduplication": (
            "not_represented" if command_source == "all" else "not_applicable"
        ),
        "counts": {
            "source_schedule_records": source_counts["schedule_records"],
            "proposal_eligible_source_records": source_counts["proposal_eligible_schedule_records"],
            "filter_matched_source_records": sum(
                record.get("filter_match") is True for record in candidate_records
            ),
            "eligible_filter_matched_source_records": sum(
                record.get("proposal_eligible") is True and record.get("filter_match") is True
                for record in candidate_records
            ),
            "disposition_records": len(candidate_records),
            "by_decision": dict(sorted(decision_counts.items())),
            "by_reason": dict(sorted(reason_counts.items())),
            "by_review_flag": dict(sorted(review_flag_counts.items())),
        },
        "mobilitydatabase_proposal_output": {
            "sha256": hashlib.sha256(mobilitydb_proposal_bytes).hexdigest(),
            "bytes": len(mobilitydb_proposal_bytes),
            "format": "registry-yaml-fragment; charset=utf-8; line-endings=lf",
        },
        "records": candidate_records,
        "limitations": [
            "A proposed record is ready for human review, not admitted, licensed, "
            "approved, or safe to republish.",
            "The ledger records mechanical intake decisions only. Identity, rights, "
            "attribution, and coverage decisions remain human review gates.",
            "Raw feed URLs, authentication details, contacts, and per-endpoint hashes "
            "are omitted. The exact source snapshot hash is the evidence anchor.",
        ],
    }
    return {
        "schema_version": _SYNC_SOURCE_METADATA_SCHEMA_VERSION,
        "schema_url": _SYNC_SOURCE_METADATA_SCHEMA_URL,
        "source": {
            "name": "Mobility Database",
            "command_source": command_source,
            "excluded_sources": excluded_sources,
            "catalog_schema": catalog_schema,
            **source_reference,
        },
        "fetched_at": fetched_at,
        "raw_bytes_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "columns": columns,
        "header_sha256": hashlib.sha256(header).hexdigest(),
        "record_counts": source_counts,
        "filters": {
            "country": country,
            "subdivision": subdivision,
            "providers": providers or [],
        },
        "proposal_count": proposal_count,
        "proposal_count_scope": "mobilitydatabase_only",
        "proposal_output": {
            "sha256": hashlib.sha256(proposal_bytes).hexdigest(),
            "bytes": len(proposal_bytes),
            "format": "registry-yaml-fragment; charset=utf-8; line-endings=lf",
            "scope": "all_sources" if command_source == "all" else "mobilitydatabase_only",
        },
        "registry_identity": _sync_registry_identity(),
        "tool": _sync_tool_identity(),
        "candidate_ledger": candidate_ledger,
        "limitations": limitations,
    }


def _validated_sync_catalog(
    raw_bytes: bytes,
    *,
    source: str,
    default_source: str,
    parser: argparse.ArgumentParser,
) -> tuple[str, str]:
    """Decode a proposal catalog and fail closed on schema drift."""
    from .mobilitydb import proposal_catalog_schema

    csv_text = raw_bytes.decode("utf-8", errors="replace")
    try:
        catalog_schema = proposal_catalog_schema(csv_text)
    except ValueError as exc:
        parser.error(f"cannot use proposal catalog: {exc}")
    if source == default_source:
        # ADR 0070: the default is the storage.googleapis.com export. It must
        # prove the eligibility columns are present, so a truncated or wrong
        # response cannot become an empty, apparently successful intake run.
        header = {c.strip() for c in next(iter(csv.reader([csv_text.partition("\n")[0]])), [])}
        missing = sorted(_DEFAULT_PROPOSAL_COLUMNS - header)
        if catalog_schema != "mobilitydatabase-legacy" or missing:
            parser.error(
                "the default Mobility Database proposal URL must return the full export "
                "schema" + (f" (missing: {', '.join(missing)})" if missing else "")
            )
    return csv_text, catalog_schema


_DEFAULT_PROPOSAL_COLUMNS = frozenset(
    {
        "mdb_source_id",
        "data_type",
        "status",
        "is_official",
        "urls.direct_download",
        "urls.authentication_type",
    }
)


def _sync_proposal_outputs(
    *,
    feeds: list[Any],
    mobilitydb_records: list[Any],
    proposal_args: dict[str, Any],
    command_source: str,
    include_metadata: bool,
) -> tuple[list[Any], str, list[Any], str, int]:
    """Run the disposition engine once when it can serve both MDB outputs."""
    from .mobilitydb import propose_agencies, propose_agencies_with_dispositions, render_yaml

    if not include_metadata:
        proposals = propose_agencies(feeds, **proposal_args)
        return proposals, render_yaml(proposals), [], "", 0

    mobilitydb_proposals, dispositions = propose_agencies_with_dispositions(
        mobilitydb_records,
        **proposal_args,
    )
    proposals = (
        mobilitydb_proposals
        if command_source == "mobilitydb"
        else propose_agencies(feeds, **proposal_args)
    )
    return (
        proposals,
        render_yaml(proposals),
        dispositions,
        render_yaml(mobilitydb_proposals),
        len(mobilitydb_proposals),
    )


def _cmd_sync(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .mobilitydb import (
        DEFAULT_PROPOSAL_CATALOG_URL,
        fetch_catalog_bytes,
        parse_catalog,
        parse_catalog_records,
    )

    which = getattr(args, "source", "mobilitydb")
    metadata_out = getattr(args, "source_metadata_out", None)
    if metadata_out and which == "transitland":
        parser.error(
            "--source-metadata-out requires --source mobilitydb or --source all; "
            "Transitland is not part of the CSV sidecar"
        )
    source = (
        args.catalog or DEFAULT_PROPOSAL_CATALOG_URL if which in ("mobilitydb", "all") else None
    )
    local_catalog = (
        source if source is not None and not source.startswith(("http://", "https://")) else None
    )
    _validate_sync_output_paths(
        out=args.out,
        metadata_out=metadata_out,
        local_catalog=local_catalog,
        parser=parser,
    )

    feeds = []
    mobilitydb_feeds = []
    mobilitydb_records = []
    raw_bytes = b""
    csv_text = ""
    fetched_at = ""
    catalog_schema = ""
    if which in ("mobilitydb", "all"):
        if source is None:  # pragma: no cover - argparse choices make this unreachable
            parser.error("Mobility Database source is unavailable")
        is_url = source.startswith(("http://", "https://"))
        raw_bytes = fetch_catalog_bytes(source) if is_url else Path(source).read_bytes()
        fetched_at = dt.datetime.now(dt.UTC).isoformat().replace("+00:00", "Z")
        csv_text, catalog_schema = _validated_sync_catalog(
            raw_bytes,
            source=source,
            default_source=DEFAULT_PROPOSAL_CATALOG_URL,
            parser=parser,
        )
        mobilitydb_records = parse_catalog_records(csv_text)
        mobilitydb_feeds = parse_catalog(csv_text)
        feeds.extend(mobilitydb_feeds)
    if which in ("transitland", "all"):
        from .transitland import fetch_feeds

        transitland_feeds = fetch_feeds()
        log.info("Transitland Atlas contributed %d feed rows.", len(transitland_feeds))
        feeds.extend(transitland_feeds)

    existing_mdb_id_matches, existing_feed_url_matches = _sync_registry_matches()
    proposal_args = {
        "country": args.country,
        "subdivision": args.state,
        "providers": args.provider or None,
        "existing_ids": set(_agencies()),
        "existing_mdb_ids": {agency.mdb_id for agency in _agencies().values() if agency.mdb_id},
        "existing_feed_urls": {agency.static_gtfs_url for agency in _agencies().values()},
        "existing_mdb_id_matches": existing_mdb_id_matches,
        "existing_feed_url_matches": existing_feed_url_matches,
    }
    proposals, block, dispositions, mobilitydb_block, mobilitydb_proposal_count = (
        _sync_proposal_outputs(
            feeds=feeds,
            mobilitydb_records=mobilitydb_records,
            proposal_args=proposal_args,
            command_source=which,
            include_metadata=bool(metadata_out),
        )
    )

    source_metadata: dict[str, object] | None = None
    if metadata_out:
        if source is None:  # pragma: no cover - rejected for Transitland above
            parser.error("Mobility Database source metadata is unavailable")
        source_metadata = _sync_source_metadata(
            raw_bytes=raw_bytes,
            csv_text=csv_text,
            source=source,
            fetched_at=fetched_at,
            command_source=which,
            country=args.country,
            subdivision=args.state,
            providers=args.provider or None,
            proposal_count=mobilitydb_proposal_count,
            proposal_output=block,
            mobilitydb_proposal_output=mobilitydb_block,
            candidate_records=[disposition.as_record() for disposition in dispositions],
            catalog_schema=catalog_schema,
        )
        _validate_sync_source_metadata(source_metadata)

    if args.out:
        Path(args.out).write_bytes(block.encode())
        log.info("Wrote %d proposed agencies to %s", len(proposals), args.out)
    else:
        print(block, end="")
    if metadata_out and source_metadata is not None:
        Path(metadata_out).write_text(json.dumps(source_metadata, indent=2, sort_keys=True) + "\n")
        log.info("Wrote Mobility Database source metadata to %s", metadata_out)
    if not proposals:
        log.info("No reviewable, untracked agencies matched the source and filters.")
        return 0
    log.info("%d proposed; review and merge into the registry intake shard.", len(proposals))
    return 0


def _expiry_status_for(agency_id: str) -> str:
    """Read an agency's latest artifact and bucket it by feed validity window.

    Returns ``unknown`` when no artifact has been published yet, so the discover
    command can run before a full pipeline pass without crashing.
    """
    from .config import artifacts_dir
    from .metrics import expiry_status

    latest = artifacts_dir() / agency_id / "latest.json"
    if not latest.exists():
        return "unknown"
    artifact = json.loads(latest.read_text())
    days = (
        artifact.get("categories", {})
        .get("freshness", {})
        .get("details", {})
        .get("days_until_expiry")
    )
    return expiry_status(days)


def _cmd_backfill_state(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .mobilitydb import (
        DEFAULT_CATALOG_URL,
        apply_state_backfill,
        fetch_catalog,
        parse_catalog,
        resolve_states,
    )

    source = args.catalog or DEFAULT_CATALOG_URL
    is_url = source.startswith(("http://", "https://"))
    csv_text = fetch_catalog(source) if is_url else Path(source).read_text()
    resolved = resolve_states(_agencies().values(), parse_catalog(csv_text))
    if not resolved:
        log.info("No agencies need a state backfill (all set, or unresolvable from the catalog).")
        return 0
    if args.apply:
        from .agencies import registry_paths

        changed: list[str] = []
        for registry_path in registry_paths(repo_root()):
            updated, changed_here = apply_state_backfill(registry_path.read_text(), resolved)
            if changed_here:
                registry_path.write_text(updated)
                changed.extend(changed_here)
        log.info(
            "Set state on %d agencies across the registry; re-score to persist it.", len(changed)
        )
    else:
        for agency_id, state in sorted(resolved.items()):
            print(f"{agency_id}\t{state}")
        log.info("%d agencies would get a state (dry run; pass --apply to write).", len(resolved))
    return 0


def _report_discovery(
    matches: list[FeedMatch],
    *,
    checked: int,
    out: str | None,
    check_candidates: bool = True,
) -> list[FeedMatch]:
    """Write the discovery report and return the replacements safe to apply.

    A record whose notes name the host we already track carries a curator's
    decision about provenance that the catalog cannot see, so the weekly job
    proposes the listing regardless. Those are held here rather than applied,
    and reported separately, so the report never counts an edit it did not make
    and never hides a proposal a curator might still want to take.

    When ``check_candidates`` is True (the CLI default), each surviving
    replacement candidate is also probed live before being listed under Likely
    replaced or returned for ``--apply``.
    """
    from .mobilitydb import (
        hold_pinned_hosts,
        hold_unreachable_replacements,
        pinning_note,
        render_replacements_md,
    )

    appliable, held = hold_pinned_hosts(matches, _agencies())
    unreachable: list[FeedMatch] = []
    unreachable_reasons: dict[str, dict[str, str]] = {}
    if check_candidates:
        appliable, unreachable, unreachable_reasons = hold_unreachable_replacements(appliable)
    notes = {m.agency_id: pinning_note(_agencies()[m.agency_id], m.current_url) for m in held}
    report = render_replacements_md(
        appliable,
        today=utc_today().isoformat(),
        held=held,
        pinning_notes=notes,
        unreachable=unreachable,
        unreachable_reasons=unreachable_reasons,
    )
    if out:
        Path(out).write_text(report)
        log.info("Wrote feed-discovery report for %d agencies to %s", checked, out)
    else:
        print(report, end="")
    log.info(
        "%d checked: %d replaced, %d missing, %d held by a pinning note, %d unreachable.",
        checked,
        sum(1 for m in appliable if m.status == "replaced"),
        sum(1 for m in appliable if m.status == "missing"),
        len(held),
        len(unreachable),
    )
    if held:
        log.warning(
            "%d replacement(s) are held: the registry notes name the host already "
            "tracked, so a curator chose it. Following the catalog for these is a "
            "hand edit that should also update the note: %s",
            len(held),
            ", ".join(m.agency_id for m in held),
        )
    return appliable


# Exit code for "the catalog update is paused" (no API token): distinct from a
# failure (1) and from the single-agency skip (2) so a workflow can say so.
CATALOG_PAUSED_EXIT = 3


def _catalog_feeds(catalog: str | None, default_url: str) -> list[CatalogFeed]:
    """Catalog rows from the API (``--catalog api``), a local CSV, or a CSV URL.

    ``api`` reads the Mobility Database API and raises ``CatalogPausedError``
    before any request when the token is missing (ADR 0070). It never falls
    back to another source. A URL on a host that disallows us is refused by
    ``fetch_catalog``.
    """
    from .mobilitydb import fetch_catalog, parse_catalog

    if catalog == "api":
        from .catalog_api import load_api_catalog

        return load_api_catalog()
    source = catalog or default_url
    if source.startswith(("http://", "https://")):
        return parse_catalog(fetch_catalog(source))
    return parse_catalog(Path(source).read_text())


def _cmd_discover(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from .config import repo_root
    from .mobilitydb import (
        DEFAULT_CATALOG_URL,
        apply_replacements,
        find_replacements,
    )

    try:
        feeds = _catalog_feeds(args.catalog, DEFAULT_CATALOG_URL)
    except CatalogPausedError as paused:
        log.warning("%s", paused)
        return CATALOG_PAUSED_EXIT

    # Which tracked agencies to check. Default to the expired ones, since a
    # current feed's URL is by definition still working; --all checks every one.
    wanted_statuses = (
        {"lapsed", "stale"}
        if args.expired
        else {"stale"}
        if args.stale
        else set()  # empty == no status filter
    )
    registry: list[tuple[str, str, str]] = []
    mdb_ids: dict[str, str] = {}
    for agency_id in current_agency_ids(sorted(_agencies())):
        if wanted_statuses and _expiry_status_for(agency_id) not in wanted_statuses:
            continue
        a = _agencies()[agency_id]
        registry.append((a.id, a.name, a.static_gtfs_url))
        if a.mdb_id:
            mdb_ids[a.id] = a.mdb_id

    if not registry:
        log.info("No agencies matched the status filter.")
        return 0

    matches = find_replacements(feeds, registry, mdb_ids)
    appliable = _report_discovery(
        matches,
        checked=len(registry),
        out=args.out,
        check_candidates=bool(getattr(args, "check_candidates", True)),
    )

    if args.apply:
        from .agencies import registry_paths

        changed: list[str] = []
        for registry_path in registry_paths(repo_root()):
            updated, changed_here = apply_replacements(registry_path.read_text(), appliable)
            if changed_here:
                registry_path.write_text(updated)
                changed.extend(changed_here)
        if changed:
            log.info(
                "Updated static_gtfs_url for %d agency(ies): %s", len(changed), ", ".join(changed)
            )
        else:
            log.info("No replacement URLs to apply.")
    return 0


def _cmd_supersessions(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Report (and optionally record) feed records the catalog has replaced.

    Without this, a record the Mobility Database retired keeps publishing a
    current scorecard beside the record that replaced it, so one agency carries
    two grades and neither page mentions the other.
    """
    from .catalog_repoint import (
        apply_repoints,
        check_successor_robots,
        find_repoints,
        render_repoints_md,
    )
    from .config import repo_root
    from .mobilitydb import (
        DEFAULT_PROPOSAL_CATALOG_URL,
        apply_supersessions,
        find_supersessions,
        hold_for_review,
        render_supersessions_md,
    )
    from .robots_policy import shared_checker
    from .supersession_review import REVIEW_FILENAME, read_review

    try:
        feeds = _catalog_feeds(args.catalog, DEFAULT_PROPOSAL_CATALOG_URL)
    except CatalogPausedError as paused:
        log.warning("%s", paused)
        return CATALOG_PAUSED_EXIT
    found, unresolved = find_supersessions(feeds, _agencies().values())
    superseded, held = hold_for_review(found, read_review(repo_root()))
    report = render_supersessions_md(
        superseded, unresolved, today=utc_today().isoformat(), held=held
    )
    # ADR 0069: a retirement whose one current successor we do not track is a
    # URL repair, not an alias. The successor host's robots.txt is read before
    # the edit is proposed, under the same policy as the daily fetch (ADR
    # 0070); a refusal holds it for a person.
    repoints = check_successor_robots(
        find_repoints(feeds, _agencies().values()),
        shared_checker().check,
    )
    report = report.rstrip("\n") + "\n\n" + render_repoints_md(repoints)
    if args.out:
        Path(args.out).write_text(report)
        log.info("Wrote the supersession report to %s", args.out)
    else:
        print(report, end="")
    log.info(
        "%d tracked records are superseded by a record published here; "
        "%d are retired with no successor we publish.",
        len(superseded),
        len(unresolved),
    )
    if held:
        log.warning(
            "%d retirement(s) are held for review: the successor may not be the same "
            "agency. Decide each one in %s; none of them is recorded here.",
            len(held),
            REVIEW_FILENAME,
        )

    if args.apply:
        from .agencies import registry_paths

        changed: list[str] = []
        for registry_path in registry_paths(repo_root()):
            updated, changed_here = apply_supersessions(registry_path.read_text(), superseded)
            if changed_here:
                registry_path.write_text(updated)
                changed.extend(changed_here)
        if changed:
            log.info("Retired %d superseded record(s) in the registry.", len(changed))
        else:
            log.info("No superseded records to retire.")
        moved: list[str] = []
        for registry_path in registry_paths(repo_root()):
            updated, moved_here = apply_repoints(registry_path.read_text(), repoints)
            if moved_here:
                registry_path.write_text(updated)
                moved.extend(moved_here)
        log.info(
            "Moved %d record(s) to the catalog's successor feed; %d held for review.",
            len(moved),
            sum(1 for item in repoints if not item.ready),
        )
    return 0


def _cmd_vendor_report(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Emit a freshness-by-host report for CI step summaries.

    This is an operator's tool for state program staffers. It must not be written
    to any public path (web/ or equivalent). The default output is Markdown so it
    can be appended directly to GITHUB_STEP_SUMMARY.
    """
    from .vendors import (
        render_vendor_report_csv,
        render_vendor_report_markdown,
        vendor_breakdown,
    )

    stats = vendor_breakdown()
    if args.format == "csv":
        report = render_vendor_report_csv(stats)
    else:
        report = render_vendor_report_markdown(stats)
    if args.out:
        Path(args.out).write_text(report)
        log.info("Wrote vendor report to %s", args.out)
    else:
        print(report, end="")
    return 0


def _cmd_vendor_radar(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    """Run the standing vendor-regression radar over today's dated artifacts.

    Grouped by detected producing tool and notice code, flags a same-day spike
    in a code's incidence within a vendor cohort (EXP-07,
    docs/ideation/03-expansions.md). Emits two artifacts: a private per-vendor
    worklist (agency names included, never write this to a public path) and a
    public de-identified aggregate digest (safe to publish; names no agency).
    Default output is the public digest, matching `vendor-report`'s
    CI-step-summary default; pass `--private` for the internal worklist.
    """
    from .vendor_regression_radar import (
        detect_regressions,
        load_runs,
        render_private_worklist,
        render_public_digest,
    )

    runs = load_runs()
    regressions = detect_regressions(runs)
    report = (
        render_private_worklist(regressions) if args.private else render_public_digest(regressions)
    )
    if args.out:
        Path(args.out).write_text(report)
        log.info("Wrote vendor-radar %s to %s", "worklist" if args.private else "digest", args.out)
    else:
        print(report, end="")
    if regressions:
        log.info(
            "%d same-day vendor-regression pattern(s) detected across %d tool(s).",
            len(regressions),
            len({r.tool_key for r in regressions}),
        )
    return 0
