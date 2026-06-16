"""Query plan models for schema registry and query planner agents."""

from pydantic import BaseModel
from typing import Optional


class TableSchema(BaseModel):
    db: str                              # "leads", "operations", "risk"
    table: str
    columns: list[dict[str, str]]        # [{"name": "amount", "type": "decimal", "nullable": "false"}]
    row_estimate: int                    # Approximate row count


class SchemaInfo(BaseModel):
    relevant_tables: list[TableSchema]
    join_hints: list[dict]               # Applicable join hints
    term_mappings: list[dict]            # Which TERM_COLUMN_MAP entries matched


class SubquerySpec(BaseModel):
    id: str                              # "sq1", "sq2", etc.
    db: str                              # Target database name
    tables: list[str]                    # Tables involved
    intent: str                          # What this subquery computes
    metrics: list[str]                   # Columns/aggregations needed
    filters: list[dict[str, str]]        # WHERE conditions
    group_by: list[str]                  # GROUP BY columns
    order_by: Optional[str] = None
    limit: Optional[int] = None
    temporal: Optional[dict] = None      # Date range filters
    depends_on: list[str] = []           # IDs of subqueries this depends on
    parallel_group: int = 0              # Subqueries in same group run in parallel


class QueryExecutionPlan(BaseModel):
    subqueries: list[SubquerySpec]
    merge_strategy: str = "none"         # "none", "join", "union", "concat"
    merge_key: Optional[str] = None      # Column to join on if merge_strategy="join"
    total_estimated_cost: str = "low"    # "low", "medium", "high"
