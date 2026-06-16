"""Data quality and normalization metadata models."""

from pydantic import BaseModel
from typing import Any, Optional


class ColumnQuality(BaseModel):
    column: str
    null_count: int
    null_percentage: float
    outlier_count: int
    outliers: list[Any] = []              # The actual outlier values
    imputed: bool = False                 # Whether nulls were imputed
    impute_strategy: Optional[str] = None # "mean", "median", "zero", "forward_fill"


class ConsistencyIssue(BaseModel):
    row_index: int
    description: str                      # e.g., "disbursed_amount > approved_amount"
    severity: str                         # "warning", "error"


class DataQualityReport(BaseModel):
    total_rows: int
    total_columns: int
    column_quality: list[ColumnQuality]
    consistency_issues: list[ConsistencyIssue]
    overall_quality: str                  # "excellent", "good", "fair", "poor", "empty"
    rows_removed: int = 0                 # Rows dropped due to critical issues


class ColumnMeta(BaseModel):
    name: str
    display_label: str                    # Human-readable label
    type: str                             # "number", "currency", "percentage", "date", "string"
    format: Optional[str] = None          # e.g., "#,##0.00", "MMM YYYY"
    is_metric: bool = False               # Is this a value column?
    is_dimension: bool = False            # Is this a grouping column?


class DataMetadata(BaseModel):
    columns: list[ColumnMeta]
    row_count: int
    primary_metric: Optional[str] = None     # Main value column
    primary_dimension: Optional[str] = None  # Main grouping column
    time_column: Optional[str] = None        # Date/time column if any
    sort_applied: str = "none"               # How data was sorted
    dimension_cardinalities: dict[str, int] = {}   # col_name -> distinct value count
    high_cardinality_warning: bool = False          # True if any dimension > 30
