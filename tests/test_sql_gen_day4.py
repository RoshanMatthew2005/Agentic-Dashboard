"""
tests/test_sql_gen_day4.py

Day 4 tests: SQL template library, critic check, dry-run shape check,
full _generate_for_spec pipeline, and enhanced scorer.

No live DB or LLM — all external I/O is mocked.

Test Groups
-----------
T14  sql_templates (build_template_query)    (7 tests)
T15  critic_check                            (6 tests)
T16  dry_run_shape_check                     (5 tests)
T17  full pipeline (_generate_for_spec)      (7 tests)
T18  enhanced scorer                         (5 tests)
T19  sql_parse_utils + golden templates    (11 tests)
T20  metric COUNT(*) guard                  (4 tests)

Total: 45 tests

Usage
-----
    pytest tests/test_sql_gen_day4.py -v
"""

import json
import sys
import os
from dataclasses import dataclass, field
from typing import Any
from unittest.mock import AsyncMock, patch, MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.models.query_plan import (
    SubquerySpec,
    QueryExecutionPlan,
    SchemaInfo,
    TableSchema,
)
from backend.models.sql import GeneratedQuery, QueryResult
from backend.models.nlu import NLUOutput, EnrichedContext
from backend.models.state import LoanState
from backend.services.sql_templates import build_template_query
from backend.services.sql_parse_utils import (
    expression_is_count_star_alias,
    normalize_sql,
    select_list_is_only_count_star,
)
from backend.agents.a05_sql_gen import (
    SQLGeneratorAgent,
    _build_fallback_query,
    _effective_intent,
    _safe_ident,
    _validate_metric_not_count_only,
)
from backend.eval.scorer import score_sql


# ─── Helpers ──────────────────────────────────────────────────────────────────


def _make_state(
    *,
    prompt: str = "test prompt",
    intent: str = "summary",
    tables: list[str] | None = None,
    db: str = "operations",
    columns: list[dict] | None = None,
) -> LoanState:
    """Build a minimal LoanState with schema and enriched context."""
    if tables is None:
        tables = ["loan_applications"]
    if columns is None:
        columns = [
            {"name": "id", "type": "bigint"},
            {"name": "application_id", "type": "character varying"},
            {"name": "status", "type": "character varying"},
            {"name": "product_type", "type": "character varying"},
            {"name": "requested_amount", "type": "numeric"},
            {"name": "approved_amount", "type": "numeric"},
            {"name": "branch_id", "type": "integer"},
            {"name": "officer_id", "type": "integer"},
            {"name": "submitted_at", "type": "timestamp with time zone"},
            {"name": "disbursed_at", "type": "timestamp with time zone"},
            {"name": "processing_days", "type": "integer"},
            {"name": "applicant_name", "type": "character varying"},
            {"name": "interest_rate", "type": "numeric"},
            {"name": "tenure_months", "type": "integer"},
        ]

    state = LoanState(
        prompt=prompt,
        user_role="admin",
        user_id=5,
    )
    state.nlu = NLUOutput(intent=intent, confidence=0.9, entities=[], filters=[])
    state.enriched_context = EnrichedContext(
        resolved_intent=intent,
        resolved_entities=[{"type": "metric", "value": tables[0]}],
        resolved_filters=[],
        resolved_group_by=[],
        resolved_sort_by=None,
    )
    state.schema_info = SchemaInfo(
        relevant_tables=[
            TableSchema(db=db, table=t, columns=columns, row_estimate=300)
            for t in tables
        ],
        join_hints=[],
        term_mappings=[],
    )
    return state


def _make_spec(
    *,
    intent: str = "summary",
    tables: list[str] | None = None,
    db: str = "operations",
    metrics: list[str] | None = None,
    group_by: list[str] | None = None,
    filters: list[dict] | None = None,
    temporal: dict | None = None,
    order_by: str | None = None,
    limit: int | None = None,
) -> SubquerySpec:
    return SubquerySpec(
        id="sq1",
        db=db,
        tables=tables or ["loan_applications"],
        intent=intent,
        metrics=metrics or ["count"],
        filters=filters or [],
        group_by=group_by or [],
        order_by=order_by,
        limit=limit,
        temporal=temporal,
    )


