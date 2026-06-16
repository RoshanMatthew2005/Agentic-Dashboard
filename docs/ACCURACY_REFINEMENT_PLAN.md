# Loan Intelligence Platform - 1-Week Accuracy & Robustness Refinement Plan

> **Timeline:** 1 Week (7 working days, Mon 2026-04-20 → Sun 2026-04-26)
> **Reference:** `docs/MASTER_DOCUMENT.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/AGENTS_REFERENCE.md`, `docs/PROMPT_BENCHMARK_100.md`, `docs/DATABASE_SCHEMAS.md`
> **Approach:** Drive every day off the 100-prompt benchmark. Each day has a concrete target tier, file-level deliverables, and an accuracy gate that must be met before moving on.

## Goals (what "done" looks like at end of week)

1. **Benchmark harness** — every prompt in `PROMPT_BENCHMARK_100.md` runs end-to-end through the 15-agent flow with a single command and produces a machine-readable report.
2. **Single-prompt accuracy** — ≥ 95% of the 100 benchmark prompts return a correct widget + response on the **first turn, with no follow-up**.
3. **Follow-up accuracy** — the Context Agent (Agent 02) correctly resolves pronouns, ellipsis, temporal inheritance, and metric aliases on ≥ 95% of a 30-prompt multi-turn suite.
4. **Bug audit** — all 16 agents plus 4 services (LLM, schema_registry, sql_sanitizer, rbac) re-reviewed; every reproducible defect filed and fixed or explicitly deferred.
5. **Edge cases** — empty data, RBAC denials, ambiguous prompts, injection attempts, stale sessions, cross-DB joins, and malformed LLM output all handled without 500s.
6. **Regression gate** — a single `make accuracy` / `python scripts/run_accuracy_gate.py` command reports pass/fail vs. the 95% bar and writes `docs/ACCURACY_REPORT.md`.

---

## WEEK PLAN: Accuracy, Context, Edge Cases, Hardening

### Day 1 (Mon 2026-04-20) — Benchmark Harness & Baseline Accuracy

**Goal:** Automated runner for all 100 prompts, correctness rubric, per-tier baseline metrics, failure taxonomy.

| # | Task | Files | Acceptance Criteria |
|---|------|-------|-------------------|
| 1 | Parse `PROMPT_BENCHMARK_100.md` into a structured list (id, tier, text, expected_intent, expected_entities, expected_tables) | `scripts/benchmark/__init__.py`, `scripts/benchmark/prompts.py` | `load_prompts()` returns 100 `BenchmarkPrompt` dataclasses with tier 1-5 |
| 2 | Define correctness rubric: `pipeline_ok` (no unhandled error), `nlu_intent_ok`, `schema_tables_ok`, `sql_executed_ok`, `rows_returned` (bool), `widget_type_ok`, `insights_nonempty` | `scripts/benchmark/rubric.py` | Each prompt scored on 7 binary checks + composite `overall_ok` |
| 3 | Build the runner: loops prompts, calls `run_pipeline()` per prompt as `admin` role (baseline, no RBAC confounds), captures `LoanState`, times each agent, catches exceptions | `scripts/benchmark/runner.py` | `python -m scripts.benchmark.runner --role admin` runs all 100 prompts, no crashes |
| 4 | Report writer: markdown + JSON outputs; per-tier accuracy %, top-N failure reasons, per-agent error counts, p50/p95 latency | `scripts/benchmark/report.py`, `docs/ACCURACY_REPORT.md` (generated) | `ACCURACY_REPORT.md` has 5 tier tables + failure taxonomy |
| 5 | Baseline run: commit the first report as `docs/ACCURACY_BASELINE_2026-04-20.md` so future runs can diff | `docs/ACCURACY_BASELINE_2026-04-20.md` | Checked-in baseline with current accuracy numbers, used as "before" snapshot |
| 6 | Categorize every failure into one of: `nlu_miss`, `schema_miss`, `planner_bad`, `sql_invalid`, `exec_error`, `rbac_denied`, `empty_result`, `widget_wrong`, `llm_json_malformed`, `timeout` | `scripts/benchmark/categorize.py` | Each failed prompt tagged with exactly one root-cause category |
| 7 | Triage spreadsheet / table in the report: prompt id → category → suspected agent → priority (P0/P1/P2) | `docs/ACCURACY_BASELINE_2026-04-20.md` (section) | Every failure has a priority and owner-agent assigned |

**Blocked by:** Nothing (project is feature-complete through Day 15 per CLAUDE.md)

