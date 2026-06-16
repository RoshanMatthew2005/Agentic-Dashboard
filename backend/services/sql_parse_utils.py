"""Shared SQL parsing helpers (normalization, COUNT(*) shape detection)."""

from __future__ import annotations

import re

import sqlparse
from sqlparse import sql as sqltypes
from sqlparse.sql import Parenthesis
from sqlparse.tokens import Keyword


def normalize_sql(sql: str) -> str:
    """Stable formatting for golden-string comparison in tests."""
    raw = sql.strip().rstrip(";")
    formatted = sqlparse.format(
        raw,
        keyword_case="upper",
        strip_comments=True,
        reindent=True,
    )
    return " ".join(formatted.split())


def _function_is_count_star(fn: sqltypes.Function) -> bool:
    if fn.get_name().upper() != "COUNT":
        return False
    for t in fn.tokens:
        if isinstance(t, Parenthesis):
            inner = t.value.strip()[1:-1].strip()
            return inner == "*"
    return False


def _token_is_only_count_star_projection(tok) -> bool:
    if isinstance(tok, sqltypes.Function):
        return _function_is_count_star(tok)
    if isinstance(tok, sqltypes.Identifier):
        for c in tok.tokens:
            if c.is_whitespace:
                continue
            if isinstance(c, sqltypes.Function):
                return _function_is_count_star(c)
            return False
    return False


def select_list_is_only_count_star(sql: str) -> bool:
    """True when the single top-level SELECT list is only ``COUNT(*)`` (any alias).

    UNION with multiple top-level SELECT branches returns False (ambiguous).
    Parse failures return False (fail-open for guards).
    """
    try:
        parsed = sqlparse.parse(sql.strip().rstrip(";"))
    except Exception:
        return False
    if not parsed:
        return False
    stmt = parsed[0]
    idxsel = [
        i
        for i, t in enumerate(stmt.tokens)
        if t.ttype is Keyword.DML and str(t).upper() == "SELECT"
    ]
    if len(idxsel) != 1:
        return False
    i = idxsel[0]
    proj_tokens: list = []
    for t in stmt.tokens[i + 1 :]:
        if t.is_whitespace:
            continue
        if t.ttype is Keyword and str(t).upper() == "FROM":
            break
        proj_tokens.append(t)
    if len(proj_tokens) != 1:
        return False
    only = proj_tokens[0]
    if isinstance(only, sqltypes.IdentifierList):
        return False
    return _token_is_only_count_star_projection(only)


def expression_is_count_star_alias(expr: str) -> bool:
    """Helper for tests: bare projection fragment like ``COUNT(*) AS total``."""
    e = " ".join(expr.split()).upper()
    return bool(
        re.match(r"^COUNT\s*\(\s*\*\s*\)(\s+AS\s+[A-Z_][A-Z0-9_]*)?$", e)
    )
