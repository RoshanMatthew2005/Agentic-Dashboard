# One-Week Improvement Plan — Agentic Architecture Accuracy

**Goal:** Raise the pipeline's correctness on **arbitrary natural-language prompts** so that for **any** user question, the system produces (a) the right SQL on the right database, and (b) the right widget rendering with the right data shape.

**North-Star Metric:** Pipeline Accuracy Score (PAS) measured on a 200-prompt golden benchmark:

```
PAS = w1·NLU_match + w2·Schema_match + w3·SQL_correct + w4·Widget_match + w5·Data_correct
```

Target by end of week: **PAS ≥ 0.90** (current baseline likely ~0.70 based on observed bug patterns).

---

## Current Pain Points (from change log + observed failures)

| Layer | Symptom |
|---|---|
| **NLU (A01)** | Column names mistaken for filters ("approved amount" → `status=approved`), "distinct/unique" misclassified, vague intents default to `summary` |
| **Schema+Plan (A03/A04)** | LLM picks wrong table when entity is ambiguous, drops `group_by` from plan, fallbacks pick wrong DB |
| **SQL Gen (A05)** | Returns aggregate when row-level was needed, wrong status values, missed temporal filters, COUNT(*) instead of metric AGG |
| **Normalizer (A09)** | Bar chart collapses because `primary_dimension` is single-valued, count columns formatted as currency |
| **Widget Selector (A11)** | KPI card for ranking results, table fallback even when chart possible |
| **End-to-end** | No automated regression — bug fixes ship blind, regressions resurface |

---

## Daily Plan

### Day 1 — Build the Evaluation Harness (no fix is real without a measurement)

Until we can score the system, every "fix" is anecdotal.

- Create `backend/eval/` package with:
  - `benchmark.py` — 200 hand-curated prompts spanning all 7 intents × 13 tables × 5 roles, each annotated with:
    - `expected_intent`, `expected_tables` (set), `expected_group_by`, `expected_metric_column`, `expected_widget_type`, `expected_row_count_range`, `expected_status` (success/empty/security_block)
  - `runner.py` — runs each prompt through `run_pipeline()`, compares output to expected, emits per-layer scores
  - `scorer.py` — per-prompt diff (NLU, schema, SQL, widget, data) + aggregate PAS
- Seed benchmark from `docs/PROMPT_BENCHMARK_100.md` + add 100 more (edge cases: typos, pronouns, multi-turn, ambiguous entities, role-restricted)
- Output: `docs/eval/baseline_report.md` with current scores per layer + per role
- **Deliverable:** `python -m backend.eval.runner --tag baseline` produces a scored report

**Acceptance:** Baseline PAS computed and documented. Failing prompts categorized by failure layer.

---

### Day 2 — NLU Robustness (A01)

The pipeline starts here; an `intent=summary` mistake is unrecoverable downstream.

- **Few-shot examples in `nlu_system.txt`:** add 20 worked examples covering tricky cases (column-name-not-filter, distinct→distribution, "top N" vs "show all", "average X" where X is column not aggregation, temporal pronouns, role-aware queries)
- **Confidence calibration:** when `confidence < 0.6`, route through a **clarification path** that asks the user a single follow-up instead of guessing
- **Entity grounding pre-check:** after NLU, before passing to A02, run a lightweight Python validator that flags entities not appearing in any known column/table/value list — surfaces hallucinated entities early
- **Synonym & alias expansion:** add a `backend/services/term_normalizer.py` that expands common business synonyms (NPA↔non-performing, TAT↔processing time, etc.) before NLU runs, so the LLM sees canonical terms
- **Tests:** extend `tests/test_pipeline_edge_cases.py` T01 block with 30 NLU-only assertions

**Acceptance:** NLU_match on benchmark improves by ≥10 points. Clarification path returns a typed follow-up question for low-confidence prompts.

---

### Day 3 — Schema + Planning Accuracy (A03/A04)

Today's merged `SchemaPlannerAgent` is the single highest-leverage component; one wrong table choice = wrong answer.