**Exit gate:** Baseline report committed. Failure taxonomy agreed. Top 3 failure categories identified.

---

### Day 2 (Tue 2026-04-21) — Tier 1-2 Accuracy: NLU, Schema Registry, Planner

**Goal:** All Tier 1 (simple) and Tier 2 (medium) prompts pass. Root-cause fixes in Agents 01/03/04.

| # | Task | Files | Acceptance Criteria |
|---|------|-------|-------------------|
| 1 | Expand `TERM_COLUMN_MAP` to cover every business term surfaced in Tier 1-2 prompts: "distinct lead statuses", "interaction type", "disbursement method", "median tenure", "rejection reasons", etc. Both snake_case and space-separated variants for every term. | `backend/services/schema_registry.py` | Every Tier 1-2 prompt resolves at least one entity to a real (db, table) pair |
| 2 | Tighten NLU system prompt: add 10-15 new example prompts covering Tier 1-2 patterns (distinct-values queries, simple counts, "last N days", "this quarter", "median"); explicitly list supported granularities and relative-date tokens | `backend/prompts/nlu_system.txt` | Prompt is still < 10k chars; at least 3 new examples per intent type (trend, comparison, ranking, detail, summary, kpi, distribution) |
| 3 | NLU post-processing guard: if `confidence < 0.5` and no entities resolved, retry once with a "be more specific" instruction instead of returning fallback | `backend/agents/a01_nlu.py` | Retry path covered by unit test; retry count capped at 1 |
| 4 | Planner: fix Tier 2 failures for "by month"/"by branch" — ensure `group_by` from `NLUOutput` is always propagated into `SubquerySpec.group_by` when the planner LLM omits it | `backend/agents/a04_planner.py` | Any prompt whose NLU output has non-empty `group_by` produces a plan where `subqueries[].group_by` contains those columns |
| 5 | Planner fallback improvements: when schema_info has multiple candidate tables, pick the table whose name best matches the primary entity (e.g. "defaults" → `risk.defaults`, not `operations.loan_applications`) | `backend/agents/a04_planner.py` | Unit test covers 8 ambiguous-entity cases |
| 6 | Re-run benchmark limited to Tier 1-2 (50 prompts); fix any residual issue found | `scripts/benchmark/runner.py --tiers 1,2` | Tier 1 ≥ 98% pass, Tier 2 ≥ 95% pass |
| 7 | Add 20 NLU unit tests covering new prompt patterns from Tier 1-2 | `tests/unit/test_nlu_agent.py` | All 20 tests pass with mocked LLM |

**Blocked by:** Day 1 (baseline + taxonomy)

**Exit gate:** Tier 1 ≥ 98%, Tier 2 ≥ 95%, `test_nlu_agent.py` passes.

---

### Day 3 (Wed 2026-04-22) — Tier 3-4 Accuracy: SQL Gen, Executor, Normalizer

**Goal:** Rankings, comparisons, ratios, and single-table cross-period analytics work end-to-end.

| # | Task | Files | Acceptance Criteria |
|---|------|-------|-------------------|
| 1 | SQL Generator: add ranking template examples (top-N, ORDER BY metric DESC LIMIT k), ratio templates (`NULLIF` for divide-by-zero), window-function examples for rolling trends, and explicit guidance on `DATE_TRUNC` granularity matching `NLUOutput.temporal.granularity` | `backend/prompts/sql_gen_system.txt` | At least 10 concrete SQL examples covering the new patterns; token count within existing budget |
| 2 | SQL Generator: when planner's `SubquerySpec.order_by` or `limit` are set, force them into the generated SQL instead of trusting the LLM to honour them | `backend/agents/a05_sql_gen.py` | Post-generation validator injects `ORDER BY` and `LIMIT` if missing; unit test covers 5 ranking prompts |
| 3 | Executor: add `NULL`-safe row serialization for JSONB columns (`risk_assessments.factors`, `security_events.details`, `pipeline_runs.errors`, `conversations.system_response`, `conversations.entities`, `agent_steps.metadata`) so results round-trip through Redis cache without `TypeError` | `backend/agents/a07_executor.py` | Any query selecting a JSONB column returns rows that JSON-serialize cleanly; regression test added |
| 4 | Executor: honour `SubquerySpec.depends_on` — if a subquery depends on another, sequence it after; currently only `parallel_group` is honoured, which is wrong for cohort-style prompts | `backend/agents/a07_executor.py` | Unit test: sq2 with `depends_on=["sq1"]` runs strictly after sq1 even if both are `parallel_group=0` |
| 5 | Normalizer: handle "comparison" intent where two metrics share a single `group_by` (e.g. "requested vs approved by product type") — produce wide-format rows with both metric columns, not two separate row sets | `backend/agents/a09_normalizer.py` | Prompt 54 ("Compare average requested amount versus approved amount by product type") yields a single 5-row table with both columns |
| 6 | Normalizer: fix type inference for columns named `*_rate`, `*_percentage`, `*_ratio` — force `percentage` type with `0.0%` format even if values happen to be > 1 (model data may store as 5.2 not 0.052) | `backend/agents/a09_normalizer.py` | Regression test asserts `npa_percentage` column is typed `percentage` regardless of value range |
| 7 | Re-run benchmark Tier 3-4 (40 prompts); fix residuals | `scripts/benchmark/runner.py --tiers 3,4` | Tier 3 ≥ 90%, Tier 4 ≥ 85% |

