"""
Loan Intelligence Platform — Full Pipeline Visualizer (Agents 01-10)

Runs the complete pipeline and displays each agent's INPUT and OUTPUT
in a clean, structured format with color coding and ASCII art.

Usage (from project root):
    docker compose up -d
    .venv\\Scripts\\python.exe scripts\\show_pipeline.py
"""

import asyncio
import io
import json
import os
import sys
import textwrap
import time
from pathlib import Path

# Force UTF-8 output on Windows to avoid charmap encoding errors
if sys.platform == "win32":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")

# ── project root on sys.path ────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Suppress all logging + structlog noise for clean visual output
import logging  # noqa: E402
logging.disable(logging.CRITICAL)

from backend.models.state import LoanState  # noqa: E402

# Re-configure structlog AFTER backend import (backend/__init__.py sets it up)
import structlog  # noqa: E402
structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(logging.CRITICAL),
)


# ═══════════════════════════════════════════════════════════════════════════════
#  ANSI COLORS
# ═══════════════════════════════════════════════════════════════════════════════

# Disable colors when stdout is not a TTY (e.g. redirected to a file)
# or when --no-color flag is passed
_USE_COLOR = sys.stdout.isatty() and "--no-color" not in sys.argv


class C:
    """ANSI color codes for terminal output (empty strings when colors disabled)."""
    RESET   = "\033[0m"    if _USE_COLOR else ""
    BOLD    = "\033[1m"    if _USE_COLOR else ""
    DIM     = "\033[2m"    if _USE_COLOR else ""
    # Foreground
    CYAN    = "\033[36m"   if _USE_COLOR else ""
    GREEN   = "\033[32m"   if _USE_COLOR else ""
    YELLOW  = "\033[33m"   if _USE_COLOR else ""
    RED     = "\033[31m"   if _USE_COLOR else ""
    MAGENTA = "\033[35m"   if _USE_COLOR else ""
    BLUE    = "\033[34m"   if _USE_COLOR else ""
    WHITE   = "\033[97m"   if _USE_COLOR else ""
    GRAY    = "\033[90m"   if _USE_COLOR else ""
    # Backgrounds
    BG_BLUE   = "\033[44m" if _USE_COLOR else ""
    BG_GREEN  = "\033[42m" if _USE_COLOR else ""
    BG_YELLOW = "\033[43m" if _USE_COLOR else ""
    BG_RED    = "\033[41m" if _USE_COLOR else ""
    BG_CYAN   = "\033[46m" if _USE_COLOR else ""
    BG_MAGENTA= "\033[45m" if _USE_COLOR else ""


# ═══════════════════════════════════════════════════════════════════════════════
#  DISPLAY HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

W = 80  # total width


def banner(text: str) -> None:
    """Print a prominent top-level banner."""
    print()
    print(f"{C.BOLD}{C.CYAN}{'═' * W}")
    padding = (W - len(text) - 2) // 2
    print(f"{'═' * padding} {text} {'═' * (W - padding - len(text) - 2)}")
    print(f"{'═' * W}{C.RESET}")


def scenario_header(title: str, prompt: str, role: str, user_id: int, branch_id) -> None:
    """Print the scenario header block."""
    print()
    print(f"{C.BOLD}{C.YELLOW}{'━' * W}")
    print(f"  ★  {title}")
    print(f"{'━' * W}{C.RESET}")
    print(f"  {C.WHITE}Prompt    :{C.RESET} {C.BOLD}{prompt}{C.RESET}")
    print(f"  {C.WHITE}Role      :{C.RESET} {role}   "
          f"{C.WHITE}user_id={C.RESET}{user_id}   "
          f"{C.WHITE}branch_id={C.RESET}{branch_id}")
    print(f"{C.YELLOW}{'━' * W}{C.RESET}")


def agent_header(number: str, name: str, purpose: str, color: str) -> None:
    """Print agent header with colored badge."""
    print()
    print(f"  {C.BOLD}{color}┌{'─' * (W - 4)}┐{C.RESET}")
    print(f"  {C.BOLD}{color}│  AGENT {number}  │  {name}{C.RESET}")
    print(f"  {C.BOLD}{color}│{C.RESET}  {C.DIM}{purpose}{C.RESET}")
    print(f"  {C.BOLD}{color}└{'─' * (W - 4)}┘{C.RESET}")