- **Schema retrieval augmentation:** before the LLM call, run a deterministic shortlist step:
  1. Token-match NLU entities against table/column names (case-insensitive substring + Levenshtein ≤2)
  2. Score each table by (entity match count + role permission)
  3. Pass **top-K=5** candidate tables (with full column lists + sample values) to the LLM instead of all 13
- **Schema validation post-LLM:** verify every column the LLM names actually exists in the resolved table; if not, retry once with the validation error appended to the prompt
- **Plan completeness check:** assert `group_by`/`metrics`/`order_by` consistency — e.g. ranking intent must have `order_by` set; trend must have time grain in `temporal`
- **Sample-value injection:** for low-cardinality dimensions (status, source, risk_category), include actual seed values in the schema context so LLM uses real status strings (`disbursed` not `approved`)
- **Tests:** add 50 schema-resolution test cases to `tests/test_schema_planner.py`

**Acceptance:** Schema_match on benchmark ≥ 0.95. Zero cases of LLM-named columns that don't exist.

---

### Day 4 — SQL Generation Self-Correction (A05)

EXPLAIN catches syntax; we need to catch **semantic** errors.

- **Two-pass generation:** keep current single LLM call but add a **critic pass**:
  1. Generate SQL (current behavior)
  2. Run EXPLAIN — if fails, retry with error (current behavior)
  3. **New:** run a "critic" LLM call: "Given prompt X and SQL Y, does this query answer the question? Return JSON {ok: bool, issue: string}". If `ok=false`, regenerate with critic's issue note
- **Dry-run on 10-row sample:** for queries that pass EXPLAIN but return suspicious shapes (0 rows when intent=trend, 1 row when intent=ranking), execute against a `LIMIT 10` clone first to confirm shape before final run
- **Template library:** create `backend/services/sql_templates.py` with parameterized SQL skeletons for the 7 intents (trend, ranking, distribution, comparison, kpi, detail, summary) — used as fallback when LLM call fails *and* as few-shot anchors in the prompt
- **Status-value awareness:** A05 prompt gets the actual distinct values for any filter column referenced — eliminates "approved" vs "disbursed" mismatches permanently
- **Tests:** golden SQL fixtures for 30 representative prompts; assert produced SQL is **structurally equivalent** (parse with `sqlparse`)

**Acceptance:** SQL_correct on benchmark ≥ 0.92. Zero cases of "COUNT(*) as total" when a real metric column was named.

---

### Day 5 — Widget Selection & Data Shape Validation (A09 + A11 + A12)

Right SQL, wrong widget = bad UX. Right SQL, broken bar chart = worse UX.

- **Formalize selection matrix:** rewrite `select_widget()` in `a11_widget_select.py` as a **scored rule engine** — every widget type gets a score from (intent, row_count, metric_count, dimension_count, has_time_column, dimension_cardinality); pick highest-score widget
- **Data-shape post-check in A12:** before returning payload, verify:
  - `bar_chart`: ≥2 distinct dimension values
  - `pie_chart`: row count ≤8, all values non-negative, sum > 0
  - `line_chart`: time column present, ≥3 points
  - `kpi_card`: row count ≤4, all metrics scalar
  - On fail → automatic downgrade to `data_table` with logged reason
- **Cardinality fallback already exists in A09** — extend: if `primary_dimension` cardinality > 30, suggest aggregation or pagination upstream
- **Number formatting registry:** centralize all column-type → format mappings (`_COUNT_HINTS`, `_CURRENCY_HINTS`, `_PERCENTAGE_HINTS`, `_DATE_HINTS`) into `backend/services/formatters.py` with explicit precedence rules — single source of truth for both backend (A09) and frontend
- **Tests:** add 40 widget-selection assertions covering all 8 widget types × edge cases

**Acceptance:** Widget_match on benchmark ≥ 0.95. Zero rendered widgets with empty bodies or all-zero series.

---

### Day 6 — Multi-Turn Context & Self-Correction Loop

The conversation memory (A02 + A14) is wired but under-tested.