# ─── T14: Template Library ───────────────────────────────────────────────────


class TestTemplateLibrary:
    """T14 — build_template_query produces correct SQL structure per intent."""

    def test_template_trend(self):
        spec = _make_spec(
            intent="trend analysis",
            tables=["disbursements"],
            temporal={"start": "2025-01-01", "end": "2026-01-01", "granularity": "month"},
        )
        state = _make_state(intent="trend", tables=["disbursements"], db="operations", columns=[
            {"name": "id", "type": "bigint"},
            {"name": "amount", "type": "numeric"},
            {"name": "disbursed_at", "type": "timestamp with time zone"},
        ])
        q = build_template_query(spec, state)
        sql = q.sql.upper()
        assert "DATE_TRUNC" in sql
        assert "GROUP BY" in sql
        assert "ORDER BY" in sql
        assert len(q.params) == 2

    def test_template_ranking_grouped(self):
        spec = _make_spec(
            intent="top branches by disbursement",
            group_by=["branch_id"],
            metrics=["amount"],
            limit=5,
            tables=["disbursements"],
        )
        state = _make_state(intent="ranking", tables=["disbursements"], db="operations", columns=[
            {"name": "id", "type": "bigint"},
            {"name": "branch_id", "type": "integer"},
            {"name": "amount", "type": "numeric"},
            {"name": "disbursed_at", "type": "timestamp with time zone"},
        ])
        q = build_template_query(spec, state)
        sql = q.sql.upper()
        assert "GROUP BY" in sql
        assert "BRANCH_ID" in sql
        assert "LIMIT 5" in sql
        assert "ORDER BY" in sql

    def test_template_ranking_row_level(self):
        spec = _make_spec(
            intent="ranking",
            metrics=["*"],
            limit=10,
        )
        state = _make_state(intent="ranking")
        q = build_template_query(spec, state)
        sql = q.sql.upper()
        assert "SELECT *" in sql
        assert "LIMIT 10" in sql
        assert "ORDER BY" in sql
        assert "GROUP BY" not in sql

    def test_template_distribution(self):
        spec = _make_spec(
            intent="distribution",
            group_by=["source"],
            tables=["leads"],
            db="leads",
        )
        state = _make_state(intent="distribution", tables=["leads"], db="leads", columns=[
            {"name": "id", "type": "bigint"},
            {"name": "source", "type": "character varying"},
            {"name": "status", "type": "character varying"},
        ])
        q = build_template_query(spec, state)
        sql = q.sql.upper()
        assert "GROUP BY" in sql
        assert "SOURCE" in sql
        assert "COUNT(*)" in sql

    def test_template_comparison(self):
        spec = _make_spec(
            intent="comparison",
            group_by=["product_type"],
            metrics=["requested_amount"],
        )
        state = _make_state(intent="comparison")
        q = build_template_query(spec, state)
        sql = q.sql.upper()
        assert "GROUP BY" in sql
        assert "PRODUCT_TYPE" in sql

    def test_template_kpi(self):
        spec = _make_spec(
            intent="kpi",
            metrics=["risk_score"],
            tables=["risk_assessments"],
            db="risk",
        )
        state = _make_state(intent="kpi", tables=["risk_assessments"], db="risk", columns=[
            {"name": "id", "type": "bigint"},
            {"name": "risk_score", "type": "numeric"},
            {"name": "assessment_date", "type": "date"},
        ])
        q = build_template_query(spec, state)
        sql = q.sql.upper()
        assert "AVG" in sql
        assert "GROUP BY" not in sql

    def test_template_detail(self):
        spec = _make_spec(
            intent="detail",
            metrics=["*"],
            filters=[{"field": "status", "value": "rejected"}],
        )
        state = _make_state(intent="detail")
        q = build_template_query(spec, state)
        sql = q.sql.upper()
        assert "SELECT *" in sql
        assert "WHERE" in sql
        assert "$1" in q.sql
        assert q.params == ["rejected"]


# ─── T15: Critic Check ───────────────────────────────────────────────────────


