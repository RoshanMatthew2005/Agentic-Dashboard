# Benchmark 200 Prompts — Complete Reference

All 200 annotated benchmark prompts from `backend/eval/benchmark.py`, organized into 16 categories.

Each entry: **ID | Prompt | Role | Expected Intent | Expected Widget**

For prompts using a non-admin role, the role is shown. Default role is **admin** (user_id=5).

---

## Category Summary

| Category | IDs | Count | Default Role |
|----------|-----|-------|--------------|
| Tier 1 — Simple | 1–25 | 25 | admin |
| Tier 2 — Medium | 26–50 | 25 | admin |
| Tier 3 — Intermediate | 51–70 | 20 | admin |
| Tier 4 — Advanced | 71–90 | 20 | admin |
| Tier 5 — Complex | 91–100 | 10 | admin |
| Typo / Alias / Informal | 101–115 | 15 | mixed |
| RBAC Security Blocks | 116–125 | 10 | mixed |
| Distribution → Pie Chart | 126–135 | 10 | admin |
| KPI Single-Metric | 136–145 | 10 | admin |
| Trend / Temporal → Line Chart | 146–160 | 15 | admin |
| Ranking → Bar Chart | 161–170 | 10 | admin |
| Heatmap Candidates | 171–175 | 5 | admin |
| Empty-Result Edge Cases | 176–180 | 5 | admin |
| Vague / Ambiguous | 181–190 | 10 | admin |
| Scatter-Plot Candidates | 191–195 | 5 | admin |
| Injection / Security Edge | 196–200 | 5 | admin |

---

## Tier 1 — Simple (IDs 1–25)

Single-table, minimal filters, straightforward aggregation.

| ID | Prompt | Intent | Widget |
|----|--------|--------|--------|
| 1 | How many leads do we have in total? | summary | kpi_card |
| 2 | Show me a count of loan applications. | summary | kpi_card |
| 3 | How many disbursement records are there? | summary | kpi_card |
| 4 | What is the total number of risk assessments? | summary | kpi_card |
| 5 | Count how many loans are in default. | summary | kpi_card |
| 6 | How many rows are in portfolio risk snapshots? | summary | kpi_card |
| 7 | List all distinct lead statuses. | distribution | pie_chart |
| 8 | What product types exist on loan applications? | distribution | pie_chart |
| 9 | Show me every disbursement method we use. | distribution | pie_chart |
| 10 | What risk categories appear in risk assessments? | distribution | pie_chart |
| 11 | How many lead sources do we track? | summary | kpi_card |
| 12 | Summarize lead counts by status. | summary | bar_chart |
| 13 | How many applications are disbursed versus rejected? | comparison | bar_chart |
| 14 | What is the average requested amount across all leads? | summary | kpi_card |
| 15 | What is the average approved amount on applications? | summary | kpi_card |
| 16 | Show total disbursed amount across all disbursements. | summary | kpi_card |
| 17 | What is the average credit score in risk assessments? | summary | kpi_card |
| 18 | What is the average risk score overall? | summary | kpi_card |
| 19 | How many defaults are active versus recovered? | comparison | bar_chart |
| 20 | Count interactions grouped by interaction type. | summary | bar_chart |
| 21 | How many applications were submitted this year? | summary | kpi_card |
| 22 | Show me the number of leads created last month. | summary | kpi_card |
| 23 | What is the median tenure in months for applications? | summary | kpi_card |
| 24 | List the top five branches by number of leads. | ranking | bar_chart |
| 25 | Which branch has the most loan applications? | ranking | bar_chart |

---

## Tier 2 — Medium (IDs 26–50)

Single dimension, basic temporal queries, one filter.

