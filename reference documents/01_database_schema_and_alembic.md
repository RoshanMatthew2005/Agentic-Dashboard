# Database Schema & Alembic Migration Reference

## Overview

The platform uses **four independent PostgreSQL 16 databases**, one per business domain. There are no enforced foreign keys across database boundaries — cross-DB relationships are maintained as shared VARCHAR values (e.g. `lead_id`, `application_id`). Only within-database FK relationships are enforced at the database level.

```
leads_db          operations_db        risk_db           audit_db
─────────         ─────────────        ───────           ────────
leads             loan_applications    risk_assessments  users
lead_interactions operations_metrics  defaults          conversations
                  disbursements        portfolio_risk    pipeline_runs
                                                         agent_steps
                                                         security_events
```

**Shared logical keys (no FK enforcement across DBs):**

| Key | Type | Appears In |
|-----|------|-----------|
| `lead_id` | VARCHAR(20) | leads, lead_interactions, loan_applications |
| `application_id` | VARCHAR(20) | loan_applications, disbursements, risk_assessments, defaults |
| `branch_id` | INTEGER | leads, loan_applications, disbursements, operations_metrics, defaults, portfolio_risk, users |
| `product_type` | VARCHAR(50) | leads, loan_applications, operations_metrics, portfolio_risk |
| user refs (`assigned_to`, `agent_id`, `officer_id`) | INTEGER | leads, lead_interactions, loan_applications |

---

## Database 1: leads_db

### Table: `leads`

Stores one row per prospective customer (a "lead") tracked by the sales team.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | Surrogate PK |
| `lead_id` | VARCHAR(20) | UNIQUE NOT NULL | Business key (e.g. `LEAD-001`) |
| `applicant_name` | VARCHAR(100) | NOT NULL | Full name |
| `phone` | VARCHAR(20) | | Contact number |
| `email` | VARCHAR(100) | | Email address |
| `source` | VARCHAR(50) | | Origin: `website`, `referral`, `walk_in`, `tele_calling`, `dsa`, `branch` |
| `product_type` | VARCHAR(50) | | `personal_loan`, `home_loan`, `gold_loan`, `business_loan`, `vehicle_loan` |
| `requested_amount` | DECIMAL(15,2) | | Loan amount requested |
| `status` | VARCHAR(20) | DEFAULT `'new'` | `new`, `contacted`, `qualified`, `converted`, `lost` |
| `assigned_to` | INTEGER | | Logical ref to `audit_db.users.id` |
| `branch_id` | INTEGER | | Shared dimension |
| `notes` | TEXT | | Free-text notes |
| `converted_at` | TIMESTAMPTZ | | When lead was converted to application |
| `created_at` | TIMESTAMPTZ | NOT NULL | Auto-set on insert |
| `updated_at` | TIMESTAMPTZ | NOT NULL | Auto-set on insert |

**Indexes:** `status`, `assigned_to`, `branch_id`, `created_at`, `product_type`, `source`

---

### Table: `lead_interactions`

Logs every agent-to-lead interaction (call, visit, email, etc.).

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `lead_id` | VARCHAR(20) | FK → `leads(lead_id)` NOT NULL | Enforced within leads_db |
| `agent_id` | INTEGER | | Logical ref to `audit_db.users.id` |
| `type` | VARCHAR(50) | | `call`, `email`, `visit`, `whatsapp`, `sms` |
| `outcome` | VARCHAR(50) | | `interested`, `not_interested`, `callback`, `converted`, `no_answer` |
| `duration_seconds` | INTEGER | | Call/meeting duration |
| `notes` | TEXT | | |
| `created_at` | TIMESTAMPTZ | NOT NULL | |

**Indexes:** `lead_id`, `agent_id`, `created_at`

**Seed counts:** ~500 leads, ~1700 interactions

---

## Database 2: operations_db

### Table: `loan_applications`

Core loan lifecycle record from submission through disbursement or rejection.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `application_id` | VARCHAR(20) | UNIQUE NOT NULL | e.g. `LA-2025-00001` |
| `lead_id` | VARCHAR(20) | | Logical ref to `leads.lead_id` (no FK) |
| `applicant_name` | VARCHAR(100) | NOT NULL | |
| `product_type` | VARCHAR(50) | | |
| `requested_amount` | DECIMAL(15,2) | | |
| `approved_amount` | DECIMAL(15,2) | | NULL until approval |
| `interest_rate` | DECIMAL(5,2) | | Annual interest rate |
| `tenure_months` | INTEGER | | Loan tenure |
| `status` | VARCHAR(20) | DEFAULT `'submitted'` | `submitted`, `under_review`, `disbursed`, `rejected` |
| `branch_id` | INTEGER | | |
| `officer_id` | INTEGER | | Logical ref to `audit_db.users.id` |
| `submitted_at` | TIMESTAMPTZ | NOT NULL | |
| `reviewed_at` | TIMESTAMPTZ | | |
| `approved_at` | TIMESTAMPTZ | | |
| `disbursed_at` | TIMESTAMPTZ | | NULL until disbursed |
| `processing_days` | INTEGER | | Days from submit to decision |
| `rejection_reason` | VARCHAR(200) | | NULL unless rejected |