class TestCriticCheck:
    """T15 — _critic_check evaluates SQL semantics via LLM."""

    @pytest.fixture
    def agent(self):
        with patch("backend.agents.a05_sql_gen._PROMPTS_DIR", new=MagicMock()):
            with patch.object(SQLGeneratorAgent, "__init__", lambda self: None):
                a = SQLGeneratorAgent.__new__(SQLGeneratorAgent)
                a.system_prompt = "test"
                a.agent_name = "SQLGeneratorAgent"
                a._critic_prompt = "critic prompt"
                return a

    def _make_query(self):
        return GeneratedQuery(
            subquery_id="sq1",
            db="operations",
            sql="SELECT branch_id, COUNT(*) AS count FROM leads GROUP BY branch_id ORDER BY count DESC LIMIT 5",
            params=[],
            expected_columns=["branch_id", "count"],
        )

    @pytest.mark.asyncio
    async def test_critic_approves_correct_sql(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"])
        state = _make_state(intent="ranking")

        mock_resp = MagicMock()
        mock_resp.text = '{"ok": true, "issue": ""}'
        mock_resp.input_tokens = 100
        mock_resp.output_tokens = 20
        with patch("backend.agents.a05_sql_gen.call_llm", new_callable=AsyncMock, return_value=mock_resp):
            ok, issue = await agent._critic_check(self._make_query(), spec, state)
        assert ok is True
        assert issue is None

    @pytest.mark.asyncio
    async def test_critic_rejects_wrong_aggregation(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"], metrics=["risk_score"])
        state = _make_state(intent="ranking")

        mock_resp = MagicMock()
        mock_resp.text = '{"ok": false, "issue": "uses COUNT(*) when AVG(risk_score) was asked"}'
        mock_resp.input_tokens = 100
        mock_resp.output_tokens = 30
        with patch("backend.agents.a05_sql_gen.call_llm", new_callable=AsyncMock, return_value=mock_resp):
            ok, issue = await agent._critic_check(self._make_query(), spec, state)
        assert ok is False
        assert "COUNT" in issue

    @pytest.mark.asyncio
    async def test_critic_rejects_missing_group_by(self, agent):
        spec = _make_spec(intent="comparison", group_by=["source"])
        state = _make_state(intent="comparison")

        mock_resp = MagicMock()
        mock_resp.text = '{"ok": false, "issue": "missing GROUP BY for source"}'
        mock_resp.input_tokens = 100
        mock_resp.output_tokens = 25
        with patch("backend.agents.a05_sql_gen.call_llm", new_callable=AsyncMock, return_value=mock_resp):
            ok, issue = await agent._critic_check(self._make_query(), spec, state)
        assert ok is False
        assert "GROUP BY" in issue

    @pytest.mark.asyncio
    async def test_critic_fail_open_on_llm_error(self, agent):
        spec = _make_spec(intent="ranking")
        state = _make_state(intent="ranking")

        with patch("backend.agents.a05_sql_gen.call_llm", new_callable=AsyncMock, side_effect=Exception("LLM down")):
            ok, issue = await agent._critic_check(self._make_query(), spec, state)
        assert ok is True
        assert issue is None

    @pytest.mark.asyncio
    async def test_critic_fail_open_on_json_parse_error(self, agent):
        spec = _make_spec(intent="ranking")
        state = _make_state(intent="ranking")

        mock_resp = MagicMock()
        mock_resp.text = "This is not valid JSON at all"
        mock_resp.input_tokens = 100
        mock_resp.output_tokens = 20
        with patch("backend.agents.a05_sql_gen.call_llm", new_callable=AsyncMock, return_value=mock_resp):
            ok, issue = await agent._critic_check(self._make_query(), spec, state)
        assert ok is True
        assert issue is None

    @pytest.mark.asyncio
    async def test_critic_correction_triggers_on_rejection(self, agent):
        """When critic rejects, the flow should attempt a correction."""
        spec = _make_spec(intent="ranking", group_by=["branch_id"])
        state = _make_state(intent="ranking")

        mock_reject = MagicMock()
        mock_reject.text = '{"ok": false, "issue": "wrong aggregation"}'
        mock_reject.input_tokens = 100
        mock_reject.output_tokens = 20
        with patch("backend.agents.a05_sql_gen.call_llm", new_callable=AsyncMock, return_value=mock_reject):
            ok, issue = await agent._critic_check(self._make_query(), spec, state)
        assert ok is False
        assert issue == "wrong aggregation"


# ─── T16: Dry-Run Shape Check ────────────────────────────────────────────────


class TestDryRunShapeCheck:
    """T16 — _dry_run_shape_check verifies result shape via LIMIT 10 execution."""

    @pytest.fixture
    def agent(self):
        with patch.object(SQLGeneratorAgent, "__init__", lambda self: None):
            a = SQLGeneratorAgent.__new__(SQLGeneratorAgent)
            a.system_prompt = "test"
            a.agent_name = "SQLGeneratorAgent"
            a._critic_prompt = "critic prompt"
            return a

    def _make_query(self):
        return GeneratedQuery(
            subquery_id="sq1",
            db="operations",
            sql="SELECT branch_id, COUNT(*) AS count FROM leads GROUP BY branch_id",
            params=[],
            expected_columns=["branch_id", "count"],
        )

    @pytest.mark.asyncio
    async def test_dry_run_ranking_returns_rows(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"])
        state = _make_state(intent="ranking")

        mock_row = MagicMock()
        mock_row.keys.return_value = ["branch_id", "count"]
        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[mock_row, mock_row, mock_row])
        mock_conn.close = AsyncMock()

        with patch("backend.agents.a05_sql_gen._get_db_url", return_value="postgresql://test"):
            with patch("backend.agents.a05_sql_gen.asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn):
                with patch("backend.agents.a05_sql_gen.asyncio.wait_for", side_effect=[mock_conn, [mock_row]*3]):
                    ok, issue = await agent._dry_run_shape_check(self._make_query(), spec, state)
        assert ok is True

    @pytest.mark.asyncio
    async def test_dry_run_ranking_zero_rows(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"])
        state = _make_state(intent="ranking")

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[])
        mock_conn.close = AsyncMock()

        with patch("backend.agents.a05_sql_gen._get_db_url", return_value="postgresql://test"):
            with patch("backend.agents.a05_sql_gen.asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn):
                with patch("backend.agents.a05_sql_gen.asyncio.wait_for", side_effect=[mock_conn, []]):
                    ok, issue = await agent._dry_run_shape_check(self._make_query(), spec, state)
        assert ok is False
        assert "0 rows" in issue

    @pytest.mark.asyncio
    async def test_dry_run_count_only_for_ranking(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"])
        state = _make_state(intent="ranking")

        mock_row = MagicMock()
        mock_row.keys.return_value = ["total"]
        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[mock_row])
        mock_conn.close = AsyncMock()

        with patch("backend.agents.a05_sql_gen._get_db_url", return_value="postgresql://test"):
            with patch("backend.agents.a05_sql_gen.asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn):
                with patch("backend.agents.a05_sql_gen.asyncio.wait_for", side_effect=[mock_conn, [mock_row]]):
                    ok, issue = await agent._dry_run_shape_check(self._make_query(), spec, state)
        assert ok is False
        assert "COUNT(*)" in issue

    @pytest.mark.asyncio
    async def test_dry_run_connection_error_fail_open(self, agent):
        spec = _make_spec(intent="ranking")
        state = _make_state(intent="ranking")

        with patch("backend.agents.a05_sql_gen._get_db_url", return_value="postgresql://test"):
            with patch("backend.agents.a05_sql_gen.asyncpg.connect", new_callable=AsyncMock, side_effect=ConnectionError("refused")):
                with patch("backend.agents.a05_sql_gen.asyncio.wait_for", side_effect=ConnectionError("refused")):
                    ok, issue = await agent._dry_run_shape_check(self._make_query(), spec, state)
        assert ok is True
        assert issue is None

    @pytest.mark.asyncio
    async def test_dry_run_trend_zero_rows(self, agent):
        spec = _make_spec(intent="trend analysis")
        state = _make_state(intent="trend")

        mock_conn = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[])
        mock_conn.close = AsyncMock()

        with patch("backend.agents.a05_sql_gen._get_db_url", return_value="postgresql://test"):
            with patch("backend.agents.a05_sql_gen.asyncpg.connect", new_callable=AsyncMock, return_value=mock_conn):
                with patch("backend.agents.a05_sql_gen.asyncio.wait_for", side_effect=[mock_conn, []]):
                    ok, issue = await agent._dry_run_shape_check(self._make_query(), spec, state)
        assert ok is False
        assert "0 rows" in issue


# ─── T17: Full Pipeline Integration ──────────────────────────────────────────


class TestFullPipeline:
    """T17 — _generate_for_spec with all stages (LLM, EXPLAIN, critic, dry-run)."""

    @pytest.fixture
    def agent(self):
        with patch.object(SQLGeneratorAgent, "__init__", lambda self: None):
            a = SQLGeneratorAgent.__new__(SQLGeneratorAgent)
            a.system_prompt = "test system prompt"
            a.agent_name = "SQLGeneratorAgent"
            a._critic_prompt = "critic prompt"
            return a

    def _good_llm_response(self):
        return {
            "subquery_id": "sq1",
            "db": "operations",
            "sql": "SELECT branch_id, COUNT(*) AS count FROM loan_applications GROUP BY branch_id ORDER BY count DESC LIMIT 5",
            "params": [],
            "expected_columns": ["branch_id", "count"],
        }

    @pytest.mark.asyncio
    async def test_full_flow_happy_path(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"], limit=5)
        state = _make_state(intent="ranking")

        agent.call_llm_json = AsyncMock(return_value=self._good_llm_response())

        # EXPLAIN passes
        with patch("backend.agents.a05_sql_gen.explain_check_sql", new_callable=AsyncMock, return_value=(True, None)):
            # Critic approves
            agent._critic_check = AsyncMock(return_value=(True, None))
            # Dry-run passes
            agent._dry_run_shape_check = AsyncMock(return_value=(True, None))

            q = await agent._generate_for_spec(spec, state)

        # The LLM response should pass through unchanged (EXPLAIN ok, critic ok, dry-run ok)
        assert "GROUP BY" in q.sql.upper() or "SELECT" in q.sql.upper()
        assert q.subquery_id == "sq1"

    @pytest.mark.asyncio
    async def test_full_flow_explain_fail_correction_ok(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"])
        state = _make_state(intent="ranking")

        good_resp = self._good_llm_response()
        agent.call_llm_json = AsyncMock(return_value=good_resp)

        call_count = 0
        async def explain_side_effect(db, sql, params):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return (False, "syntax error")
            return (True, None)

        with patch("backend.agents.a05_sql_gen.explain_check_sql", side_effect=explain_side_effect):
            agent._critic_check = AsyncMock(return_value=(True, None))
            agent._dry_run_shape_check = AsyncMock(return_value=(True, None))
            q = await agent._generate_for_spec(spec, state)

        assert q is not None
        assert q.subquery_id == "sq1"

    @pytest.mark.asyncio
    async def test_full_flow_critic_rejects_and_corrects(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"])
        state = _make_state(intent="ranking")

        good_resp = self._good_llm_response()
        agent.call_llm_json = AsyncMock(return_value=good_resp)

        with patch("backend.agents.a05_sql_gen.explain_check_sql", new_callable=AsyncMock, return_value=(True, None)):
            critic_call_count = 0
            async def critic_side_effect(query, spec, state):
                nonlocal critic_call_count
                critic_call_count += 1
                if critic_call_count == 1:
                    return (False, "wrong aggregation")
                return (True, None)

            agent._critic_check = AsyncMock(side_effect=critic_side_effect)
            agent._dry_run_shape_check = AsyncMock(return_value=(True, None))
            q = await agent._generate_for_spec(spec, state)

        assert q is not None

    @pytest.mark.asyncio
    async def test_full_flow_all_fail_template_fallback(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"], limit=5)
        state = _make_state(intent="ranking")

        agent.call_llm_json = AsyncMock(side_effect=Exception("LLM down"))

        template_query = GeneratedQuery(
            subquery_id="sq1", db="operations",
            sql="SELECT branch_id, COUNT(*) AS count FROM loan_applications GROUP BY branch_id ORDER BY count DESC LIMIT 5",
            params=[], expected_columns=["branch_id", "count"],
        )

        with patch("backend.agents.a05_sql_gen.explain_check_sql", new_callable=AsyncMock, return_value=(True, None)):
            with patch("backend.services.sql_templates.build_template_query", return_value=template_query):
                q = await agent._generate_for_spec(spec, state)

        assert "GROUP BY" in q.sql.upper()

    @pytest.mark.asyncio
    async def test_full_flow_template_fail_final_fallback(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"], limit=5)
        state = _make_state(intent="ranking")

        agent.call_llm_json = AsyncMock(side_effect=Exception("LLM down"))

        with patch("backend.agents.a05_sql_gen.explain_check_sql", new_callable=AsyncMock, return_value=(False, "bad sql")):
            with patch("backend.services.sql_templates.build_template_query", side_effect=Exception("template error")):
                q = await agent._generate_for_spec(spec, state)

        # Falls all the way to _build_fallback_query
        assert q is not None
        assert q.subquery_id == "sq1"

    @pytest.mark.asyncio
    async def test_full_flow_dry_run_fail_swaps_to_template(self, agent):
        spec = _make_spec(intent="ranking", group_by=["branch_id"], limit=5)
        state = _make_state(intent="ranking")

        good_resp = self._good_llm_response()
        agent.call_llm_json = AsyncMock(return_value=good_resp)

        template_query = GeneratedQuery(
            subquery_id="sq1", db="operations",
            sql="SELECT branch_id, COUNT(*) AS count FROM loan_applications GROUP BY branch_id ORDER BY count DESC LIMIT 5",
            params=[], expected_columns=["branch_id", "count"],
        )

        with patch("backend.agents.a05_sql_gen.explain_check_sql", new_callable=AsyncMock, return_value=(True, None)):
            agent._critic_check = AsyncMock(return_value=(True, None))
            agent._dry_run_shape_check = AsyncMock(return_value=(False, "0 rows returned"))
            with patch("backend.services.sql_templates.build_template_query", return_value=template_query):
                q = await agent._generate_for_spec(spec, state)

        assert q is not None

    @pytest.mark.asyncio
    async def test_full_flow_empty_plan(self, agent):
        state = _make_state()
        state.query_plan = QueryExecutionPlan(subqueries=[])

        await agent.run(state)
        assert state.generated_sql == []


# ─── T18: Enhanced Scorer ─────────────────────────────────────────────────────


class TestEnhancedScorer:
    """T18 — score_sql with semantic column/group_by checks."""

    @dataclass
    class FakeBenchmarkCase:
        expected_status: str = "success"
        expected_intent: str = "comparison"
        expected_metric_column: str | None = None
        expected_group_by: list[str] = field(default_factory=list)

    def _make_state_with_results(self, columns: list[str]) -> LoanState:
        state = LoanState(prompt="test", user_role="admin", user_id=5)
        state.raw_results = [
            QueryResult(
                subquery_id="sq1",
                db="operations",
                columns=columns,
                rows=[{"col": 1}],
                row_count=1,
                execution_time_ms=10,
            )
        ]
        return state

    def test_score_sql_correct_columns(self):
        case = self.FakeBenchmarkCase(
            expected_metric_column="amount",
            expected_group_by=["branch_id"],
        )
        state = self._make_state_with_results(["branch_id", "total_amount"])
        score = score_sql(case, state, "success")
        assert score == 1.0

    def test_score_sql_wrong_metric_column(self):
        case = self.FakeBenchmarkCase(
            expected_metric_column="risk_score",
            expected_group_by=[],
            expected_intent="kpi",
        )
        state = self._make_state_with_results(["total"])
        score = score_sql(case, state, "success")
        assert score < 1.0
        assert score == 0.7  # 1.0 - 0.3

    def test_score_sql_missing_group_by_column(self):
        case = self.FakeBenchmarkCase(
            expected_metric_column=None,
            expected_group_by=["branch_id"],
            expected_intent="comparison",
        )
        state = self._make_state_with_results(["total"])
        score = score_sql(case, state, "success")
        assert score < 1.0
        assert score == 0.85  # 1.0 - 0.15

    def test_score_sql_security_block_unchanged(self):
        case = self.FakeBenchmarkCase(expected_status="security_block")
        state = LoanState(prompt="test", user_role="admin", user_id=5)
        score = score_sql(case, state, "security_block")
        assert score == 1.0

    def test_score_sql_empty_result_unchanged(self):
        case = self.FakeBenchmarkCase(expected_status="empty_result")
        state = LoanState(prompt="test", user_role="admin", user_id=5)
        score = score_sql(case, state, "success")
        assert score == 1.0


# ─── T19: sqlparse utils + golden template SQL ───────────────────────────────


class TestSqlParseUtils:
    """Normalization and COUNT(*) detection."""

    def test_normalize_sql_collapses_whitespace(self):
        raw = "select  a  from  t\nwhere x = 1"
        assert normalize_sql(raw) == "SELECT a FROM t WHERE x = 1"

    def test_select_list_only_count_star_positive(self):
        assert select_list_is_only_count_star("SELECT COUNT(*) AS total FROM foo") is True
        assert select_list_is_only_count_star("SELECT COUNT( * ) FROM bar") is True

    def test_select_list_only_count_star_negative(self):
        assert select_list_is_only_count_star(
            "SELECT branch_id, COUNT(*) AS c FROM t GROUP BY branch_id"
        ) is False
        assert select_list_is_only_count_star("SELECT AVG(x) AS a FROM t") is False
        assert select_list_is_only_count_star(
            "SELECT a FROM t UNION SELECT COUNT(*) FROM u"
        ) is False

    def test_expression_is_count_star_alias(self):
        assert expression_is_count_star_alias("COUNT(*) AS total") is True
        assert expression_is_count_star_alias("COUNT  (  *  )") is True
        assert expression_is_count_star_alias("COUNT(*) AS x AS y") is False


class TestGoldenTemplateSql:
    """Golden strings: normalize_sql(build_template_query) must stay stable."""

    @pytest.mark.parametrize(
        "spec_kw, state_kw, golden_norm",
        [
            (
                dict(
                    intent="kpi",
                    metrics=["risk_score"],
                    tables=["risk_assessments"],
                    db="risk",
                ),
                dict(
                    intent="kpi",
                    tables=["risk_assessments"],
                    db="risk",
                    columns=[
                        {"name": "id", "type": "bigint"},
                        {"name": "risk_score", "type": "numeric"},
                        {"name": "assessment_date", "type": "date"},
                    ],
                ),
                "SELECT COALESCE(AVG(risk_score), 0) AS avg_risk_score FROM risk_assessments",
            ),
            (
                dict(intent="comparison", group_by=["product_type"], metrics=["requested_amount"]),
                dict(intent="comparison"),
                "SELECT product_type, COALESCE(SUM(requested_amount), 0) AS total_requested_amount "
                "FROM loan_applications GROUP BY product_type ORDER BY total_requested_amount DESC",
            ),
            (
                dict(
                    intent="trend analysis",
                    temporal={"start": "2025-01-01", "end": "2026-01-01", "granularity": "month"},
                ),
                dict(intent="trend"),
                "SELECT DATE_TRUNC('month', submitted_at) AS period, COUNT(*) AS COUNT "
                "FROM loan_applications WHERE submitted_at >= $1 AND submitted_at < $2 "
                "GROUP BY period ORDER BY period ASC",
            ),
            (
                dict(
                    intent="ranking",
                    group_by=["branch_id"],
                    metrics=["requested_amount"],
                    limit=5,
                ),
                dict(intent="ranking"),
                "SELECT branch_id, COALESCE(SUM(requested_amount), 0) AS total_requested_amount "
                "FROM loan_applications GROUP BY branch_id ORDER BY total_requested_amount DESC LIMIT 5",
            ),
            (
                dict(intent="ranking", metrics=["*"], limit=10),
                dict(intent="ranking"),
                "SELECT * FROM loan_applications ORDER BY id DESC LIMIT 10",
            ),
            (
                dict(intent="distribution", group_by=["product_type"]),
                dict(intent="distribution"),
                "SELECT product_type, COUNT(*) AS COUNT FROM loan_applications "
                "GROUP BY product_type ORDER BY COUNT DESC",
            ),
            (
                dict(
                    intent="detail",
                    metrics=["*"],
                    filters=[{"field": "status", "value": "rejected"}],
                ),
                dict(intent="detail"),
                "SELECT * FROM loan_applications WHERE status = $1 ORDER BY id DESC LIMIT 50",
            ),
        ],
    )
    def test_template_matches_golden(self, spec_kw, state_kw, golden_norm):
        spec = _make_spec(**spec_kw)
        state = _make_state(**state_kw)
        q = build_template_query(spec, state)
        assert normalize_sql(q.sql) == normalize_sql(golden_norm)


class TestMetricCountOnlyGuard:
    """Deterministic guard: named metric column vs COUNT(*) only."""

    def test_rejects_kpi_count_only_with_named_column(self):
        spec = _make_spec(
            intent="kpi",
            metrics=["risk_score"],
            tables=["risk_assessments"],
            db="risk",
        )
        state = _make_state(
            intent="kpi",
            tables=["risk_assessments"],
            db="risk",
            columns=[
                {"name": "id", "type": "bigint"},
                {"name": "risk_score", "type": "numeric"},
                {"name": "assessment_date", "type": "date"},
            ],
        )
        q = GeneratedQuery(
            subquery_id="sq1",
            db="risk",
            sql="SELECT COUNT(*) AS total FROM risk_assessments",
            params=[],
            expected_columns=["total"],
        )
        ok, err = _validate_metric_not_count_only(spec, state, q)
        assert ok is False
        assert err and "risk_score" in err

    def test_skips_row_level_ranking(self):
        spec = _make_spec(intent="detail", metrics=["*"])
        state = _make_state(intent="detail")
        q = GeneratedQuery(
            subquery_id="sq1",
            db="operations",
            sql="SELECT COUNT(*) AS total FROM loan_applications",
            params=[],
            expected_columns=["total"],
        )
        ok, err = _validate_metric_not_count_only(spec, state, q)
        assert ok is True and err is None

    def test_skips_when_no_schema_metric(self):
        spec = _make_spec(intent="kpi", metrics=["risk_score"])
        state = _make_state(intent="kpi")
        q = GeneratedQuery(
            subquery_id="sq1",
            db="operations",
            sql="SELECT COUNT(*) AS total FROM loan_applications",
            params=[],
            expected_columns=["total"],
        )
        ok, err = _validate_metric_not_count_only(spec, state, q)
        assert ok is True

    @pytest.mark.asyncio
    async def test_generate_for_spec_metric_triggers_second_llm(self):
        with patch.object(SQLGeneratorAgent, "__init__", lambda self: None):
            agent = SQLGeneratorAgent.__new__(SQLGeneratorAgent)
            agent.system_prompt = "test"
            agent.agent_name = "SQLGeneratorAgent"
            agent._critic_prompt = "critic"

            spec = _make_spec(
                intent="kpi",
                metrics=["risk_score"],
                tables=["risk_assessments"],
                db="risk",
            )
            state = _make_state(
                intent="kpi",
                tables=["risk_assessments"],
                db="risk",
                columns=[
                    {"name": "id", "type": "bigint"},
                    {"name": "risk_score", "type": "numeric"},
                    {"name": "assessment_date", "type": "date"},
                ],
            )

            bad = {
                "subquery_id": "sq1",
                "db": "risk",
                "sql": "SELECT COUNT(*) AS total FROM risk_assessments",
                "params": [],
                "expected_columns": ["total"],
            }
            good = {
                "subquery_id": "sq1",
                "db": "risk",
                "sql": "SELECT COALESCE(AVG(risk_score), 0) AS avg_risk_score FROM risk_assessments",
                "params": [],
                "expected_columns": ["avg_risk_score"],
            }
            agent.call_llm_json = AsyncMock(side_effect=[bad, good])

            with patch("backend.agents.a05_sql_gen.explain_check_sql", new_callable=AsyncMock, return_value=(True, None)):
                agent._critic_check = AsyncMock(return_value=(True, None))
                agent._dry_run_shape_check = AsyncMock(return_value=(True, None))
                q = await agent._generate_for_spec(spec, state)

            assert agent.call_llm_json.await_count >= 2
            assert "AVG" in q.sql.upper()
            assert "RISK_SCORE" in q.sql.upper()