def section(label: str, icon: str = "▸") -> None:
    """Print a section label (INPUT / OUTPUT)."""
    print()
    if "INPUT" in label:
        print(f"    {C.BLUE}{C.BOLD}{icon} {label}{C.RESET}")
        print(f"    {C.BLUE}{'·' * (W - 8)}{C.RESET}")
    else:
        print(f"    {C.GREEN}{C.BOLD}{icon} {label}{C.RESET}")
        print(f"    {C.GREEN}{'·' * (W - 8)}{C.RESET}")


def kv(key: str, value, max_width: int = 55) -> None:
    """Print a key-value pair."""
    val_str = _format_value(value)
    if len(val_str) > max_width:
        val_str = textwrap.shorten(val_str, max_width)
    print(f"      {C.CYAN}{key:<22}{C.RESET} {val_str}")


def sub(text: str) -> None:
    """Print an indented sub-line."""
    print(f"        {C.DIM}{text}{C.RESET}")


def sub_highlight(text: str) -> None:
    """Print an indented sub-line with highlight."""
    print(f"        {C.WHITE}{text}{C.RESET}")


def status_line(elapsed: float, tokens: int) -> None:
    """Print the status footer for an agent."""
    print()
    print(f"    {C.DIM}{'─' * (W - 8)}{C.RESET}")
    if elapsed < 0.1:
        time_str = f"{elapsed * 1000:.0f}ms"
    else:
        time_str = f"{elapsed:.2f}s"
    print(f"    {C.GREEN}✓{C.RESET} Completed in {C.BOLD}{time_str}{C.RESET}"
          f"   {C.DIM}│{C.RESET}   Tokens: {C.BOLD}{tokens}{C.RESET} (cumulative)")


def fail_line(elapsed: float, error: str) -> None:
    """Print error footer for a failed agent."""
    print()
    print(f"    {C.DIM}{'─' * (W - 8)}{C.RESET}")
    print(f"    {C.RED}✗ FAILED{C.RESET} after {elapsed:.2f}s: {C.RED}{error}{C.RESET}")


def warn(msg: str) -> None:
    print(f"      {C.YELLOW}⚠ {msg}{C.RESET}")


def _format_value(value) -> str:
    """Format a value for display, handling None/empty gracefully."""
    if value is None:
        return f"{C.DIM}(none){C.RESET}"
    if isinstance(value, list) and len(value) == 0:
        return f"{C.DIM}[]{C.RESET}"
    if isinstance(value, dict) and len(value) == 0:
        return f"{C.DIM}{{}}{C.RESET}"
    if isinstance(value, str) and value == "":
        return f"{C.DIM}(empty){C.RESET}"
    return str(value)


def render_table(columns: list[str], rows: list[dict], max_rows: int = 8) -> None:
    """Render a compact ASCII table with color."""
    if not rows:
        sub("(empty result set)")
        return

    display_rows = rows[:max_rows]

    # Compute column widths
    col_widths: dict[str, int] = {}
    for col in columns:
        max_val = max((len(str(r.get(col, ""))) for r in display_rows), default=0)
        col_widths[col] = min(18, max(len(col), max_val))

    sep = f"        {C.DIM}+{'+ '.join('-' * (w + 2) for w in col_widths.values())[:-1]}+{C.RESET}"
    # Header
    hdr_cells = [f" {C.BOLD}{C.CYAN}{col:<{col_widths[col]}}{C.RESET} " for col in columns]
    header = f"        |{'|'.join(hdr_cells)}|"

    print(sep)
    print(header)
    print(sep)

    for row in display_rows:
        cells = []
        for col in columns:
            val = str(row.get(col, ""))
            w = col_widths[col]
            if len(val) > w:
                val = val[:w - 2] + ".."
            cells.append(f" {val:<{w}} ")
        print(f"        |{'|'.join(cells)}|")

    print(sep)

    total = len(rows)
    if total > max_rows:
        sub(f"... {total - max_rows} more row(s) not shown ({max_rows}/{total})")


