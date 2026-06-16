# Pipeline input/output reference (current architecture)

This document is the canonical **pipeline input/output** reference for **today's** orchestration: combined schema + planning in Agent 04, Agent 03 passthrough, SQL self-correction, post-executor mismatch guard, widget pipeline 11–13, response before audit, and optional pipeline auto-retry.

- **State model:** `backend/models/state.py` — `LoanState`
- **Orchestration:** `backend/flow/loan_flow.py` — `LoanFlow` (15 decorated steps) or deterministic sequential runner when Flow state is read-only; `run_pipeline()` entry
- **Scenario capture (JSON per agent):** regenerate with `python tests/test_pipeline_agents_01_15_io_markdown.py` → `docs/PIPELINE_AGENTS_01_15_IO.md`

---

## Table of contents

1. [Execution overview](#1-execution-overview)
2. [LoanState field map](#2-loanstate-field-map)
3. [Agent 01 — NLU](#3-agent-01--nlu)
4. [Agent 02 — Context enrichment](#4-agent-02--context-enrichment)
5. [Agent 03 — Schema (passthrough)](#5-agent-03--schema-passthrough)
6. [Agent 04 — Schema + query planner](#6-agent-04--schema--query-planner)
7. [Agent 05 — SQL generator](#7-agent-05--sql-generator)
8. [Agent 06 — SQL validator](#8-agent-06--sql-validator)
9. [Agent 07 — DB executor](#9-agent-07--db-executor)
10. [Post-step: mismatch guard](#10-post-step-mismatch-guard)
11. [Agent 08 — Data quality](#11-agent-08--data-quality)
12. [Agent 09 — Normalizer](#12-agent-09--normalizer)
13. [Agent 10 — Insight generator](#13-agent-10--insight-generator)
14. [Agent 11 — Widget selector](#14-agent-11--widget-selector)
15. [Agent 12 — Data mapper](#15-agent-12--data-mapper)
16. [Agent 13 — Render prep](#16-agent-13--render-prep)
17. [Agent 14 — Response](#17-agent-14--response)
18. [Agent 15 — Audit](#18-agent-15--audit)
19. [Flow-level behaviors](#19-flow-level-behaviors)

---

## 1. Execution overview

| Step | Name in flow / WS | Module | Role |
|------|-------------------|--------|------|
| 1 | `nlu` | `a01_nlu` | Parse prompt → `NLUOutput` |
| 2 | `context` | `a02_context` | Resolve multi-turn context, role filters, preferences |
| 3 | `schema` | `a03_schema` | **No-op** (placeholder step; numbering preserved) |
| 4 | `planner` | `a04_planner` | **Schema + `QueryExecutionPlan`** in one LLM call |
| 5 | `sql_gen` | `a05_sql_gen` | Generate parameterized SQL per subquery |
| 6 | `validator` | `a06_validator` | Safety, RBAC, row filters, limits |
| 7 | `executor` | `a07_executor` | Run SQL (Redis cache, asyncpg) |
| — | *(after executor)* | `mismatch_guard` | Intent vs result shape check (not a numbered agent) |
| 8 | `quality` | `a08_quality` | Cleaning, imputation, quality grade |
| 9 | `normalizer` | `a09_normalizer` | Merge strategy, typing, `DataMetadata` |
| 10 | `insight` | `a10_insight` | LLM insight cards |
| 11 | `widget_select` | `a11_widget_select` | `WidgetSpec` (scored rules + user preference) |
| 12 | `data_mapper` | `a12_data_mapper` | `WidgetPayload` + shape post-checks |
| 13 | `render_prep` | `a13_render_prep` | Validate props, fallbacks, `render_ready` |
| 14 | `response` | `a15_response` | Natural-language answer + `follow_up` |
| 15 | `audit` | `a14_audit` | Persist run, steps, conversation, security events |

WebSocket progress and `agent_timings` use the names in the **Name** column (`planner`, not `schema_planner`).

---

## 2. LoanState field map

| Area | Fields | Produced / updated by |
|------|--------|------------------------|
| Metadata | `run_id`, `session_id`, `user_id`, `user_role`, `branch_id`, `prompt`, `started_at` | API / `run_pipeline()` constructor |
| Retry | `attempt_number` | Constructor; incremented on auto-retry state |
| Step 1 | `nlu` | Agent 01 |
| Step 2 | `enriched_context` | Agent 02 |
| Step 3 | *(unchanged)* | Agent 03 |
| Step 4 | `schema_info`, `query_plan` | Agent 04 |
| Step 5 | `generated_sql` | Agent 05 |
| Step 6 | `validated_sql`, `errors` | Agent 06 |
| Step 7 | `raw_results` | Agent 07 |
| — | `errors` (`mismatch_guard`, `validation`) | `check_result_matches_intent()` |
| Step 8 | `quality_report`, `cleaned_data` | Agent 08 |
| Step 9 | `normalized_data`, `data_metadata` | Agent 09 |
| Step 10 | `insights`; `total_tokens` | Agent 10 (+ any prior LLM steps via `BaseAgent`) |
| Step 11 | `widget_spec` | Agent 11 |
| Step 12 | `widget_payload` | Agent 12 |
| Step 13 | `widget_payload` (may replace), `render_ready` | Agent 13 |
| Step 14 | `response_text`, `follow_up` | Agent 15 (`a15_response`) |
| Step 15 | Audit DB rows | Agent 14 (`a14_audit`) |
| Timing | `agent_timings` | Flow wrapper per step |
| Other | `errors` (throughout), `total_tokens` | Multiple agents |

---

## 3. Agent 01 — NLU

**Purpose:** Structured parse of `prompt` into intent, entities, temporal window, filters, grouping, limits, confidence, optional `preferred_widget`.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `prompt`, `session_id`, `user_role`, `branch_id`, `user_id` |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.nlu` | `NLUOutput` | `intent`, `sub_intent`, `entities`, `temporal`, `filters`, `group_by`, `sort_by`, `limit`, `confidence`, `ambiguities`, `preferred_widget` |

### Notes

- Prompt normalized via `term_normalizer` before the LLM call.
- Follow-up chip detection can inject a system note so continuations keep higher confidence.
- Low confidence / ungrounded entities may append structured entries to `state.errors`.
- Empty/whitespace prompt: fallback `NLUOutput` without LLM; `total_tokens` unchanged for that call.

---

## 4. Agent 02 — Context enrichment

**Purpose:** Single resolved view for downstream agents; conversation history; role-based row-filter hints; widget preference resolution.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `nlu`, `user_role`, `user_id`, `branch_id`, `session_id`, `prompt` |
| External | `audit_db.conversations` (history) when LLM or merge path needs it |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.enriched_context` | `EnrichedContext` | `resolved_intent`, `resolved_entities`, `resolved_temporal`, `resolved_filters`, `resolved_group_by`, `resolved_sort_by`, `resolved_limit`, `resolved_preferred_widget`, `conversation_context`, `applied_rules` |

### Notes

- May inherit **temporal**, **entities**, and **filters** from recent turns (multi-turn).
- Role auto-filters (e.g. telecaller, loan officer, manager) are applied in enriched filters where applicable.
- `resolved_preferred_widget` merges NLU preference + context LLM + `widget_preference` helpers.

---

## 5. Agent 03 — Schema (passthrough)

**Purpose:** Preserves step numbering only. **Does not** read or write `schema_info`.

### Input / output

- Returns `state` unchanged (debug log only).

---

## 6. Agent 04 — Schema + query planner

**Purpose:** Fill **`schema_info`** and **`query_plan`** together (`SchemaPlannerAgent`, prompt `schema_planner_system.txt`).

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `enriched_context` (preferred) or `nlu` for entities/intent; `user_role` for RBAC shortlist |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.schema_info` | `SchemaInfo` | `relevant_tables`, `join_hints`, `term_mappings` (live columns via `schema_registry`) |
| `state.query_plan` | `QueryExecutionPlan` | `subqueries`, `merge_strategy`, `merge_key`, `total_estimated_cost`, etc. |

### Notes

- Deterministic **`shortlist_tables`** narrows candidate tables before the LLM call.
- Post-LLM **`validate_columns_exist`** + **`validate_plan_completeness`**; one automatic LLM retry on failure.
- On failure or empty entities: programmatic **`_fallback_schema`** + **`_build_fallback_plan`**.
- **`_enforce_intent_shape`** patches group_by / ranking limits to align plan with intent.

---

## 7. Agent 05 — SQL generator

**Purpose:** For each `SubquerySpec`, produce `GeneratedQuery` (`sql`, `$n` params, `expected_columns`).

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `query_plan`, `schema_info`, `enriched_context`, `nlu` (fallback context) |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.generated_sql` | `list[GeneratedQuery]` | One entry per subquery |

### Notes

- Pipeline may use **EXPLAIN**, **critic** LLM (`sql_critic_system.txt`), **dry-run shape** checks, **template** fallback (`sql_templates`), and metric guards (`sql_parse_utils`) per subquery.
- Increments `total_tokens` for LLM sub-calls.

---

## 8. Agent 06 — SQL validator

**Purpose:** Safety scan, RBAC, row-level filter injection, parameter checks, validated queries.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `generated_sql`, `user_id`, `user_role`, `branch_id` |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.validated_sql` | `list[ValidatedQuery]` | SQL + params + `security_notes` |
| `state.errors` | list | Security or validation failures |

---

## 9. Agent 07 — DB executor

**Purpose:** Execute validated SQL against the correct DB; optional Redis result cache.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `validated_sql`, `query_plan` (parallel groups) |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.raw_results` | `list[QueryResult]` | Columns, rows, timings, `from_cache` |

---

## 10. Post-step: mismatch guard

**Purpose:** If intent is **ranking** or **detail** but every result is only **`total`** (single COUNT column), append a **validation** error so response/UX stay honest.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `enriched_context` / `nlu`, `raw_results` |

### Output (writes)

| Target | Content |
|--------|---------|
| `state.errors` | `{ "agent": "mismatch_guard", "type": "validation", ... }` |

**Invocation:** `loan_flow.check_result_matches_intent(state)` after Agent 07 (and again in the sequential runner for parity).

---

## 11. Agent 08 — Data quality

**Purpose:** Merge raw rows, null/outlier stats, imputation, consistency rules, `overall_quality`.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `raw_results` |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.quality_report` | `DataQualityReport` | Grades, column stats, issues |
| `state.cleaned_data` | `list[dict]` | Tagged rows for merge in normalizer |

---

## 12. Agent 09 — Normalizer

**Purpose:** Apply plan merge strategy, infer column types, labels, sort order, **`DataMetadata`** (including **`dimension_cardinalities`**, **`high_cardinality_warning`**).

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `cleaned_data`, `query_plan`, `enriched_context`, `nlu` |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.normalized_data` | `list[dict]` | Presentation-ready rows |
| `state.data_metadata` | `DataMetadata` | `columns` (`ColumnMeta`), `primary_metric`, `primary_dimension`, `time_column`, `sort_applied`, cardinalities |

---

## 13. Agent 10 — Insight generator

**Purpose:** LLM-generated **`InsightCard`** list from normalized data summary + intent.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `normalized_data`, `data_metadata`, `nlu` / `enriched_context`, `prompt` |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.insights` | `list[InsightCard]` | Capped (e.g. 4 cards); fallback insights on failure |

---

## 14. Agent 11 — Widget selector

**Purpose:** Choose **`WidgetSpec`** from intent + **data shape** (scored engine) and optional **user/NLP preference**.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `enriched_context`, `data_metadata`, `normalized_data`, `quality_report`, `query_plan`, `prompt` |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.widget_spec` | `WidgetSpec` | `type`, `title`, `subtitle`, layout/legend flags |

### Notes

- If `data_metadata` is missing, defaults to **data_table** with title **Query Results**.

---

## 15. Agent 12 — Data mapper

**Purpose:** Build **`WidgetPayload`** (`props`, `color_scheme`, `empty`) for the selected widget type; central formatting via **`formatters`**.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `widget_spec`, `normalized_data`, `data_metadata`, `insights`, `enriched_context` / `nlu` |

### Output (writes)

| Target | Type | Content |
|--------|------|---------|
| `state.widget_payload` | `WidgetPayload` | Frontend-ready props; may set `empty=True` |

### Notes

- **`_validate_data_shape`** can force remap to another widget type on bad shape (e.g. too few points for scatter).

---

## 16. Agent 13 — Render prep

**Purpose:** Validate required props per widget type; on failure, fall back to table payload; set **`render_ready`**; optional **`qualityWarning`**.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `widget_spec`, `widget_payload`, `normalized_data`, `quality_report` |

### Output (writes)

| Target | Content |
|--------|---------|
| `state.widget_spec` | Title may gain **(Table View)** on fallback |
| `state.widget_payload` | Replaced when falling back |
| `state.render_ready` | `True` when payload is ready for API/UI |
| `state.errors` | Optional `validation` entry on prop failure |

---

## 17. Agent 14 — Response

**Module:** `backend/agents/a15_response.py` — step name **`response`** in the flow (step 14 of 15).

**Purpose:** Final narrative **`response_text`** and **`follow_up`**; respects empty data and non-security errors.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | `prompt`, `normalized_data`, `widget_spec`, `widget_payload`, `insights`, `quality_report`, `errors`, `nlu` / `enriched_context` |

### Output (writes)

| Target | Content |
|--------|---------|
| `state.response_text` | User-facing answer |
| `state.follow_up` | Suggested next question |

---

## 18. Agent 15 — Audit

**Module:** `backend/agents/a14_audit.py` — step name **`audit`** in the flow (step 15 of 15).

**Purpose:** Persist **`pipeline_runs`**, **`agent_steps`**, **`conversations`**, **`security_events`** to **audit_db**; runs **after** response text is set so the stored turn includes the full UX snapshot.

### Input (reads)

| Source | Fields |
|--------|--------|
| `LoanState` | Metadata, timings, `errors`, `response_text`, `follow_up`, `enriched_context`, `nlu`, widget + insights + quality (for JSONB `system_response`), `total_tokens`, `attempt_number` |

### Output (writes)

| Target | Content |
|--------|---------|
| External DB | Audit tables (never raises into the pipeline; failures are swallowed after log) |

### Notes

- Conversation **`system_response`** includes widget payload, insights, quality summary, `run_id`, `duration_ms`, **filters** for multi-turn inheritance where implemented.

---

## 19. Flow-level behaviors

| Behavior | Where | Summary |
|----------|--------|---------|
| Schema discovery | `run_pipeline()` | Calls `discover_all_schemas()` if caches empty |
| CrewAI vs sequential | `_execute_pipeline()` | If `flow.state` cannot be assigned, runs `_SEQUENTIAL_AGENT_CHAIN` with the same agent order |
| Progress WebSocket | `LoanFlow._run_agent` / `_run_agent_step` | Emits running/completed/failed per step |
| Missing audit | `_execute_pipeline()` finally | Ensures `a14_audit.run` if step 15 did not complete timings |
| Auto-retry | `run_pipeline()` after first `_execute_pipeline` | If `classify_pipeline_result` is **`empty_result`** and `attempt_number` within **`max_pipeline_retries`**, fresh `LoanState` with incremented **`attempt_number`** (gated by **`enable_auto_retry`**) |
| Retry context | `errors` | Prior run id appended as `retry_context` |

---

*For verbatim JSON dumps per agent (regenerated from the integration test), see `docs/PIPELINE_AGENTS_01_15_IO.md`.*
