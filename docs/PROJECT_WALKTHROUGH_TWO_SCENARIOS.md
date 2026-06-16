# Understand the whole project in plain language (two strolls through the codebase)

This guide tells two **stories** about the same loan-analytics product. Each story walks file-by-file so you can picture **what every main file is doing** and **what each named building block (function or class) is for**, without diving into programming syntax.

**How this relates to “every file”**

- The stories cover **every file that builds or runs** the app: backend Python, frontend TypeScript/React, scripts, tests, migrations, Docker, prompts, root config, and documentation that humans read to operate the system.
- **Excluded on purpose** (noise, not product logic): `venv/`, `.venv/`, `node_modules/`, `__pycache__/`, editor-only folders, secrets (`.env`), large auto-generated JSON dumps under `benchmark_prompt_results/` (those files **appear** when you run the benchmark script; the script itself is explained).
- **`README.md`** and **`CLAUDE.md`** at the repo root are your “front door” and “running lab notebook”; they are referenced in Scenario 2.

---

## Scenario 1 — “Priya asks a question in the live app”

Priya is a **manager**. She opens the web dashboard, logs in, types a question about loans, and sees a chart, a short AI explanation, and follow-up ideas. Below is that journey in order, with **every file** she indirectly touches.

### 1. She opens the website (browser loads the React app)

| File | What it is (plain English) | Building blocks (plain English) |
|------|---------------------------|----------------------------------|
| `frontend/index.html` | The single empty page shell the browser loads first. | *(No functions—just the mount point.)* |
| `frontend/src/main.tsx` | Wires React to the page and wraps the app in the data-fetching toolkit. | *Startup only—no named helpers.* |
| `frontend/src/queryClient.ts` | Shared settings for caching and retries when the UI talks to the server. | `queryClient` — the singleton “traffic controller” for background refresh rules. |
| `frontend/src/App.tsx` | Decides whether you see Login or the main dashboard based on login state. | `App` — the small traffic cop for screens. |

### 2. She sees the Login screen and signs in

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `frontend/src/pages/LoginPage.tsx` | The username/password screen with demo shortcuts. | `LoginPage` — whole screen logic; `Stat` — tiny statistic line in the hero area. |
| `frontend/src/api/client.ts` | The phone line to the backend: attach password token, parse errors nicely. | `ApiError` — “the server refused politely” wrapped as an error message; `setToken` / `getToken` — remember/forgot login ticket; `formatDetail` — turn messy server messages into readable sentences; `request` — generic “send this message and read the reply”; `login` — “hand username/password over”; `submitQuery` — “send a natural-language question”; `submitQueryTrace` — same but ask for debug diary; `fetchHistory` / `fetchHistorySessions` — pull past chats; `fetchHealth` — ping “are databases awake?”. |
| `frontend/src/api/queries.ts` | Hooks so screens can say “fetch login” or “run query” in one line with loading states. | `queryKeys` — labels drawers for cached answers; `useLogin`, `useSubmitQuery`, `useSubmitQueryTrace`, `useQueryHistory`, `useHistorySessions`, `useHealth` — each bundles “call server + loading + errors”. |
| `frontend/src/store/authStore.ts` | Remembers login across refreshes using browser storage. | `decodeJwtPayload` — peel open the unreadable token to read role; `useAuthStore` — the memory box for “who am I and my token?”. |
| `frontend/src/types/api.ts` | Dictionary shapes the UI expects from the server (login response, query response, health, etc.). | Types only—think of them as forms the server fills in. |
| `frontend/src/navigation.ts` | Names the two main areas: chat vs history. | `AppPage` type only. |

### 3. The server receives “log me in”

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `backend/main.py` | The API’s front door: start connections on boot, register routes, shut down cleanly. | `lifespan` — “morning checklist (connect DB/redis) / evening checklist (disconnect)”. |
| `backend/config.py` | All knobs in one place: database URLs, model name, timeouts, JWT secret placeholders. | `Settings` — the single booklet of configuration values loaded from env. |
| `backend/api/middleware/cors.py` | Allows the browser dashboard to talk to the API safely. | `add_cors_middleware` — “which websites may call our API?” |
| `backend/api/middleware/rate_limit.py` | Stops floods of requests per person or IP. | `_extract_user_id` — peek at token subject without fully trusting it; `RateLimitMiddleware` — guard at the gate counting visits. |
| `backend/api/routes/auth.py` | Validates password hashes and mints login tickets. | `LoginRequest`, `LoginResponse` — envelopes for inbound/outbound data; `login` — lookup user, verify password hash, mint JWT. |

