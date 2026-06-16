# Loan Intelligence Platform

A natural-language-driven analytics dashboard for loan operations, powered by a 15-agent AI pipeline built with CrewAI and Claude/GPT.

## What It Does

Users type questions like *"Show me loan disbursement trends for Q4"* and the system:

1. Parses intent and extracts entities from the prompt (NLU)
2. Enriches context with session/user history and multi-turn memory
3. Resolves which database tables contain the answer
4. Plans and generates parameterized SQL queries
5. Validates queries against RBAC rules and injection patterns
6. Executes queries across multiple PostgreSQL databases (with Redis caching)
7. Checks data quality and normalizes results
8. Generates AI-written insights
9. Selects the best visualization widget
10. Returns a rendered chart/table with streaming progress via WebSocket

---

## Architecture

```
User Prompt
    |
    v
[FastAPI + WebSocket]
    |
    v
[CrewAI Flow - 15 Sequential Agents]
    |
    +-- A01: NLU / Intent Parsing
    +-- A02: Context Enrichment (multi-turn memory)
    +-- A03: Schema Passthrough
    +-- A04: Schema Planner (resolves tables + query plan in one LLM call)
    +-- A05: SQL Generator (with critic pass + dry-run validation)
    +-- A06: Query Validator (RBAC + 18-pattern injection scan)
    +-- A07: DB Executor (asyncpg + Redis cache)
    |       [Mismatch Guard: validates result shape vs intent]
    +-- A08: Data Quality (null detection, imputation, grading)
    +-- A09: Normalizer (merge strategy, type inference, DataMetadata)
    +-- A10: Insight Generator (Claude/GPT writes 4 insight cards)
    +-- A11: Widget Selector (scored rule engine, 8 types)
    +-- A12: Data Mapper (frontend-ready chart props)
    +-- A13: Render Prep (prop validation, table fallback)
    +-- A14: Response Composer (LLM narrative + follow-up)
    +-- A15: Audit Logger (pipeline_runs, conversations, security_events)
    |
    v
[React Dashboard]
  - Chat thread interface
  - 8 visualization widget types
  - AI insight cards
  - WebSocket progress bar
  - Conversation history
```

All inter-agent communication uses Pydantic models. The shared `LoanState` object flows through every agent and accumulates results.

---

## Tech Stack

**Backend**
- Python 3.11 (CrewAI requires 3.11 — incompatible with 3.12+ / 3.14)
- FastAPI + Uvicorn (REST + WebSocket)
- CrewAI (agent orchestration flow)
- asyncpg + SQLAlchemy async (PostgreSQL)
- Anthropic SDK / OpenAI SDK (LLM calls — uses whichever key is set)
- Redis 7 (query cache, schema cache, rate limiting)
- Pydantic v2, pydantic-settings, structlog, Alembic

**Frontend**
- React 18, TypeScript 5, Vite 6
- Recharts (charting), TanStack Table v8
- Zustand (state), Tailwind CSS v4

**Infrastructure**
- PostgreSQL 16 × 4 (leads, operations, risk, audit — each independent)
- Redis 7
- Docker + Docker Compose

---

## Prerequisites

Before starting, make sure you have:

- **Docker Desktop** — running and healthy
- **Python 3.11** exactly — CrewAI is not compatible with 3.12+, 3.13, or 3.14
- **Node.js 20+** — for the frontend
- **An LLM API key** — either Anthropic (`ANTHROPIC_API_KEY`) or OpenAI (`OPENAI_API_KEY`). One is enough; Anthropic is preferred if both are set.

---

## First-Time Setup

Follow these steps in order. Each step assumes the previous one completed successfully.

### Step 1 — Clone the Repository and Configure Environment

```bash
git clone <repo-url>
cd loan-intelligence-platform
cp .env.example .env
```

Open `.env` and fill in at minimum:
- `ANTHROPIC_API_KEY` or `OPENAI_API_KEY` — your LLM key
- `JWT_SECRET` — any long random string (e.g. 32+ random characters)
- Leave all database URLs and Redis URL at their defaults for local development

