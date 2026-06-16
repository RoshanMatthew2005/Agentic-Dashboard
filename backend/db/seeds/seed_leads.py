"""
Seed script for leads_db.
Run: python -m backend.db.seeds.seed_leads
"""
import asyncio
import random
from datetime import datetime, timedelta
from decimal import Decimal

import asyncpg

# Add project root to path if needed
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

SOURCES = ["website", "referral", "branch", "partner", "digital_campaign"]
SOURCE_WEIGHTS = [120, 100, 100, 100, 80]

PRODUCT_TYPES = ["personal", "home", "business", "auto", "education"]
PRODUCT_WEIGHTS = [110, 100, 100, 100, 90]

STATUSES = ["new", "contacted", "qualified", "converted", "rejected", "dormant"]
STATUS_WEIGHTS = [50, 75, 100, 175, 75, 25]

AMOUNT_RANGES = {
    "personal":  (50_000, 500_000),
    "home":      (1_000_000, 10_000_000),
    "business":  (500_000, 5_000_000),
    "auto":      (200_000, 2_000_000),
    "education": (100_000, 2_000_000),
}

INTERACTION_TYPES = ["call", "email", "sms", "meeting"]
INTERACTION_TYPE_WEIGHTS = [50, 25, 15, 10]

OUTCOMES = ["interested", "callback", "not_interested", "no_answer"]

INTERACTION_NOTES = [
    "Discussed loan terms and interest rates",
    "Will call back tomorrow",
    "Requested documentation checklist",
    "Not interested at this time",
    "Referred to branch for in-person meeting",
    "Sent loan comparison email",
    "Confirmed income documents",
    "Asked about prepayment options",
    "Scheduled follow-up for next week",
    "Provided EMI calculator details",
    None, None, None, None, None, None,  # ~60% NULL
]

LEAD_NOTES = [
    "Interested in home loan for new property",
    "Callback requested for next week",
    "Referred by existing customer",
    "Looking for business expansion loan",
    "Wants quick disbursement",
    "Comparing rates with other banks",
    "First-time borrower",
    "Existing customer — cross-sell opportunity",
    "High-value lead from partner channel",
    "Needs pre-approval letter",
    None, None, None, None, None, None, None,  # ~70% NULL
]


def random_date_in_2025() -> datetime:
    """Generate a random datetime in 2025 with slight Q3-Q4 bias."""
    # Weights per month: slightly more in later months
    month_weights = [7, 7, 8, 8, 8, 8, 9, 9, 9, 9, 9, 9]
    month = random.choices(range(1, 13), weights=month_weights, k=1)[0]
    day = random.randint(1, 28)  # Safe for all months
    hour = random.randint(8, 18)
    minute = random.randint(0, 59)
    return datetime(2025, month, day, hour, minute, 0)


def generate_leads(n: int = 500) -> list[dict]:
    """Generate n lead records."""
    leads = []
    statuses_pool = random.choices(STATUSES, weights=STATUS_WEIGHTS, k=n)
    sources_pool = random.choices(SOURCES, weights=SOURCE_WEIGHTS, k=n)
    products_pool = random.choices(PRODUCT_TYPES, weights=PRODUCT_WEIGHTS, k=n)

    for i in range(n):
        lead_id = f"LD-2025-{i + 1:05d}"
        first = random.choice(FIRST_NAMES)
        last = random.choice(LAST_NAMES)
        status = statuses_pool[i]
        source = sources_pool[i]
        product = products_pool[i]
        created_at = random_date_in_2025()
        branch_id = random.randint(1, 5)
        assigned_to = (
            random.randint(1, 5)
            if status != "new"
            else (random.randint(1, 5) if random.random() < 0.3 else None)
        )

        lo, hi = AMOUNT_RANGES[product]
        # Round to nearest 10,000
        amount = Decimal(str(round(random.uniform(lo, hi) / 10000) * 10000))

        email = f"{first.lower()}.{last.lower()}@example.com" if random.random() > 0.1 else None
        phone = f"9{random.randint(100000000, 999999999)}"

        converted_at = None
        if status == "converted":
            converted_at = created_at + timedelta(days=random.randint(1, 30))

        updated_at = created_at + timedelta(days=random.randint(0, 15))

        leads.append({
            "lead_id": lead_id,
            "applicant_name": f"{first} {last}",
            "phone": phone,
            "email": email,
            "source": source,
            "product_type": product,
            "requested_amount": amount,
            "status": status,
            "assigned_to": assigned_to,
            "branch_id": branch_id,
            "created_at": created_at,
            "updated_at": updated_at,
            "converted_at": converted_at,
            "notes": random.choice(LEAD_NOTES),
        })

    return leads


