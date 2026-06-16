"""SQL sanitizer: banned pattern detection, structure validation, and parameter count checking."""

import re

import structlog

logger = structlog.get_logger()


# --- Banned Patterns ---
# Compiled regex patterns that should never appear in user-facing queries.

_BANNED_PATTERN_DEFS: list[tuple[str, str]] = [
    (r'\bDROP\b', "DROP statement detected"),
    (r'\bDELETE\b', "DELETE statement detected"),
    (r'\bINSERT\b', "INSERT statement detected"),
    (r'\bUPDATE\b', "UPDATE statement detected"),
    (r'\bALTER\b', "ALTER statement detected"),
    (r'\bCREATE\b', "CREATE statement detected"),
    (r'\bTRUNCATE\b', "TRUNCATE statement detected"),
    (r'\bGRANT\b', "GRANT statement detected"),
    (r'\bREVOKE\b', "REVOKE statement detected"),
    (r'\bEXEC\b', "EXEC statement detected"),
    (r'\bEXECUTE\b', "EXECUTE statement detected"),
    (r'--', "SQL line comment detected"),
    (r'/\*', "SQL block comment detected"),
    (r'\bUNION\b', "UNION statement detected"),
    (r';\s*\w', "Multiple statements detected (statement stacking)"),
    (r'\bpg_', "System catalog access detected (pg_)"),
    (r'\binformation_schema\b', "information_schema access detected"),
    (r'\bxp_\b', "Extended stored procedure access detected (xp_)"),
]

BANNED_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(pattern, re.IGNORECASE), description)
    for pattern, description in _BANNED_PATTERN_DEFS
]


def scan_sql(sql: str) -> tuple[bool, list[str]]:
    """
    Scan SQL for banned patterns.

    Args:
        sql: The SQL string to scan.

    Returns:
        (is_safe, violations): is_safe is True if no banned patterns found.
            violations is a list of human-readable violation descriptions.
    """
    violations: list[str] = []
    for pattern, description in BANNED_PATTERNS:
        if pattern.search(sql):
            violations.append(description)

    if violations:
        logger.warning("sql_scan_violations", violations=violations, sql_preview=sql[:200])

    return len(violations) == 0, violations


def validate_sql_structure(sql: str) -> tuple[bool, list[str]]:
    """
    Validate SQL structural rules.

    Checks:
    1. SQL is not empty
    2. First keyword is SELECT or WITH (CTE)
    3. No multiple statements (no ; followed by keyword)

    Args:
        sql: The SQL string to validate.

    Returns:
        (is_valid, issues): is_valid is True if all checks pass.
            issues is a list of structural problems found.
    """
    issues: list[str] = []

    # Check empty
    stripped = sql.strip()
    if not stripped:
        issues.append("SQL is empty")
        return False, issues

    # Check first keyword is SELECT or WITH
    first_word = stripped.split()[0].upper()
    if first_word not in ("SELECT", "WITH"):
        issues.append(
            f"SQL must start with SELECT or WITH, got '{first_word}'"
        )

    # Check for multiple statements
    parts = stripped.rstrip(";").split(";")
    if len(parts) > 1:
        non_empty = [p.strip() for p in parts if p.strip()]
        if len(non_empty) > 1:
            issues.append(
                f"Multiple SQL statements detected ({len(non_empty)} statements)"
            )

    if issues:
        logger.warning("sql_structure_issues", issues=issues, sql_preview=stripped[:200])

    return len(issues) == 0, issues


def validate_param_count(sql: str, params: list) -> tuple[bool, str]:
    """
    Validate that $N placeholders in SQL match params list length.

    Args:
        sql: The SQL string with $1, $2, ... placeholders.
        params: The list of parameter values.

    Returns:
        (is_valid, message): is_valid is True if counts match.
            message describes any mismatch.
    """
    placeholders = re.findall(r'\$(\d+)', sql)
    if not placeholders and not params:
        return True, "No parameters"

    if not placeholders and params:
        return False, f"SQL has no $N placeholders but {len(params)} params provided"

    max_placeholder = max(int(p) for p in placeholders)
    unique_placeholders = len(set(placeholders))

    if max_placeholder != len(params):
        return False, (
            f"Parameter count mismatch: highest placeholder is ${max_placeholder} "
            f"but {len(params)} params provided"
        )

    return True, f"{unique_placeholders} unique placeholders, {len(params)} params"
