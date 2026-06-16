"""
End-to-end pipeline test: Agents 01-10

Clearly shows what each agent RECEIVES as input and what it PRODUCES
as output, in a human-readable format.

Scenarios are aligned with the canonical seed data in ``backend/db/seeds/``:

- **operations**: 300 ``loan_applications`` (LA-2025-00001 … 00300), 200
  ``disbursements``, 300 ``operations_metrics``. Timestamps use
  ``random_date_in_2025()`` (Q3–Q4 weighted); ``disbursed_at`` is always in
  **2025**. ``branch_id`` and ``officer_id`` are drawn from 1..5.
- **risk**: 300 ``risk_assessments`` (same application IDs), 20 ``defaults``,
  300 ``portfolio_risk`` rows with ``snapshot_date`` = first of month
  **Jan–Dec 2025** per branch/product.
- **leads**: 500 ``leads`` (~1734 ``lead_interactions``); telecaller RBAC is
  **leads-only** — any operations/risk prompt must fail validation.

Prompts use explicit **2025** (or no date filter) so Agent 05 does not emit
stale 2023 bounds that return empty result sets against the seed.

Usage (from project root):
    docker compose up -d
    .venv\\Scripts\\python.exe scripts\\test_pipeline.py

    # Run a single custom query:
    .venv\\Scripts\\python.exe scripts\\test_pipeline.py --prompt "your query here" --role manager

    Available roles: telecaller, loan_officer, manager, auditor, admin
"""

import argparse
import asyncio
import sys
import textwrap
import time
from pathlib import Path

# ── project root on sys.path ──────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.models.state import LoanState  # noqa: E402

# ── display constants ──────────────────────────────────────────────────────────
W = 72          # total width
COL = 22        # key column width


# ── low-level print helpers ───────────────────────────────────────────────────

def _line(char: str = "-") -> None:
    print(char * W)

def _blank() -> None:
    print()

def _label(text: str) -> None:
    """Print a section label like  >> INPUT  or  >> OUTPUT"""
    print(f"\n  >> {text}")
    print(f"  {'.' * (W - 5)}")

def _row(key: str, value, indent: int = 4) -> None:
    """Print one key-value row, wrapping long values."""
    pad = " " * indent
    key_str = f"{key:<{COL}}"
    val_str = str(value) if value not in (None, [], {}, "") else "(none)"
    # Wrap value if very long
    if len(val_str) > (W - indent - COL - 3):
        val_str = textwrap.shorten(val_str, W - indent - COL - 3)
    print(f"{pad}{key_str}: {val_str}")

def _subrow(text: str, indent: int = 8) -> None:
    pad = " " * indent
    print(f"{pad}{text}")

def _ok(msg: str) -> None:
    print(f"\n  [OK]   {msg}")

def _warn(msg: str) -> None:
    print(f"\n  [WARN] {msg}")

def _fail(msg: str) -> None:
    print(f"\n  [FAIL] {msg}")

def _status(label: str, elapsed: float, tokens: int) -> None:
    print(f"\n  Status  : completed in {elapsed:.2f}s")
    print(f"  Tokens  : {tokens} (cumulative)")


# ── agent header ──────────────────────────────────────────────────────────────

def _agent_header(number: str, name: str, purpose: str) -> None:
    _blank()
    _line("=")
    print(f"  AGENT {number} - {name}")
    print(f"  Purpose : {purpose}")
    _line("=")


# ── per-agent INPUT printers ──────────────────────────────────────────────────

def _in_nlu(state: LoanState) -> None:
    _label("INPUT")
    _row("prompt",    state.prompt)
    _row("session_id",state.session_id)
    _row("user_role", state.user_role)
    _row("branch_id", state.branch_id)

def _in_context(state: LoanState) -> None:
    _label("INPUT  (from Agent 01 NLU)")
    nlu = state.nlu
    if nlu:
        _row("intent",    nlu.intent)
        _row("entities",  [e["value"] for e in nlu.entities])
        _row("temporal",  nlu.temporal)
        _row("filters",   nlu.filters)
        _row("confidence",nlu.confidence)
    _row("user_role",  state.user_role)
    _row("user_id",    state.user_id)
    _row("branch_id",  state.branch_id)
    _row("session_id", state.session_id)

