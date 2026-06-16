"""Agent 03: Schema passthrough — schema resolution is now handled by Agent 04 (SchemaPlannerAgent)."""

import structlog

from backend.models.state import LoanState

logger = structlog.get_logger()


async def run(state: LoanState) -> LoanState:
    """No-op passthrough. Schema resolution + planning are combined in Agent 04."""
    logger.debug("schema_passthrough")
    return state