**Docker-only shortcut:** if you want the full app in Docker, you can run this after
creating `.env` and skip the local Python/Node setup steps below:

```bash
docker compose --profile app up -d --build
```

This builds the API/frontend images, starts PostgreSQL and Redis, runs Alembic
migrations, seeds empty databases, starts FastAPI, and serves the dashboard at
`http://localhost:3000`.

### Step 2 — Start the Infrastructure (PostgreSQL + Redis)

```bash
docker compose -f .\docker-compose.yml up --build -d
```

Wait ~30 seconds for all containers to initialize, then verify:

```bash
docker compose ps
```

All 5 containers should show status `healthy`:
- `leads-db` (port 5433)
- `operations-db` (port 5434)
- `risk-db` (port 5435)
- `audit-db` (port 5436)
- `redis` (port 6379)

> If any container is not healthy, run `docker compose logs <service-name>` to see why.

### Step 3 — Create a Python 3.11 Virtual Environment

> **Important:** You must use Python 3.11 specifically. Check your version with `python --version` or `py -3.11 --version`.

```bash
# Windows — explicitly target Python 3.11
py -3.11 -m venv venv
venv\Scripts\activate

# macOS / Linux
python3.11 -m venv venv
source venv/bin/activate
```

Install all dependencies:

```bash
pip install -e ".[dev]"
```

### Step 4 — Verify Database Connections

```bash
python scripts/test_connections.py
```

Expected output: `5/5 passed` (4 PostgreSQL databases + Redis).

If any connection fails, check that Docker is running and all 5 containers are healthy.

### Step 5 — Run Database Migrations

The project uses Alembic with 4 independent database chains. Run migrations for each database separately:

```bash
# leads_db — creates: leads, lead_interactions
alembic -x db=leads      upgrade 001

# operations_db — creates: loan_applications, operations_metrics, disbursements
alembic -x db=operations upgrade 002

# risk_db — creates: risk_assessments, defaults, portfolio_risk
alembic -x db=risk       upgrade 003

# audit_db — creates: users, conversations, pipeline_runs, agent_steps, security_events
alembic -x db=audit      upgrade 004

# audit_db — adds: pipeline_runs.attempt_number column
alembic -x db=audit      upgrade 005
```

> **Why separate commands?** Each database has its own migration chain with a different starting revision. Using `upgrade head` can fail in multi-root setups — always use the explicit revision ID.

Verify migrations applied correctly:

```bash
alembic -x db=leads      current   # should show: 001
alembic -x db=operations current   # should show: 002
alembic -x db=risk       current   # should show: 003
alembic -x db=audit      current   # should show: 005
```

### Step 6 — Seed Sample Data

Run the seed scripts in this order (operations depends on leads for cross-DB lead ID references):

```bash
python backend/db/seeds/seed_leads.py        # 500 leads, ~1700 interactions
python backend/db/seeds/seed_operations.py   # 300 applications, 200 disbursements, 300 metrics
python backend/db/seeds/seed_risk.py         # 300 risk assessments, 20 defaults, 300 portfolio snapshots
python backend/db/seeds/seed_audit.py        # 5 users with hashed passwords, 50 conversation turns
```

Total seeded: ~2682 rows across 13 tables.

### Step 7 — Run the Pipeline Test

Test all 15 agents against the seeded data before starting the server:

```bash
# Run 4 built-in scenarios (admin, telecaller, manager, loan_officer)
python scripts/test_full_pipeline.py

# Or test a specific natural language query
python scripts/test_pipeline.py --prompt "Show me total disbursements by branch"
python scripts/test_pipeline.py --prompt "What is the NPA trend by product type" --role admin
python scripts/test_pipeline.py --prompt "Show my leads this month" --role telecaller
```

Expected: `ALL SCENARIOS PASSED` at the end. Each agent's input/output is printed step by step.

### Step 8 — Start the API Server

```bash
uvicorn backend.main:app --reload --port 8000
```

Verify it started:
```bash
curl http://localhost:8000/api/health
```

Expected: `{"status": "healthy", "databases": {...}, "redis": true}`

