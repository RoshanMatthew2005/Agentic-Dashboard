# Pipeline Architecture — Abstract Overview

## What This System Does

A user types a natural-language question like *"Show me total loan disbursements by branch for Q4"* and the system:

1. Understands what the user is asking (intent, entities, time range)
2. Resolves any follow-up context or pronouns from previous turns
3. Figures out which database tables contain the answer
4. Generates and validates a safe SQL query
5. Executes it across one or more databases
6. Checks and cleans the results
7. Generates AI-written insights about what the data means
8. Picks the best visualization (chart, table, or KPI card)
9. Composes a natural-language response
10. Streams all of this back to the browser in real time

---

## High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                          BROWSER                                │
│   React Dashboard  ←──── REST/WebSocket ─────► FastAPI          │
│   (charts, insights,      (JWT auth,            (rate limiting,  │
│    chat thread)            progress events)      CORS, health)   │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│                     CREWAI FLOW ORCHESTRATOR                    │
│                                                                 │
│   LoanState (shared Pydantic model flows through all agents)    │
│                                                                 │
│   A01 NLU → A02 Context → A03 Schema → A04 Planner             │
│       → A05 SQL Gen → A06 Validator → A07 Executor             │
│       → A08 Quality → A09 Normalizer → A10 Insight             │
│       → A11 Widget Select → A12 Data Mapper → A13 Render Prep  │
│       → A14 Response → A15 Audit                               │
└─────────────────────────────────────────────────────────────────┘
        │              │              │              │
        ▼              ▼              ▼              ▼
┌──────────┐  ┌──────────────┐  ┌─────────┐  ┌──────────┐
│ leads_db │  │operations_db │  │ risk_db │  │ audit_db │
│          │  │              │  │         │  │          │
│ leads    │  │loan_applic.  │  │risk_ass.│  │users     │
│ interact │  │operations_m. │  │defaults │  │convers.  │
│          │  │disbursements │  │portfolio│  │pipe_runs │
└──────────┘  └──────────────┘  └─────────┘  └──────────┘
                                    ▲
                              ┌─────┴──────┐
                              │   Redis     │
                              │ (schema     │
                              │  cache,     │
                              │  query      │
                              │  cache,     │
                              │  rate limit)│
                              └────────────┘
```

---

## Layer Breakdown

### Layer 1: API Layer (FastAPI)

Handles all external communication.

| Component | Role |
|-----------|------|
| `POST /api/query` | Receives NL prompt, triggers pipeline, returns structured response |
| `POST /api/auth/login` | Issues JWT tokens using bcrypt-verified credentials |
| `GET /api/health` | Checks all 4 DBs and Redis; returns live status |
| `GET /api/history` | Returns past conversation turns for a session |
| `WS /ws/{session_id}` | Streams pipeline progress events to browser |
| `GET /api/usage/tokens` | Reports total LLM token consumption (admin/auditor only) |
| `RateLimitMiddleware` | Per-user Redis sliding window: 30 requests/minute |
| `CORSMiddleware` | Allows frontend origins configured in `.env` |

---

### Layer 2: Orchestration Layer (CrewAI Flow)

`LoanFlow` is a **CrewAI Flow[LoanState]** with 15 sequential `@listen`-decorated steps. Each step calls one agent and records timing.

**Key orchestration features:**

- **Sequential execution:** Each agent runs after the previous one completes, passing shared `LoanState`
- **WebSocket progress:** Each step emits `running` → `completed/failed` events (15 total steps)
- **Auto-retry:** If results are empty, the pipeline re-runs with `attempt_number + 1` (max 1 retry)
- **Always-audit:** A `try/finally` block ensures `audit_db` always gets the run record, even on failures
- **Mismatch guard:** After Agent 07 (executor), a built-in check validates that the result shape matches the query intent

---

### Layer 3: Agent Layer (15 Agents)

Agents are grouped by function:

**Parsing agents** (understand the question):
- A01 NLU — parse intent, entities, time range
- A02 Context — resolve pronouns and carry forward filters from prior turns

**Planning agents** (figure out what to query):
- A03 Schema — passthrough (numbering preserved for compatibility)
- A04 Planner — combined schema resolution + query execution plan (one LLM call)

**Execution agents** (get the data):
- A05 SQL Generator — write parameterized SQL for each sub-query
- A06 Validator — security scan, RBAC check, row-level filter injection
- A07 Executor — run SQL via asyncpg, Redis cache, parallel execution per group

**Presentation agents** (make it readable):
- A08 Data Quality — detect nulls, outliers, impute, grade quality
- A09 Normalizer — merge results, infer column types, build DataMetadata
- A10 Insight Generator — LLM writes 4 insight cards about the data
- A11 Widget Selector — scored engine picks best visualization type
- A12 Data Mapper — transform data into frontend-ready chart props
- A13 Render Prep — validate props, fall back to table if needed

**Response agents** (communicate the answer):
- A14 Response Composer — LLM writes the narrative answer text
- A15 Audit — persist run record, agent timings, and conversation to audit_db

---

### Layer 4: Data Layer

**PostgreSQL databases (read-only for app user except audit_db):**

| Database | Port | Domain |
|----------|------|--------|
| leads_db | 5433 | Leads and interactions |
| operations_db | 5434 | Loan applications, disbursements, monthly metrics |
| risk_db | 5435 | Credit risk, defaults, portfolio snapshots |
| audit_db | 5436 | Users, conversations, pipeline audit trail (write access) |

**Redis 7 (port 6379):**
- Schema cache: column metadata per table, TTL 1 hour
- Query cache: SQL result sets keyed by `(db, sql, params)`, TTL configurable
- Rate limiting: per-user request counters with 60-second windows

---

## The Shared State Object: `LoanState`

Every agent reads from and writes to a single Pydantic model called `LoanState`. This is what makes the pipeline possible — no explicit message-passing between agents, just a shared object that accumulates results as it travels through all 15 steps.

**Three sections of LoanState:**

```
Metadata (set at pipeline start):
  run_id, session_id, user_id, user_role, branch_id, prompt, started_at

