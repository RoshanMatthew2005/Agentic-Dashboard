# Backend Handover Document

**Project:** Loan Intelligence Platform — Multi-Agent NL-to-Dashboard Pipeline
**Stack:** Python 3.11, CrewAI Flows, FastAPI, asyncpg, SQLAlchemy async, Redis, Pydantic v2, Anthropic + OpenAI SDKs, structlog
**Status:** Backend complete (Days 1–15 + hardening + accuracy refinements)

---

## 1. What this backend does

A user types a natural-language question (e.g. *"Show disbursements by branch for 2025"*). A 15-agent pipeline orchestrated by CrewAI Flows resolves the intent, plans + generates safe parameterised SQL, executes it across 4 PostgreSQL databases under RBAC, normalises the data, picks a widget, generates insights, and returns a `QueryResponse` (text + widget spec/payload + insight cards) to the frontend. Every run is audited.

---

## 2. Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.11 (CrewAI is incompatible with 3.12+) |
| Orchestration | CrewAI Flows (`@start` / `@listen` chain) |
| Web | FastAPI + Uvicorn |
| DB | PostgreSQL 16 ×4 (leads, operations, risk, audit) |
| Cache | Redis 7 |
| ORM / driver | SQLAlchemy 2 async + asyncpg (raw asyncpg for agents) |
| Migrations | Alembic (multi-root, `-x db=<name>`) |
| LLM | Anthropic Claude or OpenAI GPT (auto-detect via env) |
| Auth | JWT (PyJWT) + bcrypt password hashing |
| Logging | structlog (Console in dev, JSON in prod) |
| Models | Pydantic v2 (`model_validate`, `model_dump`) |

---

## 3. Directory layout

```
backend/
├── __init__.py            # structlog config (Console/JSON renderer)
├── config.py              # pydantic-settings, .env loader, LLM provider auto-detect
├── main.py                # FastAPI app + lifespan (init/dispose engines + Redis)
├── agents/                # 15 agents (a01_nlu .. a15_response) + base.py
├── prompts/               # 8 system prompts (.txt) loaded by BaseAgent
├── services/              # llm, schema_registry, sql_sanitizer, sql_explain, rbac, cache, widget_preference
├── models/                # Pydantic models for every pipeline stage + LoanState
├── db/                    # engines, session factory, seeds (leads/operations/risk/audit)
├── flow/                  # loan_flow (CrewAI Flow), error_handler, mismatch_guard, pipeline_trace
└── api/
    ├── routes/            # auth, query, history, health, usage
    ├── middleware/        # auth (JWT), rate_limit (Redis), cors
    └── websocket/         # progress events (15-step pipeline updates)
```

---

## 4. Databases

Four isolated PostgreSQL DBs (1 logical owner each — see `docs/DATABASE_SCHEMAS.md`):

| DB | Tables | Purpose |
|---|---|---|
| `leads_db` | `leads`, `lead_interactions` | Top of funnel — pre-application |
| `operations_db` | `loan_applications`, `operations_metrics`, `disbursements` | Live applications + disbursements |
| `risk_db` | `risk_assessments`, `defaults`, `portfolio_risk` | Credit risk + NPA snapshots |
| `audit_db` | `users`, `conversations`, `pipeline_runs`, `agent_steps`, `security_events` | Auth + per-run audit |

- All migrations are `down_revision=None` (multi-root); apply per DB with `alembic -x db=<name> upgrade <rev>`.
- Seeds total ~2,682 rows across 13 tables; cross-DB IDs are aligned (leads → applications → risk).
- Bcrypt-hashed passwords are written at seed time. 5 demo users: `telecaller1`, `loan_officer1`, `manager1`, `auditor1`, `admin1` (password `password123`).

---

## 5. The 15-agent pipeline

Orchestrated by `backend/flow/loan_flow.py` (`LoanFlow(Flow[LoanState])`). All agents share `LoanState` (Pydantic).

