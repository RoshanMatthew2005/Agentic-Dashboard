# Database Schemas & Relationships

The platform uses **4 separate PostgreSQL databases**, each owned by a different domain. Cross-database relationships are **logical** (via shared `VARCHAR` keys like `lead_id` and `application_id`) — no enforced foreign keys exist across DB boundaries.

---

## 1. leads_db

Migration: `001_create_leads_schema.py`

### `leads`

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `lead_id` | VARCHAR(20) | UNIQUE NOT NULL |
| `applicant_name` | VARCHAR(200) | NOT NULL |
| `phone` | VARCHAR(15) | |
| `email` | VARCHAR(100) | |
| `source` | VARCHAR(50) | NOT NULL |
| `product_type` | VARCHAR(50) | NOT NULL |
| `requested_amount` | DECIMAL(15,2) | NOT NULL |
| `status` | VARCHAR(30) | NOT NULL, DEFAULT `'new'` |
| `assigned_to` | INTEGER | (agent/user ID, logical ref to `audit_db.users.id`) |
| `branch_id` | INTEGER | (logical ref to branch) |
| `created_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() |
| `updated_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() |
| `converted_at` | TIMESTAMPTZ | |
| `notes` | TEXT | |

**Indexes:** `status`, `assigned_to`, `branch_id`, `created_at`, `product_type`, `source`

---

### `lead_interactions`

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `lead_id` | VARCHAR(20) | FK → `leads.lead_id` (enforced within leads_db) |
| `agent_id` | INTEGER | NOT NULL (logical ref to `audit_db.users.id`) |
| `type` | VARCHAR(30) | NOT NULL |
| `outcome` | VARCHAR(30) | NOT NULL |
| `duration_seconds` | INTEGER | |
| `notes` | TEXT | |
| `created_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() |

**Indexes:** `lead_id`, `agent_id`, `created_at`

---

## 2. operations_db

Migration: `002_create_operations_schema.py`

### `loan_applications`

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `application_id` | VARCHAR(20) | UNIQUE NOT NULL |
| `lead_id` | VARCHAR(20) | (logical ref → `leads_db.leads.lead_id`) |
| `applicant_name` | VARCHAR(200) | NOT NULL |
| `product_type` | VARCHAR(50) | NOT NULL |
| `requested_amount` | DECIMAL(15,2) | NOT NULL |
| `approved_amount` | DECIMAL(15,2) | |
| `interest_rate` | DECIMAL(5,2) | |
| `tenure_months` | INTEGER | |
| `status` | VARCHAR(30) | NOT NULL, DEFAULT `'submitted'` |
| `submitted_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() |
| `reviewed_at` | TIMESTAMPTZ | |
| `approved_at` | TIMESTAMPTZ | |
| `disbursed_at` | TIMESTAMPTZ | |
| `branch_id` | INTEGER | NOT NULL |
| `officer_id` | INTEGER | NOT NULL (logical ref to `audit_db.users.id`) |
| `processing_days` | INTEGER | |
| `rejection_reason` | VARCHAR(200) | |

**Indexes:** `status`, `product_type`, `branch_id`, `officer_id`, `submitted_at`, `disbursed_at`

---

### `operations_metrics`

Aggregated monthly snapshot per branch + product type.

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `month` | DATE | NOT NULL |
| `branch_id` | INTEGER | NOT NULL |
| `product_type` | VARCHAR(50) | NOT NULL |
| `applications` | INTEGER | NOT NULL, DEFAULT 0 |
| `approvals` | INTEGER | NOT NULL, DEFAULT 0 |
| `rejections` | INTEGER | NOT NULL, DEFAULT 0 |
| `disbursements` | INTEGER | NOT NULL, DEFAULT 0 |
| `total_disbursed` | DECIMAL(18,2) | NOT NULL, DEFAULT 0 |
| `avg_processing_days` | DECIMAL(5,1) | |

**Unique:** `(month, branch_id, product_type)`
**Indexes:** `month`, `branch_id`

---

### `disbursements`

