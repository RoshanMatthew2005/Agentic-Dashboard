# Pipeline Agents — Detailed Technical Reference

All 15 agents in execution order. Each entry covers: file path, agent type, exact LoanState fields read (INPUT) and written (OUTPUT), key algorithm steps, checks and validations, and fallback/edge-case behaviour.

---

## LoanState Field Reference

The shared Pydantic model that all agents read from and write to.

```
Metadata (set at run_pipeline() before first agent):
  run_id          str             UUID4, unique per pipeline execution
  session_id      str             Browser session or API session identifier
  user_id         int             Foreign key into audit_db.users
  user_role       str             telecaller | loan_officer | manager | auditor | admin
  branch_id       int | None      Branch filter for row-level security
  prompt          str             Original user query (unmodified)
  started_at      datetime        UTC timestamp of pipeline start
  attempt_number  int             1 = first attempt; 2 = auto-retry

Agent Outputs (each field populated by its responsible agent):
  nlu             NLUOutput       A01 output: intent, entities, filters, temporal, confidence
  enriched_context EnrichedContext A02 output: resolved versions of all NLU fields + inherited context
  schema_info     SchemaInfo      A04 output: relevant_tables, join_hints, term_mappings
  query_plan      QueryExecutionPlan A04 output: subqueries[], merge_strategy, merge_key
  generated_sql   list[GeneratedQuery]   A05 output: one per subquery
  validated_sql   list[ValidatedQuery]   A06 output: security-scanned + filter-injected SQL
  raw_results     list[QueryResult]      A07 output: asyncpg rows per subquery
  quality_report  DataQualityReport      A08 output: null/outlier/imputation report
  cleaned_data    list[dict]      A08 output: rows after consistency error removal
  normalized_data list[dict]      A09 output: merged and sorted rows
  data_metadata   DataMetadata    A09 output: column types, labels, primary_metric, time_column
  insights        list[InsightCard]      A10 output: 1–4 LLM-generated insight cards
  widget_spec     WidgetSpec      A11 output: chart type, title, layout settings
  widget_payload  WidgetPayload   A12 output: frontend-ready props per chart type
  render_ready    bool            A13 output: always True
  response_text   str             A15 output: narrative answer text (runs at step 14)
  follow_up       str             A15 output: follow-up question suggestion
  widget          dict            A14/A15 output: final widget dict for API response

Timing & Metrics:
  agent_timings   dict[str, float]  Seconds per agent (populated by _run_agent wrapper)
  total_tokens    int             Accumulated LLM input + output tokens
  errors          list[dict]      Non-fatal errors: {agent, type, severity, message}
```

---

## Agent Summary Table

| # | Name | File | Type | LLM Calls |
|---|------|------|------|-----------|
| A01 | NLU | `backend/agents/a01_nlu.py` | LLM | 1 |
| A02 | Context | `backend/agents/a02_context.py` | Hybrid | 0 or 1 |
| A03 | Schema (passthrough) | `backend/agents/a03_schema.py` | Code | 0 |
| A04 | Schema+Planner | `backend/agents/a04_planner.py` | LLM | 1 (+1 retry) |
| A05 | SQL Generator | `backend/agents/a05_sql_gen.py` | LLM | 1–6 per subquery |
| A06 | SQL Validator | `backend/agents/a06_validator.py` | Code | 0 |
| A07 | DB Executor | `backend/agents/a07_executor.py` | Code | 0 |
| A08 | Data Quality | `backend/agents/a08_quality.py` | Code | 0 |
| A09 | Normalizer | `backend/agents/a09_normalizer.py` | Code | 0 |
| A10 | Insight Generator | `backend/agents/a10_insight.py` | LLM | 1 |
| A11 | Widget Selector | `backend/agents/a11_widget_select.py` | Code | 0 |
| A12 | Data Mapper | `backend/agents/a12_data_mapper.py` | Code | 0 |
| A13 | Render Prep | `backend/agents/a13_render_prep.py` | Code | 0 |
| A14 | Audit | `backend/agents/a14_audit.py` | Code | 0 |
| A15 | Response Composer | `backend/agents/a15_response.py` | LLM | 0 or 1 |

**Note on numbering:** A15 (Response Composer) runs at **step 14**; A14 (Audit) runs at **step 15**. File names preserve build-order numbering but execution order is swapped in `loan_flow.py`.

---

## A01 — NLU Agent

**File:** `backend/agents/a01_nlu.py`  
**System prompt:** `backend/prompts/nlu_system.txt`  
**Type:** LLM (extends BaseAgent)

### INPUT (reads from LoanState)
- `state.prompt` — the raw user query
- (Indirectly) `state.session_id` for chip detection

