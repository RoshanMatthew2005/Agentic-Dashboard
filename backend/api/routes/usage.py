"""Cumulative LLM token usage from audit pipeline_runs (deployment-wide)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from backend.api.middleware.auth import get_current_user
from backend.db.engines import engines
from backend.models.auth import User

router = APIRouter()

_USAGE_ROLES = frozenset({"admin", "auditor"})


class TokenUsageResponse(BaseModel):
    """Sums `total_tokens` on each `pipeline_runs` row inserted by Agent 14 (Audit)."""

    total_tokens: int = Field(
        ...,
        description=(
            "Sum of `pipeline_runs.total_tokens` — the value Agent 14 copies from "
            "`LoanState.total_tokens` when it logs each run."
        ),
    )
    pipeline_run_count: int = Field(
        ...,
        description="Number of `pipeline_runs` rows (audit runs logged by Agent 14).",
    )
    source: str = Field(
        default="agent_14_audit.pipeline_runs",
        description=(
            "Agent 14 (AuditAgent) INSERT into `pipeline_runs`; not provider billing APIs."
        ),
    )


@router.get("/usage/tokens", response_model=TokenUsageResponse)
async def get_cumulative_token_usage(
    user: User = Depends(get_current_user),
) -> TokenUsageResponse:
    """
    Cumulative LLM tokens from **Agent 14 audit** rows only.

    At the end of each pipeline, **Agent 14 (AuditAgent)** inserts a row into
    `audit_db.pipeline_runs` including `total_tokens` from `LoanState`. This
    endpoint returns **SUM(total_tokens)** and **COUNT(\*)** over those rows.

    Runs that never reached Agent 14 (or failed before audit) are not included.
    Provider-wide billing still comes from OpenAI / Anthropic consoles.
    """
    if user.role not in _USAGE_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Admin or auditor role required to view usage totals.",
        )

    async with engines["audit"].connect() as conn:
        result = await conn.execute(
            text(
                """
                SELECT
                    COALESCE(SUM(COALESCE(total_tokens, 0)), 0)::bigint AS total_tokens,
                    COUNT(*)::bigint AS pipeline_run_count
                FROM pipeline_runs
                """
            ),
        )
        row = result.fetchone()

    if row is None:
        return TokenUsageResponse(total_tokens=0, pipeline_run_count=0)

    return TokenUsageResponse(
        total_tokens=int(row[0]),
        pipeline_run_count=int(row[1]),
    )