def summary_box(state: LoanState, elapsed_total: float) -> None:
    """Print the final scenario summary box."""
    total_rows = sum(r.row_count for r in state.raw_results)
    insight_count = len(state.insights)
    err_count = len(state.errors)

    print()
    print(f"  {C.BOLD}{C.MAGENTA}┌{'─' * (W - 4)}┐{C.RESET}")
    print(f"  {C.BOLD}{C.MAGENTA}│  PIPELINE SUMMARY{' ' * (W - 23)}│{C.RESET}")
    print(f"  {C.BOLD}{C.MAGENTA}├{'─' * (W - 4)}┤{C.RESET}")

    def _row(k, v):
        k_str = f"{k:<20}"
        v_str = str(v)
        pad = W - 8 - len(k_str) - len(v_str)
        print(f"  {C.MAGENTA}│{C.RESET}  {C.CYAN}{k_str}{C.RESET}{v_str}{' ' * max(pad, 0)}{C.MAGENTA}│{C.RESET}")

    _row("Run ID", state.run_id[:8] + "...")
    _row("Total Time", f"{elapsed_total:.2f}s")
    _row("Total Tokens", state.total_tokens)
    _row("Queries Validated", len(state.validated_sql))
    _row("Total DB Rows", total_rows)
    _row("Quality Grade", state.quality_report.overall_quality if state.quality_report else "N/A")
    _row("Insights Generated", insight_count)
    _row("Errors", err_count)

    if err_count:
        print(f"  {C.MAGENTA}├{'─' * (W - 4)}┤{C.RESET}")
        for err in state.errors:
            agent = err.get("agent", "?")
            reason = err.get("reason", "?")
            line = f"  [{agent}] {reason}"
            if len(line) > W - 6:
                line = line[:W - 9] + "..."
            pad = W - 4 - len(line)
            print(f"  {C.MAGENTA}│{C.RESET}{C.RED}{line}{' ' * max(pad, 0)}{C.RESET}{C.MAGENTA}│{C.RESET}")

    print(f"  {C.BOLD}{C.MAGENTA}└{'─' * (W - 4)}┘{C.RESET}")


# ═══════════════════════════════════════════════════════════════════════════════
#  INPUT PRINTERS  (what each agent reads from state)
# ═══════════════════════════════════════════════════════════════════════════════

def in_nlu(state: LoanState) -> None:
    section("INPUT")
    kv("prompt", state.prompt)
    kv("session_id", state.session_id)
    kv("user_role", state.user_role)
    kv("branch_id", state.branch_id)


def in_context(state: LoanState) -> None:
    section("INPUT  (from Agent 01)")
    nlu = state.nlu
    if nlu:
        kv("intent", nlu.intent)
        kv("entities", [e["value"] for e in nlu.entities])
        kv("temporal", f"{nlu.temporal.type}: {nlu.temporal.start} → {nlu.temporal.end}" if nlu.temporal else None)
        kv("filters", nlu.filters)
        kv("confidence", nlu.confidence)
    kv("user_role", state.user_role)
    kv("session_id", state.session_id)


def in_schema(state: LoanState) -> None:
    section("INPUT  (from Agent 02)")
    ctx = state.enriched_context
    if ctx:
        kv("resolved_intent", ctx.resolved_intent)
        kv("resolved_entities", [e["value"] for e in ctx.resolved_entities])
        kv("resolved_temporal", ctx.resolved_temporal)
    else:
        sub("(no enriched context — falling back to NLU entities)")
        if state.nlu:
            kv("nlu.entities", [e["value"] for e in state.nlu.entities])


def in_planner(state: LoanState) -> None:
    section("INPUT  (from Agent 03)")
    ctx = state.enriched_context
    if ctx:
        kv("intent", ctx.resolved_intent)
        kv("entities", [e["value"] for e in ctx.resolved_entities])
        kv("temporal", ctx.resolved_temporal)
        kv("filters", ctx.resolved_filters)
    si = state.schema_info
    if si:
        tables = [f"{t.db}.{t.table}" for t in si.relevant_tables]
        kv("schema_tables", tables)
        kv("join_hints", len(si.join_hints))
        kv("term_mappings", len(si.term_mappings))
    else:
        kv("schema_tables", "(none — planner will use fallback)")