### OUTPUT (writes to LoanState)
- `state.nlu` → `NLUOutput`
  - `intent` — one of: trend | comparison | ranking | detail | summary | kpi | distribution
  - `entities` — list of `{type, value}` dicts (metric, dimension, object)
  - `temporal` — `TemporalReference(type, start, end, granularity)` or None
  - `filters` — list of `{field, operator, value}` dicts
  - `group_by` — list of dimension column names
  - `sort_by` — sort column with direction suffix (e.g. `amount_desc`)
  - `limit` — integer or None
  - `confidence` — 0.0–1.0
  - `ambiguities` — list of string codes

### Key Logic Steps
1. **Empty prompt guard** — returns fallback `NLUOutput(intent="summary", confidence=0.0, ambiguities=["empty_prompt"])` without calling LLM
2. **Term normalization** (`normalize_prompt()`) — expands abbreviations and synonyms before sending to LLM: TAT→processing_time, NPA→non_performing_asset, bad loans→defaults (~15 mappings)
3. **Chip detection** (`_looks_like_llm_followup_chip()`) — if the prompt starts with "Would you like", "Can you show", etc., injects a `[SYSTEM NOTE]` before the normalized prompt instructing the LLM to treat it as a continuation with confidence ≥ 0.7
4. **Dynamic schema hints** — appends auto-discovered table names, dimensions, and metrics to the system prompt at call time
5. **LLM call** via `call_llm_json()` — parses JSON response, converts `temporal` dict to `TemporalReference`
6. **Pydantic validation** via `NLUOutput.model_validate()` — any validation error triggers fallback
7. **Deterministic intent guard** (`_deterministic_intent_hint()`) — 13 keyword rules applied *after* LLM:
   - Overrides LLM intent when keyword confidence ≥ 0.80 **and** LLM confidence < 0.85
   - Rules (priority order): comparison KW → top-N ranking → single-value KPI → each/per temporal → by month/trend → how did X change → each/per dimension → superlatives → distinct/distribution → by dimension → list terse → what is the total → how many total
   - Colon-prefix stripping: "Operations metrics: total apps" → analyzes "total apps"
8. **Entity grounding** (`_ground_entities()`) — checks each entity value against `_KNOWN_SCHEMA_TERMS` frozenset; appends `entity_ungrounded` warn error to `state.errors` for unknowns (never blocks)
9. **Low-confidence flag** — if `confidence < 0.6`, appends `low_confidence` warn error to `state.errors`

### Fallback / Edge Cases
- Empty or whitespace-only prompt → immediate fallback without LLM call (0 tokens)
- LLM throws `LLMError` or `asyncio.TimeoutError` → `_build_fallback()` with reason `"llm_error:ClassName"`
- Pydantic validation fails → `_build_fallback()` with reason `"validation_error:..."`
- Ambiguous intent (e.g. "show me everything") → low confidence, `ambiguities` list populated

---

## A02 — Context Agent

**File:** `backend/agents/a02_context.py`  
**System prompt:** `backend/prompts/context_system.txt`  
**Type:** Hybrid (code path preferred; LLM path for pronouns/continuation)

### INPUT (reads from LoanState)
- `state.nlu` — `NLUOutput` from A01
- `state.session_id` — used to fetch conversation history from audit_db
- `state.user_id`, `state.user_role`, `state.branch_id` — for role-based auto-filters
- (External) `audit_db.conversations` — fetched via asyncpg direct connection

### OUTPUT (writes to LoanState)
- `state.enriched_context` → `EnrichedContext`
  - `resolved_intent`, `resolved_entities`, `resolved_temporal`, `resolved_filters`
  - `resolved_group_by`, `resolved_sort_by`, `resolved_limit`
  - `conversation_context` — raw history rows (list of dicts)
  - `applied_rules` — list of strings documenting what was resolved and why

### Key Logic Steps
1. **Session staleness** — fetches conversation history via asyncpg; if last turn is > 60 minutes ago, treats this as a new session (ignores history)
2. **Pronoun / continuation detection** — triggers LLM path if any of:
   - Prompt contains pronouns: it, its, that, those, these, them, there, their, same, above, previous, prior
   - NLU confidence < 0.5
   - Entities are empty AND prompt contains continuation phrases (now, also, as well, additionally, for them, for that, for the same)
   - Prompt starts with follow-up chip prefixes (would you like, can you show, etc.) — checked within first 140 chars
