from __future__ import annotations

import datetime
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, TypeVar

from attrs import define as _attrs_define
from typing_extensions import Self

if TYPE_CHECKING:
    from ..models.artifact_finding_not_rechecked_unreadable_then import (
        ArtifactFindingNotRecheckedUnreadableThen,
    )


T = TypeVar("T", bound="ArtifactFindingNotRechecked")


@_attrs_define
class ArtifactFindingNotRechecked:
    """Present only on a correctness finding this check did not report but still counts (rubric 1.6): the validator could
    not read a file it needs, so the finding is carried at the count and severity last reported. last_reported is the
    date of the check that last reported it; unreadable_then is the unreadable-file notices that check already had,
    which a later check is compared with. Added in schema 1.21.

        Attributes:
            last_reported (datetime.date):
            unreadable_then (ArtifactFindingNotRecheckedUnreadableThen):
    """

    last_reported: datetime.date
    unreadable_then: ArtifactFindingNotRecheckedUnreadableThen

    def to_dict(self) -> dict[str, Any]:
        last_reported = self.last_reported.isoformat()

        unreadable_then = self.unreadable_then.to_dict()

        field_dict: dict[str, Any] = {}

        field_dict.update(
            {
                "last_reported": last_reported,
                "unreadable_then": unreadable_then,
            }
        )

        return field_dict

    @classmethod
    def from_dict(cls, src_dict: Mapping[str, Any]) -> Self:
        from ..models.artifact_finding_not_rechecked_unreadable_then import (
            ArtifactFindingNotRecheckedUnreadableThen,
        )

        _d = dict(src_dict)
        last_reported = datetime.date.fromisoformat(_d.pop("last_reported"))

        unreadable_then = ArtifactFindingNotRecheckedUnreadableThen.from_dict(
            _d.pop("unreadable_then")
        )

        artifact_finding_not_rechecked = cls(
            last_reported=last_reported,
            unreadable_then=unreadable_then,
        )

        return artifact_finding_not_rechecked