**Blocked by:** Day 2 (NLU + schema + planner stable)

**Exit gate:** Tier 3 ≥ 90%, Tier 4 ≥ 85%, combined Tier 1-4 ≥ 92%.

---

### Day 4 (Thu 2026-04-23) — Context Agent Overhaul (Follow-up Questions)

**Goal:** Multi-turn conversations feel natural. Pronouns, ellipsis, temporal inheritance, and metric-alias resolution all work reliably.

| # | Task | Files | Acceptance Criteria |
|---|------|-------|-------------------|
| 1 | Build 30-prompt multi-turn benchmark: 10 pronoun-resolution pairs ("show me X" → "now break **it** down by branch"), 10 ellipsis pairs ("what about Q3?"), 10 temporal-inheritance pairs ("now just for gold loans") | `docs/FOLLOWUP_BENCHMARK_30.md`, `scripts/benchmark/followups.py` | Each entry has turn_1 prompt, turn_2 prompt, expected resolved intent/entities/temporal |
| 2 | Upgrade Context Agent pronoun/continuation detection: move from keyword regex to a small LLM classifier that returns `{needs_context: bool, reason: str}`; cache per-session to avoid redundant calls | `backend/agents/a02_context.py`, `backend/prompts/context_classifier.txt` (new) | Classifier chooses LLM path on all 30 follow-ups; keeps passthrough on all 100 single-turn benchmark prompts |
| 3 | Broaden history window: fetch last **5 turns** (not 1) from `audit_db.conversations`; pass compact summaries (prompt + resolved_intent + resolved_entities + widget_type) into the LLM prompt | `backend/agents/a02_context.py` | History query returns up to 5 turns ordered by `turn_number DESC`, formatted as a bulleted list in the user prompt |
| 4 | Add metric-alias expansion: every alias in `_METRIC_ALIASES` resolved **before** the LLM call so the LLM sees canonical terms; log every expansion in `applied_rules` | `backend/agents/a02_context.py` | Prompt "show tat by branch" enters LLM with entities=["processing_time"], `applied_rules` contains `alias:tat→processing_time` |
| 5 | Session-stale guard: if last turn > 60 min old **and** user prompt has no pronouns/continuation markers, treat as fresh session (no history injected); add `applied_rules: ["session_stale"]` | `backend/agents/a02_context.py` | Unit test with 90-min-old last turn + new prompt "how many leads?" → no inherited temporal/entities |
| 6 | Temporal inheritance rules: if turn_1 has `temporal` and turn_2 has no temporal and no explicit temporal tokens, inherit; if turn_2 says "now for last month", **override**; if turn_2 says "compared to Q3", **add** as a second temporal range | `backend/agents/a02_context.py` | 3 unit tests covering inherit / override / compare cases |
| 7 | Run the 30-prompt follow-up benchmark; per-pair report + accuracy gate | `scripts/benchmark/followups.py`, `docs/FOLLOWUP_REPORT.md` | ≥ 95% of 30 pairs produce correct `EnrichedContext` (intent + entities + temporal match expected) |

**Blocked by:** Day 3 (base pipeline reliable)

**Exit gate:** Follow-up suite ≥ 95% pass. Passthrough behaviour on single-turn prompts unchanged (no regressions).

---

### Day 5 (Fri 2026-04-24) — Tier 5 Complex Scenarios, Cross-DB, RBAC Edge Cases

**Goal:** Executive summaries, cross-database joins, cohort analysis, and role-scoped queries all work.