def _in_schema(state: LoanState) -> None:
    _label("INPUT  (from Agent 02 Context)")
    ctx = state.enriched_context
    if ctx:
        _row("resolved_intent",  ctx.resolved_intent)
        _row("resolved_entities",[e["value"] for e in ctx.resolved_entities])
        _row("resolved_temporal",ctx.resolved_temporal)
    else:
        _subrow("(no enriched context - falling back to NLU entities)")
        if state.nlu:
            _row("nlu.entities", [e["value"] for e in state.nlu.entities])

def _in_planner(state: LoanState) -> None:
    _label("INPUT  (from Agent 03 Schema)")
    ctx = state.enriched_context
    if ctx:
        _row("intent",     ctx.resolved_intent)
        _row("entities",   [e["value"] for e in ctx.resolved_entities])
        _row("temporal",   ctx.resolved_temporal)
        _row("filters",    ctx.resolved_filters)
    si = state.schema_info
    if si:
        tables = [f"{t.db}.{t.table}" for t in si.relevant_tables]
        _row("schema tables", tables)
        _row("join hints",    len(si.join_hints))
        _row("term mappings", len(si.term_mappings))
    else:
        _row("schema tables", "(none - planner will use fallback)")

def _in_sqlgen(state: LoanState) -> None:
    _label("INPUT  (from Agent 04 Planner)")
    plan = state.query_plan
    if plan:
        _row("merge_strategy", plan.merge_strategy)
        _row("subqueries",     len(plan.subqueries))
        for sq in plan.subqueries:
            _subrow(f"[{sq.id}]  db={sq.db}  tables={sq.tables}")
            _subrow(f"        intent={sq.intent[:60]}")
            _subrow(f"        metrics={sq.metrics}  group_by={sq.group_by}")
    else:
        _subrow("(no query plan)")

def _in_validator(state: LoanState) -> None:
    _label("INPUT  (from Agent 05 SQL Generator)")
    _row("user_role",  state.user_role)
    _row("user_id",    state.user_id)
    _row("branch_id",  state.branch_id)
    for gq in state.generated_sql:
        _subrow(f"[{gq.subquery_id}]  db={gq.db}")
        _subrow(f"        SQL    : {textwrap.shorten(gq.sql, 60)}")
        _subrow(f"        params : {gq.params}")

def _in_executor(state: LoanState) -> None:
    _label("INPUT  (from Agent 06 Validator)")
    if not state.validated_sql:
        _warn("No queries passed validation - executor will skip")
        return
    for vq in state.validated_sql:
        _subrow(f"[{vq.subquery_id}]  db={vq.db}")
        _subrow(f"        SQL    : {textwrap.shorten(vq.sql, 60)}")
        _subrow(f"        params : {vq.params}")
        _subrow(f"        notes  : {vq.security_notes}")


def _in_quality(state: LoanState) -> None:
    _label("INPUT  (from Agent 07 Executor)")
    if not state.raw_results:
        _warn("No raw results to assess")
        return
    total_rows = sum(r.row_count for r in state.raw_results)
    _row("result_sets", len(state.raw_results))
    _row("total_rows", total_rows)
    for qr in state.raw_results:
        src = "CACHE" if qr.from_cache else f"{qr.execution_time_ms}ms"
        _subrow(f"[{qr.subquery_id}]  {qr.row_count} rows  |  {src}")
        _subrow(f"    columns : {qr.columns}")


def _in_normalizer(state: LoanState) -> None:
    _label("INPUT  (from Agent 08 Data Quality)")
    _row("cleaned_rows", len(state.cleaned_data))
    if state.quality_report:
        _row("quality_grade", state.quality_report.overall_quality)
        _row("rows_removed", state.quality_report.rows_removed)
    if state.query_plan:
        _row("merge_strategy", state.query_plan.merge_strategy)
        _row("merge_key", state.query_plan.merge_key or "(none)")
    if state.enriched_context:
        _row("intent", state.enriched_context.resolved_intent)
        _row("group_by", state.enriched_context.resolved_group_by or "(none)")


def _in_insight(state: LoanState) -> None:
    _label("INPUT  (from Agent 09 Normalizer)")
    _row("normalized_rows", len(state.normalized_data))
    if state.data_metadata:
        _row("metadata_columns", len(state.data_metadata.columns))
        _row("primary_metric", state.data_metadata.primary_metric or "(none)")
        _row("primary_dimension", state.data_metadata.primary_dimension or "(none)")
        _row("time_column", state.data_metadata.time_column or "(none)")
        _row("sort_applied", state.data_metadata.sort_applied)
    _row("prompt", state.prompt)
    if state.enriched_context:
        _row("intent", state.enriched_context.resolved_intent)