def in_sqlgen(state: LoanState) -> None:
    section("INPUT  (from Agent 04)")
    plan = state.query_plan
    if plan:
        kv("merge_strategy", plan.merge_strategy)
        kv("subquery_count", len(plan.subqueries))
        for sq in plan.subqueries:
            sub_highlight(f"[{sq.id}]  db={sq.db}  tables={sq.tables}")
            sub(f"intent  : {sq.intent[:65]}")
            sub(f"metrics : {sq.metrics}   group_by : {sq.group_by}")
    else:
        sub("(no query plan)")


def in_validator(state: LoanState) -> None:
    section("INPUT  (from Agent 05)")
    kv("user_role", state.user_role)
    kv("user_id", state.user_id)
    kv("branch_id", state.branch_id)
    for gq in state.generated_sql:
        sub_highlight(f"[{gq.subquery_id}]  db={gq.db}")
        sql_short = textwrap.shorten(gq.sql, 65)
        sub(f"SQL    : {sql_short}")
        sub(f"params : {gq.params}")


def in_executor(state: LoanState) -> None:
    section("INPUT  (from Agent 06)")
    if not state.validated_sql:
        warn("No queries passed validation — executor will skip")
        return
    for vq in state.validated_sql:
        sub_highlight(f"[{vq.subquery_id}]  db={vq.db}")
        sql_short = textwrap.shorten(vq.sql, 65)
        sub(f"SQL    : {sql_short}")
        sub(f"params : {vq.params}")
        sub(f"notes  : {vq.security_notes}")


def in_quality(state: LoanState) -> None:
    section("INPUT  (from Agent 07)")
    if not state.raw_results:
        warn("No raw results to assess")
        return
    total_rows = sum(r.row_count for r in state.raw_results)
    kv("result_sets", len(state.raw_results))
    kv("total_rows", total_rows)
    for qr in state.raw_results:
        src = "CACHE" if qr.from_cache else f"{qr.execution_time_ms}ms"
        sub_highlight(f"[{qr.subquery_id}]  {qr.row_count} rows  |  {src}")
        sub(f"columns : {qr.columns}")


def in_normalizer(state: LoanState) -> None:
    section("INPUT  (from Agent 08)")
    kv("cleaned_rows", len(state.cleaned_data))
    if state.quality_report:
        kv("quality_grade", state.quality_report.overall_quality)
        kv("rows_removed", state.quality_report.rows_removed)
    if state.query_plan:
        kv("merge_strategy", state.query_plan.merge_strategy)
        kv("merge_key", state.query_plan.merge_key)
    if state.enriched_context:
        kv("intent", state.enriched_context.resolved_intent)
        kv("group_by", state.enriched_context.resolved_group_by)


def in_insight(state: LoanState) -> None:
    section("INPUT  (from Agent 09)")
    kv("normalized_rows", len(state.normalized_data))
    if state.data_metadata:
        kv("columns", len(state.data_metadata.columns))
        kv("primary_metric", state.data_metadata.primary_metric)
        kv("primary_dimension", state.data_metadata.primary_dimension)
        kv("time_column", state.data_metadata.time_column)
        kv("sort_applied", state.data_metadata.sort_applied)
    kv("prompt", state.prompt)
    if state.enriched_context:
        kv("intent", state.enriched_context.resolved_intent)


# ═══════════════════════════════════════════════════════════════════════════════
#  OUTPUT PRINTERS  (what each agent writes to state)
# ═══════════════════════════════════════════════════════════════════════════════

def out_nlu(state: LoanState) -> None:
    section("OUTPUT → state.nlu", "◂")
    nlu = state.nlu
    if nlu is None:
        warn("state.nlu is None")
        return
    kv("intent", nlu.intent)
    kv("sub_intent", nlu.sub_intent)
    kv("entities", nlu.entities)
    kv("temporal", f"{nlu.temporal.type}: {nlu.temporal.start} → {nlu.temporal.end}" if nlu.temporal else None)
    kv("filters", nlu.filters)
    kv("group_by", nlu.group_by)
    kv("sort_by", nlu.sort_by)
    kv("limit", nlu.limit)
    kv("confidence", nlu.confidence)
    kv("ambiguities", nlu.ambiguities)


