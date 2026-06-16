"""Agent 04: Schema + Planner — resolves entities to tables AND generates a QueryExecutionPlan in one LLM call."""

import json
import re

import structlog

from backend.agents.base import BaseAgent
from backend.models.query_plan import QueryExecutionPlan, SchemaInfo, SubquerySpec, TableSchema
from backend.models.state import LoanState
from backend.services.llm import LLMError
from backend.services.plan_validator import validate_columns_exist, validate_plan_completeness
from backend.services.schema_registry import (
    get_discovered_join_hints,
    get_discovered_schemas,
    get_discovered_sample_values,
    get_table_schema,
    normalize_db_key,
)
from backend.services.schema_shortlist import shortlist_tables

logger = structlog.get_logger()


def _resolved_sort_to_order_by(resolved_sort_by: str | None) -> str | None:
    """Turn NLU sort_by like 'approved_amount_desc' into SQL ORDER BY fragment."""
    if not resolved_sort_by:
        return None
    parts = resolved_sort_by.rsplit("_", 1)
    if len(parts) == 2 and parts[1].lower() in ("asc", "desc"):
        return f"{parts[0]} {parts[1].upper()}"
    return None


def _build_fallback_plan(state: LoanState) -> QueryExecutionPlan:
    """
    Minimal single-subquery fallback plan when the LLM fails.

    Derives target DB/table from schema_info if available, else defaults
    to operations.loan_applications. Carries forward temporal/filters/group_by.
    """
    db = "operations"
    tables = ["loan_applications"]
    intent = "summary"
    filters: list[dict[str, str]] = []
    group_by: list[str] = []
    temporal: dict | None = None
    resolved_sort_by: str | None = None
    resolved_limit: int | None = None

    if state.schema_info and state.schema_info.relevant_tables:
        first = state.schema_info.relevant_tables[0]
        db = first.db
        tables = [first.table]

    if state.enriched_context:
        intent = state.enriched_context.resolved_intent or intent
        if state.enriched_context.resolved_filters:
            filters = [
                {
                    "field": str(f.get("field", "")),
                    "operator": str(f.get("operator", "=")),
                    "value": str(f.get("value", "")),
                }
                for f in state.enriched_context.resolved_filters
            ]
        if state.enriched_context.resolved_group_by:
            group_by = list(state.enriched_context.resolved_group_by)
        if state.enriched_context.resolved_temporal:
            temporal = state.enriched_context.resolved_temporal.model_dump(mode="json")
        resolved_sort_by = state.enriched_context.resolved_sort_by
        resolved_limit = state.enriched_context.resolved_limit

    if intent in ("ranking", "detail"):
        order_by = _resolved_sort_to_order_by(resolved_sort_by)
        limit_val = resolved_limit if resolved_limit is not None else (25 if intent == "ranking" else 50)
        return QueryExecutionPlan(
            subqueries=[
                SubquerySpec(
                    id="sq1",
                    db=db,
                    tables=tables,
                    intent=f"fallback - {intent} query on {db}.{tables[0]}",
                    metrics=["*"],
                    filters=filters,
                    group_by=group_by,
                    order_by=order_by,
                    limit=limit_val,
                    temporal=temporal,
                )
            ],
            merge_strategy="none",
            total_estimated_cost="low",
        )

    return QueryExecutionPlan(
        subqueries=[
            SubquerySpec(
                id="sq1",
                db=db,
                tables=tables,
                intent=f"fallback - {intent} query on {db}.{tables[0]}",
                metrics=["COUNT(*) AS total"],
                filters=filters,
                group_by=group_by,
                temporal=temporal,
                limit=None,
            )
        ],
        merge_strategy="none",
        total_estimated_cost="low",
    )