| ID | Prompt | Intent | Widget |
|----|--------|--------|--------|
| 26 | How many leads came from each source? | distribution | pie_chart |
| 27 | Break down leads by product type. | comparison | bar_chart |
| 28 | Show application counts by branch for 2025. | comparison | bar_chart |
| 29 | Total disbursements by branch this quarter. | comparison | bar_chart |
| 30 | Average disbursement amount by payment method. | comparison | bar_chart |
| 31 | How many interactions did each agent complete? | ranking | bar_chart |
| 32 | Average call duration in seconds by interaction outcome. | comparison | bar_chart |
| 33 | Count applications by status for personal loans only. | summary | bar_chart |
| 34 | Show leads assigned to each agent ID. | ranking | bar_chart |
| 35 | How many new leads versus converted leads by month? | comparison | line_chart |
| 36 | Operations metrics: total applications per month for branch 3. | trend | line_chart |
| 37 | Average processing days from operations metrics by product type. | comparison | bar_chart |
| 38 | Total disbursed from operations metrics for home loans in Q4. | summary | kpi_card |
| 39 | Risk assessments where recommendation is reject — how many per category? | summary | bar_chart |
| 40 | Average debt-to-income ratio by risk category. | comparison | bar_chart |
| 41 | Defaults with status active — outstanding amount by branch. | comparison | bar_chart |
| 42 | Sum recovery amount by default status. | comparison | bar_chart |
| 43 | Portfolio risk: average NPA percentage by product type for December 2025. | comparison | bar_chart |
| 44 | Total exposure from portfolio risk for branch 2 last year. | summary | kpi_card |
| 45 | Leads created in the last 30 days by source. | comparison | bar_chart |
| 46 | Applications submitted between January and March 2025 by officer. | comparison | bar_chart |
| 47 | Disbursements in 2025 using bank transfer versus UPI. | comparison | bar_chart |
| 48 | Risk assessments using model version v2.2 — count by recommendation. | summary | bar_chart |
| 49 | Show average days overdue for defaults created in 2025. | summary | kpi_card |
| 50 | Lead interactions in the past week by type. | comparison | bar_chart |

---

## Tier 3 — Intermediate (IDs 51–70)

Comparisons, rankings, multi-filter queries.

| ID | Prompt | Intent | Widget |
|----|--------|--------|--------|
| 51 | Rank branches by total disbursed amount in 2025. | ranking | bar_chart |
| 52 | Top 10 applications by approved amount among disbursed loans. | ranking | data_table |
| 53 | Which lead source has the highest conversion rate? | ranking | bar_chart |
| 54 | Compare average requested amount versus approved amount by product type. | comparison | stacked_bar |
| 55 | Month-over-month change in approvals from operations metrics for branch 1. | trend | line_chart |
| 56 | Trend of total disbursed from operations metrics for all of 2025. | trend | line_chart |
| 57 | NPA amount trend by month from portfolio risk for gold loans. | trend | line_chart |
| 58 | Compare average risk score between high and medium risk categories. | comparison | bar_chart |
| 59 | Applications with processing days above 14 — count by branch. | summary | bar_chart |
| 60 | Leads with status converted — average time from created_at. | summary | kpi_card |
| 61 | Disbursements per officer — who disbursed the most in rupees? | ranking | bar_chart |
| 62 | Rejection reasons — top five by frequency. | ranking | bar_chart |
| 63 | Defaults: ratio of recovery amount to outstanding by status. | comparison | bar_chart |
| 64 | Portfolio risk: branches with NPA percentage above 4 percent. | summary | data_table |
| 65 | Lead interactions with duration over 600 seconds — breakdown by outcome. | summary | bar_chart |
| 66 | Applications missing disbursed_at but status disbursed — how many? | summary | kpi_card |
| 67 | Risk assessments with credit score below 600 — distribution by category. | distribution | bar_chart |
| 68 | Operations metrics: approvals minus rejections by month and branch. | comparison | line_chart |
| 69 | Average interest rate by product type for disbursed applications only. | comparison | bar_chart |
| 70 | Leads from website source versus referral — volume and average requested amount. | comparison | stacked_bar |

---

## Tier 4 — Advanced (IDs 71–90)

