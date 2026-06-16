"""
Seed script for risk_db.
Run: python -m backend.db.seeds.seed_risk
"""
import asyncio
import json
import random
from datetime import date, datetime, timedelta
from decimal import Decimal

import asyncpg

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.config import settings

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PRODUCT_TYPES = ["personal", "home", "business", "auto", "education"]

# Credit score bands -> (range_lo, range_hi, count, risk_category)
CREDIT_BANDS = [
    (300, 499,  30, "very_high"),
    (500, 599,  60, "high"),
    (600, 699,  90, "medium"),
    (700, 799,  80, "low"),
    (800, 900,  40, "low"),
]

# Risk score ranges per category (inversely correlated with credit score)
RISK_SCORE_RANGES = {
    "very_high": (70, 100),
    "high":      (50, 70),
    "medium":    (30, 50),
    "low":       (0,  30),
}

# DTI ranges per category
DTI_RANGES = {
    "low":       (10, 30),
    "medium":    (25, 45),
    "high":      (35, 55),
    "very_high": (45, 70),
}

LOW_RISK_FACTORS = [
    {"income_stability": "high", "employment_years": 8,  "existing_loans": 0},
    {"income_stability": "high", "employment_years": 5,  "existing_loans": 1},
    {"income_stability": "high", "employment_years": 10, "existing_loans": 0},
    {"income_stability": "high", "employment_years": 7,  "existing_loans": 1, "property_owned": True},
]

MEDIUM_RISK_FACTORS = [
    {"income_stability": "medium", "employment_years": 3, "existing_loans": 1},
    {"income_stability": "medium", "employment_years": 4, "existing_loans": 2},
    {"income_stability": "high",   "employment_years": 2, "existing_loans": 2},
    {"income_stability": "medium", "employment_years": 5, "existing_loans": 1, "late_payments": 1},
]

HIGH_RISK_FACTORS = [
    {"income_stability": "low",    "employment_years": 1, "existing_loans": 3, "late_payments": 5},
    {"income_stability": "medium", "employment_years": 2, "existing_loans": 4, "late_payments": 2},
    {"income_stability": "low",    "employment_years": 2, "existing_loans": 3, "late_payments": 3},
    {"income_stability": "low",    "employment_years": 1, "existing_loans": 5, "late_payments": 7},
]

FACTORS_BY_CATEGORY = {
    "low":       LOW_RISK_FACTORS,
    "medium":    MEDIUM_RISK_FACTORS,
    "high":      HIGH_RISK_FACTORS,
    "very_high": HIGH_RISK_FACTORS,
}

DEFAULT_STATUSES = (
    ["active"] * 12 + ["recovered"] * 5 + ["written_off"] * 3
)