3. **Programmatic path** (most queries) — directly propagates NLU values; applies role filters; inherits prior-turn filters when current turn has none
4. **LLM path** — builds a user prompt with NLU output + last 5 conversation turns; LLM resolves pronouns, temporal references, ellipsis; programmatic corrections applied on top
5. **Metric alias resolution** (`_resolve_metric_aliases()`) — maps 11 informal aliases to schema column names: turnaround time→processing_time, TAT→processing_time, bad loans→defaults, NPA→npa_percentage, enquiries→leads, disbursals→disbursements, bad debt→outstanding, write-off→written_off, overdue→days_overdue, delinquency→days_overdue, EMI→installment_amount
6. **Role-based auto-filters** (`_apply_role_filters()`):
   - `telecaller` with leads entities → appends `{field: "assigned_to", operator: "=", value: state.user_id}`
   - `loan_officer` or `manager` → appends `{field: "branch_id", operator: "=", value: state.branch_id}`
   - `auditor` / `admin` → no filters added
7. **Filter inheritance** (`_inherit_filters_from_history()`) — when current turn has no filters but prior turns do, inherits the most recent turn's resolved_filters (enables "now filter to gold loans; next turn keeps it")
8. **Entity merging for follow-ups** — when prompt has pronouns or matches chip prefixes, merges entities from up to 5 most recent audit turns (deduped by entity `value`)

### Fallback / Edge Cases
- No conversation history (first turn) → `applied_rules=["passthrough"]`, straight copy from NLU
- LLM path fails → falls back to programmatic resolution
- History fetch times out (10s timeout on asyncpg) → treats as no history

---

## A03 — Schema Agent (Passthrough)

**File:** `backend/agents/a03_schema.py`  
**Type:** Code (no LLM, no-op passthrough)

### Role
Agent 03 was originally a separate schema-resolution step. After A04 was rewritten to handle schema + planning in a single LLM call, A03 became a passthrough to preserve flow step numbering for WebSocket progress events and backward compatibility.

### INPUT / OUTPUT
- **Reads:** `state.nlu`, `state.enriched_context`
- **Writes:** `state.schema_info` = `SchemaInfo(relevant_tables=[], join_hints=[], term_mappings=[])` (empty; A04 will populate it)

---

## A04 — Schema+Planner Agent

**File:** `backend/agents/a04_planner.py`  
**System prompt:** `backend/prompts/schema_planner_system.txt`  
**Type:** LLM (extends BaseAgent)

### INPUT (reads from LoanState)
- `state.enriched_context` — resolved entities, intent, filters, temporal, group_by
- `state.nlu` — fallback if enriched_context is absent
- `state.user_role` — for RBAC-filtered shortlist
- `state.prompt` — for role-aware hint (possessive language detection)

### OUTPUT (writes to LoanState)
- `state.schema_info` → `SchemaInfo`
  - `relevant_tables` — list of `TableSchema(db, table, columns, row_estimate)`
  - `join_hints` — validated join relationships between resolved tables
  - `term_mappings` — list of `{term, db, table, column, agg, derived?}` dicts
- `state.query_plan` → `QueryExecutionPlan`
  - `subqueries` — list of `SubquerySpec(id, db, tables, intent, metrics, filters, group_by, order_by, limit, temporal, depends_on, parallel_group)`
  - `merge_strategy` — none | join | union | concat
  - `merge_key` — column to join on (for join strategy)
  - `total_estimated_cost` — low | medium | high

### Key Logic Steps
1. **Entity extraction** — prefers `enriched_context.resolved_entities` over `nlu.entities`
2. **5-tier deterministic shortlist** (`shortlist_tables()` from `schema_shortlist.py`):
   - Score 3.0: exact table name match
   - Score 2.5: table name containment
   - Score 2.0: column name match
   - Score 1.5: substring match
   - Score 1.0: Levenshtein distance ≤ 2 (typo tolerance)
   - Score 0.5: sample value match
   - RBAC gate: removes tables the user's role cannot access
   - Returns top-K tables (K expands for cross-DB queries)
3. **User prompt construction** (`_build_prompt()`):
   - Section 1: Candidate tables with scores, matched terms, column specs, sample values
   - Section 2: Relevant join relationships (only between shortlisted tables)
   - Section 3: Role-aware hint for possessive prompts ("my X", "for me", "for my branch")
   - Section 4: User query, entities, intent, temporal, filters, group_by, sort, limit
4. **Single LLM call** — returns JSON with two top-level keys: `"schema"` and `"plan"`
5. **Schema parsing** (`_parse_schema()`):
   - Normalizes `db` key values (e.g. `"leads_db"` → `"leads"`)
   - Fetches live column metadata via `get_table_schema(db, table)`
   - Validates join hints against known `JOIN_HINTS` from schema discovery
6. **Plan parsing** (`_parse_plan()`):
   - Normalizes `db` values in each subquery
   - Coerces non-list fields (e.g. `False` or a scalar) to `[]` for list fields