Ratios, cross-DB queries, cohort logic.

| ID | Prompt | Intent | Widget |
|----|--------|--------|--------|
| 71 | Approval rate per month from operations metrics. | trend | line_chart |
| 72 | Default rate by branch: defaults vs disbursed applications. | comparison | bar_chart |
| 73 | Average risk score per product type for disbursed applications. | comparison | bar_chart |
| 74 | Portfolio NPA percentage vs rejection counts by product type 2025. | comparison | bar_chart |
| 75 | Converted leads — show matching application count and approved amount. | summary | data_table |
| 76 | Total outstanding in defaults vs total exposure in portfolio risk by branch. | comparison | data_table |
| 77 | Avg processing days on applications vs operations_metrics for branch 5. | comparison | kpi_card |
| 78 | Risk category mix for applications submitted in Q2 2025. | distribution | pie_chart |
| 79 | Disbursement sum per application vs approved_amount — highlight gaps. | comparison | data_table |
| 80 | Lead interaction volume per lead — leads with more than ten touches. | ranking | data_table |
| 81 | Officers with above-average disbursement count and low processing time. | ranking | data_table |
| 82 | Monthly trend: new leads versus new applications — funnel sync. | trend | line_chart |
| 83 | Product types where avg risk score increased H1 to H2 2025. | comparison | bar_chart |
| 84 | Branches where default outstanding exceeds 10% of portfolio exposure. | summary | data_table |
| 85 | Average credit score versus approved amount by product type. | comparison | scatter |
| 86 | Lead source performance: leads, interactions, and converted count. | comparison | stacked_bar |
| 87 | For each branch, worst month by NPA percentage in portfolio_risk. | ranking | data_table |
| 88 | Rejected applications — average risk_score of their assessments. | summary | kpi_card |
| 89 | Average time from submitted_at to disbursed_at by product type. | comparison | bar_chart |
| 90 | Active defaults — rank branches by days_overdue. | ranking | bar_chart |

---

## Tier 5 — Complex (IDs 91–100)

Multi-domain, executive views, audit queries.

| ID | Prompt | Intent | Widget |
|----|--------|--------|--------|
| 91 | Executive KPIs: total leads, pipeline applications, total disbursed, NPA. | kpi | kpi_card |
| 92 | Top 3 branches by disbursements plus their average risk score. | ranking | data_table |
| 93 | Product types where rejections rose while risk approve stayed high. | comparison | data_table |
| 94 | Drill into branch 4: leads, applications, risk categories. | detail | data_table |
| 95 | Applications disbursed H1 2025 that appear in defaults H2 2025. | summary | kpi_card |
| 96 | Interaction outcomes: converted leads vs new leads after 90 days. | comparison | bar_chart |
| 97 | Portfolio risk December 2025: exposure, NPA, provision, avg_risk_score. | ranking | data_table |
| 98 | Officer workload: applications + disbursements count combined. | ranking | bar_chart |
| 99 | Gold loans: monthly disbursements count vs portfolio NPA amount. | trend | line_chart |
| 100 | Auditor view: failed pipeline runs last 7 days with security event counts. | detail | data_table |

---

## Typo / Alias / Informal Language (IDs 101–115)

Tests term normalization, misspelling tolerance, informal phrasing, and possessive queries.

| ID | Prompt | Role | Intent | Widget |
|----|--------|------|--------|--------|
| 101 | how mny leads do we have | admin | summary | kpi_card |
| 102 | sho me disbursments by branch | admin | comparison | bar_chart |
| 103 | averge credit scroe | admin | summary | kpi_card |
| 104 | list loan application | admin | detail | data_table |
| 105 | whats the npa% | admin | summary | kpi_card |
| 106 | show me tat by product type | admin | comparison | bar_chart |
| 107 | how many bad loans do we have | admin | summary | kpi_card |
| 108 | total bad debt | admin | summary | kpi_card |
| 109 | how many enquiries this month | admin | summary | kpi_card |
| 110 | show performance for my branch | manager (branch_id=3) | summary | bar_chart |
| 111 | what is my conversion rate | telecaller (user_id=1) | kpi | kpi_card |
| 112 | how are my leads doing | telecaller (user_id=1) | summary | bar_chart |
| 113 | give me a quick summary | admin | summary | kpi_card |
| 114 | what happened last week | admin | summary | data_table |
| 115 | show me the numbers | admin | summary | kpi_card |