def _build_fallback_schema(entities: list[dict]) -> SchemaInfo:
    """Programmatic schema fallback: match entity values to discovered table names."""
    discovered = get_discovered_schemas()

    table_lookup: dict[str, tuple[str, str]] = {}
    for db_name, tables in discovered.items():
        for table_name in tables:
            table_lookup[table_name] = (db_name, table_name)
            table_lookup[table_name.replace("_", " ")] = (db_name, table_name)

    needed_tables: set[tuple[str, str]] = set()
    term_mappings: list[dict] = []

    for entity in entities:
        value = entity.get("value", "").lower().replace(" ", "_")
        etype = entity.get("type", "")
        if value in table_lookup:
            db, table = table_lookup[value]
            needed_tables.add((db, table))
            term_mappings.append({"term": value, "db": db, "table": table, "column": "id", "agg": "COUNT"})
        elif value.replace("_", " ") in table_lookup:
            db, table = table_lookup[value.replace("_", " ")]
            needed_tables.add((db, table))
            term_mappings.append({"term": value, "db": db, "table": table, "column": "id", "agg": "COUNT"})
        else:
            for db_name, tables in discovered.items():
                for table_name, ts in tables.items():
                    for col in ts.columns:
                        if col["name"] == value:
                            needed_tables.add((db_name, table_name))
                            term_mappings.append({
                                "term": value, "db": db_name, "table": table_name,
                                "column": value, "group_by": etype == "dimension",
                            })
                            break

    if not needed_tables and discovered:
        first_db = next(iter(discovered))
        first_table = next(iter(discovered[first_db]))
        needed_tables.add((first_db, first_table))

    return SchemaInfo(
        relevant_tables=[],  # filled async in caller
        join_hints=[],
        term_mappings=term_mappings,
        _pending_tables=list(needed_tables),  # type: ignore[call-arg]
    )


def _enforce_intent_shape(plan: QueryExecutionPlan, intent: str, group_by: list[str]) -> None:
    """Ensure plan structure matches intent to prevent cascading failures."""
    if intent in ("comparison", "distribution", "trend") and group_by:
        for sq in plan.subqueries:
            if not sq.group_by:
                sq.group_by = list(group_by)

    if intent == "ranking":
        for sq in plan.subqueries:
            if not sq.order_by and sq.metrics:
                metric = sq.metrics[0] if sq.metrics and sq.metrics[0] != "*" else None
                if metric:
                    clean = metric.split(" AS ")[0].split("(")[-1].rstrip(")")
                    sq.order_by = f"{clean} DESC"
            if sq.limit is None:
                sq.limit = 10


