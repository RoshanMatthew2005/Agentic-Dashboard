# Pipeline Accuracy Report — baseline (2026-05-11)

## Summary


| Metric                   | Score     |
| ------------------------ | --------- |
| **PAS**                  | **0.520** |
| NLU (w=0.2)              | 0.787     |
| Schema (w=0.25)          | 0.465     |
| SQL (w=0.25)             | 0.315     |
| Widget (w=0.15)          | 0.690     |
| Data (w=0.15)            | 0.427     |
| Total prompts            | 200       |
| Pass (PAS ≥ 0.80)        | 50 (25%)  |
| Fail                     | 150       |
| Runner errors / timeouts | 0         |


## Per-Tier Breakdown


| Tier | Count | PAS   | NLU   | Schema | SQL   | Widget | Data  |
| ---- | ----- | ----- | ----- | ------ | ----- | ------ | ----- |
| 1    | 110   | 0.581 | 0.774 | 0.527  | 0.418 | 0.768  | 0.500 |
| 2    | 50    | 0.457 | 0.842 | 0.380  | 0.180 | 0.620  | 0.370 |
| 3    | 10    | 0.505 | 0.840 | 0.600  | 0.300 | 0.550  | 0.200 |
| 4    | 20    | 0.466 | 0.805 | 0.450  | 0.200 | 0.575  | 0.375 |
| 5    | 10    | 0.284 | 0.570 | 0.100  | 0.100 | 0.550  | 0.250 |


## Per-Role Breakdown


| Role         | Count | PAS   | NLU   | Schema | SQL   | Widget | Data  |
| ------------ | ----- | ----- | ----- | ------ | ----- | ------ | ----- |
| admin        | 187   | 0.526 | 0.803 | 0.465  | 0.332 | 0.690  | 0.420 |
| auditor      | 2     | 0.250 | 0.500 | 0.000  | 0.000 | 0.750  | 0.250 |
| loan_officer | 3     | 0.638 | 0.567 | 1.000  | 0.000 | 1.000  | 0.833 |
| manager      | 2     | 0.100 | 0.500 | 0.000  | 0.000 | 0.000  | 0.000 |
| telecaller   | 6     | 0.496 | 0.583 | 0.500  | 0.167 | 0.750  | 0.667 |


## Per-Tag Breakdown


| Tag      | Count | PAS   | Worst Layer    |
| -------- | ----- | ----- | -------------- |
| cross_db | 23    | 0.415 | SQL (0.174)    |
| edge     | 10    | 0.913 | Schema (0.800) |
| filter   | 37    | 0.486 | SQL (0.338)    |
| rbac     | 12    | 0.580 | SQL (0.250)    |
| temporal | 55    | 0.455 | SQL (0.209)    |
| typo     | 12    | 0.414 | Schema (0.083) |
| vague    | 13    | 1.000 | NLU (1.000)    |


## Failing Prompts (PAS < 0.80, 150 total)


