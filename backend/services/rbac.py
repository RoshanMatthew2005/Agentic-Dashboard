"""RBAC service: role-based access control with row-level security filters."""

import structlog

from backend.models.auth import User

logger = structlog.get_logger()


# --- Role Permissions Matrix ---
# Defines per-role database access, table access, and row-level filters.
# allowed_tables = None means all tables in that DB are accessible.

# Tables that have a branch_id column (used for table-aware row filters)
_TABLES_WITH_BRANCH_ID = {
    "leads", "lead_interactions",
    "loan_applications", "disbursements", "operations_metrics",
    "defaults", "portfolio_risk",
}

ROLE_PERMISSIONS: dict[str, dict] = {
    "telecaller": {
        "allowed_dbs": ["leads"],
        "allowed_tables": {
            "leads": ["leads", "lead_interactions"],
        },
        "row_filter": {
            "leads": "assigned_to = :user_id",
        },
    },
    "loan_officer": {
        "allowed_dbs": ["leads", "operations", "risk"],
        "allowed_tables": {
            "leads": ["leads", "lead_interactions"],
            "operations": ["loan_applications", "disbursements", "operations_metrics"],
            "risk": ["risk_assessments"],
        },
        "row_filter": {
            "operations": "branch_id = :branch_id",
        },
    },
    "manager": {
        "allowed_dbs": ["leads", "operations", "risk", "audit"],
        "allowed_tables": {
            "leads": ["leads", "lead_interactions"],
            "operations": ["loan_applications", "disbursements", "operations_metrics"],
            "risk": ["risk_assessments", "defaults", "portfolio_risk"],
            "audit": ["conversations", "pipeline_runs"],
        },
        "row_filter": {
            "operations": "branch_id = :branch_id",
        },
    },
    "auditor": {
        "allowed_dbs": ["leads", "operations", "risk", "audit"],
        "allowed_tables": None,  # All tables
        "row_filter": {},         # No row filters
    },
    "admin": {
        "allowed_dbs": ["leads", "operations", "risk", "audit"],
        "allowed_tables": None,  # All tables
        "row_filter": {},         # No row filters
    },
}


def check_access(user: User, db: str, tables: list[str]) -> tuple[bool, str]:
    """
    Check whether a user has permission to access the specified database and tables.

    Args:
        user: The authenticated user.
        db: Target database name.
        tables: List of table names to access.

    Returns:
        (allowed, reason): allowed is True if access is granted.
            reason is empty string on success, descriptive message on denial.
    """
    perms = ROLE_PERMISSIONS.get(user.role)
    if not perms:
        logger.warning("rbac_unknown_role", role=user.role, user_id=user.id)
        return False, f"Unknown role: {user.role}"

    # Check database access
    if db not in perms["allowed_dbs"]:
        logger.warning("rbac_db_denied", role=user.role, user_id=user.id, db=db)
        return False, f"Role '{user.role}' cannot access database '{db}'"

    # Check table access (None means all tables allowed)
    if perms["allowed_tables"] is not None:
        allowed_tables = perms["allowed_tables"].get(db, [])
        for table in tables:
            if table not in allowed_tables:
                logger.warning(
                    "rbac_table_denied",
                    role=user.role, user_id=user.id, db=db, table=table,
                )
                return False, f"Role '{user.role}' cannot access table '{db}.{table}'"

    logger.debug("rbac_access_granted", role=user.role, user_id=user.id, db=db, tables=tables)
    return True, ""


def get_row_filter(
    user: User, db: str, tables: list[str] | None = None,
) -> tuple[str, dict]:
    """
    Get the row-level SQL filter clause and parameters for a user on a database.

    Table-aware: for branch_id filters, only applies if at least one queried
    table actually has a branch_id column. This prevents injecting
    ``WHERE branch_id = $N`` against tables like ``risk_assessments`` that
    lack the column.

    Args:
        user: The authenticated user.
        db: Target database name.
        tables: Optional list of table names being queried (used to decide
            whether branch_id filter is applicable).

    Returns:
        (filter_clause, params): filter_clause is the SQL condition string
            (empty string if no filter), params is a dict of parameter values.
    """
    perms = ROLE_PERMISSIONS.get(user.role, {})
    row_filters = perms.get("row_filter", {})
    filter_template = row_filters.get(db, "")

    if not filter_template:
        return "", {}

    # Guard: if the filter requires branch_id but user has none, skip filter
    # and log a warning rather than injecting col = NULL (always false).
    if ":branch_id" in filter_template and user.branch_id is None:
        logger.warning(
            "rbac_branch_id_missing",
            role=user.role, user_id=user.id, db=db,
        )
        return "", {}

    # Table-aware: only apply branch_id filter when at least one queried
    # table actually has a branch_id column.
    if ":branch_id" in filter_template and tables:
        applicable_tables = [t for t in tables if t in _TABLES_WITH_BRANCH_ID]
        if not applicable_tables:
            logger.info(
                "rbac_branch_filter_skipped_no_column",
                role=user.role, db=db, tables=tables,
            )
            return "", {}

    params = {
        "user_id": user.id,
        "branch_id": user.branch_id,
    }

    logger.debug(
        "rbac_row_filter",
        role=user.role, user_id=user.id, db=db,
        filter=filter_template,
    )
    return filter_template, params