def generate_interactions(leads: list[dict], target_total: int = 1500) -> list[dict]:
    """Generate interactions for existing leads."""
    interactions = []

    # Determine how many interactions per lead based on status
    interaction_counts = {
        "new": (0, 1),
        "contacted": (1, 3),
        "qualified": (2, 5),
        "converted": (3, 8),
        "rejected": (1, 4),
        "dormant": (0, 2),
    }

    for lead in leads:
        lo, hi = interaction_counts[lead["status"]]
        count = random.randint(lo, hi)

        for j in range(count):
            itype = random.choices(INTERACTION_TYPES, weights=INTERACTION_TYPE_WEIGHTS, k=1)[0]

            # Duration depends on type
            duration = None
            if itype == "call":
                duration = random.randint(30, 600)
            elif itype == "meeting":
                duration = random.randint(300, 3600)

            # Outcome distribution varies by lead status
            if lead["status"] == "converted":
                outcome = random.choices(OUTCOMES, weights=[50, 30, 5, 15], k=1)[0]
            elif lead["status"] == "rejected":
                outcome = random.choices(OUTCOMES, weights=[10, 15, 50, 25], k=1)[0]
            else:
                outcome = random.choices(OUTCOMES, weights=[30, 30, 15, 25], k=1)[0]

            interaction_date = lead["created_at"] + timedelta(
                days=random.randint(0, 30),
                hours=random.randint(0, 8),
            )

            interactions.append({
                "lead_id": lead["lead_id"],
                "agent_id": lead["assigned_to"] or random.randint(1, 5),
                "type": itype,
                "outcome": outcome,
                "duration_seconds": duration,
                "notes": random.choice(INTERACTION_NOTES),
                "created_at": interaction_date,
            })

    return interactions


async def seed():
    dsn = settings.leads_db_url.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)

    try:
        # Clear existing data (interactions first due to FK)
        await conn.execute("DELETE FROM lead_interactions")
        await conn.execute("DELETE FROM leads")
        print("Cleared existing leads data.")

        # Generate data
        leads = generate_leads(500)
        interactions = generate_interactions(leads, 1500)

        # Insert leads
        await conn.executemany(
            """
            INSERT INTO leads (lead_id, applicant_name, phone, email, source, product_type,
                               requested_amount, status, assigned_to, branch_id,
                               created_at, updated_at, converted_at, notes)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
            """,
            [
                (
                    l["lead_id"], l["applicant_name"], l["phone"], l["email"],
                    l["source"], l["product_type"], l["requested_amount"],
                    l["status"], l["assigned_to"], l["branch_id"],
                    l["created_at"], l["updated_at"], l["converted_at"], l["notes"],
                )
                for l in leads
            ],
        )
        print(f"Inserted {len(leads)} leads.")

        # Insert interactions
        await conn.executemany(
            """
            INSERT INTO lead_interactions (lead_id, agent_id, type, outcome,
                                           duration_seconds, notes, created_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            """,
            [
                (
                    i["lead_id"], i["agent_id"], i["type"], i["outcome"],
                    i["duration_seconds"], i["notes"], i["created_at"],
                )
                for i in interactions
            ],
        )
        print(f"Inserted {len(interactions)} lead interactions.")

        # Verify counts
        lead_count = await conn.fetchval("SELECT COUNT(*) FROM leads")
        interaction_count = await conn.fetchval("SELECT COUNT(*) FROM lead_interactions")
        print(f"\nVerification: {lead_count} leads, {interaction_count} interactions")

        # Distribution checks
        print("\n--- Status Distribution ---")
        rows = await conn.fetch(
            "SELECT status, COUNT(*) AS cnt FROM leads GROUP BY status ORDER BY cnt DESC"
        )
        for row in rows:
            print(f"  {row['status']}: {row['cnt']}")

        print("\n--- Source Distribution ---")
        rows = await conn.fetch(
            "SELECT source, COUNT(*) AS cnt FROM leads GROUP BY source ORDER BY cnt DESC"
        )
        for row in rows:
            print(f"  {row['source']}: {row['cnt']}")

        print("\n--- Product Type Distribution ---")
        rows = await conn.fetch(
            "SELECT product_type, COUNT(*) AS cnt FROM leads GROUP BY product_type ORDER BY cnt DESC"
        )
        for row in rows:
            print(f"  {row['product_type']}: {row['cnt']}")

        print("\n--- Monthly Distribution ---")
        rows = await conn.fetch(
            "SELECT EXTRACT(MONTH FROM created_at) AS m, COUNT(*) AS cnt "
            "FROM leads GROUP BY m ORDER BY m"
        )
        for row in rows:
            print(f"  Month {int(row['m'])}: {row['cnt']}")

    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(seed())