### Step 9 — Start the Frontend

**Option A: Local development (Vite)**

```bash
cd frontend
npm install
npm run dev
```

Opens at `http://localhost:5173`. The Vite dev proxy forwards `/api` and `/ws` to the backend on port 8000.

**Option B: Docker (production build + nginx)**

Builds the full app stack and automatically runs the README setup sequence inside Docker:
migrations first, then sample seed data, then the API and frontend.

```bash
docker compose --profile app up -d --build
```

- Dashboard: `http://localhost:3000`
- API (direct): `http://localhost:8000`
- On the first run, the `app-init` container applies Alembic migrations and seeds empty databases.
- On later runs, migrations are rechecked and seed scripts are skipped when data already exists.
- To intentionally rebuild sample data, set `FORCE_RESEED=true` in `.env` and run the same command again.

### Step 10 — Log In and Start Querying

Open the dashboard in your browser. Log in with any of the seeded test accounts:

| Username | Password | Role | Access Level |
|----------|----------|------|-------------|
| `admin1` | `password123` | admin | All 4 databases, no row filters |
| `auditor1` | `password123` | auditor | All 4 databases, no row filters |
| `manager1` | `password123` | manager | Operations + Risk (branch-filtered) |
| `loan_officer1` | `password123` | loan_officer | Operations only (branch-filtered) |
| `telecaller1` | `password123` | telecaller | Leads only (row-filtered to own leads) |

Try these queries to verify everything works:
- `"How many leads do we have in total?"` (should return a KPI card)
- `"Show disbursements by branch"` (should return a bar chart)
- `"NPA trend by month for 2025"` (should return a line chart)

---

## Project Structure

```
.
├── docker-compose.yml          # PostgreSQL ×4 + Redis (+ api/frontend with --profile app)
├── Dockerfile.api              # FastAPI image
├── pyproject.toml              # Python dependencies
├── .env.example                # Configuration template
├── alembic/                    # DB migrations (001–005)
│   ├── env.py                  # Multi-DB migration runner (-x db=<name>)
│   └── versions/               # 5 migration files
├── backend/
│   ├── main.py                 # FastAPI entry point (lifespan, routers, middleware)
│   ├── config.py               # Settings via pydantic-settings
│   ├── agents/                 # 15 agents (a01_nlu.py ... a15_response.py)
│   ├── flow/
│   │   ├── loan_flow.py        # CrewAI Flow orchestrator (15 @listen steps)
│   │   ├── error_handler.py    # Pipeline result classification
│   │   └── mismatch_guard.py   # Post-executor intent shape check
│   ├── models/                 # Pydantic models (LoanState, NLUOutput, etc.)
│   ├── services/               # LLM client, Redis cache, RBAC, schema registry, formatters
│   ├── api/
│   │   ├── routes/             # health, auth, query, history, usage endpoints
│   │   ├── middleware/         # auth (JWT), rate_limit (Redis), cors
│   │   └── websocket/          # WebSocket progress handler
│   ├── prompts/                # System prompt .txt files for LLM agents
│   ├── db/
│   │   ├── engines.py          # Async SQLAlchemy engine factory (4 DBs)
│   │   ├── session.py          # Async session context manager
│   │   └── seeds/              # Seed scripts (seed_leads, seed_operations, seed_risk, seed_audit)
│   └── eval/                   # Accuracy evaluation framework
│       ├── benchmark.py        # 200 annotated test cases
│       ├── scorer.py           # PAS scoring (NLU/Schema/SQL/Widget/Data)
│       └── runner.py           # Async eval runner with markdown reports
├── frontend/
│   ├── Dockerfile              # Multi-stage build + nginx
│   ├── nginx.conf              # SPA + /api and /ws reverse proxy
│   └── src/
│       ├── components/
│       │   ├── widgets/        # 8 chart/table widget types
│       │   ├── chat/           # ChatThread (message history display)
│       │   ├── query/          # QueryInput, ResponseText
│       │   ├── insights/       # InsightCard, InsightPanel
│       │   ├── layout/         # MainLayout, Header, Sidebar
│       │   └── common/         # LoadingSpinner, ProgressBar, EmptyState, ErrorDisplay
│       ├── pages/              # DashboardPage, LoginPage, HistoryPage
│       ├── store/              # Zustand stores (authStore, queryStore)
│       ├── api/                # React Query hooks + WebSocket client
│       └── utils/              # Formatters, color palette
├── tests/
│   ├── test_pipeline_edge_cases.py   # 368 unit/integration tests (services + agents 06-11)
│   ├── test_sql_gen_day4.py          # 30 SQL generation tests
│   ├── test_multiturn.py             # 35 multi-turn context tests
│   └── test_llm_timeout_config.py    # LLM timeout regression tests
├── scripts/
│   ├── test_connections.py     # Verify all DB + Redis connections
│   ├── test_full_pipeline.py   # End-to-end 15-agent pipeline test
│   ├── test_pipeline.py        # Per-agent input/output trace
│   ├── test_api.py             # API smoke tests (requires running server)
│   ├── run_eval_chunk.py       # Resumable benchmark runner
│   ├── run_prompt_benchmark.py # 100-prompt HTTP benchmark runner
│   └── validate_benchmark_accuracy.py  # Compare benchmark JSON vs Postgres
├── docs/
    ├── MASTER_DOCUMENT.md           # Full architecture specification
    ├── DATABASE_SCHEMAS.md          # Database schema reference
    ├── PIPELINE_IO_CURRENT.md      # Canonical pipeline I/O (current agents 01–15)
    ├── PIPELINE_AGENTS_01_15_IO.md # Regenerated JSON/table capture (integration test)
    ├── PROMPT_BENCHMARK_100.md     # 100 numbered prompts for HTTP benchmark script
    ├── IMPROVEMENT_PLAN_WEEK_1.md  # Accuracy improvement roadmap
    ├── PROJECT_WALKTHROUGH_TWO_SCENARIOS.md  # Plain-language codebase tour
    └── eval/
        ├── ACCURACY_JOURNEY.md     # Week 1 accuracy narrative
        └── baseline_report.md       # Day 1 baseline report
└── reference documents/           # Optional companion guides (see README section below)
    └── (*.md)
```