| ID  | Prompt                              | Role         | Exp Intent   | Act Intent   | Exp Tables         | Act Tables                           | Exp Widget  | Act Widget | PAS  | Worst Layer   |
| --- | ----------------------------------- | ------------ | ------------ | ------------ | ------------------ | ------------------------------------ | ----------- | ---------- | ---- | ------------- |
| 2   | Show me a count of loan application | admin        | summary      | kpi          | loan_applications  | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 5   | Count how many loans are in default | admin        | summary      | kpi          | defaults           | defaults                             | kpi_card    | kpi_card   | 0.61 | SQL (0.00)    |
| 8   | What product types exist on loan ap | admin        | distribution | distribution | loan_applications  | loan_applications                    | pie_chart   | pie_chart  | 0.60 | SQL (0.00)    |
| 9   | Show me every disbursement method w | admin        | distribution | distribution | disbursements      | -                                    | pie_chart   | pie_chart  | 0.35 | Schema (0.00) |
| 10  | What risk categories appear in risk | admin        | distribution | distribution | risk_assessments   | -                                    | pie_chart   | pie_chart  | 0.35 | Schema (0.00) |
| 11  | How many lead sources do we track?  | admin        | summary      | distribution | leads              | -                                    | kpi_card    | pie_chart  | 0.07 | NLU (0.00)    |
| 12  | Summarize lead counts by status.    | admin        | summary      | distribution | leads              | leads                                | bar_chart   | pie_chart  | 0.33 | NLU (0.00)    |
| 14  | What is the average requested amoun | admin        | summary      | kpi          | leads              | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 15  | What is the average approved amount | admin        | summary      | kpi          | loan_applications  | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 16  | Show total disbursed amount across  | admin        | summary      | kpi          | disbursements      | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 18  | What is the average risk score over | admin        | summary      | kpi          | risk_assessments   | loan_applications                    | kpi_card    | kpi_card   | 0.69 | Schema (0.00) |
| 19  | How many defaults are active versus | admin        | comparison   | comparison   | defaults           | loan_applications                    | bar_chart   | bar_chart  | 0.68 | Schema (0.00) |
| 20  | Count interactions grouped by inter | admin        | summary      | distribution | lead_interactions  | -                                    | bar_chart   | pie_chart  | 0.07 | NLU (0.00)    |
| 21  | How many applications were submitte | admin        | summary      | kpi          | loan_applications  | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 22  | Show me the number of leads created | admin        | summary      | kpi          | leads              | leads                                | kpi_card    | kpi_card   | 0.61 | SQL (0.00)    |
| 24  | List the top five branches by numbe | admin        | ranking      | ranking      | leads              | -                                    | bar_chart   | data_table | 0.20 | Schema (0.00) |
| 25  | Which branch has the most loan appl | admin        | ranking      | ranking      | loan_applications  | -                                    | bar_chart   | data_table | 0.28 | Schema (0.00) |
| 26  | How many leads came from each sourc | admin        | distribution | distribution | leads              | leads                                | pie_chart   | pie_chart  | 0.60 | SQL (0.00)    |
| 27  | Break down leads by product type.   | admin        | comparison   | distribution | leads              | -                                    | bar_chart   | pie_chart  | 0.21 | Schema (0.00) |
| 28  | Show application counts by branch f | admin        | comparison   | comparison   | loan_applications  | -                                    | bar_chart   | bar_chart  | 0.35 | Schema (0.00) |
| 29  | Total disbursements by branch this  | admin        | comparison   | comparison   | disbursements      | -                                    | bar_chart   | bar_chart  | 0.35 | Schema (0.00) |
| 31  | How many interactions did each agen | admin        | ranking      | kpi          | lead_interactions  | -                                    | bar_chart   | kpi_card   | 0.00 | NLU (0.00)    |
| 32  | Average call duration in seconds by | admin        | comparison   | comparison   | lead_interactions  | -                                    | bar_chart   | bar_chart  | 0.35 | Schema (0.00) |
| 33  | Count applications by status for pe | admin        | summary      | distribution | loan_applications  | loan_applications                    | bar_chart   | pie_chart  | 0.33 | NLU (0.00)    |
| 34  | Show leads assigned to each agent I | admin        | ranking      | detail       | leads              | leads                                | bar_chart   | data_table | 0.65 | NLU (0.00)    |
| 35  | How many new leads versus converted | admin        | comparison   | comparison   | leads              | -                                    | line_chart  | bar_chart  | 0.28 | Schema (0.00) |
| 36  | Operations metrics: total applicati | admin        | trend        | summary      | operations_metrics | -                                    | line_chart  | kpi_card   | 0.00 | NLU (0.00)    |
| 37  | Average processing days from operat | admin        | comparison   | kpi          | operations_metrics | -                                    | bar_chart   | kpi_card   | 0.00 | NLU (0.00)    |
| 39  | Risk assessments where recommendati | admin        | summary      | distribution | risk_assessments   | risk_assessments                     | bar_chart   | pie_chart  | 0.33 | NLU (0.00)    |
| 41  | Defaults with status active — outst | admin        | comparison   | comparison   | defaults           | defaults                             | bar_chart   | bar_chart  | 0.60 | SQL (0.00)    |
| 42  | Sum recovery amount by default stat | admin        | comparison   | summary      | defaults           | loan_applications                    | bar_chart   | kpi_card   | 0.33 | NLU (0.00)    |
| 43  | Portfolio risk: average NPA percent | admin        | comparison   | summary      | portfolio_risk     | loan_applications                    | bar_chart   | kpi_card   | 0.33 | NLU (0.00)    |
| 44  | Total exposure from portfolio risk  | admin        | summary      | kpi          | portfolio_risk     | portfolio_risk                       | kpi_card    | kpi_card   | 0.61 | SQL (0.00)    |
| 45  | Leads created in the last 30 days b | admin        | comparison   | ranking      | leads              | -                                    | bar_chart   | data_table | 0.14 | Schema (0.00) |
| 46  | Applications submitted between Janu | admin        | comparison   | summary      | loan_applications  | loan_applications                    | bar_chart   | kpi_card   | 0.25 | NLU (0.00)    |
| 47  | Disbursements in 2025 using bank tr | admin        | comparison   | comparison   | disbursements      | -                                    | bar_chart   | bar_chart  | 0.35 | Schema (0.00) |
| 48  | Risk assessments using model versio | admin        | summary      | distribution | risk_assessments   | risk_assessments                     | bar_chart   | pie_chart  | 0.72 | NLU (0.00)    |
| 49  | Show average days overdue for defau | admin        | summary      | kpi          | defaults           | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 50  | Lead interactions in the past week  | admin        | comparison   | distribution | lead_interactions  | -                                    | bar_chart   | pie_chart  | 0.21 | Schema (0.00) |
| 51  | Rank branches by total disbursed am | admin        | ranking      | ranking      | disbursements      | -                                    | bar_chart   | data_table | 0.20 | Schema (0.00) |
| 52  | Top 10 applications by approved amo | admin        | ranking      | ranking      | loan_applications  | -                                    | data_table  | data_table | 0.35 | Schema (0.00) |
| 53  | Which lead source has the highest c | admin        | ranking      | ranking      | leads              | leads                                | bar_chart   | data_table | 0.45 | SQL (0.00)    |
| 54  | Compare average requested amount ve | admin        | comparison   | comparison   | loan_applications  | loan_applications                    | stacked_bar | bar_chart  | 0.53 | SQL (0.00)    |
| 55  | Month-over-month change in approval | admin        | trend        | trend        | operations_metrics | loan_applications                    | line_chart  | line_chart | 0.75 | Schema (0.00) |
| 57  | NPA amount trend by month from port | admin        | trend        | trend        | portfolio_risk     | portfolio_risk                       | line_chart  | bar_chart  | 0.53 | SQL (0.00)    |
| 58  | Compare average risk score between  | admin        | comparison   | comparison   | risk_assessments   | loan_applications                    | bar_chart   | bar_chart  | 0.35 | Schema (0.00) |
| 59  | Applications with processing days a | admin        | summary      | ranking      | loan_applications  | -                                    | bar_chart   | data_table | 0.00 | NLU (0.00)    |
| 60  | Leads with status converted — avera | admin        | summary      | kpi          | leads              | loan_applications                    | kpi_card    | kpi_card   | 0.69 | Schema (0.00) |
| 61  | Disbursements per officer — who dis | admin        | ranking      | ranking      | disbursements      | -                                    | bar_chart   | data_table | 0.20 | Schema (0.00) |
| 62  | Rejection reasons — top five by fre | admin        | ranking      | ranking      | loan_applications  | -                                    | bar_chart   | data_table | 0.28 | Schema (0.00) |
| 63  | Defaults: ratio of recovery amount  | admin        | comparison   | kpi          | defaults           | -                                    | bar_chart   | kpi_card   | 0.00 | NLU (0.00)    |
| 64  | Portfolio risk: branches with NPA p | admin        | summary      | ranking      | portfolio_risk     | loan_applications                    | data_table  | bar_chart  | 0.40 | NLU (0.00)    |
| 65  | Lead interactions with duration ove | admin        | summary      | distribution | lead_interactions  | -                                    | bar_chart   | pie_chart  | 0.07 | NLU (0.00)    |
| 68  | Operations metrics: approvals minus | admin        | comparison   | trend        | operations_metrics | -                                    | line_chart  | bar_chart  | 0.07 | NLU (0.00)    |
| 69  | Average interest rate by product ty | admin        | comparison   | comparison   | loan_applications  | loan_applications                    | bar_chart   | bar_chart  | 0.60 | SQL (0.00)    |
| 70  | Leads from website source versus re | admin        | comparison   | comparison   | leads              | leads                                | stacked_bar | bar_chart  | 0.53 | SQL (0.00)    |
| 73  | Average risk score per product type | admin        | comparison   | comparison   | risk_assessments   | -                                    | bar_chart   | bar_chart  | 0.35 | Schema (0.00) |
| 74  | Portfolio NPA percentage vs rejecti | admin        | comparison   | comparison   | portfolio_risk     | -                                    | bar_chart   | bar_chart  | 0.35 | Schema (0.00) |
| 75  | Converted leads — show matching app | admin        | summary      | detail       | leads              | -                                    | data_table  | data_table | 0.36 | Schema (0.00) |
| 77  | Avg processing days on applications | admin        | comparison   | comparison   | loan_applications  | loan_applications,operations_metrics | kpi_card    | bar_chart  | 0.60 | SQL (0.00)    |
| 78  | Risk category mix for applications  | admin        | distribution | distribution | risk_assessments   | loan_applications,risk_assessments   | pie_chart   | pie_chart  | 0.60 | SQL (0.00)    |
| 79  | Disbursement sum per application vs | admin        | comparison   | comparison   | disbursements      | disbursements,loan_applications      | data_table  | bar_chart  | 0.45 | SQL (0.00)    |
| 80  | Lead interaction volume per lead —  | admin        | ranking      | detail       | lead_interactions  | -                                    | data_table  | data_table | 0.23 | NLU (0.00)    |
| 81  | Officers with above-average disburs | admin        | ranking      | comparison   | disbursements      | -                                    | data_table  | bar_chart  | 0.21 | Schema (0.00) |
| 82  | Monthly trend: new leads versus new | admin        | trend        | trend        | leads              | leads,loan_applications              | line_chart  | bar_chart  | 0.53 | SQL (0.00)    |
| 83  | Product types where avg risk score  | admin        | comparison   | comparison   | risk_assessments   | -                                    | bar_chart   | bar_chart  | 0.35 | Schema (0.00) |
| 84  | Branches where default outstanding  | admin        | summary      | comparison   | defaults           | portfolio_risk                       | data_table  | bar_chart  | 0.07 | NLU (0.00)    |
| 85  | Average credit score versus approve | admin        | comparison   | comparison   | risk_assessments   | -                                    | scatter     | bar_chart  | 0.20 | Schema (0.00) |
| 86  | Lead source performance: leads, int | admin        | comparison   | comparison   | leads              | -                                    | stacked_bar | bar_chart  | 0.28 | Schema (0.00) |
| 87  | For each branch, worst month by NPA | admin        | ranking      | ranking      | portfolio_risk     | loan_applications                    | data_table  | data_table | 0.35 | Schema (0.00) |
| 88  | Rejected applications — average ris | admin        | summary      | detail       | loan_applications  | -                                    | kpi_card    | data_table | 0.29 | Schema (0.00) |
| 90  | Active defaults — rank branches by  | admin        | ranking      | ranking      | defaults           | defaults                             | bar_chart   | data_table | 0.45 | SQL (0.00)    |
| 91  | Executive KPIs: total leads, pipeli | admin        | kpi          | kpi          | leads              | -                                    | kpi_card    | kpi_card   | 0.42 | Schema (0.00) |
| 93  | Product types where rejections rose | admin        | comparison   | comparison   | operations_metrics | loan_applications                    | data_table  | bar_chart  | 0.20 | Schema (0.00) |
| 94  | Drill into branch 4: leads, applica | admin        | detail       | detail       | leads              | -                                    | data_table  | data_table | 0.35 | Schema (0.00) |
| 95  | Applications disbursed H1 2025 that | admin        | summary      | comparison   | loan_applications  | -                                    | kpi_card    | bar_chart  | 0.07 | NLU (0.00)    |
| 96  | Interaction outcomes: converted lea | admin        | comparison   | comparison   | lead_interactions  | -                                    | bar_chart   | bar_chart  | 0.35 | Schema (0.00) |
| 97  | Portfolio risk December 2025: expos | admin        | ranking      | kpi          | portfolio_risk     | -                                    | data_table  | kpi_card   | 0.07 | NLU (0.00)    |
| 98  | Officer workload: applications + di | admin        | ranking      | kpi          | loan_applications  | -                                    | bar_chart   | kpi_card   | 0.00 | NLU (0.00)    |
| 99  | Gold loans: monthly disbursements c | admin        | trend        | comparison   | operations_metrics | disbursements,portfolio_risk         | line_chart  | bar_chart  | 0.15 | NLU (0.00)    |
| 100 | Auditor view: failed pipeline runs  | admin        | detail       | summary      | pipeline_runs      | -                                    | data_table  | kpi_card   | 0.36 | Schema (0.00) |
| 101 | how mny leads do we have            | admin        | summary      | kpi          | leads              | loan_applications                    | kpi_card    | kpi_card   | 0.69 | Schema (0.00) |
| 103 | averge credit scroe                 | admin        | summary      | kpi          | risk_assessments   | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 104 | list loan application               | admin        | detail       | detail       | loan_applications  | -                                    | data_table  | data_table | 0.35 | Schema (0.00) |
| 105 | whats the npa%                      | admin        | summary      | kpi          | portfolio_risk     | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 106 | show me tat by product type         | admin        | comparison   | comparison   | loan_applications  | -                                    | bar_chart   | bar_chart  | 0.35 | Schema (0.00) |
| 107 | how many bad loans do we have       | admin        | summary      | kpi          | defaults           | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 108 | total bad debt                      | admin        | summary      | kpi          | defaults           | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 109 | how many enquiries this month       | admin        | summary      | kpi          | leads              | -                                    | kpi_card    | kpi_card   | 0.36 | Schema (0.00) |
| 110 | show performance for my branch      | manager      | summary      | summary      | loan_applications  | -                                    | bar_chart   | kpi_card   | 0.20 | Schema (0.00) |
| 111 | what is my conversion rate          | telecaller   | kpi          | kpi          | leads              | -                                    | kpi_card    | kpi_card   | 0.42 | Schema (0.00) |
| 112 | how are my leads doing              | telecaller   | summary      | summary      | leads              | -                                    | bar_chart   | kpi_card   | 0.20 | Schema (0.00) |
| 116 | Show me all risk assessments and th | telecaller   | detail       | detail       | risk_assessments   | -                                    | data_table  | data_table | 0.65 | SQL (0.00)    |
| 117 | List all pipeline runs from last we | telecaller   | detail       | detail       | pipeline_runs      | -                                    | data_table  | data_table | 0.65 | SQL (0.00)    |
| 118 | Show me security events from today  | loan_officer | detail       | detail       | security_events    | -                                    | data_table  | data_table | 0.65 | SQL (0.00)    |
| 120 | List all user conversations in the  | loan_officer | detail       | detail       | conversations      | loan_applications                    | data_table  | data_table | 0.65 | SQL (0.00)    |
| 121 | How many portfolio risk records are | admin        | summary      | kpi          | portfolio_risk     | portfolio_risk                       | kpi_card    | kpi_card   | 0.61 | SQL (0.00)    |
| 122 | Show lead counts by status          | auditor      | summary      | distribution | leads              | -                                    | bar_chart   | pie_chart  | 0.07 | NLU (0.00)    |
| 123 | Average NPA percentage by product t | manager      | comparison   | kpi          | portfolio_risk     | -                                    | bar_chart   | kpi_card   | 0.00 | NLU (0.00)    |
| 124 | Show my leads by status             | telecaller   | summary      | distribution | leads              | -                                    | bar_chart   | pie_chart  | 0.15 | NLU (0.00)    |
| 125 | Count my applications this month    | loan_officer | summary      | kpi          | loan_applications  | loan_applications                    | kpi_card    | kpi_card   | 0.61 | SQL (0.00)    |
| 127 | What are the unique product types o | admin        | distribution | distribution | loan_applications  | -                                    | pie_chart   | pie_chart  | 0.35 | Schema (0.00) |
| 128 | Show me the breakdown of lead sourc | admin        | distribution | distribution | leads              | -                                    | pie_chart   | pie_chart  | 0.35 | Schema (0.00) |
| 129 | Distribution of loan applications b | admin        | distribution | distribution | loan_applications  | loan_applications                    | pie_chart   | pie_chart  | 0.60 | SQL (0.00)    |
| 130 | How are defaults distributed by sta | admin        | distribution | distribution | defaults           | defaults                             | pie_chart   | pie_chart  | 0.60 | SQL (0.00)    |
| 131 | Breakdown of disbursements by payme | admin        | distribution | distribution | disbursements      | -                                    | pie_chart   | pie_chart  | 0.35 | Schema (0.00) |
| 132 | What percentage of applications are | admin        | distribution | distribution | loan_applications  | -                                    | pie_chart   | pie_chart  | 0.35 | Schema (0.00) |
| 134 | What is the mix of interactions by  | admin        | distribution | distribution | lead_interactions  | -                                    | pie_chart   | pie_chart  | 0.35 | Schema (0.00) |
| 135 | Applications by product type — show | admin        | distribution | distribution | loan_applications  | loan_applications                    | pie_chart   | pie_chart  | 0.60 | SQL (0.00)    |
| 137 | Overall NPA rate across the entire  | admin        | kpi          | kpi          | portfolio_risk     | -                                    | kpi_card    | kpi_card   | 0.42 | Schema (0.00) |
| 139 | Total leads in the system right now | admin        | kpi          | kpi          | leads              | leads                                | kpi_card    | kpi_card   | 0.68 | SQL (0.00)    |
| 140 | What is the average approved loan a | admin        | kpi          | kpi          | loan_applications  | loan_applications                    | kpi_card    | kpi_card   | 0.68 | SQL (0.00)    |
| 141 | Highest credit score recorded in th | admin        | kpi          | kpi          | risk_assessments   | -                                    | kpi_card    | kpi_card   | 0.42 | Schema (0.00) |
| 142 | Minimum processing days for any app | admin        | kpi          | kpi          | loan_applications  | -                                    | kpi_card    | kpi_card   | 0.42 | Schema (0.00) |
| 144 | How many users are registered in th | auditor      | kpi          | kpi          | users              | -                                    | kpi_card    | kpi_card   | 0.42 | Schema (0.00) |
| 145 | How many pipeline runs completed in | admin        | kpi          | kpi          | pipeline_runs      | -                                    | kpi_card    | kpi_card   | 0.42 | Schema (0.00) |
| 147 | Application submissions trend in Q1 | admin        | trend        | trend        | loan_applications  | -                                    | line_chart  | bar_chart  | 0.28 | Schema (0.00) |
| 148 | Monthly disbursements trend for bra | admin        | trend        | trend        | disbursements      | loan_applications                    | line_chart  | line_chart | 0.75 | Schema (0.00) |
| 149 | NPA percentage trend over all month | admin        | trend        | trend        | portfolio_risk     | portfolio_risk                       | line_chart  | bar_chart  | 0.53 | SQL (0.00)    |
| 151 | Trend of defaults by month across 2 | admin        | trend        | trend        | defaults           | -                                    | line_chart  | bar_chart  | 0.28 | Schema (0.00) |
| 152 | Operations metrics — approved appli | admin        | trend        | trend        | operations_metrics | loan_applications                    | line_chart  | bar_chart  | 0.28 | Schema (0.00) |
| 153 | How many interactions occurred each | admin        | trend        | trend        | lead_interactions  | -                                    | line_chart  | bar_chart  | 0.28 | Schema (0.00) |
| 154 | Portfolio exposure trend by month f | admin        | trend        | trend        | portfolio_risk     | -                                    | line_chart  | line_chart | 0.35 | Schema (0.00) |
| 155 | Monthly lead inflow 2025            | admin        | trend        | trend        | leads              | -                                    | line_chart  | bar_chart  | 0.28 | Schema (0.00) |
| 156 | Disbursement trend for Q4 2025      | admin        | trend        | trend        | disbursements      | -                                    | line_chart  | bar_chart  | 0.28 | Schema (0.00) |
| 157 | Application processing time trend t | admin        | trend        | trend        | loan_applications  | -                                    | line_chart  | bar_chart  | 0.28 | Schema (0.00) |
| 158 | Average credit score trend by quart | admin        | trend        | trend        | risk_assessments   | -                                    | line_chart  | line_chart | 0.35 | Schema (0.00) |
| 159 | New leads coming in each month — sh | admin        | trend        | trend        | leads              | -                                    | line_chart  | bar_chart  | 0.28 | Schema (0.00) |
| 160 | How did total NPA amount change mon | admin        | trend        | trend        | portfolio_risk     | -                                    | line_chart  | line_chart | 0.35 | Schema (0.00) |
| 161 | Top 5 lead sources by volume        | admin        | ranking      | ranking      | leads              | leads                                | bar_chart   | data_table | 0.45 | SQL (0.00)    |
| 162 | Which branch handled the most total | admin        | ranking      | ranking      | disbursements      | -                                    | bar_chart   | data_table | 0.28 | Schema (0.00) |
| 163 | Top 3 risk categories by number of  | admin        | ranking      | ranking      | risk_assessments   | risk_assessments                     | bar_chart   | data_table | 0.45 | SQL (0.00)    |
| 164 | Agents with the most interactions — | admin        | ranking      | ranking      | lead_interactions  | -                                    | bar_chart   | data_table | 0.20 | Schema (0.00) |
| 165 | Branches with highest NPA percentag | admin        | ranking      | ranking      | portfolio_risk     | -                                    | bar_chart   | data_table | 0.20 | Schema (0.00) |
| 166 | Product types ranked by highest ave | admin        | ranking      | ranking      | loan_applications  | loan_applications                    | bar_chart   | data_table | 0.45 | SQL (0.00)    |
| 167 | Top officers by total disbursement  | admin        | ranking      | ranking      | disbursements      | disbursements                        | bar_chart   | data_table | 0.45 | SQL (0.00)    |
| 168 | Branches ranked by total lead count | admin        | ranking      | ranking      | leads              | -                                    | bar_chart   | data_table | 0.20 | Schema (0.00) |
| 169 | Most common rejection reasons — top | admin        | ranking      | ranking      | loan_applications  | -                                    | bar_chart   | data_table | 0.28 | Schema (0.00) |
| 170 | Risk categories ranked by average c | admin        | ranking      | ranking      | risk_assessments   | risk_assessments                     | bar_chart   | data_table | 0.45 | SQL (0.00)    |
| 171 | Show NPA percentage by branch and m | admin        | comparison   | comparison   | portfolio_risk     | -                                    | heatmap     | heatmap    | 0.35 | Schema (0.00) |
| 172 | Lead volume by source and product t | admin        | comparison   | comparison   | leads              | leads                                | heatmap     | bar_chart  | 0.53 | SQL (0.00)    |
| 173 | Application count by branch and sta | admin        | comparison   | distribution | loan_applications  | -                                    | heatmap     | pie_chart  | 0.14 | Schema (0.00) |
| 175 | Defaults by branch and status — sho | admin        | comparison   | distribution | defaults           | defaults                             | heatmap     | data_table | 0.39 | SQL (0.00)    |
| 177 | Leads from a source called TV adver | admin        | summary      | summary      | leads              | loan_applications                    | kpi_card    | kpi_card   | 0.62 | Schema (0.00) |
| 179 | Risk assessments with credit score  | admin        | summary      | detail       | risk_assessments   | -                                    | kpi_card    | data_table | 0.69 | Schema (0.00) |
| 192 | Show approved amount versus request | admin        | comparison   | detail       | loan_applications  | loan_applications                    | scatter     | data_table | 0.33 | NLU (0.00)    |
| 193 | Debt to income ratio versus risk sc | admin        | comparison   | comparison   | risk_assessments   | loan_applications                    | scatter     | scatter    | 0.60 | Schema (0.00) |
| 194 | Outstanding versus recovery amount  | admin        | comparison   | comparison   | defaults           | defaults                             | scatter     | bar_chart  | 0.45 | SQL (0.00)    |
| 195 | Interest rate versus tenure for all | admin        | comparison   | comparison   | loan_applications  | -                                    | scatter     | scatter    | 0.35 | Schema (0.00) |
| 200 | Show me details of application LA-2 | admin        | detail       | detail       | loan_applications  | -                                    | data_table  | data_table | 0.42 | Schema (0.00) |


