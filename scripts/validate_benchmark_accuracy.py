"""
Compare benchmark_prompt_results/prompt_XXX.json to ground truth from seeded PostgreSQL DBs.

Usage (from repo root, venv active, Docker DBs reachable):
    python scripts/validate_benchmark_accuracy.py
    python scripts/validate_benchmark_accuracy.py --results-dir benchmark_prompt_results

Writes: <results-dir>/accuracy_report.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import asyncpg  # noqa: E402 — after sys.path

from backend.config import settings  # noqa: E402


def _strip_sqlalchemy_scheme(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _nums_from_text(text: str | None) -> list[float]:
    """Extract numeric literals from prose (comma thousands allowed)."""
    if not text:
        return []
    out: list[float] = []
    for m in re.finditer(r"-?\d[\d,]*(?:\.\d+)?", text):
        try:
            out.append(float(m.group().replace(",", "")))
        except ValueError:
            continue
    return out


def _almost_eq(a: float, b: float, *, rtol: float = 0.02, atol: float = 0.5) -> bool:
    if math.isnan(a) or math.isnan(b):
        return False
    return math.isclose(a, b, rel_tol=rtol, abs_tol=atol)


def _multiset_approx_match(reference: list[float], text: str, *, rtol: float, atol: float) -> bool:
    """Order-insensitive: each reference value consumed by nearest unused parsed number."""
    if not reference:
        return True
    parsed = _nums_from_text(text)
    if len(parsed) < len(reference):
        return False
    ref_sorted = sorted(reference, reverse=True)
    used = set()
    for target in ref_sorted:
        best_i, best_diff = None, None
        for i, cand in enumerate(parsed):
            if i in used:
                continue
            if _almost_eq(cand, target, rtol=rtol, atol=atol):
                best_i = i
                break
            d = abs(cand - target)
            if best_diff is None or d < best_diff:
                best_diff, best_i = d, i
        if best_i is None:
            return False
        if not _almost_eq(parsed[best_i], target, rtol=rtol, atol=atol):
            return False
        used.add(best_i)
    return True


def _row_count_quality(js: dict[str, Any]) -> int | None:
    qs = js.get("quality_summary")
    if not isinstance(qs, dict):
        return None
    tr = qs.get("total_rows")
    return int(tr) if isinstance(tr, int) else None


def _quality_metric_columns(js: dict[str, Any]) -> list[str]:
    qs = js.get("quality_summary")
    if not isinstance(qs, dict):
        return []
    cols = qs.get("column_quality") or []
    if not isinstance(cols, list):
        return []
    names: list[str] = []
    for c in cols:
        if isinstance(c, dict) and isinstance(c.get("column"), str):
            names.append(c["column"].lower())
    return names


async def _connect_all() -> dict[str, Any]:
    return {
        "leads": await asyncpg.connect(
            _strip_sqlalchemy_scheme(settings.leads_db_url), timeout=15
        ),
        "operations": await asyncpg.connect(
            _strip_sqlalchemy_scheme(settings.operations_db_url), timeout=15
        ),
        "risk": await asyncpg.connect(_strip_sqlalchemy_scheme(settings.risk_db_url), timeout=15),
        "audit": await asyncpg.connect(_strip_sqlalchemy_scheme(settings.audit_db_url), timeout=15),
    }


async def _close_all(conns: dict[str, Any]) -> None:
    for c in conns.values():
        await c.close()


def _snapshot_date(summary: dict[str, Any] | None) -> date | None:
    """Anchor relative-date prompts to benchmark capture time."""
    if not summary:
        return None
    raw = summary.get("started_at")
    if isinstance(raw, str):
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if dt.tzinfo:
            dt = dt.astimezone(timezone.utc)
        return dt.date()
    return None


def _last_month_bounds(anchor: date) -> tuple[datetime, datetime]:
    """[start_inc, end_exc) UTC for anchor's calendar previous month."""
    first_this_month = anchor.replace(day=1)
    last_prev_month_end = datetime.combine(
        first_this_month, datetime.min.time(), tzinfo=timezone.utc
    ) - timedelta(days=1)
    first_prev_month = last_prev_month_end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end_exc = datetime.combine(first_this_month, datetime.min.time(), tzinfo=timezone.utc)
    return first_prev_month, end_exc


@dataclass
class RefEvidence:
    kind: str  # "scalar_int" | "row_count" | "multiset" | "composite" | "skipped"
    detail: dict[str, Any]