**Indexes:** `status`, `product_type`, `branch_id`, `officer_id`, `submitted_at`, `disbursed_at`

**Status values in seed data:** `disbursed` (200), `rejected` (60), `submitted` (20), `under_review` (20)

---

### Table: `operations_metrics`

Pre-aggregated monthly snapshot per branch + product type, used for fast BI queries.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `month` | DATE | NOT NULL | First day of month |
| `branch_id` | INTEGER | NOT NULL | |
| `product_type` | VARCHAR(50) | NOT NULL | |
| `applications` | INTEGER | DEFAULT 0 | Total submitted that month |
| `approvals` | INTEGER | DEFAULT 0 | Total approved |
| `rejections` | INTEGER | DEFAULT 0 | Total rejected |
| `disbursements` | INTEGER | DEFAULT 0 | Total disbursed count |
| `total_disbursed` | DECIMAL(18,2) | DEFAULT 0 | Sum of disbursed amounts |
| `avg_processing_days` | DECIMAL(8,2) | | |

**Unique constraint:** `(month, branch_id, product_type)`
**Indexes:** `month`, `branch_id`

---

### Table: `disbursements`

One row per disbursement event (a loan that was paid out).

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `application_id` | VARCHAR(20) | NOT NULL | Logical ref to `loan_applications.application_id` |
| `amount` | DECIMAL(15,2) | NOT NULL | Disbursed amount |
| `disbursed_at` | TIMESTAMPTZ | NOT NULL | |
| `method` | VARCHAR(50) | | `bank_transfer`, `cheque`, `upi` |
| `branch_id` | INTEGER | | |
| `officer_id` | INTEGER | | |

**Indexes:** `disbursed_at`, `branch_id`

**Seed counts:** 200 disbursements, 300 operations_metrics rows

---

## Database 3: risk_db

### Table: `risk_assessments`

One credit-risk assessment per loan application.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `application_id` | VARCHAR(20) | NOT NULL | Logical ref to `loan_applications.application_id` |
| `credit_score` | INTEGER | | 300–900 range |
| `debt_to_income` | DECIMAL(5,3) | | DTI ratio (0.0–1.0) |
| `risk_score` | DECIMAL(5,2) | | 0–100 composite score |
| `risk_category` | VARCHAR(50) | | `very_high`, `high`, `medium`, `low` |
| `recommendation` | VARCHAR(50) | | `approve`, `reject`, `manual_review` |
| `assessment_date` | TIMESTAMPTZ | | |
| `model_version` | VARCHAR(20) | | `v2.1` or `v2.2` |
| `factors` | JSONB | | Contributing factors (free-form) |

**Indexes:** `application_id`, `risk_category`, `assessment_date`, `risk_score`

---

### Table: `defaults`

Tracks loan applications that entered default (missed payments).

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `application_id` | VARCHAR(20) | NOT NULL | |
| `default_date` | DATE | | When default began |
| `outstanding` | DECIMAL(15,2) | | Outstanding principal |
| `recovery_amount` | DECIMAL(15,2) | | Amount recovered so far |
| `days_overdue` | INTEGER | | Days since last payment |
| `status` | VARCHAR(20) | DEFAULT `'active'` | `active`, `recovered`, `written_off` |
| `branch_id` | INTEGER | | |

**Indexes:** `default_date`, `status`, `branch_id`

---

### Table: `portfolio_risk`

Monthly risk snapshot per branch + product type.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `snapshot_date` | DATE | NOT NULL | First day of month |
| `branch_id` | INTEGER | NOT NULL | |
| `product_type` | VARCHAR(50) | NOT NULL | |
| `total_exposure` | DECIMAL(18,2) | | Sum of all outstanding loans |
| `npa_amount` | DECIMAL(18,2) | | Non-performing asset value |
| `npa_percentage` | DECIMAL(6,3) | | NPA / total_exposure × 100 |
| `provision_amount` | DECIMAL(18,2) | | Set aside for expected losses |
| `avg_risk_score` | DECIMAL(6,2) | | Average risk score in portfolio |

**Unique constraint:** `(snapshot_date, branch_id, product_type)`
**Indexes:** `snapshot_date`

**Seed counts:** 300 risk_assessments, 20 defaults, 300 portfolio_risk rows

---

## Database 4: audit_db

### Table: `users`