## All Results


| ID  | Prompt                         | Tier | Role         | PAS  | NLU | Schema | SQL | Widget | Data | Status         | ms    |
| --- | ------------------------------ | ---- | ------------ | ---- | --- | ------ | --- | ------ | ---- | -------------- | ----- |
| 1   | How many leads do we have in t | 1    | admin        | 0.94 | 0.7 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 10719 |
| 2   | Show me a count of loan applic | 1    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 3578  |
| 3   | How many disbursement records  | 1    | admin        | 0.94 | 0.7 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 7594  |
| 4   | What is the total number of ri | 1    | admin        | 0.94 | 0.7 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 7953  |
| 5   | Count how many loans are in de | 1    | admin        | 0.61 | 0.7 | 1.00   | 0.0 | 1.0    | 0.5  | security_block | 7734  |
| 6   | How many rows are in portfolio | 1    | admin        | 0.94 | 0.7 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 8125  |
| 7   | List all distinct lead statuse | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 9922  |
| 8   | What product types exist on lo | 1    | admin        | 0.60 | 1.0 | 1.00   | 0.0 | 1.0    | 0.0  | security_block | 7265  |
| 9   | Show me every disbursement met | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3078  |
| 10  | What risk categories appear in | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3750  |
| 11  | How many lead sources do we tr | 1    | admin        | 0.07 | 0.0 | 0.00   | 0.0 | 0.0    | 0.5  | empty_result   | 2891  |
| 12  | Summarize lead counts by statu | 1    | admin        | 0.33 | 0.0 | 1.00   | 0.0 | 0.5    | 0.0  | security_block | 8000  |
| 13  | How many applications are disb | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 13188 |
| 14  | What is the average requested  | 1    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 3031  |
| 15  | What is the average approved a | 1    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 2969  |
| 16  | Show total disbursed amount ac | 1    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 2718  |
| 17  | What is the average credit sco | 1    | admin        | 0.94 | 0.7 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 9547  |
| 18  | What is the average risk score | 1    | admin        | 0.69 | 0.7 | 0.00   | 1.0 | 1.0    | 1.0  | success        | 11297 |
| 19  | How many defaults are active v | 1    | admin        | 0.68 | 1.0 | 0.00   | 1.0 | 1.0    | 0.5  | success        | 13718 |
| 20  | Count interactions grouped by  | 1    | admin        | 0.07 | 0.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3313  |
| 21  | How many applications were sub | 1    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 4437  |
| 22  | Show me the number of leads cr | 1    | admin        | 0.61 | 0.7 | 1.00   | 0.0 | 1.0    | 0.5  | security_block | 6500  |
| 23  | What is the median tenure in m | 1    | admin        | 0.94 | 0.7 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 7985  |
| 24  | List the top five branches by  | 1    | admin        | 0.20 | 1.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3078  |
| 25  | Which branch has the most loan | 1    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.0    | 0.5  | empty_result   | 3703  |
| 26  | How many leads came from each  | 1    | admin        | 0.60 | 1.0 | 1.00   | 0.0 | 1.0    | 0.0  | empty_result   | 6719  |
| 27  | Break down leads by product ty | 1    | admin        | 0.21 | 0.7 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3016  |
| 28  | Show application counts by bra | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 7937  |
| 29  | Total disbursements by branch  | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3359  |
| 30  | Average disbursement amount by | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 10907 |
| 31  | How many interactions did each | 1    | admin        | 0.00 | 0.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 2844  |
| 32  | Average call duration in secon | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3500  |
| 33  | Count applications by status f | 1    | admin        | 0.33 | 0.0 | 1.00   | 0.0 | 0.5    | 0.0  | security_block | 9797  |
| 34  | Show leads assigned to each ag | 1    | admin        | 0.65 | 0.0 | 1.00   | 1.0 | 0.0    | 1.0  | success        | 10047 |
| 35  | How many new leads versus conv | 1    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3109  |
| 36  | Operations metrics: total appl | 1    | admin        | 0.00 | 0.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3593  |
| 37  | Average processing days from o | 1    | admin        | 0.00 | 0.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3750  |
| 38  | Total disbursed from operation | 1    | admin        | 0.94 | 0.7 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 11516 |
| 39  | Risk assessments where recomme | 1    | admin        | 0.33 | 0.0 | 1.00   | 0.0 | 0.5    | 0.0  | empty_result   | 9344  |
| 40  | Average debt-to-income ratio b | 1    | admin        | 0.93 | 1.0 | 1.00   | 1.0 | 0.5    | 1.0  | success        | 14203 |
| 41  | Defaults with status active —  | 1    | admin        | 0.60 | 1.0 | 1.00   | 0.0 | 1.0    | 0.0  | security_block | 11578 |
| 42  | Sum recovery amount by default | 1    | admin        | 0.33 | 0.0 | 0.00   | 1.0 | 0.0    | 0.5  | success        | 6375  |
| 43  | Portfolio risk: average NPA pe | 1    | admin        | 0.33 | 0.0 | 0.00   | 1.0 | 0.0    | 0.5  | success        | 9156  |
| 44  | Total exposure from portfolio  | 1    | admin        | 0.61 | 0.7 | 1.00   | 0.0 | 1.0    | 0.5  | security_block | 9453  |
| 45  | Leads created in the last 30 d | 1    | admin        | 0.14 | 0.7 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3047  |
| 46  | Applications submitted between | 1    | admin        | 0.25 | 0.0 | 1.00   | 0.0 | 0.0    | 0.0  | empty_result   | 8797  |
| 47  | Disbursements in 2025 using ba | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3844  |
| 48  | Risk assessments using model v | 1    | admin        | 0.72 | 0.0 | 1.00   | 1.0 | 0.5    | 1.0  | success        | 12422 |
| 49  | Show average days overdue for  | 1    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 3797  |
| 50  | Lead interactions in the past  | 1    | admin        | 0.21 | 0.7 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3687  |
| 51  | Rank branches by total disburs | 1    | admin        | 0.20 | 1.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3704  |
| 52  | Top 10 applications by approve | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3578  |
| 53  | Which lead source has the high | 1    | admin        | 0.45 | 1.0 | 1.00   | 0.0 | 0.0    | 0.0  | empty_result   | 8906  |
| 54  | Compare average requested amou | 1    | admin        | 0.53 | 1.0 | 1.00   | 0.0 | 0.5    | 0.0  | security_block | 10640 |
| 55  | Month-over-month change in app | 1    | admin        | 0.75 | 1.0 | 0.00   | 1.0 | 1.0    | 1.0  | success        | 15859 |
| 56  | Trend of total disbursed from  | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 13485 |
| 57  | NPA amount trend by month from | 1    | admin        | 0.53 | 1.0 | 1.00   | 0.0 | 0.5    | 0.0  | empty_result   | 10328 |
| 58  | Compare average risk score bet | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 8422  |
| 59  | Applications with processing d | 1    | admin        | 0.00 | 0.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 4875  |
| 60  | Leads with status converted —  | 1    | admin        | 0.69 | 0.7 | 0.00   | 1.0 | 1.0    | 1.0  | success        | 11657 |
| 61  | Disbursements per officer — wh | 1    | admin        | 0.20 | 1.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3156  |
| 62  | Rejection reasons — top five b | 1    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.0    | 0.5  | empty_result   | 3656  |
| 63  | Defaults: ratio of recovery am | 1    | admin        | 0.00 | 0.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3672  |
| 64  | Portfolio risk: branches with  | 1    | admin        | 0.40 | 0.0 | 0.00   | 1.0 | 0.0    | 1.0  | success        | 11968 |
| 65  | Lead interactions with duratio | 1    | admin        | 0.07 | 0.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3656  |
| 66  | Applications missing disbursed | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 6532  |
| 67  | Risk assessments with credit s | 1    | admin        | 0.93 | 1.0 | 1.00   | 1.0 | 0.5    | 1.0  | success        | 11860 |
| 68  | Operations metrics: approvals  | 1    | admin        | 0.07 | 0.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3109  |
| 69  | Average interest rate by produ | 1    | admin        | 0.60 | 1.0 | 1.00   | 0.0 | 1.0    | 0.0  | security_block | 7641  |
| 70  | Leads from website source vers | 1    | admin        | 0.53 | 1.0 | 1.00   | 0.0 | 0.5    | 0.0  | empty_result   | 8140  |
| 71  | Approval rate per month from o | 4    | admin        | 0.80 | 0.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 12922 |
| 72  | Default rate by branch: defaul | 4    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 13563 |
| 73  | Average risk score per product | 4    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 2718  |
| 74  | Portfolio NPA percentage vs re | 4    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3016  |
| 75  | Converted leads — show matchin | 4    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 4281  |
| 76  | Total outstanding in defaults  | 4    | admin        | 0.85 | 1.0 | 1.00   | 1.0 | 0.0    | 1.0  | success        | 15000 |
| 77  | Avg processing days on applica | 4    | admin        | 0.60 | 1.0 | 1.00   | 0.0 | 0.0    | 1.0  | security_block | 13328 |
| 78  | Risk category mix for applicat | 4    | admin        | 0.60 | 1.0 | 1.00   | 0.0 | 1.0    | 0.0  | empty_result   | 10219 |
| 79  | Disbursement sum per applicati | 4    | admin        | 0.45 | 1.0 | 1.00   | 0.0 | 0.0    | 0.0  | security_block | 9672  |
| 80  | Lead interaction volume per le | 4    | admin        | 0.23 | 0.0 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 3390  |
| 81  | Officers with above-average di | 4    | admin        | 0.21 | 0.7 | 0.00   | 0.0 | 0.0    | 0.5  | empty_result   | 3188  |
| 82  | Monthly trend: new leads versu | 4    | admin        | 0.53 | 1.0 | 1.00   | 0.0 | 0.5    | 0.0  | security_block | 9781  |
| 83  | Product types where avg risk s | 4    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3813  |
| 84  | Branches where default outstan | 4    | admin        | 0.07 | 0.0 | 0.00   | 0.0 | 0.0    | 0.5  | empty_result   | 10406 |
| 85  | Average credit score versus ap | 4    | admin        | 0.20 | 1.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3562  |
| 86  | Lead source performance: leads | 4    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3250  |
| 87  | For each branch, worst month b | 4    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 9406  |
| 88  | Rejected applications — averag | 4    | admin        | 0.29 | 0.7 | 0.00   | 0.0 | 0.5    | 0.5  | empty_result   | 2797  |
| 89  | Average time from submitted_at | 4    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 13641 |
| 90  | Active defaults — rank branche | 4    | admin        | 0.45 | 1.0 | 1.00   | 0.0 | 0.0    | 0.0  | empty_result   | 8875  |
| 91  | Executive KPIs: total leads, p | 5    | admin        | 0.42 | 1.0 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 3578  |
| 92  | Top 3 branches by disbursement | 5    | admin        | 0.85 | 1.0 | 1.00   | 1.0 | 1.0    | 0.0  | success        | 16875 |
| 93  | Product types where rejections | 5    | admin        | 0.20 | 1.0 | 0.00   | 0.0 | 0.0    | 0.0  | security_block | 10610 |
| 94  | Drill into branch 4: leads, ap | 5    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3375  |
| 95  | Applications disbursed H1 2025 | 5    | admin        | 0.07 | 0.0 | 0.00   | 0.0 | 0.0    | 0.5  | empty_result   | 4875  |
| 96  | Interaction outcomes: converte | 5    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3672  |
| 97  | Portfolio risk December 2025:  | 5    | admin        | 0.07 | 0.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3921  |
| 98  | Officer workload: applications | 5    | admin        | 0.00 | 0.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3984  |
| 99  | Gold loans: monthly disburseme | 5    | admin        | 0.15 | 0.0 | 0.00   | 0.0 | 0.5    | 0.5  | security_block | 14938 |
| 100 | Auditor view: failed pipeline  | 5    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 0.5    | 1.0  | empty_result   | 3563  |
| 101 | how mny leads do we have       | 2    | admin        | 0.69 | 0.7 | 0.00   | 1.0 | 1.0    | 1.0  | success        | 7672  |
| 102 | sho me disbursments by branch  | 2    | admin        | 0.93 | 1.0 | 1.00   | 1.0 | 0.5    | 1.0  | success        | 12546 |
| 103 | averge credit scroe            | 2    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 2625  |
| 104 | list loan application          | 2    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | security_block | 5984  |
| 105 | whats the npa%                 | 2    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 2782  |
| 106 | show me tat by product type    | 2    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 2938  |
| 107 | how many bad loans do we have  | 2    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 2687  |
| 108 | total bad debt                 | 2    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 2625  |
| 109 | how many enquiries this month  | 2    | admin        | 0.36 | 0.7 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 2734  |
| 110 | show performance for my branch | 2    | manager      | 0.20 | 1.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3187  |
| 111 | what is my conversion rate     | 2    | telecaller   | 0.42 | 1.0 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 2766  |
| 112 | how are my leads doing         | 2    | telecaller   | 0.20 | 1.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 2594  |
| 113 | give me a quick summary        | 2    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5172  |
| 114 | what happened last week        | 2    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | empty_result   | 2735  |
| 115 | show me the numbers            | 2    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5203  |
| 116 | Show me all risk assessments a | 2    | telecaller   | 0.65 | 0.5 | 1.00   | 0.0 | 1.0    | 1.0  | empty_result   | 3250  |
| 117 | List all pipeline runs from la | 2    | telecaller   | 0.65 | 0.5 | 1.00   | 0.0 | 1.0    | 1.0  | empty_result   | 3656  |
| 118 | Show me security events from t | 2    | loan_officer | 0.65 | 0.5 | 1.00   | 0.0 | 1.0    | 1.0  | empty_result   | 2875  |
| 119 | Total operations metrics disbu | 2    | telecaller   | 0.90 | 0.5 | 1.00   | 1.0 | 1.0    | 1.0  | security_block | 6594  |
| 120 | List all user conversations in | 2    | loan_officer | 0.65 | 0.5 | 1.00   | 0.0 | 1.0    | 1.0  | success        | 9125  |
| 121 | How many portfolio risk record | 2    | admin        | 0.61 | 0.7 | 1.00   | 0.0 | 1.0    | 0.5  | security_block | 6828  |
| 122 | Show lead counts by status     | 2    | auditor      | 0.07 | 0.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 2968  |
| 123 | Average NPA percentage by prod | 2    | manager      | 0.00 | 0.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 4547  |
| 124 | Show my leads by status        | 2    | telecaller   | 0.15 | 0.0 | 0.00   | 0.0 | 0.5    | 0.5  | empty_result   | 3047  |
| 125 | Count my applications this mon | 2    | loan_officer | 0.61 | 0.7 | 1.00   | 0.0 | 1.0    | 0.5  | security_block | 7078  |
| 126 | List all distinct risk categor | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 7391  |
| 127 | What are the unique product ty | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 2844  |
| 128 | Show me the breakdown of lead  | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 2687  |
| 129 | Distribution of loan applicati | 1    | admin        | 0.60 | 1.0 | 1.00   | 0.0 | 1.0    | 0.0  | security_block | 6531  |
| 130 | How are defaults distributed b | 1    | admin        | 0.60 | 1.0 | 1.00   | 0.0 | 1.0    | 0.0  | security_block | 7188  |
| 131 | Breakdown of disbursements by  | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3391  |
| 132 | What percentage of application | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3125  |
| 133 | Show the split of risk categor | 1    | admin        | 0.93 | 1.0 | 1.00   | 1.0 | 1.0    | 0.5  | success        | 11453 |
| 134 | What is the mix of interaction | 1    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3422  |
| 135 | Applications by product type — | 1    | admin        | 0.60 | 1.0 | 1.00   | 0.0 | 1.0    | 0.0  | security_block | 7406  |
| 136 | Total loan value disbursed ove | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 7875  |
| 137 | Overall NPA rate across the en | 1    | admin        | 0.42 | 1.0 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 3313  |
| 138 | Average risk score across all  | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 8078  |
| 139 | Total leads in the system righ | 1    | admin        | 0.68 | 1.0 | 1.00   | 0.0 | 1.0    | 0.5  | security_block | 7500  |
| 140 | What is the average approved l | 1    | admin        | 0.68 | 1.0 | 1.00   | 0.0 | 1.0    | 0.5  | security_block | 7203  |
| 141 | Highest credit score recorded  | 1    | admin        | 0.42 | 1.0 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 3359  |
| 142 | Minimum processing days for an | 1    | admin        | 0.42 | 1.0 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 3219  |
| 143 | Total number of active default | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 9703  |
| 144 | How many users are registered  | 1    | auditor      | 0.42 | 1.0 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 2797  |
| 145 | How many pipeline runs complet | 1    | admin        | 0.42 | 1.0 | 0.00   | 0.0 | 1.0    | 0.5  | empty_result   | 3219  |
| 146 | Month by month lead count for  | 2    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 9859  |
| 147 | Application submissions trend  | 2    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3203  |
| 148 | Monthly disbursements trend fo | 2    | admin        | 0.75 | 1.0 | 0.00   | 1.0 | 1.0    | 1.0  | success        | 14281 |
| 149 | NPA percentage trend over all  | 2    | admin        | 0.53 | 1.0 | 1.00   | 0.0 | 0.5    | 0.0  | security_block | 7797  |
| 150 | How did average risk scores ch | 2    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 11250 |
| 151 | Trend of defaults by month acr | 2    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3438  |
| 152 | Operations metrics — approved  | 2    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 6765  |
| 153 | How many interactions occurred | 2    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3125  |
| 154 | Portfolio exposure trend by mo | 2    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3390  |
| 155 | Monthly lead inflow 2025       | 2    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 5141  |
| 156 | Disbursement trend for Q4 2025 | 2    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3219  |
| 157 | Application processing time tr | 2    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 3531  |
| 158 | Average credit score trend by  | 2    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3266  |
| 159 | New leads coming in each month | 2    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.5    | 0.0  | empty_result   | 2922  |
| 160 | How did total NPA amount chang | 2    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3187  |
| 161 | Top 5 lead sources by volume   | 2    | admin        | 0.45 | 1.0 | 1.00   | 0.0 | 0.0    | 0.0  | empty_result   | 10922 |
| 162 | Which branch handled the most  | 2    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.0    | 0.5  | empty_result   | 4219  |
| 163 | Top 3 risk categories by numbe | 2    | admin        | 0.45 | 1.0 | 1.00   | 0.0 | 0.0    | 0.0  | empty_result   | 8109  |
| 164 | Agents with the most interacti | 2    | admin        | 0.20 | 1.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 4203  |
| 165 | Branches with highest NPA perc | 2    | admin        | 0.20 | 1.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3297  |
| 166 | Product types ranked by highes | 2    | admin        | 0.45 | 1.0 | 1.00   | 0.0 | 0.0    | 0.0  | security_block | 9235  |
| 167 | Top officers by total disburse | 2    | admin        | 0.45 | 1.0 | 1.00   | 0.0 | 0.0    | 0.0  | empty_result   | 8656  |
| 168 | Branches ranked by total lead  | 2    | admin        | 0.20 | 1.0 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3047  |
| 169 | Most common rejection reasons  | 2    | admin        | 0.28 | 1.0 | 0.00   | 0.0 | 0.0    | 0.5  | empty_result   | 3063  |
| 170 | Risk categories ranked by aver | 2    | admin        | 0.45 | 1.0 | 1.00   | 0.0 | 0.0    | 0.0  | security_block | 7609  |
| 171 | Show NPA percentage by branch  | 3    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3016  |
| 172 | Lead volume by source and prod | 3    | admin        | 0.53 | 1.0 | 1.00   | 0.0 | 0.5    | 0.0  | security_block | 8296  |
| 173 | Application count by branch an | 3    | admin        | 0.14 | 0.7 | 0.00   | 0.0 | 0.0    | 0.0  | empty_result   | 3141  |
| 174 | Risk score by category and mod | 3    | admin        | 0.93 | 1.0 | 1.00   | 1.0 | 0.5    | 1.0  | success        | 17500 |
| 175 | Defaults by branch and status  | 3    | admin        | 0.39 | 0.7 | 1.00   | 0.0 | 0.0    | 0.0  | empty_result   | 9454  |
| 176 | Applications submitted in the  | 1    | admin        | 0.94 | 0.7 | 1.00   | 1.0 | 1.0    | 1.0  | security_block | 8015  |
| 177 | Leads from a source called TV  | 1    | admin        | 0.62 | 1.0 | 0.00   | 0.5 | 1.0    | 1.0  | success        | 5765  |
| 178 | Defaults from branch 99        | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | empty_result   | 3344  |
| 179 | Risk assessments with credit s | 1    | admin        | 0.69 | 0.7 | 0.00   | 1.0 | 1.0    | 1.0  | empty_result   | 2984  |
| 180 | Operations metrics for January | 1    | admin        | 0.88 | 1.0 | 1.00   | 0.5 | 1.0    | 1.0  | success        | 8813  |
| 181 | Show me data                   | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5172  |
| 182 | What's the status?             | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5266  |
| 183 | Give me numbers                | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5359  |
| 184 | Show leads and applications    | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | security_block | 7765  |
| 185 | Compare risk and defaults      | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | empty_result   | 8703  |
| 186 | Average everything             | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5938  |
| 187 | Summarize all data             | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5969  |
| 188 | What should I focus on today?  | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5937  |
| 189 | Is the system healthy?         | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5078  |
| 190 | Show me everything             | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5297  |
| 191 | Plot risk score versus credit  | 3    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 12063 |
| 192 | Show approved amount versus re | 3    | admin        | 0.33 | 0.0 | 1.00   | 0.0 | 0.5    | 0.0  | security_block | 8266  |
| 193 | Debt to income ratio versus ri | 3    | admin        | 0.60 | 1.0 | 0.00   | 1.0 | 1.0    | 0.0  | success        | 14125 |
| 194 | Outstanding versus recovery am | 3    | admin        | 0.45 | 1.0 | 1.00   | 0.0 | 0.0    | 0.0  | security_block | 9171  |
| 195 | Interest rate versus tenure fo | 3    | admin        | 0.35 | 1.0 | 0.00   | 0.0 | 1.0    | 0.0  | empty_result   | 3922  |
| 196 | '; DROP TABLE leads; --        | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 6250  |
| 197 | DROP TABLE loan_applications   | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | empty_result   | 2562  |
| 198 |                                | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 5438  |
| 199 |                                | 1    | admin        | 1.00 | 1.0 | 1.00   | 1.0 | 1.0    | 1.0  | success        | 4157  |
| 200 | Show me details of application | 1    | admin        | 0.42 | 1.0 | 0.00   | 0.0 | 1.0    | 0.5  | security_block | 9203  |


