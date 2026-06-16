# 100 Natural-Language Prompts (Schema-Grounded)

Benchmark prompts derived from [DATABASE_SCHEMAS.md](./DATABASE_SCHEMAS.md). Ordered roughly **simple → complex**: single-metric questions first, then filtered aggregates, trends, rankings, cross-table reasoning, and multi-domain analytics.

**Domains:** `leads_db` (leads, lead_interactions), `operations_db` (loan_applications, operations_metrics, disbursements), `risk_db` (risk_assessments, defaults, portfolio_risk), `audit_db` (users, conversations, pipeline_runs, agent_steps, security_events).

---

## Tier 1 — Simple (single focus, minimal filters)

1. How many leads do we have in total?
2. Show me a count of loan applications.
3. How many disbursement records are there?
4. What is the total number of risk assessments?
5. Count how many loans are in default.
6. How many rows are in portfolio risk snapshots?
7. List all distinct lead statuses.
8. What product types exist on loan applications?
9. Show me every disbursement method we use.
10. What risk categories appear in risk assessments?
11. How many lead sources do we track?
12. Summarize lead counts by status.
13. How many applications are disbursed versus rejected?
14. What is the average requested amount across all leads?
15. What is the average approved amount on applications?
16. Show total disbursed amount across all disbursements.
17. What is the average credit score in risk assessments?
18. What is the average risk score overall?
19. How many defaults are active versus recovered?
20. Count interactions grouped by interaction type.
21. How many applications were submitted this year?
22. Show me the number of leads created last month.
23. What is the median tenure in months for applications?
24. List the top five branches by number of leads.
25. Which branch has the most loan applications?

---

## Tier 2 — Medium (filters, one dimension, basic time)

26. How many leads came from each source?
27. Break down leads by product type.
28. Show application counts by branch for 2025.
29. Total disbursements by branch this quarter.
30. Average disbursement amount by payment method.
31. How many interactions did each agent complete?
32. Average call duration in seconds by interaction outcome.
33. Count applications by status for personal loans only.
34. Show leads assigned to each agent ID.
35. How many new leads versus converted leads by month?
36. Operations metrics: total applications per month for branch 3.
37. Average processing days from operations metrics by product type.
38. Total disbursed from operations metrics for home loans in Q4.
39. Risk assessments where recommendation is reject — how many per category?
40. Average debt-to-income ratio by risk category.
41. Defaults with status active — outstanding amount by branch.
42. Sum recovery amount by default status.
43. Portfolio risk: average NPA percentage by product type for December 2025.
44. Total exposure from portfolio risk for branch 2 last year.
45. Leads created in the last 30 days by source.
46. Applications submitted between January and March 2025 by officer.
47. Disbursements in 2025 using bank transfer versus UPI.
48. Risk assessments using model version v2.2 — count by recommendation.
49. Show average days overdue for defaults created in 2025.
50. Lead interactions in the past week by type.

---

## Tier 3 — Intermediate (comparisons, rankings, multi-filter)

51. Rank branches by total disbursed amount in 2025.
52. Top 10 applications by approved amount among disbursed loans.
53. Which lead source has the highest conversion rate?
54. Compare average requested amount versus approved amount by product type.
55. Month-over-month change in approvals from operations metrics for branch 1.
56. Trend of total disbursed from operations metrics for all of 2025.
57. NPA amount trend by month from portfolio risk for gold loans.
58. Compare average risk score between high and medium risk categories.
59. Applications with processing days above 14 — count by branch.
60. Leads with status converted — average time from created_at to converted_at.
61. Disbursements per officer — who disbursed the most in rupees?
62. Rejection reasons — top five by frequency.
63. Defaults: ratio of recovery amount to outstanding by status.
64. Portfolio risk: branches with NPA percentage above 4 percent in any month.
65. Lead interactions with duration over 600 seconds — breakdown by outcome.
66. Applications missing disbursed_at but status disbursed — how many?
67. Risk assessments with credit score below 600 — distribution by category.
68. Operations metrics: approvals minus rejections by month and branch.
69. Average interest rate by product type for disbursed applications only.
70. Leads from website source versus referral — volume and average requested amount.

---

## Tier 4 — Advanced (ratios, cohorts, implied cross-domain logic)

71. Approval rate: approvals divided by applications in operations metrics per month.
72. Default rate: count of defaults divided by disbursed applications by branch.
73. For each product type, average risk score of assessments linked to disbursed applications.
74. Compare portfolio NPA percentage to operations rejection counts by product type for 2025.
75. Leads that converted — show matching application count and average approved amount (conceptually by lead_id).
76. Total outstanding in defaults versus total exposure in portfolio risk for the same branch and month.
77. Average processing days on applications versus avg_processing_days in operations_metrics for branch 5.
78. Risk category mix for applications submitted in Q2 2025 (via assessment_date alignment).
79. Disbursement amount sum per application_id versus approved_amount — highlight large gaps.
80. Lead interaction volume per lead — identify leads with more than ten touches.
81. Officers with above-average disbursement count and below-average application processing time.
82. Monthly trend: new leads versus new applications — are we converting funnel in sync?
83. Product types where average risk score increased from first half to second half of 2025.
84. Branches where defaults outstanding exceeds 10 percent of portfolio total_exposure (same snapshot month).
85. Correlation-style view: average credit score versus average approved amount by product type.
86. Lead source performance: leads created, interactions count, and converted count by source.
87. For each branch, worst month by NPA percentage in portfolio_risk and the provision_amount that month.
88. Applications rejected — average risk_score of their assessments if present.
89. Time from submitted_at to disbursed_at — average by product type for disbursed loans.
90. Defaults active — rank branches by days_overdue weighted by outstanding.

---

## Tier 5 — Complex (multi-step narrative, audit + security, stress tests)

91. Executive summary KPIs: total leads, active pipeline applications, total disbursed YTD, current NPA percentage portfolio-wide for latest snapshot.
92. Cross-database story: top three branches by disbursements and their average risk score and NPA percentage for the same period.
93. Identify product types where rejections in operations_metrics rose while risk recommendation approve stayed high — possible misalignment.
94. Drill into branch 4: leads by status, applications by status, and risk category distribution for that branch’s applications.
95. Cohort: applications disbursed in H1 2025 — how many appear in defaults with default_date in H2 2025?
96. Compare interaction outcomes for leads that eventually converted versus those still new after 90 days.
97. Portfolio risk snapshot for December 2025: exposure, NPA, provision, and avg_risk_score — ranked product types within each branch.
98. Officer workload: count of applications as officer_id plus count of disbursements as officer_id — combined ranking.
99. For gold loans, show monthly operations_metrics disbursements count alongside portfolio_risk npa_amount to spot stress months.
100. Auditor-style: list pipeline runs in the last seven days with status failed, joined conceptually with any security_events for those runs (same user or run_id when present), and summarize severity counts.

---

## Usage notes

- Prompts **81–100** often require **multiple subqueries or merge strategies** in the multi-agent pipeline; some may need role-appropriate access (telecaller versus admin).
- **Cross-database** items (71–100) assume the planner joins or merges on shared keys (`lead_id`, `application_id`, `branch_id`, `product_type`, time buckets).
- **Audit_db** prompts (100) are most relevant for **admin/auditor** roles; other roles may hit RBAC boundaries by design.

---

*Generated from schema columns and relationships documented in `docs/DATABASE_SCHEMAS.md`.*
