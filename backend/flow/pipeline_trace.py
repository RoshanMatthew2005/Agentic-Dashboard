"""Verbose pipeline runner that logs per-agent input/output and writes markdown traces."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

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
from backend.models.state import LoanState


@dataclass(frozen=True)
class AgentStep:
    key: str
    label: str
    runner: Callable[[LoanState], Awaitable[LoanState]]


AGENT_STEPS: list[AgentStep] = [
    AgentStep("01", "a01_nlu", a01_nlu.run),
    AgentStep("02", "a02_context", a02_context.run),
    AgentStep("03", "a03_schema", a03_schema.run),
    AgentStep("04", "a04_planner", a04_planner.run),
    AgentStep("05", "a05_sql_gen", a05_sql_gen.run),
    AgentStep("06", "a06_validator", a06_validator.run),
    AgentStep("07", "a07_executor", a07_executor.run),
    AgentStep("08", "a08_quality", a08_quality.run),
    AgentStep("09", "a09_normalizer", a09_normalizer.run),
    AgentStep("10", "a10_insight", a10_insight.run),
    AgentStep("11", "a11_widget_select", a11_widget_select.run),
    AgentStep("12", "a12_data_mapper", a12_data_mapper.run),
    AgentStep("13", "a13_render_prep", a13_render_prep.run),
    AgentStep("14", "a14_audit", a14_audit.run),
    AgentStep("15", "a15_response", a15_response.run),
]


def _json_dump(payload: dict) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=True)


def _render_terminal_step(
    step: AgentStep,
    status: str,
    duration_ms: int,
    input_snapshot: dict,
    output_snapshot: dict,
    error: str | None,
) -> None:
    print("\n" + "=" * 96)
    print(f"PIPELINE TRACE | AGENT {step.key} | {step.label} | status={status} | {duration_ms}ms")
    print("=" * 96)
    print("INPUT (LoanState before agent):")
    print(_json_dump(input_snapshot))
    print("-" * 96)
    print("OUTPUT (LoanState after agent):")
    print(_json_dump(output_snapshot))
    if error:
        print("-" * 96)
        print(f"ERROR: {error}")


def _build_markdown(
    state: LoanState,
    prompt: str,
    user_id: int,
    user_role: str,
    branch_id: int | None,
    trace_steps: list[dict],
) -> str:
    lines: list[str] = []
    lines.append("# Pipeline Trace Report")
    lines.append("")
    lines.append("## Run Metadata")
    lines.append("")
    lines.append(f"- run_id: `{state.run_id}`")
    lines.append(f"- session_id: `{state.session_id}`")
    lines.append(f"- prompt: `{prompt}`")
    lines.append(f"- user_id: `{user_id}`")
    lines.append(f"- user_role: `{user_role}`")
    lines.append(f"- branch_id: `{branch_id}`")
    lines.append(f"- generated_at_utc: `{datetime.now(timezone.utc).isoformat()}`")
    lines.append("")
    lines.append("## Agent Input/Output Trace")
    lines.append("")

    for step in trace_steps:
        lines.append(f"### Agent {step['agent_key']} - {step['agent_label']}")
        lines.append("")
        lines.append(f"- status: `{step['status']}`")
        lines.append(f"- duration_ms: `{step['duration_ms']}`")
        if step.get("error"):
            lines.append(f"- error: `{step['error']}`")
        lines.append("")
        lines.append("#### Input")
        lines.append("")
        lines.append("```json")
        lines.append(_json_dump(step["input"]))
        lines.append("```")
        lines.append("")
        lines.append("#### Output")
        lines.append("")
        lines.append("```json")
        lines.append(_json_dump(step["output"]))
        lines.append("```")
        lines.append("")

    lines.append("## Final State")
    lines.append("")
    lines.append("```json")
    lines.append(_json_dump(state.model_dump(mode="json")))
    lines.append("```")
    lines.append("")
    return "\n".join(lines)


def _write_trace_markdown(state: LoanState, content: str) -> str:
    repo_root = Path(__file__).resolve().parents[2]
    out_dir = repo_root / "docs" / "pipeline_traces"
    out_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    short_run = state.run_id[:8] if state.run_id else str(uuid.uuid4())[:8]
    out_file = out_dir / f"pipeline_trace_{timestamp}_{short_run}.md"
    out_file.write_text(content, encoding="utf-8")
    return str(out_file)


async def run_pipeline_with_trace(
    prompt: str,
    session_id: str | None = None,
    user_id: int = 1,
    user_role: str = "admin",
    branch_id: int | None = None,
) -> tuple[LoanState, str]:
    """
    Run the full pipeline with verbose per-agent tracing.

    Returns:
        (final_state, markdown_file_path)
    """
    state = LoanState(
        session_id=session_id or str(uuid.uuid4()),
        user_id=user_id,
        user_role=user_role,
        branch_id=branch_id,
        prompt=prompt,
    )

    trace_steps: list[dict] = []
    for step in AGENT_STEPS:
        input_snapshot = state.model_dump(mode="json")
        start = time.monotonic()
        started_at = datetime.now(timezone.utc)
        status = "completed"
        error_text: str | None = None

        try:
            state = await step.runner(state)
        except Exception as exc:
            status = "failed"
            error_text = str(exc)
            state.errors.append({"agent": step.label, "error": error_text, "type": "agent_error"})

        duration_ms = int((time.monotonic() - start) * 1000)
        state.agent_timings.append(
            {
                "agent": step.label,
                "duration_ms": duration_ms,
                "status": status,
                "started_at": started_at,
                "completed_at": datetime.now(timezone.utc),
                "error": error_text,
            }
        )

        output_snapshot = state.model_dump(mode="json")
        _render_terminal_step(
            step=step,
            status=status,
            duration_ms=duration_ms,
            input_snapshot=input_snapshot,
            output_snapshot=output_snapshot,
            error=error_text,
        )

        trace_steps.append(
            {
                "agent_key": step.key,
                "agent_label": step.label,
                "status": status,
                "duration_ms": duration_ms,
                "error": error_text,
                "input": input_snapshot,
                "output": output_snapshot,
            }
        )

        if status == "failed":
            break

    markdown = _build_markdown(
        state=state,
        prompt=prompt,
        user_id=user_id,
        user_role=user_role,
        branch_id=branch_id,
        trace_steps=trace_steps,
    )
    markdown_path = _write_trace_markdown(state, markdown)
    return state, markdown_path