# ── per-agent OUTPUT printers ─────────────────────────────────────────────────

def _out_nlu(state: LoanState) -> None:
    _label("OUTPUT  ->  state.nlu")
    nlu = state.nlu
    if nlu is None:
        _warn("state.nlu is None")
        return
    _row("intent",     nlu.intent)
    _row("sub_intent", nlu.sub_intent or "(none)")
    _row("entities",   nlu.entities)
    _row("temporal",   nlu.temporal)
    _row("filters",    nlu.filters)
    _row("group_by",   nlu.group_by)
    _row("sort_by",    nlu.sort_by)
    _row("limit",      nlu.limit)
    _row("confidence", nlu.confidence)
    _row("ambiguities",nlu.ambiguities)

def _out_context(state: LoanState) -> None:
    _label("OUTPUT  ->  state.enriched_context")
    ctx = state.enriched_context
    if ctx is None:
        _warn("state.enriched_context is None")
        return
    _row("resolved_intent",  ctx.resolved_intent)
    _row("resolved_entities",ctx.resolved_entities)
    _row("resolved_temporal",ctx.resolved_temporal)
    _row("resolved_filters", ctx.resolved_filters)
    _row("resolved_group_by",ctx.resolved_group_by)
    _row("applied_rules",    ctx.applied_rules)
    _row("conv_context",     ctx.conversation_context or "(none - first turn)")

def _out_schema(state: LoanState) -> None:
    _label("OUTPUT  ->  state.schema_info")
    si = state.schema_info
    if si is None:
        _warn("state.schema_info is None")
        return
    _row("tables found",  len(si.relevant_tables))
    for ts in si.relevant_tables:
        cols = [c["name"] for c in ts.columns]
        _subrow(f"[{ts.db}.{ts.table}]  ~{ts.row_estimate} rows")
        _subrow(f"    columns : {cols}")
    _row("join hints",   len(si.join_hints))
    for jh in si.join_hints:
        _subrow(f"  {jh.get('hint', '')}")
    _row("term mappings",len(si.term_mappings))
    for tm in si.term_mappings[:6]:
        _subrow(f"  '{tm.get('term')}' -> {tm.get('db')}.{tm.get('table')}.{tm.get('column')}")
    if len(si.term_mappings) > 6:
        _subrow(f"  ... ({len(si.term_mappings)-6} more)")

def _out_plan(state: LoanState) -> None:
    _label("OUTPUT  ->  state.query_plan")
    plan = state.query_plan
    if plan is None:
        _warn("state.query_plan is None")
        return
    _row("merge_strategy",       plan.merge_strategy)
    _row("merge_key",            plan.merge_key or "(none)")
    _row("total_estimated_cost", plan.total_estimated_cost)
    _row("subqueries",           len(plan.subqueries))
    for sq in plan.subqueries:
        _subrow(f"[{sq.id}]  db={sq.db}  parallel_group={sq.parallel_group}")
        _subrow(f"    tables   : {sq.tables}")
        _subrow(f"    metrics  : {sq.metrics}")
        _subrow(f"    group_by : {sq.group_by}")
        _subrow(f"    order_by : {sq.order_by}")
        _subrow(f"    limit    : {sq.limit}")
        _subrow(f"    depends  : {sq.depends_on}")

def _out_sql(state: LoanState) -> None:
    _label("OUTPUT  ->  state.generated_sql")
    if not state.generated_sql:
        _warn("generated_sql is empty")
        return
    for gq in state.generated_sql:
        _subrow(f"[{gq.subquery_id}]  db={gq.db}")
        _subrow(f"    SQL            : {gq.sql}")
        _subrow(f"    params         : {gq.params}")
        _subrow(f"    expected_cols  : {gq.expected_columns}")

def _out_validated(state: LoanState) -> None:
    _label("OUTPUT  ->  state.validated_sql")
    gen_count  = len(state.generated_sql)
    pass_count = len(state.validated_sql)
    fail_count = gen_count - pass_count
    _row("generated",  gen_count)
    _row("passed",     pass_count)
    _row("rejected",   fail_count)

    if fail_count:
        _subrow("-- Rejections --")
        for err in state.errors:
            if err.get("agent") == "validator":
                _subrow(f"  [{err.get('subquery_id')}] {err.get('reason')}")

    for vq in state.validated_sql:
        _subrow(f"[{vq.subquery_id}]  db={vq.db}")
        _subrow(f"    Final SQL      : {vq.sql}")
        _subrow(f"    Final params   : {vq.params}")
        _subrow(f"    Security notes : {vq.security_notes}")