class SchemaPlannerAgent(BaseAgent):
    """Resolve entities to tables AND generate a QueryExecutionPlan in a single LLM call."""

    def __init__(self):
        super().__init__("schema_planner_system.txt")

    async def run(self, state: LoanState) -> LoanState:
        """
        Combined schema resolution + query planning with shortlist + validation + retry.

        1. Collect entities
        2. Deterministic shortlist of candidate tables (RBAC-filtered)
        3. LLM call with focused schema context
        4. Post-LLM column + plan completeness validation
        5. Single retry if validation fails
        """
        entities: list[dict] = []
        if state.enriched_context and state.enriched_context.resolved_entities:
            entities = state.enriched_context.resolved_entities
        elif state.nlu and state.nlu.entities:
            entities = list(state.nlu.entities)

        if not entities:
            logger.warning("schema_planner_no_entities")
            state.schema_info = SchemaInfo(relevant_tables=[], join_hints=[], term_mappings=[])
            state.query_plan = _build_fallback_plan(state)
            return state

        intent = "summary"
        if state.enriched_context:
            intent = state.enriched_context.resolved_intent or intent
        elif state.nlu:
            intent = state.nlu.intent or intent

        shortlist = shortlist_tables(entities, intent, state.user_role or "admin")
        if not shortlist:
            state.errors.append({
                "agent": "schema_planner", "type": "shortlist_empty",
                "severity": "warn", "message": "no candidate tables for entities",
            })
            logger.warning("schema_planner_shortlist_empty", entities=entities)
            schema_info = await self._fallback_schema(entities)
            state.schema_info = schema_info
            state.query_plan = _build_fallback_plan(state)
            return state

        user_prompt = self._build_prompt(state, entities, shortlist)

        try:
            data = await self.call_llm_json(user_prompt=user_prompt, state=state)
            schema_info = await self._parse_schema(data.get("schema", {}))
            query_plan = self._parse_plan(data.get("plan", {}))
        except (LLMError, Exception) as e:
            logger.error("schema_planner_llm_failed", error=str(e))
            state.errors.append({
                "agent": "schema_planner", "type": "llm_failure",
                "severity": "warn", "message": f"LLM call failed: {e}",
            })
            schema_info = await self._fallback_schema(entities)
            state.schema_info = schema_info
            state.query_plan = _build_fallback_plan(state)
            return state

        col_issues = validate_columns_exist(query_plan, schema_info)
        plan_issues = validate_plan_completeness(query_plan, intent)

        if col_issues or plan_issues:
            retry_prompt = self._build_retry_prompt(user_prompt, data, col_issues, plan_issues)
            try:
                data2 = await self.call_llm_json(retry_prompt, state)
                schema_info = await self._parse_schema(data2.get("schema", {}))
                query_plan = self._parse_plan(data2.get("plan", {}))
                col_issues2 = validate_columns_exist(query_plan, schema_info)
                plan_issues2 = validate_plan_completeness(query_plan, intent)
                if col_issues2 or plan_issues2:
                    state.errors.append({
                        "agent": "schema_planner", "type": "schema_validation",
                        "severity": "warn",
                        "message": f"Validation issues persist after retry: {len(col_issues2)} column, {len(plan_issues2)} plan",
                    })
                else:
                    state.errors.append({
                        "agent": "schema_planner", "type": "schema_retry_success",
                        "severity": "info",
                        "message": "validation issues resolved on retry",
                    })
            except (LLMError, Exception) as e:
                logger.error("schema_planner_retry_failed", error=str(e))
                state.errors.append({
                    "agent": "schema_planner", "type": "retry_failure",
                    "severity": "warn", "message": f"Retry LLM call failed: {e}",
                })

        state.schema_info = schema_info
        state.query_plan = query_plan

        group_by = []
        if state.enriched_context and state.enriched_context.resolved_group_by:
            group_by = list(state.enriched_context.resolved_group_by)
        _enforce_intent_shape(query_plan, intent, group_by)

        logger.info(
            "schema_plan_generated",
            table_count=len(schema_info.relevant_tables),
            join_hint_count=len(schema_info.join_hints),
            term_count=len(schema_info.term_mappings),
            subquery_count=len(query_plan.subqueries),
            merge_strategy=query_plan.merge_strategy,
            cost=query_plan.total_estimated_cost,
            tables=[(t.db, t.table) for t in schema_info.relevant_tables],
            dbs=[sq.db for sq in query_plan.subqueries],
        )

        return state

    def _build_prompt(self, state: LoanState, entities: list[dict], shortlist: list) -> str:
        """Build user prompt with shortlisted candidate tables + full enriched context."""
        discovered = get_discovered_schemas()
        sample_vals = get_discovered_sample_values()
        join_hints = get_discovered_join_hints()

        candidate_lines = ["## Candidate Tables (chosen by deterministic scoring; use ONLY these)", ""]
        shortlist_tables_set: set[tuple[str, str]] = set()

        for i, st in enumerate(shortlist, 1):
            ts = discovered.get(st.db, {}).get(st.table)
            if not ts:
                continue
            shortlist_tables_set.add((st.db, st.table))
            cols_str = ", ".join(f"{c['name']} ({c['type']})" for c in ts.columns)
            candidate_lines.append(
                f"{i}. {st.db}.{st.table}  (score {st.score}, matched: {', '.join(st.matched_terms)})"
            )
            candidate_lines.append(f"   columns: {cols_str}")
            samples = sample_vals.get(st.db, {}).get(st.table, {})
            for col, vals in samples.items():
                candidate_lines.append(f"   - {col} values: {', '.join(str(v) for v in vals)}")

        relevant_hints = [
            h for h in join_hints
            if all((h["db"], t) in shortlist_tables_set for t in h["tables"])
        ]
        if relevant_hints:
            candidate_lines.append("")
            candidate_lines.append("## Join Relationships (within candidate tables)")
            for hint in relevant_hints:
                candidate_lines.append(
                    f"- {hint['db']}: {hint['tables'][0]} {hint['type']} "
                    f"{hint['tables'][1]} ON {hint['on']}"
                )

        intent = "summary"
        filters: list = []
        group_by: list = []
        temporal_dict = None
        resolved_sort_by = None
        resolved_limit = None
        original_prompt = state.prompt or ""

        if state.enriched_context:
            intent = state.enriched_context.resolved_intent or intent
            filters = state.enriched_context.resolved_filters or []
            group_by = state.enriched_context.resolved_group_by or []
            if state.enriched_context.resolved_temporal:
                temporal_dict = state.enriched_context.resolved_temporal.model_dump(mode="json")
            resolved_sort_by = state.enriched_context.resolved_sort_by
            resolved_limit = state.enriched_context.resolved_limit
        elif state.nlu:
            intent = state.nlu.intent or intent
            filters = state.nlu.filters or []
            group_by = state.nlu.group_by or []

        top_table = f"{shortlist[0].db}.{shortlist[0].table}" if shortlist else "?"

        # Role-aware hint for possessive prompts ("my X", "performance for me")
        role_hint = ""
        if state.user_role in ("telecaller", "loan_officer", "manager"):
            if re.search(r"\b(my|for\s+me|for\s+my)\b", original_prompt, re.IGNORECASE):
                role_table_map = {
                    "telecaller": "leads.leads (filtered by assigned_to=$user_id) — telecallers own leads, NOT defaults or operations_metrics",
                    "loan_officer": "operations.loan_applications (filtered by officer_id=$user_id) — loan officers own applications",
                    "manager": "operations.loan_applications (filtered by branch_id=$branch_id) — managers oversee branch applications",
                }
                role_hint = (
                    f"\n## Role Context\n"
                    f"User is a **{state.user_role}**. The prompt uses possessive language ('my', 'for me').\n"
                    f"Target table: {role_table_map[state.user_role]}\n"
                )

        sections = [
            '### Canonical `db` values: "audit", "leads", "operations", "risk"',
            "",
            "\n".join(candidate_lines),
            "",
            f"**Highest-scoring candidate: {top_table} (score {shortlist[0].score if shortlist else 0}). "
            "Prefer this table unless the query clearly requires a different one.**",
            role_hint,
            "",
            "## User Query",
            f'"{original_prompt}"',
            "",
            "## Parsed Entities",
            json.dumps(entities, indent=2),
            "",
            f"## Intent: {intent}",
            f"## Temporal: {json.dumps(temporal_dict)}",
            f"## Filters: {json.dumps(filters)}",
            f"## Group By: {json.dumps(group_by)}",
            f"## Sort By: {resolved_sort_by}",
            f"## Limit: {resolved_limit}",
            "",
            "Resolve the entities to the correct tables, then generate the execution plan.",
            "Return a single JSON object with 'schema' and 'plan' keys.",
        ]

        return "\n".join(sections)

    def _build_retry_prompt(self, original_prompt: str, previous_response: dict, col_issues: list, plan_issues: list) -> str:
        """Append validation failures to the original prompt for a single retry."""
        lines = [original_prompt, "", "## Previous Attempt Validation Failures", ""]

        if col_issues:
            lines.append("### Column Issues")
            for ci in col_issues:
                lines.append(f"- Subquery {ci.subquery_id}: column '{ci.column}' not found in {ci.db}.{ci.table}")
                lines.append(f"  Available columns: {', '.join(ci.available)}")

        if plan_issues:
            lines.append("")
            lines.append("### Plan Completeness Issues")
            for pi in plan_issues:
                lines.append(f"- Subquery {pi.subquery_id}: {pi.kind} — {pi.detail}")

        lines.append("")
        lines.append("Fix ALL listed issues and regenerate the complete JSON response.")

        return "\n".join(lines)

    async def _parse_schema(self, schema_data: dict) -> SchemaInfo:
        """Parse the 'schema' section of the LLM response into SchemaInfo."""
        relevant_tables: list[TableSchema] = []
        seen_tables: set[tuple[str, str]] = set()

        for table_ref in schema_data.get("relevant_tables", []):
            db = normalize_db_key(table_ref.get("db", ""))
            table = table_ref.get("table", "")
            if not db or not table or (db, table) in seen_tables:
                continue
            seen_tables.add((db, table))
            try:
                schema = await get_table_schema(db, table)
                relevant_tables.append(schema)
            except Exception as e:
                logger.error("schema_fetch_failed", db=db, table=table, error=str(e))

        # Validate join hints against known discovered hints
        llm_hints = schema_data.get("join_hints", [])
        validated_hints = []
        table_set = {(t.db, t.table) for t in relevant_tables}
        known_hints = get_discovered_join_hints()

        for hint in llm_hints:
            hint_db = normalize_db_key(hint.get("db", ""))
            hint_tables = hint.get("tables", [])
            if hint_db and all((hint_db, t) in table_set for t in hint_tables):
                known = self._find_known_hint(hint_db, hint_tables, known_hints)
                out = dict(hint)
                out["db"] = hint_db
                validated_hints.append(known if known else out)

        term_mappings: list[dict] = []
        for tm in schema_data.get("term_mappings", []):
            if not isinstance(tm, dict):
                continue
            m = dict(tm)
            m["db"] = normalize_db_key(tm.get("db", ""))
            if not m["db"]:
                continue
            term_mappings.append(m)

        return SchemaInfo(
            relevant_tables=relevant_tables,
            join_hints=validated_hints,
            term_mappings=term_mappings,
        )

    def _parse_plan(self, plan_data: dict) -> QueryExecutionPlan:
        """Parse the 'plan' section of the LLM response into QueryExecutionPlan."""
        subqueries_raw = plan_data.get("subqueries", [])
        for sq in subqueries_raw:
            if isinstance(sq, dict):
                if "db" in sq:
                    sq["db"] = normalize_db_key(sq["db"])
                for list_field in ("group_by", "tables", "metrics", "filters", "depends_on"):
                    if list_field in sq and not isinstance(sq[list_field], list):
                        sq[list_field] = [] if not sq[list_field] else [sq[list_field]]

        return QueryExecutionPlan.model_validate(plan_data)

    @staticmethod
    def _find_known_hint(db: str, tables: list[str], known_hints: list[dict]) -> dict | None:
        table_set = set(tables)
        for hint in known_hints:
            if hint["db"] == db and set(hint["tables"]) == table_set:
                return hint
        return None

    async def _fallback_schema(self, entities: list[dict]) -> SchemaInfo:
        """Programmatic schema fallback matching entity values to discovered table names."""
        discovered = get_discovered_schemas()

        table_lookup: dict[str, tuple[str, str]] = {}
        for db_name, tables in discovered.items():
            for table_name in tables:
                table_lookup[table_name] = (db_name, table_name)
                table_lookup[table_name.replace("_", " ")] = (db_name, table_name)

        needed_tables: set[tuple[str, str]] = set()
        term_mappings: list[dict] = []

        for entity in entities:
            value = entity.get("value", "").lower().replace(" ", "_")
            etype = entity.get("type", "")
            if value in table_lookup:
                db, table = table_lookup[value]
                needed_tables.add((db, table))
                term_mappings.append({"term": value, "db": db, "table": table, "column": "id", "agg": "COUNT"})
            elif value.replace("_", " ") in table_lookup:
                db, table = table_lookup[value.replace("_", " ")]
                needed_tables.add((db, table))
                term_mappings.append({"term": value, "db": db, "table": table, "column": "id", "agg": "COUNT"})
            else:
                for db_name, tables in discovered.items():
                    for table_name, ts in tables.items():
                        for col in ts.columns:
                            if col["name"] == value:
                                needed_tables.add((db_name, table_name))
                                term_mappings.append({
                                    "term": value, "db": db_name, "table": table_name,
                                    "column": value, "group_by": etype == "dimension",
                                })
                                break

        if not needed_tables and discovered:
            first_db = next(iter(discovered))
            first_table = next(iter(discovered[first_db]))
            needed_tables.add((first_db, first_table))

        relevant_tables: list[TableSchema] = []
        for db, table in needed_tables:
            try:
                schema = await get_table_schema(db, table)
                relevant_tables.append(schema)
            except Exception as e:
                logger.error("fallback_fetch_failed", db=db, table=table, error=str(e))

        known_hints = get_discovered_join_hints()
        table_set = {(t.db, t.table) for t in relevant_tables}
        applicable_hints = [
            h for h in known_hints
            if all((h["db"], t) in table_set for t in h["tables"])
        ]

        return SchemaInfo(
            relevant_tables=relevant_tables,
            join_hints=applicable_hints,
            term_mappings=term_mappings,
        )


# Module-level convenience for flow integration
_agent = SchemaPlannerAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the Schema+Planner agent."""
    return await _agent.run(state)
