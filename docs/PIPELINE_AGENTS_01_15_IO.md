# Pipeline IO report: Agents 01-15

Single prompt run through the full stack. Each section lists **INPUT** (what the agent reads from `LoanState` before it runs) and **OUTPUT** (what it writes back). JSON blocks are `model_dump(mode='json')` where applicable.

## Scenario

- **Redis:** connected
- **Prompt:** How many loan applications are there for each product type?
- **Rationale:** Uses `operations.loan_applications.product_type` (seed has 5 product types).
- **Role:** admin
- **user_id / branch_id:** 5 / None
- **session_id:** pipeline-io-md-001

## Agent 01 - NLU (Natural Language Understanding)

_Parse the user prompt into structured intent, entities, temporal, filters_

### INPUT

- **prompt:** How many loan applications are there for each product type?
- **session_id:** pipeline-io-md-001
- **user_role:** admin
- **branch_id:** _(none)_
- **user_id:** 5
### OUTPUT

**state.nlu (full)**

```json
{
  "intent": "comparison",
  "sub_intent": "breakdown",
  "entities": [
    {
      "type": "metric",
      "value": "loan_applications_count"
    },
    {
      "type": "object",
      "value": "loan_applications"
    },
    {
      "type": "dimension",
      "value": "product_type"
    }
  ],
  "temporal": null,
  "filters": [],
  "group_by": [
    "product_type"
  ],
  "sort_by": null,
  "limit": null,
  "confidence": 0.9,
  "ambiguities": [],
  "preferred_widget": null
}
```

_Elapsed: 5.514s | cumulative tokens: 4698_

## Agent 02 - Context Enrichment

_Resolve pronouns, temporal inheritance, role-based filters_

### INPUT (from Agent 01 NLU)

**state.nlu (full)**

```json
{
  "intent": "comparison",
  "sub_intent": "breakdown",
  "entities": [
    {
      "type": "metric",
      "value": "loan_applications_count"
    },
    {
      "type": "object",
      "value": "loan_applications"
    },
    {
      "type": "dimension",
      "value": "product_type"
    }
  ],
  "temporal": null,
  "filters": [],
  "group_by": [
    "product_type"
  ],
  "sort_by": null,
  "limit": null,
  "confidence": 0.9,
  "ambiguities": [],
  "preferred_widget": null
}
```

### OUTPUT

**state.enriched_context (full)**

```json
{
  "resolved_intent": "comparison",
  "resolved_entities": [
    {
      "type": "metric",
      "value": "loan_applications_count"
    },
    {
      "type": "object",
      "value": "loan_applications"
    },
    {
      "type": "dimension",
      "value": "product_type"
    }
  ],
  "resolved_temporal": null,
  "resolved_filters": [],
  "resolved_group_by": [
    "product_type"
  ],
  "resolved_sort_by": null,
  "resolved_limit": null,
  "resolved_preferred_widget": null,
  "conversation_context": [
    {
      "turn": 12,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 11,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 10,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 9,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 8,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "distribution"
    }
  ],
  "applied_rules": [
    "no_resolution_needed"
  ]
}
```

_Elapsed: 0.067s | cumulative tokens: 4698_

## Agent 03 - Schema Registry

_Resolve entities to DB tables and column metadata_

### INPUT (from Agent 02 Context)

**state.enriched_context (full)**

```json
{
  "resolved_intent": "comparison",
  "resolved_entities": [
    {
      "type": "metric",
      "value": "loan_applications_count"
    },
    {
      "type": "object",
      "value": "loan_applications"
    },
    {
      "type": "dimension",
      "value": "product_type"
    }
  ],
  "resolved_temporal": null,
  "resolved_filters": [],
  "resolved_group_by": [
    "product_type"
  ],
  "resolved_sort_by": null,
  "resolved_limit": null,
  "resolved_preferred_widget": null,
  "conversation_context": [
    {
      "turn": 12,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 11,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 10,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 9,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 8,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "distribution"
    }
  ],
  "applied_rules": [
    "no_resolution_needed"
  ]
}
```

### OUTPUT

_state.schema_info is None_

_Elapsed: 0.000s | cumulative tokens: 4698_

## Agent 04 - Query Planner

_Build QueryExecutionPlan (subqueries, merge strategy)_

### INPUT (from Agent 03 Schema)

**enriched_context (subset)**