| # | Agent | File | Type | Role |
|---|---|---|---|---|
| 01 | NLU | `a01_nlu.py` | LLM | Parse prompt → `NLUOutput` (intent, entities, temporal, filters, confidence, preferred_widget) |
| 02 | Context | `a02_context.py` | Hybrid | Pronoun/ellipsis/temporal inheritance from audit history; role auto-filters; metric aliases; merges entities from prior turns when chips are clicked |
| 03 | Schema | `a03_schema.py` | Pass-through | No-op (merged into Agent 04) |
| 04 | Schema+Planner | `a04_planner.py` | LLM | **Combined Agent 03+04** — single LLM call resolves entities to tables AND emits `QueryExecutionPlan` |
| 05 | SQL Generator | `a05_sql_gen.py` | LLM | Per-subquery parameterised SQL (`$N`); EXPLAIN pre-check + 1 self-correction retry; intent-aware fallbacks |
| 06 | SQL Validator | `a06_validator.py` | Plain | 7-step gate: banned-pattern scan → structure → param count → RBAC → row-filter inject → LIMIT inject → re-validate |
| 07 | DB Executor | `a07_executor.py` | Plain | Per-DB asyncpg connect; parallel execution by `parallel_group`; Redis cache (db-keyed); 30s timeouts; Decimal/date serialisation |
| 08 | Data Quality | `a08_quality.py` | Plain | Null counts, IQR outliers, median/mode imputation, consistency checks, quality grade (excellent/good/fair/poor/empty) |
| 09 | Normalizer | `a09_normalizer.py` | Plain | Apply merge strategy (none/join/union/concat); type inference (currency/percentage/date/number); intent-based sort; `DataMetadata` |
| 10 | Insight | `a10_insight.py` | LLM | Up to 4 `InsightCard`s with severity + delta; programmatic fallback |
| 11 | Widget Selector | `a11_widget_select.py` | Plain | Deterministic selection across 8 types (line/bar/stacked/pie/kpi/table/scatter/heatmap); honours user-preferred widget |
| 12 | Data Mapper | `a12_data_mapper.py` | Plain | Reshape rows into widget-specific `props` (KPI cards, chart series, table rows); Indian currency Cr/L/K; gradient color schemes |
| 13 | Render Prep | `a13_render_prep.py` | Plain | Validate required props per widget type; fallback to `data_table`; quality-warning banner |
| 14 | Response | `a15_response.py` | LLM | Compose `text` + `follow_up`; programmatic fallback |
| 15 | Audit | `a14_audit.py` | Plain | Awaited write to audit_db: `pipeline_runs` + `agent_steps` + `conversations` (full widget JSONB for replay) + `security_events` |

**Agent 16 (Feedback Loop)** = the conversation-history path inside Agent 02 (no separate file).

The flow runs 01 → 02 → 03 → 04 → 05 → 06 → 07 → 08 → 09 → 10 → 11 → 12 → 13 → **15 (response)** → **14 (audit, awaited)**. Audit was moved to step 15 so `response_text` is populated before being persisted.

---

## 6. Services

| File | Purpose |
|---|---|
| `services/llm.py` | Provider-agnostic async LLM client (Anthropic + OpenAI), retry with jitter, GPT-5/o-series param handling (`max_completion_tokens`), graceful client shutdown |
| `services/schema_registry.py` | Live column metadata via `information_schema`, Redis-cached per `(db, table)`, `JOIN_HINTS`, canonical `db` key normalisation |
| `services/sql_sanitizer.py` | 18 banned regex patterns (DROP/DELETE/INSERT/UPDATE/ALTER/UNION/comments/system catalogs/multi-statement), structure check, param-count check |
| `services/sql_explain.py` | `EXPLAIN (FORMAT JSON)` pre-validation for SQL generator |
| `services/rbac.py` | 5-role matrix (telecaller/loan_officer/manager/auditor/admin), table-aware row filters with `:param` style, `branch_id=None` guard |
| `services/cache.py` | Redis client lifecycle, `query_cache_key(sql, params, db)` MD5 hash (db-keyed to prevent cross-DB poisoning) |
| `services/widget_preference.py` | Normalise/validate user-stated widget hints from prompt or NLU |

---

## 7. Pydantic models

22 models grouped by stage in `backend/models/`:

- **NLU**: `TemporalReference`, `NLUOutput`, `EnrichedContext`
- **Query plan**: `TableSchema`, `SchemaInfo`, `SubquerySpec`, `QueryExecutionPlan`
- **SQL**: `GeneratedQuery`, `ValidatedQuery`, `QueryResult`
- **Quality**: `ColumnQuality`, `ConsistencyIssue`, `DataQualityReport`, `ColumnMeta`, `DataMetadata`
- **Widget/Insight**: `WidgetSpec`, `WidgetPayload`, `InsightCard`
- **Auth/API**: `User`, `QueryRequest`, `QueryResponse`, `TraceQueryResponse`
- **State**: `LoanState` — central pipeline state (run_id, all agent outputs, agent_timings, total_tokens, errors)

---

## 8. Prompts

8 system prompts in `backend/prompts/` (loaded once per agent via `BaseAgent`):