### 4. She lands in the dashboard layout

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `frontend/src/pages/DashboardPage.tsx` | The chat workspace: input at bottom, thread above, listens for pipeline progress line. | `DashboardPage` — composer of chat + websocket + mutations. |
| `frontend/src/components/layout/MainLayout.tsx` | Sidebar + content shell with collapsing width. | `MainLayout` — frame around pages. |
| `frontend/src/components/layout/Header.tsx` | Top bar showing health pulse, logout, avatar. | `Header` — status lights and account menu. |
| `frontend/src/components/layout/Sidebar.tsx` | Branding, “new chat”, nav to history, recent sessions. | `Sidebar` — navigation column; `NavItem` — one clickable row. |
| `frontend/src/components/chat/ChatThread.tsx` | Scrollable conversation with user bubbles and assistant cards. | `UserBubble` — left label for her text; `AssistantBlock` — renders text/insights/widgets per message type; `ChatThread` — loops messages. |
| `frontend/src/components/query/QueryInput.tsx` | Text box, send button, examples, character count. | `QueryInput` — typing + submit handling. |
| `frontend/src/components/query/ResponseText.tsx` | Assistant paragraph with quality hint and optional meta. | `getOverallQuality` — pick the friendly quality label; `ResponseText` — formatted answer block. |
| `frontend/src/components/common/ProgressBar.tsx` | Shows which pipeline step is running (1–15). | `ProgressBar` — reads store and animates step labels. |
| `frontend/src/components/common/LoadingSpinner.tsx` | Spinning wait indicator. | `LoadingSpinner` — three sizes. |
| `frontend/src/components/common/ErrorDisplay.tsx` | Friendly red panel with retry. | `ErrorDisplay` — surfaces API failure text. |
| `frontend/src/components/common/EmptyState.tsx` | Friendly “nothing here yet” panel. | `EmptyState` — placeholder artwork + text. |
| `frontend/src/store/queryStore.ts` | The chat transcript, session id, websocket hookup, follow-up suggestions. | `newId` — tiny unique label; `generateSessionId` — fresh conversation id; `nonEmptyString` — ignore blank strings; `hasRenderablePayload` — “is there a real chart?”; `isPlaceholderSystemResponse` — detect old half-empty records; `queryResponseFromStoredSystemResponse` — rebuild a past answer from audit JSON; `useQueryStore` — entire Zustand brain for chat. |
| `frontend/src/api/websocket.ts` | Live line to “how far along is my question?”. | `PipelineWebSocket` — connect, ping/pong, parse progress JSON, close cleanly. |
| `frontend/src/utils/latestFollowUp.ts` | Picks the newest follow-up chip so suggestions stay fresh. | `getLatestFollowUp` — scan messages back-to-front. |
| `frontend/src/index.css` | Global colors, fonts, animations. | CSS only — paint and motion rules. |

### 5. She submits a natural-language question

The browser sends `POST /api/query` with her text and session id.

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `backend/api/middleware/auth.py` | Turning the JWT ticket into a real user row from the audit database. | `get_current_user` — decode token, fetch user row, refuse inactive accounts. |
| `backend/api/routes/query.py` | Runs the 15-step pipeline within a timeout, returns text + widget + insights. | `_render_ascii_table` — printable mini-table for logs; `_print_sql_tables_to_terminal` — developer-friendly console peek; `_build_query_response` — pack LoanState into API JSON; `execute_query` — main endpoint; `execute_query_with_trace` — same plus debug markdown path flag. |

