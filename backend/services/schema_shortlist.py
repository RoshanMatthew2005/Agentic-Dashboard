"""Deterministic candidate-table shortlist for the Schema+Planner agent."""

from __future__ import annotations

from dataclasses import dataclass

import structlog

from backend.services.rbac import ROLE_PERMISSIONS
from backend.services.schema_registry import (
    get_discovered_schemas,
    get_discovered_sample_values,
)

logger = structlog.get_logger()


@dataclass(frozen=True)
class ScoredTable:
    db: str
    table: str
    score: float
    matched_terms: list[str]


def _levenshtein(a: str, b: str) -> int:
    """Levenshtein edit distance. Early exit when length difference > 2."""
    if abs(len(a) - len(b)) > 2:
        return 3
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        curr = [i] + [0] * lb
        for j in range(1, lb + 1):
            cost = 0 if a[i - 1] == b[j - 1] else 1
            curr[j] = min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[lb]


def _rbac_can_access(role: str, db: str, table: str) -> bool:
    """Check if a role can access db.table per ROLE_PERMISSIONS."""
    perms = ROLE_PERMISSIONS.get(role)
    if not perms:
        return False
    if db not in perms["allowed_dbs"]:
        return False
    allowed = perms["allowed_tables"]
    if allowed is None:
        return True
    return table in allowed.get(db, [])


def shortlist_tables(
    entities: list[dict],
    intent: str,
    user_role: str,
    *,
    top_k: int = 5,
) -> list[ScoredTable]:
    """Score discovered tables against entities and return top-K candidates.

    Scoring per entity per (db, table) — highest structural bonus + sample bonus:
      +3.0  exact table name match
      +2.0  exact column name match
      +1.5  substring match (entity in table or table in entity)
      +1.0  Levenshtein <= 2 (one per entity)
      +0.5  entity value in sample values (additive)

    RBAC-filtered. Dynamic K expansion for cross-DB coverage. Hard cap top_k+3.
    """
    if not entities:
        return []

    discovered = get_discovered_schemas()
    all_samples = get_discovered_sample_values()

    if not discovered:
        return []

    entity_values: list[str] = []
    for e in entities:
        v = e.get("value", "")
        if isinstance(v, str) and v.strip():
            normalized = v.lower().replace(" ", "_")
            entity_values.append(normalized)

    if not entity_values:
        return []

    scored: dict[tuple[str, str], tuple[float, list[str]]] = {}

    for db_name, tables in discovered.items():
        for table_name, ts in tables.items():
            if not _rbac_can_access(user_role, db_name, table_name):
                continue

            total_score = 0.0
            matched: list[str] = []
            col_names = frozenset(c["name"].lower() for c in ts.columns)
            table_samples = all_samples.get(db_name, {}).get(table_name, {})

            for ev in entity_values:
                best_structural = 0.0

                if ev == table_name:
                    best_structural = 3.0
                elif ev in table_name and len(ev) >= 4:
                    best_structural = 2.5
                elif table_name in ev and len(table_name) >= 4:
                    best_structural = 2.5
                elif ev in col_names:
                    best_structural = 2.0
                elif ev in table_name or table_name in ev:
                    best_structural = 1.5
                else:
                    if _levenshtein(ev, table_name) <= 2:
                        best_structural = 1.0
                    else:
                        for cn in col_names:
                            if _levenshtein(ev, cn) <= 2:
                                best_structural = 1.0
                                break

                sample_bonus = 0.0
                for _col, vals in table_samples.items():
                    if any(ev == str(sv).lower().replace(" ", "_") for sv in vals):
                        sample_bonus = 0.5
                        break

                entity_score = best_structural + sample_bonus
                if entity_score > 0:
                    total_score += entity_score
                    if ev not in matched:
                        matched.append(ev)

            if total_score > 0:
                scored[(db_name, table_name)] = (total_score, matched)

    if not scored:
        return []

    sorted_items = sorted(
        scored.items(),
        key=lambda x: (-x[1][0], x[0][0], x[0][1]),
    )

    result = list(sorted_items[:top_k])

    dbs_in_result = {db for (db, _), _ in result}
    dbs_with_scores = {db for (db, _) in scored}

    if len(dbs_with_scores) >= 2:
        result_set = {key for key, _ in result}
        for missing_db in sorted(dbs_with_scores - dbs_in_result):
            for (db, table), (score, terms) in sorted_items:
                if db == missing_db and (db, table) not in result_set:
                    result.append(((db, table), (score, terms)))
                    result_set.add((db, table))
                    break

    result = result[: top_k + 3]

    out = [
        ScoredTable(db=db, table=table, score=score, matched_terms=list(terms))
        for (db, table), (score, terms) in result
    ]

    logger.info(
        "schema_shortlist",
        k_actual=len(out),
        entities=entity_values,
        dbs_covered=sorted({s.db for s in out}),
        top_score=out[0].score if out else 0,
        min_score=out[-1].score if out else 0,
    )

    return out