def out_context(state: LoanState) -> None:
    section("OUTPUT → state.enriched_context", "◂")
    ctx = state.enriched_context
    if ctx is None:
        warn("state.enriched_context is None")
        return
    kv("resolved_intent", ctx.resolved_intent)
    kv("resolved_entities", ctx.resolved_entities)
    kv("resolved_temporal", ctx.resolved_temporal)
    kv("resolved_filters", ctx.resolved_filters)
    kv("resolved_group_by", ctx.resolved_group_by)
    kv("resolved_sort_by", ctx.resolved_sort_by)
    kv("applied_rules", ctx.applied_rules)
    kv("conversation_ctx", ctx.conversation_context or "(first turn)")


def out_schema(state: LoanState) -> None:
    section("OUTPUT → state.schema_info", "◂")
    si = state.schema_info
    if si is None:
        warn("state.schema_info is None")
        return
    kv("tables_found", len(si.relevant_tables))
    for ts in si.relevant_tables:
        cols = [c["name"] for c in ts.columns]
        sub_highlight(f"[{ts.db}.{ts.table}]  ~{ts.row_estimate} rows")
        sub(f"columns : {cols}")
    kv("join_hints", len(si.join_hints))
    for jh in si.join_hints:
        sub(jh.get("hint", ""))
    kv("term_mappings", len(si.term_mappings))
    for tm in si.term_mappings[:5]:
        sub(f"'{tm.get('term')}' → {tm.get('db')}.{tm.get('table')}.{tm.get('column')}")
    if len(si.term_mappings) > 5:
        sub(f"... ({len(si.term_mappings) - 5} more)")


def out_plan(state: LoanState) -> None:
    section("OUTPUT → state.query_plan", "◂")
    plan = state.query_plan
    if plan is None:
        warn("state.query_plan is None")
        return
    kv("merge_strategy", plan.merge_strategy)
    kv("merge_key", plan.merge_key)
    kv("estimated_cost", plan.total_estimated_cost)
    kv("subqueries", len(plan.subqueries))
    for sq in plan.subqueries:
        sub_highlight(f"[{sq.id}]  db={sq.db}  parallel_group={sq.parallel_group}")
        sub(f"tables   : {sq.tables}")
        sub(f"metrics  : {sq.metrics}")
        sub(f"group_by : {sq.group_by}")
        sub(f"order_by : {sq.order_by}   limit : {sq.limit}")
        sub(f"depends  : {sq.depends_on}")


def out_sql(state: LoanState) -> None:
    section("OUTPUT → state.generated_sql", "◂")
    if not state.generated_sql:
        warn("generated_sql is empty")
        return
    for gq in state.generated_sql:
        sub_highlight(f"[{gq.subquery_id}]  db={gq.db}")
        # Show full SQL with nice indentation
        sql_lines = gq.sql.strip().split("\n")
        for i, line in enumerate(sql_lines):
            if i == 0:
                sub(f"SQL : {line}")
            else:
                sub(f"      {line}")
        sub(f"params         : {gq.params}")
        sub(f"expected_cols  : {gq.expected_columns}")


def out_validated(state: LoanState) -> None:
    section("OUTPUT → state.validated_sql", "◂")
    gen_count = len(state.generated_sql)
    pass_count = len(state.validated_sql)
    fail_count = gen_count - pass_count

    kv("generated", gen_count)
    kv("passed", f"{C.GREEN}{pass_count}{C.RESET}" if pass_count else f"{C.RED}0{C.RESET}")
    kv("rejected", f"{C.RED}{fail_count}{C.RESET}" if fail_count else "0")

    if fail_count:
        print()
        sub_highlight("Rejections:")
        for err in state.errors:
            if err.get("agent") == "validator":
                sub(f"[{err.get('subquery_id')}] {err.get('reason')}")

    for vq in state.validated_sql:
        print()
        sub_highlight(f"[{vq.subquery_id}]  db={vq.db}")
        sql_lines = vq.sql.strip().split("\n")
        for i, line in enumerate(sql_lines):
            if i == 0:
                sub(f"Final SQL : {line}")
            else:
                sub(f"            {line}")
        sub(f"Final params   : {vq.params}")
        sub(f"Security notes : {vq.security_notes}")