- **Conversation context test suite:** 30 multi-turn scenarios in `tests/test_multiturn.py`:
  - Pronoun resolution ("show that by branch")
  - Temporal inheritance ("now for Q3")
  - Filter inheritance ("filter to personal loans" → next turn keeps filter)
  - Entity carry-over from follow-up chips
  - Session staleness (>60 min)
- **Pipeline-level retry on partial failure:** when `classify_pipeline_result()` returns `partial` (e.g. SQL ran but returned 0 rows), trigger one **automatic regeneration** with the empty-result signal added to context — often a column-name vs filter mistake recovers here
- **Followup-chip aware NLU:** when `prompt` text starts with a known follow-up chip pattern (`would you like…`, `can you show…`), inject a system note to NLU: "this is a chip; primary context is the previous turn" — prevents re-extraction failures
- **Audit trail enrichment:** add `pipeline_runs.attempt_number` column so we can measure how often retries help

**Acceptance:** Multi-turn test suite ≥ 95% pass. Demonstrated automatic recovery on at least 3 categories of partial-failure prompts.

---

### Day 7 — Observability, A/B Harness, & Sign-off

You can't improve what you can't see in production.

- **Per-agent accuracy dashboard:** new admin-only endpoint `GET /api/eval/recent` that returns the last N pipeline runs joined with their NLU/schema/widget outputs — surface in a new frontend `EvalPage`
- **Prompt-version A/B harness:** add `backend/services/prompt_version.py` — load the system prompt from `backend/prompts/{name}.txt` OR `backend/prompts/{name}.v2.txt` based on a `settings.prompt_variant` flag; run benchmark against both variants and diff scores
- **Regression CI:** add `scripts/run_benchmark.py` that runs the 200-prompt benchmark and **fails** if PAS drops by >2 points vs the last committed `docs/eval/baseline_report.md`
- **Playbook:** write `docs/PROMPT_DEBUGGING_PLAYBOOK.md` — step-by-step guide for diagnosing a misbehaving prompt: how to read agent inputs/outputs, where to look for entity mismatches, how to add a new term to the alias map, how to add a few-shot example
- **Final benchmark run:** target PAS ≥ 0.90, document per-role and per-intent breakdown in `docs/eval/week1_final_report.md`

**Acceptance:** End-to-end benchmark hits target. CI gate blocks regressions. Playbook merged.

---

## Cross-Cutting Conventions

- **No silent fallbacks:** every fallback path (LLM failure, EXPLAIN fail, widget downgrade) must append a structured entry to `state.errors` with `severity` so we can measure how often fallbacks fire in production
- **All new prompts go in `backend/prompts/`** and are version-controlled — no in-line strings in agent code
- **All new test cases go in `tests/`** and run on every commit via the existing pytest suite
- **Update `MEMORY.md` and `CLAUDE.md` change log** after each day's work

---

## Risk & Sequencing Notes

- **Day 1 must ship first** — every subsequent day is measured against the harness; without it, improvements are anecdotal
- Days 2-5 can ship independently and run in parallel (different agents) but should each end with a benchmark re-run to confirm forward progress
- Day 6's automatic retry is the highest-risk item — gate behind a `settings.enable_auto_retry` flag and measure latency impact before defaulting on
- Day 7's CI gate must be tunable — start at "warn", switch to "fail" once team is comfortable with the noise floor

---

## Deliverables Summary

| Day | Primary File(s) | Measurable Win |
|---|---|---|
| 1 | `backend/eval/` package, `docs/eval/baseline_report.md` | Baseline PAS published |
| 2 | `nlu_system.txt` v2, `term_normalizer.py` | NLU_match +10pts |
| 3 | `a04_planner.py` candidate shortlist, schema validator | Schema_match ≥0.95 |
| 4 | A05 critic pass, `sql_templates.py` | SQL_correct ≥0.92 |
| 5 | A11 scored rules, A12 shape validators, `formatters.py` | Widget_match ≥0.95 |
| 6 | `test_multiturn.py`, partial-failure retry | Recovery rate measurable |
| 7 | `EvalPage`, CI gate, `PROMPT_DEBUGGING_PLAYBOOK.md` | PAS ≥0.90, regression guard |
