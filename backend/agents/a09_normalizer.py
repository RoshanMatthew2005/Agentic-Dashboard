"""Agent 09: Normalizer — merge, type-infer, sort, and build metadata for cleaned data."""

import re
from datetime import date, datetime
from typing import Any, Optional

import structlog

from backend.models.data_quality import ColumnMeta, DataMetadata
from backend.models.state import LoanState
from backend.services.formatters import get_format_string, snake_to_title

logger = structlog.get_logger()

# Substring hints for currency-type columns
_CURRENCY_HINTS = {
    "amount", "disbursed", "outstanding", "recovery",
    "exposure", "provision",
}

# Substring hints that override currency — plain numeric counts/scores
# Must be checked BEFORE currency hints so "disbursement_count" → number, not currency
_COUNT_HINTS = {"count", "total_count", "num_", "number", "_score", "_days", "_seconds", "_months"}

# Substring hints for percentage-type columns
_PERCENTAGE_HINTS = {"rate", "pct", "percentage"}

# Known date/time column names
_DATE_COLUMNS = {
    "created_at", "updated_at", "converted_at", "submitted_at",
    "reviewed_at", "approved_at", "disbursed_at", "assessment_date",
    "default_date", "snapshot_date", "month", "quarter", "year", "week",
}


_snake_to_title = snake_to_title


def _is_numeric_value(value: Any) -> bool:
    """Check if a value is numeric (int or float, not bool)."""
    if isinstance(value, bool):
        return False
    return isinstance(value, (int, float))


def _is_date_string(value: Any) -> bool:
    """Check if a value is a date/datetime or ISO date string."""
    if isinstance(value, (date, datetime)):
        return True
    if not isinstance(value, str):
        return False
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
        return True
    except (ValueError, AttributeError):
        return False


def _infer_column_type(col_name: str, values: list[Any]) -> str:
    """
    Infer column type from name patterns and actual values.

    Priority:
    1. Name is a known date column → "date"  (exact match, checked first to
       prevent substring false positives like "disbursed_at" matching "disburs")
    2. Name contains percentage hints → "percentage"
    3. *_id columns are value-checked:
       numeric ids → "number", string ids (e.g. LA-2025-0001) → "string"
    4. Name contains count/score hints → "number"  (overrides currency so
       "disbursement_count" is a number, not currency)
    5. Name contains currency hints → "currency"
    6. >80% of values are numeric → "number"
    7. >80% of values are date-like → "date"
    8. Default → "string"

    Returns one of: "number", "currency", "percentage", "date", "string"
    """
    lower = col_name.lower()

    # 1. Known date columns (exact match — must come first so that
    #    "disbursed_at" is classified as date, not currency via "disburs" hint)
    if lower in _DATE_COLUMNS:
        return "date"

    # 2. Percentage patterns (check before currency — "approval_rate" is percentage)
    if any(hint in lower for hint in _PERCENTAGE_HINTS):
        return "percentage"

    non_null = [v for v in values if v is not None]
    numeric_count = sum(1 for v in non_null if _is_numeric_value(v))
    date_count = sum(1 for v in non_null if _is_date_string(v))

    # 3. ID-like columns need value check: application_id is often a string token,
    # while branch_id/officer_id are numeric.
    if lower == "id" or lower.endswith("_id"):
        if non_null and (numeric_count / len(non_null)) > 0.8:
            return "number"
        return "string"

    # 4. Count/score patterns override currency (e.g. "disbursement_count" is a number, not Rs)
    if any(hint in lower for hint in _COUNT_HINTS):
        return "number"

    # 5. Currency patterns
    if any(hint in lower for hint in _CURRENCY_HINTS):
        return "currency"

    # 6-8. Fall back to value-based inference
    if not non_null:
        return "string"

    if numeric_count > len(non_null) * 0.8:
        return "number"
    if date_count > len(non_null) * 0.8:
        return "date"
    return "string"