def out_results(state: LoanState) -> None:
    section("OUTPUT → state.raw_results", "◂")
    if not state.raw_results:
        warn("raw_results is empty")
        return
    for qr in state.raw_results:
        src = f"{C.CYAN}CACHE{C.RESET}" if qr.from_cache else f"{qr.execution_time_ms}ms"
        print()
        sub_highlight(f"[{qr.subquery_id}]  db={qr.db}  │  {qr.row_count} row(s)  │  {src}")
        print()
        render_table(qr.columns, qr.rows)


def out_quality(state: LoanState) -> None:
    section("OUTPUT → state.quality_report + state.cleaned_data", "◂")
    qr = state.quality_report
    if qr is None:
        warn("quality_report is None")
        return

    # Quality grade with color
    grade_colors = {
        "excellent": C.GREEN, "good": C.GREEN, "fair": C.YELLOW,
        "poor": C.RED, "empty": C.DIM,
    }
    gc = grade_colors.get(qr.overall_quality, C.RESET)
    kv("overall_quality", f"{gc}{C.BOLD}{qr.overall_quality.upper()}{C.RESET}")
    kv("total_rows", qr.total_rows)
    kv("total_columns", qr.total_columns)
    kv("rows_removed", qr.rows_removed)
    kv("cleaned_rows", len(state.cleaned_data))

    # Column quality summary
    if qr.column_quality:
        print()
        sub_highlight("Column Quality:")
        for cq in qr.column_quality:
            parts = [f"nulls={cq.null_count} ({cq.null_percentage}%)"]
            if cq.outlier_count:
                parts.append(f"outliers={cq.outlier_count}")
            if cq.imputed:
                parts.append(f"imputed={cq.impute_strategy}")
            sub(f"{cq.column:<20} {', '.join(parts)}")

    # Consistency issues
    if qr.consistency_issues:
        print()
        sub_highlight(f"Consistency Issues ({len(qr.consistency_issues)}):")
        for ci in qr.consistency_issues[:5]:
            sev_color = C.RED if ci.severity == "error" else C.YELLOW
            sub(f"{sev_color}[{ci.severity}]{C.RESET} row {ci.row_index}: {ci.description}")
        if len(qr.consistency_issues) > 5:
            sub(f"... ({len(qr.consistency_issues) - 5} more)")


def out_normalizer(state: LoanState) -> None:
    section("OUTPUT → state.normalized_data + state.data_metadata", "◂")
    md = state.data_metadata
    if md is None:
        warn("data_metadata is None")
        return

    kv("row_count", md.row_count)
    kv("primary_metric", md.primary_metric)
    kv("primary_dimension", md.primary_dimension)
    kv("time_column", md.time_column)
    kv("sort_applied", md.sort_applied)

    # Column metadata table
    if md.columns:
        print()
        sub_highlight("Column Metadata:")
        for cm in md.columns:
            flags = []
            if cm.is_metric:
                flags.append(f"{C.GREEN}metric{C.RESET}")
            if cm.is_dimension:
                flags.append(f"{C.BLUE}dimension{C.RESET}")
            flag_str = ", ".join(flags) if flags else f"{C.DIM}—{C.RESET}"
            fmt = cm.format or ""
            sub(f"{cm.name:<20} {cm.type:<12} {cm.display_label:<18} {flag_str}  {C.DIM}{fmt}{C.RESET}")

    # Show normalized data as table
    if state.normalized_data:
        print()
        sub_highlight("Data Preview:")
        cols = sorted(state.normalized_data[0].keys()) if state.normalized_data else []
        render_table(cols, state.normalized_data, max_rows=6)