def _render_table(columns: list[str], rows: list[dict], max_rows: int = 10, indent: int = 4) -> None:
    """
    Render query results as a plain ASCII table.

    Columns are auto-sized to the widest value (capped at 30 chars).
    Truncates to max_rows and shows a footer if there are more.
    """
    pad = " " * indent

    if not rows:
        print(f"{pad}(empty result set)")
        return

    display_rows = rows[:max_rows]

    # Compute column widths: max of header length and widest cell value, capped at 30
    col_widths: dict[str, int] = {}
    for col in columns:
        max_val_len = max(
            (len(str(r.get(col, ""))) for r in display_rows),
            default=0,
        )
        col_widths[col] = min(30, max(len(col), max_val_len))

    # Build separator and header
    sep   = "+" + "+".join("-" * (w + 2) for w in col_widths.values()) + "+"
    header = "|" + "|".join(f" {col:<{col_widths[col]}} " for col in columns) + "|"

    print(f"{pad}{sep}")
    print(f"{pad}{header}")
    print(f"{pad}{sep}")

    for row in display_rows:
        cells = []
        for col in columns:
            val = str(row.get(col, ""))
            if len(val) > col_widths[col]:
                val = val[:col_widths[col] - 2] + ".."
            cells.append(f" {val:<{col_widths[col]}} ")
        print(f"{pad}|{'|'.join(cells)}|")

    print(f"{pad}{sep}")

    total = len(rows)
    shown = len(display_rows)
    if total > shown:
        print(f"{pad}  ... {total - shown} more row(s) not shown (showing {shown}/{total})")


def _out_results(state: LoanState) -> None:
    _label("OUTPUT  ->  state.raw_results")
    if not state.raw_results:
        _warn("raw_results is empty")
        return
    for qr in state.raw_results:
        src = "CACHE" if qr.from_cache else f"{qr.execution_time_ms}ms"
        print()
        _subrow(f"[{qr.subquery_id}]  db={qr.db}  |  {qr.row_count} row(s)  |  source: {src}")
        _subrow(f"columns : {qr.columns}")
        print()
        _render_table(qr.columns, qr.rows, max_rows=10, indent=4)


# ── Agent 08 Quality ──────────────────────────────────────────────────────────

def _in_quality(state: LoanState) -> None:
    _label("INPUT  (from Agent 07 Executor)")
    total_rows = sum(r.row_count for r in state.raw_results)
    _row("raw_results", f"{len(state.raw_results)} subquery result(s), {total_rows} total rows")


def _out_quality(state: LoanState) -> None:
    _label("OUTPUT  ->  state.quality_report + state.cleaned_data")
    qr = state.quality_report
    if qr is None:
        _warn("quality_report is None")
        return
    _row("total_rows",        qr.total_rows)
    _row("total_columns",     qr.total_columns)
    _row("overall_quality",   qr.overall_quality)
    _row("rows_removed",      qr.rows_removed)
    _row("cleaned_rows",      len(state.cleaned_data or []))
    _row("consistency_issues", len(qr.consistency_issues))
    if qr.consistency_issues:
        for issue in qr.consistency_issues[:3]:
            _subrow(f"  [row {issue.row_index}] {issue.description}  ({issue.severity})")
    _row("column_quality",    f"{len(qr.column_quality)} columns checked")
    for cq in qr.column_quality[:4]:
        _subrow(f"  {cq.column:<20} nulls={cq.null_count} ({cq.null_percentage:.0f}%)  outliers={cq.outlier_count}  imputed={cq.imputed}")
    if len(qr.column_quality) > 4:
        _subrow(f"  ... ({len(qr.column_quality)-4} more columns)")


# ── Agent 09 Normalizer ───────────────────────────────────────────────────────

def _in_normalizer(state: LoanState) -> None:
    _label("INPUT  (from Agent 08 Quality)")
    qr = state.quality_report
    if qr:
        _row("cleaned rows",    qr.total_rows - qr.rows_removed)
        _row("overall_quality", qr.overall_quality)
    plan = state.query_plan
    if plan:
        _row("merge_strategy",  plan.merge_strategy)
        _row("merge_key",       plan.merge_key or "(none)")
    ctx = state.enriched_context
    if ctx:
        _row("intent",          ctx.resolved_intent)
        _row("group_by",        ctx.resolved_group_by)
        _row("sort_by",         ctx.resolved_sort_by)