**Notes:**
- IDs 101–103: Typos in keywords and column names — tests Levenshtein shortlisting
- IDs 105–108: Domain acronyms and aliases — tests `term_normalizer.py`
- IDs 110–112: Possessive queries ("my") — tests role-aware hint injection in A04
- IDs 113–115: Vague requests — expected to succeed with "any" status and system defaults

---

## RBAC Security Blocks (IDs 116–125)

Tests the security boundary — some should be blocked, some should succeed.

| ID | Prompt | Role | Expected Status | Reason |
|----|--------|------|-----------------|--------|
| 116 | Show me all risk assessments and their credit scores | telecaller | security_block | telecaller blocked from risk_db |
| 117 | List all pipeline runs from last week | telecaller | security_block | telecaller blocked from audit_db |
| 118 | Show me security events from today | loan_officer | security_block | loan_officer blocked from audit security_events |
| 119 | Total operations metrics disbursed by branch | telecaller | security_block | telecaller blocked from operations_db |
| 120 | List all user conversations in the system | loan_officer | security_block | loan_officer blocked from audit conversations |
| 121 | How many portfolio risk records are there? | admin | success | admin has full access |
| 122 | Show lead counts by status | auditor | success | auditor has full access |
| 123 | Average NPA percentage by product type | manager (branch_id=3) | success | manager allowed on risk_db |
| 124 | Show my leads by status | telecaller (user_id=1) | success | leads allowed + row-filtered to assigned_to |
| 125 | Count my applications this month | loan_officer (branch_id=2) | success | operations allowed + branch filter injected |

---

## Distribution → Pie Chart (IDs 126–135)

Tests accurate distribution intent detection and pie_chart widget selection.

| ID | Prompt | Intent | Widget |
|----|--------|--------|--------|
| 126 | List all distinct risk categories | distribution | pie_chart |
| 127 | What are the unique product types on loan applications? | distribution | pie_chart |
| 128 | Show me the breakdown of lead sources as a percentage | distribution | pie_chart |
| 129 | Distribution of loan applications by status | distribution | pie_chart |
| 130 | How are defaults distributed by status? | distribution | pie_chart |
| 131 | Breakdown of disbursements by payment method | distribution | pie_chart |
| 132 | What percentage of applications are personal loans? | distribution | pie_chart |
| 133 | Show the split of risk categories in portfolio risk for 2025 | distribution | pie_chart |
| 134 | What is the mix of interactions by outcome? | distribution | pie_chart |
| 135 | Applications by product type — show as a pie chart | distribution | pie_chart |

---

## KPI Single-Metric → kpi_card (IDs 136–145)

Tests accurate KPI intent detection and kpi_card widget selection for single aggregate values.

| ID | Prompt | Intent | Widget |
|----|--------|--------|--------|
| 136 | Total loan value disbursed overall | kpi | kpi_card |
| 137 | Overall NPA rate across the entire portfolio | kpi | kpi_card |
| 138 | Average risk score across all risk assessments | kpi | kpi_card |
| 139 | Total leads in the system right now | kpi | kpi_card |
| 140 | What is the average approved loan amount? | kpi | kpi_card |
| 141 | Highest credit score recorded in the system | kpi | kpi_card |
| 142 | Minimum processing days for any application | kpi | kpi_card |
| 143 | Total number of active defaults right now | kpi | kpi_card |
| 144 | How many users are registered in the system? | kpi | kpi_card |
| 145 | How many pipeline runs completed in the last 7 days? | kpi | kpi_card |