| File | Used by |
|---|---|
| `nlu_system.txt` | Agent 01 — 7 intents, entity extraction table, temporal patterns, filter rules, confidence bands, distinct→distribution edge case |
| `context_system.txt` | Agent 02 — 5 resolution rules, applied_rules legend |
| `schema_planner_system.txt` | Agent 04 — combined schema resolution + plan generation (single LLM call) |
| `schema_system.txt` | Standalone reference for older Agent 03 path |
| `planner_system.txt` | Reference for plan-only formatting |
| `sql_gen_system.txt` | Agent 05 — `$N` rules, COALESCE/DATE_TRUNC/NULLIF, 6 worked examples |
| `insight_system.txt` | Agent 10 — severity mapping with domain context (risk vs growth), intent-specific focus |
| `response_system.txt` | Agent 15 — widget-type phrasing, follow-up question, no-hallucination rule |

---

## 9. Flow & error handling

- `flow/loan_flow.py` — `LoanFlow` class with all 15 `@start`/`@listen` steps, `_run_agent()` wrapper for timing/error capture, WebSocket progress events (`running`/`completed`/`failed`) per step.
- `flow/error_handler.py` — `classify_pipeline_result()` returns `success | partial | empty_result | failed | security_block`; `format_error_response()` builds the JSON payload.
- `flow/mismatch_guard.py` — Detects intent-vs-result mismatch (e.g. ranking returned only `COUNT(*) AS total`) and lets Agent 15 produce honest copy.
- `flow/pipeline_trace.py` — Debug runner that prints full LoanState before/after each agent and writes a markdown trace to `docs/pipeline_traces/`.

---

## 10. API layer

| Endpoint | Auth | Purpose |
|---|---|---|
| `POST /api/auth/login` | none | Username + password → JWT (1h, role-claimed) |
| `POST /api/query` | JWT | Run pipeline, return `QueryResponse` (timeout 504, validation 400) |
| `POST /api/query/trace` | JWT | Same as above + writes trace markdown file path in response |
| `GET /api/health` | none | Per-DB `SELECT 1` + Redis ping; always HTTP 200 with `status: healthy|degraded` |
| `GET /api/history` | JWT | User-scoped conversation rows for a session_id |
| `GET /api/history/sessions` | JWT | Distinct sessions with `first_prompt`, `turn_count`, `last_activity_at` |
| `GET /api/usage/tokens` | admin/auditor | SUM `pipeline_runs.total_tokens` (from Agent 14) |
| `WS /ws/{session_id}` | none (session-keyed) | Pipeline progress events; ping/pong keepalive |

**Middleware:**
- `middleware/auth.py` — `HTTPBearer` → JWT decode → fetch active user from audit_db
- `middleware/rate_limit.py` — Redis fixed-window counter, per-JWT-`sub` (or per-IP fallback); skips `/api/health` and `/api/auth/login`; graceful Redis-down behaviour
- `middleware/cors.py` — `add_cors_middleware(app)` reads origins from settings

---

## 11. Build timeline (Days 1–15 + hardening)

| Days | Theme | Deliverables |
|---|---|---|
| 1 | Infra | pyproject, Docker compose (4 PG + Redis), `.env`, structlog, settings |
| 2 | DB layer | Async engines, session factory, Redis cache wrapper, Alembic multi-DB |
| 3 | Migrations | 4 migrations, 13 tables, 37 indexes, FK-safe ordering |
| 4 | Seeds | ~2,682 rows; cross-DB ID alignment; bcrypt users |
| 5 | Models | All 22 Pydantic models + `LoanState` |
| 6 | Services | LLM client (dual-provider), schema registry, SQL sanitizer, RBAC |
| 7 | Agents 01–02 | NLU + Context (hybrid LLM/programmatic) |
| 8 | Agents 03–05 | Schema, Planner, SQL Generator |
| 9 | Agents 06–07 | Validator (7-step), Executor (parallel + cache) |
| 10 | Agents 08–10 | Quality, Normalizer, Insight |
| 11 | Agents 11–13 | Widget Selector, Data Mapper, Render Prep |
| 12 | Agents 14–15 | Audit, Response |
| 13 | Flow | CrewAI `LoanFlow`, error_handler, end-to-end test |
| 14 | API | FastAPI app, JWT auth, query/health/auth routes, WebSocket |
| 15 | Polish | WebSocket progress wired to flow, Redis rate limiter, CORS module, history endpoints |
| Post-15 | Hardening | 40+ bug fixes (security, LLM robustness, schema, context, validator, normalizer, widget); mismatch_guard; SQL EXPLAIN check; Agent 03+04 merge; conversation widget replay |
| Refinement | Accuracy | Dynamic LLM-driven schema (replaced static `TERM_COLUMN_MAP`), GPT-5/o-series compatibility, 100-prompt benchmark plan |

Full per-task detail lives in `docs/tasks/DAY_*_TASKS.md` and the change log in `CLAUDE.md`.

---

## 12. Notable hardening fixes

A non-exhaustive list of the most impactful post-Day-15 fixes:

- **Security:** Blocked UNION ALL injection; removed broken cross-DB row-filter subquery; `branch_id=None` guard; table-aware row filters.
- **LLM robustness:** Guarded OpenAI `content=None` and Anthropic empty `content[]`; markdown extraction from prose; retry jitter; GPT-5/o-series use `max_completion_tokens` and omit `temperature`.
- **Schema/Planner merge:** Agent 03 + Agent 04 combined into a single LLM call (`schema_planner_system.txt`), saving ~1–2s per query.
- **Context:** LLM path no longer discards resolved filters; chip-text matching merges entities from history; word-boundary regex prevents false-positive pronoun detection.
- **Flow:** Audit moved to step 15 (after response); awaited so `/api/query` returns only after audit row is committed.
- **Executor:** Param coercion retry on `DataError`; cache key now includes `db` to prevent cross-DB poisoning.
- **Normalizer:** `_COUNT_HINTS` set prevents `disbursement_count` from being typed as currency; `disbursed_at` exact-match priority over substring hints; query_plan group_by now considered when context group_by is missing.
- **Widget/Insight:** Single LLM-returned InsightCard dict no longer dropped; KPI shape rule guarded for `row_count <= 4`.
- **Middleware:** Atomic `INCR`-first rate limit pattern; CORS preflight skipped.

---

## 13. Testing

| Suite | What it covers |
|---|---|
| `tests/test_pipeline_edge_cases.py` | 161 unit tests across services + Agents 06–10 (mocked LLM/DB) — runs in ~1.3s |
| `tests/test_pipeline_agents_01_15_io_markdown.py` | Integration test that dumps full INPUT/OUTPUT per agent into `docs/PIPELINE_AGENTS_01_15_IO.md` |
| `scripts/test_connections.py` | Live connectivity check (4 PG + Redis) |
| `scripts/test_pipeline.py` | CLI runner for Agents 01–10 with structured INPUT/OUTPUT, custom prompt mode |
| `scripts/test_full_pipeline.py` | All 15 agents, 3 functional + 5 edge-case scenarios |
| `scripts/test_api.py` | End-to-end API tests: health, all 5 logins, query, WebSocket progress, history (incl. session replay) |
| `scripts/run_report.py` | 12-prompt benchmark → `docs/PIPELINE_REPORT.md` |

---

## 14. How to run

```powershell
# 1. Bring up infra
docker compose -f .\docker-compose.yml up --build -d

# 2. Python 3.11 venv
py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 3. Migrate (each DB independently)
alembic -x db=leads      upgrade 001
alembic -x db=operations upgrade 002
alembic -x db=risk       upgrade 003
alembic -x db=audit      upgrade 004

# 4. Seed (sequential — operations reads leads, risk reads operations)
python -m backend.db.seeds.seed_leads
python -m backend.db.seeds.seed_operations
python -m backend.db.seeds.seed_risk
python -m backend.db.seeds.seed_audit

# 5. Verify
python scripts\test_connections.py     # expect 5/5 passed

# 6. Run the API
uvicorn backend.main:app --reload --port 8000
```

Required env (see `.env.example`):
- One of `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` (Anthropic preferred if both set)
- `LLM_MODEL` (default `gpt-5.4-nano`)
- `JWT_SECRET`
- DB URLs + Redis URL

---

## 15. Reference docs

| Doc | What |
|---|---|
| `docs/MASTER_DOCUMENT.md` | Full architecture spec — agents, schemas, API, security, deployment |
| `docs/IMPLEMENTATION_PLAN.md` | 4-week day-by-day plan |
| `docs/AGENTS_REFERENCE.md` | Per-agent input/output reference |
| `docs/DATABASE_SCHEMAS.md` | Full DDL for all 4 DBs |
| `docs/PIPELINE_AGENT_INPUT_OUTPUT.md` | Per-agent LoanState field reference + verbatim test output |
| `docs/PIPELINE_TEST_REPORT.md` | 161-test edge-case report |
| `docs/PROMPT_BENCHMARK_100.md` | 100 schema-grounded NL prompts (5 tiers) |
| `docs/ACCURACY_REFINEMENT_PLAN.md` | Post-MVP 1-week accuracy plan |
| `docs/tasks/DAY_*_TASKS.md` | Per-day task breakdowns (acceptance criteria, code snippets) |
| `CLAUDE.md` | Authoritative change log (every backend change is logged here) |

---

## 16. Open follow-ups

- Day 16+ frontend work is a separate stream (`frontend/` is built and shipping).
- Accuracy refinement plan (`docs/ACCURACY_REFINEMENT_PLAN.md`) — 7-day benchmark + targeted fixes against the 100-prompt suite.
- No outstanding backend bugs known to be blocking; security/LLM/schema hardening waves are complete.
