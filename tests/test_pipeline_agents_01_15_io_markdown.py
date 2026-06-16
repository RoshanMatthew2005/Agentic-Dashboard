"""
Integration test: run Agents 01-15 on one schema-grounded prompt and write a markdown
report of every agent's INPUT and OUTPUT (LoanState fields).

Requires: Docker Compose (Postgres x4 + Redis), optional LLM API key for agents that call
the model (01, 02, 04, 05, 10, 15). Without a key, some agents fall back; the run still
produces a report.

Generate / refresh the doc (from repo root):

    .venv\\Scripts\\python.exe tests\\test_pipeline_agents_01_15_io_markdown.py

Or with pytest:

    pytest tests/test_pipeline_agents_01_15_io_markdown.py -k markdown --asyncio-mode=auto
"""

from __future__ import annotations

import asyncio
import json
import sys
import textwrap
import time
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable

import pytest

# Repo root on path
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from backend.models.state import LoanState  # noqa: E402

# ---------------------------------------------------------------------------
# Prompt: single simple question aligned with seeded operations.loan_applications
# (GROUP BY product_type -> 5 rows; admin has no row-level filter).
# ---------------------------------------------------------------------------

SIMPLE_PROMPT = "How many loan applications are there for each product type?"

DEFAULT_SCENARIO = {
    "prompt": SIMPLE_PROMPT,
    "user_role": "admin",
    "user_id": 5,
    "branch_id": None,
    "session_id": "pipeline-io-md-001",
}

DEFAULT_OUTPUT_MD = _ROOT / "docs" / "PIPELINE_AGENTS_01_15_IO.md"


def _json_default(obj: Any) -> Any:
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Object of type {type(obj).__name__} is not JSON serializable")


def _to_json(data: Any, indent: int = 2) -> str:
    return json.dumps(data, indent=indent, default=_json_default, ensure_ascii=False)


def _md_table(columns: list[str], rows: list[dict[str, Any]], max_rows: int = 30) -> str:
    if not rows:
        return "_empty_\n"
    show = rows[:max_rows]
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    header = "| " + " | ".join(esc(c) for c in columns) + " |"
    sep = "| " + " | ".join("---" for _ in columns) + " |"
    lines = [header, sep]
    for r in show:
        lines.append("| " + " | ".join(esc(r.get(c, "")) for c in columns) + " |")
    if len(rows) > max_rows:
        lines.append(f"\n_Showing {max_rows} of {len(rows)} rows._")
    return "\n".join(lines) + "\n"


def _truncate_block(text: str, limit: int = 24000) -> str:
    if len(text) <= limit:
        return text
    return text[: limit - 80] + "\n\n… _truncated for file size._\n"


class MdReport:
    def __init__(self) -> None:
        self._lines: list[str] = []

    def line(self, s: str = "") -> None:
        self._lines.append(s)

    def h1(self, s: str) -> None:
        self.line(f"# {s}")
        self.line()

    def h2(self, s: str) -> None:
        self.line(f"## {s}")
        self.line()

    def h3(self, s: str) -> None:
        self.line(f"### {s}")
        self.line()

    def bullet(self, key: str, value: Any) -> None:
        v = value if value not in (None, [], {}, "") else "_(none)_"
        self.line(f"- **{key}:** {v}")

    def fenced_json(self, label: str, data: Any) -> None:
        self.line(f"**{label}**")
        self.line()
        raw = _to_json(data)
        self.line("```json")
        self.line(_truncate_block(raw))
        self.line("```")
        self.line()

    def fenced_text(self, label: str, text: str) -> None:
        self.line(f"**{label}**")
        self.line()
        self.line("```")
        self.line(_truncate_block(text.strip()))
        self.line("```")
        self.line()

    def text(self, s: str) -> None:
        self.line(s)
        self.line()

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(self._lines).strip() + "\n", encoding="utf-8")


# --- INPUT section builders (per agent) ---

