"""
Generate docs/PIPELINE_REPORT.md by running 12 benchmark queries
(4 topics x 3 levels) through the full 10-agent pipeline silently
and capturing the SQL, output table, and LLM insight cards.

Usage (from project root, with docker compose up -d):
    .venv\Scripts\python.exe scripts\run_report.py
"""

import asyncio
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.models.state import LoanState  # noqa: E402

# ── 12 scenarios: 4 topics x 3 escalating queries ─────────────────────────────

TOPICS = [
    {
        "title": "Disbursements (operations DB)",
        "queries": [
            {
                "label": "A",
                "prompt": "Show me total loan disbursements overall",
                "user_role": "manager", "user_id": 3, "branch_id": 2,
                "session_id": "report-dis-001",
            },
            {
                "label": "B",
                "prompt": "Show me total disbursements by branch",
                "user_role": "manager", "user_id": 3, "branch_id": 2,
                "session_id": "report-dis-002",
            },
            {
                "label": "C",
                "prompt": "Show me total disbursements by branch and product type for the last 3 months",
                "user_role": "manager", "user_id": 3, "branch_id": 2,
                "session_id": "report-dis-003",
            },
        ],
    },
    {
        "title": "NPA & Risk (risk DB)",
        "queries": [
            {
                "label": "A",
                "prompt": "Show me total NPA accounts overall",
                "user_role": "admin", "user_id": 5, "branch_id": None,
                "session_id": "report-npa-001",
            },
            {
                "label": "B",
                "prompt": "Show me NPA rate grouped by product type",
                "user_role": "admin", "user_id": 5, "branch_id": None,
                "session_id": "report-npa-002",
            },
            {
                "label": "C",
                "prompt": "What is the NPA rate trend by product type over the last 6 months",
                "user_role": "admin", "user_id": 5, "branch_id": None,
                "session_id": "report-npa-003",
            },
        ],
    },
    {
        "title": "Lead Pipeline (leads DB)",
        "queries": [
            {
                "label": "A",
                "prompt": "Show me total leads count overall",
                "user_role": "manager", "user_id": 3, "branch_id": 2,
                "session_id": "report-lead-001",
            },
            {
                "label": "B",
                "prompt": "Show me lead count grouped by source",
                "user_role": "manager", "user_id": 3, "branch_id": 2,
                "session_id": "report-lead-002",
            },
            {
                "label": "C",
                "prompt": "Show me lead count grouped by source and status for this month",
                "user_role": "manager", "user_id": 3, "branch_id": 2,
                "session_id": "report-lead-003",
            },
        ],
    },
    {
        "title": "EMI Collections (operations DB)",
        "queries": [
            {
                "label": "A",
                "prompt": "Show me total EMI collected overall",
                "user_role": "admin", "user_id": 5, "branch_id": None,
                "session_id": "report-emi-001",
            },
            {
                "label": "B",
                "prompt": "Show me EMI collected grouped by branch",
                "user_role": "admin", "user_id": 5, "branch_id": None,
                "session_id": "report-emi-002",
            },
            {
                "label": "C",
                "prompt": "Show me EMI collection rate by branch and loan type for the last 3 months",
                "user_role": "admin", "user_id": 5, "branch_id": None,
                "session_id": "report-emi-003",
            },
        ],
    },
]


# ── silent pipeline runner (no stdout printing) ────────────────────────────────

async def run_pipeline(scenario: dict) -> LoanState:
    from backend.agents import (
        a01_nlu, a02_context, a03_schema,
        a04_planner, a05_sql_gen, a06_validator, a07_executor,
        a08_quality, a09_normalizer, a10_insight,
    )
    agents = [
        a01_nlu, a02_context, a03_schema, a04_planner,
        a05_sql_gen, a06_validator, a07_executor,
        a08_quality, a09_normalizer, a10_insight,
    ]
    state = LoanState(
        prompt=scenario["prompt"],
        session_id=scenario["session_id"],
        user_id=scenario["user_id"],
        user_role=scenario["user_role"],
        branch_id=scenario["branch_id"],
    )
    for agent in agents:
        try:
            state = await agent.run(state)
        except Exception as exc:
            print(f"        [FAIL] {agent.__name__.split('.')[-1]}: {exc}")
            break
    return state


