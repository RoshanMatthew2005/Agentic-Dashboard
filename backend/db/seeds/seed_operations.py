"""
Seed script for operations_db.
Run: python -m backend.db.seeds.seed_operations
"""
import asyncio
import random
from datetime import datetime, date, timedelta
from decimal import Decimal

import asyncpg

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.config import settings


# --- Constants ---
FIRST_NAMES = [
    "Aarav", "Aditi", "Amit", "Ananya", "Arjun", "Deepika", "Gaurav", "Isha",
    "Karan", "Kavya", "Manish", "Meera", "Nikhil", "Priya", "Rahul", "Riya",
    "Rohit", "Sanya", "Suresh", "Tanvi", "Varun", "Neha", "Vikram", "Pooja",
    "Aditya", "Divya", "Harsh", "Jyoti", "Kunal", "Lakshmi", "Mohan", "Nisha",
    "Pranav", "Rashmi", "Siddharth", "Sneha", "Tarun", "Uma", "Vivek", "Yamini",
    "Abhishek", "Bhavna", "Chirag", "Diya", "Eshan", "Fatima", "Girish", "Hema",
    "Irfan", "Jasmine",
]

LAST_NAMES = [
    "Sharma", "Patel", "Singh", "Kumar", "Gupta", "Reddy", "Joshi", "Mehta",
    "Shah", "Nair", "Iyer", "Rao", "Das", "Verma", "Chopra", "Malhotra",
    "Bhat", "Pillai", "Desai", "Kulkarni", "Menon", "Agarwal", "Banerjee",
    "Chauhan", "Thakur", "Mishra", "Pandey", "Tiwari", "Saxena", "Kapoor",
    "Sinha", "Mukherjee", "Ghosh", "Bose", "Sen", "Dutta", "Roy", "Chatterjee",
    "Patil", "Naik", "Hegde", "Shetty", "Gowda", "Choudhury", "Goswami",
    "Bhatt", "Trivedi", "Nambiar", "Sethi", "Bajaj",
]

PRODUCT_TYPES = ["personal", "home", "business", "auto", "education"]
PRODUCT_WEIGHTS = [110, 100, 100, 100, 90]

AMOUNT_RANGES = {
    "personal":  (50_000, 500_000),
    "home":      (1_000_000, 10_000_000),
    "business":  (500_000, 5_000_000),
    "auto":      (200_000, 2_000_000),
    "education": (100_000, 2_000_000),
}

INTEREST_RATE_RANGES = {
    "personal":  (10.5, 18.0),
    "home":      (7.5, 10.5),
    "business":  (11.0, 16.0),
    "auto":      (8.5, 12.5),
    "education": (8.0, 11.5),
}

TENURE_RANGES = {
    "personal":  (12, 60),
    "home":      (60, 360),
    "business":  (12, 84),
    "auto":      (12, 84),
    "education": (12, 120),
}

# 200 disbursed, 60 rejected, 20 submitted, 20 under_review = 300 total
STATUS_POOL = (
    ["disbursed"] * 200
    + ["rejected"] * 60
    + ["submitted"] * 20
    + ["under_review"] * 20
)

REJECTION_REASONS = [
    "Insufficient income",
    "Poor credit history",
    "Incomplete documentation",
    "High debt-to-income ratio",
    "Property valuation mismatch",
]
REJECTION_REASON_WEIGHTS = [30, 25, 20, 15, 10]

DISBURSEMENT_METHODS = ["bank_transfer", "cheque", "upi"]
DISBURSEMENT_METHOD_WEIGHTS = [60, 25, 15]

# Avg loan amounts for synthetic metrics
AVG_LOAN_AMOUNTS = {
    "personal":  175_000,
    "home":      5_500_000,
    "business":  2_750_000,
    "auto":      1_100_000,
    "education": 1_050_000,
}