def out_insight(state: LoanState) -> None:
    section("OUTPUT → state.insights", "◂")
    if not state.insights:
        warn("No insights generated")
        return

    kv("insight_count", len(state.insights))
    print()

    for i, card in enumerate(state.insights, 1):
        sev_colors = {
            "positive": C.GREEN, "negative": C.RED,
            "neutral": C.CYAN, "warning": C.YELLOW,
        }
        sev_icons = {
            "positive": "▲", "negative": "▼",
            "neutral": "●", "warning": "⚠",
        }
        sc = sev_colors.get(card.severity, C.RESET)
        si = sev_icons.get(card.severity, "•")

        sub_highlight(f"{sc}{si}{C.RESET}  Insight {i}: {C.BOLD}{card.title}{C.RESET}")
        sub(f"   {card.body}")
        parts = [f"severity={sc}{card.severity}{C.RESET}"]
        if card.metric:
            parts.append(f"metric={card.metric}")
        if card.delta is not None:
            parts.append(f"delta={card.delta:+.1f}%")
        if card.delta_direction:
            parts.append(f"direction={card.delta_direction}")
        sub(f"   {', '.join(parts)}")
        print()


# ═══════════════════════════════════════════════════════════════════════════════
#  AGENT REGISTRY
# ═══════════════════════════════════════════════════════════════════════════════

# Colors cycle through agents for visual distinction
AGENT_COLORS = [
    C.CYAN, C.GREEN, C.YELLOW, C.BLUE, C.MAGENTA,
    C.CYAN, C.GREEN, C.YELLOW, C.BLUE, C.MAGENTA,
]

AGENT_DEFS = [
    {
        "number": "01", "name": "NLU (Natural Language Understanding)",
        "purpose": "Parse user prompt into intent, entities, temporal refs, and filters",
        "module": "a01_nlu", "in_fn": in_nlu, "out_fn": out_nlu,
    },
    {
        "number": "02", "name": "Context Enrichment",
        "purpose": "Resolve pronouns, inherit temporal context, apply role-based auto-filters",
        "module": "a02_context", "in_fn": in_context, "out_fn": out_context,
    },
    {
        "number": "03", "name": "Schema Registry",
        "purpose": "Look up relevant DB tables and column metadata for resolved entities",
        "module": "a03_schema", "in_fn": in_schema, "out_fn": out_schema,
    },
    {
        "number": "04", "name": "Query Planner",
        "purpose": "Build QueryExecutionPlan with subqueries, merge strategy, and parallelism",
        "module": "a04_planner", "in_fn": in_planner, "out_fn": out_plan,
    },
    {
        "number": "05", "name": "SQL Generator",
        "purpose": "Convert each SubquerySpec into parameterized SQL ($1, $2 style)",
        "module": "a05_sql_gen", "in_fn": in_sqlgen, "out_fn": out_sql,
    },
    {
        "number": "06", "name": "SQL Validator",
        "purpose": "Security gate — banned patterns, RBAC access, row-filter injection, LIMIT",
        "module": "a06_validator", "in_fn": in_validator, "out_fn": out_validated,
    },
    {
        "number": "07", "name": "DB Executor",
        "purpose": "Execute validated SQL against PostgreSQL, respect parallel groups, cache results",
        "module": "a07_executor", "in_fn": in_executor, "out_fn": out_results,
    },
    {
        "number": "08", "name": "Data Quality",
        "purpose": "Assess nulls, outliers, consistency; impute missing values; grade quality",
        "module": "a08_quality", "in_fn": in_quality, "out_fn": out_quality,
    },
    {
        "number": "09", "name": "Normalizer",
        "purpose": "Merge result sets, infer types, generate display labels, sort by intent",
        "module": "a09_normalizer", "in_fn": in_normalizer, "out_fn": out_normalizer,
    },
    {
        "number": "10", "name": "Insight Generator",
        "purpose": "Analyze normalized data and produce 2-4 AI-driven insight cards",
        "module": "a10_insight", "in_fn": in_insight, "out_fn": out_insight,
    },
]


# ═══════════════════════════════════════════════════════════════════════════════
#  PIPELINE RUNNER
# ═══════════════════════════════════════════════════════════════════════════════