---

## Reference documents

Optional companion guides in [`reference documents/`](reference%20documents/) (readable alongside `docs/`):

| File | Contents |
|------|----------|
| [`01_database_schema_and_alembic.md`](reference%20documents/01_database_schema_and_alembic.md) | Tables, Alembic multi-DB migrations |
| [`02_pipeline_architecture_abstract.md`](reference%20documents/02_pipeline_architecture_abstract.md) | Architecture layers, LoanState, RBAC overview |
| [`03_pipeline_agents_detailed.md`](reference%20documents/03_pipeline_agents_detailed.md) | Per-agent behavior and I/O |
| [`04_benchmark_200_prompts.md`](reference%20documents/04_benchmark_200_prompts.md) | 200-prompt eval suite narrative / listing |
| [`05_accuracy_journey_simplified.md`](reference%20documents/05_accuracy_journey_simplified.md) | Accuracy improvement story (PAS) |

---

## Environment Variables

Copy `.env.example` to `.env` and fill in:

| Variable | Description | Default |
|---|---|---|
| `ANTHROPIC_API_KEY` | Anthropic API key (leave empty to use OpenAI) | — |
| `OPENAI_API_KEY` | OpenAI API key (used if Anthropic key is empty) | — |
| `LLM_MODEL` | Model ID override; auto-selected based on which key is set | `gpt-5.4-nano` (OpenAI) or `claude-sonnet-4-20250514` (Anthropic) |
| `JWT_SECRET` | Long random string for signing JWT tokens | — |
| `JWT_EXPIRY_MINUTES` | Token lifetime | `60` |
| `LEADS_DB_URL` | asyncpg URL for leads database | `postgresql+asyncpg://...@localhost:5433/leads_db` |
| `OPERATIONS_DB_URL` | asyncpg URL for operations database | `postgresql+asyncpg://...@localhost:5434/operations_db` |
| `RISK_DB_URL` | asyncpg URL for risk database | `postgresql+asyncpg://...@localhost:5435/risk_db` |
| `AUDIT_DB_URL` | asyncpg URL for audit database | `postgresql+asyncpg://...@localhost:5436/audit_db` |
| `REDIS_URL` | Redis connection URL | `redis://localhost:6379/0` |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | Max requests per user per minute | `30` |
| `PIPELINE_TIMEOUT_SECONDS` | Max time for one pipeline run | `120` |
| `LLM_REQUEST_TIMEOUT_SECONDS` | Max time for a single LLM call | `30` |
| `ENABLE_AUTO_RETRY` | Re-run pipeline if result is empty | `true` |
| `API_CORS_ORIGINS` | Comma-separated allowed origins | `http://localhost:3000,http://localhost:5173` |