### 6. The pipeline runs (Agents 01–15 in order)

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `backend/flow/loan_flow.py` | The choreographer listing every agent step, timing, websocket pings, mismatches. | `_coerce_loan_state` — ensure state object is concrete not proxy; `_run_agent_step` — wrap one agent with timers + websocket; `LoanFlow` — CrewAI flow class wiring steps; `run_pipeline` — build initial LoanState + kickoff. |
| `backend/flow/error_handler.py` | Labels outcomes: blocked for security vs empty vs success. | `is_security_block` — RBAC/safeguard stop?; `is_empty_result` — no rows to show?; `classify_pipeline_result` — pick overall label; `get_user_message` — human sentence for status; `format_error_response` — JSON error bundle. |
| `backend/flow/mismatch_guard.py` | If the user wanted “top 5” but only got a single count, flag honestly. | `check_result_matches_intent` — compares intent vs rows. |
| `backend/flow/pipeline_trace.py` | Optional “write a diary of every step to disk” for debugging. | `AgentStep` — one snapshot record; `_json_dump` — pretty JSON string; `_render_terminal_step` — console segment; `_build_markdown` — big markdown report; `_write_trace_markdown` — save file; `run_pipeline_with_trace` — run everything with tracing. |
| `backend/models/state.py` | The shared notebook passed between all agents. | `LoanState` — all fields (prompt, SQL, rows, widget, errors, timings). |
| `backend/models/nlu.py` | Shapes for “what the user meant” and “cleaned-up meaning”. | `TemporalReference` — time window; `NLUOutput` — intent/entities/confidence; `EnrichedContext` — after remembering prior chat context. |
| `backend/models/query_plan.py` | Shapes describing which tables and sub-questions matter. | `TableSchema`, `SchemaInfo`, `SubquerySpec`, `QueryExecutionPlan` — scaffolding for planners. |
| `backend/models/sql.py` | Shapes for generated SQL vs executed results. | `GeneratedQuery`, `ValidatedQuery`, `QueryResult`. |
| `backend/models/data_quality.py` | Shapes for cleanliness scores and chart column labels. | `ColumnQuality`, `ConsistencyIssue`, `DataQualityReport`, `ColumnMeta`, `DataMetadata`. |
| `backend/models/widget.py` | Chart card description + payload envelope. | `WidgetSpec`, `WidgetPayload`. |
| `backend/models/insight.py` | One AI commentary card shape. | `InsightCard`. |
| `backend/models/auth.py` | Logged-in person summary (role, branch). | `User`. |
| `backend/models/response.py` | API request/response envelopes. | `QueryRequest`, `QueryResponse`, `TraceQueryResponse`. |
| `backend/__init__.py` | Turns `backend` into a package & logging defaults. | Module setup only. |