async def run_pipeline(scenario: dict) -> tuple[LoanState, float]:
    """Run the full 10-agent pipeline for a single scenario."""
    from backend.agents import (
        a01_nlu, a02_context, a03_schema,
        a04_planner, a05_sql_gen, a06_validator, a07_executor,
        a08_quality, a09_normalizer, a10_insight,
    )

    MODULE_MAP = {
        "a01_nlu":        a01_nlu,
        "a02_context":    a02_context,
        "a03_schema":     a03_schema,
        "a04_planner":    a04_planner,
        "a05_sql_gen":    a05_sql_gen,
        "a06_validator":  a06_validator,
        "a07_executor":   a07_executor,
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

    pipeline_start = time.perf_counter()

    for i, agent_def in enumerate(AGENT_DEFS):
        color = AGENT_COLORS[i]
        agent_header(agent_def["number"], agent_def["name"], agent_def["purpose"], color)

        # Show INPUT
        agent_def["in_fn"](state)

        # Run the agent
        module = MODULE_MAP[agent_def["module"]]
        t0 = time.perf_counter()
        try:
            state = await module.run(state)
            elapsed = time.perf_counter() - t0
        except Exception as exc:
            elapsed = time.perf_counter() - t0
            fail_line(elapsed, f"{type(exc).__name__}: {exc}")
            break

        # Show OUTPUT
        agent_def["out_fn"](state)
        status_line(elapsed, state.total_tokens)

    total_elapsed = time.perf_counter() - pipeline_start
    return state, total_elapsed


# ═══════════════════════════════════════════════════════════════════════════════
#  TEST SCENARIOS
# ═══════════════════════════════════════════════════════════════════════════════

SCENARIOS = [
    {
        # Admin: no row filters, no date params, operations DB.
        # Produces exactly 5 rows — one per product type seeded.
        # Simple COUNT(*) GROUP BY → SQL Generator reliably correct.
        "title": "Admin: Loan Application Count by Product Type",
        "prompt": "How many loan applications are there for each product type?",
        "user_role": "admin",
        "user_id": 5,
        "branch_id": None,
        "session_id": "test-admin-001",
    },
    {
        # Auditor: no row filters, risk DB.
        # Produces exactly 4 rows — one per risk category seeded (low/medium/high/very_high).
        # AVG(risk_score) + COUNT(*) → meaningful numbers, clean quality grade.
        "title": "Auditor: Average Risk Score by Risk Category",
        "prompt": "Show me the average risk score for each risk category",
        "user_role": "auditor",
        "user_id": 4,
        "branch_id": None,
        "session_id": "test-auditor-001",
    },
]


# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════════════════════

async def main() -> None:
    # Initialize Redis (needed by Agent 07 executor + Agent 03 schema registry)
    from backend.services.cache import init_redis
    await init_redis()

    banner("LOAN INTELLIGENCE PLATFORM  —  Full Pipeline Visualizer (Agents 01-10)")
    print()
    print(f"  {C.WHITE}Scenarios  :{C.RESET} {len(SCENARIOS)}")
    print(f"  {C.WHITE}Scenario 1 :{C.RESET} Admin   — Loan Application Count by Product Type")
    print(f"  {C.WHITE}Scenario 2 :{C.RESET} Auditor — Average Risk Score by Risk Category")
    print()
    print(f"  {C.WHITE}Agents     :{C.RESET} 01-NLU → 02-Context → 03-Schema → 04-Planner → 05-SQLGen")
    print(f"               06-Validator → 07-Executor → 08-Quality → 09-Normalizer → 10-Insight")
    print()

    for idx, scenario in enumerate(SCENARIOS, 1):
        scenario_header(
            f"SCENARIO {idx} — {scenario['title']}",
            scenario["prompt"],
            scenario["user_role"],
            scenario["user_id"],
            scenario["branch_id"],
        )

        final_state, total_elapsed = await run_pipeline(scenario)
        summary_box(final_state, total_elapsed)

        # Separator between scenarios
        if idx < len(SCENARIOS):
            print()
            print(f"  {C.DIM}{'▪ ' * (W // 2 - 1)}{C.RESET}")

    banner("ALL SCENARIOS COMPLETE")
    print()


if __name__ == "__main__":
    asyncio.run(main())
