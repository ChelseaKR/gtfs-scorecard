"""Whether a finding that is gone was really looked for.

The validator skips every check that needs a file it could not read. One short
row in ``stops.txt`` is enough: the row is reported, and the errors that need
stops disappear from the report although nothing about them changed. Reading
that as a clearance would credit the agency for a new mistake.

An artifact stores notice codes and counts but not file names, so this module
cannot tell which checks a given file blocks. It withholds the claim instead:
when a new unreadable-file notice arrived, a validator notice that went away is
"not checked", never "cleared". Every surface that compares two checks asks here.

The codes were confirmed against validator 8.0.1 by planting each mistake in a
small feed with a known error (docs/findings/2026-12-17-errors-hidden-by-unreadable-files.md).
On 2026-12-19 the same plant was re-run on 9.0.1: a short row in ``stops.txt``
still removes a ``foreign_key_violation`` from ``stop_times.txt``, and 9.0.1
skips checks for an unparsed file exactly as 8.0.1 did (ValidatorLoader).

Rubric 1.6 also keeps such a finding in the grade. :func:`still_hidden` lists
the notices the last record reported that this check could not have seen, using
the files each validator check reads (``check_files``) and the files this
check's new unreadable-file notices name, and
``metrics.correctness`` keeps counting them, at the size last reported, until a
check that could see them again. Without that, a new mistake that hides old ones
raised the grade: Nassau Inter-County Express went from an F to a D that way.
"""

from __future__ import annotations

import datetime as dt
import functools
import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: Notices that mean the validator could not fully read a file.
UNREADABLE_FILE_CODES = frozenset(
    {
        "csv_parsing_failed",
        "duplicated_column",
        "empty_column_name",
        "empty_file",
        "invalid_character",
        "invalid_color",
        "invalid_currency",
        "invalid_currency_amount",
        "invalid_date",
        "invalid_email",
        "invalid_float",
        "invalid_integer",
        "invalid_language_code",
        "invalid_phone_number",
        "invalid_row_length",
        "invalid_time",
        "invalid_timezone",
        "invalid_url",
        "missing_required_column",
        "missing_required_field",
        "missing_required_file",
        "new_line_in_value",
        "number_out_of_range",
        "too_many_rows",
    }
)

#: The scorecard's own findings. It reads the feed itself, so a file the
#: validator gave up on does not silence them.
_OWN_PREFIX = "scorecard_"


def unreadable_counts(artifact: dict[str, Any]) -> dict[str, int]:
    """Instances of each unreadable-file notice in an artifact."""
    counts: dict[str, int] = {}
    categories = artifact.get("categories")
    for category in categories.values() if isinstance(categories, dict) else ():
        if not isinstance(category, dict) or category.get("status") != "measured":
            continue
        for finding in category.get("findings") or []:
            if isinstance(finding, dict) and "not_rechecked" in finding:
                # Carried from an earlier check, not reported by this one.
                continue
            code = str(finding.get("code") or "")
            if code in UNREADABLE_FILE_CODES:
                raw = finding.get("count")
                count = raw if isinstance(raw, int) and not isinstance(raw, bool) else 1
                counts[code] = max(counts.get(code, 0), count)
    return counts


def new_unreadable_codes(before: dict[str, int], after: dict[str, int]) -> list[str]:
    """Unreadable-file notices that are new or more frequent in the later check.

    One that was already there when the finding was last reported did not hide
    it then, so it is not a reason to doubt its absence now.
    """
    return sorted(code for code, count in after.items() if count > before.get(code, 0))


def absence_was_checked(code: str, last_seen: dict[str, Any], current: dict[str, Any]) -> bool:
    """Whether ``code`` missing from ``current`` can be read as a clearance.

    ``last_seen`` is the artifact that last reported the finding, which is not
    always the one just before ``current``.
    """
    if code.startswith(_OWN_PREFIX):
        return True
    return not new_unreadable_codes(unreadable_counts(last_seen), unreadable_counts(current))


@dataclass(frozen=True)
class HiddenFinding:
    """A validator notice the last record carried that this check could not see.

    ``count`` and ``severity`` are as last reported. ``last_reported`` is the
    date of the check that last reported it, and ``unreadable_then`` the
    unreadable-file notices that check already had, which is what a later check
    is compared with to decide whether it could see the finding again.
    """

    code: str
    severity: str
    count: int
    last_reported: str
    unreadable_then: dict[str, int] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "last_reported": self.last_reported,
            "unreadable_then": dict(sorted(self.unreadable_then.items())),
        }


def _int_counts(raw: object) -> dict[str, int]:
    if not isinstance(raw, Mapping):
        return {}
    return {
        str(code): count
        for code, count in raw.items()
        if isinstance(count, int) and not isinstance(count, bool)
    }


#: Notices after which the validator read no row of the file at all: its
#: header could not be read, or it is empty, missing, or not a CSV file. Only
#: these can hide a notice raised while rows are loaded (mixed_case_recommended_field
#: and the like), which no check declares a file for.
WHOLE_FILE_CODES = frozenset(
    {
        "csv_parsing_failed",
        "duplicated_column",
        "empty_column_name",
        "empty_file",
        "missing_required_column",
        "missing_required_file",
    }
)

