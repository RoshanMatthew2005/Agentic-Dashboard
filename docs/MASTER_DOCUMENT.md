# Loan Intelligence Platform - Master Build Document

> **Version:** 1.0.0
> **Architecture:** CrewAI (Python) Multi-Agent Pipeline with React Dashboard
> **Purpose:** This document is the single source of truth for building the Loan Intelligence Platform from scratch. It is designed to be consumed by an AI coding agent for end-to-end implementation.

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Tech Stack & Dependencies](#2-tech-stack--dependencies)
3. [Project Structure](#3-project-structure)
4. [Environment & Configuration](#4-environment--configuration)
5. [Infrastructure Setup](#5-infrastructure-setup)
6. [Database Schema Design](#6-database-schema-design)
7. [Agent Pipeline Architecture](#7-agent-pipeline-architecture)
8. [Agent Specifications (All 16 Agents)](#8-agent-specifications-all-16-agents)
9. [CrewAI Flow Implementation](#9-crewai-flow-implementation)
10. [API Layer (FastAPI)](#10-api-layer-fastapi)
11. [Frontend Dashboard (React)](#11-frontend-dashboard-react)
12. [Widget System](#12-widget-system)
13. [Security Implementation](#13-security-implementation)
14. [Error Handling & Edge Cases](#14-error-handling--edge-cases)
15. [Caching Strategy](#15-caching-strategy)
16. [Observability & Logging](#16-observability--logging)
17. [Testing Strategy](#17-testing-strategy)
18. [Deployment](#18-deployment)
19. [Build Order & Implementation Sequence](#19-build-order--implementation-sequence)

---

## 1. Project Overview

The Loan Intelligence Platform is a natural-language-driven analytics dashboard for loan operations. Users type questions like *"Show me loan disbursement trends for Q4"* and the system:

1. Parses intent and entities from the prompt
2. Plans and generates SQL queries across multiple databases
3. Executes, validates, and normalizes the data
4. Selects the best visualization widget
5. Returns a rendered chart/table with AI-generated insights

The pipeline consists of **16 sequential agents** orchestrated via CrewAI Flows. Each agent has a single responsibility, receives structured input from the previous agent, and produces structured output for the next.

### Core Principles

- **Strict separation of concerns**: Each agent does exactly one thing
- **Structured data at every boundary**: All inter-agent communication uses Pydantic models
- **Defense in depth**: SQL validation, RBAC, parameterized queries, input sanitization
- **Fail fast, fail loud**: Agents raise typed exceptions; the pipeline catches and surfaces them
- **Idempotency**: Any agent can be re-run with the same input and produce the same output

---

## 2. Tech Stack & Dependencies

### Backend (Python 3.11+)

| Category | Package | Version | Purpose |
|----------|---------|---------|---------|
| Orchestration | `crewai` | >=0.80.0 | Agent orchestration & flows |
| API Server | `fastapi` | >=0.115.0 | REST + WebSocket API |
| ASGI Server | `uvicorn[standard]` | >=0.32.0 | Production ASGI server |
| Database | `asyncpg` | >=0.30.0 | Async PostgreSQL driver |
| Database ORM | `sqlalchemy[asyncio]` | >=2.0.0 | Async ORM & connection pooling |
| Cache | `redis[hiredis]` | >=5.0.0 | Redis client with C parser |
| Validation | `pydantic` | >=2.0.0 | Data models & validation |
| LLM Client | `anthropic` | >=0.40.0 | Claude API client |
| HTTP Client | `httpx` | >=0.27.0 | Async HTTP |
| Env Config | `pydantic-settings` | >=2.0.0 | Environment variable management |
| Logging | `structlog` | >=24.0.0 | Structured logging |
| Testing | `pytest`, `pytest-asyncio` | latest | Test framework |
| Migrations | `alembic` | >=1.13.0 | Database migrations |

### Frontend (Node 20+)

| Category | Package | Purpose |
|----------|---------|---------|
| Framework | `react` 18+ | UI framework |
| Build | `vite` | Build tool |
| Language | `typescript` 5+ | Type safety |
| Charts | `recharts` | Charting library |
| Tables | `@tanstack/react-table` | Data tables |
| State | `zustand` | Lightweight state management |
| API | `@tanstack/react-query` | Server state & caching |
| WebSocket | native `WebSocket` | Real-time updates |
| Styling | `tailwindcss` 3+ | Utility-first CSS |
| Icons | `lucide-react` | Icon set |

### Infrastructure

| Component | Technology | Purpose |
|-----------|-----------|---------|
| Databases | PostgreSQL 16 (x4 instances) | leads, operations, risk, audit |
| Cache | Redis 7 | Query cache, schema cache, session |
| Containerization | Docker + Docker Compose | Local dev & deployment |
| Reverse Proxy | Nginx (optional) | Production routing |

---

## 3. Project Structure

```
loan-intelligence-platform/
|
|-- docker-compose.yml              # All infrastructure services
|-- .env.example                    # Template for environment variables
|-- .env                            # Actual env vars (gitignored)
|-- pyproject.toml                  # Python project config (poetry/uv)
|-- alembic.ini                     # Alembic migration config
|-- alembic/                        # Migration scripts
|   |-- env.py
|   |-- versions/
|       |-- 001_create_leads_schema.py
|       |-- 002_create_operations_schema.py
|       |-- 003_create_risk_schema.py
|       |-- 004_create_audit_schema.py
|
|-- backend/
|   |-- __init__.py
|   |-- main.py                     # FastAPI application entry point
|   |-- config.py                   # Settings (pydantic-settings)
|   |-- dependencies.py             # FastAPI dependency injection
|   |
|   |-- db/
|   |   |-- __init__.py
|   |   |-- engines.py              # Async engine factory & pool config
|   |   |-- session.py              # Session management
|   |   |-- seeds/                  # Seed data scripts
|   |       |-- seed_leads.py
|   |       |-- seed_operations.py
|   |       |-- seed_risk.py
|   |
|   |-- models/
|   |   |-- __init__.py
|   |   |-- state.py                # LoanState (Pydantic) - full pipeline state
|   |   |-- nlu.py                  # NLU output models
|   |   |-- query_plan.py           # QueryExecutionPlan models
|   |   |-- sql.py                  # SQL generation models
|   |   |-- data_quality.py         # DataQualityReport models
|   |   |-- widget.py               # WidgetSpec, WidgetPayload models
|   |   |-- insight.py              # InsightCard models
|   |   |-- response.py             # Final response models
|   |   |-- auth.py                 # User, Role, Permission models
|   |
|   |-- agents/
|   |   |-- __init__.py
|   |   |-- base.py                 # BaseAgent class with timing, error handling
|   |   |-- a01_nlu.py              # Step 1: NLU / Intent Parsing
|   |   |-- a02_context.py          # Step 2: Context Enrichment
|   |   |-- a03_schema.py           # Step 3: Schema Registry
|   |   |-- a04_planner.py          # Step 4: Query Planner
|   |   |-- a05_sql_gen.py          # Step 5: SQL Generation
|   |   |-- a06_validator.py        # Step 6: Query Validator
|   |   |-- a07_executor.py         # Step 7: DB Router / Executor
|   |   |-- a08_quality.py          # Step 8: Data Quality
|   |   |-- a09_normalizer.py       # Step 9: Normalization
|   |   |-- a10_insight.py          # Step 10: Insight Generation
|   |   |-- a11_widget_select.py    # Step 11: Widget Selection
|   |   |-- a12_data_mapper.py      # Step 12: Data Mapping
|   |   |-- a13_render_prep.py      # Step 13: Rendering Prep
|   |   |-- a14_audit.py            # Step 14: Audit Logging
|   |   |-- a15_response.py         # Step 15: Response Composer
|   |   |-- a16_feedback.py         # Step 16: Feedback Loop (optional)
|   |
|   |-- flow/
|   |   |-- __init__.py
|   |   |-- loan_flow.py            # Main CrewAI Flow class
|   |   |-- error_handler.py        # Pipeline-level error recovery
|   |
|   |-- services/
|   |   |-- __init__.py
|   |   |-- llm.py                  # LLM client wrapper (Anthropic)
|   |   |-- cache.py                # Redis cache service
|   |   |-- schema_registry.py      # DB schema introspection & caching
|   |   |-- rbac.py                 # Role-based access control
|   |   |-- sql_sanitizer.py        # SQL pattern scanner
|   |
|   |-- api/
|   |   |-- __init__.py
|   |   |-- routes/
|   |   |   |-- __init__.py
|   |   |   |-- query.py            # POST /api/query - main endpoint
|   |   |   |-- health.py           # GET /api/health
|   |   |   |-- auth.py             # POST /api/auth/login
|   |   |   |-- history.py          # GET /api/history
|   |   |-- middleware/
|   |   |   |-- __init__.py
|   |   |   |-- auth.py             # JWT auth middleware
|   |   |   |-- rate_limit.py       # Rate limiting
|   |   |   |-- cors.py             # CORS config
|   |   |-- websocket/
|   |       |-- __init__.py
|   |       |-- handler.py          # WebSocket for streaming pipeline progress
|   |
|   |-- prompts/
|   |   |-- nlu_system.txt          # System prompt for NLU agent
|   |   |-- context_system.txt      # System prompt for context agent
|   |   |-- schema_planner_system.txt  # Combined schema resolution + query plan (Agent 04)
|   |   |-- sql_gen_system.txt      # System prompt for SQL generation
|   |   |-- sql_critic_system.txt    # Semantic SQL review (Agent 05 self-correction)
|   |   |-- insight_system.txt      # System prompt for insight generation
|   |   |-- response_system.txt     # System prompt for response composer
|
|-- frontend/
|   |-- package.json
|   |-- tsconfig.json
|   |-- vite.config.ts
|   |-- tailwind.config.ts
|   |-- index.html
|   |-- src/
|   |   |-- main.tsx
|   |   |-- App.tsx
|   |   |-- api/
|   |   |   |-- client.ts           # Axios/fetch wrapper
|   |   |   |-- queries.ts          # React Query hooks
|   |   |   |-- websocket.ts        # WebSocket connection manager
|   |   |-- components/
|   |   |   |-- layout/
|   |   |   |   |-- Sidebar.tsx
|   |   |   |   |-- Header.tsx
|   |   |   |   |-- MainLayout.tsx
|   |   |   |-- query/
|   |   |   |   |-- QueryInput.tsx  # Natural language input bar
|   |   |   |   |-- QueryHistory.tsx
|   |   |   |-- widgets/
|   |   |   |   |-- WidgetRenderer.tsx    # Dynamic widget dispatcher
|   |   |   |   |-- LineChartWidget.tsx
|   |   |   |   |-- BarChartWidget.tsx
|   |   |   |   |-- PieChartWidget.tsx
|   |   |   |   |-- KPICardWidget.tsx
|   |   |   |   |-- DataTableWidget.tsx
|   |   |   |   |-- StackedBarWidget.tsx
|   |   |   |   |-- ScatterWidget.tsx
|   |   |   |   |-- HeatmapWidget.tsx
|   |   |   |-- insights/
|   |   |   |   |-- InsightPanel.tsx
|   |   |   |   |-- InsightCard.tsx
|   |   |   |-- common/
|   |   |       |-- LoadingSpinner.tsx
|   |   |       |-- ErrorDisplay.tsx
|   |   |       |-- EmptyState.tsx
|   |   |-- store/
|   |   |   |-- queryStore.ts       # Zustand store for query state
|   |   |   |-- authStore.ts        # Auth state
|   |   |-- types/
|   |   |   |-- api.ts              # API response types
|   |   |   |-- widget.ts           # Widget types (mirrors backend)
|   |   |-- utils/
|   |       |-- formatters.ts       # Number/date formatting
|   |       |-- colors.ts           # Chart color palettes
|
|-- tests/
|   |-- __init__.py
|   |-- conftest.py                 # Shared fixtures (DB, Redis, LLM mocks)
|   |-- unit/
|   |   |-- test_nlu_agent.py
|   |   |-- test_validator_agent.py
|   |   |-- test_sql_sanitizer.py
|   |   |-- test_rbac.py
|   |   |-- test_widget_selection.py
|   |   |-- test_data_quality.py
|   |-- integration/
|   |   |-- test_full_pipeline.py
|   |   |-- test_db_executor.py
|   |-- e2e/
|       |-- test_api_query.py
```

---

## 4. Environment & Configuration

### `.env.example`

```env
# LLM
ANTHROPIC_API_KEY=sk-ant-...
LLM_MODEL=claude-sonnet-4-20250514
LLM_MAX_TOKENS=4096
LLM_TEMPERATURE=0.0

# Databases
LEADS_DB_URL=postgresql+asyncpg://loan_user:loan_pass@localhost:5433/leads_db
OPERATIONS_DB_URL=postgresql+asyncpg://loan_user:loan_pass@localhost:5434/operations_db
RISK_DB_URL=postgresql+asyncpg://loan_user:loan_pass@localhost:5435/risk_db
AUDIT_DB_URL=postgresql+asyncpg://loan_user:loan_pass@localhost:5436/audit_db

# Redis
REDIS_URL=redis://localhost:6379/0

# API
API_HOST=0.0.0.0
API_PORT=8000
API_CORS_ORIGINS=["http://localhost:5173"]

# Auth
JWT_SECRET=change-this-to-a-random-256-bit-key
JWT_ALGORITHM=HS256
JWT_EXPIRY_MINUTES=60

# Pipeline
MAX_QUERY_ROWS=10000
SESSION_TOKEN_BUDGET=50000
PIPELINE_TIMEOUT_SECONDS=120
CACHE_TTL_SECONDS=300
SCHEMA_CACHE_TTL_SECONDS=3600

# Rate Limiting
RATE_LIMIT_REQUESTS_PER_MINUTE=30
```

### `backend/config.py`

```python
from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
    # LLM
    anthropic_api_key: str
    llm_model: str = "claude-sonnet-4-20250514"
    llm_max_tokens: int = 4096
    llm_temperature: float = 0.0

    # Databases
    leads_db_url: str
    operations_db_url: str
    risk_db_url: str
    audit_db_url: str

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # API
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_cors_origins: List[str] = ["http://localhost:5173"]

    # Auth
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expiry_minutes: int = 60

    # Pipeline
    max_query_rows: int = 10000
    session_token_budget: int = 50000
    pipeline_timeout_seconds: int = 120
    cache_ttl_seconds: int = 300
    schema_cache_ttl_seconds: int = 3600

    # Rate Limiting
    rate_limit_requests_per_minute: int = 30

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

settings = Settings()
```

---

## 5. Infrastructure Setup

### `docker-compose.yml`

```yaml
version: "3.9"

services:
  # --- Databases ---
  leads-db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: leads_db
      POSTGRES_USER: loan_user
      POSTGRES_PASSWORD: loan_pass
    ports:
      - "5433:5432"
    volumes:
      - leads_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U loan_user -d leads_db"]
      interval: 5s
      timeout: 3s
      retries: 5

  operations-db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: operations_db
      POSTGRES_USER: loan_user
      POSTGRES_PASSWORD: loan_pass
    ports:
      - "5434:5432"
    volumes:
      - ops_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U loan_user -d operations_db"]
      interval: 5s
      timeout: 3s
      retries: 5

  risk-db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: risk_db
      POSTGRES_USER: loan_user
      POSTGRES_PASSWORD: loan_pass
    ports:
      - "5435:5432"
    volumes:
      - risk_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U loan_user -d risk_db"]
      interval: 5s
      timeout: 3s
      retries: 5

  audit-db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: audit_db
      POSTGRES_USER: loan_user
      POSTGRES_PASSWORD: loan_pass
    ports:
      - "5436:5432"
    volumes:
      - audit_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U loan_user -d audit_db"]
      interval: 5s
      timeout: 3s
      retries: 5

  # --- Redis ---
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 5

volumes:
  leads_data:
  ops_data:
  risk_data:
  audit_data:
  redis_data:
```

### Database Connection Pool Configuration

```python
# backend/db/engines.py
from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine
from backend.config import settings

def create_db_engine(url: str) -> AsyncEngine:
    return create_async_engine(
        url,
        pool_size=10,
        max_overflow=20,
        pool_timeout=30,
        pool_recycle=1800,       # Recycle connections every 30 min
        pool_pre_ping=True,      # Verify connection before use
        echo=False,
    )

# One engine per database
engines: dict[str, AsyncEngine] = {}

async def init_engines():
    engines["leads"] = create_db_engine(settings.leads_db_url)
    engines["operations"] = create_db_engine(settings.operations_db_url)
    engines["risk"] = create_db_engine(settings.risk_db_url)
    engines["audit"] = create_db_engine(settings.audit_db_url)

async def dispose_engines():
    for engine in engines.values():
        await engine.dispose()
```

---

## 6. Database Schema Design

### 6.1 Leads Database (`leads_db` - port 5433)

```sql
-- Tracks all incoming loan leads and their lifecycle
CREATE TABLE leads (
    id              SERIAL PRIMARY KEY,
    lead_id         VARCHAR(20) UNIQUE NOT NULL,       -- e.g., "LD-2025-00001"
    applicant_name  VARCHAR(200) NOT NULL,
    phone           VARCHAR(15),
    email           VARCHAR(100),
    source          VARCHAR(50) NOT NULL,               -- website, referral, branch, partner
    product_type    VARCHAR(50) NOT NULL,               -- personal, home, business, auto, education
    requested_amount DECIMAL(15,2) NOT NULL,
    status          VARCHAR(30) NOT NULL DEFAULT 'new', -- new, contacted, qualified, converted, rejected, dormant
    assigned_to     INTEGER,                            -- telecaller user_id
    branch_id       INTEGER,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    converted_at    TIMESTAMPTZ,
    notes           TEXT
);

CREATE INDEX idx_leads_status ON leads(status);
CREATE INDEX idx_leads_assigned ON leads(assigned_to);
CREATE INDEX idx_leads_branch ON leads(branch_id);
CREATE INDEX idx_leads_created ON leads(created_at);
CREATE INDEX idx_leads_product ON leads(product_type);
CREATE INDEX idx_leads_source ON leads(source);

-- Lead interaction history
CREATE TABLE lead_interactions (
    id          SERIAL PRIMARY KEY,
    lead_id     VARCHAR(20) REFERENCES leads(lead_id),
    agent_id    INTEGER NOT NULL,
    type        VARCHAR(30) NOT NULL,   -- call, email, sms, meeting
    outcome     VARCHAR(30) NOT NULL,   -- interested, callback, not_interested, no_answer
    duration_seconds INTEGER,
    notes       TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_interactions_lead ON lead_interactions(lead_id);
CREATE INDEX idx_interactions_agent ON lead_interactions(agent_id);
CREATE INDEX idx_interactions_date ON lead_interactions(created_at);
```

### 6.2 Operations Database (`operations_db` - port 5434)

```sql
-- Tracks loan applications from submission through disbursement
CREATE TABLE loan_applications (
    id                  SERIAL PRIMARY KEY,
    application_id      VARCHAR(20) UNIQUE NOT NULL,    -- e.g., "LA-2025-00001"
    lead_id             VARCHAR(20),                    -- Reference to leads_db (logical, not FK)
    applicant_name      VARCHAR(200) NOT NULL,
    product_type        VARCHAR(50) NOT NULL,
    requested_amount    DECIMAL(15,2) NOT NULL,
    approved_amount     DECIMAL(15,2),
    interest_rate       DECIMAL(5,2),
    tenure_months       INTEGER,
    status              VARCHAR(30) NOT NULL DEFAULT 'submitted',
    -- submitted, under_review, approved, rejected, disbursed, closed, defaulted
    submitted_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    reviewed_at         TIMESTAMPTZ,
    approved_at         TIMESTAMPTZ,
    disbursed_at        TIMESTAMPTZ,
    branch_id           INTEGER NOT NULL,
    officer_id          INTEGER NOT NULL,               -- Loan officer who processed
    processing_days     INTEGER,                        -- Days from submit to decision
    rejection_reason    VARCHAR(200)
);

CREATE INDEX idx_applications_status ON loan_applications(status);
CREATE INDEX idx_applications_product ON loan_applications(product_type);
CREATE INDEX idx_applications_branch ON loan_applications(branch_id);
CREATE INDEX idx_applications_officer ON loan_applications(officer_id);
CREATE INDEX idx_applications_submitted ON loan_applications(submitted_at);
CREATE INDEX idx_applications_disbursed ON loan_applications(disbursed_at);

-- Monthly aggregated operations metrics
CREATE TABLE operations_metrics (
    id              SERIAL PRIMARY KEY,
    month           DATE NOT NULL,                      -- First day of month
    branch_id       INTEGER NOT NULL,
    product_type    VARCHAR(50) NOT NULL,
    applications    INTEGER NOT NULL DEFAULT 0,
    approvals       INTEGER NOT NULL DEFAULT 0,
    rejections      INTEGER NOT NULL DEFAULT 0,
    disbursements   INTEGER NOT NULL DEFAULT 0,
    total_disbursed DECIMAL(18,2) NOT NULL DEFAULT 0,
    avg_processing_days DECIMAL(5,1),
    UNIQUE(month, branch_id, product_type)
);

CREATE INDEX idx_ops_metrics_month ON operations_metrics(month);
CREATE INDEX idx_ops_metrics_branch ON operations_metrics(branch_id);

-- Disbursement records
CREATE TABLE disbursements (
    id              SERIAL PRIMARY KEY,
    application_id  VARCHAR(20) NOT NULL,
    amount          DECIMAL(15,2) NOT NULL,
    disbursed_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    method          VARCHAR(30) NOT NULL,               -- bank_transfer, cheque, upi
    branch_id       INTEGER NOT NULL,
    officer_id      INTEGER NOT NULL
);

CREATE INDEX idx_disbursements_date ON disbursements(disbursed_at);
CREATE INDEX idx_disbursements_branch ON disbursements(branch_id);
```

### 6.3 Risk Database (`risk_db` - port 5435)

```sql
-- Credit risk assessments
CREATE TABLE risk_assessments (
    id                  SERIAL PRIMARY KEY,
    application_id      VARCHAR(20) NOT NULL,
    credit_score        INTEGER,                        -- 300-900
    debt_to_income      DECIMAL(5,2),                   -- Percentage
    risk_category       VARCHAR(20) NOT NULL,            -- low, medium, high, very_high
    risk_score          DECIMAL(5,2) NOT NULL,           -- 0-100 internal score
    assessment_date     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    model_version       VARCHAR(20) NOT NULL,
    factors             JSONB,                           -- Contributing risk factors
    recommendation      VARCHAR(20) NOT NULL             -- approve, reject, manual_review
);

CREATE INDEX idx_risk_application ON risk_assessments(application_id);
CREATE INDEX idx_risk_category ON risk_assessments(risk_category);
CREATE INDEX idx_risk_date ON risk_assessments(assessment_date);
CREATE INDEX idx_risk_score ON risk_assessments(risk_score);

-- Default tracking
CREATE TABLE defaults (
    id              SERIAL PRIMARY KEY,
    application_id  VARCHAR(20) NOT NULL,
    default_date    DATE NOT NULL,
    outstanding     DECIMAL(15,2) NOT NULL,
    days_overdue    INTEGER NOT NULL,
    recovery_amount DECIMAL(15,2) DEFAULT 0,
    status          VARCHAR(20) NOT NULL DEFAULT 'active',  -- active, recovered, written_off
    branch_id       INTEGER NOT NULL
);

CREATE INDEX idx_defaults_date ON defaults(default_date);
CREATE INDEX idx_defaults_status ON defaults(status);
CREATE INDEX idx_defaults_branch ON defaults(branch_id);

-- Portfolio risk snapshots (monthly)
CREATE TABLE portfolio_risk (
    id              SERIAL PRIMARY KEY,
    snapshot_date   DATE NOT NULL,
    branch_id       INTEGER NOT NULL,
    product_type    VARCHAR(50) NOT NULL,
    total_exposure  DECIMAL(18,2) NOT NULL,
    npa_amount      DECIMAL(18,2) NOT NULL DEFAULT 0,   -- Non-performing assets
    npa_percentage  DECIMAL(5,2) NOT NULL DEFAULT 0,
    provision_amount DECIMAL(18,2) NOT NULL DEFAULT 0,
    avg_risk_score  DECIMAL(5,2),
    UNIQUE(snapshot_date, branch_id, product_type)
);

CREATE INDEX idx_portfolio_date ON portfolio_risk(snapshot_date);
```

### 6.4 Audit Database (`audit_db` - port 5436)

```sql
-- Conversation history (for context enrichment)
CREATE TABLE conversations (
    id              SERIAL PRIMARY KEY,
    session_id      VARCHAR(50) NOT NULL,
    user_id         INTEGER NOT NULL,
    turn_number     INTEGER NOT NULL,
    user_prompt     TEXT NOT NULL,
    system_response JSONB NOT NULL,                     -- text/follow_up/widget_type plus widget/insights/temporal/etc. for replay
    intent          VARCHAR(50),
    entities        JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_conv_session ON conversations(session_id);
CREATE INDEX idx_conv_user ON conversations(user_id);
CREATE INDEX idx_conv_created ON conversations(created_at);

-- Pipeline execution logs
CREATE TABLE pipeline_runs (
    id              SERIAL PRIMARY KEY,
    run_id          VARCHAR(50) UNIQUE NOT NULL,
    session_id      VARCHAR(50) NOT NULL,
    user_id         INTEGER NOT NULL,
    prompt          TEXT NOT NULL,
    status          VARCHAR(20) NOT NULL,               -- running, completed, failed, timeout
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at    TIMESTAMPTZ,
    duration_ms     INTEGER,
    total_tokens    INTEGER DEFAULT 0,
    error_message   TEXT,
    attempt_number  INTEGER NOT NULL DEFAULT 1         -- alembic 005_add_attempt_number; pipeline retry ordinal
);

CREATE INDEX idx_runs_session ON pipeline_runs(session_id);
CREATE INDEX idx_runs_status ON pipeline_runs(status);
CREATE INDEX idx_runs_started ON pipeline_runs(started_at);

-- Per-agent step timings
CREATE TABLE agent_steps (
    id              SERIAL PRIMARY KEY,
    run_id          VARCHAR(50) REFERENCES pipeline_runs(run_id),
    agent_name      VARCHAR(50) NOT NULL,
    step_order      INTEGER NOT NULL,
    started_at      TIMESTAMPTZ NOT NULL,
    completed_at    TIMESTAMPTZ,
    duration_ms     INTEGER,
    tokens_used     INTEGER DEFAULT 0,
    status          VARCHAR(20) NOT NULL,               -- completed, failed, skipped
    error_message   TEXT,
    metadata        JSONB                               -- Agent-specific debug info
);

CREATE INDEX idx_steps_run ON agent_steps(run_id);

-- Security events
CREATE TABLE security_events (
    id              SERIAL PRIMARY KEY,
    run_id          VARCHAR(50),
    user_id         INTEGER,
    event_type      VARCHAR(50) NOT NULL,               -- sql_injection_attempt, unauthorized_access, rate_limit_exceeded
    severity        VARCHAR(20) NOT NULL,               -- info, warning, critical
    details         JSONB NOT NULL,
    ip_address      VARCHAR(45),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_security_type ON security_events(event_type);
CREATE INDEX idx_security_severity ON security_events(severity);
CREATE INDEX idx_security_created ON security_events(created_at);

-- Users table (authentication)
CREATE TABLE users (
    id              SERIAL PRIMARY KEY,
    username        VARCHAR(50) UNIQUE NOT NULL,
    password_hash   VARCHAR(200) NOT NULL,
    full_name       VARCHAR(200) NOT NULL,
    role            VARCHAR(30) NOT NULL,               -- telecaller, loan_officer, manager, auditor, admin
    branch_id       INTEGER,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_users_role ON users(role);
CREATE INDEX idx_users_branch ON users(branch_id);
```

### 6.5 Term-to-Column Mapping (Static Config)

This is a configuration dictionary used by the Schema Registry agent to translate business terms into database columns.

```python
# backend/services/schema_registry.py (partial)

TERM_COLUMN_MAP: dict[str, dict] = {
    # Lead metrics
    "leads": {"db": "leads", "table": "leads", "column": "id", "agg": "COUNT"},
    "new leads": {"db": "leads", "table": "leads", "column": "id", "agg": "COUNT", "filter": {"status": "new"}},
    "conversion rate": {"db": "leads", "table": "leads", "derived": "COUNT(CASE WHEN status='converted' THEN 1 END)::float / NULLIF(COUNT(*), 0) * 100"},
    "lead source": {"db": "leads", "table": "leads", "column": "source", "group_by": True},

    # Operations metrics
    "applications": {"db": "operations", "table": "loan_applications", "column": "id", "agg": "COUNT"},
    "approvals": {"db": "operations", "table": "loan_applications", "column": "id", "agg": "COUNT", "filter": {"status": "approved"}},
    "disbursements": {"db": "operations", "table": "disbursements", "column": "amount", "agg": "SUM"},
    "disbursement amount": {"db": "operations", "table": "disbursements", "column": "amount", "agg": "SUM"},
    "approval rate": {"db": "operations", "table": "loan_applications", "derived": "COUNT(CASE WHEN status='approved' THEN 1 END)::float / NULLIF(COUNT(*), 0) * 100"},
    "processing time": {"db": "operations", "table": "loan_applications", "column": "processing_days", "agg": "AVG"},
    "average loan amount": {"db": "operations", "table": "loan_applications", "column": "approved_amount", "agg": "AVG"},

    # Risk metrics
    "risk score": {"db": "risk", "table": "risk_assessments", "column": "risk_score", "agg": "AVG"},
    "defaults": {"db": "risk", "table": "defaults", "column": "id", "agg": "COUNT"},
    "npa": {"db": "risk", "table": "portfolio_risk", "column": "npa_amount", "agg": "SUM"},
    "npa rate": {"db": "risk", "table": "portfolio_risk", "column": "npa_percentage", "agg": "AVG"},
    "default rate": {"db": "risk", "table": "defaults", "derived": "COUNT(*)::float / NULLIF((SELECT COUNT(*) FROM loan_applications), 0) * 100"},
    "credit score": {"db": "risk", "table": "risk_assessments", "column": "credit_score", "agg": "AVG"},
    "high risk": {"db": "risk", "table": "risk_assessments", "column": "id", "agg": "COUNT", "filter": {"risk_category": "high"}},
}

JOIN_HINTS: list[dict] = [
    # Cross-DB joins are done in Python, but same-DB joins are hinted here
    {
        "db": "operations",
        "tables": ["loan_applications", "disbursements"],
        "on": "loan_applications.application_id = disbursements.application_id",
        "type": "LEFT JOIN"
    },
    {
        "db": "leads",
        "tables": ["leads", "lead_interactions"],
        "on": "leads.lead_id = lead_interactions.lead_id",
        "type": "LEFT JOIN"
    },
]
```

---

## 7. Agent Pipeline Architecture

### Pipeline Flow Diagram

```
User Prompt
    |
    v
[1. NLU Agent] --> intent, entities, temporal, confidence
    |
    v
[2. Context Agent] --> resolved entities, enriched context
    |
    v
[3. Schema Registry] --> relevant tables, columns, join hints
    |
    v
[4. Query Planner] --> QueryExecutionPlan (subqueries, deps, agg)
    |
    v
[5. SQL Generator] --> parameterized SQL + params per subquery
    |
    v
[6. Query Validator] --> approved SQL (RBAC + sanitization)
    |
    v
[7. DB Executor] --> raw result sets per subquery
    |
    v
[8. Data Quality] --> cleaned data + DataQualityReport
    |
    v
[9. Normalizer] --> merged, typed, sorted dataset + metadata
    |
    v
[10. Insight Generator] --> 2-4 InsightCards
    |
    v
[11. Widget Selector] --> WidgetSpec (type, layout, title)
    |
    v
[12. Data Mapper] --> WidgetPayload (formatted props for React)
    |
    v
[13. Render Prep] --> validated payload + empty state handling
    |
    v
[14. Audit Logger] --> (async) logs to audit_db
    |
    v
[15. Response Composer] --> natural language summary + follow-up
    |
    v
Final JSON Response --> Frontend
```

### Inter-Agent Data Contract

Every agent reads from and writes to `LoanState`, a single Pydantic model that serves as the pipeline's shared state.

```python
# backend/models/state.py
from pydantic import BaseModel, Field
from typing import Any, Optional
from datetime import datetime
import uuid

class LoanState(BaseModel):
    # --- Metadata ---
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str = ""
    user_id: int = 0
    user_role: str = ""
    branch_id: Optional[int] = None
    prompt: str = ""
    started_at: datetime = Field(default_factory=datetime.utcnow)

    # --- Agent Outputs ---
    # Step 1: NLU
    nlu: Optional["NLUOutput"] = None

    # Step 2: Context
    enriched_context: Optional["EnrichedContext"] = None

    # Step 3: Schema
    schema_info: Optional["SchemaInfo"] = None

    # Step 4: Plan
    query_plan: Optional["QueryExecutionPlan"] = None

    # Step 5: SQL
    generated_sql: list["GeneratedQuery"] = []

    # Step 6: Validation
    validated_sql: list["ValidatedQuery"] = []

    # Step 7: Execution
    raw_results: list["QueryResult"] = []

    # Step 8: Quality
    quality_report: Optional["DataQualityReport"] = None
    cleaned_data: list[dict[str, Any]] = []

    # Step 9: Normalization
    normalized_data: list[dict[str, Any]] = []
    data_metadata: Optional["DataMetadata"] = None

    # Step 10: Insights
    insights: list["InsightCard"] = []

    # Step 11: Widget Selection
    widget_spec: Optional["WidgetSpec"] = None

    # Step 12: Data Mapping
    widget_payload: Optional["WidgetPayload"] = None

    # Step 13: Render
    render_ready: bool = False

    # Step 15: Response
    response_text: str = ""
    follow_up: str = ""

    # --- Timing & Metrics ---
    agent_timings: list[dict[str, Any]] = []
    total_tokens: int = 0
    errors: list[dict[str, Any]] = []
```

---

## 8. Agent Specifications (All 16 Agents)

### 8.1 Agent 01: NLU (Natural Language Understanding)

**Purpose:** Parse the user's raw prompt into structured intent, entities, temporal references, and confidence.

**Input:** `state.prompt` (raw string)

**Output:** `state.nlu: NLUOutput`

```python
# backend/models/nlu.py
from pydantic import BaseModel, Field
from typing import Optional

class TemporalReference(BaseModel):
    type: str           # "absolute", "relative", "range"
    start: Optional[str] = None  # ISO date or relative like "last_quarter"
    end: Optional[str] = None
    granularity: str = "month"   # day, week, month, quarter, year

class NLUOutput(BaseModel):
    intent: str                     # trend, comparison, ranking, detail, summary, kpi, distribution
    sub_intent: Optional[str] = None  # e.g., "time_series", "top_n", "breakdown"
    entities: list[dict[str, str]]  # [{"type": "metric", "value": "disbursements"}, ...]
    temporal: Optional[TemporalReference] = None
    filters: list[dict[str, str]]   # [{"field": "branch_id", "operator": "=", "value": "5"}]
    group_by: list[str] = []        # ["product_type", "branch_id"]
    sort_by: Optional[str] = None   # "amount_desc", "date_asc"
    limit: Optional[int] = None     # top N
    confidence: float = Field(ge=0.0, le=1.0)
    ambiguities: list[str] = []     # Fields the model was uncertain about
```

**System Prompt (summary):**
- You are an NLU parser for a loan intelligence platform
- Extract intent from: trend, comparison, ranking, detail, summary, kpi, distribution
- Extract entities: metrics (disbursements, approvals, leads, etc.), dimensions (branch, product_type, officer), filters
- Parse temporal references: "last quarter" -> Q relative, "Jan 2025 to Mar 2025" -> absolute range
- Return ONLY valid JSON matching the NLUOutput schema
- If confidence < 0.6, populate the `ambiguities` field

**Edge Cases:**
- Empty or nonsensical prompt: Return confidence=0.0, intent="unknown", ambiguities=["unrecognizable query"]
- Multiple intents: Pick the primary one, note others in ambiguities
- Pronouns ("show me more", "break it down by branch"): Leave for Context Agent to resolve; set entities to empty if pronoun-heavy
- Numeric values in text ("loans over 500000"): Extract as filter `{"field": "amount", "operator": ">", "value": "500000"}`

---

### 8.2 Agent 02: Context Enrichment

**Purpose:** Resolve pronouns, ellipses, and implicit references by looking at conversation history. Apply business rule mappings.

**Input:** `state.nlu`, `state.session_id`, `state.user_id`

**Output:** `state.enriched_context: EnrichedContext`

```python
# backend/models/nlu.py (continued)
class EnrichedContext(BaseModel):
    resolved_intent: str
    resolved_entities: list[dict[str, str]]
    resolved_temporal: Optional[TemporalReference] = None
    resolved_filters: list[dict[str, str]]
    resolved_group_by: list[str]
    resolved_sort_by: Optional[str] = None
    resolved_limit: Optional[int] = None
    conversation_context: list[dict] = []   # Last N turns
    applied_rules: list[str] = []           # Which business rules were applied
```

**Logic:**
1. Query `audit_db.conversations` for last 5 turns in this session
2. If `state.nlu.entities` is empty but prompt contains pronouns ("it", "that", "those"):
   - Copy entities from the most recent conversation turn
   - Add to `applied_rules`: "pronoun_resolution_from_turn_N"
3. If `state.nlu.temporal` is None and the prompt implies continuation ("now by month", "over time"):
   - Inherit temporal from previous turn or default to "last 6 months"
4. Apply metric aliases: e.g., "disbursement efficiency" -> derived metric `disbursed/approved * 100`
5. If user said "my leads" and role is telecaller, auto-add filter `assigned_to = user_id`

**Edge Cases:**
- No conversation history (first turn): Pass NLU output through unchanged
- Conflicting context (user said "home loans" last turn but "personal loans" now): Prefer current turn
- Very old session (>1 hour gap): Ignore previous context, treat as fresh

---

### 8.3 Agent 03: Schema Registry

**Purpose:** Provide the relevant database schema (tables, columns, types) and join hints for the query planner, filtered to only what's needed.

**Input:** `state.enriched_context` (entities, metrics)

**Output:** `state.schema_info: SchemaInfo`

```python
# backend/models/query_plan.py (partial)
class TableSchema(BaseModel):
    db: str                         # "leads", "operations", "risk"
    table: str
    columns: list[dict[str, str]]   # [{"name": "amount", "type": "decimal", "nullable": false}]
    row_estimate: int               # Approximate row count

class SchemaInfo(BaseModel):
    relevant_tables: list[TableSchema]
    join_hints: list[dict]          # Applicable join hints
    term_mappings: list[dict]       # Which TERM_COLUMN_MAP entries matched
```

**Logic:**
1. Look up each entity/metric in `TERM_COLUMN_MAP` to identify target databases and tables
2. For each identified table, fetch column metadata from PostgreSQL `information_schema.columns`:
   ```sql
   SELECT column_name, data_type, is_nullable
   FROM information_schema.columns
   WHERE table_name = $1
   ORDER BY ordinal_position
   ```
3. **Cache** the schema in Redis with key `schema:{db}:{table}` and TTL = `schema_cache_ttl_seconds`
4. Filter `JOIN_HINTS` to only those relevant to the identified tables
5. Include approximate row counts (`SELECT reltuples FROM pg_class WHERE relname = $1`) for the planner

**Edge Cases:**
- Unknown metric (not in TERM_COLUMN_MAP): Return empty schema, let planner handle gracefully
- Schema changed since last cache: TTL handles this; force-refresh option via special cache-bust flag
- Very large tables (>1M rows): Include the estimate so planner can add appropriate LIMIT

---

### 8.4 Agent 04: Query Planner

**Purpose:** Generate a structured execution plan specifying which subqueries to run on which databases, their dependencies, and how to merge results.

**Input:** `state.enriched_context`, `state.schema_info`

**Output:** `state.query_plan: QueryExecutionPlan`

```python
# backend/models/query_plan.py
class SubquerySpec(BaseModel):
    id: str                         # "sq1", "sq2", etc.
    db: str                         # Target database name
    tables: list[str]               # Tables involved
    intent: str                     # What this subquery computes
    metrics: list[str]              # Columns/aggregations needed
    filters: list[dict[str, str]]   # WHERE conditions
    group_by: list[str]             # GROUP BY columns
    order_by: Optional[str] = None
    limit: Optional[int] = None
    temporal: Optional[dict] = None # Date range filters
    depends_on: list[str] = []      # IDs of subqueries this depends on
    parallel_group: int = 0         # Subqueries in same group run in parallel

class QueryExecutionPlan(BaseModel):
    subqueries: list[SubquerySpec]
    merge_strategy: str = "none"    # "none", "join", "union", "concat"
    merge_key: Optional[str] = None # Column to join on if merge_strategy="join"
    total_estimated_cost: str = "low"  # "low", "medium", "high"
```

**System Prompt (summary):**
- You are a query planner for a multi-database loan platform
- Given the user's intent, entities, temporal range, and available schema, produce a QueryExecutionPlan
- Each subquery targets exactly ONE database
- Subqueries with no dependencies should share the same `parallel_group`
- For cross-database analysis (e.g., "conversion rate from lead to disbursement"), create separate subqueries and set `merge_strategy: "join"` with appropriate `merge_key`
- Always include temporal filters when a date range is specified
- Set `limit` based on intent: ranking -> user-specified or default 10; trend -> no limit; summary -> no limit

**Edge Cases:**
- No relevant schema found: Return plan with 0 subqueries, pipeline will produce empty result
- Cross-database join needed: Use merge_strategy="join" with Python-side merge (never SQL across DBs)
- Extremely broad query (no filters, all tables): Planner should add conservative LIMIT and note "broad_query" in estimated cost

---

### 8.5 Agent 05: SQL Generation

**Purpose:** Convert each SubquerySpec into parameterized SQL with a parameters array.

**Input:** `state.query_plan`, `state.schema_info`

**Output:** `state.generated_sql: list[GeneratedQuery]`

```python
# backend/models/sql.py
class GeneratedQuery(BaseModel):
    subquery_id: str
    db: str
    sql: str                        # Parameterized SQL with $1, $2, etc.
    params: list[Any]               # Parameter values in order
    expected_columns: list[str]     # Column names the query will return
```

**System Prompt (summary):**
- Generate PostgreSQL-compatible parameterized SQL
- Use `$1`, `$2`, etc. for parameter placeholders (asyncpg style)
- NEVER interpolate values directly into SQL strings
- Always use explicit column lists (no `SELECT *`)
- Include `COALESCE` for nullable aggregations
- For date ranges, use `column >= $N AND column < $N+1` (half-open interval)
- Add `::date` or `::timestamptz` casts where needed

**Edge Cases:**
- Empty filter list: Don't add WHERE clause (or just `WHERE 1=1` — prefer no WHERE)
- Derived metrics: Use `CASE WHEN` or subquery as specified in term mapping
- Date granularity "quarter": Use `DATE_TRUNC('quarter', column)` for grouping
- Potential division by zero in ratios: Always wrap denominator in `NULLIF(expr, 0)`

---

### 8.6 Agent 06: Query Validator

**Purpose:** Security gate. Validate SQL for injection patterns, enforce RBAC, and inject row-level security filters.

**Input:** `state.generated_sql`, `state.user_role`, `state.user_id`, `state.branch_id`

**Output:** `state.validated_sql: list[ValidatedQuery]`

```python
# backend/models/sql.py (continued)
class ValidatedQuery(BaseModel):
    subquery_id: str
    db: str
    sql: str                        # Possibly modified SQL (added filters, LIMIT)
    params: list[Any]
    expected_columns: list[str]
    security_notes: list[str] = []  # Any modifications made
```

**Validation Rules:**

```python
# backend/services/sql_sanitizer.py

BANNED_PATTERNS = [
    r'\bDROP\b', r'\bDELETE\b', r'\bINSERT\b', r'\bUPDATE\b',
    r'\bALTER\b', r'\bCREATE\b', r'\bTRUNCATE\b', r'\bGRANT\b',
    r'\bREVOKE\b', r'\bEXEC\b', r'\bEXECUTE\b',
    r'--',          # SQL comments
    r'/\*',         # Block comments
    r'\bUNION\b(?!\s+ALL\b.*\bSELECT\b)',  # UNION without planned usage
    r';\s*\w',      # Multiple statements (statement stacking)
    r'\bpg_',       # System catalog access
    r'\binformation_schema\b',  # Only allowed in schema registry, not user queries
    r'\bxp_\b',     # Extended stored procedures
]
```

**RBAC Matrix:**

| Role | leads_db | operations_db | risk_db | audit_db | Row Filter |
|------|----------|--------------|---------|----------|------------|
| telecaller | READ (leads, lead_interactions) | NONE | NONE | NONE | `assigned_to = user_id` |
| loan_officer | READ | READ (own branch) | READ (own assessments) | NONE | `branch_id = user_branch` |
| manager | READ | READ (own branch) | READ (own branch) | READ (own sessions) | `branch_id = user_branch` |
| auditor | READ | READ | READ | READ | None |
| admin | READ | READ | READ | READ | None |

**Logic:**
1. For each generated query:
   a. Run regex scan against `BANNED_PATTERNS`. If any match, **reject** the query and log a security event
   b. Check RBAC: does `user_role` have access to the target `db` and `tables`? If not, **reject**
   c. Inject row-level filter: if the role requires `branch_id` filtering, append `AND branch_id = $N` to WHERE clause and add `state.branch_id` to params
   d. Inject `LIMIT` if not present: max `MAX_QUERY_ROWS` rows
   e. Ensure all queries are SELECT-only (parse first keyword)
2. Return `ValidatedQuery` list. Rejected queries are excluded and logged to `state.errors`

**Edge Cases:**
- LLM generated `UNION` for a legitimate reason: Only allow if it was part of the planned derived metric
- Multiple statements separated by `;`: Always reject
- Subquery in FROM clause: Allow if it's a single SELECT
- Parameter count mismatch (more `$N` than params or vice versa): Reject

---

### 8.7 Agent 07: DB Router / Executor

**Purpose:** Execute validated SQL against the correct database pools, with parallelism for independent subqueries.

**Input:** `state.validated_sql`, `state.query_plan` (for parallel groups)

**Output:** `state.raw_results: list[QueryResult]`

```python
# backend/models/sql.py (continued)
class QueryResult(BaseModel):
    subquery_id: str
    db: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    execution_time_ms: int
    from_cache: bool = False
```

**Logic:**
1. Group subqueries by `parallel_group` from the execution plan
2. For each group, execute all queries concurrently using `asyncio.gather()`
3. For each individual query:
   a. Compute cache key: `query_cache:{md5(sql + str(params))}`
   b. Check Redis cache. If hit, return cached result with `from_cache=True`
   c. If miss, get connection from the appropriate engine pool
   d. Execute: `result = await conn.fetch(sql, *params)`
   e. Convert rows to list of dicts
   f. Cache result in Redis with TTL = `cache_ttl_seconds`
4. Respect dependency ordering: if sq2 depends on sq1, sq1 must complete first
5. Apply per-query timeout of 30 seconds

**Edge Cases:**
- Query timeout: Catch `asyncio.TimeoutError`, log error, return empty result with error note
- Connection pool exhausted: Retry once after 1 second, then fail
- Empty result set: Return `QueryResult` with `row_count=0` and empty `rows` (not an error)
- Database is down: Catch connection error, log, return error result; pipeline continues with partial data if possible

---

### 8.8 Agent 08: Data Quality

**Purpose:** Assess and clean the raw query results. Flag nulls, outliers, and inconsistencies.

**Input:** `state.raw_results`

**Output:** `state.quality_report: DataQualityReport`, `state.cleaned_data: list[dict]`

```python
# backend/models/data_quality.py
from pydantic import BaseModel
from typing import Any, Optional

class ColumnQuality(BaseModel):
    column: str
    null_count: int
    null_percentage: float
    outlier_count: int
    outliers: list[Any] = []          # The actual outlier values
    imputed: bool = False             # Whether nulls were imputed
    impute_strategy: Optional[str] = None  # "mean", "median", "zero", "forward_fill"

class ConsistencyIssue(BaseModel):
    row_index: int
    description: str                  # e.g., "disbursed_amount > approved_amount"
    severity: str                     # "warning", "error"

class DataQualityReport(BaseModel):
    total_rows: int
    total_columns: int
    column_quality: list[ColumnQuality]
    consistency_issues: list[ConsistencyIssue]
    overall_quality: str              # "excellent", "good", "fair", "poor", "empty"
    rows_removed: int = 0             # Rows dropped due to critical issues
```

**Logic:**
1. Merge all `raw_results` rows into a single list (simple concatenation at this stage; actual joins happen in Normalizer)
2. For each column:
   a. Count nulls. If null% > 50%, flag as `poor` quality for that column
   b. For numeric columns: compute IQR. Values below `Q1 - 1.5*IQR` or above `Q3 + 1.5*IQR` are outliers
   c. Impute nulls: for numeric columns with null% < 30%, use median. For categorical, use mode. For dates, skip imputation
3. Run consistency checks:
   - `disbursed_amount > approved_amount` -> warning
   - Negative amounts -> error, remove row
   - Future dates (beyond today) in historical data -> warning
4. Compute `overall_quality` based on average null% and issue count
5. If total rows == 0: set `overall_quality = "empty"`

**Edge Cases:**
- All rows from one DB, none from another: Still report quality on available data
- Single row result: Skip outlier detection (not meaningful)
- All values null in a column: Flag but don't crash; impute to 0 for numeric or "unknown" for categorical
- Mixed types in a column (shouldn't happen with typed SQL, but guard): Coerce to string

---

### 8.9 Agent 09: Normalization

**Purpose:** Merge multi-source results, infer types, sort, and derive additional metrics.

**Input:** `state.cleaned_data`, `state.quality_report`, `state.query_plan`, `state.enriched_context`

**Output:** `state.normalized_data`, `state.data_metadata: DataMetadata`

```python
# backend/models/data_quality.py (continued)
class ColumnMeta(BaseModel):
    name: str
    display_label: str              # Human-readable label
    type: str                       # "number", "currency", "percentage", "date", "string"
    format: Optional[str] = None    # e.g., "#,##0.00", "MMM YYYY"
    is_metric: bool = False         # Is this a value column?
    is_dimension: bool = False      # Is this a grouping column?

class DataMetadata(BaseModel):
    columns: list[ColumnMeta]
    row_count: int
    primary_metric: Optional[str] = None    # Main value column
    primary_dimension: Optional[str] = None # Main grouping column
    time_column: Optional[str] = None       # Date/time column if any
    sort_applied: str = "none"              # How data was sorted
```

**Logic:**
1. If `merge_strategy == "join"`: merge result sets on `merge_key` using Python dict-based join (left join semantics)
2. If `merge_strategy == "union"` or `"concat"`: stack rows
3. If `merge_strategy == "none"`: use first (and likely only) result set
4. Infer column types from actual values:
   - All numeric -> "number"; if column name contains "amount" or "disburs" -> "currency"
   - Percentage columns (name contains "rate", "pct", "percentage") -> "percentage"
   - Parseable as date -> "date"
5. Generate `display_label` from column name: `snake_case` -> `Title Case`, remove DB prefixes
6. Sort based on intent:
   - `trend`: sort by date ascending
   - `ranking`: sort by primary metric descending
   - `comparison`: sort by dimension alphabetically
7. Derive additional metrics if applicable:
   - If "approval_rate" is requested but not directly computed: `approvals / applications * 100`
   - If "efficiency_score" is needed: custom formula based on processing_days and approval_rate

**Edge Cases:**
- Join produces no matching rows: Return empty dataset, metadata still populated
- Column name collision across DBs: Prefix with DB name (e.g., `leads_count`, `ops_count`)
- Date formats vary: Normalize all to ISO 8601 strings
- Single row of aggregated data: Still valid; metadata marks it as summary

---

### 8.10 Agent 10: Insight Generation

**Purpose:** Produce 2-4 human-readable insight cards from the normalized data using LLM.

**Input:** `state.normalized_data`, `state.data_metadata`, `state.enriched_context`

**Output:** `state.insights: list[InsightCard]`

```python
# backend/models/insight.py
from pydantic import BaseModel
from typing import Optional

class InsightCard(BaseModel):
    title: str                      # Short headline: "Disbursements up 23%"
    body: str                       # 1-2 sentence explanation
    severity: str                   # "positive", "negative", "neutral", "warning"
    metric: Optional[str] = None    # Which metric this insight relates to
    delta: Optional[float] = None   # Percentage change if applicable
    delta_direction: Optional[str] = None  # "up", "down", "flat"
```

**System Prompt (summary):**
- Analyze the provided dataset summary and generate 2-4 insight cards
- Each insight should be specific, data-backed, and actionable
- Use the severity field to indicate positive trends (green), negative (red), neutral, or warnings
- Calculate deltas where comparing periods (e.g., MoM, QoQ)
- Do NOT hallucinate numbers; only reference values present in the data
- Return JSON array of InsightCard objects

**Input to LLM:** A compact summary of the data, not raw rows. For example:
```
Dataset: 12 rows, 4 columns [month, disbursement_amount, approval_count, avg_processing_days]
Date range: Jul 2025 - Dec 2025
Key stats:
- disbursement_amount: min=2.1M, max=5.8M, mean=3.9M, latest=5.8M
- approval_count: min=45, max=112, mean=78
- avg_processing_days: min=3.2, max=7.8, latest=3.2 (lowest)
Trend: disbursement_amount increasing over period
```

**Edge Cases:**
- Empty dataset: Return single insight: `{"title": "No Data Available", "body": "The query returned no results for the specified criteria.", "severity": "neutral"}`
- Single data point: Generate observation-only insights (no trend/comparison possible)
- Very large dataset: Summarize top-level stats only; don't send all rows to LLM

---

### 8.11 Agent 11: Widget Selection

**Purpose:** Deterministically choose the best visualization type based on intent, data shape, and dimensions.

**Input:** `state.enriched_context`, `state.data_metadata`, `state.normalized_data`

**Output:** `state.widget_spec: WidgetSpec`

```python
# backend/models/widget.py
from pydantic import BaseModel
from typing import Optional

class WidgetSpec(BaseModel):
    type: str           # "line_chart", "bar_chart", "stacked_bar", "pie_chart",
                        # "kpi_card", "data_table", "scatter", "heatmap"
    title: str          # Auto-generated title
    subtitle: Optional[str] = None
    layout: str = "full"  # "full", "half", "third"
    show_legend: bool = True
    show_grid: bool = True
    animate: bool = True
```

**Selection Logic (pure code, no LLM):**

```python
def select_widget(intent: str, metadata: DataMetadata, row_count: int) -> str:
    has_time = metadata.time_column is not None
    num_metrics = sum(1 for c in metadata.columns if c.is_metric)
    num_dimensions = sum(1 for c in metadata.columns if c.is_dimension)

    # KPI: summary intent with 1-4 metrics and <= 1 row
    if intent == "kpi" or (intent == "summary" and row_count <= 1 and num_metrics <= 4):
        return "kpi_card"

    # Trend: time-series data
    if intent == "trend" and has_time:
        if num_metrics > 1:
            return "line_chart"  # Multi-line
        return "line_chart"

    # Comparison: categorical dimension with metrics
    if intent == "comparison":
        if num_dimensions == 1 and num_metrics == 1:
            return "bar_chart"
        if num_dimensions == 1 and num_metrics > 1:
            return "stacked_bar"
        return "bar_chart"

    # Distribution: single metric breakdown
    if intent == "distribution":
        if row_count <= 8:
            return "pie_chart"
        return "bar_chart"  # Too many slices for pie

    # Ranking: ordered list
    if intent == "ranking":
        if row_count <= 20:
            return "bar_chart"  # Horizontal bar
        return "data_table"

    # Detail: many columns or many rows
    if intent == "detail" or row_count > 50:
        return "data_table"

    # Scatter: two numeric metrics, no time
    if num_metrics == 2 and not has_time and intent != "trend":
        return "scatter"

    # Heatmap: two dimensions and one metric
    if num_dimensions == 2 and num_metrics == 1:
        return "heatmap"

    # Default fallback
    if has_time:
        return "line_chart"
    if row_count <= 20:
        return "bar_chart"
    return "data_table"
```

**Title Generation:**
- Template: `"{Metric} by {Dimension}"` or `"{Metric} Trend ({DateRange})"` or `"Top {N} {Dimension} by {Metric}"`
- Derived from intent + metadata

**Edge Cases:**
- Zero rows: Still select a widget type (for empty state rendering), typically `data_table`
- Single metric, no dimension, single row: `kpi_card`
- Extremely wide data (>20 columns): Force `data_table`

---

### 8.12 Agent 12: Data Mapper

**Purpose:** Transform normalized data into the exact props structure expected by each React widget component.

**Input:** `state.widget_spec`, `state.normalized_data`, `state.data_metadata`

**Output:** `state.widget_payload: WidgetPayload`

```python
# backend/models/widget.py (continued)
from typing import Any

class WidgetPayload(BaseModel):
    widget_type: str
    props: dict[str, Any]           # Widget-specific props
    color_scheme: list[str]         # Hex colors
    empty: bool = False
```

**Mapping per Widget Type:**

**Line Chart:**
```python
{
    "data": [{"x": "Jan 2025", "disbursements": 3200000, "approvals": 89}, ...],
    "lines": [
        {"dataKey": "disbursements", "name": "Disbursements", "color": "#3B82F6"},
        {"dataKey": "approvals", "name": "Approvals", "color": "#10B981"}
    ],
    "xKey": "x",
    "xLabel": "Month",
    "yLabel": "Amount"
}
```

**Bar Chart:**
```python
{
    "data": [{"name": "Personal", "value": 45000000}, {"name": "Home", "value": 82000000}],
    "dataKey": "value",
    "nameKey": "name",
    "layout": "vertical",  # or "horizontal"
    "label": "Disbursement Amount"
}
```

**KPI Card:**
```python
{
    "cards": [
        {"title": "Total Disbursements", "value": "Rs 245M", "delta": "+12.5%", "deltaDirection": "up"},
        {"title": "Approval Rate", "value": "78.3%", "delta": "-2.1%", "deltaDirection": "down"},
    ]
}
```

**Pie Chart:**
```python
{
    "data": [{"name": "Personal", "value": 35}, {"name": "Home", "value": 42}, ...],
    "nameKey": "name",
    "valueKey": "value"
}
```

**Data Table:**
```python
{
    "columns": [
        {"header": "Application ID", "accessorKey": "application_id"},
        {"header": "Amount", "accessorKey": "approved_amount", "format": "currency"},
    ],
    "rows": [...],
    "sortable": true,
    "paginate": true,
    "pageSize": 25
}
```

**Stacked Bar:**
```python
{
    "data": [{"name": "Branch A", "personal": 120, "home": 80, "business": 45}],
    "bars": [
        {"dataKey": "personal", "name": "Personal", "color": "#3B82F6"},
        {"dataKey": "home", "name": "Home", "color": "#10B981"},
    ],
    "nameKey": "name"
}
```

**Color Scheme:**
```python
DEFAULT_COLORS = ["#3B82F6", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6", "#EC4899", "#06B6D4", "#84CC16"]
```

**Edge Cases:**
- Empty data: Set `empty=True`, props contain minimal structure
- Numbers too large for display: Format with K/M/B suffixes in the mapper
- Currency formatting: Use Indian numbering (lakhs/crores) if locale requires
- Date formatting: Convert ISO strings to display format in props

---

### 8.13 Agent 13: Rendering Prep

**Purpose:** Final validation that widget payload is complete and ready for the frontend. Handle empty states.

**Input:** `state.widget_spec`, `state.widget_payload`, `state.insights`, `state.quality_report`

**Output:** `state.render_ready: bool` (updates payload in-place)

**Logic:**
1. Validate required props exist for the widget type:
   - Line chart: must have `data`, `lines`, `xKey`
   - Bar chart: must have `data`, `dataKey`, `nameKey`
   - KPI: must have `cards` with at least 1 entry
   - Table: must have `columns`, `rows`
2. If validation fails, fall back to `data_table` widget with raw data
3. If data is empty:
   - Set `widget_payload.empty = True`
   - Add `emptyState` message to props: `"No results found for your query. Try broadening your date range or filters."`
4. Attach `insights` and `quality_report` summary to the response envelope (not inside widget props)
5. Set `state.render_ready = True`

**Edge Cases:**
- Malformed props from data mapper: Log warning, fall back to table
- Quality report shows "poor": Add a banner message in the response

---

### 8.14 Agent 14: Audit Logger

**Purpose:** Asynchronously log the pipeline run, agent timings, and any security events to the audit database.

**Input:** Full `state` object

**Output:** None (fire-and-forget writes)

**Logic:**
1. Insert into `pipeline_runs`:
   - `run_id`, `session_id`, `user_id`, `prompt`, `status`, timestamps, `duration_ms`, `total_tokens`, `attempt_number` (default 1 unless retry)
2. Insert into `agent_steps` (one row per agent):
   - `run_id`, `agent_name`, `step_order`, timestamps, `duration_ms`, `tokens_used`, `status`
3. Insert into `conversations`:
   - `session_id`, `user_id`, `turn_number` (increment from last turn), `user_prompt`, `system_response`
4. Insert any security events from `state.errors` where `type == "security"` into `security_events`

**Implementation:**
```python
async def log_audit(state: LoanState):
    """Fire-and-forget audit logging. Errors here must never crash the pipeline."""
    try:
        async with engines["audit"].begin() as conn:
            # Insert pipeline run
            await conn.execute(text("""
                INSERT INTO pipeline_runs (run_id, session_id, user_id, prompt, status, started_at, completed_at, duration_ms, total_tokens)
                VALUES (:run_id, :session_id, :user_id, :prompt, :status, :started_at, :completed_at, :duration_ms, :total_tokens)
            """), {...})
            # Insert agent steps (batch)
            # Insert conversation turn
            # Insert security events
    except Exception as e:
        # Log to stderr but never propagate
        logger.error("Audit logging failed", error=str(e))
```

**Edge Cases:**
- Audit DB is down: Catch exception, log to stderr, do NOT crash the pipeline
- Very large state (e.g., 10k rows of data in response): Only log summary in `system_response`, not full data

---

### 8.15 Agent 15: Response Composer

**Purpose:** Generate a natural language summary referencing the widget and top insight.

**Input:** `state.widget_spec`, `state.insights`, `state.enriched_context`, `state.data_metadata`

**Output:** `state.response_text`, `state.follow_up`

**System Prompt (summary):**
- Write a 2-4 sentence summary of what the user is seeing
- Reference the visualization type: "I've plotted a line chart showing..."
- Mention the top insight
- Suggest a follow-up question the user might ask
- Keep tone professional but conversational
- Return JSON: `{"text": "...", "followUp": "..."}`

**Example Output:**
```json
{
    "text": "I've plotted the monthly disbursement trend for Q3-Q4 2025. Disbursements peaked in December at Rs 5.8M, representing a 23% increase over the period. Processing times have also improved, dropping to 3.2 days on average.",
    "followUp": "Would you like to see this broken down by product type or branch?"
}
```

**Edge Cases:**
- Empty data: "I wasn't able to find any data matching your query. Try broadening the date range or adjusting filters."
- Low confidence from NLU: "I interpreted your query as asking about [intent]. If that's not right, try rephrasing."
- Error in pipeline: "I encountered an issue processing your query: [error summary]. Please try again."

---

### 8.16 Agent 16: Feedback Loop (Optional)

**Purpose:** Handle follow-up queries that refine or modify the previous result (e.g., "now show it by branch", "zoom into Q4").

**Input:** New prompt + previous `state` from conversation history

**Output:** Modified enriched context for a new pipeline run

This agent is implemented via the Context Enrichment agent (Agent 02) using conversation history. It is not a separate step but a mode of Agent 02 when prior context exists.

---

## 9. CrewAI Flow Implementation

### `backend/flow/loan_flow.py`

```python
from crewai.flow.flow import Flow, start, listen
from backend.models.state import LoanState
from backend.agents import (
    a01_nlu, a02_context, a03_schema, a04_planner,
    a05_sql_gen, a06_validator, a07_executor, a08_quality,
    a09_normalizer, a10_insight, a11_widget_select,
    a12_data_mapper, a13_render_prep, a14_audit,
    a15_response
)
import asyncio
import time
import structlog

logger = structlog.get_logger()

class LoanFlow(Flow[LoanState]):

    @start()
    async def step_01_nlu(self):
        return await self._run_agent("nlu", a01_nlu.run, self.state)

    @listen(step_01_nlu)
    async def step_02_context(self):
        return await self._run_agent("context", a02_context.run, self.state)

    @listen(step_02_context)
    async def step_03_schema(self):
        return await self._run_agent("schema", a03_schema.run, self.state)

    @listen(step_03_schema)
    async def step_04_planner(self):
        return await self._run_agent("planner", a04_planner.run, self.state)

    @listen(step_04_planner)
    async def step_05_sql_gen(self):
        return await self._run_agent("sql_gen", a05_sql_gen.run, self.state)

    @listen(step_05_sql_gen)
    async def step_06_validator(self):
        return await self._run_agent("validator", a06_validator.run, self.state)

    @listen(step_06_validator)
    async def step_07_executor(self):
        return await self._run_agent("executor", a07_executor.run, self.state)

    @listen(step_07_executor)
    async def step_08_quality(self):
        return await self._run_agent("quality", a08_quality.run, self.state)

    @listen(step_08_quality)
    async def step_09_normalizer(self):
        return await self._run_agent("normalizer", a09_normalizer.run, self.state)

    @listen(step_09_normalizer)
    async def step_10_insight(self):
        return await self._run_agent("insight", a10_insight.run, self.state)

    @listen(step_10_insight)
    async def step_11_widget_select(self):
        return await self._run_agent("widget_select", a11_widget_select.run, self.state)

    @listen(step_11_widget_select)
    async def step_12_data_mapper(self):
        return await self._run_agent("data_mapper", a12_data_mapper.run, self.state)

    @listen(step_12_data_mapper)
    async def step_13_render_prep(self):
        return await self._run_agent("render_prep", a13_render_prep.run, self.state)

    @listen(step_13_render_prep)
    async def step_14_audit(self):
        # Fire-and-forget: don't await
        asyncio.create_task(a14_audit.run(self.state))
        return self.state

    @listen(step_14_audit)
    async def step_15_response(self):
        return await self._run_agent("response", a15_response.run, self.state)

    async def _run_agent(self, name: str, agent_fn, state: LoanState):
        """Wrapper that handles timing, error catching, and token tracking."""
        start_time = time.monotonic()
        try:
            result = await agent_fn(state)
            duration = int((time.monotonic() - start_time) * 1000)
            state.agent_timings.append({
                "agent": name,
                "duration_ms": duration,
                "status": "completed"
            })
            logger.info("agent_completed", agent=name, duration_ms=duration)
            return result
        except Exception as e:
            duration = int((time.monotonic() - start_time) * 1000)
            state.agent_timings.append({
                "agent": name,
                "duration_ms": duration,
                "status": "failed",
                "error": str(e)
            })
            state.errors.append({
                "agent": name,
                "error": str(e),
                "type": "agent_error"
            })
            logger.error("agent_failed", agent=name, error=str(e))
            raise
```

### Base Agent Pattern

```python
# backend/agents/base.py
from backend.models.state import LoanState
from backend.services.llm import call_llm
from backend.config import settings

class BaseAgent:
    """Base class for agents that call the LLM."""

    def __init__(self, system_prompt_file: str):
        with open(f"backend/prompts/{system_prompt_file}") as f:
            self.system_prompt = f.read()

    async def call_llm_json(self, user_prompt: str, state: LoanState) -> dict:
        """Call LLM and parse JSON response. Tracks tokens."""
        response = await call_llm(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
            model=settings.llm_model,
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
        )
        state.total_tokens += response.usage.input_tokens + response.usage.output_tokens

        # Check token budget
        if state.total_tokens > settings.session_token_budget:
            raise TokenBudgetExceeded(
                f"Token budget exceeded: {state.total_tokens}/{settings.session_token_budget}"
            )

        # Parse JSON from response
        import json
        text = response.content[0].text
        # Handle markdown code blocks
        if text.startswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0]
        return json.loads(text)
```

---

## 10. API Layer (FastAPI)

### `backend/main.py`

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from backend.config import settings
from backend.db.engines import init_engines, dispose_engines
from backend.services.cache import init_redis, close_redis
from backend.api.routes import query, health, auth, history
from backend.api.middleware.rate_limit import RateLimitMiddleware
from backend.api.websocket.handler import websocket_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_engines()
    await init_redis()
    yield
    # Shutdown
    await dispose_engines()
    await close_redis()

app = FastAPI(
    title="Loan Intelligence Platform",
    version="1.0.0",
    lifespan=lifespan,
)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.api_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.add_middleware(RateLimitMiddleware)

# Routes
app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(query.router, prefix="/api", tags=["query"])
app.include_router(history.router, prefix="/api", tags=["history"])
app.include_router(websocket_router, prefix="/ws")
```

### Main Query Endpoint

```python
# backend/api/routes/query.py
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from backend.models.state import LoanState
from backend.flow.loan_flow import LoanFlow
from backend.api.middleware.auth import get_current_user
from backend.models.auth import User
import asyncio
from backend.config import settings

router = APIRouter()

class QueryRequest(BaseModel):
    prompt: str
    session_id: str

class QueryResponse(BaseModel):
    text: str
    follow_up: str
    widget: dict          # {type, spec, payload}
    insights: list[dict]
    quality_summary: dict
    run_id: str
    duration_ms: int

@router.post("/query", response_model=QueryResponse)
async def execute_query(req: QueryRequest, user: User = Depends(get_current_user)):
    if not req.prompt.strip():
        raise HTTPException(400, "Prompt cannot be empty")
    if len(req.prompt) > 2000:
        raise HTTPException(400, "Prompt too long (max 2000 characters)")

    # Initialize state
    state = LoanState(
        prompt=req.prompt,
        session_id=req.session_id,
        user_id=user.id,
        user_role=user.role,
        branch_id=user.branch_id,
    )

    # Run pipeline with timeout
    flow = LoanFlow()
    try:
        result = await asyncio.wait_for(
            flow.kickoff(inputs={"state": state}),
            timeout=settings.pipeline_timeout_seconds,
        )
    except asyncio.TimeoutError:
        raise HTTPException(504, "Query processing timed out. Try a simpler query.")
    except Exception as e:
        raise HTTPException(500, f"Pipeline error: {str(e)}")

    final_state: LoanState = flow.state
    duration = sum(t["duration_ms"] for t in final_state.agent_timings)

    return QueryResponse(
        text=final_state.response_text,
        follow_up=final_state.follow_up,
        widget={
            "type": final_state.widget_spec.type if final_state.widget_spec else "data_table",
            "spec": final_state.widget_spec.model_dump() if final_state.widget_spec else {},
            "payload": final_state.widget_payload.model_dump() if final_state.widget_payload else {},
        },
        insights=[i.model_dump() for i in final_state.insights],
        quality_summary=final_state.quality_report.model_dump() if final_state.quality_report else {},
        run_id=final_state.run_id,
        duration_ms=duration,
    )
```

### Health Check

```python
# backend/api/routes/health.py
from fastapi import APIRouter
from backend.db.engines import engines
from backend.services.cache import redis_client
from sqlalchemy import text

router = APIRouter()

@router.get("/health")
async def health_check():
    status = {"status": "healthy", "databases": {}, "redis": False}

    for name, engine in engines.items():
        try:
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
                status["databases"][name] = True
        except Exception:
            status["databases"][name] = False
            status["status"] = "degraded"

    try:
        await redis_client.ping()
        status["redis"] = True
    except Exception:
        status["redis"] = False
        status["status"] = "degraded"

    return status
```

### WebSocket for Streaming Progress

```python
# backend/api/websocket/handler.py
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
import json

websocket_router = APIRouter()

class ConnectionManager:
    def __init__(self):
        self.active: dict[str, WebSocket] = {}

    async def connect(self, session_id: str, ws: WebSocket):
        await ws.accept()
        self.active[session_id] = ws

    def disconnect(self, session_id: str):
        self.active.pop(session_id, None)

    async def send_progress(self, session_id: str, agent: str, status: str, step: int, total: int):
        ws = self.active.get(session_id)
        if ws:
            await ws.send_json({
                "type": "progress",
                "agent": agent,
                "status": status,
                "step": step,
                "total": total,
                "percentage": round(step / total * 100),
            })

manager = ConnectionManager()

@websocket_router.websocket("/{session_id}")
async def websocket_endpoint(ws: WebSocket, session_id: str):
    await manager.connect(session_id, ws)
    try:
        while True:
            # Keep connection alive; client sends pings
            data = await ws.receive_text()
            if data == "ping":
                await ws.send_text("pong")
    except WebSocketDisconnect:
        manager.disconnect(session_id)
```

### Authentication

```python
# backend/api/middleware/auth.py
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
from backend.config import settings
from backend.models.auth import User
from backend.db.engines import engines
from sqlalchemy import text

security = HTTPBearer()

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> User:
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        user_id = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")

    # Fetch user from audit_db
    async with engines["audit"].connect() as conn:
        result = await conn.execute(
            text("SELECT id, username, full_name, role, branch_id, is_active FROM users WHERE id = :id"),
            {"id": int(user_id)},
        )
        row = result.fetchone()
        if not row or not row.is_active:
            raise HTTPException(status_code=401, detail="User not found or inactive")

    return User(
        id=row.id,
        username=row.username,
        full_name=row.full_name,
        role=row.role,
        branch_id=row.branch_id,
    )
```

---

## 11. Frontend Dashboard (React)

### Component Architecture

```
App
 |-- MainLayout
      |-- Header (logo, user info, logout)
      |-- Sidebar (nav, history)
      |-- MainContent
           |-- QueryInput (text input + submit)
           |-- ProgressBar (WebSocket-driven)
           |-- WidgetRenderer (dynamic dispatch)
           |    |-- LineChartWidget
           |    |-- BarChartWidget
           |    |-- PieChartWidget
           |    |-- KPICardWidget
           |    |-- DataTableWidget
           |    |-- StackedBarWidget
           |    |-- ScatterWidget
           |    |-- HeatmapWidget
           |-- InsightPanel
           |    |-- InsightCard (x2-4)
           |-- ResponseText (AI summary)
           |-- FollowUpSuggestion
           |-- ErrorDisplay
           |-- EmptyState
```

### Key Frontend Components

**QueryInput.tsx:**
- Text input with keyboard shortcut (Enter to submit, Shift+Enter for newline)
- Character count (max 2000)
- Disabled state during query processing
- Follow-up suggestion chips (clickable)

**WidgetRenderer.tsx:**
```typescript
interface WidgetRendererProps {
    type: string;
    spec: WidgetSpec;
    payload: WidgetPayload;
}

export function WidgetRenderer({ type, spec, payload }: WidgetRendererProps) {
    if (payload.empty) return <EmptyState message={payload.props.emptyState} />;

    const widgets: Record<string, React.ComponentType<any>> = {
        line_chart: LineChartWidget,
        bar_chart: BarChartWidget,
        pie_chart: PieChartWidget,
        kpi_card: KPICardWidget,
        data_table: DataTableWidget,
        stacked_bar: StackedBarWidget,
        scatter: ScatterWidget,
        heatmap: HeatmapWidget,
    };

    const Widget = widgets[type];
    if (!Widget) return <ErrorDisplay message={`Unknown widget type: ${type}`} />;

    return (
        <div className="widget-container">
            <h2>{spec.title}</h2>
            {spec.subtitle && <p className="text-gray-500">{spec.subtitle}</p>}
            <Widget {...payload.props} colorScheme={payload.color_scheme} />
        </div>
    );
}
```

**WebSocket Connection:**
```typescript
// frontend/src/api/websocket.ts
export class PipelineWebSocket {
    private ws: WebSocket | null = null;
    private onProgress: (data: ProgressEvent) => void;

    constructor(sessionId: string, onProgress: (data: ProgressEvent) => void) {
        this.onProgress = onProgress;
        this.ws = new WebSocket(`ws://localhost:8000/ws/${sessionId}`);

        this.ws.onmessage = (event) => {
            const data = JSON.parse(event.data);
            if (data.type === "progress") {
                this.onProgress(data);
            }
        };

        // Ping every 30s to keep alive
        setInterval(() => this.ws?.send("ping"), 30000);
    }

    close() {
        this.ws?.close();
    }
}
```

### Zustand Store

```typescript
// frontend/src/store/queryStore.ts
import { create } from 'zustand';

interface QueryState {
    prompt: string;
    isLoading: boolean;
    result: QueryResponse | null;
    error: string | null;
    progress: { agent: string; percentage: number } | null;
    history: HistoryEntry[];

    setPrompt: (prompt: string) => void;
    submitQuery: (prompt: string, sessionId: string) => Promise<void>;
    clearResult: () => void;
}

export const useQueryStore = create<QueryState>((set, get) => ({
    prompt: '',
    isLoading: false,
    result: null,
    error: null,
    progress: null,
    history: [],

    setPrompt: (prompt) => set({ prompt }),

    submitQuery: async (prompt, sessionId) => {
        set({ isLoading: true, error: null, progress: null });
        try {
            const response = await fetch('/api/query', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${getToken()}`,
                },
                body: JSON.stringify({ prompt, session_id: sessionId }),
            });
            if (!response.ok) {
                const err = await response.json();
                throw new Error(err.detail || 'Query failed');
            }
            const data = await response.json();
            set({
                result: data,
                isLoading: false,
                history: [...get().history, { prompt, result: data, timestamp: new Date() }],
            });
        } catch (e: any) {
            set({ error: e.message, isLoading: false });
        }
    },

    clearResult: () => set({ result: null, error: null }),
}));
```

---

## 12. Widget System

### Widget Type Specifications

| Widget | Min Data | Max Data | Required Props | Best For |
|--------|----------|----------|----------------|----------|
| `line_chart` | 2 rows | 365 rows | data, lines, xKey | Trends over time |
| `bar_chart` | 1 row | 50 rows | data, dataKey, nameKey | Comparisons |
| `stacked_bar` | 1 row | 30 rows | data, bars, nameKey | Multi-metric comparisons |
| `pie_chart` | 2 rows | 8 rows | data, nameKey, valueKey | Distributions |
| `kpi_card` | 1 row | 1 row | cards (1-4) | Summary metrics |
| `data_table` | 1 row | 10000 rows | columns, rows | Detailed data |
| `scatter` | 5 rows | 1000 rows | data, xKey, yKey | Correlations |
| `heatmap` | 4 rows | 500 rows | data, xKey, yKey, valueKey | Two-dim density |

### Color Palette

```typescript
// Semantic colors for insights
const SEVERITY_COLORS = {
    positive: '#10B981',  // Green
    negative: '#EF4444',  // Red
    neutral: '#6B7280',   // Gray
    warning: '#F59E0B',   // Amber
};

// Chart palette (colorblind-friendly)
const CHART_COLORS = [
    '#3B82F6',  // Blue
    '#10B981',  // Emerald
    '#F59E0B',  // Amber
    '#EF4444',  // Red
    '#8B5CF6',  // Violet
    '#EC4899',  // Pink
    '#06B6D4',  // Cyan
    '#84CC16',  // Lime
];
```

---

## 13. Security Implementation

### 13.1 Input Validation

```python
# At API boundary (FastAPI endpoint)
- Prompt: strip whitespace, max 2000 chars, reject if empty
- Session ID: UUID format validation
- JWT: verify signature, check expiry, check user exists and is active

# At each agent boundary
- All inter-agent data is Pydantic-validated (type errors caught automatically)
- SQL params are always passed as separate list, never interpolated
```

### 13.2 SQL Injection Prevention (Defense in Depth)

| Layer | Protection |
|-------|-----------|
| LLM Prompt | Instructs to generate parameterized SQL only |
| SQL Generator | Outputs `$1, $2` placeholders with separate params list |
| SQL Validator | Regex scan for banned patterns (DROP, DELETE, --, etc.) |
| SQL Validator | Statement count check (only single SELECT allowed) |
| DB Executor | Uses `asyncpg`'s prepared statement execution |
| DB Engine | Read-only database user (no INSERT/UPDATE/DELETE permissions) |

### 13.3 RBAC Implementation

```python
# backend/services/rbac.py
from backend.models.auth import User

# Define permissions per role
ROLE_PERMISSIONS: dict[str, dict] = {
    "telecaller": {
        "allowed_dbs": ["leads"],
        "allowed_tables": {"leads": ["leads", "lead_interactions"]},
        "row_filter": {"leads": "assigned_to = :user_id"},
    },
    "loan_officer": {
        "allowed_dbs": ["leads", "operations", "risk"],
        "allowed_tables": {
            "leads": ["leads", "lead_interactions"],
            "operations": ["loan_applications", "disbursements", "operations_metrics"],
            "risk": ["risk_assessments"],
        },
        "row_filter": {
            "operations": "branch_id = :branch_id",
            "risk": "application_id IN (SELECT application_id FROM loan_applications WHERE branch_id = :branch_id)",
        },
    },
    "manager": {
        "allowed_dbs": ["leads", "operations", "risk", "audit"],
        "allowed_tables": {
            "leads": ["leads", "lead_interactions"],
            "operations": ["loan_applications", "disbursements", "operations_metrics"],
            "risk": ["risk_assessments", "defaults", "portfolio_risk"],
            "audit": ["conversations", "pipeline_runs"],
        },
        "row_filter": {
            "operations": "branch_id = :branch_id",
            "risk": "branch_id = :branch_id",
        },
    },
    "auditor": {
        "allowed_dbs": ["leads", "operations", "risk", "audit"],
        "allowed_tables": None,  # All tables
        "row_filter": {},        # No row filters
    },
    "admin": {
        "allowed_dbs": ["leads", "operations", "risk", "audit"],
        "allowed_tables": None,
        "row_filter": {},
    },
}

def check_access(user: User, db: str, tables: list[str]) -> tuple[bool, str]:
    """Returns (allowed: bool, reason: str)"""
    perms = ROLE_PERMISSIONS.get(user.role)
    if not perms:
        return False, f"Unknown role: {user.role}"

    if db not in perms["allowed_dbs"]:
        return False, f"Role '{user.role}' cannot access database '{db}'"

    if perms["allowed_tables"] is not None:
        allowed = perms["allowed_tables"].get(db, [])
        for table in tables:
            if table not in allowed:
                return False, f"Role '{user.role}' cannot access table '{db}.{table}'"

    return True, ""

def get_row_filter(user: User, db: str) -> tuple[str, dict]:
    """Returns (filter_clause, params) to inject into SQL."""
    perms = ROLE_PERMISSIONS.get(user.role, {})
    filter_template = perms.get("row_filter", {}).get(db, "")
    if not filter_template:
        return "", {}

    params = {"user_id": user.id, "branch_id": user.branch_id}
    return filter_template, params
```

### 13.4 Rate Limiting

```python
# backend/api/middleware/rate_limit.py
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse
from backend.services.cache import redis_client
from backend.config import settings
import time

class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith("/api/query"):
            # Extract user from token (simplified)
            token = request.headers.get("Authorization", "").replace("Bearer ", "")
            if token:
                key = f"rate_limit:{token[:16]}"
                current = await redis_client.get(key)
                if current and int(current) >= settings.rate_limit_requests_per_minute:
                    return JSONResponse(
                        {"detail": "Rate limit exceeded. Try again in a minute."},
                        status_code=429,
                    )
                pipe = redis_client.pipeline()
                pipe.incr(key)
                pipe.expire(key, 60)
                await pipe.execute()

        return await call_next(request)
```

---

## 14. Error Handling & Edge Cases

### 14.1 Error Types & Recovery

| Error | Agent | Recovery Strategy |
|-------|-------|-------------------|
| LLM returns invalid JSON | NLU, Planner, SQL Gen, Insight, Response | Retry once with stricter prompt; if still fails, return error to user |
| LLM timeout | Any LLM agent | Retry once; if still fails, abort pipeline |
| Token budget exceeded | Any LLM agent | Stop LLM calls, use deterministic fallbacks for remaining steps |
| SQL validation failure | Validator | Skip that subquery, continue with others; if all fail, return error |
| DB connection error | Executor | Retry once; if persistent, skip that DB's queries |
| DB query timeout | Executor | Return partial results from other DBs |
| Empty result set | Executor | Continue pipeline; Data Quality marks as "empty" |
| All results empty | Quality | Pipeline continues to produce empty-state widget |
| RBAC violation | Validator | Reject query, log security event, return 403-style error message |
| Rate limit exceeded | Middleware | Return 429 before pipeline starts |
| Pipeline timeout | Flow | Cancel all in-flight operations, return timeout error |
| Invalid prompt | API | Return 400 before pipeline starts |

### 14.2 Retry Policy

```python
# backend/services/llm.py
import asyncio
from anthropic import AsyncAnthropic, APITimeoutError, RateLimitError

MAX_RETRIES = 2
RETRY_DELAYS = [1, 3]  # seconds

async def call_llm(system_prompt: str, user_prompt: str, **kwargs) -> dict:
    client = AsyncAnthropic()
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = await asyncio.wait_for(
                client.messages.create(
                    model=kwargs.get("model", "claude-sonnet-4-20250514"),
                    max_tokens=kwargs.get("max_tokens", 4096),
                    temperature=kwargs.get("temperature", 0.0),
                    system=system_prompt,
                    messages=[{"role": "user", "content": user_prompt}],
                ),
                timeout=60,
            )
            return response
        except (APITimeoutError, RateLimitError) as e:
            if attempt < MAX_RETRIES:
                await asyncio.sleep(RETRY_DELAYS[attempt])
                continue
            raise
        except Exception:
            raise
```

### 14.3 Comprehensive Edge Cases

**User Input Edge Cases:**
- Empty string: Reject at API layer (400)
- Only whitespace: Reject at API layer (400)
- Very long prompt (>2000 chars): Reject at API layer (400)
- Non-English text: NLU attempts parsing; if confidence < 0.3, return "unsupported language" message
- SQL injection in prompt text ("'; DROP TABLE--"): NLU treats as plain text; Validator catches in generated SQL
- Prompt with only pronouns ("show me those"): Context agent resolves from history; if no history, return clarification request

**Data Edge Cases:**
- Division by zero in derived metrics: NULLIF guards in SQL
- Negative values where unexpected: Data Quality flags as consistency issue
- Extremely large numbers (overflow): Python handles arbitrary precision; format with abbreviations in Data Mapper
- Date in far future or past: Data Quality flags; if temporal filter is wrong, NLU may have misinterpreted
- Null-heavy columns (>90% null): Data Quality reports; Insight mentions data sparsity
- Duplicate rows: Normalizer deduplicates if exact match
- Mixed date formats: Normalizer standardizes to ISO 8601

**Infrastructure Edge Cases:**
- Redis down: Queries still work (cache miss path); schema queries hit DB directly; log warning
- One DB down, others up: Execute available queries; partial results shown with warning
- All DBs down: Health check returns "unhealthy"; API returns 503
- LLM API down: Return error after retries; suggest user try again later

---

## 15. Caching Strategy

### Cache Keys & TTLs

| Key Pattern | TTL | Contents |
|-------------|-----|----------|
| `schema:{db}:{table}` | 1 hour | Column metadata JSON |
| `schema:{db}:{table}:rowcount` | 1 hour | Approximate row count |
| `query:{md5_hash}` | 5 min | Query result JSON |
| `rate_limit:{token_prefix}` | 1 min | Request count |

### Cache Implementation

```python
# backend/services/cache.py
import redis.asyncio as redis
import json
import hashlib
from backend.config import settings

redis_client: redis.Redis | None = None

async def init_redis():
    global redis_client
    redis_client = redis.from_url(settings.redis_url, decode_responses=True)

async def close_redis():
    if redis_client:
        await redis_client.close()

async def cache_get(key: str) -> dict | None:
    if not redis_client:
        return None
    try:
        data = await redis_client.get(key)
        return json.loads(data) if data else None
    except Exception:
        return None  # Cache miss on error

async def cache_set(key: str, value: dict, ttl: int = None):
    if not redis_client:
        return
    try:
        ttl = ttl or settings.cache_ttl_seconds
        await redis_client.set(key, json.dumps(value, default=str), ex=ttl)
    except Exception:
        pass  # Silent fail on cache write

def query_cache_key(sql: str, params: list) -> str:
    raw = f"{sql}:{json.dumps(params, default=str)}"
    return f"query:{hashlib.md5(raw.encode()).hexdigest()}"
```

### Cache Invalidation

- Schema cache: TTL-based only (1 hour). No active invalidation needed for this use case.
- Query cache: TTL-based (5 min). Short enough that stale data is acceptable for analytics.
- Manual bust: Admin endpoint `POST /api/cache/clear` (requires admin role) clears all keys.

---

## 16. Observability & Logging

### Structured Logging

```python
# backend/__init__.py (configure once at import)
import structlog

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer()  # Use JSONRenderer in production
    ],
    wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
)
```

### Metrics to Track

| Metric | Source | Alert Threshold |
|--------|--------|-----------------|
| Pipeline P95 latency | agent_timings | > 30s |
| Pipeline error rate | pipeline_runs.status='failed' | > 5% in 5 min |
| LLM token usage per query | state.total_tokens | > 40k (approaching budget) |
| DB query P95 latency | agent_steps where agent='executor' | > 10s |
| Cache hit rate | executor from_cache counts | < 20% (cache not effective) |
| SQL validation rejections | security_events | Any in 1 min |
| Rate limit hits | 429 responses | > 10/min (user being throttled) |
| DB connection pool usage | pool stats | > 80% capacity |

### Log Format

Every log entry includes: `timestamp`, `level`, `run_id`, `session_id`, `user_id`, `agent`, `message`, and optional structured `data`.

Example:
```json
{
    "timestamp": "2025-12-15T10:30:45.123Z",
    "level": "info",
    "run_id": "abc-123",
    "session_id": "sess-456",
    "user_id": 7,
    "agent": "executor",
    "message": "query_executed",
    "data": {"db": "operations", "duration_ms": 45, "rows": 120, "from_cache": false}
}
```

---

## 17. Testing Strategy

### Unit Tests

- **NLU Agent:** Test with 20+ prompt variations, verify correct intent/entity extraction
- **SQL Validator:** Test all banned patterns, verify RBAC for each role, test row filter injection
- **Widget Selector:** Test every intent/data-shape combination from the selection matrix
- **Data Quality:** Test null detection, outlier detection, consistency checks
- **Data Mapper:** Test each widget type's prop generation

### Integration Tests

- **Full Pipeline:** Mock LLM responses, run complete pipeline, verify final output structure
- **DB Executor:** Use test databases with known seed data, verify query results
- **Cache:** Verify cache hit/miss behavior, TTL expiration

### Test Fixtures

```python
# tests/conftest.py
import pytest
import asyncio
from unittest.mock import AsyncMock

@pytest.fixture
def mock_llm():
    """Mock LLM that returns predetermined responses."""
    mock = AsyncMock()
    mock.return_value = MockResponse(
        content=[MockContent(text='{"intent": "trend", "entities": []}')],
        usage=MockUsage(input_tokens=100, output_tokens=200),
    )
    return mock

@pytest.fixture
def sample_state():
    """Pre-populated LoanState for testing intermediate agents."""
    return LoanState(
        prompt="Show me disbursement trends for Q4 2025",
        session_id="test-session",
        user_id=1,
        user_role="manager",
        branch_id=1,
    )
```

### Seed Data

Create seed scripts that populate each database with realistic test data:
- **leads_db:** 500 leads across 5 sources and 5 product types, spanning 12 months
- **operations_db:** 300 applications (200 approved, 60 rejected, 40 pending), 200 disbursements
- **risk_db:** 300 risk assessments, 20 defaults, 12 portfolio snapshots
- **audit_db:** 5 test users (one per role), 50 conversation turns

---

## 18. Deployment

### Local Development

```bash
# 1. Start infrastructure
docker compose up -d

# 2. Create Python environment
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows
pip install -e ".[dev]"

# 3. Copy environment
cp .env.example .env
# Edit .env with your ANTHROPIC_API_KEY

# 4. Run migrations
alembic upgrade head

# 5. Seed data
python -m backend.db.seeds.seed_leads
python -m backend.db.seeds.seed_operations
python -m backend.db.seeds.seed_risk

# 6. Start backend
uvicorn backend.main:app --reload --port 8000

# 7. Start frontend (separate terminal)
cd frontend
npm install
npm run dev
```

### Production (Docker)

```dockerfile
# Dockerfile.backend
FROM python:3.11-slim
WORKDIR /app
COPY pyproject.toml .
RUN pip install --no-cache-dir .
COPY backend/ backend/
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
```

```dockerfile
# Dockerfile.frontend
FROM node:20-alpine AS build
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
```

Add to `docker-compose.yml` for production:
```yaml
  backend:
    build:
      context: .
      dockerfile: Dockerfile.backend
    env_file: .env
    ports:
      - "8000:8000"
    depends_on:
      leads-db: { condition: service_healthy }
      operations-db: { condition: service_healthy }
      risk-db: { condition: service_healthy }
      audit-db: { condition: service_healthy }
      redis: { condition: service_healthy }

  frontend:
    build:
      context: .
      dockerfile: Dockerfile.frontend
    ports:
      - "80:80"
    depends_on:
      - backend
```

---

## 19. Build Order & Implementation Sequence

This is the recommended order for an AI agent building this project from scratch. Each phase builds on the previous one.

### Phase 1: Foundation (Infrastructure + Config)
1. Create `pyproject.toml` with all dependencies
2. Create `docker-compose.yml`
3. Create `.env.example` and `backend/config.py`
4. Start Docker services, verify connectivity
5. Create `backend/db/engines.py` and test DB connections
6. Create `backend/services/cache.py` and test Redis connection

### Phase 2: Database Layer
7. Create Alembic config and all 4 migration scripts
8. Run migrations on all 4 databases
9. Create seed data scripts
10. Run seed scripts, verify data

### Phase 3: Models
11. Create all Pydantic models in `backend/models/`
12. Create `LoanState` with all fields

### Phase 4: Services
13. Create `backend/services/llm.py` (LLM client with retry)
14. Create `backend/services/schema_registry.py` (term mappings + introspection)
15. Create `backend/services/sql_sanitizer.py` (banned patterns)
16. Create `backend/services/rbac.py` (role permissions)

### Phase 5: Agents (in pipeline order)
17. Create `backend/agents/base.py` (base agent class)
18. Create Agent 01: NLU + system prompt
19. Create Agent 02: Context Enrichment
20. Create Agent 03: Schema Registry
21. Create Agent 04: Query Planner + system prompt
22. Create Agent 05: SQL Generator + system prompt
23. Create Agent 06: Query Validator
24. Create Agent 07: DB Executor
25. Create Agent 08: Data Quality
26. Create Agent 09: Normalizer
27. Create Agent 10: Insight Generator + system prompt
28. Create Agent 11: Widget Selector
29. Create Agent 12: Data Mapper
30. Create Agent 13: Render Prep
31. Create Agent 14: Audit Logger
32. Create Agent 15: Response Composer + system prompt

### Phase 6: Flow Orchestration
33. Create `backend/flow/loan_flow.py` (CrewAI Flow)
34. Test full pipeline with a sample prompt

### Phase 7: API Layer
35. Create `backend/main.py` (FastAPI app)
36. Create auth middleware + login endpoint
37. Create query endpoint
38. Create health check endpoint
39. Create WebSocket handler
40. Create rate limiting middleware

### Phase 8: Frontend
41. Scaffold React + Vite + TypeScript + Tailwind project
42. Create API client and React Query hooks
43. Create Zustand store
44. Create layout components (Header, Sidebar, MainLayout)
45. Create QueryInput component
46. Create all widget components (8 total)
47. Create WidgetRenderer (dynamic dispatch)
48. Create InsightPanel + InsightCard
49. Create WebSocket progress handler
50. Create error/empty state components

### Phase 9: Testing
51. Write unit tests for critical agents (NLU, Validator, Widget Selector)
52. Write integration test for full pipeline
53. Write API endpoint tests

### Phase 10: Polish
54. Add loading states and animations to frontend
55. Add responsive design
56. Review and harden security
57. Load test with concurrent queries
58. Create production Docker configuration

---

## Appendix A: Sample Prompts & Expected Behavior

| Prompt | Intent | DB(s) Hit | Widget | Key Notes |
|--------|--------|-----------|--------|-----------|
| "Show disbursement trends for Q4 2025" | trend | operations | line_chart | Temporal: Q4 2025 |
| "Top 10 branches by loan amount" | ranking | operations | bar_chart | Limit: 10, sort desc |
| "Compare approval rates across product types" | comparison | operations | bar_chart | Group by product_type |
| "What is our current NPA rate?" | kpi | risk | kpi_card | Single metric |
| "Show me lead conversion funnel" | distribution | leads | pie_chart / stacked_bar | Status distribution |
| "List all defaulted loans over 10 lakhs" | detail | risk | data_table | Filter: amount > 1000000 |
| "How does credit score correlate with defaults?" | comparison | risk | scatter | Two metrics |
| "Monthly performance dashboard" | summary | operations, risk | kpi_card | Multi-DB, aggregated |
| "Break it down by branch" (follow-up) | comparison | (from context) | bar_chart | Context resolution |
| "Show me more details" (follow-up) | detail | (from context) | data_table | Context: expand previous |

## Appendix B: LLM System Prompt Templates

All system prompts should follow this structure:

```
You are the {AGENT_NAME} agent in the Loan Intelligence Platform pipeline.

## Your Role
{One sentence description}

## Input
You will receive: {describe input format}

## Output
You must return ONLY valid JSON matching this exact schema:
{JSON schema}

## Rules
1. {Rule 1}
2. {Rule 2}
...

## Examples
Input: {example input}
Output: {example output}

## Edge Cases
- {Edge case 1}: {How to handle}
- {Edge case 2}: {How to handle}
```

## Appendix C: Database User Setup (Read-Only)

For production, create a read-only PostgreSQL user for the application:

```sql
-- Run on each database
CREATE ROLE loan_reader WITH LOGIN PASSWORD 'read_only_password';
GRANT CONNECT ON DATABASE leads_db TO loan_reader;
GRANT USAGE ON SCHEMA public TO loan_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO loan_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO loan_reader;
```

The application should use `loan_reader` for all query execution. Only the audit logger needs write access (to `audit_db` only), using the `loan_user` credentials for that specific engine.
