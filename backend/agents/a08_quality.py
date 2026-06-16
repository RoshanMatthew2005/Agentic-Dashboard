"""Agent 08: Data Quality — assess, clean, and impute raw query results."""

import statistics
from datetime import date, datetime
from typing import Any

import structlog

from backend.models.data_quality import (
    ColumnQuality,
    ConsistencyIssue,
    DataQualityReport,
)
from backend.models.state import LoanState

logger = structlog.get_logger()

# Columns that represent monetary amounts
_AMOUNT_COLUMNS = {
    "amount", "requested_amount", "approved_amount", "total_disbursed",
    "outstanding", "recovery_amount", "total_exposure", "npa_amount",
    "provision_amount",
}

# Columns that represent dates/timestamps
_DATE_COLUMNS = {
    "created_at", "updated_at", "converted_at", "submitted_at",
    "reviewed_at", "approved_at", "disbursed_at", "assessment_date",
    "default_date", "snapshot_date", "month",
}


def _is_numeric(value: Any) -> bool:
    """Check if a value is numeric (int or float, not bool)."""
    if isinstance(value, bool):
        return False
    return isinstance(value, (int, float))


def _is_date_value(value: Any) -> bool:
    """Check if a value is a date/datetime or ISO date string."""
    if isinstance(value, (date, datetime)):
        return True
    if isinstance(value, str):
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
            return True
        except (ValueError, AttributeError):
            return False
    return False


def _infer_column_type(column: str, values: list[Any]) -> str:
    """Infer whether a column is numeric, date, or string based on name hints and values."""
    # Check column name hints first
    if column in _DATE_COLUMNS:
        return "date"

    non_null = [v for v in values if v is not None]
    if not non_null:
        return "string"

    # Check actual values
    numeric_count = sum(1 for v in non_null if _is_numeric(v))
    date_count = sum(1 for v in non_null if _is_date_value(v))

    if numeric_count > len(non_null) * 0.8:
        return "numeric"
    if date_count > len(non_null) * 0.8:
        return "date"
    return "string"