---

## API Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/auth/login` | None | Exchange username/password for JWT |
| `GET` | `/api/health` | None | Health check (DBs + Redis) |
| `POST` | `/api/query` | JWT | Submit a natural language query |
| `GET` | `/api/history` | JWT | Retrieve conversation history |
| `GET` | `/api/history/sessions` | JWT | List past session IDs |
| `GET` | `/api/usage/tokens` | JWT (admin/auditor) | Total LLM token usage |
| `WS` | `/ws/{session_id}` | None | Stream pipeline progress |

### Example Login + Query

```bash
# 1. Get a token
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username": "admin1", "password": "password123"}' | jq -r .access_token)

# 2. Submit a query
curl -X POST http://localhost:8000/api/query \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"prompt": "Show me loan disbursement trends for Q4", "session_id": "my-session-1"}'
```

---

## Widget Types

The system automatically selects the best visualization:

| Widget | Use Case | Auto-Selected When |
|--------|---------|-------------------|
| `kpi_card` | Single key metric (up to 4) | 1-row result or kpi/summary intent |
| `line_chart` | Time series trends | trend intent + time column present |
| `bar_chart` | Categorical comparisons, rankings | comparison/ranking intent |
| `stacked_bar` | Multi-metric by category | 2+ metrics compared across same dimension |
| `pie_chart` | Distribution / share (2–8 slices) | distribution intent, 2–8 unique values |
| `data_table` | Raw row-level data, high cardinality | detail intent or many columns |
| `scatter` | Correlation between 2 numeric metrics | 2 numeric dimensions, no time column |
| `heatmap` | Frequency grid (2 dimensions) | 2 dimensions, comparison intent |

---

## Security

- **RBAC:** Agent 06 enforces role-based table access before any query executes; row-level filters injected as parameterized WHERE clauses
- **Parameterized SQL only:** `$1`, `$2` style via asyncpg — no string interpolation ever
- **18-pattern injection scan:** Blocks DROP, DELETE, INSERT, UNION, comment-based bypasses, system catalog access
- **EXPLAIN pre-validation:** SQL is tested with `EXPLAIN` before execution
- **Read-only DB user:** Query execution uses a read-only credential; only audit_db allows writes
- **JWT authentication:** All query endpoints require a valid token
- **Redis rate limiting:** Per-user sliding window (30 req/min default)
- **Audit trail:** Every pipeline run, agent step, and security event is persisted to audit_db

---

## Running Tests

```bash
# All tests (no running server required)
pytest

# Specific test files
pytest tests/test_pipeline_edge_cases.py -v    # 368 edge case tests
pytest tests/test_sql_gen_day4.py -v           # 30 SQL generation tests
pytest tests/test_multiturn.py -v              # 35 multi-turn context tests

# End-to-end (requires Docker services running)
python scripts/test_full_pipeline.py
python scripts/test_api.py                     # requires uvicorn running on port 8000
```

---

## Database Ports

| Database | Port | Purpose |
|---|---|---|
| leads_db | 5433 | Lead and applicant data |
| operations_db | 5434 | Loan lifecycle and disbursements |
| risk_db | 5435 | Credit risk and scoring |
| audit_db | 5436 | Pipeline audit trail (write access) |
| Redis | 6379 | Cache and session store |

---

## License

MIT
