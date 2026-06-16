"""Agent 06: SQL Validator — security gate with RBAC, sanitization, and row-level filters."""

import re

import structlog

from backend.config import settings
from backend.models.auth import User
from backend.models.sql import GeneratedQuery, ValidatedQuery
from backend.models.state import LoanState
from backend.services.rbac import check_access, get_row_filter
from backend.services.sql_sanitizer import (
    scan_sql,
    validate_param_count,
    validate_sql_structure,
)

logger = structlog.get_logger()


def _extract_tables_from_sql(sql: str) -> list[str]:
    """
    Extract table names from SQL FROM and JOIN clauses.

    Simple regex-based extraction. Handles:
    - FROM table_name
    - FROM table_name alias
    - JOIN table_name ON ...
    - LEFT/RIGHT/INNER JOIN table_name
    """
    tables: set[str] = set()
    # FROM table
    for match in re.finditer(r'\bFROM\s+(\w+)', sql, re.IGNORECASE):
        tables.add(match.group(1))
    # JOIN table (any join type)
    for match in re.finditer(r'\bJOIN\s+(\w+)', sql, re.IGNORECASE):
        tables.add(match.group(1))
    return sorted(tables)


def _inject_row_filter(
    sql: str,
    params: list,
    filter_clause: str,
    filter_params: dict,
) -> tuple[str, list, bool]:
    """
    Inject row-level filter into SQL WHERE clause.

    Converts :param_name style placeholders in filter_clause to $N style,
    appending values to the params list.

    Skips injection if the filter column is already constrained in the
    existing WHERE clause to prevent duplicate predicates (e.g. when the
    SQL Generator already embedded branch_id from the planner spec).

    Args:
        sql: Original SQL with existing $N params.
        params: Current parameter list.
        filter_clause: Filter template with :param_name style
            (e.g., "branch_id = :branch_id").
        filter_params: Dict of param name -> value
            (e.g., {"user_id": 1, "branch_id": 2}).

    Returns:
        (new_sql, new_params, injected): SQL with filter injected, updated params,
        and a bool indicating whether the filter was actually added (False when the
        column was already constrained in the WHERE clause).
    """
    if not filter_clause:
        return sql, params, False

    # Skip if every column used in the filter clause is already constrained
    # in the WHERE clause. This prevents double-injection when Agent 05 has
    # already embedded the same predicate (e.g. branch_id = $3).
    # Extract the actual column name from the LEFT side of each `col = :param`
    # expression (not the placeholder name, which may differ from the column).
    upper_sql = sql.upper()
    has_where = "WHERE" in upper_sql
    if has_where:
        used_cols = re.findall(r'(\w+)\s*=\s*:', filter_clause)
        all_already_present = bool(used_cols) and all(
            re.search(rf'\b{col.upper()}\s*=', upper_sql)
            for col in used_cols
        )
        logger.info(
            "row_filter_duplicate_check",
            used_cols=used_cols,
            already_present=all_already_present,
            sql_preview=sql[:120],
        )
        if all_already_present:
            return sql, params, False

    new_params = list(params)
    converted_clause = filter_clause

    # Replace each :param_name with $N, appending values to new_params
    for param_name, param_value in filter_params.items():
        placeholder = f":{param_name}"
        if placeholder in converted_clause:
            new_params.append(param_value)
            converted_clause = converted_clause.replace(
                placeholder, f"${len(new_params)}"
            )

    # Find insertion point — before GROUP BY / ORDER BY / LIMIT / HAVING
    # (upper_sql and has_where already computed above for the duplicate-check)

    # Locate the earliest trailing clause keyword
    insert_before: int | None = None
    for keyword in ["GROUP BY", "ORDER BY", "LIMIT", "HAVING"]:
        idx = upper_sql.find(keyword)
        if idx != -1 and (insert_before is None or idx < insert_before):
            insert_before = idx

    if has_where:
        # Append to existing WHERE with AND
        if insert_before is not None:
            new_sql = (
                sql[:insert_before].rstrip()
                + f" AND {converted_clause} "
                + sql[insert_before:]
            )
        else:
            new_sql = sql.rstrip() + f" AND {converted_clause}"
    else:
        # Inject new WHERE clause
        if insert_before is not None:
            new_sql = (
                sql[:insert_before].rstrip()
                + f" WHERE {converted_clause} "
                + sql[insert_before:]
            )
        else:
            new_sql = sql.rstrip() + f" WHERE {converted_clause}"

    return new_sql, new_params, True