# ── markdown formatters ────────────────────────────────────────────────────────

def _md_table(columns: list[str], rows: list[dict], max_rows: int = 20) -> str:
    if not rows:
        return "_No results returned._"
    display = rows[:max_rows]
    header = "| " + " | ".join(str(c) for c in columns) + " |"
    sep    = "|" + "|".join([" --- "] * len(columns)) + "|"
    body   = [
        "| " + " | ".join(str(row.get(col, "")) for col in columns) + " |"
        for row in display
    ]
    table = "\n".join([header, sep] + body)
    if len(rows) > max_rows:
        table += f"\n\n_...{len(rows) - max_rows} more rows not shown_"
    return table


def _build_report(topic_results: list) -> str:
    out = []
    out.append("# Pipeline Report — 10-Agent Simulation\n")
    out.append(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}  ")
    out.append("**Pipeline:** Agent 01 NLU → 02 Context → 03 Schema → 04 Planner → 05 SQL Gen → 06 Validator → 07 Executor → 08 Quality → 09 Normalizer → 10 Insight\n")
    out.append("---")

    for t_idx, (topic, q_results) in enumerate(topic_results, 1):
        out.append(f"\n## {t_idx}. {topic['title']}\n")

        for q, state in q_results:
            out.append(f"### {q['label']}) Prompt: \"{q['prompt']}\"\n")

            # SQL
            sqls = state.validated_sql or state.generated_sql
            if sqls:
                for sq in sqls:
                    out.append(f"**Query** (`{sq.db}`):\n\n```sql\n{sq.sql}\n```\n")
            else:
                out.append("**Query:** _No SQL generated — blocked by RBAC or error._\n")

            # Output table
            out.append("**Output Table:**\n")
            if state.raw_results:
                for qr in state.raw_results:
                    if len(state.raw_results) > 1:
                        out.append(f"_`{qr.subquery_id}` ({qr.db}) — {qr.row_count} row(s):_\n")
                    out.append(_md_table(qr.columns, qr.rows))
                    out.append("")
            else:
                out.append("_No results returned._\n")

            # Insights
            out.append("\n**Insights:**\n")
            if state.insights:
                for card in state.insights:
                    delta = ""
                    if card.delta is not None:
                        delta = f" *(delta: {card.delta:+.1f}%, {card.delta_direction})*"
                    out.append(f"- **[{card.severity.upper()}] {card.title}** — {card.body}{delta}")
                out.append("")
            else:
                out.append("_No insight cards generated._\n")

            out.append("---")

    return "\n".join(out)


# ── main ───────────────────────────────────────────────────────────────────────

async def main():
    print("=" * 64)
    print("  PIPELINE REPORT GENERATOR  —  12 queries x 10 agents")
    print("=" * 64)

    topic_results = []
    for topic in TOPICS:
        print(f"\n  >> {topic['title']}")
        q_results = []
        for q in topic["queries"]:
            print(f"     [{q['label']}] {q['prompt'][:55]}...", end="", flush=True)
            state = await run_pipeline(q)
            total_rows = sum(r.row_count for r in state.raw_results)
            n_insights = len(state.insights or [])
            print(f"  rows={total_rows}  insights={n_insights}")
            q_results.append((q, state))
        topic_results.append((topic, q_results))

    report_md = _build_report(topic_results)
    out_path = Path(__file__).resolve().parent.parent / "docs" / "PIPELINE_REPORT.md"
    out_path.write_text(report_md, encoding="utf-8")

    print(f"\n  Report written -> {out_path}")
    print("=" * 64)


if __name__ == "__main__":
    asyncio.run(main())