7. **Post-LLM validation**:
   - `validate_columns_exist()` — checks each column in SubquerySpec.metrics/group_by against actual table columns
   - `validate_plan_completeness()` — intent-specific structural rules (e.g. trend must have a time column, ranking must have ORDER BY)
8. **Single retry** if either validation fails — sends original prompt + specific error details back to LLM
9. **Intent shape enforcement** (`_enforce_intent_shape()`):
   - comparison/distribution/trend with group_by → injects group_by into each subquery that lacks it
   - ranking → ensures ORDER BY and default LIMIT 10

### Fallback / Edge Cases
- No entities → empty `SchemaInfo` + fallback plan pointing to `operations.loan_applications`
- Empty shortlist → `schema_planner_shortlist_empty` warning + programmatic fallback
- LLM failure → `_fallback_schema()` (entity→table name matching) + `_build_fallback_plan()`
- Pydantic validation error on plan → same fallback
- Retry also fails → validation warning logged; continues with best available plan

---

## A05 — SQL Generator Agent

**File:** `backend/agents/a05_sql_gen.py`  
**System prompt:** `backend/prompts/sql_gen_system.txt`  
**Critic prompt:** `backend/prompts/sql_critic_system.txt`  
**Type:** LLM (extends BaseAgent)

### INPUT (reads from LoanState)
- `state.query_plan` — subqueries to generate SQL for
- `state.schema_info` — columns and sample values per table
- `state.enriched_context` — for intent, filters, temporal
- `state.prompt` — original question for LLM context

### OUTPUT (writes to LoanState)
- `state.generated_sql` → `list[GeneratedQuery]`
  - Each: `subquery_id, db, sql, params, expected_columns`
  - `sql` — parameterized SQL with `$1, $2` placeholders (never string interpolation)
  - `params` — ordered list of values for each placeholder

### Key Logic Steps (per subquery, run via `asyncio.gather` in parallel)
1. **User prompt** (`_build_user_prompt()`) includes:
   - Original question + enriched context
   - SubquerySpec (intent, metrics, filters, group_by, temporal, tables)
   - Schema context: column names, types, sample values, FILTER COLUMN highlights
   - Template anchor: deterministic SQL skeleton from `sql_templates.py` as a few-shot example
2. **Initial LLM call** → `GeneratedQuery`; `subquery_id` and `db` are always overwritten from spec (prevents hallucination)
3. **EXPLAIN pre-validation** (`explain_check_sql()`) — runs `EXPLAIN (FORMAT JSON) <sql>` against live DB with 10s timeout; catches syntax errors and non-existent columns/tables
4. **Row-level column check** (`_validate_row_level_expected_columns()`) — for row-level specs (no GROUP BY), checks `expected_columns` are real table columns
5. **Correction retry** (if EXPLAIN or column check fails) — sends `_build_correction_prompt()` with specific issue messages; retry result must pass EXPLAIN + column checks or falls through to template
6. **COUNT(*) vs metric guard** (`_ensure_not_count_only_when_metric_requested()`) — if spec names a real column (e.g. `risk_score`) but SQL is `SELECT COUNT(*) AS total`, triggers one more LLM correction; then template; then fallback
7. **Semantic critic** (`_critic_check()`) — second LLM call with `sql_critic_system.txt`; 10 diagnostic questions (wrong aggregation? missing GROUP BY? wrong column names? etc.); returns `{ok: bool, issue: str}`. Fail-open: any error → passes
8. **Critic correction** (if critic flags an issue) — `_build_critic_correction_prompt()` sends semantic description; retry must pass EXPLAIN + column checks
9. **Metric guard again** after critic correction
10. **Dry-run shape check** (`_dry_run_shape_check()`) — runs `SELECT * FROM (sql) LIMIT 10` via asyncpg; detects: (a) 0 rows for trend/ranking/detail/comparison → likely wrong table, (b) ranking/detail returning only `{total}` column → still a COUNT

### Fallback Cascade
```
LLM fails → template_fallback + EXPLAIN → hard fallback
EXPLAIN/column fails → correction LLM → template → hard fallback
Critic rejects → critic LLM correction → template → continue
Dry-run fails → template → continue
```

**Hard fallback** (`_build_fallback_query()`): intent-aware
- row-level (ranking/detail no GROUP BY) → `SELECT * FROM table ORDER BY id DESC LIMIT 50`
- trend → `SELECT DATE_TRUNC('month', time_col) AS month, COUNT(*) AS count FROM table GROUP BY month ORDER BY month`
- comparison/distribution with group_by → `SELECT group_col, COUNT(*) AS count FROM table GROUP BY group_col ORDER BY count DESC`
- default → `SELECT COUNT(*) AS total FROM table`

---

## A06 — SQL Validator Agent