_WHOLE_FEED = "*"


@functools.cache
def check_files() -> dict[str, frozenset[str]]:
    """For each notice a validator check raises, the files the check reads.

    Built from the validator's source by scripts/build_validator_dependencies.py.
    The check is skipped when any of these could not be parsed; ``*`` means it
    reads the whole feed and is skipped when any file could not be.
    """
    path = Path(__file__).parent / "data" / "validator_dependencies.json"
    data = json.loads(path.read_text())
    return {code: frozenset(files) for code, files in data["notices"].items()}


@dataclass(frozen=True)
class NewlyUnreadable:
    """What became unreadable since the check that last reported a finding."""

    files: frozenset[str]
    whole_file: bool

    def hides(self, code: str) -> bool:
        """Whether a check that raises ``code`` could have been skipped."""
        reads = check_files().get(code)
        if reads is None:
            # Raised while rows are loaded, by no check: only a file the
            # validator read no row of can hide it.
            return self.whole_file
        if not self.files:
            return False
        return _WHOLE_FEED in reads or _WHOLE_FEED in self.files or bool(reads & self.files)


def newly_unreadable(before: Mapping[str, int], groups: Collection[Any]) -> NewlyUnreadable:
    """The files behind unreadable-file notices that are new or more frequent.

    ``groups`` are this check's notice groups (``validate.NoticeGroup``); their
    sample notices name the file. A notice whose samples name none counts as
    the whole feed.
    """
    files: set[str] = set()
    whole_file = False
    for group in groups:
        code = str(getattr(group, "code", ""))
        if code not in UNREADABLE_FILE_CODES or getattr(group, "total", 0) <= before.get(code, 0):
            continue
        named = {
            str(sample["filename"])
            for sample in getattr(group, "sample_notices", None) or []
            if isinstance(sample, Mapping) and sample.get("filename")
        }
        files |= named or {_WHOLE_FEED}
        whole_file = whole_file or code in WHOLE_FILE_CODES
    return NewlyUnreadable(frozenset(files), whole_file)


def still_hidden(
    previous: Mapping[str, Any] | None, groups: Collection[Any]
) -> list[HiddenFinding]:
    """The previous record's validator findings this check could not have seen.

    A finding is still hidden when this check does not report it and a file the
    check that raises it reads became unreadable since the check that last
    reported it (``check_files``). A finding the previous record was itself
    still carrying keeps the date and baseline of the check that last reported
    it, so a file that stays unreadable for weeks keeps the finding counted for
    weeks. ``groups`` are this check's notice groups.
    """
    if not isinstance(previous, Mapping):
        return []
    categories = previous.get("categories")
    category = categories.get("correctness") if isinstance(categories, Mapping) else None
    if not isinstance(category, Mapping) or category.get("status") != "measured":
        return []
    from .sweep import last_fetched_date

    current_codes = {str(getattr(group, "code", "")) for group in groups}
    checked_on = last_fetched_date(dict(previous)) or str(previous.get("snapshot_date") or "")
    baseline = unreadable_counts(dict(previous))
    hidden: list[HiddenFinding] = []
    for finding in category.get("findings") or []:
        if not isinstance(finding, Mapping):
            continue
        code, severity, count = finding.get("code"), finding.get("severity"), finding.get("count")
        if (
            not isinstance(code, str)
            or code.startswith(_OWN_PREFIX)
            or code in current_codes
            or not isinstance(severity, str)
            or not isinstance(count, int)
            or isinstance(count, bool)
        ):
            continue
        carried = finding.get("not_rechecked")
        if isinstance(carried, Mapping):
            last = str(carried.get("last_reported") or "")
            then = _int_counts(carried.get("unreadable_then"))
        else:
            last, then = checked_on, baseline
        if last and newly_unreadable(then, groups).hides(code):
            hidden.append(HiddenFinding(code, severity, count, last, then))
    return sorted(hidden, key=lambda h: h.code)


def hidden_from_report(previous: Mapping[str, Any] | None, report: Any) -> list[HiddenFinding]:
    """:func:`still_hidden` for a fresh ``validate.ValidationReport``."""
    return still_hidden(previous, list(getattr(report, "notices", [])))


def previous_record(agency_dir: Path, before: dt.date) -> dict[str, Any] | None:
    """The agency's newest published record dated before ``before``, if one is here.

    Reads ``latest.json`` and the dated files beside it, so a re-run of a day
    compares with the day before it, never with its own earlier result.
    """
    best: tuple[str, dict[str, Any]] | None = None
    paths = [agency_dir / "latest.json"]
    if agency_dir.is_dir():
        paths.extend(sorted(agency_dir.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json")))
    for path in paths:
        try:
            record = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(record, dict):
            continue
        snapshot = str(record.get("snapshot_date") or "")
        try:
            when = dt.date.fromisoformat(snapshot)
        except ValueError:
            continue
        if when < before and (best is None or snapshot > best[0]):
            best = (snapshot, record)
    return best[1] if best else None