Agent Outputs (filled in as each agent runs):
  nlu → enriched_context → schema_info, query_plan → generated_sql
  → validated_sql → raw_results → quality_report, cleaned_data
  → normalized_data, data_metadata → insights → widget_spec
  → widget_payload → render_ready → response_text, follow_up

Timing & Metrics:
  agent_timings, total_tokens, errors
```

---

## Pipeline Result Classification

After all agents complete, the pipeline result is classified into one of five states:

| Status | Meaning | User Sees |
|--------|---------|-----------|
| `success` | All agents ran, render_ready=True, no blocking errors | Chart + insights + narrative |
| `partial` | Data is there but some non-critical warnings | Chart + warning banner |
| `empty_result` | Query returned zero rows | "No data found" message; triggers auto-retry |
| `failed` | An agent threw an unhandled exception | "An error occurred" message |
| `security_block` | RBAC violation or SQL injection detected | "Query blocked" message |

---

## RBAC and Security Boundaries

Five user roles with different data access levels:

| Role | leads_db | operations_db | risk_db | audit_db | Row Filter |
|------|----------|---------------|---------|----------|------------|
| `telecaller` | leads only | blocked | blocked | blocked | `assigned_to = user_id` |
| `loan_officer` | blocked | own branch only | blocked | blocked | `branch_id = branch_id` |
| `manager` | blocked | own branch | own branch | blocked | `branch_id = branch_id` |
| `auditor` | all tables | all tables | all tables | all tables | none |
| `admin` | all tables | all tables | all tables | all tables | none |

Row-level filters are injected automatically by Agent 06 (Validator) as parameterized SQL `WHERE` clauses — users cannot bypass them.

Additional security layers:
- **18 banned SQL patterns** — DROP, DELETE, INSERT, UNION, comment-based bypasses, system catalog access, etc.
- **Parameterized SQL only** — `$1`, `$2` style via asyncpg, never string interpolation
- **EXPLAIN pre-validation** — SQL is tested with `EXPLAIN` before execution
- **Read-only database user** — The query-execution user has no write privileges on leads, operations, or risk databases

---

## WebSocket Progress Streaming

The frontend connects to `/ws/{session_id}` before submitting a query. As each agent completes, the server sends a JSON event:

```json
{
  "type": "progress",
  "agent": "sql_gen",
  "status": "completed",
  "step": 5,
  "total": 15,
  "percentage": 33
}
```

The browser ProgressBar component shows which agent is running (with human-friendly labels like "Generating SQL") and the overall percentage. Failed agents emit `"status": "failed"`.

---

## Technology Stack

| Category | Technology | Version | Role |
|----------|-----------|---------|------|
| Language | Python | 3.11 | Backend (CrewAI requires exactly 3.11) |
| Web Framework | FastAPI | 0.111+ | REST API + WebSocket |
| AI Framework | CrewAI | latest | Agent orchestration flow |
| LLM SDK | Anthropic / OpenAI | latest | Powers LLM agents |
| DB Driver | asyncpg | latest | Async PostgreSQL |
| ORM/Migrations | SQLAlchemy async + Alembic | 2.0+ | Connection pooling + migrations |
| Cache | Redis | 7 | Query cache, schema cache, rate limit |
| Validation | Pydantic v2 | 2.x | All inter-agent data models |
| Logging | structlog | latest | Structured JSON logging |
| Frontend | React + TypeScript | 18 + 5 | Dashboard UI |
| Charts | Recharts | latest | 8 widget types |
| Tables | TanStack Table | v8 | Sortable, paginated data tables |
| State | Zustand | latest | Client-side auth + query state |
| Build | Vite 6 | 6.x | Frontend bundler |
| Infra | Docker Compose | v2 | Local development environment |
| Database | PostgreSQL | 16 | 4 independent databases |