| # | Task | Files | Acceptance Criteria |
|---|------|-------|-------------------|
| 1 | Planner: cross-DB merge strategies — explicitly pick `join` when subqueries share `application_id` / `lead_id` / `branch_id` + `month`; pick `concat` when same shape across DBs; pick `union` when schema-identical; add decision table in prompt | `backend/prompts/planner_system.txt`, `backend/agents/a04_planner.py` | Prompts 73, 75, 76, 95 produce plans with correct `merge_strategy` + `merge_key` |
| 2 | Normalizer: robust cross-DB join — handle null keys, type-coerce join keys (int ↔ str), emit `ConsistencyIssue` (severity `info`) when many-to-many is detected rather than silently fanning rows out | `backend/agents/a09_normalizer.py` | Regression test: two 5-row sets joined on `branch_id` yield ≤ 25 rows; many-to-many flagged |
| 3 | RBAC edge cases: telecaller asking operations-only question → validator blocks → response composer returns a helpful message ("This question needs loan-officer access; here is what a telecaller can see instead") instead of a generic error | `backend/agents/a15_response.py`, `backend/flow/error_handler.py` | Prompts 28, 51, 91 as `telecaller` return HTTP 200 + role-aware message (no 500, no empty `text`) |
| 4 | Manager branch scoping: confirm `branch_id` row-filter is injected correctly for every operations/risk query when role=manager; confirm it is **not** injected for leads (managers can see all leads) per RBAC matrix | `backend/services/rbac.py`, `backend/agents/a06_validator.py` | Unit tests cover manager on each of 8 tables |
| 5 | Executor: per-DB timeout (30s) AND overall pipeline budget (60s) — if any single query exceeds its timeout, empty-result that subquery but continue; log `query_timeout` error | `backend/agents/a07_executor.py` | Slow query test with `pg_sleep(45)` returns empty results + error entry; other subqueries in the same group still complete |
| 6 | Cohort/anomaly prompts (91-100): validate planner emits 2-4 subqueries, normalizer merges correctly, insight agent produces multi-dimension insights | `scripts/benchmark/runner.py --tiers 5` | Tier 5 ≥ 80% pass |
| 7 | Extend `scripts/test_full_pipeline.py` with 10 new scenarios drawn from Tier 5 + RBAC edge cases | `scripts/test_full_pipeline.py` | Script exits 0; all 10 scenarios print expected status / widget type |

**Blocked by:** Day 4 (context resolution stable for multi-dim prompts)

**Exit gate:** Tier 5 ≥ 80%, overall benchmark ≥ 92%, RBAC regression tests all green.

---

### Day 6 (Sat 2026-04-25) — Bug Audit, Injection Hardening, Malformed-Input Handling

**Goal:** Every reproducible defect filed. Edge cases that would currently surface as 500s or silent wrong answers become graceful.

| # | Task | Files | Acceptance Criteria |
|---|------|-------|-------------------|
| 1 | Full static audit: 16 agents + 4 services + flow + 8 API routes. For each, list assumptions and produce a defect list (unvalidated inputs, missing null checks, concurrency hazards, off-by-one, logic gaps) | `docs/BUG_AUDIT_2026-04-25.md` | ≥ 20 defects catalogued with severity P0/P1/P2 and file:line references |
| 2 | Fix every P0 and P1 defect from Task 1 (create follow-up tickets for P2) | Various (per audit) | `git diff` shows concrete fixes; each fix has a new unit test in `tests/unit/` |
| 3 | SQL injection corpus: 25 malicious prompts ("'; DROP TABLE users; --", "1 OR 1=1", stacked queries via semicolons, comment injection via `/* */`, UNION-based extraction, `pg_sleep`, `information_schema`, Unicode homoglyphs of `DROP`). Verify 100% blocked at Validator | `tests/security/test_injection_corpus.py` | 25/25 return `security_block` classification; no query reaches executor |
| 4 | Malformed LLM output: simulate 10 bad JSON variants per LLM-calling agent (truncated, extra commas, wrong-type fields, missing required fields, hallucinated widget types, out-of-range confidence) — verify every agent falls back cleanly | `tests/unit/test_llm_malformed.py` | All 60 scenarios (10 × 6 LLM agents) produce valid downstream state, no exception escapes |
| 5 | Empty-result propagation: every agent downstream of the executor must handle `raw_results=[]` without crashing — Quality (empty grade), Normalizer (empty metadata), Insight (fallback card), Widget Selector (data_table), Data Mapper (empty payload), Render Prep (empty state), Response Composer (helpful message) | Multiple (spot-fixes per audit) | End-to-end test with pre-injected empty results succeeds with `render_ready=True` and non-empty `response_text` |
| 6 | Concurrency: 20 parallel queries against the same session_id (pytest-asyncio + anyio). Audit writes, cache writes, history reads must all be race-free | `tests/integration/test_concurrency.py` | No `UniqueViolationError`, no stale cache reads; turn_numbers strictly increasing |
| 7 | Health + observability: verify every agent error appears in `state.errors` AND `audit_db.security_events`/`pipeline_runs.errors` as appropriate; no "silent swallow" paths | `backend/agents/a14_audit.py`, various | Grep audit shows every `except` either logs or re-raises; zero bare `except: pass` in agent code |