```json
{
  "resolved_intent": "comparison",
  "resolved_entities": [
    {
      "type": "metric",
      "value": "loan_applications_count"
    },
    {
      "type": "object",
      "value": "loan_applications"
    },
    {
      "type": "dimension",
      "value": "product_type"
    }
  ],
  "resolved_temporal": null,
  "resolved_filters": [],
  "resolved_group_by": [
    "product_type"
  ],
  "resolved_sort_by": null,
  "resolved_limit": null,
  "resolved_preferred_widget": null,
  "conversation_context": [
    {
      "turn": 12,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 11,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 10,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 9,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "comparison"
    },
    {
      "turn": 8,
      "prompt": "How many loan applications are there for each product type?",
      "intent": "distribution"
    }
  ],
  "applied_rules": [
    "no_resolution_needed"
  ]
}
```

_state.schema_info is None_

### OUTPUT

**state.query_plan (full)**

```json
{
  "subqueries": [
    {
      "id": "sq1",
      "db": "operations",
      "tables": [
        "loan_applications"
      ],
      "intent": "fallback - comparison query on operations.loan_applications",
      "metrics": [
        "COUNT(*) AS total"
      ],
      "filters": [],
      "group_by": [
        "product_type"
      ],
      "order_by": null,
      "limit": null,
      "temporal": null,
      "depends_on": [],
      "parallel_group": 0
    }
  ],
  "merge_strategy": "none",
  "merge_key": null,
  "total_estimated_cost": "low"
}
```

_Elapsed: 0.000s | cumulative tokens: 4698_

## Agent 05 - SQL Generator

_Generate parameterized SQL per subquery_

### INPUT (from Agent 04 Planner)

**state.query_plan (full)**

```json
{
  "subqueries": [
    {
      "id": "sq1",
      "db": "operations",
      "tables": [
        "loan_applications"
      ],
      "intent": "fallback - comparison query on operations.loan_applications",
      "metrics": [
        "COUNT(*) AS total"
      ],
      "filters": [],
      "group_by": [
        "product_type"
      ],
      "order_by": null,
      "limit": null,
      "temporal": null,
      "depends_on": [],
      "parallel_group": 0
    }
  ],
  "merge_strategy": "none",
  "merge_key": null,
  "total_estimated_cost": "low"
}
```

### OUTPUT

**state.generated_sql**

```json
[
  {
    "subquery_id": "sq1",
    "db": "operations",
    "sql": "SELECT product_type, COUNT(*) AS count FROM loan_applications GROUP BY product_type ORDER BY count DESC",
    "params": [],
    "expected_columns": [
      "product_type",
      "count"
    ]
  }
]
```

_Elapsed: 2.607s | cumulative tokens: 8735_

## Agent 06 - SQL Validator

_Security scan, RBAC, row filters, LIMIT_

### INPUT (from Agent 05 SQL Generator)

- **user_role:** admin
- **user_id:** 5
- **branch_id:** _(none)_
**state.generated_sql**

```json
[
  {
    "subquery_id": "sq1",
    "db": "operations",
    "sql": "SELECT product_type, COUNT(*) AS count FROM loan_applications GROUP BY product_type ORDER BY count DESC",
    "params": [],
    "expected_columns": [
      "product_type",
      "count"
    ]
  }
]
```

### OUTPUT

**state.validated_sql**

```json
[
  {
    "subquery_id": "sq1",
    "db": "operations",
    "sql": "SELECT product_type, COUNT(*) AS count FROM loan_applications GROUP BY product_type ORDER BY count DESC LIMIT 10000",
    "params": [],
    "expected_columns": [
      "product_type",
      "count"
    ],
    "security_notes": [
      "LIMIT 10000 injected"
    ]
  }
]
```

_Elapsed: 0.001s | cumulative tokens: 8735_

## Agent 07 - DB Executor

_Execute SQL, cache, parallel groups_

### INPUT (from Agent 06 Validator)

**state.validated_sql**

```json
[
  {
    "subquery_id": "sq1",
    "db": "operations",
    "sql": "SELECT product_type, COUNT(*) AS count FROM loan_applications GROUP BY product_type ORDER BY count DESC LIMIT 10000",
    "params": [],
    "expected_columns": [
      "product_type",
      "count"
    ],
    "security_notes": [
      "LIMIT 10000 injected"
    ]
  }
]
```

### OUTPUT

#### Subquery `sq1` (operations)

- **row_count:** 5
- **from_cache:** True
- **execution_time_ms:** 0
| product_type | count |
| --- | --- |
| business | 65 |
| home | 63 |
| auto | 60 |
| education | 56 |
| personal | 56 |


_Elapsed: 0.002s | cumulative tokens: 8735_

## Agent 08 - Data Quality

_Nulls, outliers, imputation, consistency, grade_