Individual disbursement events for each approved application.

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `application_id` | VARCHAR(20) | NOT NULL (logical ref → `loan_applications.application_id`) |
| `amount` | DECIMAL(15,2) | NOT NULL |
| `disbursed_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() |
| `method` | VARCHAR(30) | NOT NULL |
| `branch_id` | INTEGER | NOT NULL |
| `officer_id` | INTEGER | NOT NULL |

**Indexes:** `disbursed_at`, `branch_id`

---

## 3. risk_db

Migration: `003_create_risk_schema.py`

### `risk_assessments`

One assessment per loan application.

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `application_id` | VARCHAR(20) | NOT NULL (logical ref → `operations_db.loan_applications.application_id`) |
| `credit_score` | INTEGER | |
| `debt_to_income` | DECIMAL(5,2) | |
| `risk_category` | VARCHAR(20) | NOT NULL |
| `risk_score` | DECIMAL(5,2) | NOT NULL |
| `assessment_date` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() |
| `model_version` | VARCHAR(20) | NOT NULL |
| `factors` | JSONB | |
| `recommendation` | VARCHAR(20) | NOT NULL |

**Indexes:** `application_id`, `risk_category`, `assessment_date`, `risk_score`

---

### `defaults`

Tracks loan applications that have gone into default.

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `application_id` | VARCHAR(20) | NOT NULL (logical ref → `operations_db.loan_applications.application_id`) |
| `default_date` | DATE | NOT NULL |
| `outstanding` | DECIMAL(15,2) | NOT NULL |
| `days_overdue` | INTEGER | NOT NULL |
| `recovery_amount` | DECIMAL(15,2) | DEFAULT 0 |
| `status` | VARCHAR(20) | NOT NULL, DEFAULT `'active'` |
| `branch_id` | INTEGER | NOT NULL |

**Indexes:** `default_date`, `status`, `branch_id`

---

### `portfolio_risk`

Monthly snapshot of risk exposure per branch + product type.

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `snapshot_date` | DATE | NOT NULL |
| `branch_id` | INTEGER | NOT NULL |
| `product_type` | VARCHAR(50) | NOT NULL |
| `total_exposure` | DECIMAL(18,2) | NOT NULL |
| `npa_amount` | DECIMAL(18,2) | NOT NULL, DEFAULT 0 |
| `npa_percentage` | DECIMAL(5,2) | NOT NULL, DEFAULT 0 |
| `provision_amount` | DECIMAL(18,2) | NOT NULL, DEFAULT 0 |
| `avg_risk_score` | DECIMAL(5,2) | |

**Unique:** `(snapshot_date, branch_id, product_type)`
**Indexes:** `snapshot_date`

---

## 4. audit_db

Migrations: `004_create_audit_schema.py` (base tables/indexes); `005_add_attempt_number.py` adds `attempt_number` to `pipeline_runs` only.

### `users`

System users with RBAC roles.

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `username` | VARCHAR(50) | UNIQUE NOT NULL |
| `password_hash` | VARCHAR(200) | NOT NULL |
| `full_name` | VARCHAR(200) | NOT NULL |
| `role` | VARCHAR(30) | NOT NULL |
| `branch_id` | INTEGER | (NULL for auditor/admin) |
| `is_active` | BOOLEAN | NOT NULL, DEFAULT TRUE |
| `created_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() |

**Indexes:** `role`, `branch_id`

---

### `conversations`

Every user prompt + system response turn in the dashboard.

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `session_id` | VARCHAR(50) | NOT NULL |
| `user_id` | INTEGER | NOT NULL (logical ref → `users.id`) |
| `turn_number` | INTEGER | NOT NULL |
| `user_prompt` | TEXT | NOT NULL |
| `system_response` | JSONB | NOT NULL (typically includes `text`, `follow_up`, `widget_type`, `widget` {type/spec/payload}, `insights`, `quality_summary`, `run_id`, `duration_ms`, optional `temporal`, `resolved_filters`) |
| `intent` | VARCHAR(50) | |
| `entities` | JSONB | |
| `created_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() |

**Indexes:** `session_id`, `user_id`, `created_at`

---

### `pipeline_runs`

One row per end-to-end 15-agent pipeline execution.

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `run_id` | VARCHAR(50) | UNIQUE NOT NULL |
| `session_id` | VARCHAR(50) | NOT NULL |
| `user_id` | INTEGER | NOT NULL |
| `prompt` | TEXT | NOT NULL |
| `status` | VARCHAR(20) | NOT NULL |
| `started_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() |
| `completed_at` | TIMESTAMPTZ | |
| `duration_ms` | INTEGER | |
| `total_tokens` | INTEGER | DEFAULT 0 |
| `error_message` | TEXT | |
| `attempt_number` | INTEGER | NOT NULL, DEFAULT `1` (pipeline retry ordinal; migration `005_add_attempt_number`) |

**Indexes:** `session_id`, `status`, `started_at`

---

### `agent_steps`