**File:** `backend/agents/a06_validator.py`  
**Type:** Code (no LLM)

### INPUT (reads from LoanState)
- `state.generated_sql` — list of `GeneratedQuery`
- `state.user_id`, `state.user_role`, `state.branch_id` — for RBAC

### OUTPUT (writes to LoanState)
- `state.validated_sql` — list of `ValidatedQuery` (rejected queries are dropped)
- `state.errors` — one entry per rejected query with `type="security"`

### 7-Step Validation Pipeline (per query)
1. **Banned pattern scan** (`scan_sql()`) — 18 compiled regex patterns covering: DROP, DELETE, INSERT, UPDATE, ALTER, CREATE, TRUNCATE, GRANT, REVOKE, EXEC, line comment (--), block comment (/* */), UNION, multi-statement (;), pg_ prefix, information_schema, system catalog, xp_ prefix. Any match → reject
2. **Structural validation** (`validate_sql_structure()`) — must be non-empty, must start with SELECT or WITH, must be a single statement (no semicolons mid-query)
3. **Parameter count check** (`validate_param_count()`) — counts highest `$N` in SQL; must equal `len(params)`. Rejects on over/under count
4. **RBAC access check** (`check_access(user, db, tables)`) — extracts tables from FROM/JOIN clauses; checks role's allowed databases and allowed tables; rejects if any table is off-limits for the user's role
5. **Row-level filter injection** (`_inject_row_filter()`):
   - Gets `(filter_clause, filter_params)` from `get_row_filter(user, db, tables)`
   - Filter clause uses `:param_name` style; converted to `$N` with values appended to params list
   - **Duplicate guard**: if `col = ...` already present in WHERE for every column in filter, skips injection
   - Inserts before GROUP BY / ORDER BY / LIMIT / HAVING if present; otherwise appends
6. **LIMIT injection** (`_inject_limit()`) — appends `LIMIT 10000` if no LIMIT clause is present (from `settings.max_query_rows`)
7. **Re-validate param count** after filter injection — final consistency check

### Edge Cases
- Telecaller accessing `risk_db` → rejected at step 4 (RBAC database check)
- SQL with `UNION ALL` → rejected at step 1 (UNION pattern)
- Manager with `branch_id = $3` already in WHERE → skip row filter injection (step 5 duplicate guard)
- Admin → no row filter applied (empty `filter_clause`)
- Multi-statement like `SELECT 1; SELECT 2` → rejected at step 2

---

## A07 — DB Executor Agent

**File:** `backend/agents/a07_executor.py`  
**Type:** Code (no LLM)

### INPUT (reads from LoanState)
- `state.validated_sql` — list of `ValidatedQuery`
- `state.query_plan` — to group subqueries by `parallel_group`

### OUTPUT (writes to LoanState)
- `state.raw_results` → `list[QueryResult]`
  - Each: `subquery_id, db, columns, rows, row_count, execution_time_ms, from_cache`

### Key Logic Steps
1. **Group by parallel_group** — subqueries with the same `parallel_group` value are run concurrently via `asyncio.gather()`; groups are executed in ascending order
2. **Redis cache check** (`cache_get(key)`) — key = MD5 of `(db, sql, params)` tuple; returns cached `QueryResult` with `from_cache=True` if hit
3. **DB connection** — direct `asyncpg.connect(dsn, timeout=10)` per query (not connection pooling for executor, to avoid cross-request state)
4. **SQL execution** — `conn.fetch(sql, *coerced_params)` with 30s timeout
5. **Parameter coercion** (`_coerce_params()`) — converts ISO date strings (e.g. `"2025-01-01"`) to `datetime.date` objects before asyncpg; on `DataError` / `InvalidTextRepresentation`, retries with raw params
6. **Row serialization** (`_serialize_row()`) — converts `Decimal` → `float`, `datetime`/`date` → ISO string, `bytes` → decoded string; all other types pass through
7. **Cache write** — serialized rows written to Redis as JSON; TTL from `settings.cache_ttl_seconds`
8. **Empty result** — returns `QueryResult(row_count=0, rows=[])` on any error (timeout, connection refused, SQL error); logs but never raises

### Edge Cases
- All validated_sql removed by validator → `raw_results = []` (executor runs 0 queries)
- Redis unavailable → cache miss; queries execute normally
- asyncpg timeout (>30s) → empty `QueryResult` logged; pipeline continues
- `DataError` on ISO date string param → retry with raw string (some DB drivers accept strings for DATE columns)

---

## Post-Executor Mismatch Guard

**File:** `backend/flow/mismatch_guard.py`  
**Called from:** `backend/flow/loan_flow.py` between A07 and A08

