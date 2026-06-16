"""SQL generation, validation, and execution result models."""

from pydantic import BaseModel
from typing import Any


class GeneratedQuery(BaseModel):
    subquery_id: str
    db: str
    sql: str                             # Parameterized SQL with $1, $2, etc.
    params: list[Any]                    # Parameter values in order
    expected_columns: list[str]          # Column names the query will return


class ValidatedQuery(BaseModel):
    subquery_id: str
    db: str
    sql: str                             # Possibly modified SQL (added filters, LIMIT)
    params: list[Any]
    expected_columns: list[str]
    security_notes: list[str] = []       # Any modifications made


class QueryResult(BaseModel):
    subquery_id: str
    db: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    execution_time_ms: int
    from_cache: bool = False