### INPUT (from Agent 07 Executor)

**state.raw_results (columns, row_count, from_cache; rows truncated to 20 each)**

```json
[
  {
    "subquery_id": "sq1",
    "db": "operations",
    "columns": [
      "product_type",
      "count"
    ],
    "row_count": 5,
    "execution_time_ms": 0,
    "from_cache": true,
    "rows": [
      {
        "product_type": "business",
        "count": 65
      },
      {
        "product_type": "home",
        "count": 63
      },
      {
        "product_type": "auto",
        "count": 60
      },
      {
        "product_type": "education",
        "count": 56
      },
      {
        "product_type": "personal",
        "count": 56
      }
    ]
  }
]
```

### OUTPUT

**state.quality_report**

```json
{
  "total_rows": 5,
  "total_columns": 2,
  "column_quality": [
    {
      "column": "count",
      "null_count": 0,
      "null_percentage": 0.0,
      "outlier_count": 0,
      "outliers": [],
      "imputed": false,
      "impute_strategy": null
    },
    {
      "column": "product_type",
      "null_count": 0,
      "null_percentage": 0.0,
      "outlier_count": 0,
      "outliers": [],
      "imputed": false,
      "impute_strategy": null
    }
  ],
  "consistency_issues": [],
  "overall_quality": "excellent",
  "rows_removed": 0
}
```

- **len(state.cleaned_data):** 5
Sample `cleaned_data` (first 8 rows):

| product_type | count |
| --- | --- |
| business | 65 |
| home | 63 |
| auto | 60 |
| education | 56 |
| personal | 56 |

_Elapsed: 0.001s | cumulative tokens: 8735_

## Agent 09 - Normalizer

_Merge strategy, types, labels, DataMetadata, sort_

### INPUT (from Agent 08 Quality)

**state.quality_report (full)**

```json
{
  "total_rows": 5,
  "total_columns": 2,
  "column_quality": [
    {
      "column": "count",
      "null_count": 0,
      "null_percentage": 0.0,
      "outlier_count": 0,
      "outliers": [],
      "imputed": false,
      "impute_strategy": null
    },
    {
      "column": "product_type",
      "null_count": 0,
      "null_percentage": 0.0,
      "outlier_count": 0,
      "outliers": [],
      "imputed": false,
      "impute_strategy": null
    }
  ],
  "consistency_issues": [],
  "overall_quality": "excellent",
  "rows_removed": 0
}
```

- **len(state.cleaned_data):** 5
- **merge_strategy:** none
- **merge_key:** _(none)_
- **resolved_group_by:** ['product_type']
### OUTPUT

**state.data_metadata**

```json
{
  "columns": [
    {
      "name": "count",
      "display_label": "Count",
      "type": "number",
      "format": null,
      "is_metric": true,
      "is_dimension": false
    },
    {
      "name": "product_type",
      "display_label": "Product Type",
      "type": "string",
      "format": null,
      "is_metric": false,
      "is_dimension": true
    }
  ],
  "row_count": 5,
  "primary_metric": "count",
  "primary_dimension": "product_type",
  "time_column": null,
  "sort_applied": "product_type ASC",
  "dimension_cardinalities": {
    "product_type": 5
  },
  "high_cardinality_warning": false
}
```

- **normalized_data rows:** 5
| product_type | count |
| --- | --- |
| auto | 60 |
| business | 65 |
| education | 56 |
| home | 63 |
| personal | 56 |

_Elapsed: 0.000s | cumulative tokens: 8735_

## Agent 10 - Insight Generator

_LLM insight cards from normalized data_

### INPUT (from Agent 09 Normalizer)

**state.data_metadata (full)**

```json
{
  "columns": [
    {
      "name": "count",
      "display_label": "Count",
      "type": "number",
      "format": null,
      "is_metric": true,
      "is_dimension": false
    },
    {
      "name": "product_type",
      "display_label": "Product Type",
      "type": "string",
      "format": null,
      "is_metric": false,
      "is_dimension": true
    }
  ],
  "row_count": 5,
  "primary_metric": "count",
  "primary_dimension": "product_type",
  "time_column": null,
  "sort_applied": "product_type ASC",
  "dimension_cardinalities": {
    "product_type": 5
  },
  "high_cardinality_warning": false
}
```

- **normalized_data row count:** 5
- **prompt:** How many loan applications are there for each product type?
### OUTPUT

**state.insights**