def _in_nlu(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT")
    md.bullet("prompt", state.prompt)
    md.bullet("session_id", state.session_id)
    md.bullet("user_role", state.user_role)
    md.bullet("branch_id", state.branch_id)
    md.bullet("user_id", state.user_id)


def _in_context(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 01 NLU)")
    nlu = state.nlu
    if nlu:
        md.fenced_json("state.nlu (full)", nlu.model_dump(mode="json"))
    else:
        md.text("_state.nlu is None_")


def _in_schema(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 02 Context)")
    ctx = state.enriched_context
    if ctx:
        md.fenced_json("state.enriched_context (full)", ctx.model_dump(mode="json"))
    elif state.nlu:
        md.fenced_json("fallback: state.nlu.entities", [e for e in state.nlu.entities])
    else:
        md.text("_No enriched context or NLU_")


def _in_planner(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 03 Schema)")
    if state.enriched_context:
        md.fenced_json("enriched_context (subset)", state.enriched_context.model_dump(mode="json"))
    if state.schema_info:
        md.fenced_json("state.schema_info (full)", state.schema_info.model_dump(mode="json"))
    else:
        md.text("_state.schema_info is None_")


def _in_sqlgen(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 04 Planner)")
    if state.query_plan:
        md.fenced_json("state.query_plan (full)", state.query_plan.model_dump(mode="json"))
    else:
        md.text("_state.query_plan is None_")


def _in_validator(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 05 SQL Generator)")
    md.bullet("user_role", state.user_role)
    md.bullet("user_id", state.user_id)
    md.bullet("branch_id", state.branch_id)
    md.fenced_json("state.generated_sql", [g.model_dump(mode="json") for g in state.generated_sql])


def _in_executor(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 06 Validator)")
    md.fenced_json("state.validated_sql", [v.model_dump(mode="json") for v in state.validated_sql])


def _in_quality(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 07 Executor)")
    md.fenced_json(
        "state.raw_results (columns, row_count, from_cache; rows truncated to 20 each)",
        [
            {
                "subquery_id": r.subquery_id,
                "db": r.db,
                "columns": r.columns,
                "row_count": r.row_count,
                "execution_time_ms": r.execution_time_ms,
                "from_cache": r.from_cache,
                "rows": r.rows[:20],
            }
            for r in state.raw_results
        ],
    )


def _in_normalizer(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 08 Quality)")
    if state.quality_report:
        md.fenced_json("state.quality_report (full)", state.quality_report.model_dump(mode="json"))
    md.bullet("len(state.cleaned_data)", len(state.cleaned_data))
    if state.query_plan:
        md.bullet("merge_strategy", state.query_plan.merge_strategy)
        md.bullet("merge_key", state.query_plan.merge_key)
    if state.enriched_context:
        md.bullet("resolved_group_by", state.enriched_context.resolved_group_by)


def _in_insight(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 09 Normalizer)")
    if state.data_metadata:
        md.fenced_json("state.data_metadata (full)", state.data_metadata.model_dump(mode="json"))
    md.bullet("normalized_data row count", len(state.normalized_data))
    md.bullet("prompt", state.prompt)


def _in_widget_select(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 10 Insights)")
    md.bullet("normalized_data rows", len(state.normalized_data))
    md.bullet("insights count", len(state.insights))
    if state.data_metadata:
        md.fenced_json("state.data_metadata (full)", state.data_metadata.model_dump(mode="json"))
    if state.quality_report:
        md.bullet("overall_quality", state.quality_report.overall_quality)
    if state.enriched_context:
        md.bullet("resolved_intent", state.enriched_context.resolved_intent)


def _in_data_mapper(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 11 Widget Selector)")
    if state.widget_spec:
        md.fenced_json("state.widget_spec (full)", state.widget_spec.model_dump(mode="json"))
    else:
        md.text("_state.widget_spec is None_")
    md.bullet("normalized_data rows", len(state.normalized_data))


def _in_render_prep(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 12 Data Mapper)")
    if state.widget_payload:
        md.fenced_json("state.widget_payload (full)", state.widget_payload.model_dump(mode="json"))
    else:
        md.text("_state.widget_payload is None_")
    md.bullet("render_ready (before)", state.render_ready)


def _in_audit(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 13 Render Prep)")
    md.bullet("run_id", state.run_id)
    md.bullet("session_id", state.session_id)
    md.bullet("user_id / role / branch_id", f"{state.user_id} / {state.user_role} / {state.branch_id}")
    md.bullet("render_ready", state.render_ready)
    md.bullet("total_tokens", state.total_tokens)
    md.fenced_json("state.errors", state.errors)
    md.fenced_json("state.agent_timings", state.agent_timings)


def _in_response(md: MdReport, state: LoanState) -> None:
    md.h3("INPUT (from Agent 14 Audit + prior state)")
    md.bullet("prompt", state.prompt)
    md.bullet("normalized_data rows", len(state.normalized_data))
    md.bullet("errors count", len(state.errors))
    if state.widget_payload:
        md.bullet("widget_type", state.widget_payload.widget_type)
    if state.insights:
        md.fenced_json("state.insights", [i.model_dump(mode="json") for i in state.insights])


# --- OUTPUT section builders ---

def _out_nlu(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    if state.nlu:
        md.fenced_json("state.nlu (full)", state.nlu.model_dump(mode="json"))
    else:
        md.text("_state.nlu is None_")


def _out_context(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    if state.enriched_context:
        md.fenced_json("state.enriched_context (full)", state.enriched_context.model_dump(mode="json"))
    else:
        md.text("_state.enriched_context is None_")


def _out_schema(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    if state.schema_info:
        md.fenced_json("state.schema_info (full)", state.schema_info.model_dump(mode="json"))
    else:
        md.text("_state.schema_info is None_")


def _out_plan(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    if state.query_plan:
        md.fenced_json("state.query_plan (full)", state.query_plan.model_dump(mode="json"))
    else:
        md.text("_state.query_plan is None_")


def _out_sql(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    md.fenced_json("state.generated_sql", [g.model_dump(mode="json") for g in state.generated_sql])


def _out_validated(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    md.fenced_json("state.validated_sql", [v.model_dump(mode="json") for v in state.validated_sql])
    errs = [e for e in state.errors if e.get("agent") == "validator"]
    if errs:
        md.fenced_json("validator-related state.errors", errs)


def _out_results(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    for qr in state.raw_results:
        md.line(f"#### Subquery `{qr.subquery_id}` ({qr.db})")
        md.line()
        md.bullet("row_count", qr.row_count)
        md.bullet("from_cache", qr.from_cache)
        md.bullet("execution_time_ms", qr.execution_time_ms)
        if qr.columns and qr.rows:
            md.line(_md_table(qr.columns, qr.rows))
        md.line()


def _out_quality(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    if state.quality_report:
        md.fenced_json("state.quality_report", state.quality_report.model_dump(mode="json"))
    md.bullet("len(state.cleaned_data)", len(state.cleaned_data))
    if state.cleaned_data:
        keys = [k for k in state.cleaned_data[0].keys() if not str(k).startswith("_")]
        md.line("Sample `cleaned_data` (first 8 rows):")
        md.line()
        md.line(_md_table(keys, state.cleaned_data, max_rows=8))


def _out_normalizer(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    if state.data_metadata:
        md.fenced_json("state.data_metadata", state.data_metadata.model_dump(mode="json"))
    md.bullet("normalized_data rows", len(state.normalized_data))
    if state.normalized_data:
        keys = [k for k in state.normalized_data[0].keys() if not str(k).startswith("_")]
        md.line(_md_table(keys, state.normalized_data, max_rows=15))


def _out_insight(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    md.fenced_json("state.insights", [i.model_dump(mode="json") for i in state.insights])


def _out_widget_select(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    if state.widget_spec:
        md.fenced_json("state.widget_spec", state.widget_spec.model_dump(mode="json"))
    else:
        md.text("_state.widget_spec is None_")


def _out_data_mapper(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    if state.widget_payload:
        md.fenced_json("state.widget_payload", state.widget_payload.model_dump(mode="json"))
    else:
        md.text("_state.widget_payload is None_")


def _out_render_prep(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    md.bullet("state.render_ready", state.render_ready)
    if state.widget_payload:
        md.fenced_json("state.widget_payload (after prep)", state.widget_payload.model_dump(mode="json"))


def _out_audit(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    md.text(
        "No fields on `LoanState` are mutated. Side effects: inserts into **audit_db** "
        "(`pipeline_runs`, `agent_steps`, `conversations`, `security_events`) when the DB is reachable."
    )
    md.fenced_json("state (unchanged snapshot)", {"errors": state.errors, "agent_timings": state.agent_timings})


def _out_response(md: MdReport, state: LoanState) -> None:
    md.h3("OUTPUT")
    md.bullet("state.response_text", "_(see block below)_" if state.response_text else "_(empty)_")
    md.bullet("state.follow_up", state.follow_up or "_(empty)_")
    if state.response_text:
        md.fenced_text("response_text", state.response_text)


AGENT_DEFS: list[dict[str, Any]] = [
    {
        "number": "01",
        "name": "NLU (Natural Language Understanding)",
        "purpose": "Parse the user prompt into structured intent, entities, temporal, filters",
        "module": "a01_nlu",
        "in_fn": _in_nlu,
        "out_fn": _out_nlu,
    },
    {
        "number": "02",
        "name": "Context Enrichment",
        "purpose": "Resolve pronouns, temporal inheritance, role-based filters",
        "module": "a02_context",
        "in_fn": _in_context,
        "out_fn": _out_context,
    },
    {
        "number": "03",
        "name": "Schema Registry",
        "purpose": "Resolve entities to DB tables and column metadata",
        "module": "a03_schema",
        "in_fn": _in_schema,
        "out_fn": _out_schema,
    },
    {
        "number": "04",
        "name": "Query Planner",
        "purpose": "Build QueryExecutionPlan (subqueries, merge strategy)",
        "module": "a04_planner",
        "in_fn": _in_planner,
        "out_fn": _out_plan,
    },
    {
        "number": "05",
        "name": "SQL Generator",
        "purpose": "Generate parameterized SQL per subquery",
        "module": "a05_sql_gen",
        "in_fn": _in_sqlgen,
        "out_fn": _out_sql,
    },
    {
        "number": "06",
        "name": "SQL Validator",
        "purpose": "Security scan, RBAC, row filters, LIMIT",
        "module": "a06_validator",
        "in_fn": _in_validator,
        "out_fn": _out_validated,
    },
    {
        "number": "07",
        "name": "DB Executor",
        "purpose": "Execute SQL, cache, parallel groups",
        "module": "a07_executor",
        "in_fn": _in_executor,
        "out_fn": _out_results,
    },
    {
        "number": "08",
        "name": "Data Quality",
        "purpose": "Nulls, outliers, imputation, consistency, grade",
        "module": "a08_quality",
        "in_fn": _in_quality,
        "out_fn": _out_quality,
    },
    {
        "number": "09",
        "name": "Normalizer",
        "purpose": "Merge strategy, types, labels, DataMetadata, sort",
        "module": "a09_normalizer",
        "in_fn": _in_normalizer,
        "out_fn": _out_normalizer,
    },
    {
        "number": "10",
        "name": "Insight Generator",
        "purpose": "LLM insight cards from normalized data",
        "module": "a10_insight",
        "in_fn": _in_insight,
        "out_fn": _out_insight,
    },
    {
        "number": "11",
        "name": "Widget Selector",
        "purpose": "Choose widget type from intent + data shape",
        "module": "a11_widget_select",
        "in_fn": _in_widget_select,
        "out_fn": _out_widget_select,
    },
    {
        "number": "12",
        "name": "Data Mapper",
        "purpose": "Map rows + metadata to WidgetPayload props",
        "module": "a12_data_mapper",
        "in_fn": _in_data_mapper,
        "out_fn": _out_data_mapper,
    },
    {
        "number": "13",
        "name": "Render Prep",
        "purpose": "Validate props, empty states, fallbacks",
        "module": "a13_render_prep",
        "in_fn": _in_render_prep,
        "out_fn": _out_render_prep,
    },
    {
        "number": "14",
        "name": "Audit Logger",
        "purpose": "Persist run, steps, conversation, security events to audit_db",
        "module": "a14_audit",
        "in_fn": _in_audit,
        "out_fn": _out_audit,
    },
    {
        "number": "15",
        "name": "Response Composer",
        "purpose": "Natural language answer + follow-up",
        "module": "a15_response",
        "in_fn": _in_response,
        "out_fn": _out_response,
    },
]


async def generate_pipeline_io_markdown(
    scenario: dict[str, Any] | None = None,
    output_path: Path | None = None,
) -> LoanState:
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
    from backend.services.cache import close_redis, init_redis

    scenario = scenario or DEFAULT_SCENARIO
    output_path = output_path or DEFAULT_OUTPUT_MD

    redis_ok = False
    try:
        await init_redis()
        redis_ok = True
    except Exception:
        await close_redis()
        import backend.services.cache as _cache_mod

        _cache_mod.redis_client = None

    MODULE_MAP = {
        "a01_nlu": a01_nlu,
        "a02_context": a02_context,
        "a03_schema": a03_schema,
        "a04_planner": a04_planner,
        "a05_sql_gen": a05_sql_gen,
        "a06_validator": a06_validator,
        "a07_executor": a07_executor,
        "a08_quality": a08_quality,
        "a09_normalizer": a09_normalizer,
        "a10_insight": a10_insight,
        "a11_widget_select": a11_widget_select,
        "a12_data_mapper": a12_data_mapper,
        "a13_render_prep": a13_render_prep,
        "a14_audit": a14_audit,
        "a15_response": a15_response,
    }

    state = LoanState(
        prompt=scenario["prompt"],
        session_id=scenario["session_id"],
        user_id=scenario["user_id"],
        user_role=scenario["user_role"],
        branch_id=scenario["branch_id"],
    )

    md = MdReport()
    md.h1("Pipeline IO report: Agents 01-15")
    md.text(
        "Single prompt run through the full stack. "
        "Each section lists **INPUT** (what the agent reads from `LoanState` before it runs) "
        "and **OUTPUT** (what it writes back). "
        "JSON blocks are `model_dump(mode='json')` where applicable."
    )
    md.h2("Scenario")
    md.bullet(
        "Redis",
        "connected" if redis_ok else "unavailable (schema cache + query cache skipped)",
    )
    md.bullet("Prompt", scenario["prompt"])
    md.bullet("Rationale", "Uses `operations.loan_applications.product_type` (seed has 5 product types).")
    md.bullet("Role", scenario["user_role"])
    md.bullet("user_id / branch_id", f"{scenario['user_id']} / {scenario['branch_id']}")
    md.bullet("session_id", scenario["session_id"])
    md.line()

    timings: list[tuple[str, float]] = []

    for agent_def in AGENT_DEFS:
        num = agent_def["number"]
        md.h2(f"Agent {num} - {agent_def['name']}")
        md.text(f"_{agent_def['purpose']}_")

        agent_def["in_fn"](md, state)

        module = MODULE_MAP[agent_def["module"]]
        t0 = time.perf_counter()
        try:
            state = await module.run(state)
            elapsed = time.perf_counter() - t0
        except Exception as exc:
            elapsed = time.perf_counter() - t0
            md.h3("RUN ERROR")
            md.fenced_text("exception", f"{type(exc).__name__}: {exc}")
            md.text(f"_Stopped after Agent {num} ({elapsed:.2f}s)._")
            break

        timings.append((f"Agent {num}", elapsed))
        agent_def["out_fn"](md, state)
        md.line(f"_Elapsed: {elapsed:.3f}s | cumulative tokens: {state.total_tokens}_")
        md.line()

    md.h2("Run summary")
    for name, sec in timings:
        md.bullet(name, f"{sec:.3f}s")
    md.bullet("Final total_tokens", state.total_tokens)
    md.bullet("validated_sql count", len(state.validated_sql))
    md.bullet("raw_results row_count sum", sum(r.row_count for r in state.raw_results))
    md.bullet("normalized_data rows", len(state.normalized_data))
    md.bullet("render_ready", state.render_ready)
    md.bullet("errors", len(state.errors))

    md.write(output_path)
    return state


@pytest.mark.asyncio
async def test_generate_pipeline_io_markdown_file() -> None:
    """Writes `docs/PIPELINE_AGENTS_01_15_IO.md` when services are up."""
    path = DEFAULT_OUTPUT_MD
    state = await generate_pipeline_io_markdown(output_path=path)
    assert path.is_file()
    assert path.stat().st_size > 500
    # Successful path should at least reach response text or empty-data guard
    assert state.nlu is not None


def main() -> None:
    asyncio.run(generate_pipeline_io_markdown())


if __name__ == "__main__":
    main()