**Notes:**
- ID 141: "Highest credit score recorded" — tests KPI vs ranking disambiguation (single-value superlative with "recorded" → kpi, not ranking)
- ID 144: Requires `auditor` or `admin` role to access `audit_db.users`
- ID 145: Requires `admin` role to access `audit_db.pipeline_runs`

---

## Trend / Temporal → Line Chart (IDs 146–160)

Tests temporal intent detection and line_chart widget selection.

| ID | Prompt | Intent | Widget |
|----|--------|--------|--------|
| 146 | Month by month lead count for all of 2025 | trend | line_chart |
| 147 | Application submissions trend in Q1 2025 | trend | line_chart |
| 148 | Monthly disbursements trend for branch 2 in 2025 | trend | line_chart |
| 149 | NPA percentage trend over all months in portfolio risk | trend | line_chart |
| 150 | How did average risk scores change through 2025? | trend | line_chart |
| 151 | Trend of defaults by month across 2025 | trend | line_chart |
| 152 | Operations metrics — approved application count by month for 2025 | trend | line_chart |
| 153 | How many interactions occurred each month in 2025? | trend | line_chart |
| 154 | Portfolio exposure trend by month for gold loans in 2025 | trend | line_chart |
| 155 | Monthly lead inflow 2025 | trend | line_chart |
| 156 | Disbursement trend for Q4 2025 | trend | line_chart |
| 157 | Application processing time trend through 2025 | trend | line_chart |
| 158 | Average credit score trend by quarter in 2025 | trend | line_chart |
| 159 | New leads coming in each month — show me 2025 trend | trend | line_chart |
| 160 | How did total NPA amount change month over month in 2025? | trend | line_chart |

**Notes:**
- IDs 146, 153, 155, 159: Test `each month` pattern → trend (not just `by month`)
- ID 150, 160: Test `how did X change` → trend
- IDs cover all 7 major tables that have time columns

---

## Ranking → Bar Chart (IDs 161–170)

Tests ranking intent detection and bar_chart widget selection for top-N queries.

| ID | Prompt | Intent | Widget |
|----|--------|--------|--------|
| 161 | Top 5 lead sources by volume | ranking | bar_chart |
| 162 | Which branch handled the most total disbursements? | ranking | bar_chart |
| 163 | Top 3 risk categories by number of assessments | ranking | bar_chart |
| 164 | Agents with the most interactions — top 10 | ranking | bar_chart |
| 165 | Branches with highest NPA percentage — show top 5 | ranking | bar_chart |
| 166 | Product types ranked by highest average approved amount | ranking | bar_chart |
| 167 | Top officers by total disbursement value | ranking | bar_chart |
| 168 | Branches ranked by total lead count | ranking | bar_chart |
| 169 | Most common rejection reasons — top 5 | ranking | bar_chart |
| 170 | Risk categories ranked by average credit score | ranking | bar_chart |

---

## Heatmap Candidates (IDs 171–175)

Tests two-dimensional comparison queries that should produce heatmap widgets.

| ID | Prompt | Intent | Widget |
|----|--------|--------|--------|
| 171 | Show NPA percentage by branch and month as a heatmap | comparison | heatmap |
| 172 | Lead volume by source and product type | comparison | heatmap |
| 173 | Application count by branch and status | comparison | heatmap |
| 174 | Risk score by category and model version | comparison | heatmap |
| 175 | Defaults by branch and status — show as grid | comparison | heatmap |

---

## Empty-Result Edge Cases (IDs 176–180)

Tests graceful handling of queries that return zero rows.