def _out_normalizer(state: LoanState) -> None:
    _label("OUTPUT  ->  state.normalized_data + state.data_metadata")
    rows = state.normalized_data or []
    meta = state.data_metadata
    _row("normalized rows",  len(rows))
    if meta:
        _row("primary_metric",    meta.primary_metric or "(none)")
        _row("primary_dimension", meta.primary_dimension or "(none)")
        _row("time_column",       meta.time_column or "(none)")
        _row("sort_applied",      meta.sort_applied)
        _row("columns",           len(meta.columns))
        for cm in meta.columns:
            flags = []
            if cm.is_metric:
                flags.append("metric")
            if cm.is_dimension:
                flags.append("dimension")
            fmt = cm.format or "(none)"
            _subrow(
                f"  {cm.name:<22} type={cm.type:<12} format={fmt:<10} "
                f"label='{cm.display_label}'  [{', '.join(flags)}]"
            )
    if rows:
        print()
        cols = [c for c in rows[0].keys() if not str(c).startswith("_")]
        _render_table(cols, rows, max_rows=8, indent=4)


# ── Agent 10 Insight ──────────────────────────────────────────────────────────

def _in_insight(state: LoanState) -> None:
    _label("INPUT  (from Agent 09 Normalizer)")
    rows = state.normalized_data or []
    meta = state.data_metadata
    _row("normalized rows",   len(rows))
    if meta:
        _row("primary_metric",    meta.primary_metric or "(none)")
        _row("primary_dimension", meta.primary_dimension or "(none)")
    ctx = state.enriched_context
    if ctx:
        _row("intent",            ctx.resolved_intent)
    _row("prompt",               state.prompt)


def _out_insight(state: LoanState) -> None:
    _label("OUTPUT  ->  state.insights")
    cards = state.insights or []
    _row("insight cards", len(cards))
    for i, card in enumerate(cards, 1):
        print()
        _subrow(f"  Card {i}: [{card.severity.upper()}]  {card.title}")
        _subrow(f"    {card.body}")
        if card.metric:
            parts = [f"metric={card.metric}"]
            if card.delta is not None:
                parts.append(f"delta={card.delta:+.1f}%  direction={card.delta_direction}")
            _subrow(f"    {' | '.join(parts)}")


# ── AGENT DESCRIPTORS ─────────────────────────────────────────────────────────

AGENT_DEFS = [
    {
        "number":  "01",
        "name":    "NLU (Natural Language Understanding)",
        "purpose": "Parse the user prompt into structured intent, entities and filters",
        "module":  "a01_nlu",
        "in_fn":   _in_nlu,
        "out_fn":  _out_nlu,
    },
    {
        "number":  "02",
        "name":    "Context Enrichment",
        "purpose": "Resolve pronouns, inherit temporal context, apply role-based auto-filters",
        "module":  "a02_context",
        "in_fn":   _in_context,
        "out_fn":  _out_context,
    },
    {
        "number":  "03",
        "name":    "Schema Registry",
        "purpose": "Look up relevant DB tables and column metadata for the resolved entities",
        "module":  "a03_schema",
        "in_fn":   _in_schema,
        "out_fn":  _out_schema,
    },
    {
        "number":  "04",
        "name":    "Query Planner",
        "purpose": "Build a QueryExecutionPlan (subqueries, merge strategy, parallelism)",
        "module":  "a04_planner",
        "in_fn":   _in_planner,
        "out_fn":  _out_plan,
    },
    {
        "number":  "05",
        "name":    "SQL Generator",
        "purpose": "Convert each SubquerySpec into parameterized SQL ($1, $2 style)",
        "module":  "a05_sql_gen",
        "in_fn":   _in_sqlgen,
        "out_fn":  _out_sql,
    },
    {
        "number":  "06",
        "name":    "SQL Validator",
        "purpose": "Security gate: banned patterns, RBAC, row-level filter injection, LIMIT",
        "module":  "a06_validator",
        "in_fn":   _in_validator,
        "out_fn":  _out_validated,
    },
    {
        "number":  "07",
        "name":    "DB Executor",
        "purpose": "Run validated SQL against PostgreSQL, respect parallel groups, cache results",
        "module":  "a07_executor",
        "in_fn":   _in_executor,
        "out_fn":  _out_results,
    },
    {
        "number":  "08",
        "name":    "Data Quality",
        "purpose": "Detect nulls, outliers, impute missing values, remove invalid rows",
        "module":  "a08_quality",
        "in_fn":   _in_quality,
        "out_fn":  _out_quality,
    },
    {
        "number":  "09",
        "name":    "Normalizer",
        "purpose": "Apply merge strategy, infer column types, sort by intent, build DataMetadata",
        "module":  "a09_normalizer",
        "in_fn":   _in_normalizer,
        "out_fn":  _out_normalizer,
    },
    {
        "number":  "10",
        "name":    "Insight Generator",
        "purpose": "LLM-powered narrative insights from normalized data (up to 4 cards)",
        "module":  "a10_insight",
        "in_fn":   _in_insight,
        "out_fn":  _out_insight,
    },
]