This is not a numbered agent but runs after A07 completes. It checks whether the results shape matches the expected intent:
- If intent is ranking/detail and results are all single-column `{total: N}` → marks state with a `mismatch_type: count_when_rows_expected` error, which A15 uses to write an honest message instead of fabricating a result narrative

---

## A08 — Data Quality Agent

**File:** `backend/agents/a08_quality.py`  
**Type:** Code (no LLM)

### INPUT / OUTPUT
- **Reads:** `state.raw_results`
- **Writes:** `state.quality_report` → `DataQualityReport`, `state.cleaned_data` → `list[dict]`

### Key Logic Steps
1. **Row merge** — flattens all subquery results into one list; tags each row with `_subquery_id` for A09 join strategy
2. **Null counting** — per-column null count and percentage
3. **IQR outlier detection** — Q1/Q3 quartile method on numeric columns; requires ≥ 4 values; caps at 10 reported outlier values
4. **Null imputation** — numeric columns with null% < 30%: fill with median; string columns: fill with mode; date columns: skipped
5. **Consistency checks**: (a) negative amounts → severity "error" + row removed; (b) disbursed > approved amount → warning, row kept; (c) future dates in historical columns → warning, row kept
6. **Quality grading**: excellent (<5% avg null, 0 errors), good (<15%, ≤2), fair (<30%, ≤5), poor (else), empty (0 rows or 0 results)

---

## A09 — Normalizer Agent

**File:** `backend/agents/a09_normalizer.py`  
**Type:** Code (no LLM)

### INPUT / OUTPUT
- **Reads:** `state.cleaned_data`, `state.query_plan`, `state.enriched_context`
- **Writes:** `state.normalized_data` → `list[dict]`, `state.data_metadata` → `DataMetadata`

### Key Logic Steps
1. **Merge strategy** from `query_plan.merge_strategy`:
   - `none` / `union` / `concat` → strip internal `_subquery_id` tags
   - `join` → group rows by `_subquery_id`, left-join on `merge_key`; column name collisions prefixed with `{sq_id}_`; None `merge_key` falls back to concat
2. **Type inference** (priority order):
   - Known date columns (exact match first): `created_at`, `submitted_at`, `disbursed_at`, `assessment_date`, `default_date`, `snapshot_date`, `month`
   - Percentage name hints: columns containing `percentage`, `rate`, `ratio`, `_pct`
   - Currency name hints: columns containing `amount`, `disburs`, `exposure`, `outstanding`, `recovery`, `provision`
   - Count/ID hints: columns containing `count`, `_id`, `_score`, `_days`, `_seconds`, `_months`
   - Value-based 80% threshold: 80%+ parseable as float → `number`; 80%+ parseable as date → `date`
3. **Display label generation** (`_snake_to_title()`) — strips prefixes (`total_`, `avg_`, `sum_`, `count_`), converts `snake_case` to `Title Case`
4. **Column classification** as metric vs dimension:
   - `group_by` columns → forced to `is_dimension=True, is_metric=False`
   - Date columns → dimension
   - Cardinality fallback: if primary_dimension has only 1 unique value, switches to the most-variant non-date dimension
5. **Dimension cardinalities** — counts unique values per dimension column; `high_cardinality_warning=True` if any dimension > 50 unique values
6. **Intent-based sorting**: trend → `time_column ASC`; ranking → `primary_metric DESC` (numeric sort); comparison → `primary_dimension ASC`; explicit `sort_by` from enriched_context parsed as `{col}_{dir}`

---

## A10 — Insight Generator Agent

**File:** `backend/agents/a10_insight.py`  
**System prompt:** `backend/prompts/insight_system.txt`  
**Type:** LLM (extends BaseAgent)

### INPUT / OUTPUT
- **Reads:** `state.normalized_data`, `state.data_metadata`, `state.enriched_context`, `state.prompt`
- **Writes:** `state.insights` → `list[InsightCard]` (1–4 cards)

### Key Logic Steps
1. **Empty guard** — returns `[InsightCard(title="No Data Available", severity="neutral")]` without LLM call
2. **Column stats** (`_compute_column_stats()`) — min, max, mean, count; half-vs-half trend detection (>5% threshold): increasing | decreasing | stable; `change_pct`
3. **Data summary** (`_build_data_summary()`) — compact text: row/col counts, date range, per-metric stats, sample rows (all if ≤5; else first 3 + last 2)
4. **LLM call** with data summary + intent + original query
5. **Response parsing** — handles both JSON array and `{"insights": [...]}` / `{"cards": [...]}` shapes; validates each card via `InsightCard.model_validate()`
6. **Cap at 4 insights**

### Fallback
Programmatic: `_generate_fallback_insights()` produces (a) row-count insight + (b) primary metric trend insight using pre-computed stats; no LLM call needed