**Agents (each answers one slice of “understand → fetch → visualize → narrate”).**

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `backend/agents/base.py` | Shared “call AI, count tokens, strip code fences, parse JSON”. | `BaseAgent` — `__init__` loads prompt text; `call_llm_json` — ask model + parse; `_strip_markdown` — remove formatting wrappers. |
| `backend/agents/a01_nlu.py` | Reads raw question → intent/entities/time/filters. | `_build_fallback` — safe guess when AI fails; `NLUAgent` — main class; `run` — entry used by flow. |
| `backend/agents/a02_context.py` | Merges prior chat, pronouns, role-based auto-filters, metric nicknames. | `_get_audit_db_url` — where chat history lives; `_fetch_conversation_history` — pull past lines; `_has_pronouns` / `_has_continuation` — detect “it/this/now break down…”; `_looks_like_llm_followup_chip` / `_should_merge_history_entities` / `_merge_pronouns_entities_from_history` — stitch prior topics; `_is_session_stale` — old session guard; `_apply_role_filters` — auto branch/assignment rules; `_resolve_metric_aliases` — “TAT” → processing time; `_passthrough` — first message shortcut; `ContextAgent` + `run`. |
| `backend/agents/a03_schema.py` | Placeholder step kept for stable numbering (real schema work merged into planner). | `run` — pass state through. |
| `backend/agents/a04_planner.py` | One AI call that both maps tables and plans sub-queries. | `_resolved_sort_to_order_by` — turn human sort hints to SQL order; `_build_fallback_plan` — safe plan if AI fails; `_build_fallback_schema` — minimal table list; `SchemaPlannerAgent` + `run`. |
| `backend/agents/a05_sql_gen.py` | Writes SQL per sub-question, self-corrects if database dry-run complains. | `_safe_ident` — simple name safety; `_spec_is_row_level` / `_effective_intent` — row vs aggregate mode; `_known_columns_lower` — allowed columns; `_time_column_for_table` — which date column; `_validate_row_level_expected_columns` — shape check; `_build_fallback_query` — ultra-safe count query; `SQLGeneratorAgent` + `run`. |
| `backend/agents/a06_validator.py` | Security and policy: ban dangerous patterns, enforce permissions, inject row filters, cap size. | `_extract_tables_from_sql` — find touched tables; `_inject_row_filter` — append “only my branch” style rules; `_inject_limit` — cap rows; `ValidatorAgent` + `run`. |
| `backend/agents/a07_executor.py` | Runs SQL on the right database, uses cache, serializes numbers/dates. | `_get_db_url` — pick connection string; `_serialize_value` / `_serialize_row` — make JSON-friendly; `_coerce_param` / `_coerce_params` — fix date strings; `_execute_single` — one query with timeout + cache; `ExecutorAgent` + `run`. |
| `backend/agents/a08_quality.py` | Cleans merged rows, finds outliers, grades trustworthiness. | `_is_numeric` / `_is_date_value` / `_infer_column_type` — column flavor; `_compute_iqr_outliers` — statistical oddballs; `DataQualityAgent` + `run`. |
| `backend/agents/a09_normalizer.py` | Joins multi-part results, labels columns for charts, sorts by intent. | `_snake_to_title` — pretty names; `_is_numeric_value` / `_is_date_string` / `_infer_column_type` — typing; `_merge_join` / `_merge_rows` / `_merge_rows` — combine strategies; `NormalizerAgent` + `run`. |
| `backend/agents/a10_insight.py` | Writes short insight cards from the numbers. | `_compute_column_stats` — min/max/trend; `_build_data_summary` — compact story of the table; `InsightAgent` + `run`. |
| `backend/agents/a11_widget_select.py` | Picks chart type from intent + data shape. | `_snake_to_title` — labels; `select_widget` — rules engine; `_generate_title` / `_generate_subtitle` — card headings; `WidgetSelectorAgent` + `run`. |
| `backend/agents/a12_data_mapper.py` | Fills chart props (colors, axes, formatted numbers). | `_format_currency_indian` / `_format_percentage` / `_format_number` / `_format_date_display` / `_format_value` — human-readable numbers; `_snake_to_title` — labels; `_get_column_meta` — lookup column hints; `_map_line_chart` … `_map_heatmap` — one converter per chart type; `DataMapperAgent` + `run`. |
| `backend/agents/a13_render_prep.py` | Last-mile validation; falls back to table if chart props invalid. | `_validate_props` — required keys present; `_build_fallback_table` — safe table payload; `RenderPrepAgent` + `run`. |
| `backend/agents/a14_audit.py` | Writes run record, timings, chat turn, security notes to audit DB. | `_get_audit_url` — connection; `_utcnow` — clock; `_status` — label outcome; `AuditAgent` + `run`. |
| `backend/agents/a15_response.py` | Polished natural-language answer + follow-up question. | `ResponseAgent` + `run`. |
| `backend/agents/__init__.py` | Package marker. | — |

### 7. Services the agents call (brains, maps, guards, cache)

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `backend/services/llm.py` | Switches OpenAI vs Anthropic, retries politely, respects token quirks. | `LLMError`, `TokenBudgetExceeded`, `LLMResponse` — outcomes; `_get_anthropic_client` / `_get_openai_client` — lazy connections; `_retryable_error` — should we retry?; `_openai_uses_max_completion_tokens` / `_openai_omit_temperature` — model quirks; `_call_anthropic` / `_call_openai` — send prompt; `call_llm` — public entry; `close_llm_clients` — shutdown. |
| `backend/services/schema_registry.py` | Reads live Postgres column lists + sample values to teach the AI accurate names. | `_get_all_db_configs` — list DB URLs; `_to_asyncpg_url` — normalize URL form; `_canonical_db_keys` / `normalize_db_key` — fix `leads_db` vs `leads`; `_get_db_url` — pick DSN; `_discover_db` — scan one database metadata; `discover_all_schemas` — refresh everything on demand; `_build_schema_text` / `_detect_cross_db_links` / `_build_nlu_hints` — text bundles for prompts; getters `get_discovered_*`; `get_table_schema` — one table snapshot. |
| `backend/services/sql_sanitizer.py` | Rejects harmful or messy SQL patterns. | `scan_sql` — forbidden keywords; `validate_sql_structure` — must be single select; `validate_param_count` — placeholders vs values. |
| `backend/services/sql_explain.py` | Asks Postgres to “dry run” a query for validity. | `_get_db_url`, `_coerce_param`, `_coerce_params`, `_sql_starts_with_select_or_with`, `explain_check_sql`. |
| `backend/services/rbac.py` | Who may see which database/table; branch-scoped filters. | `check_access` — yes/no gate; `get_row_filter` — SQL fragment for “only my rows”. |
| `backend/services/cache.py` | Redis remember-last-answer for identical SQL. | `init_redis` / `close_redis` — connect/disconnect; `cache_get` / `cache_set` / `cache_delete` — read/write/forget; `query_cache_key` — fingerprint of a query. |
| `backend/services/widget_preference.py` | If user hints “show as pie”, honor it when safe. | `normalize_widget_type`, `infer_widget_from_prompt`, `resolve_preferred_widget`. |