def _inject_limit(sql: str, max_rows: int) -> str:
    """
    Inject LIMIT if not already present in SQL.

    Args:
        sql: The SQL string.
        max_rows: Maximum rows to return.

    Returns:
        SQL with LIMIT appended if it wasn't already present.
    """
    if re.search(r'\bLIMIT\b', sql, re.IGNORECASE):
        return sql
    return sql.rstrip() + f" LIMIT {max_rows}"


class ValidatorAgent:
    """Security gate: sanitize SQL, enforce RBAC, inject row-level filters and LIMIT."""

    async def run(self, state: LoanState) -> LoanState:
        """
        Validate all generated SQL queries against security rules.

        Args:
            state: Pipeline state with generated_sql populated.

        Returns:
            Updated state with validated_sql populated.
        """
        if not state.generated_sql:
            logger.warning("validator_no_queries")
            state.validated_sql = []
            return state

        # Build a User object from state metadata for RBAC checks
        user = User(
            id=state.user_id,
            username="",  # Not needed for RBAC checks
            full_name="",
            role=state.user_role,
            branch_id=state.branch_id,
        )

        validated: list[ValidatedQuery] = []

        for query in state.generated_sql:
            result = self._validate_query(query, user, state)
            if result is not None:
                validated.append(result)

        state.validated_sql = validated

        logger.info(
            "validation_complete",
            input_count=len(state.generated_sql),
            validated_count=len(validated),
            rejected_count=len(state.generated_sql) - len(validated),
        )

        return state

    def _validate_query(
        self, query: GeneratedQuery, user: User, state: LoanState
    ) -> ValidatedQuery | None:
        """
        Validate a single generated query through all security checks.

        Returns ValidatedQuery on success, None on rejection (logged to state.errors).
        """
        security_notes: list[str] = []
        sql = query.sql
        params = list(query.params)

        # --- Step 1: Banned pattern scan ---
        is_safe, violations = scan_sql(sql)
        if not is_safe:
            self._reject(
                state, query, f"Banned patterns: {', '.join(violations)}"
            )
            return None

        # --- Step 2: Structural validation (SELECT-only, single statement) ---
        is_valid, issues = validate_sql_structure(sql)
        if not is_valid:
            self._reject(
                state, query, f"Structure issues: {', '.join(issues)}"
            )
            return None

        # --- Step 3: Parameter count validation ---
        params_ok, param_msg = validate_param_count(sql, params)
        if not params_ok:
            self._reject(state, query, f"Param mismatch: {param_msg}")
            return None

        # --- Step 4: RBAC database/table access check ---
        tables = _extract_tables_from_sql(sql)
        allowed, reason = check_access(user, query.db, tables)
        if not allowed:
            self._reject(state, query, f"RBAC denied: {reason}")
            return None

        # --- Step 5: Row-level filter injection ---
        filter_clause, filter_params = get_row_filter(user, query.db, tables)
        if filter_clause:
            sql, params, injected = _inject_row_filter(
                sql, params, filter_clause, filter_params
            )
            if injected:
                security_notes.append(f"Row filter injected: {filter_clause}")
            else:
                security_notes.append(f"Row filter already present: {filter_clause}")

        # --- Step 6: LIMIT injection ---
        original_sql = sql
        sql = _inject_limit(sql, settings.max_query_rows)
        if sql != original_sql:
            security_notes.append(f"LIMIT {settings.max_query_rows} injected")

        # --- Step 7: Re-validate param count after filter injection ---
        params_ok, param_msg = validate_param_count(sql, params)
        if not params_ok:
            self._reject(
                state, query,
                f"Param mismatch after filter injection: {param_msg}",
            )
            return None

        logger.info(
            "query_validated",
            subquery_id=query.subquery_id,
            db=query.db,
            notes=security_notes,
            param_count=len(params),
        )

        return ValidatedQuery(
            subquery_id=query.subquery_id,
            db=query.db,
            sql=sql,
            params=params,
            expected_columns=query.expected_columns,
            security_notes=security_notes,
        )

    @staticmethod
    def _reject(
        state: LoanState, query: GeneratedQuery, reason: str
    ) -> None:
        """Log a rejected query to state.errors."""
        logger.warning(
            "query_rejected",
            subquery_id=query.subquery_id,
            db=query.db,
            reason=reason,
            sql_preview=query.sql[:200],
        )
        state.errors.append({
            "agent": "validator",
            "type": "security",
            "subquery_id": query.subquery_id,
            "db": query.db,
            "reason": reason,
        })


# Module-level convenience for flow integration
_agent = ValidatorAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the Validator agent."""
    return await _agent.run(state)