---

## A11 — Widget Selector Agent

**File:** `backend/agents/a11_widget_select.py`  
**Type:** Code (scored rule engine, no LLM)

### INPUT / OUTPUT
- **Reads:** `state.data_metadata`, `state.enriched_context`, `state.widget_spec` (for `resolved_preferred_widget` override)
- **Writes:** `state.widget_spec` → `WidgetSpec`

### Key Logic Steps
1. **User preference override** — if `enriched_context.resolved_preferred_widget` is a valid chart type, uses it directly
2. **Signal extraction** (`_extract_signals()`) — builds `WidgetSignals` from metadata and context:
   - `row_count`, `col_count`, `has_time_col`, `has_two_dims`, `has_negatives`, `group_by_count`, `metric_count`, `intent`, `cardinality`
3. **Scored rule engine** (`_score_candidates()`) — all 8 chart types start at 0; ~30 additive rules:
   - **Base affinity**: `_INTENT_AFFINITY` matrix (e.g. trend → line_chart +1.0)
   - **KPI/line**: single-row/single-metric, summary/kpi intent → kpi_card boost
   - **Bar**: 2–20 rows + ranking/comparison intent + no time column
   - **Pie**: distribution intent + 2–8 categories + no negatives
   - **Stacked bar**: 2+ metrics + no time column → bonus
   - **Table**: 3+ metrics or 50+ rows → data_table preference
   - **Scatter**: exactly 2 numeric metrics + no group_by
   - **Heatmap**: 2 dimension columns + comparison intent
4. **Highest-scoring type** wins; ties broken by order in candidates list
5. **Title/subtitle generation** (`_generate_title()`) — 7 intent-based templates; subtitle adds row count + quality warning for fair/poor data
6. **Layout** — `kpi_card` → `"half"`; all others → `"full"`

---

## A12 — Data Mapper Agent

**File:** `backend/agents/a12_data_mapper.py`  
**Type:** Code (no LLM)

### INPUT / OUTPUT
- **Reads:** `state.normalized_data`, `state.data_metadata`, `state.widget_spec`, `state.insights`, `state.enriched_context`
- **Writes:** `state.widget_payload` → `WidgetPayload`

### Key Logic Steps
Per-widget mapper dispatched by `_MAPPERS[widget_type]`:
- **line_chart** → `{data: [...], lines: [...], xKey, yKeys, xLabel, yLabel}` — dimension values formatted with `_snake_to_title()`
- **bar_chart** → `{data, bars, nameKey, horizontal}` — horizontal for ranking intent; per-bar Cell colors; dimension values formatted
- **stacked_bar** → `{data, bars, nameKey, stackId}` — multiple metric series stacked
- **pie_chart** → `{data: [{name, value}], nameKey, valueKey}` — dimension values formatted
- **kpi_card** → `{cards: [{label, value, delta, deltaDirection, icon}]}` — KPI delta extracted from matching `InsightCard.metric`; max 4 cards; Indian currency formatting (Cr/L/K)
- **data_table** → `{columns: [{key, label, type}], rows: [...], paginate: true}`
- **scatter** → `{data, xKey, yKey, nameKey, xLabel, yLabel}`
- **heatmap** → `{rows, cols, data: [[values]], rowLabel, colLabel, valueLabel}`

**Data shape validation** (`_validate_data_shape()`) — 8 post-pick rules:
- bar with < 2 rows → kpi_card or data_table
- pie with > 8 categories → bar_chart
- pie with negative values → bar_chart
- line with < 3 data points → bar_chart or kpi_card
- kpi with no data → data_table
- stacked_bar with < 2 series → bar_chart
- scatter with < 5 data points → data_table
- heatmap with < 4 cells → data_table

On fallback override: re-maps data with the new widget type + updates `state.widget_spec.type`

---

## A13 — Render Prep Agent

**File:** `backend/agents/a13_render_prep.py`  
**Type:** Code (no LLM)

### INPUT / OUTPUT
- **Reads:** `state.widget_payload`, `state.widget_spec`, `state.normalized_data`, `state.quality_report`
- **Writes:** `state.render_ready = True` (always), may modify `state.widget_payload` and `state.widget_spec`

### Key Logic Steps
1. **Empty data guard** — if `normalized_data` is empty or `widget_payload.empty=True`:
   - Sets `props["emptyState"] = "No data found for your query."` and returns immediately
2. **Prop validation** (`_validate_props()`) — checks `_REQUIRED_PROPS[widget_type]` and `_NON_EMPTY_LIST_PROPS`
3. **Fallback to data_table** on validation failure:
   - Rebuilds payload as data_table (`_build_fallback_table()`)
   - Appends `" (Table View)"` to `widget_spec.title` (only if not already present)
   - Logs validation error to `state.errors` (type="validation")