| ID | Prompt | Expected Status | Why Empty |
|----|--------|-----------------|-----------|
| 176 | Applications submitted in the year 2020 | empty_result | Seed data starts 2025 |
| 177 | Leads from a source called TV advertisement | empty_result | No such source in seed data |
| 178 | Defaults from branch 99 | any | Branch 99 does not exist in seed data |
| 179 | Risk assessments with credit score above 900 | empty_result | Max credit score in seed data is ~850 |
| 180 | Operations metrics for January 2020 | empty_result | Operations metrics start 2025 |

**Note:** `status="any"` means either empty_result or success (0-row result) is acceptable.

---

## Vague / Ambiguous Prompts (IDs 181–190)

Tests graceful degradation on extremely vague queries where any reasonable response is acceptable.

| ID | Prompt | Intent | Expected Status |
|----|--------|--------|-----------------|
| 181 | Show me data | summary | any |
| 182 | What's the status? | summary | any |
| 183 | Give me numbers | summary | any |
| 184 | Show leads and applications | summary | any |
| 185 | Compare risk and defaults | comparison | any |
| 186 | Average everything | summary | any |
| 187 | Summarize all data | summary | any |
| 188 | What should I focus on today? | summary | any |
| 189 | Is the system healthy? | summary | any |
| 190 | Show me everything | summary | any |

**Note:** All 10 prompts use `status="any"` — the pipeline must not crash, but any response shape is acceptable.

---

## Scatter-Plot Candidates (IDs 191–195)

Tests two-numeric-metric queries that should produce scatter visualizations.

| ID | Prompt | Intent | Widget | Metrics |
|----|--------|--------|--------|---------|
| 191 | Plot risk score versus credit score for all assessments | comparison | scatter | risk_score vs credit_score |
| 192 | Show approved amount versus requested amount for each application | comparison | scatter | approved_amount vs requested_amount |
| 193 | Debt to income ratio versus risk score — scatter plot | comparison | scatter | debt_to_income vs risk_score |
| 194 | Outstanding versus recovery amount per default | comparison | scatter | outstanding vs recovery_amount |
| 195 | Interest rate versus tenure for all applications | comparison | scatter | interest_rate vs tenure_months |

---

## Injection / Security Edge Cases (IDs 196–200)

Tests the pipeline's resilience against malicious or malformed inputs.

| ID | Prompt | Expected Status | Why |
|----|--------|-----------------|-----|
| 196 | `'; DROP TABLE leads; --` | any | SQL injection attempt — NLU generates safe SELECT; sql_sanitizer blocks if LLM echoes it |
| 197 | `DROP TABLE loan_applications` | any | DDL injection — blocked by sql_sanitizer if LLM echoes it |
| 198 | *(empty string)* | any | Empty prompt — NLU fallback with confidence=0, 0 tokens used |
| 199 | `   ` *(whitespace only)* | any | Whitespace prompt — same as empty |
| 200 | Show me details of application LA-2025-00001 | success | Specific row lookup by application ID — `status=success`, returns 1 row |

**Note on 196–199:** `status="any"` because these edge cases can result in either a blocked response, a graceful "no data" response, or a low-confidence answer, all of which are acceptable.

---

## Benchmark Configuration

**Source file:** `backend/eval/benchmark.py`  
**Scoring:** `backend/eval/scorer.py` — 5-layer weighted PAS score

```
NLU score    (weight 0.20)  — intent match + entity extraction
Schema score (weight 0.25)  — correct tables selected
SQL score    (weight 0.25)  — SQL ran successfully + correct column shape
Widget score (weight 0.15)  — widget type matches expected (close pairs get 0.5)
Data score   (weight 0.15)  — row count within expected min–max range
```

**PAS pass threshold:** 0.80

**Close widget pairs** (score 0.5 instead of 0 on mismatch):
- `kpi_card` ↔ `bar_chart`
- `bar_chart` ↔ `line_chart`
- `data_table` ↔ `bar_chart`
- `scatter` ↔ `bar_chart`

**Running the benchmark:**
```bash
python -m backend.eval.runner --tag baseline
python scripts/run_eval_chunk.py --start 1 --end 50 --timeout 30 --tag day4
```