### 8. Databases (four stores + audit trail)

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `backend/db/engines.py` | Creates connection pools to each Postgres. | `create_db_engine`, `init_engines`, `dispose_engines`. |
| `backend/db/session.py` | SQLAlchemy session factories for ORM-style queries (auth route user lookup). | `get_session_factory`, `get_db_session`. |
| `backend/db/seeds/seed_leads.py` | Fake lead + interaction rows for demos. | `random_date_in_2025`, `generate_leads`, `generate_interactions`, `seed`. |
| `backend/db/seeds/seed_operations.py` | Fake applications, disbursements, monthly ops metrics. | `random_date_in_2025`, `fetch_converted_lead_ids`, `generate_applications`, `generate_disbursements`, `generate_operations_metrics`, `seed`. |
| `backend/db/seeds/seed_risk.py` | Fake risk scores, defaults, portfolio snapshots. | `random_date_in_2025`, `build_credit_score_pool`, `generate_assessments`, `generate_defaults`, `generate_portfolio_risk`, `seed`. |
| `backend/db/seeds/seed_audit.py` | Demo users + sample conversations; passwords hashed. | `hash_password`, `seed`. |
| `backend/db/seeds/__init__.py` | Package marker. | — |

### 9. WebSocket progress (optional live bar)

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `backend/api/websocket/handler.py` | Remembers open sockets per session; pushes “step 3 of 15” events. | `ConnectionManager` — register/send/cleanup; `websocket_endpoint` — browser wire-up. |

### 10. Other API routes she might hit next

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `backend/api/routes/history.py` | Pull past messages for a session; list recent sessions. | `get_history`, `list_sessions`. |
| `backend/api/routes/health.py` | Quick “are DBs + Redis alive?”. | `health_check`. |
| `backend/api/routes/usage.py` | Admin/auditor-only token usage totals from saved runs. | `TokenUsageResponse`, `get_cumulative_token_usage`. |
| `backend/api/routes/__init__.py` | Package marker. | — |
| `backend/api/__init__.py` | Package marker. | — |
| `backend/api/websocket/__init__.py` | Package marker. | — |
| `backend/api/middleware/__init__.py` | Package marker. | — |

### 11. AI “instruction manuals” (text, not code)

These are the **words** we give the model for each step.

| File | Role in Priya’s story |
|------|-----------------------|
| `backend/prompts/nlu_system.txt` | How to read her question the first time. |
| `backend/prompts/context_system.txt` | How to merge follow-ups with memory. |
| `backend/prompts/schema_planner_system.txt` | Combined “pick tables + plan queries” instructions for Agent 04. |
| `backend/prompts/sql_gen_system.txt` | How to write safe parameterized SQL. |
| `backend/prompts/sql_critic_system.txt` | Semantic SQL review pass used during SQL generation self-correction. |
| `backend/prompts/insight_system.txt` | How to phrase insight cards. |
| `backend/prompts/response_system.txt` | How to phrase the final friendly paragraph + follow-up. |