# Exposure base amounts per product type (INR)
EXPOSURE_BASE = {
    "home":      (10_000_000, 50_000_000),
    "business":  (5_000_000,  30_000_000),
    "auto":      (2_000_000,  15_000_000),
    "personal":  (1_000_000,  10_000_000),
    "education": (1_000_000,   8_000_000),
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def random_date_in_2025() -> datetime:
    month_weights = [7, 7, 8, 8, 8, 8, 9, 9, 9, 9, 9, 9]
    month = random.choices(range(1, 13), weights=month_weights, k=1)[0]
    day = random.randint(1, 28)
    hour = random.randint(8, 18)
    minute = random.randint(0, 59)
    return datetime(2025, month, day, hour, minute, 0)


def build_credit_score_pool(n: int = 300) -> list[tuple[int, str]]:
    """Return a shuffled list of (credit_score, risk_category) tuples."""
    pool = []
    for lo, hi, count, category in CREDIT_BANDS:
        for _ in range(count):
            pool.append((random.randint(lo, hi), category))
    random.shuffle(pool)
    return pool[:n]


def generate_assessments(n: int = 300) -> list[dict]:
    """Generate n risk_assessment records, one per application LA-2025-XXXXX."""
    pool = build_credit_score_pool(n)

    # Recommendation distribution: approve 180, reject 60, manual_review 60
    recommendations = (
        ["approve"] * 180 + ["reject"] * 60 + ["manual_review"] * 60
    )
    random.shuffle(recommendations)

    assessments = []
    for i in range(n):
        application_id = f"LA-2025-{i + 1:05d}"
        credit_score, risk_category = pool[i]

        rs_lo, rs_hi = RISK_SCORE_RANGES[risk_category]
        risk_score = round(random.uniform(rs_lo, rs_hi), 2)

        dti_lo, dti_hi = DTI_RANGES[risk_category]
        dti = round(random.uniform(dti_lo, dti_hi), 2)

        submitted_at = random_date_in_2025()
        assessment_date = submitted_at + timedelta(days=random.randint(1, 3))

        # Model version: v2.1 for Jan-Jun, v2.2 for Jul-Dec
        model_version = "v2.1" if assessment_date.month <= 6 else "v2.2"

        factors = random.choice(FACTORS_BY_CATEGORY[risk_category])

        assessments.append({
            "application_id":  application_id,
            "credit_score":    credit_score,
            "debt_to_income":  Decimal(str(dti)),
            "risk_category":   risk_category,
            "risk_score":      Decimal(str(risk_score)),
            "assessment_date": assessment_date,
            "model_version":   model_version,
            "factors":         json.dumps(factors),
            "recommendation":  recommendations[i],
        })

    return assessments


def generate_defaults(n: int = 20) -> list[dict]:
    """Generate n default records from the first 200 disbursed applications."""
    # Pick n random application IDs from disbursed pool (LA-2025-00001 to LA-2025-00200)
    disbursed_ids = [f"LA-2025-{i:05d}" for i in range(1, 201)]
    chosen_ids = random.sample(disbursed_ids, n)

    statuses = DEFAULT_STATUSES[:]  # already 20 items
    random.shuffle(statuses)

    defaults = []
    for idx, application_id in enumerate(chosen_ids):
        # Simulate a disbursement date in first half of 2025
        disburse_date = date(2025, random.randint(1, 6), random.randint(1, 28))
        default_date = disburse_date + timedelta(days=random.randint(90, 270))  # 3-9 months

        outstanding = round(random.uniform(500_000, 5_000_000), 2)
        recovery_amount = round(outstanding * random.uniform(0, 0.4), 2)

        defaults.append({
            "application_id":  application_id,
            "default_date":    default_date,
            "outstanding":     Decimal(str(outstanding)),
            "days_overdue":    random.randint(30, 180),
            "recovery_amount": Decimal(str(recovery_amount)),
            "status":          statuses[idx],
            "branch_id":       random.randint(1, 5),
        })

    return defaults


def generate_portfolio_risk() -> list[dict]:
    """Generate 12 × 5 × 5 = 300 portfolio_risk snapshots with declining NPA trend."""
    rows = []
    months = [date(2025, m, 1) for m in range(1, 13)]

    for month_idx, snapshot_date in enumerate(months):
        # NPA % declines linearly from ~5% in Jan to ~3% in Dec
        npa_base_pct = 5.0 - (2.0 * month_idx / 11)

        for branch_id in range(1, 6):
            for product_type in PRODUCT_TYPES:
                lo, hi = EXPOSURE_BASE[product_type]
                total_exposure = round(random.uniform(lo, hi), 2)

                # Slight monthly variation on NPA %
                npa_pct = round(npa_base_pct + random.uniform(-0.5, 0.5), 2)
                npa_pct = max(1.0, min(8.0, npa_pct))  # clamp to [1, 8]
                npa_amount = round(total_exposure * npa_pct / 100, 2)
                provision_amount = round(npa_amount * random.uniform(0.3, 0.6), 2)
                avg_risk_score = round(random.uniform(20, 60), 2)

                rows.append({
                    "snapshot_date":    snapshot_date,
                    "branch_id":        branch_id,
                    "product_type":     product_type,
                    "total_exposure":   Decimal(str(total_exposure)),
                    "npa_amount":       Decimal(str(npa_amount)),
                    "npa_percentage":   Decimal(str(npa_pct)),
                    "provision_amount": Decimal(str(provision_amount)),
                    "avg_risk_score":   Decimal(str(avg_risk_score)),
                })

    return rows


# ---------------------------------------------------------------------------
# Seed
# ---------------------------------------------------------------------------

async def seed():
    dsn = settings.risk_db_url.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)

    try:
        # Clear existing data (FK-safe order)
        await conn.execute("DELETE FROM portfolio_risk")
        await conn.execute("DELETE FROM defaults")
        await conn.execute("DELETE FROM risk_assessments")
        print("Cleared existing risk data.")

        # --- risk_assessments ---
        assessments = generate_assessments(300)
        await conn.executemany(
            """
            INSERT INTO risk_assessments
                (application_id, credit_score, debt_to_income, risk_category,
                 risk_score, assessment_date, model_version, factors, recommendation)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            """,
            [
                (
                    a["application_id"], a["credit_score"], a["debt_to_income"],
                    a["risk_category"], a["risk_score"], a["assessment_date"],
                    a["model_version"], a["factors"], a["recommendation"],
                )
                for a in assessments
            ],
        )
        print(f"Inserted {len(assessments)} risk assessments.")

        # --- defaults ---
        defaults = generate_defaults(20)
        await conn.executemany(
            """
            INSERT INTO defaults
                (application_id, default_date, outstanding, days_overdue,
                 recovery_amount, status, branch_id)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            """,
            [
                (
                    d["application_id"], d["default_date"], d["outstanding"],
                    d["days_overdue"], d["recovery_amount"], d["status"], d["branch_id"],
                )
                for d in defaults
            ],
        )
        print(f"Inserted {len(defaults)} defaults.")

        # --- portfolio_risk ---
        portfolio = generate_portfolio_risk()
        await conn.executemany(
            """
            INSERT INTO portfolio_risk
                (snapshot_date, branch_id, product_type, total_exposure,
                 npa_amount, npa_percentage, provision_amount, avg_risk_score)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            """,
            [
                (
                    p["snapshot_date"], p["branch_id"], p["product_type"],
                    p["total_exposure"], p["npa_amount"], p["npa_percentage"],
                    p["provision_amount"], p["avg_risk_score"],
                )
                for p in portfolio
            ],
        )
        print(f"Inserted {len(portfolio)} portfolio_risk rows.")

        # --- Verify ---
        ra_count  = await conn.fetchval("SELECT COUNT(*) FROM risk_assessments")
        def_count = await conn.fetchval("SELECT COUNT(*) FROM defaults")
        pr_count  = await conn.fetchval("SELECT COUNT(*) FROM portfolio_risk")
        print(f"\nVerification: {ra_count} risk_assessments, {def_count} defaults, {pr_count} portfolio_risk")

        cats = await conn.fetch(
            "SELECT risk_category, COUNT(*) AS cnt FROM risk_assessments GROUP BY risk_category ORDER BY cnt DESC"
        )
        print("\nRisk category distribution:")
        for row in cats:
            print(f"  {row['risk_category']}: {row['cnt']}")

        defs = await conn.fetch(
            "SELECT status, COUNT(*) AS cnt FROM defaults GROUP BY status ORDER BY cnt DESC"
        )
        print("\nDefault status distribution:")
        for row in defs:
            print(f"  {row['status']}: {row['cnt']}")

    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(seed())
