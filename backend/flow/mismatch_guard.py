"""Post-executor check: detect intent vs result-shape mismatches (e.g. ranking + COUNT only)."""

import structlog

from backend.models.state import LoanState

logger = structlog.get_logger()


def check_result_matches_intent(state: LoanState) -> None:
    """
    If the user asked for row-level ranking/detail but every subquery returned
    only ``COUNT(*) AS total``, record a validation error for honest UX downstream.
    """
    intent = "summary"
    if state.enriched_context:
        intent = state.enriched_context.resolved_intent or intent
    elif state.nlu:
        intent = state.nlu.intent

    if intent not in ("ranking", "detail"):
        return

    if not state.raw_results:
        return

    def _is_count_only_total(r) -> bool:
        return len(r.columns) == 1 and r.columns[0].lower() == "total"

    if all(_is_count_only_total(r) for r in state.raw_results):
        msg = (
            f"Intent '{intent}' expected row-level columns, but results are only "
            "COUNT(*) AS total (pipeline likely used a fallback aggregate)."
        )
        state.errors.append({
            "agent": "mismatch_guard",
            "type": "validation",
            "error": msg,
        })
        logger.warning("mismatch_guard_triggered", intent=intent)