Per-agent timing and status within a pipeline run.

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `run_id` | VARCHAR(50) | FK → `pipeline_runs.run_id` (enforced within audit_db) |
| `agent_name` | VARCHAR(50) | NOT NULL |
| `step_order` | INTEGER | NOT NULL |
| `started_at` | TIMESTAMPTZ | NOT NULL |
| `completed_at` | TIMESTAMPTZ | |
| `duration_ms` | INTEGER | |
| `tokens_used` | INTEGER | DEFAULT 0 |
| `status` | VARCHAR(20) | NOT NULL |
| `error_message` | TEXT | |
| `metadata` | JSONB | |

**Indexes:** `run_id`

---

### `security_events`

Audit log of RBAC violations, injection attempts, and other security flags.

| Column | Type | Constraints |
|---|---|---|
| `id` | SERIAL | PRIMARY KEY |
| `run_id` | VARCHAR(50) | (nullable, no FK — run may not exist) |
| `user_id` | INTEGER | (nullable) |
| `event_type` | VARCHAR(50) | NOT NULL |
| `severity` | VARCHAR(20) | NOT NULL |
| `details` | JSONB | NOT NULL |
| `ip_address` | VARCHAR(45) | (IPv4 or IPv6) |
| `created_at` | TIMESTAMPTZ | NOT NULL, DEFAULT NOW() |

**Indexes:** `event_type`, `severity`, `created_at`

---

## Cross-Database Relationship Map

Primary keys use surrogate `id` (SERIAL); natural keys (`lead_id`, `application_id`, `run_id`) are UNIQUE unless noted.

```
leads_db.leads                    id (SERIAL PK), lead_id (VARCHAR UNIQUE NOT NULL)
leads_db.lead_interactions        lead_id → FK leads(lead_id); agent_id INTEGER NOT NULL

operations_db.loan_applications   id (SERIAL PK), application_id (VARCHAR UNIQUE NOT NULL), lead_id VARCHAR (logical → leads)
operations_db.disbursements       application_id VARCHAR (logical → loan_applications.application_id)
operations_db.operations_metrics  UNIQUE (month, branch_id, product_type)

risk_db.*                         application_id VARCHAR logical → operations loan_applications.application_id
                                  portfolio_risk: UNIQUE (snapshot_date, branch_id, product_type)

audit_db.users                    id (SERIAL PK); username UNIQUE NOT NULL
audit_db.conversations            session_id, user_id INTEGER (logical → users.id); system_response JSONB NOT NULL
audit_db.pipeline_runs            id (SERIAL PK), run_id (VARCHAR UNIQUE NOT NULL), attempt_number INTEGER NOT NULL DEFAULT 1 [005]
audit_db.agent_steps              run_id FK → pipeline_runs(run_id)
audit_db.security_events          run_id nullable, no FK (optional logical link to pipeline_runs.run_id)
```

Notes: `attempt_number` comes from migration `005_add_attempt_number.py`. The `agent_steps` foreign key targets the unique `run_id` string, not the surrogate `id`.

---

## Relationship Summary Table

| From | Field | To | Type | Enforced? |
|---|---|---|---|---|
| `lead_interactions.lead_id` | → | `leads.lead_id` | FK | YES (within leads_db) |
| `loan_applications.lead_id` | → | `leads.lead_id` | Logical | NO (cross-DB) |
| `disbursements.application_id` | → | `loan_applications.application_id` | Logical | NO (cross-DB) |
| `risk_assessments.application_id` | → | `loan_applications.application_id` | Logical | NO (cross-DB) |
| `defaults.application_id` | → | `loan_applications.application_id` | Logical | NO (cross-DB) |
| `leads.assigned_to` | → | `audit_db.users.id` | Logical | NO (cross-DB) |
| `lead_interactions.agent_id` | → | `audit_db.users.id` | Logical | NO (cross-DB) |
| `loan_applications.officer_id` | → | `audit_db.users.id` | Logical | NO (cross-DB) |
| `conversations.user_id` | → | `users.id` | Logical | NO (no FK defined) |
| `agent_steps.run_id` | → | `pipeline_runs.run_id` | FK | YES (within audit_db) |
| `security_events.run_id` | → | `pipeline_runs.run_id` | Logical | NO (nullable, no FK) |

---

## Shared Dimensions (No FK, Replicated by Value)

| Dimension | Used In |
|---|---|
| `branch_id` | leads, loan_applications, disbursements, operations_metrics, defaults, portfolio_risk, users |
| `product_type` | leads, loan_applications, operations_metrics, portfolio_risk |
| `lead_id` (VARCHAR) | leads, lead_interactions, loan_applications |
| `application_id` (VARCHAR) | loan_applications, disbursements, risk_assessments, defaults |
| `user_id` / `officer_id` / `assigned_to` / `agent_id` | leads, lead_interactions, loan_applications, conversations, pipeline_runs |
