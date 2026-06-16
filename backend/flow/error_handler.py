"""Pipeline result classification and error response formatting."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from backend.models.state import LoanState

_USER_MESSAGES: dict[str, str] = {
    "success": "Your query completed successfully.",
    "partial": "Your query completed with some warnings. Results may be incomplete.",
    "security_block": (
        "Your query was blocked for security reasons. "
        "Please contact your administrator if you believe this is an error."
    ),
    "empty_result": (
        "No data was found matching your query. "
        "Try broadening the date range or adjusting your filters."
    ),
    "failed": (
        "An error occurred while processing your query. "
        "Please try again or rephrase your question."
    ),
}


def is_security_block(state: "LoanState") -> bool:
    """Return True when any captured error is security-related."""
    return any(error.get("type") == "security" for error in state.errors)


def is_empty_result(state: "LoanState") -> bool:
    """Return True when no usable data rows exist.

    Checks both raw_results (DB returned nothing) and normalized_data
    (quality agent removed all rows).
    """
    if not state.raw_results:
        return True
    if all(result.row_count == 0 for result in state.raw_results):
        return True
    if hasattr(state, "normalized_data") and not state.normalized_data:
        return True
    return False


def errors_blocking_response_composer(state: "LoanState") -> list[dict[str, Any]]:
    """
    Subset of ``state.errors`` that should force Agent 15's generic pipeline-error copy.

    Diagnostics (warn/info), NLU grounding hints, and validation fallbacks must not
    replace composed prose when widgets and data succeeded — same signals excluded from
    ``classify_pipeline_result`` serious-errors list; ``security`` / ``validation``
    entries are skipped here as before (security handled upstream; validation includes widget fallbacks).
    """
    blocking: list[dict[str, Any]] = []
    for e in state.errors:
        et = e.get("type")
        if et in ("validation", "security"):
            continue
        sev = e.get("severity")
        if sev in ("info", "warn", "warning"):
            continue
        if et in ("low_confidence", "entity_ungrounded", "nlu_low_confidence"):
            continue
        blocking.append(e)
    return blocking


def classify_pipeline_result(state: "LoanState") -> str:
    """
    Classify the final state into one of:
    success | partial | security_block | empty_result | failed.

    Priority: security_block > failed > empty_result > partial > success
    """
    if is_security_block(state):
        return "security_block"

    if any(error.get("type") == "agent_error" for error in state.errors):
        return "failed"

    if is_empty_result(state):
        return "empty_result"

    serious_errors = [
        e for e in state.errors
        if e.get("severity") not in ("info", "warn", "warning")
        and e.get("type") not in ("nlu_low_confidence", "low_confidence", "entity_ungrounded", "validation")
    ]
    if state.render_ready and serious_errors:
        return "partial"

    if state.render_ready and not serious_errors:
        return "success"

    return "failed"


def get_user_message(status: str) -> str:
    """Return a user-facing message for a pipeline status value."""
    return _USER_MESSAGES.get(status, _USER_MESSAGES["failed"])


def format_error_response(state: "LoanState") -> dict[str, Any]:
    """Return a standardized status/error payload for API consumers."""
    status = classify_pipeline_result(state)
    return {
        "run_id": state.run_id,
        "status": status,
        "errors": state.errors,
        "user_message": get_user_message(status),
    }