def random_date_in_2025() -> datetime:
    """Generate a random datetime in 2025 with slight Q3-Q4 bias."""
    month_weights = [7, 7, 8, 8, 8, 8, 9, 9, 9, 9, 9, 9]
    month = random.choices(range(1, 13), weights=month_weights, k=1)[0]
    day = random.randint(1, 28)
    hour = random.randint(8, 18)
    minute = random.randint(0, 59)
    return datetime(2025, month, day, hour, minute, 0)


async def fetch_converted_lead_ids(leads_conn) -> list[str]:
    """Fetch up to 175 converted lead IDs from leads_db for cross-DB reference."""
    rows = await leads_conn.fetch(
        "SELECT lead_id FROM leads WHERE status = 'converted' ORDER BY lead_id LIMIT 175"
    )
    return [row["lead_id"] for row in rows]


def generate_applications(converted_lead_ids: list[str]) -> list[dict]:
    """Generate 300 loan application records."""
    apps = []

    # Shuffle statuses so disbursed/rejected/etc are spread across months
    statuses = STATUS_POOL.copy()
    random.shuffle(statuses)

    products = random.choices(PRODUCT_TYPES, weights=PRODUCT_WEIGHTS, k=300)

    # Ensure we always have exactly 175 lead_id slots (None-padded if fewer converted leads)
    lead_id_slots = list(converted_lead_ids[:175])
    while len(lead_id_slots) < 175:
        lead_id_slots.append(None)
    # Remaining 125 are walk-in / partner with no lead tracking
    lead_id_slots += [None] * 125

    for i in range(300):
        app_id = f"LA-2025-{i + 1:05d}"
        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        applicant_name = f"{first} {last}"
        product = products[i]
        status = statuses[i]
        lead_id = lead_id_slots[i]
        submitted_at = random_date_in_2025()
        branch_id = random.randint(1, 5)
        officer_id = random.randint(1, 5)

        lo, hi = AMOUNT_RANGES[product]
        requested_amount = Decimal(str(round(random.uniform(lo, hi) / 10000) * 10000))

        approved_amount = None
        interest_rate = None
        tenure_months = None
        reviewed_at = None
        approved_at = None
        disbursed_at = None
        rejection_reason = None
        processing_days = None

        if status == "disbursed":
            processing_days = random.randint(1, 14)
            reviewed_at = submitted_at + timedelta(days=max(1, processing_days - 2))
            approved_at = submitted_at + timedelta(days=processing_days)
            disbursed_at = approved_at + timedelta(days=random.randint(1, 7))
            approved_amount = Decimal(
                str(round(float(requested_amount) * random.uniform(0.8, 1.0) / 10000) * 10000)
            )
            lo_r, hi_r = INTEREST_RATE_RANGES[product]
            interest_rate = Decimal(str(round(random.uniform(lo_r, hi_r), 2)))
            lo_t, hi_t = TENURE_RANGES[product]
            tenure_months = random.randint(lo_t, hi_t)

        elif status == "rejected":
            processing_days = random.randint(7, 21)
            reviewed_at = submitted_at + timedelta(days=processing_days)
            rejection_reason = random.choices(
                REJECTION_REASONS, weights=REJECTION_REASON_WEIGHTS, k=1
            )[0]

        elif status == "under_review":
            processing_days = random.randint(1, 7)
            reviewed_at = submitted_at + timedelta(days=processing_days)

        # submitted: only submitted_at is set, all others remain None

        apps.append({
            "application_id": app_id,
            "lead_id": lead_id,
            "applicant_name": applicant_name,
            "product_type": product,
            "requested_amount": requested_amount,
            "approved_amount": approved_amount,
            "interest_rate": interest_rate,
            "tenure_months": tenure_months,
            "status": status,
            "submitted_at": submitted_at,
            "reviewed_at": reviewed_at,
            "approved_at": approved_at,
            "disbursed_at": disbursed_at,
            "branch_id": branch_id,
            "officer_id": officer_id,
            "processing_days": processing_days,
            "rejection_reason": rejection_reason,
        })

    return apps


