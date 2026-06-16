"""CrewAI Flow orchestration for the 15-step loan analytics pipeline."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone

import structlog
from crewai.flow.flow import Flow, listen, start

from backend.agents import (
    a01_nlu,
    a02_context,
    a03_schema,
    a04_planner,
    a05_sql_gen,
    a06_validator,
    a07_executor,
    a08_quality,
    a09_normalizer,
    a10_insight,
    a11_widget_select,
    a12_data_mapper,
    a13_render_prep,
    a14_audit,
    a15_response,
)
from backend.api.websocket.handler import manager
from backend.config import settings
from backend.flow.error_handler import classify_pipeline_result
from backend.flow.mismatch_guard import check_result_matches_intent
from backend.models.state import LoanState
from backend.services.schema_registry import get_discovered_schemas, discover_all_schemas

logger = structlog.get_logger()

# Agent name -> step number (1-indexed, 15 total)
_STEP_MAP: dict[str, int] = {
    "nlu": 1,
    "context": 2,
    "schema": 3,
    "planner": 4,
    "sql_gen": 5,
    "validator": 6,
    "executor": 7,
    "quality": 8,
    "normalizer": 9,
    "insight": 10,
    "widget_select": 11,
    "data_mapper": 12,
    "render_prep": 13,
    "response": 14,
    "audit": 15,
}

_SEQUENTIAL_AGENT_CHAIN: list[tuple[str, Callable[[LoanState], Awaitable[LoanState]]]] = [
    ("nlu", a01_nlu.run),
    ("context", a02_context.run),
    ("schema", a03_schema.run),
    ("planner", a04_planner.run),
    ("sql_gen", a05_sql_gen.run),
    ("validator", a06_validator.run),
    ("executor", a07_executor.run),
    ("quality", a08_quality.run),
    ("normalizer", a09_normalizer.run),
    ("insight", a10_insight.run),
    ("widget_select", a11_widget_select.run),
    ("data_mapper", a12_data_mapper.run),
    ("render_prep", a13_render_prep.run),
    ("response", a15_response.run),
    ("audit", a14_audit.run),
]


def _coerce_loan_state(candidate: object, fallback: LoanState) -> LoanState:
    """Normalize CrewAI flow state objects to LoanState for safe auditing/returns."""
    if isinstance(candidate, LoanState):
        return candidate

    if candidate is not None and hasattr(candidate, "model_dump"):
        try:
            return LoanState.model_validate(candidate.model_dump())
        except Exception:
            pass

    if isinstance(candidate, dict):
        try:
            return LoanState.model_validate(candidate)
        except Exception:
            pass

    return fallback


async def _run_agent_step(
    state: LoanState,
    *,
    session_id: str,
    name: str,
    agent_fn: Callable[[LoanState], Awaitable[LoanState]],
) -> LoanState:
    """Run one agent with timing/progress/error tracking outside CrewAI Flow."""
    step = _STEP_MAP.get(name, 0)
    try:
        await manager.send_progress(session_id, name, "running", step, 15)
    except Exception:
        pass

    start_time = time.monotonic()
    started_at = datetime.now(timezone.utc)
    try:
        result = await agent_fn(state)
        if name == "executor":
            check_result_matches_intent(result)

        duration_ms = int((time.monotonic() - start_time) * 1000)
        result.agent_timings.append(
            {
                "agent": name,
                "duration_ms": duration_ms,
                "status": "completed",
                "started_at": started_at,
                "completed_at": datetime.now(timezone.utc),
            }
        )
        logger.info("agent_completed", agent=name, duration_ms=duration_ms)

        try:
            await manager.send_progress(session_id, name, "completed", step, 15)
        except Exception:
            pass

        return result
    except Exception as exc:
        duration_ms = int((time.monotonic() - start_time) * 1000)
        state.agent_timings.append(
            {
                "agent": name,
                "duration_ms": duration_ms,
                "status": "failed",
                "error": str(exc),
                "started_at": started_at,
                "completed_at": datetime.now(timezone.utc),
            }
        )
        state.errors.append({"agent": name, "error": str(exc), "type": "agent_error"})
        logger.error("agent_failed", agent=name, error=str(exc))

        try:
            await manager.send_progress(session_id, name, "failed", step, 15)
        except Exception:
            pass
        raise


class LoanFlow(Flow[LoanState]):
    """Linear 15-step pipeline orchestrated with CrewAI Flow decorators."""

    _session_id: str = ""

    @start()
    async def step_01_nlu(self) -> LoanState:
        return await self._run_agent("nlu", a01_nlu.run, self.state)

    @listen(step_01_nlu)
    async def step_02_context(self) -> LoanState:
        return await self._run_agent("context", a02_context.run, self.state)

    @listen(step_02_context)
    async def step_03_schema(self) -> LoanState:
        return await self._run_agent("schema", a03_schema.run, self.state)

    @listen(step_03_schema)
    async def step_04_planner(self) -> LoanState:
        return await self._run_agent("planner", a04_planner.run, self.state)

    @listen(step_04_planner)
    async def step_05_sql_gen(self) -> LoanState:
        return await self._run_agent("sql_gen", a05_sql_gen.run, self.state)

    @listen(step_05_sql_gen)
    async def step_06_validator(self) -> LoanState:
        return await self._run_agent("validator", a06_validator.run, self.state)

    @listen(step_06_validator)
    async def step_07_executor(self) -> LoanState:
        state = await self._run_agent("executor", a07_executor.run, self.state)
        check_result_matches_intent(state)
        return state

    @listen(step_07_executor)
    async def step_08_quality(self) -> LoanState:
        return await self._run_agent("quality", a08_quality.run, self.state)

    @listen(step_08_quality)
    async def step_09_normalizer(self) -> LoanState:
        return await self._run_agent("normalizer", a09_normalizer.run, self.state)

    @listen(step_09_normalizer)
    async def step_10_insight(self) -> LoanState:
        return await self._run_agent("insight", a10_insight.run, self.state)

    @listen(step_10_insight)
    async def step_11_widget_select(self) -> LoanState:
        return await self._run_agent("widget_select", a11_widget_select.run, self.state)

    @listen(step_11_widget_select)
    async def step_12_data_mapper(self) -> LoanState:
        return await self._run_agent("data_mapper", a12_data_mapper.run, self.state)

    @listen(step_12_data_mapper)
    async def step_13_render_prep(self) -> LoanState:
        return await self._run_agent("render_prep", a13_render_prep.run, self.state)

    @listen(step_13_render_prep)
    async def step_14_response(self) -> LoanState:
        return await self._run_agent("response", a15_response.run, self.state)

    @listen(step_14_response)
    async def step_15_audit(self) -> LoanState:
        """Persist audit after response; must finish before HTTP returns so the next
        turn's Context fetch sees prior rows. Replaces fire-and-forget + duplicate
        finally-audit (race and double conversation inserts)."""
        return await self._run_agent("audit", a14_audit.run, self.state)

    async def _run_agent(
        self,
        name: str,
        agent_fn: Callable[[LoanState], Awaitable[LoanState]],
        state: LoanState,
    ) -> LoanState:
        """Wrap each agent with timing capture, logging, progress events, and error recording."""
        step = _STEP_MAP.get(name, 0)

        # Progress: running
        try:
            await manager.send_progress(self._session_id, name, "running", step, 15)
        except Exception:
            pass

        start_time = time.monotonic()
        started_at = datetime.now(timezone.utc)
        try:
            result = await agent_fn(state)
            duration_ms = int((time.monotonic() - start_time) * 1000)
            state.agent_timings.append(
                {
                    "agent": name,
                    "duration_ms": duration_ms,
                    "status": "completed",
                    "started_at": started_at,
                    "completed_at": datetime.now(timezone.utc),
                }
            )
            logger.info("agent_completed", agent=name, duration_ms=duration_ms)

            # Progress: completed
            try:
                await manager.send_progress(self._session_id, name, "completed", step, 15)
            except Exception:
                pass

            return result
        except Exception as exc:
            duration_ms = int((time.monotonic() - start_time) * 1000)
            state.agent_timings.append(
                {
                    "agent": name,
                    "duration_ms": duration_ms,
                    "status": "failed",
                    "error": str(exc),
                    "started_at": started_at,
                    "completed_at": datetime.now(timezone.utc),
                }
            )
            state.errors.append({"agent": name, "error": str(exc), "type": "agent_error"})
            logger.error("agent_failed", agent=name, error=str(exc))

            # Progress: failed
            try:
                await manager.send_progress(self._session_id, name, "failed", step, 15)
            except Exception:
                pass

            raise


def _build_retry_state(original: LoanState, status: str) -> LoanState:
    """Create a fresh LoanState for retry, preserving identity and adding context."""
    retry = LoanState(
        session_id=original.session_id,
        user_id=original.user_id,
        user_role=original.user_role,
        branch_id=original.branch_id,
        prompt=original.prompt,
        attempt_number=original.attempt_number + 1,
        started_at=original.started_at,
    )
    retry.errors.append({
        "agent": "retry",
        "type": "retry_context",
        "severity": "info",
        "message": f"Retry after {status}, attempt {retry.attempt_number}",
        "prior_run_id": original.run_id,
    })
    return retry


async def _execute_pipeline(state: LoanState) -> LoanState:
    """Run the full 15-agent pipeline once, returning the final state."""
    use_inputs_fallback = False
    kickoff_output: object | None = None
    flow = LoanFlow()
    flow._session_id = state.session_id

    try:
        flow.state = state
    except AttributeError:
        use_inputs_fallback = True

    if use_inputs_fallback:
        logger.warning(
            "pipeline_read_only_state_fallback",
            run_id=state.run_id,
            detail="Using deterministic sequential runner because Flow.state is read-only",
        )
        working_state = state
        try:
            for name, agent_fn in _SEQUENTIAL_AGENT_CHAIN:
                working_state = await _run_agent_step(
                    working_state,
                    session_id=state.session_id,
                    name=name,
                    agent_fn=agent_fn,
                )
            kickoff_output = working_state
        except Exception as exc:
            logger.error(
                "pipeline_failed", run_id=state.run_id, error=str(exc),
                exc_info=True,
            )
            working_state.errors.append({
                "agent": "flow", "error": str(exc), "type": "agent_error",
            })
            kickoff_output = working_state
    else:
        try:
            kickoff_output = await flow.kickoff_async()
        except Exception as exc:
            logger.error(
                "pipeline_failed", run_id=state.run_id, error=str(exc),
                exc_info=True,
            )
            state.errors.append({
                "agent": "flow", "error": str(exc), "type": "agent_error",
            })

    # Ensure audit persists even if step 15 didn't run
    try:
        effective_state = _coerce_loan_state(
            kickoff_output,
            _coerce_loan_state(getattr(flow, "state", None), state),
        )
        audited = any(
            t.get("agent") == "audit" and t.get("status") == "completed"
            for t in (effective_state.agent_timings or [])
        )
        if not audited:
            await a14_audit.run(effective_state)
    except Exception:
        pass

    return _coerce_loan_state(
        kickoff_output,
        _coerce_loan_state(getattr(flow, "state", None), state),
    )


async def run_pipeline(
    prompt: str,
    session_id: str | None = None,
    user_id: int = 1,
    user_role: str = "admin",
    branch_id: int | None = None,
) -> LoanState:
    """Build initial LoanState, run LoanFlow, and return final state."""
    if not get_discovered_schemas():
        await discover_all_schemas()

    state = LoanState(
        session_id=session_id or str(uuid.uuid4()),
        user_id=user_id,
        user_role=user_role,
        branch_id=branch_id,
        prompt=prompt,
    )

    logger.info(
        "pipeline_started",
        run_id=state.run_id,
        session_id=state.session_id,
        user_role=user_role,
        prompt_length=len(prompt),
        attempt_number=state.attempt_number,
    )

    final_state = await _execute_pipeline(state)

    # --- Auto-retry on empty result only ---
    if settings.enable_auto_retry:
        status = classify_pipeline_result(final_state)
        if (
            status == "empty_result"
            and final_state.attempt_number < (settings.max_pipeline_retries + 1)
        ):
            logger.info(
                "pipeline_retry_triggered",
                run_id=final_state.run_id,
                status=status,
                attempt=final_state.attempt_number,
            )
            retry_state = _build_retry_state(final_state, status)
            final_state = await _execute_pipeline(retry_state)

    logger.info(
        "pipeline_completed",
        run_id=final_state.run_id,
        total_tokens=final_state.total_tokens,
        render_ready=final_state.render_ready,
        errors=len(final_state.errors),
        attempt_number=final_state.attempt_number,
    )
    return final_state

