"""Agent 14: Audit Logger — fire-and-forget async writes to audit_db."""

import json
from datetime import datetime, timezone

import asyncpg
import structlog

from backend.config import settings
from backend.models.state import LoanState

logger = structlog.get_logger()


def _get_audit_url() -> str:
    """Get asyncpg-compatible URL for audit_db."""
    url = settings.audit_db_url
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _status(state: LoanState) -> str:
    """Determine pipeline run status from state errors and render_ready flag."""
    if any(e.get("type") == "security" for e in state.errors):
        return "security_block"
    if any(e.get("type") == "agent_error" for e in state.errors):
        return "failed"
    if not state.render_ready:
        return "partial"
    return "completed"


class AuditAgent:
    """Fire-and-forget audit logger. Errors here must NEVER crash the pipeline."""

    async def run(self, state: LoanState) -> LoanState:
        """
        Write pipeline run, agent steps, conversation turn, and security events
        to audit_db. Catches all exceptions silently.

        Args:
            state: Completed pipeline state.

        Returns:
            state unchanged — this agent is a side-effect only.
        """
        try:
            await self._log_audit(state)
        except Exception as exc:
            logger.error(
                "audit_logging_failed",
                run_id=state.run_id,
                error=str(exc),
            )
        return state

    async def _log_audit(self, state: LoanState) -> None:
        """Perform all audit DB writes in a single asyncpg connection."""
        dsn = _get_audit_url()
        completed_at = _utcnow()
        status = _status(state)

        # state.started_at may be timezone-naive (datetime.utcnow()) — normalise
        # to aware before subtraction so Python doesn't raise TypeError
        started_at = state.started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)

        duration_ms = int(
            (completed_at - started_at).total_seconds() * 1000
        )

        conn = await asyncpg.connect(dsn, timeout=10)
        try:
            # --- 1. pipeline_runs ---
            await conn.execute(
                """
                INSERT INTO pipeline_runs
                    (run_id, session_id, user_id, prompt, status,
                     started_at, completed_at, duration_ms, total_tokens,
                     attempt_number)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                ON CONFLICT (run_id) DO NOTHING
                """,
                state.run_id,
                state.session_id or "",
                state.user_id,
                state.prompt[:1000],
                status,
                started_at,
                completed_at,
                duration_ms,
                state.total_tokens,
                state.attempt_number,
            )

            # --- 2. agent_steps ---
            # agent_steps has FK to pipeline_runs(run_id) — insert after pipeline_runs
            for step_order, timing in enumerate(state.agent_timings):
                agent_name = timing.get("agent", "unknown")
                step_started = timing.get("started_at", state.started_at)
                step_completed = timing.get("completed_at", completed_at)
                step_ms = timing.get("duration_ms", 0)
                tokens_used = timing.get("tokens_used", 0)
                step_status = timing.get("status", "completed")

                await conn.execute(
                    """
                    INSERT INTO agent_steps
                        (run_id, agent_name, step_order, started_at,
                         completed_at, duration_ms, tokens_used, status)
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                    """,
                    state.run_id,
                    agent_name,
                    step_order,
                    step_started,
                    step_completed,
                    step_ms,
                    tokens_used,
                    step_status,
                )

            # --- 3. conversations ---
            last_turn = await conn.fetchval(
                """
                SELECT COALESCE(MAX(turn_number), 0)
                FROM conversations
                WHERE session_id = $1
                """,
                state.session_id or "",
            )
            turn_number = (last_turn or 0) + 1

            # Match POST /api/query widget shape for history replay in the UI
            widget_type = (
                state.widget_spec.type if state.widget_spec else "data_table"
            )
            widget_obj = {
                "type": widget_type,
                "spec": state.widget_spec.model_dump(mode="json")
                if state.widget_spec
                else {},
                "payload": state.widget_payload.model_dump(mode="json")
                if state.widget_payload
                else {},
            }

            # Include resolved temporal so future turns can inherit it
            temporal_dict = None
            if state.enriched_context and state.enriched_context.resolved_temporal:
                temporal_dict = state.enriched_context.resolved_temporal.model_dump(
                    mode="json"
                )

            system_response = {
                "text": state.response_text,
                "widget_type": widget_type,
                "follow_up": state.follow_up,
                "temporal": temporal_dict,
                "widget": widget_obj,
                "insights": [i.model_dump(mode="json") for i in (state.insights or [])],
                "quality_summary": state.quality_report.model_dump(mode="json")
                if state.quality_report
                else {},
                "run_id": state.run_id,
                "duration_ms": duration_ms,
                "resolved_filters": (
                    state.enriched_context.resolved_filters
                    if state.enriched_context
                    else []
                ),
            }

            entities: list = []
            if state.enriched_context:
                entities = state.enriched_context.resolved_entities or []

            # intent is a nullable column in the conversations table
            intent: str | None = None
            if state.enriched_context:
                intent = state.enriched_context.resolved_intent or None

            await conn.execute(
                """
                INSERT INTO conversations
                    (session_id, user_id, turn_number, user_prompt,
                     system_response, intent, entities, created_at)
                VALUES ($1, $2, $3, $4, $5::jsonb, $6, $7::jsonb, $8)
                """,
                state.session_id or "",
                state.user_id,
                turn_number,
                state.prompt[:2000],
                json.dumps(system_response),
                intent,
                json.dumps(entities),
                _utcnow(),
            )

            # --- 4. security_events ---
            # severity column is NOT NULL in the schema — derive from error payload
            security_errors = [
                e for e in state.errors if e.get("type") == "security"
            ]
            for event in security_errors:
                # All validator-rejected SQL attempts are high-severity security events
                severity = event.get("severity", "high")
                await conn.execute(
                    """
                    INSERT INTO security_events
                        (run_id, user_id, event_type, severity, details,
                         ip_address, created_at)
                    VALUES ($1, $2, $3, $4, $5::jsonb, $6, $7)
                    """,
                    state.run_id,
                    state.user_id,
                    "sql_injection_attempt",
                    severity,
                    json.dumps(event),
                    None,  # ip_address populated by API middleware in production
                    _utcnow(),
                )

            logger.info(
                "audit_logged",
                run_id=state.run_id,
                status=status,
                agent_steps=len(state.agent_timings),
                turn_number=turn_number,
                security_events=len(security_errors),
                duration_ms=duration_ms,
            )

        finally:
            await conn.close()


# Module-level convenience for flow integration
_agent = AuditAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the Audit agent."""
    return await _agent.run(state)