def _compute_iqr_outliers(values: list[float]) -> tuple[int, list[float]]:
    """
    Detect outliers using IQR method.

    Returns (outlier_count, outlier_values).
    Requires at least 4 values for meaningful IQR.
    """
    if len(values) < 4:
        return 0, []

    sorted_vals = sorted(values)
    n = len(sorted_vals)
    q1 = sorted_vals[n // 4]
    q3 = sorted_vals[3 * n // 4]
    iqr = q3 - q1

    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr

    outliers = [v for v in values if v < lower or v > upper]
    return len(outliers), outliers[:10]  # Cap at 10 to avoid huge lists


class DataQualityAgent:
    """Assess raw query results for nulls, outliers, and inconsistencies."""

    async def run(self, state: LoanState) -> LoanState:
        """
        Process raw query results through quality checks and cleaning.

        Args:
            state: Pipeline state with raw_results populated.

        Returns:
            Updated state with quality_report and cleaned_data populated.
        """
        if not state.raw_results:
            logger.warning("quality_no_results")
            state.quality_report = DataQualityReport(
                total_rows=0,
                total_columns=0,
                column_quality=[],
                consistency_issues=[],
                overall_quality="empty",
            )
            state.cleaned_data = []
            return state

        # --- Step 1: Merge all raw result rows (tag with _subquery_id) ---
        all_rows: list[dict[str, Any]] = []
        for result in state.raw_results:
            for row in result.rows:
                tagged = dict(row)
                tagged["_subquery_id"] = result.subquery_id
                all_rows.append(tagged)

        if not all_rows:
            logger.warning("quality_empty_rows")
            state.quality_report = DataQualityReport(
                total_rows=0,
                total_columns=0,
                column_quality=[],
                consistency_issues=[],
                overall_quality="empty",
            )
            state.cleaned_data = []
            return state

        # Discover all columns (excluding internal tag)
        all_columns: set[str] = set()
        for row in all_rows:
            all_columns.update(k for k in row if not k.startswith("_"))
        columns = sorted(all_columns)

        # --- Step 2: Per-column quality analysis ---
        column_quality: list[ColumnQuality] = []
        for col in columns:
            values = [row.get(col) for row in all_rows]
            null_count = sum(1 for v in values if v is None)
            null_pct = (null_count / len(values)) * 100 if values else 0.0

            col_type = _infer_column_type(col, values)

            outlier_count = 0
            outliers: list[Any] = []
            imputed = False
            impute_strategy = None

            if col_type == "numeric":
                numeric_vals = [
                    float(v) for v in values
                    if v is not None and _is_numeric(v)
                ]
                # Outlier detection (IQR)
                if len(numeric_vals) >= 4:
                    outlier_count, outliers = _compute_iqr_outliers(numeric_vals)
                # Null imputation: median if null% < 30%
                if null_count > 0 and null_pct < 30 and numeric_vals:
                    median_val = statistics.median(numeric_vals)
                    for row in all_rows:
                        if row.get(col) is None:
                            row[col] = median_val
                    imputed = True
                    impute_strategy = "median"

            elif col_type == "string":
                # Null imputation: mode if null% < 30%
                non_null_vals = [v for v in values if v is not None]
                if null_count > 0 and null_pct < 30 and non_null_vals:
                    try:
                        mode_val = statistics.mode(non_null_vals)
                    except statistics.StatisticsError:
                        mode_val = non_null_vals[0]
                    for row in all_rows:
                        if row.get(col) is None:
                            row[col] = mode_val
                    imputed = True
                    impute_strategy = "mode"

            # Date columns: skip imputation (as per spec)

            column_quality.append(ColumnQuality(
                column=col,
                null_count=null_count,
                null_percentage=round(null_pct, 2),
                outlier_count=outlier_count,
                outliers=outliers,
                imputed=imputed,
                impute_strategy=impute_strategy,
            ))

        # --- Step 3: Consistency checks ---
        consistency_issues: list[ConsistencyIssue] = []
        rows_to_remove: set[int] = set()

        for i, row in enumerate(all_rows):
            # Check: negative amounts → error, remove row
            for col in _AMOUNT_COLUMNS:
                val = row.get(col)
                if val is not None and _is_numeric(val) and float(val) < 0:
                    consistency_issues.append(ConsistencyIssue(
                        row_index=i,
                        description=f"Negative amount in {col}: {val}",
                        severity="error",
                    ))
                    rows_to_remove.add(i)

            # Check: disbursed amount > approved amount → warning
            approved = row.get("approved_amount")
            disbursed = row.get("amount")  # disbursements.amount
            if (approved is not None and disbursed is not None
                    and _is_numeric(approved) and _is_numeric(disbursed)
                    and float(disbursed) > float(approved)):
                consistency_issues.append(ConsistencyIssue(
                    row_index=i,
                    description=(
                        f"Disbursed amount ({disbursed}) > "
                        f"approved amount ({approved})"
                    ),
                    severity="warning",
                ))

            # Check: future dates in historical columns → warning
            today = date.today()
            for col in _DATE_COLUMNS:
                val = row.get(col)
                if val is None:
                    continue
                check_date = None
                if isinstance(val, datetime):
                    check_date = val.date()
                elif isinstance(val, date):
                    check_date = val
                elif isinstance(val, str):
                    try:
                        parsed = datetime.fromisoformat(
                            val.replace("Z", "+00:00")
                        )
                        check_date = parsed.date()
                    except (ValueError, AttributeError):
                        pass
                if check_date and check_date > today:
                    consistency_issues.append(ConsistencyIssue(
                        row_index=i,
                        description=f"Future date in {col}: {val}",
                        severity="warning",
                    ))

        # --- Step 4: Remove rows with critical issues ---
        cleaned_rows = [
            row for i, row in enumerate(all_rows)
            if i not in rows_to_remove
        ]
        rows_removed = len(rows_to_remove)

        # --- Step 5: Compute overall quality grade ---
        avg_null_pct = (
            sum(cq.null_percentage for cq in column_quality) / len(column_quality)
            if column_quality else 0.0
        )
        error_count = sum(
            1 for ci in consistency_issues if ci.severity == "error"
        )

        if len(cleaned_rows) == 0:
            overall = "empty"
        elif avg_null_pct < 5 and error_count == 0:
            overall = "excellent"
        elif avg_null_pct < 15 and error_count <= 2:
            overall = "good"
        elif avg_null_pct < 30 and error_count <= 5:
            overall = "fair"
        else:
            overall = "poor"

        state.quality_report = DataQualityReport(
            total_rows=len(all_rows),
            total_columns=len(columns),
            column_quality=column_quality,
            consistency_issues=consistency_issues,
            overall_quality=overall,
            rows_removed=rows_removed,
        )
        state.cleaned_data = cleaned_rows

        logger.info(
            "quality_complete",
            total_rows=len(all_rows),
            cleaned_rows=len(cleaned_rows),
            rows_removed=rows_removed,
            columns=len(columns),
            avg_null_pct=round(avg_null_pct, 2),
            issue_count=len(consistency_issues),
            overall_quality=overall,
        )

        return state


# Module-level convenience for flow integration
_agent = DataQualityAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the Data Quality agent."""
    return await _agent.run(state)
