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
"""

from __future__ import annotations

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