def generate_disbursements(apps: list[dict]) -> list[dict]:
    """Generate one disbursement record for every disbursed application."""
    disbursements = []
    for app in apps:
        if app["status"] == "disbursed":
            disbursements.append({
                "application_id": app["application_id"],
                "amount": app["approved_amount"],
                "disbursed_at": app["disbursed_at"],
                "method": random.choices(
                    DISBURSEMENT_METHODS, weights=DISBURSEMENT_METHOD_WEIGHTS, k=1
                )[0],
                "branch_id": app["branch_id"],
                "officer_id": app["officer_id"],
            })
    return disbursements


def generate_operations_metrics() -> list[dict]:
    """Generate 12 × 5 × 5 = 300 synthetic monthly operations metrics rows."""
    metrics = []
    for month_num in range(1, 13):
        snapshot = date(2025, month_num, 1)
        for branch_id in range(1, 6):
            for product in PRODUCT_TYPES:
                applications = random.randint(1, 8)
                approvals = max(0, round(applications * random.uniform(0.60, 0.80)))
                rejections = max(0, round(applications * random.uniform(0.15, 0.25)))
                disbursements_count = max(0, round(approvals * random.uniform(0.80, 1.00)))
                total_disbursed = Decimal(
                    str(
                        round(
                            disbursements_count
                            * AVG_LOAN_AMOUNTS[product]
                            * random.uniform(0.80, 1.20)
                        )
                    )
                )
                avg_processing_days = Decimal(str(round(random.uniform(3.0, 12.0), 1)))

                metrics.append({
                    "month": snapshot,
                    "branch_id": branch_id,
                    "product_type": product,
                    "applications": applications,
                    "approvals": approvals,
                    "rejections": rejections,
                    "disbursements": disbursements_count,
                    "total_disbursed": total_disbursed,
                    "avg_processing_days": avg_processing_days,
                })
    return metrics