```json
[
  {
    "title": "Business Has Highest Applications (65)",
    "body": "Business product type has the most loan applications at 65. This is the top volume among all product types in the dataset.",
    "severity": "neutral",
    "metric": "count",
    "delta": null,
    "delta_direction": "flat"
  },
  {
    "title": "Auto and Personal Lowest (56)",
    "body": "Auto and personal both have the lowest loan application counts at 60 and 56 respectively? Actually lowest is 56 for education and personal. Education and personal are tied for the minimum at 56, indicating weaker demand versus other products.",
    "severity": "warning",
    "metric": "count",
    "delta": null,
    "delta_direction": "flat"
  },
  {
    "title": "Education and Personal Tied at 56",
    "body": "Education and personal each have 56 applications, tied for the minimum count. This concentration at the low end suggests targeting these segments for improved acquisition.",
    "severity": "warning",
    "metric": "count",
    "delta": null,
    "delta_direction": "flat"
  }
]
```

_Elapsed: 2.324s | cumulative tokens: 10133_

## Agent 11 - Widget Selector

_Choose widget type from intent + data shape_

### INPUT (from Agent 10 Insights)

- **normalized_data rows:** 5
- **insights count:** 3
**state.data_metadata (full)**

```json
{
  "columns": [
    {
      "name": "count",
      "display_label": "Count",
      "type": "number",
      "format": null,
      "is_metric": true,
      "is_dimension": false
    },
    {
      "name": "product_type",
      "display_label": "Product Type",
      "type": "string",
      "format": null,
      "is_metric": false,
      "is_dimension": true
    }
  ],
  "row_count": 5,
  "primary_metric": "count",
  "primary_dimension": "product_type",
  "time_column": null,
  "sort_applied": "product_type ASC",
  "dimension_cardinalities": {
    "product_type": 5
  },
  "high_cardinality_warning": false
}
```

- **overall_quality:** excellent
- **resolved_intent:** comparison
### OUTPUT

**state.widget_spec**

```json
{
  "type": "bar_chart",
  "title": "Count by Product Type",
  "subtitle": "5 records",
  "layout": "full",
  "show_legend": false,
  "show_grid": true,
  "animate": true
}
```

_Elapsed: 0.001s | cumulative tokens: 10133_

## Agent 12 - Data Mapper

_Map rows + metadata to WidgetPayload props_

### INPUT (from Agent 11 Widget Selector)

**state.widget_spec (full)**

```json
{
  "type": "bar_chart",
  "title": "Count by Product Type",
  "subtitle": "5 records",
  "layout": "full",
  "show_legend": false,
  "show_grid": true,
  "animate": true
}
```

- **normalized_data rows:** 5
### OUTPUT

**state.widget_payload**

```json
{
  "widget_type": "bar_chart",
  "props": {
    "data": [
      {
        "name": "Auto",
        "value": 60
      },
      {
        "name": "Business",
        "value": 65
      },
      {
        "name": "Education",
        "value": 56
      },
      {
        "name": "Home",
        "value": 63
      },
      {
        "name": "Personal",
        "value": 56
      }
    ],
    "dataKey": "value",
    "nameKey": "name",
    "layout": "vertical",
    "label": "Count",
    "xLabel": "Product Type",
    "yLabel": "Count"
  },
  "color_scheme": [
    "#3B82F6",
    "#10B981",
    "#F59E0B",
    "#EF4444",
    "#8B5CF6"
  ],
  "empty": false
}
```

_Elapsed: 0.000s | cumulative tokens: 10133_

## Agent 13 - Render Prep

_Validate props, empty states, fallbacks_

### INPUT (from Agent 12 Data Mapper)

**state.widget_payload (full)**

```json
{
  "widget_type": "bar_chart",
  "props": {
    "data": [
      {
        "name": "Auto",
        "value": 60
      },
      {
        "name": "Business",
        "value": 65
      },
      {
        "name": "Education",
        "value": 56
      },
      {
        "name": "Home",
        "value": 63
      },
      {
        "name": "Personal",
        "value": 56
      }
    ],
    "dataKey": "value",
    "nameKey": "name",
    "layout": "vertical",
    "label": "Count",
    "xLabel": "Product Type",
    "yLabel": "Count"
  },
  "color_scheme": [
    "#3B82F6",
    "#10B981",
    "#F59E0B",
    "#EF4444",
    "#8B5CF6"
  ],
  "empty": false
}
```

- **render_ready (before):** False
### OUTPUT

- **state.render_ready:** True
**state.widget_payload (after prep)**