def _merge_join(
    cleaned_data: list[dict[str, Any]],
    merge_key: Optional[str],
) -> list[dict[str, Any]]:
    """
    Merge rows from different subqueries on a common key (left join semantics).

    Groups rows by _subquery_id, then joins sequentially on merge_key.
    If merge_key is None, falls back to concat.
    """
    if not merge_key:
        # No merge key — fall back to concat
        return [
            {k: v for k, v in row.items() if not k.startswith("_")}
            for row in cleaned_data
        ]

    # Group rows by subquery
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in cleaned_data:
        sq_id = row.get("_subquery_id", "unknown")
        groups.setdefault(sq_id, []).append(row)

    subquery_ids = sorted(groups.keys())
    if len(subquery_ids) < 2:
        # Single subquery — nothing to join
        return [
            {k: v for k, v in row.items() if not k.startswith("_")}
            for row in cleaned_data
        ]

    # Use first subquery as the left side, join subsequent subqueries
    left_rows = [
        {k: v for k, v in row.items() if not k.startswith("_")}
        for row in groups[subquery_ids[0]]
    ]

    for sq_id in subquery_ids[1:]:
        # Build lookup keyed by merge_key — collect ALL right rows per key
        right_lookup: dict[Any, list[dict[str, Any]]] = {}
        for row in groups[sq_id]:
            key_val = row.get(merge_key)
            if key_val is not None:
                clean_row = {
                    k: v for k, v in row.items() if not k.startswith("_")
                }
                right_lookup.setdefault(key_val, []).append(clean_row)

        # Left join — produce one output row per (left, right) pair
        merged = []
        for left in left_rows:
            key_val = left.get(merge_key)
            rights = right_lookup.get(key_val, []) if key_val is not None else []
            if not rights:
                merged.append(dict(left))
            else:
                for right in rights:
                    combined = dict(left)
                    for k, v in right.items():
                        if k == merge_key:
                            continue
                        if k in combined:
                            combined[f"{sq_id}_{k}"] = v
                        else:
                            combined[k] = v
                    merged.append(combined)
        left_rows = merged

    return left_rows


def _merge_rows(
    cleaned_data: list[dict[str, Any]],
    merge_strategy: str,
    merge_key: Optional[str],
) -> list[dict[str, Any]]:
    """Apply merge strategy to cleaned data rows, stripping internal tags."""
    if merge_strategy == "join":
        return _merge_join(cleaned_data, merge_key)

    # "none", "union", "concat" — strip internal tags and return
    return [
        {k: v for k, v in row.items() if not k.startswith("_")}
        for row in cleaned_data
    ]


