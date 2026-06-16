"""
Seed script for audit_db.
Run: python -m backend.db.seeds.seed_audit
"""
import asyncio
import json
import random
from datetime import datetime, timedelta

import asyncpg
import bcrypt

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from backend.config import settings


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

USERS = [
    {"id": 1, "username": "telecaller1",  "full_name": "Aarav Sharma",  "role": "telecaller",   "branch_id": 1},
    {"id": 2, "username": "loan_officer1","full_name": "Priya Patel",   "role": "loan_officer", "branch_id": 2},
    {"id": 3, "username": "manager1",     "full_name": "Rahul Singh",   "role": "manager",      "branch_id": 3},
    {"id": 4, "username": "auditor1",     "full_name": "Kavya Reddy",   "role": "auditor",      "branch_id": None},
    {"id": 5, "username": "admin1",       "full_name": "Vikram Gupta",  "role": "admin",        "branch_id": None},
]

# 10 sessions: (session_id, user_id, theme, sample_turns)
SESSIONS = [
    {
        "session_id": "sess-001",
        "user_id": 3,
        "base_date": datetime(2025, 2, 10, 10, 0, 0),
        "turns": [
            ("Show me disbursement trends for 2025",
             {"text": "Here's the monthly disbursement trend for 2025.", "widget_type": "line_chart", "follow_up": "Break down by product type?"},
             "trend", [{"type": "metric", "value": "disbursements"}, {"type": "temporal", "value": "2025"}]),
            ("Break it down by product type",
             {"text": "Disbursements by product type across 12 months.", "widget_type": "stacked_bar", "follow_up": "Which branch leads?"},
             "comparison", [{"type": "metric", "value": "disbursements"}, {"type": "dimension", "value": "product_type"}]),
            ("Which branch has the highest disbursement?",
             {"text": "Branch 3 leads with ₹45M in total disbursements.", "widget_type": "bar_chart", "follow_up": "Show trend for Branch 3?"},
             "ranking", [{"type": "metric", "value": "disbursements"}, {"type": "dimension", "value": "branch"}]),
            ("Show the trend for that branch",
             {"text": "Branch 3 monthly disbursement trend shows consistent growth.", "widget_type": "line_chart", "follow_up": "Compare with other branches?"},
             "trend", [{"type": "filter", "value": "branch_id=3"}, {"type": "metric", "value": "disbursements"}]),
            ("Compare it with Branch 1 and 2",
             {"text": "Comparison of top 3 branches — Branch 3 leads in 9 of 12 months.", "widget_type": "line_chart", "follow_up": "Any risk concerns?"},
             "comparison", [{"type": "filter", "value": "branch_id in [1,2,3]"}, {"type": "metric", "value": "disbursements"}]),
        ],
    },
    {
        "session_id": "sess-002",
        "user_id": 2,
        "base_date": datetime(2025, 3, 5, 9, 30, 0),
        "turns": [
            ("Show me application status breakdown by branch",
             {"text": "Application status distribution across all 5 branches.", "widget_type": "stacked_bar", "follow_up": "Which branch has most rejections?"},
             "summary", [{"type": "metric", "value": "applications"}, {"type": "dimension", "value": "branch"}]),
            ("Which branch has the most rejections?",
             {"text": "Branch 2 has the highest rejection rate at 23%.", "widget_type": "bar_chart", "follow_up": "What are the top rejection reasons?"},
             "ranking", [{"type": "metric", "value": "rejections"}, {"type": "dimension", "value": "branch"}]),
            ("What are the top rejection reasons?",
             {"text": "Top reasons: Insufficient income (32%), Poor credit history (26%).", "widget_type": "pie_chart", "follow_up": "Has this improved over time?"},
             "analysis", [{"type": "metric", "value": "rejection_reason"}]),
            ("Show the trend over the year",
             {"text": "Rejection rate peaked in Q2 and improved in Q3-Q4.", "widget_type": "line_chart", "follow_up": "Compare approved vs rejected?"},
             "trend", [{"type": "metric", "value": "rejection_rate"}, {"type": "temporal", "value": "2025"}]),
            ("Show approved vs rejected for Q4",
             {"text": "Q4 approvals: 78%, rejections: 22% — best quarter of the year.", "widget_type": "bar_chart", "follow_up": None},
             "comparison", [{"type": "metric", "value": "applications"}, {"type": "temporal", "value": "Q4"}]),
        ],
    },
    {
        "session_id": "sess-003",
        "user_id": 5,
        "base_date": datetime(2025, 4, 15, 14, 0, 0),
        "turns": [
            ("Give me the NPA analysis for the full year",
             {"text": "NPA ratio improved from 5.1% in January to 3.2% in December.", "widget_type": "line_chart", "follow_up": "Break down by product type?"},
             "analysis", [{"type": "metric", "value": "npa"}, {"type": "temporal", "value": "2025"}]),
            ("Break it down by product type",
             {"text": "Personal loans have the highest NPA at 6.2%; home loans lowest at 1.8%.", "widget_type": "bar_chart", "follow_up": "Which branches drive personal loan NPA?"},
             "comparison", [{"type": "metric", "value": "npa"}, {"type": "dimension", "value": "product_type"}]),
            ("Which branches drive the personal loan NPA?",
             {"text": "Branches 1 and 4 account for 60% of personal loan NPAs.", "widget_type": "bar_chart", "follow_up": "Show their trend?"},
             "ranking", [{"type": "metric", "value": "npa"}, {"type": "filter", "value": "product_type=personal"}]),
            ("Show defaults that were recovered",
             {"text": "5 of 20 defaults were fully recovered — recovery rate of 25%.", "widget_type": "kpi_card", "follow_up": "What is the average recovery amount?"},
             "summary", [{"type": "metric", "value": "recovery"}, {"type": "filter", "value": "status=recovered"}]),
            ("What is the total provision amount?",
             {"text": "Total provisions across all branches: ₹12.4M as of December 2025.", "widget_type": "kpi_card", "follow_up": None},
             "summary", [{"type": "metric", "value": "provision_amount"}]),
        ],
    },
    {
        "session_id": "sess-004",
        "user_id": 3,
        "base_date": datetime(2025, 5, 20, 11, 0, 0),
        "turns": [
            ("Show me the lead conversion funnel",
             {"text": "Lead funnel: 500 leads → 175 converted (35% conversion rate).", "widget_type": "funnel_chart", "follow_up": "Which source converts best?"},
             "funnel", [{"type": "metric", "value": "lead_conversion"}]),
            ("Which source has the best conversion rate?",
             {"text": "Referral leads convert at 48% — highest among all sources.", "widget_type": "bar_chart", "follow_up": "How does branch compare to digital?"},
             "ranking", [{"type": "metric", "value": "conversion_rate"}, {"type": "dimension", "value": "source"}]),
            ("Compare branch walk-ins vs digital campaigns",
             {"text": "Branch: 42% conversion vs Digital campaign: 28% conversion.", "widget_type": "comparison_card", "follow_up": "What is the average time to convert?"},
             "comparison", [{"type": "dimension", "value": "source"}, {"type": "filter", "value": "source in [branch, digital_campaign]"}]),
            ("What is the average time to convert a lead?",
             {"text": "Average lead-to-conversion time: 12 days. Referrals are fastest at 7 days.", "widget_type": "kpi_card", "follow_up": "Show by product type?"},
             "analysis", [{"type": "metric", "value": "conversion_time"}]),
            ("Show conversion by product type",
             {"text": "Home loans have lowest conversion (28%), personal loans highest (41%).", "widget_type": "bar_chart", "follow_up": None},
             "comparison", [{"type": "metric", "value": "conversion_rate"}, {"type": "dimension", "value": "product_type"}]),
        ],
    },
    {
        "session_id": "sess-005",
        "user_id": 1,
        "base_date": datetime(2025, 6, 3, 9, 0, 0),
        "turns": [
            ("Show me my assigned leads",
             {"text": "You have 98 assigned leads: 12 new, 30 contacted, 35 qualified, 21 converted.", "widget_type": "kpi_card", "follow_up": "Show the ones needing follow-up?"},
             "summary", [{"type": "filter", "value": "assigned_to=1"}]),
            ("Which leads need a follow-up today?",
             {"text": "8 leads were last contacted more than 7 days ago.", "widget_type": "table", "follow_up": "Sort by last interaction date?"},
             "filter", [{"type": "metric", "value": "follow_up_required"}, {"type": "filter", "value": "assigned_to=1"}]),
            ("Show me qualified leads only",
             {"text": "35 qualified leads assigned to you across 4 branches.", "widget_type": "table", "follow_up": "Which product types?"},
             "filter", [{"type": "filter", "value": "status=qualified"}, {"type": "filter", "value": "assigned_to=1"}]),
            ("How many interactions have I done this month?",
             {"text": "You completed 47 interactions in June: 28 calls, 12 emails, 7 meetings.", "widget_type": "kpi_card", "follow_up": "Compare to last month?"},
             "summary", [{"type": "metric", "value": "interactions"}, {"type": "temporal", "value": "current_month"}]),
            ("Compare June to May",
             {"text": "June: 47 interactions vs May: 38 — 24% increase in activity.", "widget_type": "comparison_card", "follow_up": None},
             "comparison", [{"type": "metric", "value": "interactions"}, {"type": "temporal", "value": "June vs May"}]),
        ],
    },
    {
        "session_id": "sess-006",
        "user_id": 4,
        "base_date": datetime(2025, 7, 12, 15, 30, 0),
        "turns": [
            ("What is the average loan processing time?",
             {"text": "Average processing time across all applications: 9.2 days.", "widget_type": "kpi_card", "follow_up": "Break down by branch?"},
             "summary", [{"type": "metric", "value": "processing_days"}]),
            ("Break processing time down by branch",
             {"text": "Branch 5 is fastest at 6.1 days; Branch 2 slowest at 13.4 days.", "widget_type": "bar_chart", "follow_up": "What about by product type?"},
             "comparison", [{"type": "metric", "value": "processing_days"}, {"type": "dimension", "value": "branch"}]),
            ("Show processing time by product type",
             {"text": "Home loans take longest (14.2 days); personal loans fastest (5.8 days).", "widget_type": "bar_chart", "follow_up": "Has it improved over the year?"},
             "comparison", [{"type": "metric", "value": "processing_days"}, {"type": "dimension", "value": "product_type"}]),
            ("Show the monthly trend for processing time",
             {"text": "Processing time improved from 12.1 days in Jan to 7.3 days in Dec.", "widget_type": "line_chart", "follow_up": None},
             "trend", [{"type": "metric", "value": "processing_days"}, {"type": "temporal", "value": "2025"}]),
            ("Which officer has the fastest processing time?",
             {"text": "Officer 3 averages 5.2 days — 44% faster than the team average.", "widget_type": "kpi_card", "follow_up": None},
             "ranking", [{"type": "metric", "value": "processing_days"}, {"type": "dimension", "value": "officer"}]),
        ],
    },
    {
        "session_id": "sess-007",
        "user_id": 2,
        "base_date": datetime(2025, 8, 22, 10, 0, 0),
        "turns": [
            ("Show me the risk score distribution",
             {"text": "Risk scores: 40% low, 30% medium, 20% high, 10% very_high.", "widget_type": "pie_chart", "follow_up": "How does this correlate with defaults?"},
             "distribution", [{"type": "metric", "value": "risk_score"}]),
            ("Show correlation between risk score and defaults",
             {"text": "All 20 defaults had risk scores above 50 — strong positive correlation.", "widget_type": "scatter_chart", "follow_up": "What is the average credit score?"},
             "analysis", [{"type": "metric", "value": "risk_score"}, {"type": "metric", "value": "defaults"}]),
            ("What is the average credit score for approved loans?",
             {"text": "Average credit score for approved applications: 712.", "widget_type": "kpi_card", "follow_up": "Compare with rejected?"},
             "summary", [{"type": "metric", "value": "credit_score"}, {"type": "filter", "value": "recommendation=approve"}]),
            ("Compare credit scores for approved vs rejected",
             {"text": "Approved avg: 712 vs Rejected avg: 548 — 164-point difference.", "widget_type": "comparison_card", "follow_up": None},
             "comparison", [{"type": "metric", "value": "credit_score"}, {"type": "dimension", "value": "recommendation"}]),
            ("Which product type has the highest avg risk score?",
             {"text": "Personal loans have the highest avg risk score at 52.3.", "widget_type": "bar_chart", "follow_up": None},
             "ranking", [{"type": "metric", "value": "risk_score"}, {"type": "dimension", "value": "product_type"}]),
        ],
    },
    {
        "session_id": "sess-008",
        "user_id": 5,
        "base_date": datetime(2025, 9, 8, 14, 0, 0),
        "turns": [
            ("Show me the monthly performance KPIs for all branches",
             {"text": "September KPIs — total disbursements: ₹38.2M, approvals: 82%, avg processing: 8.1 days.", "widget_type": "kpi_card", "follow_up": "Compare to August?"},
             "summary", [{"type": "metric", "value": "kpi"}, {"type": "temporal", "value": "September"}]),
            ("Compare September to August KPIs",
             {"text": "Sep vs Aug: disbursements +12%, approval rate +3%, processing time -1.4 days.", "widget_type": "comparison_card", "follow_up": "Show the full Q3 summary?"},
             "comparison", [{"type": "temporal", "value": "Q3"}, {"type": "metric", "value": "kpi"}]),
            ("Show Q3 branch performance summary",
             {"text": "Q3 top performer: Branch 3 with ₹42M disbursed and 86% approval rate.", "widget_type": "table", "follow_up": "Which branch needs attention?"},
             "summary", [{"type": "temporal", "value": "Q3"}, {"type": "dimension", "value": "branch"}]),
            ("Which branch needs the most attention?",
             {"text": "Branch 2 has lowest approval rate (71%) and highest processing time (13.4 days).", "widget_type": "kpi_card", "follow_up": None},
             "analysis", [{"type": "dimension", "value": "branch"}, {"type": "metric", "value": "performance"}]),
            ("Show year-to-date totals",
             {"text": "YTD: 300 applications, ₹185M disbursed, 8.7% NPA, avg processing 9.2 days.", "widget_type": "kpi_card", "follow_up": None},
             "summary", [{"type": "temporal", "value": "YTD"}, {"type": "metric", "value": "kpi"}]),
        ],
    },
    {
        "session_id": "sess-009",
        "user_id": 3,
        "base_date": datetime(2025, 10, 14, 11, 0, 0),
        "turns": [
            ("What is the default rate by product type?",
             {"text": "Default rates — personal: 8.5%, business: 6.2%, auto: 5.1%, education: 4.3%, home: 2.1%.", "widget_type": "bar_chart", "follow_up": "Show recovery rates too?"},
             "analysis", [{"type": "metric", "value": "default_rate"}, {"type": "dimension", "value": "product_type"}]),
            ("Show recovery rates alongside default rates",
             {"text": "Personal loans: 8.5% default, 22% recovery. Home loans: 2.1% default, 45% recovery.", "widget_type": "grouped_bar", "follow_up": "Which branch has most defaults?"},
             "comparison", [{"type": "metric", "value": "default_rate"}, {"type": "metric", "value": "recovery_rate"}]),
            ("Which branch has the most defaults?",
             {"text": "Branch 4 accounts for 35% of all defaults — 7 of 20.", "widget_type": "bar_chart", "follow_up": "Show their NPA trend?"},
             "ranking", [{"type": "metric", "value": "defaults"}, {"type": "dimension", "value": "branch"}]),
            ("Show NPA trend for Branch 4 through 2025",
             {"text": "Branch 4 NPA peaked at 6.8% in April, improved to 4.1% by December.", "widget_type": "line_chart", "follow_up": None},
             "trend", [{"type": "filter", "value": "branch_id=4"}, {"type": "metric", "value": "npa"}]),
            ("What is the total outstanding on current defaults?",
             {"text": "Total outstanding on 12 active defaults: ₹8.4M. Provisions cover 42%.", "widget_type": "kpi_card", "follow_up": None},
             "summary", [{"type": "metric", "value": "outstanding"}, {"type": "filter", "value": "status=active"}]),
        ],
    },
    {
        "session_id": "sess-010",
        "user_id": 2,
        "base_date": datetime(2025, 11, 5, 9, 0, 0),
        "turns": [
            ("Which branches have the highest total disbursements?",
             {"text": "Top branches by disbursement: Branch 3 (₹42M), Branch 1 (₹38M), Branch 5 (₹35M).", "widget_type": "bar_chart", "follow_up": "Show their monthly trend?"},
             "ranking", [{"type": "metric", "value": "disbursements"}, {"type": "dimension", "value": "branch"}]),
            ("Show monthly disbursement trend for top 3 branches",
             {"text": "All 3 top branches show growth in Q3-Q4 — Branch 3 had the steepest increase.", "widget_type": "line_chart", "follow_up": "What product drives Branch 3?"},
             "trend", [{"type": "metric", "value": "disbursements"}, {"type": "filter", "value": "branch_id in [1,3,5]"}]),
            ("What product type drives Branch 3 disbursements?",
             {"text": "Home loans account for 48% of Branch 3 disbursements — ₹20.2M.", "widget_type": "pie_chart", "follow_up": "Compare with Branch 1?"},
             "analysis", [{"type": "filter", "value": "branch_id=3"}, {"type": "dimension", "value": "product_type"}]),
            ("Compare Branch 1 and Branch 3 product mix",
             {"text": "Branch 1 is more diversified; Branch 3 concentrated in home and business loans.", "widget_type": "stacked_bar", "follow_up": None},
             "comparison", [{"type": "filter", "value": "branch_id in [1,3]"}, {"type": "dimension", "value": "product_type"}]),
            ("Show officer-level disbursement breakdown for Branch 3",
             {"text": "Officer 3 leads within Branch 3 with ₹18M disbursed across 42 applications.", "widget_type": "table", "follow_up": None},
             "ranking", [{"type": "filter", "value": "branch_id=3"}, {"type": "dimension", "value": "officer"}]),
        ],
    },
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


# ---------------------------------------------------------------------------
# Seed
# ---------------------------------------------------------------------------

async def seed():
    dsn = settings.audit_db_url.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)

    try:
        # Clear in FK-safe order (pipeline_runs/agent_steps/security_events stay empty by design)
        await conn.execute("DELETE FROM conversations")
        await conn.execute("DELETE FROM users")
        print("Cleared existing audit data.")

        # --- users ---
        password_hash = hash_password("password123")
        await conn.executemany(
            """
            INSERT INTO users (id, username, password_hash, full_name, role, branch_id, is_active)
            VALUES ($1, $2, $3, $4, $5, $6, $7)
            """,
            [
                (u["id"], u["username"], password_hash, u["full_name"],
                 u["role"], u["branch_id"], True)
                for u in USERS
            ],
        )
        print(f"Inserted {len(USERS)} users.")

        # --- conversations ---
        conv_rows = []
        for session in SESSIONS:
            current_time = session["base_date"]
            for turn_num, (prompt, response, intent, entities) in enumerate(session["turns"], start=1):
                conv_rows.append({
                    "session_id":      session["session_id"],
                    "user_id":         session["user_id"],
                    "turn_number":     turn_num,
                    "user_prompt":     prompt,
                    "system_response": json.dumps(response),
                    "intent":          intent,
                    "entities":        json.dumps(entities),
                    "created_at":      current_time,
                })
                # 5-10 minute gap between turns
                current_time += timedelta(minutes=random.randint(5, 10))

        await conn.executemany(
            """
            INSERT INTO conversations
                (session_id, user_id, turn_number, user_prompt,
                 system_response, intent, entities, created_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
            """,
            [
                (c["session_id"], c["user_id"], c["turn_number"], c["user_prompt"],
                 c["system_response"], c["intent"], c["entities"], c["created_at"])
                for c in conv_rows
            ],
        )
        print(f"Inserted {len(conv_rows)} conversation turns.")

        # --- Verify ---
        user_count = await conn.fetchval("SELECT COUNT(*) FROM users")
        conv_count = await conn.fetchval("SELECT COUNT(*) FROM conversations")
        sess_count = await conn.fetchval("SELECT COUNT(DISTINCT session_id) FROM conversations")
        pr_count   = await conn.fetchval("SELECT COUNT(*) FROM pipeline_runs")
        as_count   = await conn.fetchval("SELECT COUNT(*) FROM agent_steps")
        se_count   = await conn.fetchval("SELECT COUNT(*) FROM security_events")

        print(f"\nVerification:")
        print(f"  users:           {user_count}")
        print(f"  conversations:   {conv_count} ({sess_count} sessions)")
        print(f"  pipeline_runs:   {pr_count}  (empty by design)")
        print(f"  agent_steps:     {as_count}  (empty by design)")
        print(f"  security_events: {se_count}  (empty by design)")

        roles = await conn.fetch(
            "SELECT role, username FROM users ORDER BY id"
        )
        print("\nUsers:")
        for row in roles:
            print(f"  {row['username']} ({row['role']})")

    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(seed())