async def compute_reference(idx: int, c: dict[str, Any], anchor: date | None) -> RefEvidence | None:
    """Return DB-backed evidence used to judge correctness (None → inconclusive-only)."""

    async def _sv(dbn: str, sql: str, *bind: Any) -> Any:
        if bind:
            return await c[dbn].fetchval(sql, *bind)
        return await c[dbn].fetchval(sql)

    async def _fq(dbn: str, sql: str, *bind: Any) -> Any:
        if bind:
            return await c[dbn].fetch(sql, *bind)
        return await c[dbn].fetch(sql)

    def dec(x: Any) -> float | int:
        if isinstance(x, Decimal):
            return float(x)
        if isinstance(x, (int, float)):
            return x
        raise TypeError(x)

    # --- Tier 1 (1–25) ---
    if idx == 1:
        return RefEvidence("scalar_int", {"value": dec(await _sv("leads", "SELECT COUNT(*) FROM leads"))})
    if idx == 2:
        return RefEvidence(
            "scalar_int", {"value": dec(await _sv("operations", "SELECT COUNT(*) FROM loan_applications"))}
        )
    if idx == 3:
        return RefEvidence(
            "scalar_int", {"value": dec(await _sv("operations", "SELECT COUNT(*) FROM disbursements"))}
        )
    if idx == 4:
        return RefEvidence(
            "scalar_int", {"value": dec(await _sv("risk", "SELECT COUNT(*) FROM risk_assessments"))}
        )
    if idx == 5:
        return RefEvidence("scalar_int", {"value": dec(await _sv("risk", "SELECT COUNT(*) FROM defaults"))})
    if idx == 6:
        return RefEvidence(
            "scalar_int", {"value": dec(await _sv("risk", "SELECT COUNT(*) FROM portfolio_risk"))}
        )
    if idx == 7:
        rows = await _fq("leads", "SELECT DISTINCT status FROM leads ORDER BY status")
        return RefEvidence(
            "row_count", {"sql_rows": len(rows), "labels": [r["status"] for r in rows]}
        )
    if idx == 8:
        rows = await _fq(
            "operations",
            "SELECT DISTINCT product_type FROM loan_applications ORDER BY product_type",
        )
        return RefEvidence(
            "row_count", {"sql_rows": len(rows), "labels": [r["product_type"] for r in rows]}
        )
    if idx == 9:
        rows = await _fq("operations", "SELECT DISTINCT method FROM disbursements ORDER BY method")
        return RefEvidence(
            "row_count", {"sql_rows": len(rows), "labels": [r["method"] for r in rows]}
        )
    if idx == 10:
        rows = await _fq(
            "risk", "SELECT DISTINCT risk_category FROM risk_assessments ORDER BY risk_category"
        )
        return RefEvidence(
            "row_count", {"sql_rows": len(rows), "labels": [r["risk_category"] for r in rows]}
        )
    if idx == 11:
        rows = await _fq("leads", "SELECT DISTINCT source FROM leads ORDER BY source")
        return RefEvidence(
            "row_count", {"sql_rows": len(rows), "labels": [r["source"] for r in rows]}
        )
    if idx == 12:
        rows = await _fq(
            "leads",
            """SELECT status, COUNT(*)::bigint AS n FROM leads GROUP BY status ORDER BY status""",
        )
        multiset = [float(r["n"]) for r in rows]
        return RefEvidence(
            "composite",
            {
                "row_count": len(rows),
                "multiset": multiset,
                "sum_counts": sum(multiset),
                "grand_total_must": dec(await _sv("leads", "SELECT COUNT(*) FROM leads")),
            },
        )
    if idx == 13:
        d = await _fq(
            "operations",
            """SELECT status, COUNT(*)::bigint AS n FROM loan_applications
               WHERE status IN ('disbursed','rejected') GROUP BY status ORDER BY status""",
        )
        multiset = [float(r["n"]) for r in d]
        return RefEvidence(
            "composite",
            {"row_count": len(d), "multiset": multiset, "dimension": [r["status"] for r in d]},
        )
    if idx == 14:
        v = dec(
            await _sv(
                "leads", "SELECT COALESCE(AVG(requested_amount),0)::float FROM leads"
            )
        )
        return RefEvidence("scalar_int", {"value": float(v)})
    if idx == 15:
        v = dec(
            await _sv(
                "operations",
                "SELECT COALESCE(AVG(approved_amount),0)::float FROM loan_applications",
            )
        )
        return RefEvidence("scalar_int", {"value": float(v)})
    if idx == 16:
        v = dec(await _sv("operations", "SELECT COALESCE(SUM(amount),0)::float FROM disbursements"))
        return RefEvidence("scalar_int", {"value": float(v)})
    if idx == 17:
        v = dec(
            await _sv("risk", "SELECT COALESCE(AVG(credit_score),0)::float FROM risk_assessments")
        )
        return RefEvidence("scalar_int", {"value": float(v)})
    if idx == 18:
        v = dec(
            await _sv("risk", "SELECT COALESCE(AVG(risk_score),0)::float FROM risk_assessments")
        )
        return RefEvidence("scalar_int", {"value": float(v)})
    if idx == 19:
        rows = await _fq(
            "risk",
            """SELECT status, COUNT(*)::bigint AS n FROM defaults GROUP BY status ORDER BY status""",
        )
        return RefEvidence(
            "composite",
            {
                "row_count": len(rows),
                "multiset": [float(r["n"]) for r in rows],
                "dimensions": [r["status"] for r in rows],
            },
        )
    if idx == 20:
        rows = await _fq(
            "leads",
            """SELECT type, COUNT(*)::bigint AS n FROM lead_interactions GROUP BY type ORDER BY type""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 21:
        y = anchor.year if anchor else 2026
        v = await c["operations"].fetchval(
            """SELECT COUNT(*) FROM loan_applications
               WHERE submitted_at >= $1::timestamptz AND submitted_at < $2::timestamptz""",
            datetime(y, 1, 1, tzinfo=timezone.utc),
            datetime(y + 1, 1, 1, tzinfo=timezone.utc),
        )
        return RefEvidence("scalar_int", {"value": dec(v)})
    if idx == 22:
        if anchor is None:
            return RefEvidence("skipped", {"reason": "no_anchor_date"})
        lm0, lm1 = _last_month_bounds(anchor)
        v = await _sv(
            "leads",
            """SELECT COUNT(*) FROM leads
               WHERE created_at >= $1::timestamptz AND created_at < $2::timestamptz""",
            lm0,
            lm1,
        )
        return RefEvidence("scalar_int", {"value": dec(v)})
    if idx == 23:
        v = await _sv(
            "operations",
            """SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY tenure_months)
               FROM loan_applications WHERE tenure_months IS NOT NULL""",
        )
        # asyncpg median might come as Decimal
        return RefEvidence(
            "scalar_int",
            {"value": float(v) if v is not None else float("nan"), "label": "median_tenure"},
        )
    if idx == 24:
        rows = await _fq(
            "leads",
            """SELECT branch_id, COUNT(*)::bigint AS n FROM leads
               GROUP BY branch_id ORDER BY n DESC LIMIT 5""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 25:
        rows = await _fq(
            "operations",
            """SELECT branch_id, COUNT(*)::bigint AS n FROM loan_applications
               GROUP BY branch_id ORDER BY n DESC LIMIT 1""",
        )
        top = [{"branch_id": r["branch_id"], "n": int(r["n"])} for r in rows[:1]]
        return RefEvidence("composite", {"row_count": 1 if top else 0, "top": top})

    # --- Tier 2 (26–50) abbreviated (group-by row_count + multiset for counts) ---
    if idx == 26:
        rows = await _fq(
            "leads",
            """SELECT source, COUNT(*)::bigint AS n FROM leads GROUP BY source ORDER BY source""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 27:
        rows = await _fq(
            "leads",
            """SELECT product_type, COUNT(*)::bigint AS n FROM leads GROUP BY product_type ORDER BY product_type""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 28:
        rows = await _fq(
            "operations",
            """SELECT branch_id, COUNT(*)::bigint AS n FROM loan_applications
               WHERE submitted_at >= '2025-01-01'::timestamptz AND submitted_at < '2026-01-01'::timestamptz
               GROUP BY branch_id ORDER BY branch_id""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 29:
        rows = await _fq(
            "operations",
            """SELECT branch_id, COALESCE(SUM(amount),0)::float AS s FROM disbursements
               WHERE disbursed_at >= '2025-10-01'::timestamptz AND disbursed_at < '2026-01-01'::timestamptz
               GROUP BY branch_id ORDER BY branch_id""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["s"]) for r in rows]},
        )
    if idx == 30:
        rows = await _fq(
            "operations",
            """SELECT method, COALESCE(AVG(amount),0)::float AS a FROM disbursements GROUP BY method ORDER BY method""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["a"]) for r in rows]},
        )
    if idx == 31:
        rows = await _fq(
            "leads",
            """SELECT agent_id, COUNT(*)::bigint AS n FROM lead_interactions GROUP BY agent_id ORDER BY agent_id""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 32:
        rows = await _fq(
            "leads",
            """SELECT outcome, COALESCE(AVG(duration_seconds),0)::float AS a FROM lead_interactions
               GROUP BY outcome ORDER BY outcome""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["a"]) for r in rows]},
        )
    if idx == 33:
        rows = await _fq(
            "operations",
            """SELECT status, COUNT(*)::bigint AS n FROM loan_applications
               WHERE product_type = 'personal_loan'
               GROUP BY status ORDER BY status""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 34:
        rows = await _fq(
            "leads",
            """SELECT assigned_to, COUNT(*)::bigint AS n FROM leads GROUP BY assigned_to ORDER BY assigned_to""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 35:
        rows = await _fq(
            "leads",
            """SELECT date_trunc('month', created_at)::date AS m, status,
                      COUNT(*)::bigint AS n
               FROM leads
               GROUP BY 1, 2
               ORDER BY 1, 2""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 36:
        rows = await _fq(
            "operations",
            """SELECT date_trunc('month', month)::date AS m, SUM(applications)::bigint AS n
               FROM operations_metrics WHERE branch_id = 3
               GROUP BY 1 ORDER BY 1""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 37:
        rows = await _fq(
            "operations",
            """SELECT product_type, COALESCE(AVG(avg_processing_days),0)::float AS a
               FROM operations_metrics GROUP BY product_type ORDER BY product_type""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["a"]) for r in rows]},
        )
    if idx == 38:
        v = dec(
            await _sv(
                "operations",
                """SELECT COALESCE(SUM(total_disbursed),0)::float FROM operations_metrics
                   WHERE product_type = 'home_loan'
                     AND date_trunc('quarter', month) = date_trunc(
                         'quarter', '2025-10-01'::date::timestamp AT TIME ZONE 'UTC'
                     )""",
            )
        )
        # Q4 2025 = Oct-Dec inclusive in seed
        return RefEvidence("scalar_int", {"value": float(v)})
    if idx == 39:
        rows = await _fq(
            "risk",
            """SELECT risk_category, COUNT(*)::bigint AS n FROM risk_assessments
               WHERE recommendation = 'reject' GROUP BY risk_category ORDER BY risk_category""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 40:
        rows = await _fq(
            "risk",
            """SELECT risk_category, COALESCE(AVG(debt_to_income),0)::float AS a FROM risk_assessments
               GROUP BY risk_category ORDER BY risk_category""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["a"]) for r in rows]},
        )
    if idx == 41:
        rows = await _fq(
            "risk",
            """SELECT branch_id, COALESCE(SUM(outstanding),0)::float AS s FROM defaults
               WHERE status = 'active' GROUP BY branch_id ORDER BY branch_id""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["s"]) for r in rows]},
        )
    if idx == 42:
        rows = await _fq(
            "risk",
            """SELECT status, COALESCE(SUM(recovery_amount),0)::float AS s FROM defaults
               GROUP BY status ORDER BY status""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["s"]) for r in rows]},
        )
    if idx == 43:
        rows = await _fq(
            "risk",
            """SELECT product_type, COALESCE(AVG(npa_percentage),0)::float AS a FROM portfolio_risk
               WHERE snapshot_date >= '2025-12-01'::date AND snapshot_date < '2026-01-01'::date
               GROUP BY product_type ORDER BY product_type""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["a"]) for r in rows]},
        )
    if idx == 44:
        rows = await _fq(
            "risk",
            """SELECT branch_id, COALESCE(SUM(total_exposure),0)::float AS s FROM portfolio_risk
               WHERE snapshot_date >= '2024-01-01'::date AND snapshot_date < '2025-01-01'::date
                 AND branch_id = 2
               GROUP BY branch_id ORDER BY branch_id""",
        )
        multiset = [float(r["s"]) for r in rows]
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": multiset},
        )
    if idx == 45:
        if anchor is None:
            return RefEvidence("skipped", {"reason": "no_anchor_date"})
        start = datetime.combine(anchor - timedelta(days=30), datetime.min.time(), tzinfo=timezone.utc)
        end = datetime.combine(anchor + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
        rows = await c["leads"].fetch(
            """SELECT source, COUNT(*)::bigint AS n FROM leads
               WHERE created_at >= $1::timestamptz AND created_at < $2::timestamptz
               GROUP BY source ORDER BY source""",
            start,
            end,
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 46:
        rows = await _fq(
            "operations",
            """SELECT officer_id, COUNT(*)::bigint AS n FROM loan_applications
               WHERE submitted_at >= '2025-01-01'::timestamptz AND submitted_at < '2025-04-01'::timestamptz
               GROUP BY officer_id ORDER BY officer_id""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 47:
        rows = await _fq(
            "operations",
            """SELECT method, COUNT(*)::bigint AS n FROM disbursements
               WHERE disbursed_at >= '2025-01-01'::timestamptz AND disbursed_at < '2026-01-01'::timestamptz
                 AND method IN ('bank_transfer','upi')
               GROUP BY method ORDER BY method""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 48:
        rows = await _fq(
            "risk",
            """SELECT recommendation, COUNT(*)::bigint AS n FROM risk_assessments
               WHERE model_version = 'v2.2' GROUP BY recommendation ORDER BY recommendation""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 49:
        rows = await _fq(
            "risk",
            """SELECT status, COALESCE(AVG(days_overdue),0)::float AS a FROM defaults
               WHERE default_date >= '2025-01-01'::date AND default_date < '2026-01-01'::date
               GROUP BY status ORDER BY status""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["a"]) for r in rows]},
        )
    if idx == 50:
        if anchor is None:
            return RefEvidence("skipped", {"reason": "no_anchor_date"})
        week_start = datetime.combine(anchor - timedelta(days=7), datetime.min.time(), tzinfo=timezone.utc)
        week_end = datetime.combine(
            anchor + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc
        )
        rows = await c["leads"].fetch(
            """SELECT type, COUNT(*)::bigint AS n FROM lead_interactions
               WHERE created_at >= $1::timestamptz AND created_at < $2::timestamptz
               GROUP BY type ORDER BY type""",
            week_start,
            week_end,
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )

    # --- Tier 3 (51–70) ---
    if idx == 51:
        rows = await _fq(
            "operations",
            """SELECT branch_id, COALESCE(SUM(amount),0)::float AS s FROM disbursements
               WHERE disbursed_at >= '2025-01-01'::timestamptz AND disbursed_at < '2026-01-01'::timestamptz
               GROUP BY branch_id ORDER BY s DESC""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["s"]) for r in rows]},
        )
    if idx == 52:
        rows = await _fq(
            "operations",
            """SELECT application_id, approved_amount FROM loan_applications
               WHERE status = 'disbursed' ORDER BY approved_amount DESC NULLS LAST LIMIT 10""",
        )
        multiset = [float(dec(r["approved_amount"])) for r in rows]
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": multiset},
        )
    if idx == 53:
        sql = """WITH lc AS (
            SELECT lower(source::text) AS source, COUNT(*)::bigint AS total,
                   COUNT(*) FILTER (WHERE status='converted')::bigint AS converted
            FROM leads GROUP BY source )
            SELECT ROUND((converted::float / NULLIF(total, 0))*100::numeric, 2)::float AS rate
            FROM lc ORDER BY rate DESC NULLS LAST LIMIT 1"""
        r = await c["leads"].fetchrow(sql)
        return RefEvidence("scalar_int", {"value": float(r["rate"]) if r else 0.0})
    if idx == 54:
        rows = await _fq(
            "operations",
            """SELECT product_type,
                      COALESCE(AVG(requested_amount),0)::float AS av_req,
                      COALESCE(AVG(approved_amount),0)::float AS av_apr
               FROM loan_applications
               GROUP BY product_type ORDER BY product_type""",
        )
        flat: list[float] = []
        for r in rows:
            flat.extend([float(r["av_req"]), float(r["av_apr"])])
        return RefEvidence("composite", {"row_count": len(rows), "multiset": flat})
    if idx == 55:
        rows = await _fq(
            "operations",
            """SELECT date_trunc('month', month)::date AS m, SUM(approvals)::bigint AS a
               FROM operations_metrics WHERE branch_id = 1
               GROUP BY 1 ORDER BY 1""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["a"]) for r in rows]},
        )
    if idx == 56:
        rows = await _fq(
            "operations",
            """SELECT date_trunc('month', month)::date AS m, SUM(total_disbursed)::float AS s
               FROM operations_metrics GROUP BY 1 ORDER BY 1""",
        )
        # filter calendar 2025
        rows2025 = [r for r in rows if datetime(r["m"].year, r["m"].month, r["m"].day).year == 2025]
        return RefEvidence(
            "composite",
            {"row_count": len(rows2025), "multiset": [float(r["s"]) for r in rows2025]},
        )
    if idx == 57:
        rows = await _fq(
            "risk",
            """SELECT date_trunc('month', snapshot_date)::date AS m, SUM(npa_amount)::float AS s
               FROM portfolio_risk WHERE product_type = 'gold_loan'
               GROUP BY 1 ORDER BY 1""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["s"]) for r in rows]},
        )
    if idx == 58:
        rows = await _fq(
            "risk",
            """SELECT risk_category, COALESCE(AVG(risk_score),0)::float AS a FROM risk_assessments
               WHERE risk_category IN ('high','medium')
               GROUP BY risk_category ORDER BY risk_category""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["a"]) for r in rows]},
        )
    if idx == 59:
        rows = await _fq(
            "operations",
            """SELECT branch_id, COUNT(*)::bigint AS n FROM loan_applications
               WHERE COALESCE(processing_days, 0) > 14 GROUP BY branch_id ORDER BY branch_id""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 60:
        v = dec(
            await _sv(
                "leads",
                """SELECT AVG(EXTRACT(EPOCH FROM (converted_at - created_at))/86400)::float FROM leads
                   WHERE status = 'converted' AND converted_at IS NOT NULL""",
            )
        )
        return RefEvidence("scalar_int", {"value": float(v)})
    if idx == 61:
        rows = await _fq(
            "operations",
            """SELECT officer_id, COALESCE(SUM(amount),0)::float AS s FROM disbursements
               GROUP BY officer_id ORDER BY s DESC LIMIT 5""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["s"]) for r in rows]},
        )
    if idx == 62:
        rows = await _fq(
            "operations",
            """SELECT COALESCE(NULLIF(rejection_reason,''),'(blank)') AS r, COUNT(*)::bigint AS n
               FROM loan_applications GROUP BY COALESCE(NULLIF(rejection_reason,''),'(blank)')
               ORDER BY n DESC LIMIT 5""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 63:
        rows = await _fq(
            "risk",
            """SELECT status,
                      COALESCE(SUM(recovery_amount) / NULLIF(SUM(outstanding),0),0)::float AS ratio
               FROM defaults GROUP BY status ORDER BY status""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["ratio"]) for r in rows]},
        )
    if idx == 64:
        rows = await _fq(
            "risk",
            """SELECT DISTINCT branch_id FROM portfolio_risk
               WHERE npa_percentage > 4""",
        )
        return RefEvidence("row_count", {"sql_rows": len(rows)})
    if idx == 65:
        rows = await _fq(
            "leads",
            """SELECT outcome, COUNT(*)::bigint AS n FROM lead_interactions
               WHERE duration_seconds > 600 GROUP BY outcome ORDER BY outcome""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 66:
        v = dec(
            await _sv(
                "operations",
                """SELECT COUNT(*) FROM loan_applications
                   WHERE status = 'disbursed' AND disbursed_at IS NULL""",
            )
        )
        return RefEvidence("scalar_int", {"value": float(v)})
    if idx == 67:
        rows = await _fq(
            "risk",
            """SELECT risk_category, COUNT(*)::bigint AS n FROM risk_assessments
               WHERE credit_score IS NOT NULL AND credit_score < 600
               GROUP BY risk_category ORDER BY risk_category""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["n"]) for r in rows]},
        )
    if idx == 68:
        rows = await _fq(
            "operations",
            """SELECT date_trunc('month', month)::date AS m, branch_id,
                      (SUM(approvals)::bigint - SUM(rejections)::bigint) AS diff
               FROM operations_metrics GROUP BY 1, 2 ORDER BY 1, 2""",
        )
        multiset = [float(r["diff"]) for r in rows]
        return RefEvidence("composite", {"row_count": len(rows), "multiset": multiset})
    if idx == 69:
        rows = await _fq(
            "operations",
            """SELECT product_type, COALESCE(AVG(interest_rate),0)::float AS a FROM loan_applications
               WHERE status = 'disbursed' GROUP BY product_type ORDER BY product_type""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["a"]) for r in rows]},
        )
    if idx == 70:
        rows = await _fq(
            "leads",
            """SELECT CASE WHEN lower(source) IN ('website','digital') THEN 'website'
                              WHEN lower(source) LIKE '%referral%' THEN 'referral_like'
                              ELSE lower(source)::text END AS bucket,
                      COUNT(*)::bigint AS cnt,
                      COALESCE(AVG(requested_amount),0)::float AS av
               FROM leads
               GROUP BY 1 ORDER BY bucket""",
        )
        multiset: list[float] = []
        for r in rows:
            multiset.extend([float(r["cnt"]), float(r["av"])])
        return RefEvidence("composite", {"row_count": len(rows), "multiset": multiset})

    # --- Tier 4–5 (71–100): best-effort SQL + heuristic row expectations ---
    if idx == 71:
        rows = await _fq(
            "operations",
            """SELECT date_trunc('month', month)::date AS m,
                      SUM(approvals)::float / NULLIF(SUM(applications),0) AS ratio
               FROM operations_metrics GROUP BY 1 ORDER BY 1""",
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows), "multiset": [float(r["ratio"]) for r in rows]},
        )
    if idx == 72:
        disb_rows = await c["risk"].fetch(
            "SELECT branch_id, COUNT(*)::float AS dc FROM defaults GROUP BY branch_id"
        )
        apl_rows = await c["operations"].fetch(
            """SELECT branch_id, COUNT(*)::float AS ac FROM loan_applications
               WHERE status = 'disbursed' GROUP BY branch_id"""
        )
        apl_map = {int(r["branch_id"]): float(r["ac"]) for r in apl_rows}
        branch_ids = sorted(set(apl_map) | {int(r["branch_id"]) for r in disb_rows})
        multiset: list[float] = []
        for bid in branch_ids:
            dc = sum(float(r["dc"]) for r in disb_rows if int(r["branch_id"]) == bid)
            ac = apl_map.get(bid, 0.0)
            multiset.append(dc / ac if ac > 0 else 0.0)
        return RefEvidence(
            "composite",
            {"row_count": len(branch_ids), "multiset": multiset},
        )
    if idx == 73:
        apps = await c["operations"].fetch(
            "SELECT application_id, product_type FROM loan_applications WHERE status = 'disbursed'"
        )
        if not apps:
            return RefEvidence("composite", {"row_count": 0, "multiset": []})
        aids = [r["application_id"] for r in apps]
        scores = await c["risk"].fetch(
            """SELECT application_id, risk_score::float AS rs FROM risk_assessments
               WHERE application_id = ANY($1::varchar[])""",
            aids,
        )
        sid_to_score = {str(r["application_id"]): float(r["rs"]) for r in scores}
        buckets: dict[str, list[float]] = {}
        for r in apps:
            sc = sid_to_score.get(str(r["application_id"]))
            if sc is None:
                continue
            buckets.setdefault(r["product_type"], []).append(sc)
        keys = sorted(buckets.keys())
        multiset_avg = [sum(buckets[k]) / len(buckets[k]) for k in keys]
        return RefEvidence(
            "composite",
            {
                "row_count": len(keys),
                "multiset": multiset_avg,
                "requires_risk_column_in_quality": True,
            },
        )
    if idx == 74:
        return RefEvidence("skipped", {"reason": "cross_metric_join_not_unique"})
    if idx == 75:
        row = await c["operations"].fetchrow(
            """SELECT COUNT(*)::bigint AS cn,
                      COALESCE(AVG(la.approved_amount),0)::float AS av
               FROM leads l
               INNER JOIN loan_applications la ON la.lead_id = l.lead_id
               WHERE l.status = 'converted'"""
        )
        assert row is not None
        return RefEvidence(
            "composite",
            {
                "row_count": 1,
                "multiset": [float(row["cn"]), float(row["av"])],
            },
        )
    if idx == 76:
        return RefEvidence("skipped", {"reason": "same_branch_month_join_ambiguous_vs_prompt"})
    if idx == 77:
        avg_app = float(
            dec(
                await _sv(
                    "operations",
                    "SELECT COALESCE(AVG(processing_days),0)::float FROM loan_applications",
                )
            )
        )
        avg_m = float(
            dec(
                await _sv(
                    "operations",
                    """SELECT COALESCE(AVG(avg_processing_days),0)::float
                       FROM operations_metrics WHERE branch_id = 5""",
                )
            )
        )
        return RefEvidence("composite", {"row_count": 1, "multiset": [avg_app, avg_m]})
    if idx == 78:
        apps = await c["operations"].fetch(
            """SELECT application_id FROM loan_applications
               WHERE submitted_at >= '2025-04-01'::timestamptz
                 AND submitted_at < '2025-07-01'::timestamptz"""
        )
        if not apps:
            return RefEvidence("composite", {"row_count": 0, "multiset": []})
        aids = [r["application_id"] for r in apps]
        rows78 = await c["risk"].fetch(
            """SELECT risk_category, COUNT(*)::bigint AS n FROM risk_assessments
               WHERE application_id = ANY($1::varchar[])
               GROUP BY risk_category ORDER BY risk_category""",
            aids,
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows78), "multiset": [float(r["n"]) for r in rows78]},
        )
    if idx == 79:
        return RefEvidence("skipped", {"reason": "row_level_gap_analysis"})
    if idx == 80:
        v = await c["leads"].fetchval(
            """SELECT COUNT(*) FROM (
                   SELECT lead_id FROM lead_interactions
                   GROUP BY lead_id HAVING COUNT(*) > 10
               ) s"""
        )
        return RefEvidence("scalar_int", {"value": float(dec(v))})
    if idx in (81, 82, 83, 84, 85, 86, 87, 90, 92, 93, 94, 95, 96, 97, 98, 99):
        return RefEvidence("skipped", {"reason": "narrative_or_multi_step"})
    if idx == 88:
        apps = await c["operations"].fetch(
            "SELECT application_id FROM loan_applications WHERE status = 'rejected'"
        )
        if not apps:
            return RefEvidence("scalar_int", {"value": 0.0})
        aids = [r["application_id"] for r in apps]
        v = await c["risk"].fetchval(
            """SELECT COALESCE(AVG(risk_score),0)::float FROM risk_assessments
               WHERE application_id = ANY($1::varchar[])""",
            aids,
        )
        return RefEvidence("scalar_int", {"value": float(v or 0)})
    if idx == 89:
        rows89 = await c["operations"].fetch(
            """SELECT product_type,
                      AVG(EXTRACT(EPOCH FROM (disbursed_at - submitted_at)) / 86400)::float AS days
               FROM loan_applications
               WHERE status = 'disbursed' AND disbursed_at IS NOT NULL
               GROUP BY product_type ORDER BY product_type"""
        )
        return RefEvidence(
            "composite",
            {"row_count": len(rows89), "multiset": [float(r["days"]) for r in rows89]},
        )
    if idx == 91:
        if anchor is None:
            return RefEvidence("skipped", {"reason": "no_anchor_date"})
        n_leads = float(dec(await _sv("leads", "SELECT COUNT(*) FROM leads")))
        n_pipe = float(
            dec(
                await _sv(
                    "operations",
                    """SELECT COUNT(*) FROM loan_applications
                       WHERE status NOT IN ('disbursed','rejected')""",
                )
            )
        )
        ys = datetime(anchor.year, 1, 1, tzinfo=timezone.utc)
        ye = datetime.combine(anchor + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
        disbursed_ytd = float(
            dec(
                await c["operations"].fetchval(
                    """SELECT COALESCE(SUM(amount),0)::float FROM disbursements
                       WHERE disbursed_at >= $1::timestamptz AND disbursed_at < $2::timestamptz""",
                    ys,
                    ye,
                )
            )
        )
        npa_pct = await c["risk"].fetchval(
            """SELECT COALESCE(AVG(npa_percentage),0)::float FROM portfolio_risk pr
               WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM portfolio_risk)"""
        )
        return RefEvidence(
            "composite",
            {
                "row_count": 1,
                "multiset": [n_leads, n_pipe, disbursed_ytd, float(npa_pct or 0)],
            },
        )
    if idx == 100:
        v = await c["audit"].fetchval(
            """SELECT COUNT(*) FROM pipeline_runs
               WHERE started_at >= (NOW() AT TIME ZONE 'UTC' - INTERVAL '7 days')
                 AND started_at <= (NOW() AT TIME ZONE 'UTC')
                 AND status = 'failed'"""
        )
        return RefEvidence("scalar_int", {"value": float(dec(v))})

    return None


def verdict_for_prompt(
    idx: int,
    js: dict[str, Any],
    ref: RefEvidence | None,
) -> tuple[str, list[str]]:
    """Return ('correct'|'incorrect'|'not_verifiable', reasons)."""
    reasons: list[str] = []

    http = js.get("http_status")
    if http != 200:
        reasons.append(f"http_status_{http}")
        return "incorrect", reasons

    if js.get("errors"):
        reasons.append("errors_present")
        return "incorrect", reasons

    qt = js.get("response_text") if isinstance(js.get("response_text"), str) else ""
    qc_rows = _row_count_quality(js)
    qc_cols_joined = " ".join(_quality_metric_columns(js))

    if ref is None:
        return "not_verifiable", ["missing_reference_definition"]
    if ref.kind == "skipped":
        return "not_verifiable", [f"skipped:{ref.detail.get('reason')}"]

    def check_scalar(val: float) -> None:
        if math.isnan(val):
            reasons.append("ref_scalar_nan")
            return
        if not any(_almost_eq(val, x, rtol=0.035, atol=2.5) for x in _nums_from_text(qt)):
            reasons.append(f"scalar_not_in_response_approx_{val:g}")

    if ref.detail.get("requires_risk_column_in_quality"):
        low = qc_cols_joined.lower()
        if "risk" not in low:
            reasons.append("quality_columns_missing_expected_risk_signal")

    if ref.kind == "scalar_int":
        check_scalar(float(ref.detail["value"]))

    elif ref.kind == "row_count":
        exp = ref.detail["sql_rows"]
        if qc_rows is None:
            reasons.append("quality_total_rows_missing")
        elif qc_rows != exp:
            reasons.append(f"row_count_quality_has_{qc_rows}_expected_sql_shape_{exp}")

    elif ref.kind == "composite":
        erow = ref.detail.get("row_count")
        multiset = ref.detail.get("multiset") or []
        if erow is not None and qc_rows is not None and erow != qc_rows:
            reasons.append(f"row_count_quality_has_{qc_rows}_expected_ref_{erow}")

        mx = max(multiset, default=0.0)
        atol_m = max(3.5, 0.04 * mx) if mx > 250 else max(2.0, 0.035 * mx)
        if multiset and not _multiset_approx_match(multiset, qt, rtol=0.06, atol=atol_m):
            reasons.append("multiset_values_not_recoverable_from_response_text")

        if idx == 12 and multiset:
            sc = sum(multiset)
            gt = ref.detail.get("grand_total_must") or ref.detail.get("sum_counts")
            if gt is not None and abs(sc - float(gt)) > 0.51:
                reasons.append("lead_status_counts_do_not_sum_to_total_leads")

    if reasons:
        return "incorrect", reasons
    return "correct", []


async def run_validation(results_dir: Path) -> dict[str, Any]:
    summary_path = results_dir / "summary.json"
    summary: dict[str, Any] = {}
    if summary_path.exists():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    anchor = _snapshot_date(summary)

    conns = await _connect_all()
    try:
        per: list[dict[str, Any]] = []
        correct = incorrect = not_verifiable = 0
        for idx in range(1, 101):
            pfile = results_dir / f"prompt_{idx:03d}.json"
            if not pfile.exists():
                per.append({"index": idx, "verdict": "not_verifiable", "reasons": ["missing_json"]})
                not_verifiable += 1
                continue
            js = json.loads(pfile.read_text(encoding="utf-8"))
            ref = await compute_reference(idx, conns, anchor)
            v, rs = verdict_for_prompt(idx, js, ref)
            if v == "correct":
                correct += 1
            elif v == "incorrect":
                incorrect += 1
            else:
                not_verifiable += 1
            entry: dict[str, Any] = {"index": idx, "verdict": v, "reasons": rs}
            if ref:
                entry["reference_kind"] = ref.kind
            per.append(entry)

        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "anchor_date_used": str(anchor) if anchor else None,
            "methodology": (
                "Each benchmark prompt JSON is checked against Postgres ground truth computed in "
                "compute_reference(): scalars/grouped multiset values must roughly appear as numbers "
                "in response_text; composite prompts also compare quality_summary.total_rows to the "
                "reference GROUP BY cardinality. Prompts referencing separate DB files merge in Python. "
                "Skipped benchmarks are not_verifiable. This is automated regression signal, not a full judge."
            ),
            "counts": {
                "automated_correct": correct,
                "automated_incorrect": incorrect,
                "not_verifiable": not_verifiable,
                "total_prompts": 100,
            },
            "per_prompt": per,
        }
    finally:
        await _close_all(conns)


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate benchmark JSON vs database reference SQL.")
    ap.add_argument(
        "--results-dir",
        type=Path,
        default=REPO_ROOT / "benchmark_prompt_results",
    )
    args = ap.parse_args()
    rd = args.results_dir.resolve()
    if not rd.is_dir():
        print(f"Not a directory: {rd}", file=sys.stderr)
        return 2
    report = asyncio.run(run_validation(rd))
    out_path = rd / "accuracy_report.json"
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {out_path}")
    print(json.dumps(report["counts"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