All human users of the platform. This is the only table with write access from the application layer (in addition to the audit tables below).

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `username` | VARCHAR(50) | UNIQUE NOT NULL | Login username |
| `password_hash` | VARCHAR(255) | NOT NULL | bcrypt hash |
| `full_name` | VARCHAR(100) | NOT NULL | |
| `role` | VARCHAR(50) | NOT NULL | `telecaller`, `loan_officer`, `manager`, `auditor`, `admin` |
| `branch_id` | INTEGER | NULLABLE | NULL for auditor and admin |
| `is_active` | BOOLEAN | DEFAULT TRUE | |

**Indexes:** `role`, `branch_id`

**Seeded users:** telecaller1, loan_officer1, manager1, auditor1, admin1 (all password: `password123`)

---

### Table: `conversations`

One row per user query turn. Stores the full question + system response for multi-turn context.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `session_id` | VARCHAR(50) | NOT NULL | Groups turns in one session |
| `user_id` | INTEGER | NOT NULL | Ref to `users.id` |
| `turn_number` | INTEGER | NOT NULL | Increments within a session |
| `user_prompt` | TEXT | NOT NULL | The question the user asked |
| `system_response` | JSONB | | Full response: `{text, follow_up, widget_type, insights, quality_summary, run_id, duration_ms, temporal?, resolved_filters?}` |
| `intent` | VARCHAR(50) | | Detected NLU intent |
| `entities` | JSONB | | Extracted entities list |
| `created_at` | TIMESTAMPTZ | | |

**Indexes:** `session_id`, `user_id`, `created_at`

---

### Table: `pipeline_runs`

One row per full 15-agent pipeline execution.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `run_id` | VARCHAR(50) | UNIQUE NOT NULL | UUID e.g. `a697cc52-...` |
| `session_id` | VARCHAR(50) | NOT NULL | |
| `user_id` | INTEGER | NOT NULL | |
| `prompt` | TEXT | NOT NULL | The prompt that triggered the run |
| `status` | VARCHAR(20) | NOT NULL | `success`, `failed`, `partial`, `empty_result`, `security_block` |
| `started_at` | TIMESTAMPTZ | NOT NULL | |
| `completed_at` | TIMESTAMPTZ | | |
| `duration_ms` | INTEGER | | Total wall-clock time |
| `total_tokens` | INTEGER | DEFAULT 0 | Sum of all LLM tokens used |
| `error_message` | TEXT | | First error, if any |
| `attempt_number` | INTEGER | NOT NULL DEFAULT 1 | Retry ordinal (added in migration 005) |

**Indexes:** `session_id`, `status`, `started_at`

---

### Table: `agent_steps`

Per-agent timing record within a pipeline run.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `run_id` | VARCHAR(50) | FK → `pipeline_runs(run_id)` NOT NULL | Enforced within audit_db |
| `agent_name` | VARCHAR(50) | NOT NULL | e.g. `NLUAgent`, `SQLGeneratorAgent` |
| `step_order` | INTEGER | NOT NULL | 1–15 |
| `started_at` | TIMESTAMPTZ | | |
| `completed_at` | TIMESTAMPTZ | | |
| `duration_ms` | INTEGER | | |
| `tokens_used` | INTEGER | | LLM tokens for this step |
| `status` | VARCHAR(20) | | `success` or `failed` |
| `error_message` | TEXT | | |
| `metadata` | JSONB | | Agent-specific extra data |

**Indexes:** `run_id`

---

### Table: `security_events`

Audit log of RBAC violations, SQL injection attempts, and security blocks.

| Column | Type | Constraints | Notes |
|--------|------|-------------|-------|
| `id` | SERIAL | PRIMARY KEY | |
| `run_id` | VARCHAR(50) | NULLABLE | Logical ref (no FK) |
| `user_id` | INTEGER | NULLABLE | |
| `event_type` | VARCHAR(50) | NOT NULL | e.g. `rbac_violation`, `sql_injection_attempt` |
| `severity` | VARCHAR(20) | NOT NULL | `high`, `medium`, `low` |
| `details` | JSONB | | Full event context |
| `ip_address` | VARCHAR(45) | | IPv4 or IPv6 |
| `created_at` | TIMESTAMPTZ | | |

**Indexes:** `event_type`, `severity`, `created_at`

---

## Cross-Database Relationship Map

```
leads_db                     operations_db              risk_db               audit_db
─────────────────────        ────────────────────       ──────────────        ──────────────────
leads.lead_id ──────────────► loan_applications.lead_id
leads.assigned_to ──────────────────────────────────────────────────────────► users.id
lead_interactions.lead_id ──► leads.lead_id (FK enforced)
lead_interactions.agent_id ─────────────────────────────────────────────────► users.id

loan_applications.application_id ──────────────────────► risk_assessments.application_id
loan_applications.application_id ─► disbursements.application_id
loan_applications.application_id ──────────────────────► defaults.application_id
loan_applications.officer_id ───────────────────────────────────────────────► users.id

pipeline_runs.run_id ◄─── agent_steps.run_id (FK enforced)
pipeline_runs.run_id ◄─── security_events.run_id (logical, nullable)
```