### 12. Her answer renders as charts and cards

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `frontend/src/types/widget.ts` | Allowed widget type names. | `WIDGET_TYPES` list. |
| `frontend/src/components/widgets/WidgetRenderer.tsx` | Chooses which chart component to show. | `isTopApprovedAmountTable` — special-case table; `normalizeWidgetSpec` / `normalizePayload` — fix odd API shapes; `WidgetRenderer` — dispatcher. |
| `frontend/src/components/widgets/LineChartWidget.tsx` | Trend lines / areas. | `CustomTooltip`, `splitLabelForAxis`, `LineXAxisTick`, `LineChartWidget`. |
| `frontend/src/components/widgets/BarChartWidget.tsx` | Vertical/horizontal bars. | `CustomTooltip`, `resolveBarCategoryLabel`, `darkenHex`, `getNiceTickStep`, `splitAxisLabel`, `BarChartWidget`. |
| `frontend/src/components/widgets/StackedBarWidget.tsx` | Stacked comparison bars. | `CustomTooltip`, `StackedBarWidget`. |
| `frontend/src/components/widgets/PieChartWidget.tsx` | Share-of-total donut. | `CustomTooltip`, `renderCustomLabel`, `PieChartWidget`. |
| `frontend/src/components/widgets/KPICardWidget.tsx` | Big numbers with deltas. | `normalizePercentageCardValue`, `KPICardWidget`. |
| `frontend/src/components/widgets/DataTableWidget.tsx` | Spreadsheet-style results. | `getRowValue`, `DataTableWidget`. |
| `frontend/src/components/widgets/ScatterWidget.tsx` | Point cloud. | `CustomTooltip`, `ScatterWidget`. |
| `frontend/src/components/widgets/HeatmapWidget.tsx` | Color grid. | `interpolateColor`, `HeatmapWidget`. |
| `frontend/src/components/insights/InsightPanel.tsx` | Grid of AI commentary cards depending on widget type. | `InsightPanel`. |
| `frontend/src/components/insights/InsightCard.tsx` | One commentary card visuals. | `DeltaIcon`, `SeverityIcon`, `formatDelta`, `InsightCard`. |
| `frontend/src/utils/formatters.ts` | INR-friendly number rendering in the UI shell. | `formatCurrency`, `formatCompactCurrency`, `formatNumber`, `formatCompactNumber`, `formatPercentage`, `formatMonthYear`, `formatDate`, `formatDateTime`, `formatRelativeTime`, `formatDuration`, `formatCellValue`. |
| `frontend/src/utils/colors.ts` | Palettes tied to severity/quality/charts. | `CHART_COLORS`, color maps, `getChartColors`, `getSeverityColor`, `getSeverityBgColor`, `getQualityColor`. |

### 13. Switching to “Past chats”

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `frontend/src/pages/HistoryPage.tsx` | Browse past sessions grouped by Today/Yesterday/etc. | `groupSessionsByRecency`, `SessionCard`, `GroupLabel`, `HistoryPage`. |

### 14. Frontend project wiring (Priya doesn’t open these—tools do)

| File | Purpose in one sentence |
|------|-------------------------|
| `frontend/package.json` | Lists UI dependencies & build scripts. |
| `frontend/vite.config.ts` | Dev server + `/api` and `/ws` proxy to backend. |
| `frontend/tsconfig.json`, `frontend/tsconfig.node.json`, `frontend/tsconfig.app.json` | TypeScript compiler settings. |
| `frontend/eslint.config.js` | Lint rules. |
| `frontend/tailwind.config.ts` | Tailwind theme hooks. |
| `frontend/postcss.config.js` | CSS pipeline glue. |
| `frontend/public/vite.svg` | Tiny logo asset. |
| `frontend/.env.example` | Example front-end env vars (`VITE_*`). |
| `frontend/Dockerfile` | Builds static site inside Node, serves via nginx stage. |
| `frontend/nginx.conf` | SPA routing + reverse proxy `/api` `/ws`. |
| `frontend/.dockerignore` | Keeps Docker build slim. |

**End of Scenario 1** — Priya’s single question touched **backend services, agents, models, prompts, APIs, websocket, Postgres via engines, Redis via cache**, and almost **every frontend source file**.

---

## Scenario 2 — “Jordan sets up machines, fills demo data, and proves quality offline”

Jordan is **not** clicking the dashboard. Jordan brings up databases, seeds realistic rows, runs automated checks, benchmarks accuracy, reads architecture docs. This stroll covers infrastructure, migrations, tooling scripts, automated tests, evaluation harnesses, Docker, root configs, documentation set, canvas visualization, generated benchmark folders, and miscellaneous utilities not touched during a single happy-path click.

### 15. Containers and networking

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `docker-compose.yml` | Defines four Postgres databases, Redis, optional API + static UI services. | Service blocks only (no Python functions). |
| `Dockerfile.api` | Production-ish API container image recipe. | Build steps—no Python entry here beyond image. |
| `.dockerignore` | Files Docker should ignore when building API image. | Patterns list. |

### 16. Database shape (Alembic migrations)

| File | Plain English |
|------|---------------|
| `alembic.ini` | Migration tool settings. |
| `alembic/env.py` | Chooses which database URL via `-x db=...`, runs upgrades safely. |
| `alembic/versions/001_create_leads_schema.py` | Creates leads + interactions tables/indexes when applied to leads DB. |
| `alembic/versions/002_create_operations_schema.py` | Creates applications, disbursements, operations metrics structures. |
| `alembic/versions/003_create_risk_schema.py` | Creates risk assessments, defaults, portfolio risk structures. |
| `alembic/versions/004_create_audit_schema.py` | Creates users, conversations, pipeline runs, security events, agent steps. |
| `alembic/versions/005_add_attempt_number.py` | Adds `attempt_number` to `pipeline_runs` for multi-attempt runs. |

