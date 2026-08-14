from __future__ import annotations
from datetime import datetime
from typing import Any

from .errors import FilingSelectionAmbiguityError, InvalidFilingMetadataError
from .normalization import get_revision_timestamp


def select_latest_submission(records: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Select the latest applicable submission from a list of filtered records.
    
    Returns dict with:
        - selected_submission: the chosen record
        - candidate_submissions: all records considered
    
    Raises:
        InvalidFilingMetadataError: if type_Sub is unknown
        FilingSelectionAmbiguityError: if cannot deterministically select one
    """
    if not records:
        raise FilingSelectionAmbiguityError("No records provided for selection", [])

    originals = []
    revisions = []
    unknown_types = []

    for rec in records:
        sub_type = rec.get("type_Sub")
        if sub_type == "Original":
            originals.append(rec)
        elif sub_type == "Revision":
            revisions.append(rec)
        else:
            unknown_types.append(rec)

    if unknown_types:
        types = {r.get("type_Sub") for r in unknown_types}
        raise InvalidFilingMetadataError(
            f"Unknown submission type(s): {types}",
            record=unknown_types[0],
        )

    candidate_submissions = list(records)

    if not revisions:
        if len(originals) == 1:
            return {
                "selected_submission": originals[0],
                "candidate_submissions": candidate_submissions,
            }
        elif len(originals) == 0:
            raise FilingSelectionAmbiguityError(
                "No Original or Revision records found",
                candidate_submissions,
            )
        else:
            raise FilingSelectionAmbiguityError(
                f"Multiple Original records ({len(originals)}) with no revisions; ambiguous",
                candidate_submissions,
            )

    scored: list[tuple[datetime, dict[str, Any]]] = []
    for rec in revisions:
        ts = get_revision_timestamp(rec)
        if ts is None:
            raise FilingSelectionAmbiguityError(
                f"Revision record has no usable timestamp: seq_Id={rec.get('seq_Id')}",
                candidate_submissions,
            )
        scored.append((ts, rec))

    scored.sort(key=lambda x: x[0], reverse=True)

    latest_ts, latest_rec = scored[0]

    for ts, rec in scored[1:]:
        if ts == latest_ts:
            raise FilingSelectionAmbiguityError(
                f"Multiple revisions with identical timestamp {latest_ts.isoformat()}: "
                f"seq_Ids {latest_rec.get('seq_Id')} and {rec.get('seq_Id')}",
                candidate_submissions,
            )

    return {
        "selected_submission": latest_rec,
        "candidate_submissions": candidate_submissions,
    }