| Relationship | From | To | Enforced? |
|---|---|---|---|
| Interaction → Lead | `lead_interactions.lead_id` | `leads.lead_id` | YES (FK in leads_db) |
| Application → Lead | `loan_applications.lead_id` | `leads.lead_id` | NO (logical) |
| Disbursement → Application | `disbursements.application_id` | `loan_applications.application_id` | NO (logical) |
| Risk → Application | `risk_assessments.application_id` | `loan_applications.application_id` | NO (logical) |
| Default → Application | `defaults.application_id` | `loan_applications.application_id` | NO (logical) |
| Agent Step → Run | `agent_steps.run_id` | `pipeline_runs.run_id` | YES (FK in audit_db) |
| User Refs | `assigned_to`, `agent_id`, `officer_id` | `users.id` | NO (logical) |

---

## Alembic Multi-Database Migration System

### How It Works

Standard Alembic assumes one database. This project extends it to support four independent databases using the **`-x db=<name>`** command-line argument.

**Key file: `alembic/env.py`**

```python
# Maps db name → asyncpg URL from settings
_DB_NAMES = {
    "leads":      settings.leads_db_url,
    "operations": settings.operations_db_url,
    "risk":       settings.risk_db_url,
    "audit":      settings.audit_db_url,
}

# Reads the -x db=<name> arg at runtime
def _resolve_url(config):
    db_name = context.get_x_argument(as_dictionary=True).get("db", "leads")
    return _DB_NAMES[db_name]
```

Each database has its own independent migration chain with `down_revision = None` (no common ancestor). The migrations are **SQL-based** (not autogenerate) — all DDL is written manually in each migration file.

**Async execution:** Uses `create_async_engine` + `asyncio.run(do_migrations())` for the online mode.

---

### Migration Files

| File | Rev | Database | What It Creates |
|------|-----|----------|-----------------|
| `001_create_leads_schema.py` | 001 | leads | `leads`, `lead_interactions` (8 indexes, 1 FK) |
| `002_create_operations_schema.py` | 002 | operations | `loan_applications`, `operations_metrics`, `disbursements` (10 indexes) |
| `003_create_risk_schema.py` | 003 | risk | `risk_assessments`, `defaults`, `portfolio_risk` (8 indexes) |
| `004_create_audit_schema.py` | 004 | audit | `users`, `conversations`, `pipeline_runs`, `agent_steps`, `security_events` (12 indexes, 1 FK) |
| `005_add_attempt_number.py` | 005 | audit | Adds `pipeline_runs.attempt_number` column |

---

### Migration Command Reference

```bash
# Run all migrations (first-time setup)
alembic -x db=leads      upgrade 001
alembic -x db=operations upgrade 002
alembic -x db=risk       upgrade 003
alembic -x db=audit      upgrade 004
alembic -x db=audit      upgrade 005   # adds attempt_number column

# Check current state of each database
alembic -x db=leads      current
alembic -x db=operations current
alembic -x db=risk       current
alembic -x db=audit      current

# Roll back a specific database
alembic -x db=leads      downgrade base   # removes all tables from leads_db
alembic -x db=audit      downgrade 004    # rolls back attempt_number column only

# Show migration history
alembic -x db=leads      history

# Emit raw SQL without running it (offline mode)
alembic -x db=leads      upgrade 001 --sql
```

> **Note:** Using `upgrade head` may fail in a multi-root setup. Always specify the explicit revision ID (`001`, `002`, etc.).

---

### Why Separate Databases?

1. **Domain isolation** — Each team (sales, operations, risk, compliance) owns its database independently.
2. **RBAC enforcement** — Telecallers are blocked from `risk_db` and `audit_db` at the connection level, not just row level.
3. **Independent scaling** — The risk database can run on higher-memory hardware without affecting leads queries.
4. **Audit integrity** — `audit_db` is the only DB with write access granted to the application user.

---

## Seed Data Summary

Run these scripts in order after migrations (operations depends on leads for lead_id cross-DB references):

```bash
python backend/db/seeds/seed_leads.py        # 500 leads, ~1700 interactions
python backend/db/seeds/seed_operations.py   # 300 applications, 200 disbursements, 300 metrics
python backend/db/seeds/seed_risk.py         # 300 risk assessments, 20 defaults, 300 portfolio snapshots
python backend/db/seeds/seed_audit.py        # 5 users, 50 conversation turns
```

Total: **~2682 rows across 13 tables**