### 17. Python project metadata & environment templates

| File | Plain English |
|------|---------------|
| `pyproject.toml` | Declares Python version window, dependency list, editable install configuration. |
| `.env.example` | Safe template listing every environment variable name the backend expects (no secrets). |

### 18. Operator scripts Jordan runs from a terminal

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `scripts/test_connections.py` | Pings each Postgres + Redis; prints PASS/FAIL. | Inline `main` style checks — “can we handshake?”. |
| `scripts/test_pipeline.py` | Runs agents 01–10 (or CLI custom prompt) printing INPUT/OUTPUT per agent for learning. | Many print helpers — each named section logs a slice of LoanState after an agent runs. |
| `scripts/show_pipeline.py` | Colorized version of pipeline walk-through for demos. | `_USE_COLOR`, helper printers — human-friendly console story. |
| `scripts/test_full_pipeline.py` | End-to-end 15-agent flow scenarios + edge cases asserting outcomes. | Async `main`-style orchestration blocks per scenario name. |
| `scripts/test_api.py` | Live HTTP/WebSocket torture test against running uvicorn. | Grouped async tests verifying login, query, websocket ping, history. |
| `scripts/run_report.py` | Runs 12 fixed prompts through pipeline, writes markdown report file. | `TOPICS` data + asyncio runner assembling `LoanState`. |
| `scripts/run_eval_chunk.py` | Resumable chunk runner for long eval/benchmark batches (optional subprocess isolation). | CLI driver + JSON chunk outputs (see `--help`). |
| `scripts/run_prompt_benchmark.py` | Logs in, fires 100 benchmark prompts through HTTP, saves JSON per prompt + summary. | `parse_benchmark_prompts` — read markdown list; `run_one` — single HTTP round trip; `main` — CLI driver. |
| `scripts/validate_benchmark_accuracy.py` | Compares saved JSON answers to direct Postgres truth when possible. | `compute_reference`-style helpers + report writer (names inside file). |

### 19. Automated test suite (pytest)

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `tests/__init__.py` | Marks `tests` as a package. | — |
| `tests/test_pipeline_edge_cases.py` | Large suite mocking LLM/DB for validator, RBAC, quality, normalizer, insight, widget preference, etc. | Many `test_*` functions — each is a micro-story of an edge case. |
| `tests/test_pipeline_agents_01_15_io_markdown.py` | Runs pipeline, writes INPUT/OUTPUT markdown artifact for documentation. | `main` / test functions generating markdown. |
| `tests/test_sql_gen_day4.py` | SQL generation self-correction, templates, critic, and parse-utils tests. | Focused `test_*` functions. |
| `tests/test_multiturn.py` | Multi-turn context, filter inheritance, pipeline retry, chip-aware NLU. | Focused `test_*` functions. |
| `tests/test_eval_chunk_timeout.py` | Eval chunk runner subprocess timeout behavior. | Focused `test_*` functions. |
| `tests/test_llm_timeout_config.py` | LLM client timeout configuration regression tests. | Focused `test_*` functions. |
| `tests/test_line_mapper.py` | Checks line-chart mapping edge shapes. | Focused `test_*` functions. |
| `tests/test_scatter_mapper.py` | Checks scatter mapping edge shapes. | Focused `test_*` functions. |
| `tests/test_normalizer_id_handling.py` | Normalizer id/merge corner cases. | Focused `test_*` functions. |
| `tests/test_run_pipeline_state_selection.py` | Ensures flow returns concrete `LoanState` objects. | Focused `test_*` functions. |

### 20. Evaluation harness (batch scoring of pipeline quality)

| File | Plain English | Building blocks |
|------|---------------|-----------------|
| `backend/eval/__init__.py` | Package marker. | — |
| `backend/eval/benchmark.py` | Catalog of ~200 labeled benchmark prompts with expected tags. | `BenchmarkCase` dataclass; `_c` helper factory; `_assign_tiers` — difficulty labels. |
| `backend/eval/scorer.py` | Scores NLU/schema/SQL/widget/data pieces and blends into one score. | `PromptScore` — one result record; `score_nlu` … `score_data` — partial grades; `aggregate_pas` — weighted blend; `score_case` — full prompt scoring. |
| `backend/eval/runner.py` | CLI to run many cases concurrently and write markdown summary. | `_run_one` — timeout wrapper per case; `run_benchmark` — orchestrate; `_avg` — simple mean; `_write_report` — markdown output; `_filter_cases` — pick subset; `main` — argparse entry. |