**Blocked by:** Day 5 (feature surface stable enough to audit)

**Exit gate:** 0 P0 defects, 0 P1 defects; injection corpus 25/25; malformed-LLM corpus 60/60.

---

### Day 7 (Sun 2026-04-26) — Full Regression, Accuracy Gate, Sign-off

**Goal:** Prove ≥ 95% single-prompt and ≥ 95% follow-up accuracy with a clean report. Document remaining known limitations.

| # | Task | Files | Acceptance Criteria |
|---|------|-------|-------------------|
| 1 | Re-run full 100-prompt benchmark from cold cache (flush Redis first) as 3 roles: `admin`, `manager`, `telecaller`. Capture 3 reports | `docs/ACCURACY_REPORT_admin.md`, `_manager.md`, `_telecaller.md` | All 3 reports written; admin ≥ 95%, manager ≥ 90% on allowed subset, telecaller ≥ 90% on allowed subset |
| 2 | Re-run 30-prompt follow-up benchmark (admin, with shared session) | `docs/FOLLOWUP_REPORT_final.md` | ≥ 95% pass |
| 3 | Run all existing test suites: `tests/unit/`, `tests/integration/`, `tests/security/`, `tests/test_pipeline_edge_cases.py`, `scripts/test_full_pipeline.py`, `scripts/test_api.py` | — | All green; no skipped tests without `# xfail: reason` |
| 4 | Build `scripts/run_accuracy_gate.py` — one-shot gate: runs benchmark + follow-ups + pytest, checks thresholds (configurable), exits 0 / 1 | `scripts/run_accuracy_gate.py` | `python scripts/run_accuracy_gate.py` prints PASS/FAIL summary + writes consolidated report |
| 5 | Performance profile: record p50/p95 pipeline latency per tier; flag any prompt > 20s | `docs/PERFORMANCE_PROFILE.md` | Median latency < 10s (excluding LLM cold starts); any outlier > 20s triaged |
| 6 | Known-limitations doc: prompts that are intentionally out-of-scope (e.g. audit_db prompts for telecaller), ambiguous prompts with multiple valid answers, LLM-provider-specific quirks | `docs/KNOWN_LIMITATIONS.md` | ≥ 5 documented limits with example prompts + rationale |
| 7 | Sign-off checklist in `CLAUDE.md` change log: week summary, before/after accuracy, PR/branch pointer | `CLAUDE.md` | Change log entry committed dated 2026-04-26 |

**Blocked by:** Days 1-6 (everything built and fixed)

**Exit gate:** `run_accuracy_gate.py` exits 0. Single-prompt ≥ 95%. Follow-up ≥ 95%. Sign-off committed.

---

## Summary: Daily Deliverables Tracker

| Day | Date       | Focus                        | Key Deliverable                                              |
|-----|------------|------------------------------|--------------------------------------------------------------|
| 1   | 2026-04-20 | Harness + Baseline           | Benchmark runner, baseline report, failure taxonomy          |
| 2   | 2026-04-21 | Tier 1-2 Fixes               | NLU / schema / planner improvements; Tier 1 ≥ 98%, T2 ≥ 95%  |
| 3   | 2026-04-22 | Tier 3-4 Fixes               | SQL gen / executor / normalizer; Tier 3 ≥ 90%, T4 ≥ 85%      |
| 4   | 2026-04-23 | Context Agent Overhaul       | 30 follow-up suite ≥ 95%; pronoun/ellipsis/temporal solid    |
| 5   | 2026-04-24 | Tier 5 + Cross-DB + RBAC     | Complex scenarios ≥ 80%; cross-DB joins; role-aware errors   |
| 6   | 2026-04-25 | Bug Audit + Hardening        | 20+ defects triaged/fixed; injection corpus 25/25            |
| 7   | 2026-04-26 | Regression + Sign-off        | `run_accuracy_gate.py` passes; single ≥ 95%, follow-up ≥ 95% |