4. **Quality warning** — if `quality_report.overall_quality == "poor"`, adds `props["qualityWarning"] = "Data quality is poor..."` to current payload
5. Always sets `state.render_ready = True`

---

## A14 — Audit Agent (runs at step 15)

**File:** `backend/agents/a14_audit.py`  
**Type:** Code (no LLM)

### INPUT (reads from LoanState)
- All populated fields: `run_id`, `session_id`, `user_id`, `user_role`, `branch_id`, `prompt`, `started_at`, `attempt_number`
- `state.nlu`, `state.enriched_context`, `state.response_text`, `state.follow_up`
- `state.widget_spec`, `state.widget_payload`, `state.insights`, `state.quality_report`
- `state.agent_timings`, `state.total_tokens`, `state.errors`

### OUTPUT (writes to external DB, not LoanState)
Writes 4 tables in FK-safe order via direct asyncpg connection to audit_db:
1. `pipeline_runs` — one row per execution (ON CONFLICT DO NOTHING for idempotency)
2. `agent_steps` — one row per entry in `state.agent_timings`; FK to `pipeline_runs.run_id`
3. `conversations` — one row: `turn_number = MAX(turn) + 1` per session; `system_response` JSONB contains full widget + insights + response text; `intent` from `enriched_context`
4. `security_events` — one row per `state.errors` entry where `type == "security"`

### Key Design
- **Fire-and-await**: `loan_flow.py` awaits the audit step (not `create_task`) so audit writes complete before the API response is returned (prevents race condition in multi-turn follow-ups)
- **Always-audit**: `run_pipeline()` `try/finally` ensures audit runs even on pipeline failure
- **Never crashes pipeline**: entire `_log_audit()` is wrapped in `try/except`; any DB error is logged but not re-raised

---

## A15 — Response Composer Agent (runs at step 14)

**File:** `backend/agents/a15_response.py`  
**System prompt:** `backend/prompts/response_system.txt`  
**Type:** LLM (extends BaseAgent) — or code-only for guard conditions

### INPUT (reads from LoanState)
- `state.normalized_data`, `state.data_metadata`
- `state.widget_spec`, `state.widget_payload`
- `state.insights`
- `state.errors`
- `state.prompt`, `state.enriched_context`

### OUTPUT (writes to LoanState)
- `state.response_text` — narrative answer (string)
- `state.follow_up` — follow-up question suggestion (string)

### Key Logic Steps
1. **Security/blocking error guard** — checks `state.errors` for blocking errors (type="security", excluding validation/nlu warnings); if found, returns fixed error message without LLM call
2. **Empty data guard** — if `normalized_data` is empty, returns "I wasn't able to find relevant data..." message without LLM call (0 tokens)
3. **Mismatch guard** — if `state.errors` contains `mismatch_type: count_when_rows_expected`, adds honest caveat to response
4. **LLM call** — system prompt provides 8 widget-type phrases, instruction to weave in top insight, professional tone, no-hallucination rule
5. **follow_up fallback** — if LLM returns empty `follow_up`, defaults to `"Would you like to explore this further?"`

### Programmatic Fallback (`_build_fallback()`)
- Constructs text from widget phrase + widget title + first insight body + row count
- Intent-based follow_up: trend → "see by branch?", ranking → "details for the top result?", comparison → "drill into specifics?"

---

## Pipeline Error Classification

After all agents complete, `classify_pipeline_result()` in `backend/flow/error_handler.py` determines the final status:

| Status | Condition |
|--------|-----------|
| `security_block` | Any error with `type="security"` |
| `failed` | Any error with `severity="error"` (excluding warn-level) |
| `empty_result` | `raw_results` all empty AND `normalized_data` empty |
| `partial` | `render_ready=True` but some non-blocking warnings present |
| `success` | `render_ready=True`, no blocking errors |

**Warn-level errors that do NOT cause `failed` or `partial`:**
- `entity_ungrounded` — unknown entity values
- `low_confidence` — NLU confidence < 0.6
- `schema_retry_success` — validation resolved on retry
- `validation` type (from A13 render prep fallback)

## Auto-Retry Logic

In `backend/flow/loan_flow.py`:
- After `classify_pipeline_result()`, if result is `empty_result` and `settings.enable_auto_retry=True` and `state.attempt_number < 2`
- Creates a fresh `LoanState` with `attempt_number=2` and the same `session_id`, `user_id`, `prompt`
- Runs the full 15-agent pipeline again
- Only one retry maximum (`max_pipeline_retries=1`)
- Does not retry on `security_block` or `failed`
