"""Async runner for the 200-prompt evaluation benchmark.

Usage:
    python -m backend.eval.runner --tag baseline
    python -m backend.eval.runner --tag baseline --limit 10 --filter-tier 1,2
    python -m backend.eval.runner --tag rbac_check --filter-tag rbac

The runner calls run_pipeline() for each case, scores all five layers, and
writes a markdown report to docs/eval/{tag}_report.md.
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from datetime import datetime
from pathlib import Path

import structlog

# Ensure project root is on the path when run as a module
_ROOT = Path(__file__).parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from backend.eval.benchmark import BENCHMARK, BenchmarkCase
from backend.eval.scorer import PromptScore, aggregate_pas, score_case, PAS_WEIGHTS
from backend.db.engines import init_engines, dispose_engines
from backend.services.cache import init_redis, close_redis
from backend.services.schema_registry import discover_all_schemas
from backend.flow.loan_flow import run_pipeline
from backend.flow.error_handler import classify_pipeline_result
from backend.models.state import LoanState


# ---------------------------------------------------------------------------
# Per-case execution
# ---------------------------------------------------------------------------

async def _run_one(case: BenchmarkCase, timeout: float) -> PromptScore:
    t0 = time.monotonic()
    try:
        state: LoanState = await asyncio.wait_for(
            run_pipeline(
                prompt=case.prompt,
                session_id=f"eval_{case.id}",
                user_id=case.user_id,
                user_role=case.role,
                branch_id=case.branch_id,
            ),
            timeout=timeout,
        )
        duration_ms = (time.monotonic() - t0) * 1000
        pipeline_status = classify_pipeline_result(state)
        return score_case(case, state, pipeline_status, duration_ms)
    except asyncio.TimeoutError:
        duration_ms = (time.monotonic() - t0) * 1000
        return score_case(
            case, LoanState(), "runner_timeout", duration_ms,
            error=f"Timed out after {timeout}s",
        )
    except Exception as exc:
        duration_ms = (time.monotonic() - t0) * 1000
        return score_case(
            case, LoanState(), "runner_error", duration_ms,
            error=str(exc)[:300],
        )


# ---------------------------------------------------------------------------
# Batch runner with concurrency control
# ---------------------------------------------------------------------------

async def run_benchmark(
    cases: list[BenchmarkCase],
    concurrency: int,
    timeout: float,
) -> list[PromptScore]:
    results: list[PromptScore] = []
    total = len(cases)
    sem = asyncio.Semaphore(concurrency)
    counter = {"done": 0}

    async def _guarded(case: BenchmarkCase) -> PromptScore:
        async with sem:
            result = await _run_one(case, timeout)
        counter["done"] += 1
        icon = "+" if result.pas >= 0.8 else "-"
        print(
            f"  [{counter['done']:>3}/{total}] {icon} #{result.id:<3} "
            f"PAS={result.pas:.2f} ({result.pipeline_status:15}) "
            f"{result.prompt[:55]}",
            flush=True,
        )
        return result

    results = await asyncio.gather(*[_guarded(c) for c in cases])
    results = sorted(results, key=lambda r: r.id)
    return list(results)


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------

def _avg(vals: list[float]) -> float:
    return round(sum(vals) / len(vals), 3) if vals else 0.0


def _write_report(results: list[PromptScore], tag: str, output_path: Path) -> None:
    if not results:
        return
    today = datetime.now().strftime("%Y-%m-%d")
    total = len(results)

    pas_scores   = [r.pas    for r in results]
    nlu_scores   = [r.nlu    for r in results]
    sch_scores   = [r.schema for r in results]
    sql_scores   = [r.sql    for r in results]
    wid_scores   = [r.widget for r in results]
    dat_scores   = [r.data   for r in results]

    avg_pas = _avg(pas_scores)
    passed  = sum(1 for p in pas_scores if p >= 0.8)
    errors  = sum(1 for r in results if r.pipeline_status in ("runner_error", "runner_timeout"))

    lines: list[str] = [
        f"# Pipeline Accuracy Report — {tag} ({today})",
        "",
        "## Summary",
        "",
        "| Metric | Score |",
        "|--------|-------|",
        f"| **PAS** | **{avg_pas:.3f}** |",
        f"| NLU (w={PAS_WEIGHTS['nlu']}) | {_avg(nlu_scores):.3f} |",
        f"| Schema (w={PAS_WEIGHTS['schema']}) | {_avg(sch_scores):.3f} |",
        f"| SQL (w={PAS_WEIGHTS['sql']}) | {_avg(sql_scores):.3f} |",
        f"| Widget (w={PAS_WEIGHTS['widget']}) | {_avg(wid_scores):.3f} |",
        f"| Data (w={PAS_WEIGHTS['data']}) | {_avg(dat_scores):.3f} |",
        f"| Total prompts | {total} |",
        f"| Pass (PAS ≥ 0.80) | {passed} ({100 * passed // total if total else 0}%) |",
        f"| Fail | {total - passed - errors} |",
        f"| Runner errors / timeouts | {errors} |",
        "",
    ]

    # --- Per-tier breakdown ---
    tiers = sorted({r.tier for r in results})
    lines += [
        "## Per-Tier Breakdown",
        "",
        "| Tier | Count | PAS | NLU | Schema | SQL | Widget | Data |",
        "|------|-------|-----|-----|--------|-----|--------|------|",
    ]
    for t in tiers:
        tr = [r for r in results if r.tier == t]
        lines.append(
            f"| {t} | {len(tr)} | {_avg([r.pas for r in tr]):.3f} "
            f"| {_avg([r.nlu for r in tr]):.3f} "
            f"| {_avg([r.schema for r in tr]):.3f} "
            f"| {_avg([r.sql for r in tr]):.3f} "
            f"| {_avg([r.widget for r in tr]):.3f} "
            f"| {_avg([r.data for r in tr]):.3f} |"
        )
    lines.append("")

    # --- Per-role breakdown ---
    roles = sorted({r.role for r in results})
    lines += [
        "## Per-Role Breakdown",
        "",
        "| Role | Count | PAS | NLU | Schema | SQL | Widget | Data |",
        "|------|-------|-----|-----|--------|-----|--------|------|",
    ]
    for role in roles:
        rr = [r for r in results if r.role == role]
        lines.append(
            f"| {role} | {len(rr)} | {_avg([r.pas for r in rr]):.3f} "
            f"| {_avg([r.nlu for r in rr]):.3f} "
            f"| {_avg([r.schema for r in rr]):.3f} "
            f"| {_avg([r.sql for r in rr]):.3f} "
            f"| {_avg([r.widget for r in rr]):.3f} "
            f"| {_avg([r.data for r in rr]):.3f} |"
        )
    lines.append("")

    # --- Per-tag breakdown ---
    all_tags = sorted({t for r in results for t in r.tags})
    lines += [
        "## Per-Tag Breakdown",
        "",
        "| Tag | Count | PAS | Worst Layer |",
        "|-----|-------|-----|-------------|",
    ]
    for tag_name in all_tags:
        tr = [r for r in results if tag_name in r.tags]
        layer_avgs = {
            "NLU":    _avg([r.nlu    for r in tr]),
            "Schema": _avg([r.schema for r in tr]),
            "SQL":    _avg([r.sql    for r in tr]),
            "Widget": _avg([r.widget for r in tr]),
            "Data":   _avg([r.data   for r in tr]),
        }
        worst = min(layer_avgs, key=lambda k: layer_avgs[k])
        lines.append(
            f"| {tag_name} | {len(tr)} | {_avg([r.pas for r in tr]):.3f} "
            f"| {worst} ({layer_avgs[worst]:.3f}) |"
        )
    lines.append("")

    # --- Failing prompts ---
    case_by_id = {c.id: c for c in BENCHMARK}
    failing = [r for r in results if r.pas < 0.8 and r.pipeline_status not in ("runner_error", "runner_timeout")]
    if failing:
        lines += [
            f"## Failing Prompts (PAS < 0.80, {len(failing)} total)",
            "",
            "| ID | Prompt | Role | Exp Intent | Act Intent | Exp Tables | Act Tables | Exp Widget | Act Widget | PAS | Worst Layer |",
            "|----|--------|------|-----------|-----------|-----------|-----------|-----------|-----------|-----|------------|",
        ]
        for r in failing:
            c = case_by_id.get(r.id)
            exp_intent = c.expected_intent if c else "?"
            exp_tables = ",".join(c.expected_tables) if c else "?"
            exp_widget = c.expected_widget_type if c else "?"
            layer_scores = {"NLU": r.nlu, "Schema": r.schema, "SQL": r.sql, "Widget": r.widget, "Data": r.data}
            worst = min(layer_scores, key=lambda k: layer_scores[k])
            prompt_short = r.prompt[:35].replace("|", "/")
            lines.append(
                f"| {r.id} | {prompt_short} | {r.role} "
                f"| {exp_intent} | {r.actual_intent or '?'} "
                f"| {exp_tables} | {','.join(r.actual_tables) or '-'} "
                f"| {exp_widget} | {r.actual_widget or '?'} "
                f"| {r.pas:.2f} | {worst} ({layer_scores[worst]:.2f}) |"
            )
        lines.append("")

    # --- Runner errors ---
    errored = [r for r in results if r.pipeline_status in ("runner_error", "runner_timeout")]
    if errored:
        lines += [
            f"## Runner Errors ({len(errored)} total)",
            "",
            "| ID | Prompt | Status | Error |",
            "|----|--------|--------|-------|",
        ]
        for r in errored:
            lines.append(
                f"| {r.id} | {r.prompt[:35].replace('|', '/')} "
                f"| {r.pipeline_status} | {(r.error or '')[:100]} |"
            )
        lines.append("")

    # --- Full results ---
    lines += [
        "## All Results",
        "",
        "| ID | Prompt | Tier | Role | PAS | NLU | Schema | SQL | Widget | Data | Status | ms |",
        "|----|--------|------|------|-----|-----|--------|-----|--------|------|--------|----|",
    ]
    for r in results:
        lines.append(
            f"| {r.id} | {r.prompt[:30].replace('|','/')} | {r.tier} | {r.role} "
            f"| {r.pas:.2f} | {r.nlu:.1f} | {r.schema:.2f} | {r.sql:.1f} "
            f"| {r.widget:.1f} | {r.data:.1f} | {r.pipeline_status} | {r.duration_ms:.0f} |"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n  Report saved -> {output_path}")


# ---------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------

def _filter_cases(cases: list[BenchmarkCase], args: argparse.Namespace) -> list[BenchmarkCase]:
    if args.filter_tier:
        tiers = {int(t.strip()) for t in args.filter_tier.split(",")}
        cases = [c for c in cases if c.tier in tiers]
    if args.filter_role:
        cases = [c for c in cases if c.role == args.filter_role.strip()]
    if args.filter_tag:
        cases = [c for c in cases if args.filter_tag.strip() in c.tags]
    if args.limit and args.limit > 0:
        cases = cases[: args.limit]
    return cases


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run pipeline eval benchmark and write a markdown accuracy report."
    )
    parser.add_argument("--tag", default="run",
                        help="Label for this run — used in the output filename (default: run)")
    parser.add_argument("--filter-tier", default="",
                        help="Comma-separated tier numbers, e.g. '1,2'")
    parser.add_argument("--filter-role", default="",
                        help="Single role to include, e.g. 'telecaller'")
    parser.add_argument("--filter-tag", default="",
                        help="Single tag to include, e.g. 'rbac'")
    parser.add_argument("--limit", type=int, default=0,
                        help="Run only the first N cases (0 = all)")
    parser.add_argument("--concurrency", type=int, default=1,
                        help="Max parallel pipeline runs (default 1 — avoids LLM rate limits)")
    parser.add_argument("--timeout", type=float, default=120.0,
                        help="Per-prompt timeout in seconds (default 120)")
    parser.add_argument("--output", default="",
                        help="Output path (default docs/eval/{tag}_report.md)")
    args = parser.parse_args()

    cases = _filter_cases(list(BENCHMARK), args)
    if not cases:
        print("No cases matched the specified filters.")
        sys.exit(1)

    output_path = (
        Path(args.output) if args.output
        else Path(f"docs/eval/{args.tag}_report.md")
    )

    print(f"\nEval benchmark: {len(cases)} prompts | concurrency={args.concurrency} | timeout={args.timeout}s")
    print(f"Output:         {output_path}\n")

    # Silence pipeline logs during benchmark
    import logging as _logging
    structlog.configure(
        processors=[structlog.processors.JSONRenderer()],
        wrapper_class=structlog.make_filtering_bound_logger(_logging.CRITICAL),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )

    # --- Setup ---
    await init_engines()
    try:
        await init_redis()
    except Exception:
        print("  [warn] Redis unavailable — cache disabled for this run\n")
    await discover_all_schemas()

    # --- Run ---
    try:
        results = await run_benchmark(cases, args.concurrency, args.timeout)
    finally:
        await dispose_engines()
        try:
            await close_redis()
        except Exception:
            pass

    # --- Report ---
    _write_report(results, args.tag, output_path)

    pas_scores = [r.pas for r in results]
    avg_pas = sum(pas_scores) / len(pas_scores) if pas_scores else 0.0
    passed = sum(1 for p in pas_scores if p >= 0.8)
    errors = sum(1 for r in results if r.pipeline_status in ("runner_error", "runner_timeout"))

    print(
        f"\n{'='*60}\n"
        f"  PAS = {avg_pas:.3f}  |  "
        f"{passed}/{len(results)} passed (>=0.80)  |  "
        f"{errors} errors\n"
        f"{'='*60}\n"
    )


if __name__ == "__main__":
    asyncio.run(main())