```json
{
  "widget_type": "bar_chart",
  "props": {
    "data": [
      {
        "name": "Auto",
        "value": 60
      },
      {
        "name": "Business",
        "value": 65
      },
      {
        "name": "Education",
        "value": 56
      },
      {
        "name": "Home",
        "value": 63
      },
      {
        "name": "Personal",
        "value": 56
      }
    ],
    "dataKey": "value",
    "nameKey": "name",
    "layout": "vertical",
    "label": "Count",
    "xLabel": "Product Type",
    "yLabel": "Count"
  },
  "color_scheme": [
    "#3B82F6",
    "#10B981",
    "#F59E0B",
    "#EF4444",
    "#8B5CF6"
  ],
  "empty": false
}
```

_Elapsed: 0.000s | cumulative tokens: 10133_

## Agent 14 - Audit Logger

_Persist run, steps, conversation, security events to audit_db_

### INPUT (from Agent 13 Render Prep)

- **run_id:** 6771b195-8f50-4828-b79c-594e5697e77e
- **session_id:** pipeline-io-md-001
- **user_id / role / branch_id:** 5 / admin / None
- **render_ready:** True
- **total_tokens:** 10133
**state.errors**

```json
[
  {
    "agent": "nlu",
    "type": "entity_ungrounded",
    "severity": "warn",
    "message": "Unrecognised entity values: ['loan_applications_count']"
  },
  {
    "agent": "schema_planner",
    "type": "shortlist_empty",
    "severity": "warn",
    "message": "no candidate tables for entities"
  }
]
```

**state.agent_timings**

```json
[]
```

### OUTPUT

No fields on `LoanState` are mutated. Side effects: inserts into **audit_db** (`pipeline_runs`, `agent_steps`, `conversations`, `security_events`) when the DB is reachable.

**state (unchanged snapshot)**

```json
{
  "errors": [
    {
      "agent": "nlu",
      "type": "entity_ungrounded",
      "severity": "warn",
      "message": "Unrecognised entity values: ['loan_applications_count']"
    },
    {
      "agent": "schema_planner",
      "type": "shortlist_empty",
      "severity": "warn",
      "message": "no candidate tables for entities"
    }
  ],
  "agent_timings": []
}
```

_Elapsed: 0.128s | cumulative tokens: 10133_

## Agent 15 - Response Composer

_Natural language answer + follow-up_

### INPUT (from Agent 14 Audit + prior state)

- **prompt:** How many loan applications are there for each product type?
- **normalized_data rows:** 5
- **errors count:** 2
- **widget_type:** bar_chart
**state.insights**

```json
[
  {
    "title": "Business Has Highest Applications (65)",
    "body": "Business product type has the most loan applications at 65. This is the top volume among all product types in the dataset.",
    "severity": "neutral",
    "metric": "count",
    "delta": null,
    "delta_direction": "flat"
  },
  {
    "title": "Auto and Personal Lowest (56)",
    "body": "Auto and personal both have the lowest loan application counts at 60 and 56 respectively? Actually lowest is 56 for education and personal. Education and personal are tied for the minimum at 56, indicating weaker demand versus other products.",
    "severity": "warning",
    "metric": "count",
    "delta": null,
    "delta_direction": "flat"
  },
  {
    "title": "Education and Personal Tied at 56",
    "body": "Education and personal each have 56 applications, tied for the minimum count. This concentration at the low end suggests targeting these segments for improved acquisition.",
    "severity": "warning",
    "metric": "count",
    "delta": null,
    "delta_direction": "flat"
  }
]
```

### OUTPUT

- **state.response_text:** _(see block below)_
- **state.follow_up:** Would you like to see the percentage share of applications by product type?
**response_text**

```
Here’s a bar chart comparing the number of loan applications by product type. Business has the highest application volume with 65, while Education and Personal are tied for the lowest at 56 each. Auto and Personal sit toward the lower end as well—would you like to see the percentage share of applications by product type to compare mix across the full set?
```

_Elapsed: 1.376s | cumulative tokens: 10826_

## Run summary

- **Agent 01:** 5.514s
- **Agent 02:** 0.067s
- **Agent 03:** 0.000s
- **Agent 04:** 0.000s
- **Agent 05:** 2.607s
- **Agent 06:** 0.001s
- **Agent 07:** 0.002s
- **Agent 08:** 0.001s
- **Agent 09:** 0.000s
- **Agent 10:** 2.324s
- **Agent 11:** 0.001s
- **Agent 12:** 0.000s
- **Agent 13:** 0.000s
- **Agent 14:** 0.128s
- **Agent 15:** 1.376s
- **Final total_tokens:** 10826
- **validated_sql count:** 1
- **raw_results row_count sum:** 5
- **normalized_data rows:** 5
- **render_ready:** True
- **errors:** 2
