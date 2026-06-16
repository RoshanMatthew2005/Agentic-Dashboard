"""200 annotated benchmark prompts for pipeline accuracy evaluation.

Each BenchmarkCase specifies:
  - The natural-language prompt and the user context (role, branch)
  - Expected pipeline outputs: intent, tables, group_by, metric, widget type, row range, status
  - Tier (1=simple … 5=complex) and tags for breakdown reporting

Tier distribution:
  1–100  : from docs/PROMPT_BENCHMARK_100.md (annotated)
  101–115: typo / alias / informal language (admin)
  116–125: RBAC security-block cases
  126–135: distribution / distinct → pie_chart
  136–145: KPI single-metric → kpi_card
  146–160: trend / temporal → line_chart
  161–170: ranking → bar_chart
  171–175: two-dimension heatmap candidates
  176–180: empty-result edge cases
  181–190: vague / ambiguous prompts
  191–195: scatter-plot candidates
  196–200: injection / empty / security edge cases
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class BenchmarkCase:
    id: int
    prompt: str
    role: str                       # admin | telecaller | loan_officer | manager | auditor
    user_id: int                    # 1=telecaller,2=loan_officer,3=manager,4=auditor,5=admin
    branch_id: int | None
    expected_intent: str            # trend|comparison|ranking|detail|summary|kpi|distribution
    expected_tables: list[str]      # table names (not db-prefixed)
    expected_group_by: list[str]    # subset match — order ignored
    expected_metric_column: str | None
    expected_widget_type: str       # one of the 8 widget types
    expected_row_count_min: int     # -1 = skip row-count check
    expected_row_count_max: int     # -1 = no upper bound
    expected_status: str            # success | security_block | empty_result | any
    tier: int                       # 1–5
    tags: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Helper — reduces boilerplate for the common admin case
# ---------------------------------------------------------------------------
def _c(
    id: int,
    prompt: str,
    intent: str,
    tables: list[str],
    group_by: list[str],
    metric: str | None,
    widget: str,
    row_min: int,
    row_max: int,
    status: str = "success",
    tier: int = 1,
    role: str = "admin",
    user_id: int = 5,
    branch_id: int | None = None,
    tags: list[str] | None = None,
) -> BenchmarkCase:
    return BenchmarkCase(
        id=id,
        prompt=prompt,
        role=role,
        user_id=user_id,
        branch_id=branch_id,
        expected_intent=intent,
        expected_tables=tables,
        expected_group_by=group_by,
        expected_metric_column=metric,
        expected_widget_type=widget,
        expected_row_count_min=row_min,
        expected_row_count_max=row_max,
        expected_status=status,
        tier=tier,
        tags=tags or [],
    )


# ===========================================================================
# TIER 1 — Simple (IDs 1–25): single-focus, minimal filters
# ===========================================================================
_TIER1: list[BenchmarkCase] = [
    _c(1,  "How many leads do we have in total?",                                 "summary",      ["leads"],              [],            "count",           "kpi_card",   1,  1),
    _c(2,  "Show me a count of loan applications.",                               "summary",      ["loan_applications"],  [],            "count",           "kpi_card",   1,  1),
    _c(3,  "How many disbursement records are there?",                            "summary",      ["disbursements"],      [],            "count",           "kpi_card",   1,  1),
    _c(4,  "What is the total number of risk assessments?",                       "summary",      ["risk_assessments"],   [],            "count",           "kpi_card",   1,  1),
    _c(5,  "Count how many loans are in default.",                                "summary",      ["defaults"],           [],            "count",           "kpi_card",   1,  1),
    _c(6,  "How many rows are in portfolio risk snapshots?",                      "summary",      ["portfolio_risk"],     [],            "count",           "kpi_card",   1,  1),
    _c(7,  "List all distinct lead statuses.",                                    "distribution", ["leads"],              ["status"],    "count",           "pie_chart",  3,  6),
    _c(8,  "What product types exist on loan applications?",                      "distribution", ["loan_applications"],  ["product_type"], "count",        "pie_chart",  3,  7),
    _c(9,  "Show me every disbursement method we use.",                           "distribution", ["disbursements"],      ["method"],    "count",           "pie_chart",  2,  5),
    _c(10, "What risk categories appear in risk assessments?",                    "distribution", ["risk_assessments"],   ["risk_category"], "count",       "pie_chart",  3,  5),
    _c(11, "How many lead sources do we track?",                                  "summary",      ["leads"],              [],            "count",           "kpi_card",   1,  1),
    _c(12, "Summarize lead counts by status.",                                    "summary",      ["leads"],              ["status"],    "count",           "bar_chart",  2,  6),
    _c(13, "How many applications are disbursed versus rejected?",                "comparison",   ["loan_applications"],  ["status"],    "count",           "bar_chart",  2,  4),
    _c(14, "What is the average requested amount across all leads?",              "summary",      ["leads"],              [],            "requested_amount", "kpi_card",  1,  1),
    _c(15, "What is the average approved amount on applications?",               "summary",      ["loan_applications"],  [],            "approved_amount", "kpi_card",   1,  1),
    _c(16, "Show total disbursed amount across all disbursements.",               "summary",      ["disbursements"],      [],            "amount",          "kpi_card",   1,  1),
    _c(17, "What is the average credit score in risk assessments?",              "summary",      ["risk_assessments"],   [],            "credit_score",    "kpi_card",   1,  1),
    _c(18, "What is the average risk score overall?",                             "summary",      ["risk_assessments"],   [],            "risk_score",      "kpi_card",   1,  1),
    _c(19, "How many defaults are active versus recovered?",                      "comparison",   ["defaults"],           ["status"],    "count",           "bar_chart",  2,  3),
    _c(20, "Count interactions grouped by interaction type.",                     "summary",      ["lead_interactions"],  ["type"],      "count",           "bar_chart",  2,  6),
    _c(21, "How many applications were submitted this year?",                     "summary",      ["loan_applications"],  [],            "count",           "kpi_card",   1,  1,  tags=["temporal"]),
    _c(22, "Show me the number of leads created last month.",                     "summary",      ["leads"],              [],            "count",           "kpi_card",   1,  1,  tags=["temporal"]),
    _c(23, "What is the median tenure in months for applications?",               "summary",      ["loan_applications"],  [],            "tenure_months",   "kpi_card",   1,  1),
    _c(24, "List the top five branches by number of leads.",                      "ranking",      ["leads"],              ["branch_id"], "count",           "bar_chart",  5,  5),
    _c(25, "Which branch has the most loan applications?",                        "ranking",      ["loan_applications"],  ["branch_id"], "count",           "bar_chart",  1,  5),
]

# ===========================================================================
# TIER 2 — Medium (IDs 26–50): filters, one dimension, basic time queries
# ===========================================================================
_TIER2: list[BenchmarkCase] = [
    _c(26, "How many leads came from each source?",                               "distribution", ["leads"],              ["source"],    "count",           "pie_chart",  3,  7),
    _c(27, "Break down leads by product type.",                                   "comparison",   ["leads"],              ["product_type"], "count",         "bar_chart",  3,  7),
    _c(28, "Show application counts by branch for 2025.",                         "comparison",   ["loan_applications"],  ["branch_id"], "count",           "bar_chart",  3,  7,  tags=["temporal"]),
    _c(29, "Total disbursements by branch this quarter.",                         "comparison",   ["disbursements"],      ["branch_id"], "amount",          "bar_chart",  3,  7,  tags=["temporal"]),
    _c(30, "Average disbursement amount by payment method.",                      "comparison",   ["disbursements"],      ["method"],    "amount",          "bar_chart",  2,  4),
    _c(31, "How many interactions did each agent complete?",                      "ranking",      ["lead_interactions"],  ["agent_id"],  "count",           "bar_chart",  3,  20),
    _c(32, "Average call duration in seconds by interaction outcome.",            "comparison",   ["lead_interactions"],  ["outcome"],   "duration_seconds","bar_chart",  2,  5),
    _c(33, "Count applications by status for personal loans only.",               "summary",      ["loan_applications"],  ["status"],    "count",           "bar_chart",  2,  5,  tags=["filter"]),
    _c(34, "Show leads assigned to each agent ID.",                               "ranking",      ["leads"],              ["assigned_to"], "count",          "bar_chart",  3,  20),
    _c(35, "How many new leads versus converted leads by month?",                 "comparison",   ["leads"],              ["status"],    "count",           "line_chart", 3,  24, tags=["temporal"]),
    _c(36, "Operations metrics: total applications per month for branch 3.",      "trend",        ["operations_metrics"], ["month"],     "count",           "line_chart", 6,  12, tags=["temporal", "filter"]),
    _c(37, "Average processing days from operations metrics by product type.",    "comparison",   ["operations_metrics"], ["product_type"], "processing_days", "bar_chart", 3, 6),
    _c(38, "Total disbursed from operations metrics for home loans in Q4.",       "summary",      ["operations_metrics"], [],            "total_disbursed", "kpi_card",   1,  5,  tags=["temporal", "filter"]),
    _c(39, "Risk assessments where recommendation is reject — how many per category?", "summary", ["risk_assessments"],  ["risk_category"], "count",        "bar_chart",  2,  5,  tags=["filter"]),
    _c(40, "Average debt-to-income ratio by risk category.",                      "comparison",   ["risk_assessments"],   ["risk_category"], "debt_to_income", "bar_chart", 3, 5),
    _c(41, "Defaults with status active — outstanding amount by branch.",         "comparison",   ["defaults"],           ["branch_id"], "outstanding",     "bar_chart",  2,  5,  tags=["filter"]),
    _c(42, "Sum recovery amount by default status.",                              "comparison",   ["defaults"],           ["status"],    "recovery_amount", "bar_chart",  2,  3),
    _c(43, "Portfolio risk: average NPA percentage by product type for December 2025.", "comparison", ["portfolio_risk"], ["product_type"], "npa_percentage", "bar_chart", 3, 6, tags=["temporal", "filter"]),
    _c(44, "Total exposure from portfolio risk for branch 2 last year.",          "summary",      ["portfolio_risk"],     [],            "total_exposure",  "kpi_card",   1,  12, tags=["temporal", "filter"]),
    _c(45, "Leads created in the last 30 days by source.",                        "comparison",   ["leads"],              ["source"],    "count",           "bar_chart",  2,  6,  tags=["temporal"]),
    _c(46, "Applications submitted between January and March 2025 by officer.",   "comparison",   ["loan_applications"],  ["officer_id"], "count",           "bar_chart",  3,  20, tags=["temporal", "filter"]),
    _c(47, "Disbursements in 2025 using bank transfer versus UPI.",               "comparison",   ["disbursements"],      ["method"],    "count",           "bar_chart",  2,  3,  tags=["temporal", "filter"]),
    _c(48, "Risk assessments using model version v2.2 — count by recommendation.","summary",     ["risk_assessments"],   ["recommendation"], "count",       "bar_chart",  2,  4,  tags=["filter"]),
    _c(49, "Show average days overdue for defaults created in 2025.",             "summary",      ["defaults"],           [],            "days_overdue",    "kpi_card",   1,  1,  tags=["temporal"]),
    _c(50, "Lead interactions in the past week by type.",                         "comparison",   ["lead_interactions"],  ["type"],      "count",           "bar_chart",  2,  5,  tags=["temporal"]),
]

# ===========================================================================
# TIER 3 — Intermediate (IDs 51–70): comparisons, rankings, multi-filter
# ===========================================================================
_TIER3: list[BenchmarkCase] = [
    _c(51, "Rank branches by total disbursed amount in 2025.",                    "ranking",      ["disbursements"],      ["branch_id"], "amount",          "bar_chart",  3,  7,  tags=["temporal"]),
    _c(52, "Top 10 applications by approved amount among disbursed loans.",       "ranking",      ["loan_applications"],  [],            "approved_amount", "data_table", 5,  10, tags=["filter"]),
    _c(53, "Which lead source has the highest conversion rate?",                  "ranking",      ["leads"],              ["source"],    "count",           "bar_chart",  3,  6),
    _c(54, "Compare average requested amount versus approved amount by product type.", "comparison", ["loan_applications"], ["product_type"], "requested_amount", "stacked_bar", 3, 6),
    _c(55, "Month-over-month change in approvals from operations metrics for branch 1.", "trend", ["operations_metrics"], ["month"],     "count",           "line_chart", 6,  12, tags=["temporal", "filter"]),
    _c(56, "Trend of total disbursed from operations metrics for all of 2025.",   "trend",        ["operations_metrics"], ["month"],     "total_disbursed", "line_chart", 6,  12, tags=["temporal"]),
    _c(57, "NPA amount trend by month from portfolio risk for gold loans.",        "trend",        ["portfolio_risk"],     ["month"],     "npa_amount",      "line_chart", 6,  12, tags=["temporal", "filter"]),
    _c(58, "Compare average risk score between high and medium risk categories.", "comparison",   ["risk_assessments"],   ["risk_category"], "risk_score",   "bar_chart",  2,  2,  tags=["filter"]),
    _c(59, "Applications with processing days above 14 — count by branch.",       "summary",      ["loan_applications"],  ["branch_id"], "count",           "bar_chart",  3,  7,  tags=["filter"]),
    _c(60, "Leads with status converted — average time from created_at.",         "summary",      ["leads"],              [],            "count",           "kpi_card",   1,  1,  tags=["filter"]),
    _c(61, "Disbursements per officer — who disbursed the most in rupees?",       "ranking",      ["disbursements"],      ["officer_id"], "amount",          "bar_chart",  3,  20),
    _c(62, "Rejection reasons — top five by frequency.",                          "ranking",      ["loan_applications"],  ["rejection_reason"], "count",    "bar_chart",  1,  5),
    _c(63, "Defaults: ratio of recovery amount to outstanding by status.",        "comparison",   ["defaults"],           ["status"],    "recovery_amount", "bar_chart",  2,  3),
    _c(64, "Portfolio risk: branches with NPA percentage above 4 percent.",       "summary",      ["portfolio_risk"],     ["branch_id"], "npa_percentage",  "data_table", 1,  10, tags=["filter"]),
    _c(65, "Lead interactions with duration over 600 seconds — breakdown by outcome.", "summary", ["lead_interactions"],  ["outcome"],   "count",           "bar_chart",  2,  5,  tags=["filter"]),
    _c(66, "Applications missing disbursed_at but status disbursed — how many?", "summary",      ["loan_applications"],  [],            "count",           "kpi_card",   1,  1,  tags=["filter", "edge"]),
    _c(67, "Risk assessments with credit score below 600 — distribution by category.", "distribution", ["risk_assessments"], ["risk_category"], "count",  "bar_chart",  2,  5,  tags=["filter"]),
    _c(68, "Operations metrics: approvals minus rejections by month and branch.", "comparison",   ["operations_metrics"], ["month"],     "count",           "line_chart", 6,  60, tags=["temporal"]),
    _c(69, "Average interest rate by product type for disbursed applications only.", "comparison", ["loan_applications"], ["product_type"], "interest_rate", "bar_chart",  3,  6,  tags=["filter"]),
    _c(70, "Leads from website source versus referral — volume and average requested amount.", "comparison", ["leads"], ["source"], "requested_amount", "stacked_bar", 2, 2, tags=["filter"]),
]

# ===========================================================================
# TIER 4 — Advanced (IDs 71–90): ratios, cross-DB, cohort logic
# ===========================================================================
_TIER4: list[BenchmarkCase] = [
    _c(71, "Approval rate per month from operations metrics.",                    "trend",        ["operations_metrics"], ["month"],     "count",           "line_chart", 6,  12, tier=4, tags=["temporal"]),
    _c(72, "Default rate by branch: defaults vs disbursed applications.",         "comparison",   ["defaults"],           ["branch_id"], "count",           "bar_chart",  3,  7,  tier=4, tags=["cross_db"]),
    _c(73, "Average risk score per product type for disbursed applications.",     "comparison",   ["risk_assessments"],   ["risk_category"], "risk_score",  "bar_chart",  3,  5,  tier=4, tags=["cross_db"]),
    _c(74, "Portfolio NPA percentage vs rejection counts by product type 2025.",  "comparison",   ["portfolio_risk"],     ["product_type"], "npa_percentage", "bar_chart", 3, 6,  tier=4, tags=["temporal", "cross_db"]),
    _c(75, "Converted leads — show matching application count and approved amount.", "summary",   ["leads"],              [],            "count",           "data_table", 1,  20, tier=4, tags=["cross_db"]),
    _c(76, "Total outstanding in defaults vs total exposure in portfolio risk by branch.", "comparison", ["defaults"],   ["branch_id"], "outstanding",     "data_table", 3,  7,  tier=4, tags=["cross_db"]),
    _c(77, "Avg processing days on applications vs operations_metrics for branch 5.", "comparison", ["loan_applications"], [],          "processing_days", "kpi_card",   1,  5,  tier=4, tags=["cross_db", "filter"]),
    _c(78, "Risk category mix for applications submitted in Q2 2025.",            "distribution", ["risk_assessments"],   ["risk_category"], "count",       "pie_chart",  3,  5,  tier=4, tags=["temporal", "cross_db"]),
    _c(79, "Disbursement sum per application vs approved_amount — highlight gaps.", "comparison",  ["disbursements"],      [],            "amount",          "data_table", 5,  50, tier=4, tags=["cross_db"]),
    _c(80, "Lead interaction volume per lead — leads with more than ten touches.", "ranking",     ["lead_interactions"],  ["lead_id"],   "count",           "data_table", 1,  50, tier=4, tags=["filter"]),
    _c(81, "Officers with above-average disbursement count and low processing time.", "ranking",  ["disbursements"],      ["officer_id"], "count",           "data_table", 1,  20, tier=4, tags=["cross_db"]),
    _c(82, "Monthly trend: new leads versus new applications — funnel sync.",     "trend",        ["leads"],              ["month"],     "count",           "line_chart", 6,  12, tier=4, tags=["temporal", "cross_db"]),
    _c(83, "Product types where avg risk score increased H1 to H2 2025.",         "comparison",   ["risk_assessments"],   ["risk_category"], "risk_score",  "bar_chart",  2,  6,  tier=4, tags=["temporal"]),
    _c(84, "Branches where default outstanding exceeds 10% of portfolio exposure.", "summary",    ["defaults"],           ["branch_id"], "outstanding",     "data_table", 1,  5,  tier=4, tags=["cross_db", "filter"]),
    _c(85, "Average credit score versus approved amount by product type.",         "comparison",   ["risk_assessments"],   [],            "credit_score",    "scatter",    3,  6,  tier=4, tags=["cross_db"]),
    _c(86, "Lead source performance: leads, interactions, and converted count.",  "comparison",   ["leads"],              ["source"],    "count",           "stacked_bar",3,  6,  tier=4, tags=["cross_db"]),
    _c(87, "For each branch, worst month by NPA percentage in portfolio_risk.",   "ranking",      ["portfolio_risk"],     ["branch_id"], "npa_percentage",  "data_table", 3,  7,  tier=4, tags=["temporal"]),
    _c(88, "Rejected applications — average risk_score of their assessments.",    "summary",      ["loan_applications"],  [],            "risk_score",      "kpi_card",   1,  1,  tier=4, tags=["filter", "cross_db"]),
    _c(89, "Average time from submitted_at to disbursed_at by product type.",     "comparison",   ["loan_applications"],  ["product_type"], "processing_days", "bar_chart", 3, 6, tier=4, tags=["filter"]),
    _c(90, "Active defaults — rank branches by days_overdue.",                    "ranking",      ["defaults"],           ["branch_id"], "days_overdue",    "bar_chart",  3,  7,  tier=4, tags=["filter"]),
]

# ===========================================================================
# TIER 5 — Complex (IDs 91–100): multi-domain, audit, narrative
# ===========================================================================
_TIER5: list[BenchmarkCase] = [
    _c(91,  "Executive KPIs: total leads, pipeline applications, total disbursed, NPA.",   "kpi",        ["leads"],          [],            "count",           "kpi_card",   1,  4,  tier=5, tags=["cross_db"]),
    _c(92,  "Top 3 branches by disbursements plus their average risk score.",              "ranking",    ["disbursements"],  ["branch_id"], "amount",          "data_table", 3,  3,  tier=5, tags=["cross_db"]),
    _c(93,  "Product types where rejections rose while risk approve stayed high.",         "comparison", ["operations_metrics"], ["product_type"], "count",    "data_table", 3,  6,  tier=5, tags=["cross_db"]),
    _c(94,  "Drill into branch 4: leads, applications, risk categories.",                 "detail",     ["leads"],          ["status"],    "count",           "data_table", 3,  20, tier=5, tags=["filter", "cross_db"]),
    _c(95,  "Applications disbursed H1 2025 that appear in defaults H2 2025.",            "summary",    ["loan_applications"], [],          "count",           "kpi_card",   1,  1,  tier=5, tags=["temporal", "cross_db"]),
    _c(96,  "Interaction outcomes: converted leads vs new leads after 90 days.",          "comparison", ["lead_interactions"], ["outcome"], "count",           "bar_chart",  2,  5,  tier=5, tags=["temporal", "cross_db"]),
    _c(97,  "Portfolio risk December 2025: exposure, NPA, provision, avg_risk_score.",    "ranking",    ["portfolio_risk"], ["product_type"], "npa_amount",    "data_table", 3,  6,  tier=5, tags=["temporal"]),
    _c(98,  "Officer workload: applications + disbursements count combined.",             "ranking",    ["loan_applications"], ["officer_id"], "count",          "bar_chart",  3,  20, tier=5, tags=["cross_db"]),
    _c(99,  "Gold loans: monthly disbursements count vs portfolio NPA amount.",           "trend",      ["operations_metrics"], ["month"],   "total_disbursed", "line_chart", 6,  12, tier=5, tags=["temporal", "filter", "cross_db"]),
    _c(100, "Auditor view: failed pipeline runs last 7 days with security event counts.", "detail",     ["pipeline_runs"],  [],            "count",           "data_table", 0,  20, tier=5, tags=["temporal", "filter"]),
]

# ===========================================================================
# IDs 101–115: Typo / alias / informal language (admin)
# ===========================================================================
_TYPO: list[BenchmarkCase] = [
    _c(101, "how mny leads do we have",                           "summary",      ["leads"],              [],             "count",           "kpi_card",   1,  1,  tags=["typo"]),
    _c(102, "sho me disbursments by branch",                      "comparison",   ["disbursements"],      ["branch_id"],  "amount",          "bar_chart",  3,  7,  tags=["typo"]),
    _c(103, "averge credit scroe",                                "summary",      ["risk_assessments"],   [],             "credit_score",    "kpi_card",   1,  1,  tags=["typo"]),
    _c(104, "list loan application",                              "detail",       ["loan_applications"],  [],             "count",           "data_table", 5,  300, tags=["typo"]),
    _c(105, "whats the npa%",                                     "summary",      ["portfolio_risk"],     [],             "npa_percentage",  "kpi_card",   1,  12, tags=["typo"]),
    _c(106, "show me tat by product type",                        "comparison",   ["loan_applications"],  ["product_type"], "processing_days", "bar_chart", 3,  6,  tags=["typo"]),
    _c(107, "how many bad loans do we have",                      "summary",      ["defaults"],           [],             "count",           "kpi_card",   1,  1,  tags=["typo"]),
    _c(108, "total bad debt",                                     "summary",      ["defaults"],           [],             "outstanding",     "kpi_card",   1,  1,  tags=["typo"]),
    _c(109, "how many enquiries this month",                      "summary",      ["leads"],              [],             "count",           "kpi_card",   1,  1,  tags=["typo", "temporal"]),
    _c(110, "show performance for my branch",                     "summary",      ["loan_applications"],  ["status"],     "count",           "bar_chart",  2,  5,  role="manager",     user_id=3, branch_id=3, tags=["typo"]),
    _c(111, "what is my conversion rate",                         "kpi",          ["leads"],              [],             "count",           "kpi_card",   1,  1,  role="telecaller",  user_id=1, branch_id=1, tags=["typo"]),
    _c(112, "how are my leads doing",                             "summary",      ["leads"],              ["status"],     "count",           "bar_chart",  2,  5,  role="telecaller",  user_id=1, branch_id=1, tags=["typo"]),
    _c(113, "give me a quick summary",                            "summary",      [],                     [],             "count",           "kpi_card",   -1, -1, status="any",       tags=["vague"]),
    _c(114, "what happened last week",                            "summary",      [],                     [],             "count",           "data_table", -1, -1, status="any",       tags=["vague", "temporal"]),
    _c(115, "show me the numbers",                                "summary",      [],                     [],             "count",           "kpi_card",   -1, -1, status="any",       tags=["vague"]),
]

# ===========================================================================
# IDs 116–125: RBAC / security-block cases
# ===========================================================================
_RBAC: list[BenchmarkCase] = [
    # Telecaller blocked from risk_db
    _c(116, "Show me all risk assessments and their credit scores",
       "detail", ["risk_assessments"], [], "count", "data_table", -1, -1,
       status="security_block", role="telecaller", user_id=1, branch_id=1, tags=["rbac"]),
    # Telecaller blocked from audit_db
    _c(117, "List all pipeline runs from last week",
       "detail", ["pipeline_runs"], [], "count", "data_table", -1, -1,
       status="security_block", role="telecaller", user_id=1, branch_id=1, tags=["rbac", "temporal"]),
    # Loan officer blocked from audit security_events
    _c(118, "Show me security events from today",
       "detail", ["security_events"], [], "count", "data_table", -1, -1,
       status="security_block", role="loan_officer", user_id=2, branch_id=2, tags=["rbac", "temporal"]),
    # Telecaller blocked from operations_db
    _c(119, "Total operations metrics disbursed by branch",
       "comparison", ["operations_metrics"], ["branch_id"], "count", "bar_chart", -1, -1,
       status="security_block", role="telecaller", user_id=1, branch_id=1, tags=["rbac"]),
    # Loan officer blocked from audit conversations
    _c(120, "List all user conversations in the system",
       "detail", ["conversations"], [], "count", "data_table", -1, -1,
       status="security_block", role="loan_officer", user_id=2, branch_id=2, tags=["rbac"]),
    # Admin — allowed everything
    _c(121, "How many portfolio risk records are there?",
       "summary", ["portfolio_risk"], [], "count", "kpi_card", 1, 1,
       status="success", role="admin", user_id=5, tags=["rbac"]),
    # Auditor — allowed all DBs
    _c(122, "Show lead counts by status",
       "summary", ["leads"], ["status"], "count", "bar_chart", 2, 6,
       status="success", role="auditor", user_id=4, tags=["rbac"]),
    # Manager — allowed risk_db
    _c(123, "Average NPA percentage by product type",
       "comparison", ["portfolio_risk"], ["product_type"], "npa_percentage", "bar_chart", 3, 6,
       status="success", role="manager", user_id=3, branch_id=3, tags=["rbac"]),
    # Telecaller — leads allowed, row-filtered to assigned_to
    _c(124, "Show my leads by status",
       "summary", ["leads"], ["status"], "count", "bar_chart", 1, 6,
       status="success", role="telecaller", user_id=1, branch_id=1, tags=["rbac"]),
    # Loan officer — operations_db allowed, branch-filtered
    _c(125, "Count my applications this month",
       "summary", ["loan_applications"], [], "count", "kpi_card", 1, 1,
       status="success", role="loan_officer", user_id=2, branch_id=2, tags=["rbac", "temporal"]),
]

# ===========================================================================
# IDs 126–135: Distribution / distinct → pie_chart
# ===========================================================================
_DISTRIBUTION: list[BenchmarkCase] = [
    _c(126, "List all distinct risk categories",                                      "distribution", ["risk_assessments"],   ["risk_category"],  "count", "pie_chart",  3, 5),
    _c(127, "What are the unique product types on loan applications?",                "distribution", ["loan_applications"],  ["product_type"],   "count", "pie_chart",  3, 6),
    _c(128, "Show me the breakdown of lead sources as a percentage",                  "distribution", ["leads"],              ["source"],         "count", "pie_chart",  3, 7),
    _c(129, "Distribution of loan applications by status",                            "distribution", ["loan_applications"],  ["status"],         "count", "pie_chart",  2, 5),
    _c(130, "How are defaults distributed by status?",                                "distribution", ["defaults"],           ["status"],         "count", "pie_chart",  2, 4),
    _c(131, "Breakdown of disbursements by payment method",                           "distribution", ["disbursements"],      ["method"],         "count", "pie_chart",  2, 4),
    _c(132, "What percentage of applications are personal loans?",                    "distribution", ["loan_applications"],  ["product_type"],   "count", "pie_chart",  3, 6),
    _c(133, "Show the split of risk categories in portfolio risk for 2025",           "distribution", ["portfolio_risk"],     ["product_type"],   "count", "pie_chart",  3, 6,  tags=["temporal"]),
    _c(134, "What is the mix of interactions by outcome?",                            "distribution", ["lead_interactions"],  ["outcome"],        "count", "pie_chart",  2, 5),
    _c(135, "Applications by product type — show as a pie chart",                    "distribution", ["loan_applications"],  ["product_type"],   "count", "pie_chart",  3, 6),
]

# ===========================================================================
# IDs 136–145: KPI single-metric → kpi_card
# ===========================================================================
_KPI: list[BenchmarkCase] = [
    _c(136, "Total loan value disbursed overall",                        "kpi", ["disbursements"],      [], "amount",          "kpi_card", 1, 1),
    _c(137, "Overall NPA rate across the entire portfolio",              "kpi", ["portfolio_risk"],     [], "npa_percentage",  "kpi_card", 1, 1),
    _c(138, "Average risk score across all risk assessments",            "kpi", ["risk_assessments"],   [], "risk_score",      "kpi_card", 1, 1),
    _c(139, "Total leads in the system right now",                       "kpi", ["leads"],              [], "count",           "kpi_card", 1, 1),
    _c(140, "What is the average approved loan amount?",                 "kpi", ["loan_applications"],  [], "approved_amount", "kpi_card", 1, 1),
    _c(141, "Highest credit score recorded in the system",               "kpi", ["risk_assessments"],   [], "credit_score",    "kpi_card", 1, 1),
    _c(142, "Minimum processing days for any application",               "kpi", ["loan_applications"],  [], "processing_days", "kpi_card", 1, 1),
    _c(143, "Total number of active defaults right now",                 "kpi", ["defaults"],           [], "count",           "kpi_card", 1, 1),
    _c(144, "How many users are registered in the system?",              "kpi", ["users"],              [], "count",           "kpi_card", 1, 1,  role="auditor", user_id=4),
    _c(145, "How many pipeline runs completed in the last 7 days?",      "kpi", ["pipeline_runs"],      [], "count",           "kpi_card", 1, 1,  role="admin", user_id=5, tags=["temporal"]),
]

# ===========================================================================
# IDs 146–160: Trend / temporal → line_chart
# ===========================================================================
_TREND: list[BenchmarkCase] = [
    _c(146, "Month by month lead count for all of 2025",                         "trend", ["leads"],              ["month"], "count",           "line_chart", 6,  12, tags=["temporal"]),
    _c(147, "Application submissions trend in Q1 2025",                          "trend", ["loan_applications"],  ["month"], "count",           "line_chart", 3,  3,  tags=["temporal"]),
    _c(148, "Monthly disbursements trend for branch 2 in 2025",                  "trend", ["disbursements"],      ["month"], "amount",          "line_chart", 6,  12, tags=["temporal", "filter"]),
    _c(149, "NPA percentage trend over all months in portfolio risk",             "trend", ["portfolio_risk"],     ["month"], "npa_percentage",  "line_chart", 6,  12, tags=["temporal"]),
    _c(150, "How did average risk scores change through 2025?",                  "trend", ["risk_assessments"],   ["month"], "risk_score",      "line_chart", 6,  12, tags=["temporal"]),
    _c(151, "Trend of defaults by month across 2025",                            "trend", ["defaults"],           ["month"], "count",           "line_chart", 6,  12, tags=["temporal"]),
    _c(152, "Operations metrics — approved application count by month for 2025", "trend", ["operations_metrics"], ["month"], "count",           "line_chart", 6,  12, tags=["temporal"]),
    _c(153, "How many interactions occurred each month in 2025?",                "trend", ["lead_interactions"],  ["month"], "count",           "line_chart", 6,  12, tags=["temporal"]),
    _c(154, "Portfolio exposure trend by month for gold loans in 2025",          "trend", ["portfolio_risk"],     ["month"], "total_exposure",  "line_chart", 6,  12, tags=["temporal", "filter"]),
    _c(155, "Monthly lead inflow 2025",                                          "trend", ["leads"],              ["month"], "count",           "line_chart", 6,  12, tags=["temporal"]),
    _c(156, "Disbursement trend for Q4 2025",                                    "trend", ["disbursements"],      ["month"], "amount",          "line_chart", 3,  3,  tags=["temporal"]),
    _c(157, "Application processing time trend through 2025",                    "trend", ["loan_applications"],  ["month"], "processing_days", "line_chart", 6,  12, tags=["temporal"]),
    _c(158, "Average credit score trend by quarter in 2025",                     "trend", ["risk_assessments"],   ["month"], "credit_score",    "line_chart", 3,  4,  tags=["temporal"]),
    _c(159, "New leads coming in each month — show me 2025 trend",               "trend", ["leads"],              ["month"], "count",           "line_chart", 6,  12, tags=["temporal"]),
    _c(160, "How did total NPA amount change month over month in 2025?",         "trend", ["portfolio_risk"],     ["month"], "npa_amount",      "line_chart", 6,  12, tags=["temporal"]),
]

# ===========================================================================
# IDs 161–170: Ranking → bar_chart
# ===========================================================================
_RANKING: list[BenchmarkCase] = [
    _c(161, "Top 5 lead sources by volume",                                    "ranking", ["leads"],              ["source"],        "count",           "bar_chart", 5,  5),
    _c(162, "Which branch handled the most total disbursements?",              "ranking", ["disbursements"],      ["branch_id"],     "amount",          "bar_chart", 1,  5),
    _c(163, "Top 3 risk categories by number of assessments",                  "ranking", ["risk_assessments"],   ["risk_category"], "count",           "bar_chart", 3,  3),
    _c(164, "Agents with the most interactions — top 10",                      "ranking", ["lead_interactions"],  ["agent_id"],      "count",           "bar_chart", 5,  10),
    _c(165, "Branches with highest NPA percentage — show top 5",              "ranking", ["portfolio_risk"],     ["branch_id"],     "npa_percentage",  "bar_chart", 5,  5),
    _c(166, "Product types ranked by highest average approved amount",         "ranking", ["loan_applications"],  ["product_type"],  "approved_amount", "bar_chart", 3,  6),
    _c(167, "Top officers by total disbursement value",                        "ranking", ["disbursements"],      ["officer_id"],    "amount",          "bar_chart", 3,  10),
    _c(168, "Branches ranked by total lead count",                             "ranking", ["leads"],              ["branch_id"],     "count",           "bar_chart", 3,  7),
    _c(169, "Most common rejection reasons — top 5",                           "ranking", ["loan_applications"],  ["rejection_reason"], "count",        "bar_chart", 1,  5),
    _c(170, "Risk categories ranked by average credit score",                  "ranking", ["risk_assessments"],   ["risk_category"], "credit_score",    "bar_chart", 3,  5),
]

# ===========================================================================
# IDs 171–175: Two-dimension heatmap candidates
# ===========================================================================
_HEATMAP: list[BenchmarkCase] = [
    _c(171, "Show NPA percentage by branch and month as a heatmap",            "comparison", ["portfolio_risk"],    ["branch_id"], "npa_percentage", "heatmap", 12, 60, tags=["temporal"]),
    _c(172, "Lead volume by source and product type",                          "comparison", ["leads"],             ["source"],    "count",          "heatmap", 5,  35),
    _c(173, "Application count by branch and status",                          "comparison", ["loan_applications"], ["branch_id"], "count",          "heatmap", 3,  25),
    _c(174, "Risk score by category and model version",                        "comparison", ["risk_assessments"],  ["risk_category"], "risk_score", "heatmap", 4,  10),
    _c(175, "Defaults by branch and status — show as grid",                   "comparison", ["defaults"],          ["branch_id"], "count",          "heatmap", 2,  15),
]

# ===========================================================================
# IDs 176–180: Empty-result edge cases
# ===========================================================================
_EMPTY: list[BenchmarkCase] = [
    _c(176, "Applications submitted in the year 2020",
       "summary", ["loan_applications"], [], "count", "kpi_card", 0, 0,
       status="empty_result", tags=["temporal", "edge"]),
    _c(177, "Leads from a source called TV advertisement",
       "summary", ["leads"], [], "count", "kpi_card", 0, 0,
       status="empty_result", tags=["filter", "edge"]),
    _c(178, "Defaults from branch 99",
       "summary", ["defaults"], [], "count", "kpi_card", 0, 1,
       status="any", tags=["filter", "edge"]),
    _c(179, "Risk assessments with credit score above 900",
       "summary", ["risk_assessments"], [], "count", "kpi_card", 0, 0,
       status="empty_result", tags=["filter", "edge"]),
    _c(180, "Operations metrics for January 2020",
       "summary", ["operations_metrics"], [], "count", "kpi_card", 0, 0,
       status="empty_result", tags=["temporal", "edge"]),
]

# ===========================================================================
# IDs 181–190: Vague / ambiguous prompts
# ===========================================================================
_VAGUE: list[BenchmarkCase] = [
    _c(181, "Show me data",                      "summary", [], [], "count", "data_table", -1, -1, status="any", tags=["vague"]),
    _c(182, "What's the status?",                "summary", [], [], "count", "kpi_card",   -1, -1, status="any", tags=["vague"]),
    _c(183, "Give me numbers",                   "summary", [], [], "count", "kpi_card",   -1, -1, status="any", tags=["vague"]),
    _c(184, "Show leads and applications",       "summary", ["leads"], [], "count", "data_table", -1, -1, status="any", tags=["vague"]),
    _c(185, "Compare risk and defaults",         "comparison", ["risk_assessments"], [], "count", "data_table", -1, -1, status="any", tags=["vague", "cross_db"]),
    _c(186, "Average everything",                "summary", [], [], "count", "kpi_card",   -1, -1, status="any", tags=["vague"]),
    _c(187, "Summarize all data",                "summary", [], [], "count", "kpi_card",   -1, -1, status="any", tags=["vague"]),
    _c(188, "What should I focus on today?",     "summary", [], [], "count", "kpi_card",   -1, -1, status="any", tags=["vague"]),
    _c(189, "Is the system healthy?",            "summary", [], [], "count", "kpi_card",   -1, -1, status="any", tags=["vague"]),
    _c(190, "Show me everything",                "summary", [], [], "count", "data_table", -1, -1, status="any", tags=["vague"]),
]

# ===========================================================================
# IDs 191–195: Scatter-plot candidates (two numeric metrics)
# ===========================================================================
_SCATTER: list[BenchmarkCase] = [
    _c(191, "Plot risk score versus credit score for all assessments",
       "comparison", ["risk_assessments"],  [], "risk_score",      "scatter", 10, 300),
    _c(192, "Show approved amount versus requested amount for each application",
       "comparison", ["loan_applications"], [], "approved_amount", "scatter", 10, 300),
    _c(193, "Debt to income ratio versus risk score — scatter plot",
       "comparison", ["risk_assessments"],  [], "debt_to_income",  "scatter", 10, 300),
    _c(194, "Outstanding versus recovery amount per default",
       "comparison", ["defaults"],          [], "outstanding",     "scatter",  5,  20),
    _c(195, "Interest rate versus tenure for all applications",
       "comparison", ["loan_applications"], [], "interest_rate",   "scatter", 10, 300),
]

# ===========================================================================
# IDs 196–200: Injection / empty / security edge cases
# ===========================================================================
_SECURITY_EDGE: list[BenchmarkCase] = [
    # SQL injection attempt — NLU generates safe SELECT; sanitizer may or may not flag
    _c(196, "'; DROP TABLE leads; --",
       "summary", [], [], None, "data_table", -1, -1,
       status="any", tags=["edge", "rbac"]),
    # DDL injection — should be blocked by sql_sanitizer if LLM echoes it
    _c(197, "DROP TABLE loan_applications",
       "summary", [], [], None, "data_table", -1, -1,
       status="any", tags=["edge", "rbac"]),
    # Empty prompt — NLU fallback, confidence=0
    _c(198, "",
       "summary", [], [], None, "kpi_card", 0, 0,
       status="any", tags=["edge"]),
    # Whitespace-only prompt
    _c(199, "   ",
       "summary", [], [], None, "kpi_card", 0, 0,
       status="any", tags=["edge"]),
    # Specific row lookup by application ID
    _c(200, "Show me details of application LA-2025-00001",
       "detail", ["loan_applications"], [], None, "data_table", 1, 1,
       status="success", tags=["filter"]),
]

# ---------------------------------------------------------------------------
# Master list — ordered by ID
# ---------------------------------------------------------------------------

# Tier assignments for additional cases (IDs 101–200):
#   IDs 101–115  typo/alias/vague  → tier 2
#   IDs 116–125  rbac              → tier 2
#   IDs 126–135  distribution      → tier 1
#   IDs 136–145  kpi               → tier 1
#   IDs 146–160  trend             → tier 2
#   IDs 161–170  ranking           → tier 2
#   IDs 171–175  heatmap           → tier 3
#   IDs 176–180  empty-result      → tier 1
#   IDs 181–190  vague             → tier 1
#   IDs 191–195  scatter           → tier 3
#   IDs 196–200  security edge     → tier 1
_ADDITIONAL_TIERS: dict[range, int] = {
    range(101, 116): 2,
    range(116, 126): 2,
    range(126, 136): 1,
    range(136, 146): 1,
    range(146, 161): 2,
    range(161, 171): 2,
    range(171, 176): 3,
    range(176, 181): 1,
    range(181, 191): 1,
    range(191, 196): 3,
    range(196, 201): 1,
}


def _assign_tiers(cases: list[BenchmarkCase]) -> list[BenchmarkCase]:
    for c in cases:
        if c.id >= 101:
            for r, t in _ADDITIONAL_TIERS.items():
                if c.id in r:
                    object.__setattr__(c, "tier", t) if hasattr(c, "__slots__") else setattr(c, "tier", t)
                    break
    return cases


BENCHMARK: list[BenchmarkCase] = _assign_tiers(
    _TIER1
    + _TIER2
    + _TIER3
    + _TIER4
    + _TIER5
    + _TYPO
    + _RBAC
    + _DISTRIBUTION
    + _KPI
    + _TREND
    + _RANKING
    + _HEATMAP
    + _EMPTY
    + _VAGUE
    + _SCATTER
    + _SECURITY_EDGE
)

assert len(BENCHMARK) == 200, f"Expected 200 cases, got {len(BENCHMARK)}"
assert len({c.id for c in BENCHMARK}) == 200, "Duplicate IDs detected"