class NormalizerAgent:
    """Merge, type-infer, sort, and generate metadata for cleaned data."""

    async def run(self, state: LoanState) -> LoanState:
        """
        Normalize cleaned data: merge, infer types, sort, build metadata.

        Args:
            state: Pipeline state with cleaned_data and query_plan populated.

        Returns:
            Updated state with normalized_data and data_metadata populated.
        """
        if not state.cleaned_data:
            logger.warning("normalizer_no_data")
            state.normalized_data = []
            state.data_metadata = DataMetadata(columns=[], row_count=0)
            return state

        # --- Step 1: Apply merge strategy ---
        merge_strategy = "none"
        merge_key = None
        if state.query_plan:
            merge_strategy = state.query_plan.merge_strategy
            merge_key = state.query_plan.merge_key

        merged = _merge_rows(state.cleaned_data, merge_strategy, merge_key)

        if not merged:
            logger.warning("normalizer_empty_after_merge")
            state.normalized_data = []
            state.data_metadata = DataMetadata(columns=[], row_count=0)
            return state

        # Discover columns from merged data
        all_columns: set[str] = set()
        for row in merged:
            all_columns.update(row.keys())
        columns = sorted(all_columns)

        # --- Step 2-4: Infer types, build column metadata ---
        intent = "summary"
        group_by: list[str] = []
        plan_group_by: list[str] = []
        sort_by: Optional[str] = None
        if state.enriched_context:
            intent = state.enriched_context.resolved_intent
            group_by = state.enriched_context.resolved_group_by
            sort_by = state.enriched_context.resolved_sort_by
        if state.query_plan:
            for sq in state.query_plan.subqueries:
                for col in sq.group_by:
                    if col not in plan_group_by:
                        plan_group_by.append(col)

        column_metas: list[ColumnMeta] = []
        time_column: Optional[str] = None
        primary_metric: Optional[str] = None
        primary_dimension: Optional[str] = None

        # Treat any column the planner grouped by as a dimension, even when the
        # context agent did not surface it in resolved_group_by. Otherwise numeric
        # id columns (e.g. branch_id) get classified as metrics and win
        # primary_metric over the real measure (e.g. max_days_overdue).
        effective_group_by = list(dict.fromkeys([*group_by, *plan_group_by]))

        for col in columns:
            values = [row.get(col) for row in merged]
            col_type = _infer_column_type(col, values)
            display_label = _snake_to_title(col)

            is_metric = col_type in ("number", "currency", "percentage")
            is_dimension = col_type == "string" or col in effective_group_by

            # Override: columns in group_by are always dimensions, not metrics
            if col in effective_group_by:
                is_dimension = True
                is_metric = False

            # Track primary columns
            if col_type == "date" and time_column is None:
                time_column = col
                is_dimension = True
                is_metric = False
            if is_metric and primary_metric is None:
                primary_metric = col
            if is_dimension and col_type != "date" and primary_dimension is None:
                primary_dimension = col

            fmt = get_format_string(col_type)

            column_metas.append(ColumnMeta(
                name=col,
                display_label=display_label,
                type=col_type,
                format=fmt,
                is_metric=is_metric,
                is_dimension=is_dimension,
            ))

        # Prefer explicit GROUP BY for primary dimension so charts match query intent.
        # Otherwise the first string column in alphabetical order wins (e.g. product_type
        # before rejection_reason), collapsing bar/pie categories and stacking all bars.
        for gb in group_by + plan_group_by:
            if gb in all_columns:
                primary_dimension = gb
                break

        # Fallback: if chosen dimension has only one distinct value, use the
        # most variant non-date dimension so bar/pie charts don't collapse.
        if primary_dimension:
            selected_unique = {
                str(row.get(primary_dimension, "") or "")
                for row in merged
            }
            if len(selected_unique) <= 1:
                best_col = primary_dimension
                best_unique_count = len(selected_unique)
                for cm in column_metas:
                    if not cm.is_dimension or cm.type == "date":
                        continue
                    unique_count = len({str(row.get(cm.name, "") or "") for row in merged})
                    if unique_count > best_unique_count:
                        best_col = cm.name
                        best_unique_count = unique_count
                primary_dimension = best_col
        else:
            for cm in column_metas:
                if cm.is_dimension and cm.type != "date":
                    primary_dimension = cm.name
                    break

        # --- Step 4b: Compute dimension cardinalities ---
        dimension_cardinalities: dict[str, int] = {}
        for cm in column_metas:
            if cm.is_dimension and cm.type != "date":
                unique_vals = len({str(row.get(cm.name, "") or "") for row in merged})
                dimension_cardinalities[cm.name] = unique_vals
        high_cardinality_warning = any(v > 30 for v in dimension_cardinalities.values())

        # --- Step 5: Sort based on intent ---
        sort_applied = "none"

        if intent == "trend" and time_column:
            merged.sort(key=lambda r: r.get(time_column, "") or "")
            sort_applied = f"{time_column} ASC"
        elif intent == "ranking" and primary_metric:
            merged.sort(
                key=lambda r: float(r.get(primary_metric, 0) or 0),
                reverse=True,
            )
            sort_applied = f"{primary_metric} DESC"
        elif intent == "comparison" and primary_dimension:
            merged.sort(
                key=lambda r: str(r.get(primary_dimension, "") or ""),
            )
            sort_applied = f"{primary_dimension} ASC"
        elif sort_by:
            # Parse sort_by like "amount_desc" → (amount, desc)
            parts = sort_by.rsplit("_", 1)
            if len(parts) == 2 and parts[1] in ("asc", "desc"):
                sort_col, sort_dir = parts
                if sort_col not in all_columns and primary_metric:
                    sort_col = primary_metric
                if sort_col in all_columns:
                    col_meta = next(
                        (c for c in column_metas if c.name == sort_col),
                        None,
                    )
                    use_numeric = col_meta and col_meta.type in (
                        "number",
                        "currency",
                        "percentage",
                    )
                    if use_numeric:
                        merged.sort(
                            key=lambda r, c=sort_col: float(r.get(c) or 0),
                            reverse=(sort_dir == "desc"),
                        )
                    else:
                        merged.sort(
                            key=lambda r, c=sort_col: r.get(c, "") or "",
                            reverse=(sort_dir == "desc"),
                        )
                    sort_applied = f"{sort_col} {sort_dir.upper()}"

        # --- Step 6: Build metadata ---
        state.normalized_data = merged
        state.data_metadata = DataMetadata(
            columns=column_metas,
            row_count=len(merged),
            primary_metric=primary_metric,
            primary_dimension=primary_dimension,
            time_column=time_column,
            sort_applied=sort_applied,
            dimension_cardinalities=dimension_cardinalities,
            high_cardinality_warning=high_cardinality_warning,
        )

        logger.info(
            "normalization_complete",
            row_count=len(merged),
            column_count=len(column_metas),
            merge_strategy=merge_strategy,
            intent=intent,
            sort_applied=sort_applied,
            time_column=time_column,
            primary_metric=primary_metric,
            primary_dimension=primary_dimension,
        )

        return state


# Module-level convenience for flow integration
_agent = NormalizerAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the Normalizer agent."""
    return await _agent.run(state)