### 21. Documentation Jordan reads (no code execution, but part of “the project”)

| File | Why it exists |
|------|---------------|
| `README.md` | Human quick start: install, migrate, seed, run API & UI. |
| `CLAUDE.md` | Living project log + agent instructions for contributors. |
| `docs/MASTER_DOCUMENT.md` | Full original architecture spec. |
| `docs/DATABASE_SCHEMAS.md` | Readable schema reference. |
| `docs/PIPELINE_IO_CURRENT.md` | Canonical pipeline I/O for the current 15-agent architecture. |
| `docs/PIPELINE_AGENTS_01_15_IO.md` | Regenerated JSON/table capture per agent (from integration test). |
| `docs/PROJECT_WALKTHROUGH_TWO_SCENARIOS.md` | This file: two-scenario plain-language tour. |
| `docs/PIPELINE_REPORT.md` | Generated narrative report (from `run_report.py` when run). |
| `docs/PROMPT_BENCHMARK_100.md` | The 100 numbered prompts scripts consume. |
| `docs/IMPROVEMENT_PLAN_WEEK_1.md` | Accuracy improvement roadmap. |
| `docs/eval/baseline_report.md`, `docs/eval/ACCURACY_JOURNEY.md` | Frozen Day 1 PAS benchmark and consolidated accuracy narrative. New eval runs write `docs/eval/{tag}_report.md` via `python -m backend.eval.runner` (gitignored unless you force-add). |
| `reference documents/*.md` | Optional companion summaries (schema/Alembic, architecture, agents deep-dive, 200-prompt benchmark, accuracy journey) — see `README.md` for the file list. |

### 22. Visual architecture canvas (optional in Cursor)

| File | Plain English |
|------|---------------|
| `canvases/loan-intelligence-pipeline.canvas.tsx` (may be Cursor-managed; sometimes not committed to git) | Interactive diagram app showing agents and data flow in the IDE canvas feature when that file is present in your workspace. |

### 23. Generated / auxiliary artifacts (appear when Jordan runs tools)

| Item | Notes |
|------|-------|
| `benchmark_prompt_results/*.json` | Output of `scripts/run_prompt_benchmark.py` and related tools (see `.gitignore`). |
| `benchmark_prompt_results/accuracy_report.json` | Output of `scripts/validate_benchmark_accuracy.py`. |
| `docs/pipeline_traces/*.md` | Appear when trace mode runs (API trace endpoint or trace runner); ignored by git when present. |
| `output.txt` (if present) | Incidental capture file—safe to ignore or delete. |

### 24. Housekeeping files

| File | Purpose |
|------|---------|
| `.gitignore` | Tells git to ignore venvs, env secrets, build junk. |
| `.vscode/extensions.json` | Suggested editor extensions for contributors. |
| `.claude/settings.local.json`, `.claude/skills/` | Local assistant configuration (not required for runtime). |

**End of Scenario 2** — Together with Scenario 1, this path accounts for **every intentional source file and doc** in the repository, with plain-language intent for each **function or class** where they exist.

---

## Quick “did we miss anything?” checklist

- **Backend Python packages**: `backend/agents`, `backend/api`, `backend/db`, `backend/eval`, `backend/flow`, `backend/models`, `backend/prompts`, `backend/services` — covered across both scenarios.
- **Frontend app**: `frontend/src/**` + `frontend` config/Docker — Scenario 1 + tail of Scenario 2.
- **Infra & migrations**: `docker-compose.yml`, `Dockerfile.api`, `alembic/**` — Scenario 2.
- **Tooling**: `scripts/**`, `tests/**`, `backend/eval/**` — Scenario 2.
- **Root metadata**: `pyproject.toml`, `.env.example`, `.gitignore`, `README.md`, `CLAUDE.md` — Scenario 2.
- **Large generated JSON**: mentioned as outputs, not hand-maintained code.

If you read **Scenario 1** you learn the **live product path**. If you read **Scenario 2** you learn how the **team proves, seeds, migrates, and documents** that product. Together they are a map of the entire intentional codebase.