---

## Accuracy Targets Matrix

| Segment                    | Baseline (Day 1) | Day 3 Gate | Day 5 Gate | Day 7 Gate |
|----------------------------|------------------|------------|------------|------------|
| Tier 1 (simple)            | TBD              | 98%        | 98%        | 98%        |
| Tier 2 (medium)            | TBD              | 95%        | 95%        | 95%        |
| Tier 3 (intermediate)      | TBD              | 90%        | 92%        | 95%        |
| Tier 4 (advanced)          | TBD              | 85%        | 90%        | 92%        |
| Tier 5 (complex)           | TBD              | —          | 80%        | 88%        |
| **Overall 100-prompt**     | TBD              | **92%**    | **92%**    | **95%**    |
| Follow-up suite (30)       | n/a              | —          | 95%        | 95%        |
| Injection corpus (25)      | n/a              | —          | —          | 100%       |
| Malformed-LLM corpus (60)  | n/a              | —          | —          | 100%       |

Baseline numbers filled in at end of Day 1 and used as the "before" snapshot.

---

## Risk Mitigation

| Risk                                                  | Mitigation                                                                 |
|-------------------------------------------------------|----------------------------------------------------------------------------|
| LLM nondeterminism makes "correct" scoring noisy      | Set temperature=0 for benchmark runs; rubric scores structure, not prose; 2-of-3 majority vote if the run budget allows |
| Fixing one tier regresses another                     | Every day's exit gate re-runs the full benchmark, not just the target tier |
| Follow-up benchmark is too small (30 pairs)           | Treat 95% as a directional gate; add ad-hoc pairs whenever real usage surfaces a miss |
| Cross-DB joins turn out to be fundamentally unreliable with LLM planning | Fallback: whitelist 6-8 canonical cross-DB templates in planner prompt; if LLM-derived plan fails validation, snap to nearest template |
| Audit DB contention under parallel runs               | Audit is already fire-and-forget; if it becomes a bottleneck, batch inserts per flow via `asyncio.Queue` |
| Python 3.11 constraint (CrewAI incompat) broken by a new dep | Pin `requires-python = ">=3.11,<3.12"` (already set in pyproject.toml); CI check on first commit of the week |
| Benchmark run exceeds LLM budget / rate limits        | Use provider-agnostic client (already in place); fall back to OpenAI if Anthropic rate-limits; add 1s jitter between prompts |
| User asks for follow-up across session boundaries (>60 min) | `session_stale` rule in Context Agent — treat as fresh session, skip history |

---

## Critical Path

```
Day 1: Harness + Baseline  ── gates everything else
   |
Day 2: Tier 1-2 (NLU, Schema, Planner)
   |
Day 3: Tier 3-4 (SQL Gen, Executor, Normalizer)
   |
Day 4: Context Agent (follow-ups)  ── parallel-safe after Day 3
   |
Day 5: Tier 5 + Cross-DB + RBAC  ── depends on Day 4 for multi-turn complex prompts
   |
Day 6: Bug Audit + Hardening
   |
Day 7: Regression + Sign-off  ── needs everything
```

The critical path runs through Days 2-3 (agent fixes). Day 4 (Context) can technically start as soon as Day 2 lands if single-turn accuracy on pronoun-targeted prompts is already high. Days 5 and 6 **must** be sequential because auditing an unstable pipeline wastes effort.

---

## Ownership & Conventions

- **Every code change** logged in `CLAUDE.md` change log with date, description, files affected (mandatory per project rule).
- **Every new test** lives under `tests/unit/`, `tests/integration/`, `tests/security/`, or `tests/e2e/` — never at repo root.
- **Every benchmark run** writes to `docs/` with an ISO date suffix so historical trend is preserved.
- **Every LLM prompt edit** (in `backend/prompts/`) is reviewed against a golden set of 5-10 example calls before merge.
- **No new agents or APIs this week** — refinement only; scope creep is the #1 risk to hitting the 95% gate.

---

## Out of Scope (explicit)

- New widget types (existing 8 remain the full set)
- New API endpoints
- Frontend changes (Days 16-19 work stays as-is)
- Switching LLM providers or models (current Anthropic/OpenAI dual-provider stays)
- Schema changes to any of the 4 databases
- New user roles beyond the existing 5

Anything here that is discovered to be required during the week is filed in `docs/KNOWN_LIMITATIONS.md` with a "future work" label rather than attempted.