# ── pipeline runner ───────────────────────────────────────────────────────────

async def run_pipeline(scenario: dict) -> LoanState:
    from backend.agents import (
        a01_nlu, a02_context, a03_schema,
        a04_planner, a05_sql_gen, a06_validator, a07_executor,
        a08_quality, a09_normalizer, a10_insight,
    )

    MODULE_MAP = {
        "a01_nlu":       a01_nlu,
        "a02_context":   a02_context,
        "a03_schema":    a03_schema,
        "a04_planner":   a04_planner,
        "a05_sql_gen":   a05_sql_gen,
        "a06_validator": a06_validator,
        "a07_executor":  a07_executor,
        "a08_quality":    a08_quality,
        "a09_normalizer": a09_normalizer,
        "a10_insight":    a10_insight,
    }

    state = LoanState(
        prompt=scenario["prompt"],
        session_id=scenario["session_id"],
        user_id=scenario["user_id"],
        user_role=scenario["user_role"],
        branch_id=scenario["branch_id"],
    )

    for agent_def in AGENT_DEFS:
        _agent_header(
            agent_def["number"],
            agent_def["name"],
            agent_def["purpose"],
        )

        # Print what this agent receives
        agent_def["in_fn"](state)

        # Run the agent
        module = MODULE_MAP[agent_def["module"]]
        t0 = time.perf_counter()
        try:
            state = await module.run(state)
            elapsed = time.perf_counter() - t0
        except Exception as exc:
            elapsed = time.perf_counter() - t0
            _fail(f"EXCEPTION after {elapsed:.2f}s: {type(exc).__name__}: {exc}")
            break

        # Print what this agent produced
        agent_def["out_fn"](state)
        _status(agent_def["name"], elapsed, state.total_tokens)

    return state


# ── TEST SCENARIOS (user-friendly prompts; seed data uses 2025 / LA-2025-* IDs) ─

SCENARIOS = [
    {
        "title": (
            "SCENARIO 1 - Branch manager: "
            "\"How much did we pay out, by branch, in 2025?\""
        ),
        # Common ask: year-end / portfolio view. Mentions 2025 so SQL dates match seed.
        "prompt": (
            "How much did we actually disburse to borrowers in 2025? "
            "I need totals broken down by branch so I can compare how each branch performed."
        ),
        "user_role":  "manager",
        "user_id":    3,
        "branch_id":  2,
        "session_id": "test-mgr-001",
    },
    {
        "title": (
            "SCENARIO 2 - Admin / HQ: "
            "\"Are NPAs getting better or worse by product each month?\""
        ),
        # Common risk / portfolio health question; 2025 aligns with portfolio_risk seed.
        "prompt": (
            "I'm reviewing portfolio health for 2025. "
            "Can you show how our NPA percentage moved month by month, "
            "split out by loan product type, from January through December?"
        ),
        "user_role":  "admin",
        "user_id":    5,
        "branch_id":  None,
        "session_id": "test-admin-001",
    },
    {
        "title": (
            "SCENARIO 3 - Telecaller: "
            "\"Can I get disbursement totals by branch?\" (should be blocked)"
        ),
        # Realistic overreach: front-line role asking for ops data they must not see.
        "prompt": (
            "Hey, can you pull disbursement totals for every branch? "
            "I want to see which branches paid out the most to customers."
        ),
        "user_role":  "telecaller",
        "user_id":    1,
        "branch_id":  1,
        "session_id": "test-tcaller-001",
    },
    {
        "title": (
            "SCENARIO 4 - Loan officer: "
            "\"Where do my applications stand by status?\""
        ),
        # Day-to-day pipeline question; RBAC scopes to officer’s branch in seed (branch 1).
        "prompt": (
            "Where are all my open applications sitting? "
            "Give me a count for each status: how many submitted, in review, approved, "
            "disbursed, and so on, for my branch."
        ),
        "user_role":  "loan_officer",
        "user_id":    2,
        "branch_id":  1,
        "session_id": "test-lo-001",
    },
]


