"""Agent 05: SQL Generator — convert each SubquerySpec into parameterized SQL."""

from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path
from typing import Any

import asyncpg
import structlog

from backend.agents.base import BaseAgent, _PROMPTS_DIR
from backend.models.query_plan import SubquerySpec
from backend.models.sql import GeneratedQuery
from backend.models.state import LoanState
from backend.services.llm import call_llm, LLMError
from backend.services.schema_registry import get_discovered_sample_values
from backend.services.sql_explain import explain_check_sql, _get_db_url, _coerce_params
from backend.services.sql_parse_utils import select_list_is_only_count_star

logger = structlog.get_logger()

# Default time column per table (matches schema_planner_system temporal mapping)
_DEFAULT_TIME_COL: dict[str, str] = {
    "leads": "created_at",
    "lead_interactions": "created_at",
    "loan_applications": "submitted_at",
    "disbursements": "disbursed_at",
    "risk_assessments": "assessment_date",
    "defaults": "default_date",
    "portfolio_risk": "snapshot_date",
    "operations_metrics": "month",
    "users": "created_at",
    "conversations": "created_at",
    "pipeline_runs": "started_at",
    "agent_steps": "started_at",
    "security_events": "created_at",
}


def _safe_ident(name: str) -> bool:
    return bool(name) and bool(re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", name))


def _spec_is_row_level(spec: SubquerySpec) -> bool:
    """True when the subquery should return individual rows (no GROUP BY aggregate).

    Grouped ranking (has group_by) is NOT row-level — it returns one row per group.
    """
    if spec.group_by:
        return False
    text = (spec.intent or "").lower()
    if any(k in text for k in ("ranking", "detail", "list", "top")):
        return True
    return bool(spec.metrics and spec.metrics == ["*"])


def _effective_intent(spec: SubquerySpec, state: LoanState | None) -> str:
    if state and state.enriched_context and state.enriched_context.resolved_intent:
        return state.enriched_context.resolved_intent.lower().strip()
    if state and state.nlu and state.nlu.intent:
        return state.nlu.intent.lower().strip()
    return "summary"


def _known_columns_lower(spec: SubquerySpec, state: LoanState | None) -> frozenset[str]:
    if not state or not state.schema_info:
        return frozenset()
    s: set[str] = set()
    for ts in state.schema_info.relevant_tables:
        if ts.db == spec.db and ts.table in spec.tables:
            for c in ts.columns:
                s.add(c["name"].lower())
    return frozenset(s)


def _time_column_for_table(table: str, spec: SubquerySpec) -> str:
    if spec.temporal and isinstance(spec.temporal, dict):
        col = spec.temporal.get("column")
        if col and _safe_ident(str(col)):
            return str(col)
    return _DEFAULT_TIME_COL.get(table, "created_at")


def _validate_row_level_expected_columns(
    query: GeneratedQuery,
    spec: SubquerySpec,
    state: LoanState,
) -> tuple[bool, str | None]:
    """Ensure row-level queries only expose real table columns (reduces hallucinated labels)."""
    if not _spec_is_row_level(spec):
        return True, None
    if not state.schema_info:
        return True, None
    exp = query.expected_columns
    if not exp or exp == ["*"]:
        return True, None
    known = _known_columns_lower(spec, state)
    if not known:
        return True, None
    bad = [c for c in exp if c != "*" and c.lower() not in known]
    if bad:
        sample = ", ".join(sorted(known)[:50])
        return False, (
            f"expected_columns reference unknown columns {bad} for tables {spec.tables}. "
            f"Valid columns include: {sample}"
        )
    return True, None


def _requested_metric_column(spec: SubquerySpec, state: LoanState | None) -> str | None:
    """First SubquerySpec metric that names a real table column (not * / count)."""
    if not spec.metrics or not spec.metrics[0]:
        return None
    raw = str(spec.metrics[0]).strip()
    m = raw.lower()
    if m in ("*", "count", "count(*)"):
        return None
    known = _known_columns_lower(spec, state)
    if not known or m not in known:
        return None
    return raw


def _validate_metric_not_count_only(
    spec: SubquerySpec, state: LoanState, query: GeneratedQuery
) -> tuple[bool, str | None]:
    if _spec_is_row_level(spec):
        return True, None
    col = _requested_metric_column(spec, state)
    if not col:
        return True, None
    if not select_list_is_only_count_star(query.sql):
        return True, None
    return (
        False,
        f"The SubquerySpec names metric column '{col}' but the SQL only uses COUNT(*). "
        "Use the correct aggregate (AVG/SUM/MIN/MAX as appropriate) on that column, "
        "or a grouped query that returns that metric — not a bare row count.",
    )


def _build_fallback_query(spec: SubquerySpec, state: LoanState | None = None) -> GeneratedQuery:
    """
    Intent-aware fallback when LLM generation or self-correction fails.

    Row-level: SELECT * + ORDER BY / LIMIT.
    Trend: DATE_TRUNC month + COUNT with optional temporal from spec.
    Comparison/distribution: GROUP BY first safe group_by column when present.
    Summary/kpi/default: COUNT(*) AS total.
    """
    table = spec.tables[0] if spec.tables else "loan_applications"
    db = spec.db or "operations"
    intent = _effective_intent(spec, state)

    if _spec_is_row_level(spec):
        limit = int(spec.limit) if spec.limit is not None else 50
        limit = max(1, min(limit, 10_000))
        if spec.order_by:
            order_clause = f" ORDER BY {spec.order_by}"
        else:
            order_clause = " ORDER BY id DESC"
        sql = f"SELECT * FROM {table}{order_clause} LIMIT {limit}"
        return GeneratedQuery(
            subquery_id=spec.id,
            db=db,
            sql=sql,
            params=[],
            expected_columns=["*"],
        )

    if intent == "trend":
        tcol = _time_column_for_table(table, spec)
        if not _safe_ident(tcol):
            tcol = "created_at"
        params: list[Any] = []
        if spec.temporal and spec.temporal.get("start") and spec.temporal.get("end"):
            sql = (
                f"SELECT DATE_TRUNC('month', {tcol}) AS month, COUNT(*) AS count "
                f"FROM {table} WHERE {tcol} >= $1 AND {tcol} < $2 "
                f"GROUP BY month ORDER BY month ASC"
            )
            params = [spec.temporal["start"], spec.temporal["end"]]
        else:
            sql = (
                f"SELECT DATE_TRUNC('month', {tcol}) AS month, COUNT(*) AS count "
                f"FROM {table} GROUP BY month ORDER BY month ASC"
            )
        return GeneratedQuery(
            subquery_id=spec.id,
            db=db,
            sql=sql,
            params=params,
            expected_columns=["month", "count"],
        )

    if intent in ("comparison", "distribution"):
        known = _known_columns_lower(spec, state)
        for gb in spec.group_by or []:
            if not gb or not _safe_ident(gb):
                continue
            if known and gb.lower() not in known:
                continue
            sql = (
                f"SELECT {gb}, COUNT(*) AS count FROM {table} "
                f"GROUP BY {gb} ORDER BY count DESC"
            )
            return GeneratedQuery(
                subquery_id=spec.id,
                db=db,
                sql=sql,
                params=[],
                expected_columns=[gb, "count"],
            )

    return GeneratedQuery(
        subquery_id=spec.id,
        db=db,
        sql=f"SELECT COUNT(*) AS total FROM {table}",
        params=[],
        expected_columns=["total"],
    )


class SQLGeneratorAgent(BaseAgent):
    """Convert each SubquerySpec into parameterized SQL via LLM."""

    def __init__(self):
        super().__init__("sql_gen_system.txt")
        critic_path = _PROMPTS_DIR / "sql_critic_system.txt"
        self._critic_prompt = critic_path.read_text(encoding="utf-8")

    async def run(self, state: LoanState) -> LoanState:
        if not state.query_plan or not state.query_plan.subqueries:
            logger.warning("sql_gen_no_plan")
            state.generated_sql = []
            return state

        tasks = [
            self._generate_for_spec(spec, state)
            for spec in state.query_plan.subqueries
        ]
        generated = list(await asyncio.gather(*tasks))

        state.generated_sql = generated

        logger.info(
            "sql_generated",
            query_count=len(generated),
            subquery_ids=[q.subquery_id for q in generated],
            total_params=sum(len(q.params) for q in generated),
        )

        return state

    def _enriched_context_block(self, state: LoanState) -> str:
        if not state.enriched_context:
            return "(none)"
        ctx = state.enriched_context
        payload = {
            "resolved_intent": ctx.resolved_intent,
            "resolved_entities": ctx.resolved_entities,
            "resolved_temporal": ctx.resolved_temporal.model_dump(mode="json")
            if ctx.resolved_temporal
            else None,
            "resolved_filters": ctx.resolved_filters,
            "resolved_group_by": ctx.resolved_group_by,
            "resolved_sort_by": ctx.resolved_sort_by,
            "resolved_limit": ctx.resolved_limit,
        }
        return json.dumps(payload, indent=2, default=str)

    def _build_user_prompt(self, spec: SubquerySpec, state: LoanState) -> str:
        schema_context = self._build_schema_context(spec, state)
        parts = [
            "## Original User Question",
            state.prompt or "(empty)",
            "",
            "## Enriched Context (resolved NLU + context agent)",
            self._enriched_context_block(state),
            "",
            "## SubquerySpec",
            json.dumps(spec.model_dump(mode="json"), indent=2, default=str),
            "",
            "## Available Schema for This Subquery",
            schema_context,
            "",
            self._build_template_anchor_section(spec, state),
            "Generate the GeneratedQuery JSON with parameterized SQL.",
        ]
        return "\n".join(parts)

    def _build_template_anchor_section(self, spec: SubquerySpec, state: LoanState) -> str:
        """Deterministic SQL skeleton from sql_templates (few-shot anchor for the LLM)."""
        try:
            from backend.services.sql_templates import build_template_query

            tq = build_template_query(spec, state)
        except Exception as e:
            logger.warning(
                "sql_gen_template_anchor_skipped",
                subquery_id=spec.id,
                error=str(e),
            )
            return ""
        params_json = json.dumps(tq.params, default=str)
        cols_json = json.dumps(tq.expected_columns)
        return "\n".join([
            "## Template anchor (same SubquerySpec)",
            "The reference query below is built from the same SubquerySpec (intent, metrics, "
            "filters, temporal). Match its structural shape (GROUP BY, DATE_TRUNC, aggregates, "
            "$N placeholders). Your output must still be a valid GeneratedQuery JSON object.",
            "",
            "```sql",
            tq.sql.strip(),
            "```",
            "",
            f"- params: {params_json}",
            f"- expected_columns: {cols_json}",
            "",
        ])

    def _build_correction_prompt(
        self,
        spec: SubquerySpec,
        state: LoanState,
        failed: GeneratedQuery,
        issues: list[str],
    ) -> str:
        schema_context = self._build_schema_context(spec, state)
        issues_text = "\n".join(f"- {i}" for i in issues)
        return "\n".join([
            "## Correction Required",
            "The previous GeneratedQuery failed validation. Fix the SQL and/or expected_columns.",
            "",
            issues_text,
            "",
            "## Previous Attempt (fix this)",
            json.dumps(
                {
                    "sql": failed.sql,
                    "params": failed.params,
                    "expected_columns": failed.expected_columns,
                },
                indent=2,
                default=str,
            ),
            "",
            "## Original User Question",
            state.prompt or "(empty)",
            "",
            "## Enriched Context",
            self._enriched_context_block(state),
            "",
            "## SubquerySpec",
            json.dumps(spec.model_dump(mode="json"), indent=2, default=str),
            "",
            "## Available Schema for This Subquery",
            schema_context,
            "",
            "Return ONLY a corrected GeneratedQuery JSON (subquery_id and db will be overwritten).",
        ])

    def _build_critic_correction_prompt(
        self,
        spec: SubquerySpec,
        state: LoanState,
        failed: GeneratedQuery,
        critic_issue: str,
    ) -> str:
        """Build a correction prompt using the critic's semantic issue."""
        schema_context = self._build_schema_context(spec, state)
        return "\n".join([
            "## Semantic Correction Required",
            f"A review found a semantic issue with the SQL: **{critic_issue}**",
            "",
            "Fix the SQL to correctly answer the user's question.",
            "",
            "## Previous Attempt (fix this)",
            json.dumps(
                {
                    "sql": failed.sql,
                    "params": failed.params,
                    "expected_columns": failed.expected_columns,
                },
                indent=2,
                default=str,
            ),
            "",
            "## Original User Question",
            state.prompt or "(empty)",
            "",
            "## Enriched Context",
            self._enriched_context_block(state),
            "",
            "## SubquerySpec",
            json.dumps(spec.model_dump(mode="json"), indent=2, default=str),
            "",
            "## Available Schema for This Subquery",
            schema_context,
            "",
            "Return ONLY a corrected GeneratedQuery JSON (subquery_id and db will be overwritten).",
        ])

    async def _llm_to_query(self, user_prompt: str, spec: SubquerySpec, state: LoanState) -> GeneratedQuery:
        data = await self.call_llm_json(user_prompt=user_prompt, state=state)
        data["subquery_id"] = spec.id
        data["db"] = spec.db
        return GeneratedQuery.model_validate(data)

    async def _critic_check(
        self, query: GeneratedQuery, spec: SubquerySpec, state: LoanState
    ) -> tuple[bool, str | None]:
        """Semantic review of generated SQL via a separate LLM call.

        Returns (True, None) if SQL is semantically correct or on any error (fail-open).
        Returns (False, issue_description) if the critic finds a semantic problem.
        """
        intent = _effective_intent(spec, state)
        user_prompt = "\n".join([
            "## User Question",
            state.prompt or "(empty)",
            "",
            f"## Intent: {intent}",
            "",
            "## SubquerySpec",
            json.dumps(spec.model_dump(mode="json"), indent=2, default=str),
            "",
            "## Generated SQL",
            f"```sql\n{query.sql}\n```",
            "",
            f"## Parameters: {json.dumps(query.params, default=str)}",
            "",
            f"## Expected Columns: {json.dumps(query.expected_columns)}",
            "",
            "Evaluate whether this SQL semantically answers the user's question.",
        ])

        try:
            response = await call_llm(
                system_prompt=self._critic_prompt,
                user_prompt=user_prompt,
            )
            state.total_tokens += response.input_tokens + response.output_tokens
            text = self._strip_markdown(response.text)
            result = json.loads(text)
            ok = result.get("ok", True)
            issue = result.get("issue", "")

            logger.info(
                "sql_critic_result",
                subquery_id=spec.id,
                ok=ok,
                issue=issue or None,
            )

            if not ok and issue:
                return False, issue
            return True, None
        except Exception as e:
            logger.warning(
                "sql_critic_error",
                subquery_id=spec.id,
                error=str(e),
            )
            return True, None

    async def _dry_run_shape_check(
        self, query: GeneratedQuery, spec: SubquerySpec, state: LoanState
    ) -> tuple[bool, str | None]:
        """Execute the query with LIMIT 10 to verify result shape.

        Returns (True, None) if shape is acceptable or on any error (fail-open).
        Returns (False, issue_description) if shape is suspicious.
        """
        intent = _effective_intent(spec, state)

        try:
            dsn = _get_db_url(query.db)
        except ValueError:
            return True, None

        conn = None
        try:
            conn = await asyncio.wait_for(asyncpg.connect(dsn, timeout=5), timeout=6)
            wrapped_sql = f"SELECT * FROM ({query.sql}) _sub LIMIT 10"
            coerced = _coerce_params(list(query.params))
            rows = await asyncio.wait_for(
                conn.fetch(wrapped_sql, *coerced),
                timeout=5,
            )
            row_count = len(rows)
            col_names = [str(k) for k in rows[0].keys()] if rows else []

            logger.info(
                "sql_dry_run",
                subquery_id=spec.id,
                row_count=row_count,
                column_count=len(col_names),
                columns=col_names[:10],
            )

            if row_count == 0 and intent in ("trend", "ranking", "detail", "comparison"):
                return False, f"{intent} query returned 0 rows — likely wrong table or filter"

            if intent in ("ranking", "detail") and col_names == ["total"]:
                return False, "ranking/detail returned only COUNT(*) AS total instead of row data"

            return True, None
        except Exception as e:
            logger.warning(
                "sql_dry_run_error",
                subquery_id=spec.id,
                error=str(e),
            )
            return True, None
        finally:
            if conn:
                await conn.close()

    async def _try_template_fallback(
        self, spec: SubquerySpec, state: LoanState
    ) -> GeneratedQuery | None:
        """Try the template library, EXPLAIN-check it. Return None if it fails."""
        from backend.services.sql_templates import build_template_query

        try:
            template_query = build_template_query(spec, state)
            ok, _ = await explain_check_sql(
                template_query.db, template_query.sql, template_query.params
            )
            if ok:
                logger.info(
                    "sql_template_used",
                    subquery_id=spec.id,
                    db=spec.db,
                )
                return template_query
        except Exception as e:
            logger.warning(
                "sql_template_failed",
                subquery_id=spec.id,
                error=str(e),
            )
        return None

    async def _ensure_not_count_only_when_metric_requested(
        self, spec: SubquerySpec, state: LoanState, query: GeneratedQuery
    ) -> GeneratedQuery:
        """One LLM correction if SQL is COUNT(*) only but spec names a real metric column."""
        ok_m, err_m = _validate_metric_not_count_only(spec, state, query)
        if ok_m:
            return query
        logger.warning(
            "sql_gen_metric_mismatch",
            subquery_id=spec.id,
            issue=err_m,
        )
        correction = self._build_correction_prompt(
            spec, state, query, [err_m or "metric/COUNT mismatch"]
        )
        try:
            q2 = await self._llm_to_query(correction, spec, state)
        except Exception:
            return (await self._try_template_fallback(spec, state)) or _build_fallback_query(
                spec, state
            )
        ok_e, _ = await explain_check_sql(q2.db, q2.sql, q2.params)
        ok_c, _ = _validate_row_level_expected_columns(q2, spec, state)
        ok_m2, _ = _validate_metric_not_count_only(spec, state, q2)
        if ok_e and ok_c and ok_m2:
            logger.info("sql_gen_metric_retry_ok", subquery_id=spec.id)
            return q2
        t = await self._try_template_fallback(spec, state)
        if t:
            return t
        return _build_fallback_query(spec, state)

    async def _generate_for_spec(
        self, spec: SubquerySpec, state: LoanState
    ) -> GeneratedQuery:
        """Generate SQL with EXPLAIN + column precheck, critic review, dry-run, and cascading fallbacks."""

        # --- Step 1: Initial LLM call ---
        user_prompt = self._build_user_prompt(spec, state)
        try:
            query = await self._llm_to_query(user_prompt, spec, state)
        except Exception as e:
            logger.error(
                "sql_gen_failed",
                subquery_id=spec.id,
                db=spec.db,
                error=str(e),
            )
            return await self._try_template_fallback(spec, state) or _build_fallback_query(spec, state)

        # --- Step 2: EXPLAIN + column check ---
        ok_explain, err_explain = await explain_check_sql(
            query.db, query.sql, query.params
        )
        ok_col, err_col = _validate_row_level_expected_columns(query, spec, state)

        if not (ok_explain and ok_col):
            # --- Step 3: EXPLAIN/column correction retry ---
            issues = [m for m in (err_explain, err_col) if m]
            logger.warning(
                "sql_gen_precheck_retry",
                subquery_id=spec.id,
                issues=issues,
            )

            correction = self._build_correction_prompt(spec, state, query, issues)
            try:
                query2 = await self._llm_to_query(correction, spec, state)
            except Exception:
                return await self._try_template_fallback(spec, state) or _build_fallback_query(spec, state)

            ok_e2, _ = await explain_check_sql(query2.db, query2.sql, query2.params)
            ok_c2, _ = _validate_row_level_expected_columns(query2, spec, state)
            if ok_e2 and ok_c2:
                query = query2
            else:
                return await self._try_template_fallback(spec, state) or _build_fallback_query(spec, state)

        # --- Step 3b: COUNT(*) vs named metric guard ---
        query = await self._ensure_not_count_only_when_metric_requested(spec, state, query)

        # --- Step 4: Critic semantic check ---
        critic_ok, critic_issue = await self._critic_check(query, spec, state)
        if not critic_ok and critic_issue:
            logger.warning(
                "sql_gen_critic_rejected",
                subquery_id=spec.id,
                issue=critic_issue,
            )
            critic_correction = self._build_critic_correction_prompt(
                spec, state, query, critic_issue
            )
            try:
                query3 = await self._llm_to_query(critic_correction, spec, state)
                ok_e3, _ = await explain_check_sql(query3.db, query3.sql, query3.params)
                ok_c3, _ = _validate_row_level_expected_columns(query3, spec, state)
                if ok_e3 and ok_c3:
                    query = query3
                    logger.info(
                        "sql_gen_critic_correction_ok",
                        subquery_id=spec.id,
                    )
                else:
                    template = await self._try_template_fallback(spec, state)
                    if template:
                        query = template
            except Exception:
                template = await self._try_template_fallback(spec, state)
                if template:
                    query = template

        query = await self._ensure_not_count_only_when_metric_requested(spec, state, query)

        # --- Step 5: Dry-run shape check ---
        shape_ok, shape_issue = await self._dry_run_shape_check(query, spec, state)
        if not shape_ok and shape_issue:
            logger.warning(
                "sql_gen_shape_mismatch",
                subquery_id=spec.id,
                issue=shape_issue,
            )
            template = await self._try_template_fallback(spec, state)
            if template:
                query = template

        logger.info(
            "sql_gen_success",
            subquery_id=spec.id,
            db=spec.db,
            param_count=len(query.params),
            column_count=len(query.expected_columns),
        )
        return query

    def _build_schema_context(self, spec: SubquerySpec, state: LoanState) -> str:
        """Build schema context string for a specific subquery's tables.

        Includes column metadata, low-cardinality sample values, term mappings,
        and highlighted filter-column values.
        """
        if not state.schema_info:
            return "  (no schema available)"

        lines: list[str] = []
        samples_root = get_discovered_sample_values()

        for table_name in spec.tables:
            for ts in state.schema_info.relevant_tables:
                if ts.db == spec.db and ts.table == table_name:
                    col_info = ", ".join(
                        f"{c['name']} ({c['type']})" for c in ts.columns
                    )
                    lines.append(f"  {ts.db}.{ts.table}: {col_info}")
                    table_samples = samples_root.get(spec.db, {}).get(table_name, {})
                    if table_samples:
                        for col, vals in sorted(table_samples.items()):
                            if not vals:
                                continue
                            shown = ", ".join(str(v) for v in vals[:25])
                            lines.append(f"    Sample values `{col}`: {shown}")

                    # Highlight filter-relevant columns
                    if table_samples and spec.filters:
                        for f in spec.filters:
                            field = f.get("field", "")
                            if field and field in table_samples:
                                valid_vals = ", ".join(str(v) for v in table_samples[field])
                                lines.append(
                                    f"    >>> FILTER COLUMN '{field}' valid values: {valid_vals}"
                                )

        relevant_terms = [
            tm
            for tm in state.schema_info.term_mappings
            if tm.get("db") == spec.db and tm.get("table") in spec.tables
        ]
        if relevant_terms:
            lines.append("")
            lines.append("  Derived expressions:")
            for tm in relevant_terms:
                if tm.get("derived"):
                    lines.append(f"    '{tm['term']}' = {tm['derived']}")
                else:
                    agg = tm.get("agg", "SELECT")
                    col = tm.get("column", "*")
                    lines.append(f"    '{tm['term']}' = {agg}({col})")

        return "\n".join(lines) if lines else "  (no schema found for these tables)"


# Module-level convenience for flow integration
_agent = SQLGeneratorAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the SQL Generator agent."""
    return await _agent.run(state)
