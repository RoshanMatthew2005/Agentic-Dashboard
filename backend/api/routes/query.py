"""backend/api/routes/query.py — Main query endpoint (POST /api/query)."""

from __future__ import annotations

import asyncio

import structlog
from fastapi import APIRouter, Depends, HTTPException

from backend.api.middleware.auth import get_current_user
from backend.config import settings
from backend.flow.error_handler import classify_pipeline_result, format_error_response
from backend.flow.loan_flow import run_pipeline
from backend.flow.pipeline_trace import run_pipeline_with_trace
from backend.models.auth import User
from backend.models.response import QueryRequest, QueryResponse, TraceQueryResponse

logger = structlog.get_logger()
router = APIRouter()


def _render_ascii_table(
    columns: list[str],
    rows: list[dict],
    *,
    max_rows: int = 20,
) -> str:
    """Render rows as a plain ASCII table for terminal output."""
    if not columns:
        return "(no columns)"
    if not rows:
        return "(empty result set)"

    display_rows = rows[:max_rows]
    col_widths: dict[str, int] = {}
    for col in columns:
        max_val_len = max((len(str(r.get(col, ""))) for r in display_rows), default=0)
        col_widths[col] = min(40, max(len(col), max_val_len))

    sep = "+" + "+".join("-" * (w + 2) for w in col_widths.values()) + "+"
    header = "|" + "|".join(f" {c:<{col_widths[c]}} " for c in columns) + "|"

    lines = [sep, header, sep]
    for row in display_rows:
        cells: list[str] = []
        for col in columns:
            value = str(row.get(col, ""))
            if len(value) > col_widths[col]:
                value = value[: col_widths[col] - 2] + ".."
            cells.append(f" {value:<{col_widths[col]}} ")
        lines.append("|" + "|".join(cells) + "|")
    lines.append(sep)

    if len(rows) > len(display_rows):
        lines.append(
            f"... {len(rows) - len(display_rows)} more row(s) not shown "
            f"(showing {len(display_rows)}/{len(rows)})"
        )

    return "\n".join(lines)


def _print_sql_tables_to_terminal(state) -> None:
    """Print SQL text + tabular query results to API terminal."""
    if not state.raw_results:
        print(f"\n[API QUERY] run_id={state.run_id} | no SQL results")
        return

    print(f"\n[API QUERY] run_id={state.run_id} | SQL result tables")
    for result in state.raw_results:
        sql_text = "(sql unavailable)"
        for validated in state.validated_sql or []:
            if validated.subquery_id == result.subquery_id:
                sql_text = validated.sql
                break

        source = "CACHE" if result.from_cache else f"{result.execution_time_ms}ms"
        print(
            f"\n[subquery={result.subquery_id}] db={result.db} "
            f"rows={result.row_count} source={source}"
        )
        print(f"SQL: {sql_text}")
        print(_render_ascii_table(result.columns, result.rows))


def _build_query_response(state, duration_ms: int) -> QueryResponse:
    status = classify_pipeline_result(state)
    error_info = format_error_response(state)

    widget = {
        "type": state.widget_spec.type if state.widget_spec else "data_table",
        "spec": state.widget_spec.model_dump() if state.widget_spec else {},
        "payload": state.widget_payload.model_dump() if state.widget_payload else {},
    }

    logger.info(
        "query_endpoint_complete",
        run_id=state.run_id,
        user_id=state.user_id,
        duration_ms=duration_ms,
        status=status,
    )

    return QueryResponse(
        text=state.response_text or error_info["user_message"],
        follow_up=state.follow_up or "",
        widget=widget,
        insights=[i.model_dump() for i in (state.insights or [])],
        quality_summary=state.quality_report.model_dump() if state.quality_report else {},
        run_id=state.run_id,
        duration_ms=duration_ms,
    )


@router.post("/query", response_model=QueryResponse)
async def execute_query(
    req: QueryRequest,
    user: User = Depends(get_current_user),
) -> QueryResponse:
    """Run the 15-agent pipeline and return a structured QueryResponse."""
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")
    if len(req.prompt) > 2000:
        raise HTTPException(status_code=400, detail="Prompt too long (max 2000 characters)")

    try:
        state = await asyncio.wait_for(
            run_pipeline(
                prompt=req.prompt,
                session_id=req.session_id,
                user_id=user.id,
                user_role=user.role,
                branch_id=user.branch_id,
            ),
            timeout=settings.pipeline_timeout_seconds,
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="Query processing timed out. Try a simpler query.",
        )
    except Exception as exc:
        logger.error("query_endpoint_pipeline_error", error=str(exc))
        raise HTTPException(status_code=500, detail="Internal pipeline error")

    _print_sql_tables_to_terminal(state)
    duration_ms = sum(t.get("duration_ms", 0) for t in state.agent_timings)
    return _build_query_response(state, duration_ms)


@router.post("/query/trace", response_model=TraceQueryResponse)
async def execute_query_with_trace(
    req: QueryRequest,
    user: User = Depends(get_current_user),
) -> TraceQueryResponse:
    """Run pipeline with full per-agent IO trace and markdown export."""
    if not req.prompt.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty")
    if len(req.prompt) > 2000:
        raise HTTPException(status_code=400, detail="Prompt too long (max 2000 characters)")

    try:
        state, trace_markdown_file = await asyncio.wait_for(
            run_pipeline_with_trace(
                prompt=req.prompt,
                session_id=req.session_id,
                user_id=user.id,
                user_role=user.role,
                branch_id=user.branch_id,
            ),
            timeout=settings.pipeline_timeout_seconds,
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            status_code=504,
            detail="Query processing timed out. Try a simpler query.",
        )
    except Exception as exc:
        logger.error("query_trace_endpoint_pipeline_error", error=str(exc))
        raise HTTPException(status_code=500, detail="Internal pipeline error")

    duration_ms = sum(t.get("duration_ms", 0) for t in state.agent_timings)
    response = _build_query_response(state, duration_ms)
    return TraceQueryResponse(**response.model_dump(), trace_markdown_file=trace_markdown_file)