async def seed():
    leads_dsn = settings.leads_db_url.replace("postgresql+asyncpg://", "postgresql://")
    ops_dsn = settings.operations_db_url.replace("postgresql+asyncpg://", "postgresql://")

    leads_conn = await asyncpg.connect(leads_dsn)
    ops_conn = await asyncpg.connect(ops_dsn)

    try:
        # Fetch converted lead IDs from leads_db for cross-DB logical reference
        converted_lead_ids = await fetch_converted_lead_ids(leads_conn)
        print(f"Fetched {len(converted_lead_ids)} converted lead IDs from leads_db.")

        # Clear existing data (FK-safe order: disbursements before loan_applications)
        await ops_conn.execute("DELETE FROM disbursements")
        await ops_conn.execute("DELETE FROM operations_metrics")
        await ops_conn.execute("DELETE FROM loan_applications")
        print("Cleared existing operations data.")

        # Generate data
        apps = generate_applications(converted_lead_ids)
        disbursements = generate_disbursements(apps)
        metrics = generate_operations_metrics()

        # Insert loan_applications
        await ops_conn.executemany(
            """
            INSERT INTO loan_applications (
                application_id, lead_id, applicant_name, product_type,
                requested_amount, approved_amount, interest_rate, tenure_months,
                status, submitted_at, reviewed_at, approved_at, disbursed_at,
                branch_id, officer_id, processing_days, rejection_reason
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17)
            """,
            [
                (
                    a["application_id"], a["lead_id"], a["applicant_name"], a["product_type"],
                    a["requested_amount"], a["approved_amount"], a["interest_rate"], a["tenure_months"],
                    a["status"], a["submitted_at"], a["reviewed_at"], a["approved_at"], a["disbursed_at"],
                    a["branch_id"], a["officer_id"], a["processing_days"], a["rejection_reason"],
                )
                for a in apps
            ],
        )
        print(f"Inserted {len(apps)} loan applications.")

        # Insert disbursements
        await ops_conn.executemany(
            """
            INSERT INTO disbursements (application_id, amount, disbursed_at, method, branch_id, officer_id)
            VALUES ($1, $2, $3, $4, $5, $6)
            """,
            [
                (
                    d["application_id"], d["amount"], d["disbursed_at"],
                    d["method"], d["branch_id"], d["officer_id"],
                )
                for d in disbursements
            ],
        )
        print(f"Inserted {len(disbursements)} disbursements.")

        # Insert operations_metrics
        await ops_conn.executemany(
            """
            INSERT INTO operations_metrics (
                month, branch_id, product_type, applications, approvals,
                rejections, disbursements, total_disbursed, avg_processing_days
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
            """,
            [
                (
                    m["month"], m["branch_id"], m["product_type"],
                    m["applications"], m["approvals"], m["rejections"],
                    m["disbursements"], m["total_disbursed"], m["avg_processing_days"],
                )
                for m in metrics
            ],
        )
        print(f"Inserted {len(metrics)} operations_metrics rows.")

        # --- Verification ---
        app_count = await ops_conn.fetchval("SELECT COUNT(*) FROM loan_applications")
        disb_count = await ops_conn.fetchval("SELECT COUNT(*) FROM disbursements")
        metrics_count = await ops_conn.fetchval("SELECT COUNT(*) FROM operations_metrics")
        print(f"\nVerification: {app_count} applications, {disb_count} disbursements, {metrics_count} metrics")

        print("\n--- Application Status Distribution ---")
        rows = await ops_conn.fetch(
            "SELECT status, COUNT(*) AS cnt FROM loan_applications GROUP BY status ORDER BY cnt DESC"
        )
        for row in rows:
            print(f"  {row['status']}: {row['cnt']}")

        print("\n--- Disbursement Method Distribution ---")
        rows = await ops_conn.fetch(
            "SELECT method, COUNT(*) AS cnt FROM disbursements GROUP BY method ORDER BY cnt DESC"
        )
        for row in rows:
            print(f"  {row['method']}: {row['cnt']}")

        print("\n--- Product Type Distribution ---")
        rows = await ops_conn.fetch(
            "SELECT product_type, COUNT(*) AS cnt FROM loan_applications GROUP BY product_type ORDER BY cnt DESC"
        )
        for row in rows:
            print(f"  {row['product_type']}: {row['cnt']}")

        print("\n--- Lead ID Coverage ---")
        linked = await ops_conn.fetchval(
            "SELECT COUNT(*) FROM loan_applications WHERE lead_id IS NOT NULL"
        )
        unlinked = await ops_conn.fetchval(
            "SELECT COUNT(*) FROM loan_applications WHERE lead_id IS NULL"
        )
        print(f"  Linked to lead: {linked}, Walk-in (no lead): {unlinked}")

        print("\n--- Monthly Application Distribution ---")
        rows = await ops_conn.fetch(
            "SELECT EXTRACT(MONTH FROM submitted_at) AS m, COUNT(*) AS cnt "
            "FROM loan_applications GROUP BY m ORDER BY m"
        )
        for row in rows:
            print(f"  Month {int(row['m'])}: {row['cnt']}")

        # Verify no duplicate (month, branch_id, product_type) in operations_metrics
        dup_count = await ops_conn.fetchval(
            """
            SELECT COUNT(*) FROM (
                SELECT month, branch_id, product_type, COUNT(*) AS cnt
                FROM operations_metrics
                GROUP BY month, branch_id, product_type
                HAVING COUNT(*) > 1
            ) dupes
            """
        )
        print(f"\nDuplicate metric rows (should be 0): {dup_count}")

    finally:
        await leads_conn.close()
        await ops_conn.close()


if __name__ == "__main__":
    asyncio.run(seed())