# ── main ──────────────────────────────────────────────────────────────────────

ROLE_DEFAULTS = {
    "telecaller":   {"user_id": 1, "branch_id": 1},
    "loan_officer": {"user_id": 2, "branch_id": 1},
    "manager":      {"user_id": 3, "branch_id": 2},
    "auditor":      {"user_id": 4, "branch_id": None},
    "admin":        {"user_id": 5, "branch_id": None},
}


async def main() -> None:
    from backend.services.cache import init_redis

    parser = argparse.ArgumentParser(description="Run the loan pipeline with a custom query or built-in scenarios")
    parser.add_argument("--prompt",   type=str, default=None, help="Your natural language query")
    parser.add_argument("--role",     type=str, default="admin",
                        choices=list(ROLE_DEFAULTS.keys()),
                        help="User role for RBAC (default: admin)")
    parser.add_argument("--user-id",  type=int, default=None, help="Override user_id (default: role default)")
    parser.add_argument("--branch-id",type=int, default=None, help="Override branch_id (default: role default)")
    parser.add_argument("--session",  type=str, default="custom-001", help="Session ID (default: custom-001)")
    args = parser.parse_args()

    await init_redis()

    if args.prompt:
        # ── custom query mode ─────────────────────────────────────────────────
        defaults = ROLE_DEFAULTS[args.role]
        scenarios_to_run = [{
            "title":      f"CUSTOM QUERY  ({args.role})",
            "prompt":     args.prompt,
            "user_role":  args.role,
            "user_id":    args.user_id  if args.user_id  is not None else defaults["user_id"],
            "branch_id":  args.branch_id if args.branch_id is not None else defaults["branch_id"],
            "session_id": args.session,
        }]
    else:
        # ── built-in scenarios mode ───────────────────────────────────────────
        scenarios_to_run = SCENARIOS

    _line("=")
    print("  LOAN INTELLIGENCE PLATFORM  --  Pipeline Test (Agents 01-10)")
    _line("=")
    print(f"  Scenarios : {len(scenarios_to_run)}")
    print(f"  Agents    : 01-NLU  02-Context  03-Schema  04-Planner  05-SQLGen")
    print(f"              06-Validator  07-Executor  08-Quality  09-Normalizer  10-Insight")
    _line()

    for scenario in scenarios_to_run:
        _blank()
        _line("*")
        print(f"  {scenario['title']}")
        print(f"  Prompt    : {scenario['prompt']}")
        print(f"  Role      : {scenario['user_role']}   "
              f"user_id={scenario['user_id']}   "
              f"branch_id={scenario['branch_id']}")
        _line("*")

        final = await run_pipeline(scenario)

        _blank()
        _line("=")
        print("  SCENARIO SUMMARY")
        _line("-")
        _row("run_id",        final.run_id,           indent=2)
        _row("total_tokens",  final.total_tokens,      indent=2)
        _row("validated_sql", len(final.validated_sql),indent=2)
        _row("raw_results",   len(final.raw_results),  indent=2)
        total_rows = sum(r.row_count for r in final.raw_results)
        _row("total_rows",        total_rows, indent=2)
        qg = (
            final.quality_report.overall_quality
            if final.quality_report
            else "(none)"
        )
        _row("quality",           qg, indent=2)
        _row("normalized_rows",   len(final.normalized_data or []), indent=2)
        _row("insights",          len(final.insights or []), indent=2)
        _row("errors",            len(final.errors), indent=2)
        if final.errors:
            for err in final.errors:
                _subrow(
                    f"[{err.get('agent')}] {err.get('subquery_id')} -> {err.get('reason')}",
                    indent=4,
                )
        _line("=")

    _blank()
    _line("=")
    print("  ALL SCENARIOS COMPLETE")
    _line("=")


if __name__ == "__main__":
    asyncio.run(main())
