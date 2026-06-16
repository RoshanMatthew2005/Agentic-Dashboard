"""
tests/test_pipeline_edge_cases.py

Comprehensive edge-case test suite for the Loan Intelligence Pipeline (Agents 01–10).

Does NOT require live database connections or LLM API keys.
All external I/O (DB, Redis, LLM) is mocked where needed.

Test Groups
-----------
T00  term_normalizer + NLU grounding + NLUAgent fallbacks  (30 tests)
T01  sql_sanitizer service          (23 tests)
T02  rbac service                   (15 tests)
T03  a06_validator helpers + agent  (22 tests)
T04  a07_executor helpers           (16 tests)
T05  a08_quality DataQualityAgent   (17 tests)
T06  a09_normalizer helpers + agent (23 tests)
T07  a10_insight helpers + agent    (19 tests)
T08  widget_preference + Agent 11   (10 tests)
T09  a02 history entity merge       (5 tests)

Total: ~210 tests

Usage
-----
    # From project root:
    pytest tests/test_pipeline_edge_cases.py -v
    pytest tests/test_pipeline_edge_cases.py -v --tb=short
"""

import json
import sys
import os
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

# ─── Ensure project root is on PYTHONPATH ─────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# ─── Service imports ──────────────────────────────────────────────────────────
from backend.services.sql_sanitizer import (
    scan_sql,
    validate_param_count,
    validate_sql_structure,
)
from backend.services.rbac import check_access, get_row_filter
from backend.services.widget_preference import (
    infer_widget_from_prompt,
    normalize_widget_type,
    resolve_preferred_widget,
)

# ─── Model imports ────────────────────────────────────────────────────────────
from backend.models.auth import User
from backend.models.data_quality import ColumnMeta, DataMetadata
from backend.models.insight import InsightCard
from backend.models.nlu import EnrichedContext, TemporalReference
from backend.models.query_plan import QueryExecutionPlan, SchemaInfo, SubquerySpec, TableSchema
from backend.models.sql import GeneratedQuery, QueryResult, ValidatedQuery
from backend.models.state import LoanState
from backend.services.llm import LLMError, LLMResponse

# ─── Agent imports ────────────────────────────────────────────────────────────
from backend.agents.a06_validator import (
    ValidatorAgent,
    _extract_tables_from_sql,
    _inject_limit,
    _inject_row_filter,
)
from backend.agents.a07_executor import (
    ExecutorAgent,
    _coerce_param,
    _coerce_params,
    _get_db_url,
    _serialize_value,
)
from backend.agents.a08_quality import (
    DataQualityAgent,
    _compute_iqr_outliers,
    _infer_column_type as _quality_infer_column_type,
    _is_date_value,
    _is_numeric,
)
from backend.agents.a09_normalizer import (
    NormalizerAgent,
    _infer_column_type as _norm_infer_column_type,
    _merge_join,
    _snake_to_title,
)
from backend.agents.a10_insight import (
    InsightAgent,
    _build_data_summary,
    _compute_column_stats,
)
from backend.agents.a11_widget_select import WidgetSelectorAgent
from backend.services.formatters import format_percentage as _mapper_format_percentage
from backend.services.term_normalizer import normalize_prompt
from backend.agents.a01_nlu import NLUAgent, _ground_entities, _build_fallback


# ─── Test Helpers ─────────────────────────────────────────────────────────────

def make_state(**kwargs) -> LoanState:
    """Create a LoanState with sensible defaults, overridable via kwargs."""
    defaults = dict(
        session_id="test-session",
        user_id=1,
        user_role="admin",
        branch_id=None,
        prompt="test prompt",
    )
    defaults.update(kwargs)
    return LoanState(**defaults)


def make_user(role: str = "admin", user_id: int = 1, branch_id: int = None) -> User:
    return User(
        id=user_id,
        username="testuser",
        full_name="Test User",
        role=role,
        branch_id=branch_id,
    )


def make_generated_query(
    subquery_id: str = "sq1",
    db: str = "operations",
    sql: str = "SELECT COUNT(*) AS total FROM loan_applications",
    params: list = None,
    expected_columns: list = None,
) -> GeneratedQuery:
    return GeneratedQuery(
        subquery_id=subquery_id,
        db=db,
        sql=sql,
        params=params if params is not None else [],
        expected_columns=expected_columns or ["total"],
    )


def make_query_result(
    subquery_id: str = "sq1",
    db: str = "operations",
    columns: list = None,
    rows: list = None,
) -> QueryResult:
    rows = rows or []
    derived_cols = list(rows[0].keys()) if rows else []
    return QueryResult(
        subquery_id=subquery_id,
        db=db,
        columns=columns if columns is not None else derived_cols,
        rows=rows,
        row_count=len(rows),
        execution_time_ms=10,
    )


def make_enriched_context(
    intent: str = "summary",
    entities: list = None,
    group_by: list = None,
    sort_by: str = None,
) -> EnrichedContext:
    return EnrichedContext(
        resolved_intent=intent,
        resolved_entities=entities or [],
        resolved_filters=[],
        resolved_group_by=group_by or [],
        resolved_sort_by=sort_by,
    )


# ═════════════════════════════════════════════════════════════════════════════
# T00 — term_normalizer + NLU entity grounding + NLUAgent fallback paths
# ═════════════════════════════════════════════════════════════════════════════

class TestTermNormalizer:
    """15 tests for normalize_prompt() — acronym/alias expansion."""

    def test_npa_lower(self):
        result = normalize_prompt("npa rate by branch")
        assert "non_performing_asset" in result

    def test_npa_upper(self):
        result = normalize_prompt("NPA trends for 2025")
        assert "non_performing_asset" in result

    def test_tat_lower(self):
        result = normalize_prompt("tat analysis by product type")
        assert "processing_time" in result

    def test_tat_upper(self):
        result = normalize_prompt("Show TAT by branch")
        assert "processing_time" in result

    def test_bad_loans(self):
        result = normalize_prompt("bad loans count by branch")
        assert "defaults" in result

    def test_bad_loan_singular(self):
        result = normalize_prompt("total bad loan amount")
        assert "defaults" in result

    def test_turnaround_time(self):
        result = normalize_prompt("average turnaround time by officer")
        assert "processing_time" in result

    def test_turn_around_hyphen(self):
        result = normalize_prompt("turn-around time trend")
        assert "processing_time" in result

    def test_write_offs(self):
        result = normalize_prompt("write-offs by product type")
        assert "written_off" in result

    def test_write_off_no_hyphen(self):
        result = normalize_prompt("writeoff count for 2025")
        assert "written_off" in result

    def test_non_performing(self):
        result = normalize_prompt("non-performing asset analysis")
        assert "non_performing_asset" in result

    def test_emi_expanded(self):
        result = normalize_prompt("total emi collected this month")
        assert "installment_amount" in result

    def test_no_change_clean_prompt(self):
        prompt = "show disbursements by branch"
        assert normalize_prompt(prompt) == prompt

    def test_word_boundary_safety(self):
        # "static" should NOT trigger "tat" expansion
        result = normalize_prompt("show static data")
        assert "processing_time" not in result

    def test_multiple_expansions(self):
        result = normalize_prompt("npa rate and tat for bad loans")
        assert "non_performing_asset" in result
        assert "processing_time" in result
        assert "defaults" in result


def _make_nlu_with_entities(entity_values: list[str]):
    """Build a minimal NLUOutput with given entity values."""
    from backend.models.nlu import NLUOutput
    entities = [{"type": "object", "value": v} for v in entity_values]
    return NLUOutput(
        intent="summary",
        entities=entities,
        filters=[],
        confidence=0.9,
        ambiguities=[],
    )


class TestEntityGrounding:
    """10 tests for _ground_entities() — hallucination detection."""

    def test_known_table_passes(self):
        nlu = _make_nlu_with_entities(["leads"])
        assert _ground_entities(nlu) == []

    def test_known_metric_passes(self):
        nlu = _make_nlu_with_entities(["approved_amount"])
        assert _ground_entities(nlu) == []

    def test_unknown_entity_flagged(self):
        nlu = _make_nlu_with_entities(["xyz_table"])
        assert "xyz_table" in _ground_entities(nlu)

    def test_empty_entities_clean(self):
        nlu = _make_nlu_with_entities([])
        assert _ground_entities(nlu) == []

    def test_multiple_known_all_pass(self):
        nlu = _make_nlu_with_entities(["leads", "disbursements", "risk_score"])
        assert _ground_entities(nlu) == []

    def test_mix_known_unknown(self):
        nlu = _make_nlu_with_entities(["leads", "hallucinated_table"])
        unknown = _ground_entities(nlu)
        assert "hallucinated_table" in unknown
        assert "leads" not in unknown

    def test_case_insensitive_check(self):
        nlu = _make_nlu_with_entities(["Leads"])
        # "Leads" should be found (case-insensitive check)
        assert _ground_entities(nlu) == []

    def test_dimension_known(self):
        nlu = _make_nlu_with_entities(["product_type", "branch_id"])
        assert _ground_entities(nlu) == []

    def test_status_value_known(self):
        nlu = _make_nlu_with_entities(["disbursed", "rejected"])
        assert _ground_entities(nlu) == []

    def test_normalised_alias_known(self):
        nlu = _make_nlu_with_entities(["processing_time", "non_performing_asset"])
        assert _ground_entities(nlu) == []


@pytest.mark.asyncio
class TestNLUAgentFallbacks:
    """5 tests for NLUAgent fallback paths — no LLM calls needed."""

    async def test_empty_prompt_returns_fallback(self):
        state = make_state(prompt="")
        result = await NLUAgent().run(state)
        assert result.nlu is not None
        assert result.nlu.confidence == 0.0
        assert result.nlu.intent == "summary"
        assert "empty_prompt" in result.nlu.ambiguities

    async def test_whitespace_prompt_returns_fallback(self):
        state = make_state(prompt="   \t\n  ")
        result = await NLUAgent().run(state)
        assert result.nlu.confidence == 0.0
        assert "empty_prompt" in result.nlu.ambiguities

    async def test_llm_error_returns_fallback(self):
        state = make_state(prompt="show disbursements by branch")
        with patch("backend.agents.base.call_llm", side_effect=Exception("timeout")):
            result = await NLUAgent().run(state)
        assert result.nlu.confidence == 0.0
        assert any("llm_error" in a for a in result.nlu.ambiguities)

    async def test_pydantic_failure_returns_fallback(self):
        state = make_state(prompt="show leads")
        bad_response = {"intent": "INVALID_INTENT_NOT_IN_ENUM", "confidence": 999}
        with patch("backend.agents.base.call_llm", new_callable=AsyncMock) as mock_llm:
            from backend.services.llm import LLMResponse
            mock_llm.return_value = LLMResponse(
                text='{"intent": "INVALID_INTENT_NOT_IN_ENUM", "confidence": 999}',
                input_tokens=10,
                output_tokens=10,
            )
            result = await NLUAgent().run(state)
        # Either validation_error fallback or LLM call succeeds with intent coercion
        # The key assertion: nlu is always set (never None)
        assert result.nlu is not None

    async def test_low_confidence_adds_error(self):
        state = make_state(prompt="maybe show something")
        low_conf_response = {
            "intent": "summary",
            "entities": [],
            "filters": [],
            "group_by": [],
            "sort_by": None,
            "limit": None,
            "confidence": 0.3,
            "ambiguities": ["intent_unclear"],
            "preferred_widget": None,
            "sub_intent": None,
            "temporal": None,
        }
        with patch("backend.agents.base.call_llm", new_callable=AsyncMock) as mock_llm:
            from backend.services.llm import LLMResponse
            import json
            mock_llm.return_value = LLMResponse(
                text=json.dumps(low_conf_response),
                input_tokens=10,
                output_tokens=10,
            )
            result = await NLUAgent().run(state)
        assert result.nlu is not None
        assert result.nlu.confidence == 0.3
        low_conf_errors = [
            e for e in result.errors
            if isinstance(e, dict) and e.get("type") == "low_confidence"
        ]
        assert len(low_conf_errors) == 1


# ═════════════════════════════════════════════════════════════════════════════
# T01 — sql_sanitizer service
# ═════════════════════════════════════════════════════════════════════════════

class TestScanSql:
    """Tests for scan_sql(): banned-pattern detection."""

    def test_clean_select_passes(self):
        is_safe, violations = scan_sql("SELECT id, name FROM leads WHERE status = $1")
        assert is_safe
        assert violations == []

    def test_detects_drop(self):
        is_safe, violations = scan_sql("DROP TABLE leads")
        assert not is_safe
        assert any("DROP" in v for v in violations)

    def test_detects_delete(self):
        is_safe, violations = scan_sql("DELETE FROM leads WHERE id = $1")
        assert not is_safe
        assert any("DELETE" in v for v in violations)

    def test_detects_insert(self):
        is_safe, violations = scan_sql("INSERT INTO leads (name) VALUES ($1)")
        assert not is_safe
        assert any("INSERT" in v for v in violations)

    def test_detects_update(self):
        is_safe, violations = scan_sql("UPDATE leads SET status = $1")
        assert not is_safe
        assert any("UPDATE" in v for v in violations)

    def test_detects_create(self):
        is_safe, violations = scan_sql("CREATE TABLE hacked AS SELECT * FROM leads")
        assert not is_safe
        assert any("CREATE" in v for v in violations)

    def test_detects_truncate(self):
        is_safe, violations = scan_sql("TRUNCATE TABLE leads")
        assert not is_safe

    def test_detects_line_comment(self):
        is_safe, violations = scan_sql("SELECT * FROM leads -- injected comment")
        assert not is_safe
        assert any("comment" in v.lower() for v in violations)

    def test_detects_block_comment(self):
        is_safe, violations = scan_sql("SELECT * FROM leads /* injected */")
        assert not is_safe
        assert any("block comment" in v.lower() for v in violations)

    def test_detects_multi_statement(self):
        is_safe, violations = scan_sql("SELECT 1; DROP TABLE leads")
        assert not is_safe
        assert any(
            "multiple" in v.lower() or "statement" in v.lower()
            for v in violations
        )

    def test_detects_pg_catalog(self):
        is_safe, violations = scan_sql("SELECT * FROM pg_tables")
        assert not is_safe
        assert any("pg_" in v.lower() or "catalog" in v.lower() for v in violations)

    def test_detects_information_schema(self):
        is_safe, violations = scan_sql(
            "SELECT column_name FROM information_schema.columns"
        )
        assert not is_safe
        assert any("information_schema" in v.lower() for v in violations)

    def test_blocks_union_all(self):
        """UNION ALL is blocked to prevent SQL injection bypass."""
        sql = "SELECT id FROM leads UNION ALL SELECT id FROM lead_interactions"
        is_safe, violations = scan_sql(sql)
        assert not is_safe

    def test_detects_plain_union(self):
        """UNION SELECT (without ALL) is banned."""
        sql = "SELECT id FROM leads UNION SELECT id FROM lead_interactions"
        is_safe, violations = scan_sql(sql)
        assert not is_safe

    def test_multiple_violations_all_reported(self):
        """All matching patterns should appear in the violations list."""
        sql = "DROP TABLE leads; DELETE FROM risk_assessments"
        is_safe, violations = scan_sql(sql)
        assert not is_safe
        assert len(violations) >= 2


class TestValidateSqlStructure:
    """Tests for validate_sql_structure(): structural sanity checks."""

    def test_valid_select(self):
        is_valid, issues = validate_sql_structure("SELECT id FROM leads")
        assert is_valid
        assert issues == []

    def test_valid_with_cte(self):
        sql = "WITH cte AS (SELECT id FROM leads) SELECT * FROM cte"
        is_valid, issues = validate_sql_structure(sql)
        assert is_valid

    def test_empty_sql_rejected(self):
        is_valid, issues = validate_sql_structure("")
        assert not is_valid
        assert any("empty" in i.lower() for i in issues)

    def test_whitespace_only_rejected(self):
        is_valid, issues = validate_sql_structure("   \t\n  ")
        assert not is_valid

    def test_non_select_first_word_rejected(self):
        is_valid, issues = validate_sql_structure(
            "UPDATE leads SET status = 'active'"
        )
        assert not is_valid
        assert any("must start with" in i.lower() for i in issues)


class TestValidateParamCount:
    """Tests for validate_param_count(): $N placeholder verification."""

    def test_no_params_no_placeholders(self):
        ok, msg = validate_param_count("SELECT COUNT(*) FROM leads", [])
        assert ok
        assert "No parameters" in msg

    def test_correct_count(self):
        sql = "SELECT * FROM leads WHERE status = $1 AND assigned_to = $2"
        ok, _ = validate_param_count(sql, ["active", 5])
        assert ok

    def test_too_many_params(self):
        sql = "SELECT * FROM leads WHERE status = $1"
        ok, _ = validate_param_count(sql, ["active", "extra"])
        assert not ok

    def test_too_few_params(self):
        sql = "SELECT * FROM leads WHERE status = $1 AND id = $2"
        ok, _ = validate_param_count(sql, ["active"])
        assert not ok

    def test_no_placeholders_but_params_provided(self):
        ok, _ = validate_param_count("SELECT COUNT(*) FROM leads", ["orphan"])
        assert not ok


# ═════════════════════════════════════════════════════════════════════════════
# T02 — rbac service
# ═════════════════════════════════════════════════════════════════════════════

class TestCheckAccess:
    """Tests for check_access(): DB- and table-level permission enforcement."""

    def test_telecaller_allows_leads(self):
        user = make_user("telecaller")
        ok, reason = check_access(user, "leads", ["leads"])
        assert ok

    def test_telecaller_denies_operations(self):
        user = make_user("telecaller")
        ok, reason = check_access(user, "operations", ["loan_applications"])
        assert not ok
        assert "operations" in reason

    def test_telecaller_denies_risk(self):
        user = make_user("telecaller")
        ok, _ = check_access(user, "risk", ["risk_assessments"])
        assert not ok

    def test_telecaller_denies_audit(self):
        user = make_user("telecaller")
        ok, _ = check_access(user, "audit", ["users"])
        assert not ok

    def test_loan_officer_allows_operations(self):
        user = make_user("loan_officer", branch_id=1)
        ok, _ = check_access(
            user, "operations", ["loan_applications", "disbursements"]
        )
        assert ok

    def test_loan_officer_denies_audit(self):
        user = make_user("loan_officer", branch_id=1)
        ok, _ = check_access(user, "audit", ["conversations"])
        assert not ok

    def test_manager_allows_all_four_dbs(self):
        user = make_user("manager", branch_id=2)
        for db, tables in [
            ("leads", ["leads"]),
            ("operations", ["loan_applications"]),
            ("risk", ["risk_assessments"]),
            ("audit", ["conversations"]),
        ]:
            ok, _ = check_access(user, db, tables)
            assert ok, f"Manager should have access to {db}"

    def test_auditor_unrestricted_tables(self):
        """auditor has allowed_tables=None → any table in any DB passes."""
        user = make_user("auditor")
        ok, _ = check_access(user, "audit", ["users", "agent_steps", "security_events"])
        assert ok

    def test_admin_unrestricted_tables(self):
        user = make_user("admin")
        ok, _ = check_access(user, "risk", ["risk_assessments", "defaults", "portfolio_risk"])
        assert ok

    def test_unknown_role_denied(self):
        user = make_user("superuser")
        ok, reason = check_access(user, "leads", ["leads"])
        assert not ok
        assert "Unknown role" in reason

    def test_loan_officer_blocked_from_defaults_table(self):
        """loan_officer's allowed_tables for risk only includes risk_assessments."""
        user = make_user("loan_officer", branch_id=1)
        ok, reason = check_access(user, "risk", ["defaults"])
        assert not ok
        assert "defaults" in reason


class TestGetRowFilter:
    """Tests for get_row_filter(): row-level SQL filter clauses."""

    def test_telecaller_leads_filter_uses_user_id(self):
        user = make_user("telecaller", user_id=7)
        clause, params = get_row_filter(user, "leads")
        assert ":user_id" in clause
        assert params["user_id"] == 7

    def test_manager_operations_filter_uses_branch_id(self):
        user = make_user("manager", branch_id=2)
        clause, params = get_row_filter(user, "operations")
        assert "branch_id" in clause
        assert params["branch_id"] == 2

    def test_admin_has_no_row_filter(self):
        user = make_user("admin")
        clause, params = get_row_filter(user, "operations")
        assert clause == ""
        assert params == {}

    def test_auditor_has_no_row_filter(self):
        user = make_user("auditor")
        clause, params = get_row_filter(user, "risk")
        assert clause == ""
        assert params == {}

    def test_loan_officer_risk_no_subquery_filter(self):
        """Cross-DB subquery was removed; loan_officer risk filter is empty."""
        user = make_user("loan_officer", branch_id=3)
        clause, params = get_row_filter(user, "risk")
        assert clause == ""

    def test_telecaller_operations_no_filter(self):
        """Telecaller cannot access operations, but row filter is still empty for it."""
        user = make_user("telecaller", user_id=5)
        clause, _ = get_row_filter(user, "operations")
        assert clause == ""


# ═════════════════════════════════════════════════════════════════════════════
# T03 — a06_validator helpers + ValidatorAgent
# ═════════════════════════════════════════════════════════════════════════════

class TestExtractTables:
    """Tests for _extract_tables_from_sql()."""

    def test_simple_from(self):
        tables = _extract_tables_from_sql("SELECT * FROM leads")
        assert "leads" in tables

    def test_from_with_join(self):
        sql = (
            "SELECT * FROM loan_applications la "
            "LEFT JOIN disbursements d ON la.id = d.loan_id"
        )
        tables = _extract_tables_from_sql(sql)
        assert "loan_applications" in tables
        assert "disbursements" in tables

    def test_multiple_joins(self):
        sql = (
            "SELECT * FROM loan_applications "
            "JOIN risk_assessments r ON r.app_id = loan_applications.id "
            "JOIN disbursements d ON d.app_id = loan_applications.id"
        )
        tables = _extract_tables_from_sql(sql)
        assert len(tables) == 3

    def test_from_with_alias_still_captures_table(self):
        tables = _extract_tables_from_sql("SELECT * FROM leads l")
        assert "leads" in tables

    def test_empty_sql_returns_empty_list(self):
        assert _extract_tables_from_sql("") == []


class TestInjectRowFilter:
    """Tests for _inject_row_filter()."""

    def test_empty_filter_clause_is_noop(self):
        sql = "SELECT * FROM leads"
        new_sql, new_params, injected = _inject_row_filter(sql, [], "", {})
        assert new_sql == sql
        assert injected is False

    def test_no_existing_where_injects_new_where(self):
        sql = "SELECT * FROM leads"
        new_sql, new_params, injected = _inject_row_filter(
            sql, [], "assigned_to = :user_id", {"user_id": 7}
        )
        assert "WHERE" in new_sql
        assert "assigned_to = $1" in new_sql
        assert new_params == [7]
        assert injected is True

    def test_existing_where_appends_and(self):
        sql = "SELECT * FROM leads WHERE status = $1"
        new_sql, new_params, injected = _inject_row_filter(
            sql, ["active"], "assigned_to = :user_id", {"user_id": 7}
        )
        assert "AND assigned_to = $2" in new_sql
        assert new_params == ["active", 7]
        assert injected is True

    def test_filter_inserted_before_group_by(self):
        sql = (
            "SELECT branch_id, COUNT(*) AS cnt "
            "FROM loan_applications GROUP BY branch_id"
        )
        new_sql, _, injected = _inject_row_filter(
            sql, [], "branch_id = :branch_id", {"user_id": 1, "branch_id": 2}
        )
        assert injected is True
        upper = new_sql.upper()
        assert upper.find("WHERE") < upper.find("GROUP BY")

    def test_filter_inserted_before_order_by(self):
        sql = "SELECT id FROM leads ORDER BY created_at DESC"
        new_sql, _, injected = _inject_row_filter(
            sql, [], "assigned_to = :user_id", {"user_id": 5}
        )
        assert injected is True
        upper = new_sql.upper()
        assert upper.find("WHERE") < upper.find("ORDER BY")

    def test_duplicate_column_skips_injection(self):
        """If filter column is already in WHERE, injection is skipped."""
        sql = "SELECT * FROM loan_applications WHERE branch_id = $1 AND status = $2"
        params = [2, "active"]
        new_sql, new_params, injected = _inject_row_filter(
            sql, params, "branch_id = :branch_id", {"user_id": 1, "branch_id": 2}
        )
        assert injected is False
        assert new_sql == sql
        assert new_params == params

    def test_params_without_matching_placeholder_not_appended(self):
        """filter_params with extra keys should not pollute the params list."""
        sql = "SELECT * FROM leads"
        # filter_clause only uses :user_id, not :branch_id
        new_sql, new_params, _ = _inject_row_filter(
            sql, [], "assigned_to = :user_id", {"user_id": 7, "branch_id": None}
        )
        # Only user_id=7 should be appended; branch_id=None must not appear
        assert None not in new_params
        assert 7 in new_params
        assert len(new_params) == 1


class TestInjectLimit:
    """Tests for _inject_limit()."""

    def test_adds_limit_when_absent(self):
        new_sql = _inject_limit("SELECT * FROM leads", 10000)
        assert "LIMIT 10000" in new_sql

    def test_preserves_existing_limit(self):
        sql = "SELECT * FROM leads LIMIT 50"
        new_sql = _inject_limit(sql, 10000)
        assert "LIMIT 50" in new_sql
        assert new_sql.upper().count("LIMIT") == 1

    def test_case_insensitive_limit_detection(self):
        sql = "SELECT * FROM leads limit 25"
        new_sql = _inject_limit(sql, 10000)
        assert new_sql.upper().count("LIMIT") == 1


class TestValidatorAgent:
    """Tests for ValidatorAgent.run(): end-to-end security pipeline."""

    @pytest.fixture
    def agent(self):
        return ValidatorAgent()

    async def test_empty_queries_returns_empty(self, agent):
        state = make_state()
        state.generated_sql = []
        result = await agent.run(state)
        assert result.validated_sql == []
        assert result.errors == []

    async def test_drop_table_rejected(self, agent):
        state = make_state(user_role="admin")
        state.generated_sql = [make_generated_query(sql="DROP TABLE leads")]
        result = await agent.run(state)
        assert len(result.validated_sql) == 0
        assert len(result.errors) == 1
        assert result.errors[0]["agent"] == "validator"
        assert result.errors[0]["type"] == "security"

    async def test_delete_rejected(self, agent):
        state = make_state(user_role="admin")
        state.generated_sql = [
            make_generated_query(
                sql="DELETE FROM leads WHERE id = $1", params=[1]
            )
        ]
        result = await agent.run(state)
        assert len(result.validated_sql) == 0

    async def test_non_select_start_rejected(self, agent):
        state = make_state(user_role="admin")
        state.generated_sql = [
            make_generated_query(sql="UPDATE loan_applications SET status = 'active'")
        ]
        result = await agent.run(state)
        assert len(result.validated_sql) == 0

    async def test_admin_clean_select_passes_with_limit_injected(self, agent):
        state = make_state(user_role="admin")
        state.generated_sql = [
            make_generated_query(
                sql="SELECT COUNT(*) AS total FROM loan_applications"
            )
        ]
        result = await agent.run(state)
        assert len(result.validated_sql) == 1
        vq = result.validated_sql[0]
        assert "LIMIT" in vq.sql.upper()
        assert any("LIMIT" in note for note in vq.security_notes)

    async def test_existing_limit_not_doubled(self, agent):
        state = make_state(user_role="admin")
        state.generated_sql = [
            make_generated_query(sql="SELECT * FROM loan_applications LIMIT 50")
        ]
        result = await agent.run(state)
        assert len(result.validated_sql) == 1
        assert result.validated_sql[0].sql.upper().count("LIMIT") == 1

    async def test_telecaller_blocked_from_operations(self, agent):
        state = make_state(user_role="telecaller", user_id=1)
        state.generated_sql = [
            make_generated_query(
                db="operations",
                sql="SELECT COUNT(*) AS total FROM loan_applications",
            )
        ]
        result = await agent.run(state)
        assert len(result.validated_sql) == 0
        assert result.errors[0]["reason"].startswith("RBAC denied")

    async def test_manager_gets_branch_filter_injected(self, agent):
        state = make_state(user_role="manager", user_id=3, branch_id=2)
        state.generated_sql = [
            make_generated_query(
                db="operations",
                sql=(
                    "SELECT SUM(amount) AS total FROM disbursements "
                    "WHERE disbursed_at >= $1"
                ),
                params=["2025-01-01"],
                expected_columns=["total"],
            )
        ]
        result = await agent.run(state)
        assert len(result.validated_sql) == 1
        vq = result.validated_sql[0]
        assert "branch_id" in vq.sql.lower()
        assert 2 in vq.params

    async def test_param_count_mismatch_rejected(self, agent):
        state = make_state(user_role="admin")
        state.generated_sql = [
            make_generated_query(
                sql=(
                    "SELECT * FROM loan_applications "
                    "WHERE status = $1 AND id = $2"
                ),
                params=["active"],  # $2 has no corresponding param
            )
        ]
        result = await agent.run(state)
        assert len(result.validated_sql) == 0
        assert any("Param mismatch" in e["reason"] for e in result.errors)

    async def test_telecaller_on_leads_gets_assigned_to_filter(self, agent):
        state = make_state(user_role="telecaller", user_id=7)
        state.generated_sql = [
            make_generated_query(
                db="leads",
                sql="SELECT id FROM leads WHERE status = $1",
                params=["converted"],
                expected_columns=["id"],
            )
        ]
        result = await agent.run(state)
        assert len(result.validated_sql) == 1
        vq = result.validated_sql[0]
        assert "assigned_to" in vq.sql.lower()
        assert 7 in vq.params

    async def test_multiple_queries_partial_pass(self, agent):
        """One clean query + one banned query → only the clean one validates."""
        state = make_state(user_role="admin")
        state.generated_sql = [
            make_generated_query(
                subquery_id="sq1",
                sql="SELECT COUNT(*) AS total FROM loan_applications",
            ),
            make_generated_query(
                subquery_id="sq2",
                sql="DROP TABLE loan_applications",
            ),
        ]
        result = await agent.run(state)
        assert len(result.validated_sql) == 1
        assert result.validated_sql[0].subquery_id == "sq1"
        assert len(result.errors) == 1

    async def test_comment_injection_in_otherwise_valid_sql(self, agent):
        """SQL with a trailing line comment must be rejected."""
        state = make_state(user_role="admin")
        state.generated_sql = [
            make_generated_query(
                sql="SELECT * FROM loan_applications WHERE id = $1 -- bypass",
                params=[1],
            )
        ]
        result = await agent.run(state)
        assert len(result.validated_sql) == 0


# ═════════════════════════════════════════════════════════════════════════════
# T04 — a07_executor helpers
# ═════════════════════════════════════════════════════════════════════════════

class TestCoerceParam:
    """Tests for _coerce_param() and _coerce_params()."""

    def test_date_string_becomes_date_object(self):
        result = _coerce_param("2023-07-01")
        assert isinstance(result, date)
        assert result == date(2023, 7, 1)

    def test_datetime_string_becomes_datetime_object(self):
        result = _coerce_param("2023-07-01T12:30:00")
        assert isinstance(result, datetime)

    def test_non_date_string_unchanged(self):
        assert _coerce_param("hello-world") == "hello-world"

    def test_status_string_unchanged(self):
        assert _coerce_param("converted") == "converted"

    def test_integer_unchanged(self):
        assert _coerce_param(42) == 42

    def test_float_unchanged(self):
        assert _coerce_param(3.14) == 3.14

    def test_none_unchanged(self):
        assert _coerce_param(None) is None

    def test_coerce_params_mixed_list(self):
        params = ["2023-01-01", 42, "status", None]
        result = _coerce_params(params)
        assert isinstance(result[0], date)
        assert result[1] == 42
        assert result[2] == "status"
        assert result[3] is None


class TestSerializeValue:
    """Tests for _serialize_value()."""

    def test_decimal_becomes_float(self):
        result = _serialize_value(Decimal("123.456"))
        assert isinstance(result, float)
        assert abs(result - 123.456) < 0.001

    def test_datetime_becomes_iso_string(self):
        dt = datetime(2023, 7, 1, 12, 0, 0)
        result = _serialize_value(dt)
        assert isinstance(result, str)
        assert "2023-07-01" in result

    def test_date_becomes_iso_string(self):
        d = date(2023, 7, 1)
        assert _serialize_value(d) == "2023-07-01"

    def test_bytes_becomes_decoded_string(self):
        assert _serialize_value(b"hello") == "hello"

    def test_string_unchanged(self):
        assert _serialize_value("active") == "active"

    def test_int_unchanged(self):
        assert _serialize_value(42) == 42

    def test_none_unchanged(self):
        assert _serialize_value(None) is None


class TestGetDbUrl:
    """Tests for _get_db_url()."""

    def test_leads_returns_postgresql_url(self):
        url = _get_db_url("leads")
        assert url.startswith("postgresql://")
        assert "asyncpg" not in url

    def test_operations_returns_postgresql_url(self):
        url = _get_db_url("operations")
        assert url.startswith("postgresql://")

    def test_risk_url(self):
        url = _get_db_url("risk")
        assert url.startswith("postgresql://")

    def test_audit_url(self):
        url = _get_db_url("audit")
        assert url.startswith("postgresql://")

    def test_unknown_db_raises_value_error(self):
        with pytest.raises(ValueError, match="Unknown database"):
            _get_db_url("nonexistent_db")


# ═════════════════════════════════════════════════════════════════════════════
# T05 — a08_quality DataQualityAgent
# ═════════════════════════════════════════════════════════════════════════════

class TestDataQualityAgent:
    """Tests for DataQualityAgent.run(): null detection, imputation, grading."""

    @pytest.fixture
    def agent(self):
        return DataQualityAgent()

    # ── Empty / zero-row cases ────────────────────────────────────────────────

    async def test_empty_raw_results_yields_empty_quality(self, agent):
        state = make_state()
        state.raw_results = []
        result = await agent.run(state)
        assert result.quality_report.overall_quality == "empty"
        assert result.cleaned_data == []

    async def test_results_with_zero_rows_yields_empty_quality(self, agent):
        state = make_state()
        state.raw_results = [make_query_result(rows=[])]
        result = await agent.run(state)
        assert result.quality_report.overall_quality == "empty"

    # ── Null detection ────────────────────────────────────────────────────────

    async def test_null_count_and_percentage_computed(self, agent):
        rows = [
            {"amount": 100.0, "status": "active"},
            {"amount": None,  "status": "active"},
            {"amount": 200.0, "status": "pending"},
            {"amount": None,  "status": "active"},
            {"amount": 300.0, "status": "active"},
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)

        amount_q = next(
            cq for cq in result.quality_report.column_quality
            if cq.column == "amount"
        )
        assert amount_q.null_count == 2
        assert abs(amount_q.null_percentage - 40.0) < 0.01

    # ── Imputation ────────────────────────────────────────────────────────────

    async def test_numeric_imputation_when_null_pct_under_30(self, agent):
        """1 null in 5 rows (20%) → median imputation applied."""
        rows = [
            {"score": 10.0},
            {"score": 20.0},
            {"score": None},
            {"score": 40.0},
            {"score": 50.0},
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)

        col = next(
            cq for cq in result.quality_report.column_quality
            if cq.column == "score"
        )
        assert col.imputed is True
        assert col.impute_strategy == "median"
        # No nulls should remain in cleaned_data
        assert all(r["score"] is not None for r in result.cleaned_data)

    async def test_numeric_no_imputation_when_null_pct_at_or_above_30(self, agent):
        """3 nulls in 5 rows (60%) → NO imputation."""
        rows = [
            {"score": 10.0},
            {"score": None},
            {"score": None},
            {"score": 40.0},
            {"score": None},
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)

        col = next(
            cq for cq in result.quality_report.column_quality
            if cq.column == "score"
        )
        assert col.imputed is False

    async def test_string_mode_imputation(self, agent):
        """String column with 1 null in 5 rows → mode-fill."""
        rows = [
            {"status": "active"},
            {"status": "active"},
            {"status": None},
            {"status": "inactive"},
            {"status": "active"},
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)

        col = next(
            cq for cq in result.quality_report.column_quality
            if cq.column == "status"
        )
        assert col.imputed is True
        assert col.impute_strategy == "mode"
        assert all(r["status"] is not None for r in result.cleaned_data)

    # ── Outlier detection ─────────────────────────────────────────────────────

    async def test_iqr_outlier_detected(self, agent):
        """One extreme value should be flagged as an outlier."""
        rows = [
            {"score": 100.0},
            {"score": 110.0},
            {"score": 120.0},
            {"score": 115.0},
            {"score": 105.0},
            {"score": 9999.0},  # extreme outlier
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)

        col = next(
            cq for cq in result.quality_report.column_quality
            if cq.column == "score"
        )
        assert col.outlier_count > 0
        assert 9999.0 in col.outliers

    async def test_iqr_skipped_with_fewer_than_4_values(self, agent):
        """IQR requires ≥4 non-null values; 3 values → no outlier detection."""
        rows = [
            {"score": 100.0},
            {"score": 200.0},
            {"score": 9999.0},
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)

        col = next(
            cq for cq in result.quality_report.column_quality
            if cq.column == "score"
        )
        assert col.outlier_count == 0

    # ── Consistency checks ────────────────────────────────────────────────────

    async def test_negative_amount_triggers_error_and_removes_row(self, agent):
        rows = [
            {"amount": 5000.0,  "product": "personal"},
            {"amount": -100.0,  "product": "home"},     # negative → removed
            {"amount": 3000.0,  "product": "auto"},
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)

        assert result.quality_report.rows_removed == 1
        assert len(result.cleaned_data) == 2
        assert all(r["amount"] >= 0 for r in result.cleaned_data)

    async def test_all_negative_rows_produces_empty_quality(self, agent):
        rows = [{"amount": -100.0}, {"amount": -200.0}]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)
        assert result.quality_report.overall_quality == "empty"
        assert result.cleaned_data == []

    async def test_disbursed_greater_than_approved_is_warning_row_kept(self, agent):
        """Disbursed > approved → warning (not error), row is kept."""
        rows = [
            {"amount": 150_000.0, "approved_amount": 100_000.0},
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)
        assert len(result.cleaned_data) == 1
        issues = result.quality_report.consistency_issues
        assert any(ci.severity == "warning" for ci in issues)

    async def test_future_date_triggers_warning_row_kept(self, agent):
        future = date.today().replace(year=date.today().year + 2).isoformat()
        rows = [{"disbursed_at": future, "amount": 5_000.0}]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)
        assert len(result.cleaned_data) == 1
        issues = result.quality_report.consistency_issues
        assert any(ci.severity == "warning" for ci in issues)

    # ── Quality grades ────────────────────────────────────────────────────────

    async def test_grade_excellent_clean_data(self, agent):
        rows = [{"amount": float(i * 100), "status": "active"} for i in range(1, 6)]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)
        assert result.quality_report.overall_quality == "excellent"

    async def test_grade_good_moderate_nulls(self, agent):
        """
        amount: 1 null in 5 rows = 20% → avg_null = (20%+0%)/2 = 10%
        10% ≥ 5% → NOT excellent; 10% < 15% AND 0 errors → good.
        """
        rows = [
            {"amount": 100.0,  "status": "active"},
            {"amount": None,   "status": "pending"},
            {"amount": 300.0,  "status": "active"},
            {"amount": 400.0,  "status": "active"},
            {"amount": 500.0,  "status": "active"},
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)
        assert result.quality_report.overall_quality == "good"

    async def test_grade_fair_higher_nulls(self, agent):
        """
        score: 1 null in 5 rows = 20% → avg_null = 20%
        20% ≥ 15% → NOT good; 20% < 30% AND 0 errors → fair.
        """
        rows = [
            {"score": 10.0},
            {"score": 20.0},
            {"score": None},
            {"score": 40.0},
            {"score": 50.0},
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)
        assert result.quality_report.overall_quality == "fair"

    async def test_grade_poor_very_high_nulls(self, agent):
        """Three columns, all with ~75-100% nulls → avg ≈ 83% → poor."""
        rows = [
            {"amount": None, "status": None, "risk": None},
            {"amount": None, "status": None, "risk": None},
            {"amount": None, "status": None, "risk": None},
            {"amount": 100.0, "status": "active", "risk": None},
        ]
        state = make_state()
        state.raw_results = [make_query_result(rows=rows)]
        result = await agent.run(state)
        assert result.quality_report.overall_quality == "poor"

    # ── _subquery_id tagging ──────────────────────────────────────────────────

    async def test_subquery_id_tagged_on_merged_rows(self, agent):
        state = make_state()
        state.raw_results = [
            make_query_result(subquery_id="sq1", rows=[{"amount": 100.0}]),
            make_query_result(subquery_id="sq2", rows=[{"amount": 200.0}]),
        ]
        result = await agent.run(state)
        ids_present = {row["_subquery_id"] for row in result.cleaned_data}
        assert "sq1" in ids_present
        assert "sq2" in ids_present


# ═════════════════════════════════════════════════════════════════════════════
# T06 — a09_normalizer helpers + NormalizerAgent
# ═════════════════════════════════════════════════════════════════════════════

class TestSnakeToTitle:
    """Tests for _snake_to_title(): display label generation."""

    def test_strips_total_prefix(self):
        assert _snake_to_title("total_disbursed") == "Disbursed"

    def test_strips_avg_prefix(self):
        assert _snake_to_title("avg_risk_score") == "Risk Score"

    def test_strips_sum_prefix(self):
        assert _snake_to_title("sum_amount") == "Amount"

    def test_strips_count_prefix(self):
        assert _snake_to_title("count_leads") == "Leads"

    def test_no_prefix_title_case(self):
        assert _snake_to_title("branch_id") == "Branch Id"

    def test_single_word(self):
        assert _snake_to_title("status") == "Status"

    def test_prefix_only_word_not_stripped(self):
        """'total_' with nothing after → do not strip."""
        assert _snake_to_title("total_") == "total_".replace("_", " ").title()


class TestNormInferColumnType:
    """Tests for the normalizer's _infer_column_type() (priority: pct > currency > date > value)."""

    def test_approval_rate_is_percentage(self):
        assert _norm_infer_column_type("approval_rate", [85.0, 90.0]) == "percentage"

    def test_npa_pct_is_percentage(self):
        assert _norm_infer_column_type("npa_pct", [3.5]) == "percentage"

    def test_npa_percentage_is_percentage(self):
        assert _norm_infer_column_type("npa_percentage", [3.5]) == "percentage"

    def test_total_disbursed_is_currency(self):
        assert _norm_infer_column_type("total_disbursed", [100_000.0]) == "currency"

    def test_outstanding_amount_is_currency(self):
        assert _norm_infer_column_type("outstanding_amount", [50_000.0]) == "currency"

    def test_submitted_at_is_date(self):
        """Known date column with no currency/pct hints → date."""
        assert _norm_infer_column_type("submitted_at", ["2023-01-01"]) == "date"

    def test_snapshot_date_is_date(self):
        assert _norm_infer_column_type("snapshot_date", ["2023-01"]) == "date"

    def test_numeric_values_infer_number(self):
        assert _norm_infer_column_type("branch_count", [1, 2, 3, 4, 5]) == "number"

    def test_string_values_fallback_to_string(self):
        assert (
            _norm_infer_column_type("product_type", ["personal", "home", "auto"])
            == "string"
        )

    def test_empty_values_fallback_to_string(self):
        assert _norm_infer_column_type("unknown_col", []) == "string"

    def test_percentage_takes_priority_over_currency(self):
        """Column name contains both 'rate' and 'amount' → percentage wins."""
        assert _norm_infer_column_type("recovery_rate", [85.0]) == "percentage"


class TestNormalizerAgent:
    """Tests for NormalizerAgent.run(): merge, sort, metadata."""

    @pytest.fixture
    def agent(self):
        return NormalizerAgent()

    async def test_empty_cleaned_data_returns_empty(self, agent):
        state = make_state()
        state.cleaned_data = []
        result = await agent.run(state)
        assert result.normalized_data == []
        assert result.data_metadata.row_count == 0

    async def test_merge_none_strips_internal_tags(self, agent):
        state = make_state()
        state.cleaned_data = [
            {"branch_id": 1, "total": 100.0, "_subquery_id": "sq1"},
            {"branch_id": 2, "total": 200.0, "_subquery_id": "sq1"},
        ]
        state.query_plan = QueryExecutionPlan(subqueries=[], merge_strategy="none")
        result = await agent.run(state)
        for row in result.normalized_data:
            assert "_subquery_id" not in row

    async def test_merge_join_combines_subquery_columns(self, agent):
        """Two subqueries joined on branch_id should produce merged rows."""
        state = make_state()
        state.cleaned_data = [
            {"branch_id": 1, "total_disbursed": 100.0, "_subquery_id": "sq1"},
            {"branch_id": 2, "total_disbursed": 200.0, "_subquery_id": "sq1"},
            {"branch_id": 1, "npa_pct": 3.5,           "_subquery_id": "sq2"},
            {"branch_id": 2, "npa_pct": 5.2,           "_subquery_id": "sq2"},
        ]
        state.query_plan = QueryExecutionPlan(
            subqueries=[], merge_strategy="join", merge_key="branch_id"
        )
        result = await agent.run(state)
        for row in result.normalized_data:
            assert "total_disbursed" in row
            assert "npa_pct" in row

    async def test_merge_join_no_key_falls_back_to_concat(self, agent):
        state = make_state()
        state.cleaned_data = [
            {"branch_id": 1, "total": 100.0, "_subquery_id": "sq1"},
        ]
        state.query_plan = QueryExecutionPlan(
            subqueries=[], merge_strategy="join", merge_key=None
        )
        result = await agent.run(state)
        assert len(result.normalized_data) == 1
        assert "_subquery_id" not in result.normalized_data[0]

    async def test_group_by_column_forced_to_dimension(self, agent):
        state = make_state()
        state.cleaned_data = [
            {"branch_id": 1, "total_disbursed": 100_000.0, "_subquery_id": "sq1"},
            {"branch_id": 2, "total_disbursed": 200_000.0, "_subquery_id": "sq1"},
        ]
        state.enriched_context = make_enriched_context(
            intent="ranking", group_by=["branch_id"]
        )
        result = await agent.run(state)
        branch_col = next(
            cm for cm in result.data_metadata.columns if cm.name == "branch_id"
        )
        assert branch_col.is_dimension is True
        assert branch_col.is_metric is False

    async def test_trend_intent_sorts_asc_by_time_column(self, agent):
        state = make_state()
        state.cleaned_data = [
            {"month": "2025-03-01", "total_disbursed": 300.0, "_subquery_id": "sq1"},
            {"month": "2025-01-01", "total_disbursed": 100.0, "_subquery_id": "sq1"},
            {"month": "2025-02-01", "total_disbursed": 200.0, "_subquery_id": "sq1"},
        ]
        state.enriched_context = make_enriched_context(intent="trend")
        result = await agent.run(state)
        months = [r["month"] for r in result.normalized_data]
        assert months == sorted(months)

    async def test_ranking_intent_sorts_desc_by_primary_metric(self, agent):
        state = make_state()
        state.cleaned_data = [
            {"branch_id": "1", "total_disbursed": 100_000.0, "_subquery_id": "sq1"},
            {"branch_id": "3", "total_disbursed": 300_000.0, "_subquery_id": "sq1"},
            {"branch_id": "2", "total_disbursed": 200_000.0, "_subquery_id": "sq1"},
        ]
        state.enriched_context = make_enriched_context(intent="ranking")
        result = await agent.run(state)
        amounts = [r["total_disbursed"] for r in result.normalized_data]
        assert amounts == sorted(amounts, reverse=True)

    async def test_comparison_intent_sorts_asc_by_dimension(self, agent):
        state = make_state()
        state.cleaned_data = [
            {"product_type": "personal", "total_disbursed": 200.0, "_subquery_id": "sq1"},
            {"product_type": "auto",     "total_disbursed": 100.0, "_subquery_id": "sq1"},
            {"product_type": "home",     "total_disbursed": 300.0, "_subquery_id": "sq1"},
        ]
        state.enriched_context = make_enriched_context(intent="comparison")
        result = await agent.run(state)
        types = [r["product_type"] for r in result.normalized_data]
        assert types == sorted(types)

    async def test_currency_column_format_hint(self, agent):
        state = make_state()
        state.cleaned_data = [
            {"total_disbursed": 100_000.0, "_subquery_id": "sq1"},
        ]
        result = await agent.run(state)
        col = next(
            cm for cm in result.data_metadata.columns
            if cm.name == "total_disbursed"
        )
        assert col.type == "currency"
        assert col.format == "#,##0.00"

    async def test_percentage_column_format_hint(self, agent):
        state = make_state()
        state.cleaned_data = [
            {"approval_rate": 85.5, "_subquery_id": "sq1"},
        ]
        result = await agent.run(state)
        col = next(
            cm for cm in result.data_metadata.columns
            if cm.name == "approval_rate"
        )
        assert col.type == "percentage"
        assert col.format == "0.0%"

    async def test_primary_metric_and_dimension_identified(self, agent):
        state = make_state()
        state.cleaned_data = [
            {"branch_id": "1", "total_disbursed": 100_000.0, "_subquery_id": "sq1"},
        ]
        state.enriched_context = make_enriched_context(
            intent="ranking", group_by=["branch_id"]
        )
        result = await agent.run(state)
        assert result.data_metadata.primary_metric == "total_disbursed"
        assert result.data_metadata.primary_dimension == "branch_id"

    async def test_group_by_overrides_alphabetical_primary_dimension(self, agent):
        """Bar charts must use GROUP BY column, not first string col alphabetically."""
        state = make_state()
        state.cleaned_data = [
            {
                "product_type": "personal_loan",
                "rejection_reason": "Poor Credit History",
                "count": 20,
                "_subquery_id": "sq1",
            },
            {
                "product_type": "personal_loan",
                "rejection_reason": "Insufficient Income",
                "count": 19,
                "_subquery_id": "sq1",
            },
        ]
        state.enriched_context = make_enriched_context(
            intent="ranking",
            group_by=["rejection_reason"],
        )
        result = await agent.run(state)
        assert result.data_metadata.primary_dimension == "rejection_reason"

    async def test_query_plan_group_by_used_when_context_group_by_missing(self, agent):
        """If context misses group_by, query_plan group_by should drive chart categories."""
        state = make_state()
        state.cleaned_data = [
            {
                "product_type": "personal_loan",
                "rejection_reason": "Poor Credit History",
                "count": 20,
                "_subquery_id": "sq1",
            },
            {
                "product_type": "personal_loan",
                "rejection_reason": "Insufficient Income",
                "count": 19,
                "_subquery_id": "sq1",
            },
        ]
        state.enriched_context = make_enriched_context(
            intent="ranking",
            group_by=[],
        )
        state.query_plan = QueryExecutionPlan(
            subqueries=[
                SubquerySpec(
                    id="sq1",
                    db="operations",
                    tables=["loan_applications"],
                    intent="ranking",
                    metrics=["count"],
                    filters=[],
                    group_by=["rejection_reason"],
                )
            ],
            merge_strategy="none",
            merge_key=None,
            total_estimated_cost="low",
        )
        result = await agent.run(state)
        assert result.data_metadata.primary_dimension == "rejection_reason"


# ═════════════════════════════════════════════════════════════════════════════
# T07 — a10_insight helpers + InsightAgent
# ═════════════════════════════════════════════════════════════════════════════

class TestComputeColumnStats:
    """Tests for _compute_column_stats(): per-metric statistics."""

    def test_empty_rows_returns_empty_dict(self):
        assert _compute_column_stats([], "amount") == {}

    def test_column_not_in_rows_returns_empty_dict(self):
        assert _compute_column_stats([{"other": 1.0}], "amount") == {}

    def test_single_value_no_trend(self):
        stats = _compute_column_stats([{"v": 100.0}], "v")
        assert stats["min"] == 100.0
        assert stats["max"] == 100.0
        assert stats["mean"] == 100.0
        assert "trend" not in stats

    def test_increasing_trend_detected(self):
        rows = [{"v": float(i)} for i in range(1, 11)]  # 1..10
        stats = _compute_column_stats(rows, "v")
        assert stats["trend"] == "increasing"
        assert stats.get("change_pct", 0) > 0

    def test_decreasing_trend_detected(self):
        rows = [{"v": float(i)} for i in range(10, 0, -1)]  # 10..1
        stats = _compute_column_stats(rows, "v")
        assert stats["trend"] == "decreasing"
        assert stats.get("change_pct", 0) < 0

    def test_stable_trend_detected(self):
        rows = [{"v": 100.0}, {"v": 101.0}, {"v": 99.0}, {"v": 100.0}]
        stats = _compute_column_stats(rows, "v")
        assert stats["trend"] == "stable"

    def test_zero_first_half_mean_omits_change_pct(self):
        """When first-half mean == 0.0, change_pct must NOT be set (avoid ZeroDivisionError)."""
        rows = [{"v": 0.0}, {"v": 0.0}, {"v": 10.0}, {"v": 20.0}]
        stats = _compute_column_stats(rows, "v")
        assert "change_pct" not in stats

    def test_booleans_excluded_from_stats(self):
        """True/False values should not be treated as numeric."""
        rows = [{"flag": True}, {"flag": False}, {"flag": True}]
        stats = _compute_column_stats(rows, "flag")
        assert stats == {}


class TestBuildDataSummary:
    """Tests for _build_data_summary(): compact LLM context string."""

    def test_empty_rows_returns_empty_marker(self):
        result = _build_data_summary([], None)
        assert "EMPTY" in result

    def test_small_dataset_shows_all_data(self):
        rows = [{"branch_id": i, "amount": float(i * 100)} for i in range(1, 6)]
        result = _build_data_summary(rows, None)
        assert "All data:" in result

    def test_large_dataset_shows_samples(self):
        rows = [{"branch_id": i, "amount": float(i * 100)} for i in range(1, 8)]
        result = _build_data_summary(rows, None)
        assert "First 3 rows:" in result
        assert "Last 2 rows:" in result

    def test_summary_includes_row_and_column_counts(self):
        rows = [{"a": 1, "b": 2}, {"a": 3, "b": 4}]
        result = _build_data_summary(rows, None)
        assert "2 rows" in result
        assert "2 columns" in result


class TestInsightAgent:
    """Tests for InsightAgent.run(): LLM insight generation + fallbacks."""

    @pytest.fixture
    def agent(self):
        return InsightAgent()

    # ── Empty data guard ──────────────────────────────────────────────────────

    async def test_empty_normalized_data_returns_no_data_insight(self, agent):
        state = make_state()
        state.normalized_data = []
        result = await agent.run(state)
        assert len(result.insights) == 1
        assert result.insights[0].title == "No Data Available"
        assert result.insights[0].severity == "neutral"

    async def test_empty_data_insight_does_not_call_llm(self, agent):
        """LLM must NOT be invoked when data is empty."""
        state = make_state()
        state.normalized_data = []
        with patch("backend.agents.base.call_llm", new=AsyncMock()) as mock_llm:
            await agent.run(state)
            mock_llm.assert_not_called()

    # ── Fallback insights ─────────────────────────────────────────────────────

    def test_fallback_empty_rows_returns_no_data_card(self, agent):
        insights = agent._generate_fallback_insights([], None)
        assert len(insights) == 1
        assert insights[0].title == "No Data Available"

    def test_fallback_with_metadata_produces_two_insights(self, agent):
        rows = [{"total_disbursed": float(i * 100)} for i in range(1, 11)]
        metadata = DataMetadata(
            columns=[
                ColumnMeta(
                    name="total_disbursed",
                    display_label="Total Disbursed",
                    type="currency",
                    is_metric=True,
                )
            ],
            row_count=10,
            primary_metric="total_disbursed",
        )
        insights = agent._generate_fallback_insights(rows, metadata)
        assert len(insights) == 2
        assert "10" in insights[0].title

    def test_fallback_without_metadata_produces_one_insight(self, agent):
        rows = [{"amount": float(i * 100)} for i in range(1, 4)]
        insights = agent._generate_fallback_insights(rows, None)
        assert len(insights) == 1
        assert "3" in insights[0].title

    def test_fallback_increasing_metric_has_positive_severity(self, agent):
        rows = [{"amount": float(i * 100)} for i in range(1, 11)]
        metadata = DataMetadata(
            columns=[
                ColumnMeta(name="amount", display_label="Amount", type="currency", is_metric=True)
            ],
            row_count=10,
            primary_metric="amount",
        )
        insights = agent._generate_fallback_insights(rows, metadata)
        metric_insight = next(i for i in insights if i.metric == "amount")
        assert metric_insight.severity == "positive"
        assert metric_insight.delta_direction == "up"

    def test_fallback_decreasing_metric_has_negative_severity(self, agent):
        rows = [{"amount": float(i * 100)} for i in range(10, 0, -1)]
        metadata = DataMetadata(
            columns=[
                ColumnMeta(name="amount", display_label="Amount", type="currency", is_metric=True)
            ],
            row_count=10,
            primary_metric="amount",
        )
        insights = agent._generate_fallback_insights(rows, metadata)
        metric_insight = next(i for i in insights if i.metric == "amount")
        assert metric_insight.severity == "negative"
        assert metric_insight.delta_direction == "down"

    # ── LLM response parsing ─────────────────────────────────────────────────

    async def test_llm_json_array_parsed_correctly(self, agent):
        cards = [
            {"title": "Branch 1 Leads", "body": "Branch 1 highest.", "severity": "positive"},
            {"title": "NPA Rising",      "body": "NPA up 2%.",         "severity": "warning"},
        ]
        mock_resp = LLMResponse(text=json.dumps(cards), input_tokens=200, output_tokens=100)
        state = make_state()
        state.normalized_data = [{"branch_id": 1, "total_disbursed": 100_000.0}]

        with patch("backend.agents.base.call_llm", new=AsyncMock(return_value=mock_resp)):
            result = await agent.run(state)

        assert len(result.insights) == 2
        assert result.insights[0].title == "Branch 1 Leads"

    async def test_llm_json_object_with_insights_key_parsed(self, agent):
        """LLM returns {"insights": [...]} — the wrapper object is unwrapped."""
        cards = [{"title": "T", "body": "B.", "severity": "neutral"}]
        mock_resp = LLMResponse(
            text=json.dumps({"insights": cards}),
            input_tokens=100,
            output_tokens=50,
        )
        state = make_state()
        state.normalized_data = [{"amount": 1_000.0}]

        with patch("backend.agents.base.call_llm", new=AsyncMock(return_value=mock_resp)):
            result = await agent.run(state)

        assert len(result.insights) == 1
        assert result.insights[0].title == "T"

    async def test_llm_json_object_with_cards_key_parsed(self, agent):
        """LLM returns {"cards": [...]} — the wrapper object is unwrapped."""
        cards = [{"title": "C", "body": "B.", "severity": "neutral"}]
        mock_resp = LLMResponse(
            text=json.dumps({"cards": cards}),
            input_tokens=100,
            output_tokens=50,
        )
        state = make_state()
        state.normalized_data = [{"amount": 1_000.0}]

        with patch("backend.agents.base.call_llm", new=AsyncMock(return_value=mock_resp)):
            result = await agent.run(state)

        assert result.insights[0].title == "C"

    async def test_insights_capped_at_four(self, agent):
        """When LLM returns 6 cards, only the first 4 are kept."""
        cards = [
            {"title": f"Insight {i}", "body": "Body.", "severity": "neutral"}
            for i in range(6)
        ]
        mock_resp = LLMResponse(text=json.dumps(cards), input_tokens=300, output_tokens=200)
        state = make_state()
        state.normalized_data = [{"amount": 1_000.0}]

        with patch("backend.agents.base.call_llm", new=AsyncMock(return_value=mock_resp)):
            result = await agent.run(state)

        assert len(result.insights) == 4

    async def test_llm_failure_triggers_fallback_insights(self, agent):
        state = make_state()
        state.normalized_data = [{"branch_id": 1, "total_disbursed": 100_000.0}]

        with patch(
            "backend.agents.base.call_llm",
            new=AsyncMock(side_effect=LLMError("API unavailable")),
        ):
            result = await agent.run(state)

        assert len(result.insights) >= 1
        assert any("Records Found" in i.title for i in result.insights)

    async def test_invalid_json_from_llm_triggers_fallback(self, agent):
        """Malformed LLM JSON → LLMError → fallback insights."""
        mock_resp = LLMResponse(
            text="This is not valid JSON {{{",
            input_tokens=50,
            output_tokens=20,
        )
        state = make_state()
        state.normalized_data = [{"amount": 1_000.0}]

        with patch("backend.agents.base.call_llm", new=AsyncMock(return_value=mock_resp)):
            result = await agent.run(state)

        assert len(result.insights) >= 1

    async def test_token_usage_accumulated_in_state(self, agent):
        mock_resp = LLMResponse(
            text='[{"title": "T", "body": "B.", "severity": "neutral"}]',
            input_tokens=150,
            output_tokens=75,
        )
        state = make_state()
        state.normalized_data = [{"amount": 1_000.0}]
        state.total_tokens = 0

        with patch("backend.agents.base.call_llm", new=AsyncMock(return_value=mock_resp)):
            result = await agent.run(state)

        assert result.total_tokens == 150 + 75


# ═════════════════════════════════════════════════════════════════════════════
# T08 — widget_preference + Agent 11 user-requested visualization
# ═════════════════════════════════════════════════════════════════════════════


class TestWidgetPreference:
    def test_normalize_canonical(self):
        assert normalize_widget_type("bar_chart") == "bar_chart"
        assert normalize_widget_type("Bar_Chart") == "bar_chart"

    def test_normalize_alias(self):
        assert normalize_widget_type("pie") == "pie_chart"

    def test_normalize_invalid(self):
        assert normalize_widget_type("histogram") is None
        assert normalize_widget_type(None) is None

    def test_infer_bar_chart_phrase(self):
        assert infer_widget_from_prompt("Show totals in a bar chart") == "bar_chart"

    def test_infer_stacked_before_bar(self):
        assert infer_widget_from_prompt("stacked bar of sales") == "stacked_bar"

    def test_resolve_nlu_field_wins(self):
        assert resolve_preferred_widget("bar_chart", "pie chart please") == "bar_chart"

    def test_resolve_falls_through_to_prompt(self):
        assert resolve_preferred_widget(None, "as a line chart") == "line_chart"


class TestWidgetSelectorUserPreference:
    @pytest.mark.asyncio
    async def test_bar_chart_preferred_over_distribution_pie_rule(self):
        """Explicit bar request must beat distribution+small-N → pie mapping."""
        agent = WidgetSelectorAgent()
        state = make_state(prompt="count by type in a bar chart")
        state.enriched_context = EnrichedContext(
            resolved_intent="distribution",
            resolved_entities=[],
            resolved_filters=[],
            resolved_preferred_widget="bar_chart",
        )
        dim = ColumnMeta(
            name="product_type",
            display_label="Type",
            type="string",
            is_dimension=True,
        )
        met = ColumnMeta(
            name="total",
            display_label="Total",
            type="number",
            is_metric=True,
        )
        state.data_metadata = DataMetadata(
            columns=[dim, met],
            row_count=5,
            primary_metric="total",
            primary_dimension="product_type",
            time_column=None,
        )
        state.normalized_data = [{"product_type": "a", "total": 1}] * 5

        out = await agent.run(state)
        assert out.widget_spec is not None
        assert out.widget_spec.type == "bar_chart"

    @pytest.mark.asyncio
    async def test_prompt_phrase_when_context_left_widget_unset(self):
        agent = WidgetSelectorAgent()
        state = make_state(prompt="Show breakdown as a bar chart")
        state.enriched_context = make_enriched_context(intent="distribution")
        state.data_metadata = DataMetadata(
            columns=[
                ColumnMeta(
                    name="x",
                    display_label="X",
                    type="string",
                    is_dimension=True,
                ),
                ColumnMeta(
                    name="y",
                    display_label="Y",
                    type="number",
                    is_metric=True,
                ),
            ],
            row_count=3,
            primary_metric="y",
            primary_dimension="x",
            time_column=None,
        )
        state.normalized_data = [{"x": "a", "y": 1}, {"x": "b", "y": 2}, {"x": "c", "y": 3}]

        out = await agent.run(state)
        assert out.widget_spec.type == "bar_chart"

    @pytest.mark.asyncio
    async def test_no_preference_uses_rule_based_pie_for_small_distribution(self):
        agent = WidgetSelectorAgent()
        state = make_state(prompt="count by product type")
        state.enriched_context = make_enriched_context(intent="distribution")
        state.data_metadata = DataMetadata(
            columns=[
                ColumnMeta(
                    name="product_type",
                    display_label="Type",
                    type="string",
                    is_dimension=True,
                ),
                ColumnMeta(
                    name="total",
                    display_label="Total",
                    type="number",
                    is_metric=True,
                ),
            ],
            row_count=5,
            primary_metric="total",
            primary_dimension="product_type",
            time_column=None,
        )
        state.normalized_data = [{"product_type": f"t{i}", "total": i} for i in range(5)]

        out = await agent.run(state)
        assert out.widget_spec.type == "pie_chart"


# ─── T09: Context pronoun entity merge (a02) ─────────────────────────────────


class TestContextPronounEntityMerge:
    """_merge_pronouns_entities_from_history unions audit entities across turns."""

    def test_merges_when_prompt_has_pronoun_and_nlu_has_entities(self):
        from backend.agents.a02_context import _merge_pronouns_entities_from_history

        rules: list[str] = []
        history = [
            {
                "turn_number": 2,
                "entities": [{"type": "dimension", "value": "loan_applications"}],
            }
        ]
        current = [{"type": "metric", "value": "risk_score"}]
        out = _merge_pronouns_entities_from_history(
            current,
            history,
            "Show performance for these auto loans",
            rules,
        )
        vals = {e.get("value") for e in out}
        assert "loan_applications" in vals
        assert "risk_score" in vals
        assert any(r.startswith("history_entity_merge_turns_") for r in rules)

    def test_merges_on_llm_followup_chip_without_pronoun(self):
        from backend.agents.a02_context import _merge_pronouns_entities_from_history

        rules: list[str] = []
        history = [
            {
                "turn_number": 1,
                "entities": [{"type": "dimension", "value": "loan_applications"}],
            },
        ]
        current = [{"type": "metric", "value": "npa"}]
        out = _merge_pronouns_entities_from_history(
            current,
            history,
            "Would you like to see portfolio risk metrics next?",
            rules,
        )
        vals = {e.get("value") for e in out}
        assert "loan_applications" in vals
        assert "npa" in vals
        assert any(r.startswith("history_entity_merge_turns_") for r in rules)

    def test_merges_when_chip_phrase_not_at_string_start(self):
        from backend.agents.a02_context import _merge_pronouns_entities_from_history

        rules: list[str] = []
        history = [
            {"turn_number": 1, "entities": [{"value": "loan_applications"}]},
        ]
        out = _merge_pronouns_entities_from_history(
            [{"value": "defaults"}],
            history,
            "Sure — would you like to see default trends?",
            rules,
        )
        vals = {e.get("value") for e in out}
        assert "loan_applications" in vals
        assert "defaults" in vals

    def test_merges_entities_from_multiple_history_turns(self):
        from backend.agents.a02_context import _merge_pronouns_entities_from_history

        rules: list[str] = []
        history = [
            {
                "turn_number": 2,
                "entities": [{"type": "dimension", "value": "product_type"}],
            },
            {
                "turn_number": 1,
                "entities": [{"type": "dimension", "value": "loan_applications"}],
            },
        ]
        current = [{"type": "metric", "value": "processing_time"}]
        out = _merge_pronouns_entities_from_history(
            current,
            history,
            "breakdown for these loans",
            rules,
        )
        vals = {e.get("value") for e in out}
        assert "product_type" in vals
        assert "loan_applications" in vals
        assert "processing_time" in vals
        assert any("history_entity_merge_turns_2_1" in r for r in rules)

    def test_no_merge_for_unrelated_query(self):
        from backend.agents.a02_context import _merge_pronouns_entities_from_history

        rules: list[str] = []
        history = [
            {"turn_number": 1, "entities": [{"type": "dimension", "value": "leads"}]},
        ]
        current = [{"type": "metric", "value": "risk_score"}]
        out = _merge_pronouns_entities_from_history(
            current,
            history,
            "Show risk score by branch",
            rules,
        )
        assert len(out) == 1
        assert out[0].get("value") == "risk_score"
        assert not rules


# T10 — a12_data_mapper percentage formatting edge cases
class TestDataMapperPercentageFormatting:
    def test_rate_column_scales_fraction_to_percent(self):
        assert _mapper_format_percentage(0.358, "conversion_rate") == "35.8%"

    def test_explicit_percentage_column_keeps_value(self):
        assert _mapper_format_percentage(8.7, "npa_percentage") == "8.7%"

    def test_pct_column_keeps_fractional_percent_values(self):
        assert _mapper_format_percentage(0.4, "share_pct") == "0.4%"


# ═════════════════════════════════════════════════════════════════════════════
# T11 — Schema Shortlist (schema_shortlist.py)
# ═════════════════════════════════════════════════════════════════════════════

from backend.services.schema_shortlist import shortlist_tables, ScoredTable, _levenshtein
from backend.services.plan_validator import (
    validate_columns_exist,
    validate_plan_completeness,
    ColumnIssue,
    PlanIssue,
)

_MOCK_SCHEMAS = {
    "leads": {
        "leads": TableSchema(db="leads", table="leads", columns=[
            {"name": "id", "type": "integer"},
            {"name": "lead_id", "type": "varchar"},
            {"name": "status", "type": "varchar"},
            {"name": "assigned_to", "type": "integer"},
            {"name": "branch_id", "type": "integer"},
            {"name": "source", "type": "varchar"},
            {"name": "product_type", "type": "varchar"},
            {"name": "created_at", "type": "timestamp"},
        ], row_estimate=500),
        "lead_interactions": TableSchema(db="leads", table="lead_interactions", columns=[
            {"name": "id", "type": "integer"},
            {"name": "lead_id", "type": "varchar"},
            {"name": "agent_id", "type": "integer"},
            {"name": "type", "type": "varchar"},
            {"name": "duration_seconds", "type": "integer"},
            {"name": "created_at", "type": "timestamp"},
        ], row_estimate=1700),
    },
    "operations": {
        "loan_applications": TableSchema(db="operations", table="loan_applications", columns=[
            {"name": "id", "type": "integer"},
            {"name": "application_id", "type": "varchar"},
            {"name": "lead_id", "type": "varchar"},
            {"name": "status", "type": "varchar"},
            {"name": "approved_amount", "type": "numeric"},
            {"name": "requested_amount", "type": "numeric"},
            {"name": "product_type", "type": "varchar"},
            {"name": "branch_id", "type": "integer"},
            {"name": "officer_id", "type": "integer"},
            {"name": "submitted_at", "type": "timestamp"},
        ], row_estimate=300),
        "disbursements": TableSchema(db="operations", table="disbursements", columns=[
            {"name": "id", "type": "integer"},
            {"name": "application_id", "type": "varchar"},
            {"name": "amount", "type": "numeric"},
            {"name": "disbursed_at", "type": "timestamp"},
            {"name": "method", "type": "varchar"},
            {"name": "branch_id", "type": "integer"},
            {"name": "officer_id", "type": "integer"},
        ], row_estimate=200),
        "operations_metrics": TableSchema(db="operations", table="operations_metrics", columns=[
            {"name": "id", "type": "integer"},
            {"name": "month", "type": "date"},
            {"name": "branch_id", "type": "integer"},
            {"name": "product_type", "type": "varchar"},
            {"name": "total_disbursed", "type": "numeric"},
        ], row_estimate=300),
    },
    "risk": {
        "risk_assessments": TableSchema(db="risk", table="risk_assessments", columns=[
            {"name": "id", "type": "integer"},
            {"name": "application_id", "type": "varchar"},
            {"name": "risk_score", "type": "numeric"},
            {"name": "credit_score", "type": "integer"},
            {"name": "risk_category", "type": "varchar"},
            {"name": "debt_to_income", "type": "numeric"},
            {"name": "assessment_date", "type": "timestamp"},
        ], row_estimate=300),
        "defaults": TableSchema(db="risk", table="defaults", columns=[
            {"name": "id", "type": "integer"},
            {"name": "application_id", "type": "varchar"},
            {"name": "default_date", "type": "date"},
            {"name": "outstanding", "type": "numeric"},
            {"name": "status", "type": "varchar"},
            {"name": "branch_id", "type": "integer"},
            {"name": "days_overdue", "type": "integer"},
        ], row_estimate=20),
        "portfolio_risk": TableSchema(db="risk", table="portfolio_risk", columns=[
            {"name": "id", "type": "integer"},
            {"name": "snapshot_date", "type": "date"},
            {"name": "branch_id", "type": "integer"},
            {"name": "product_type", "type": "varchar"},
            {"name": "npa_percentage", "type": "numeric"},
            {"name": "total_exposure", "type": "numeric"},
        ], row_estimate=300),
    },
    "audit": {
        "users": TableSchema(db="audit", table="users", columns=[
            {"name": "id", "type": "integer"},
            {"name": "username", "type": "varchar"},
            {"name": "role", "type": "varchar"},
            {"name": "branch_id", "type": "integer"},
        ], row_estimate=5),
        "conversations": TableSchema(db="audit", table="conversations", columns=[
            {"name": "id", "type": "integer"},
            {"name": "session_id", "type": "varchar"},
            {"name": "user_id", "type": "integer"},
            {"name": "intent", "type": "varchar"},
        ], row_estimate=50),
    },
}

_MOCK_SAMPLES = {
    "leads": {
        "leads": {
            "status": ["new", "contacted", "qualified", "converted", "rejected"],
            "source": ["website", "referral", "walk_in", "partner", "social_media"],
        },
    },
    "operations": {
        "loan_applications": {
            "status": ["disbursed", "rejected", "submitted", "under_review"],
            "product_type": ["personal", "home", "business", "auto", "education"],
        },
        "disbursements": {
            "method": ["bank_transfer", "cheque", "upi"],
        },
    },
    "risk": {
        "risk_assessments": {
            "risk_category": ["very_high", "high", "medium", "low"],
        },
    },
    "audit": {},
}


def _shortlist(entities, role="admin", top_k=5, intent="summary"):
    """Run shortlist_tables with mocked discovery data."""
    with (
        patch("backend.services.schema_shortlist.get_discovered_schemas", return_value=_MOCK_SCHEMAS),
        patch("backend.services.schema_shortlist.get_discovered_sample_values", return_value=_MOCK_SAMPLES),
    ):
        return shortlist_tables(entities, intent, role, top_k=top_k)


class TestSchemaShortlist:
    """T11: Deterministic table shortlist scoring."""

    def test_exact_table_match_leads(self):
        out = _shortlist([{"type": "object", "value": "leads"}])
        assert out[0].db == "leads"
        assert out[0].table == "leads"
        assert out[0].score >= 3.0

    def test_exact_column_match_approved_amount(self):
        out = _shortlist([{"type": "metric", "value": "approved_amount"}])
        top = out[0]
        assert top.db == "operations"
        assert top.table == "loan_applications"
        assert top.score >= 2.0

    def test_levenshtein_typo_disbursments(self):
        out = _shortlist([{"type": "object", "value": "disbursments"}])
        assert any(s.table == "disbursements" for s in out)

    def test_sample_value_match_personal(self):
        out = _shortlist([{"type": "dimension", "value": "personal"}])
        tables = {s.table for s in out}
        assert "loan_applications" in tables

    def test_rbac_telecaller_operations_blocked(self):
        out = _shortlist([{"type": "object", "value": "loan_applications"}], role="telecaller")
        tables = {(s.db, s.table) for s in out}
        assert ("operations", "loan_applications") not in tables

    def test_rbac_telecaller_leads_allowed(self):
        out = _shortlist([{"type": "object", "value": "leads"}], role="telecaller")
        assert any(s.db == "leads" and s.table == "leads" for s in out)

    def test_cross_db_expansion(self):
        out = _shortlist([
            {"type": "object", "value": "disbursements"},
            {"type": "metric", "value": "risk_score"},
        ])
        dbs = {s.db for s in out}
        assert "operations" in dbs
        assert "risk" in dbs

    def test_dynamic_k_cap(self):
        entities = [{"type": "object", "value": t} for t in [
            "leads", "lead_interactions", "loan_applications", "disbursements",
            "operations_metrics", "risk_assessments", "defaults", "portfolio_risk",
            "users", "conversations",
        ]]
        out = _shortlist(entities, top_k=5)
        assert len(out) <= 8  # top_k + 3

    def test_empty_entities(self):
        assert _shortlist([]) == []

    def test_unknown_entity(self):
        assert _shortlist([{"type": "object", "value": "xyzzy_foobar_999"}]) == []

    def test_mixed_known_and_hallucinated(self):
        out = _shortlist([
            {"type": "object", "value": "leads"},
            {"type": "object", "value": "xyzzy_nonexistent"},
        ])
        assert len(out) >= 1
        assert out[0].table == "leads"

    def test_descending_score_order(self):
        out = _shortlist([
            {"type": "object", "value": "leads"},
            {"type": "metric", "value": "risk_score"},
        ])
        scores = [s.score for s in out]
        assert scores == sorted(scores, reverse=True)

    def test_alphabetical_tiebreak(self):
        out = _shortlist([{"type": "dimension", "value": "status"}])
        same_score_items = []
        for s in out:
            if not same_score_items or s.score == same_score_items[0].score:
                same_score_items.append(s)
            else:
                break
        if len(same_score_items) > 1:
            keys = [(s.db, s.table) for s in same_score_items]
            assert keys == sorted(keys)

    def test_one_levenshtein_bonus_per_entity(self):
        out = _shortlist([{"type": "metric", "value": "risk_scor"}])
        risk_tables = [s for s in out if s.table == "risk_assessments"]
        if risk_tables:
            assert risk_tables[0].score <= 1.5  # at most 1.0 Levenshtein + 0.5 sample

    def test_deterministic_output(self):
        e = [{"type": "object", "value": "leads"}, {"type": "metric", "value": "risk_score"}]
        a = _shortlist(e)
        b = _shortlist(e)
        assert [(s.db, s.table, s.score) for s in a] == [(s.db, s.table, s.score) for s in b]

    def test_substring_match_application(self):
        out = _shortlist([{"type": "object", "value": "application"}])
        assert any(s.table == "loan_applications" for s in out)

    def test_admin_all_tables_accessible(self):
        out = _shortlist([{"type": "object", "value": "conversations"}], role="admin")
        assert any(s.table == "conversations" for s in out)

    def test_auditor_all_tables_accessible(self):
        out = _shortlist([{"type": "object", "value": "conversations"}], role="auditor")
        assert any(s.table == "conversations" for s in out)

    def test_manager_risk_tables_accessible(self):
        out = _shortlist([{"type": "object", "value": "risk_assessments"}], role="manager")
        assert any(s.table == "risk_assessments" for s in out)

    def test_loan_officer_audit_blocked(self):
        out = _shortlist([{"type": "object", "value": "conversations"}], role="loan_officer")
        assert not any(s.db == "audit" for s in out)


class TestLevenshteinHelper:
    """T11b: Levenshtein distance helper."""

    def test_identical(self):
        assert _levenshtein("abc", "abc") == 0

    def test_one_insertion(self):
        assert _levenshtein("disbursments", "disbursements") == 1

    def test_one_substitution(self):
        assert _levenshtein("cat", "bat") == 1

    def test_early_exit_length_diff(self):
        assert _levenshtein("a", "abcde") == 3  # above threshold

    def test_empty_strings(self):
        assert _levenshtein("", "abc") == 3
        assert _levenshtein("abc", "") == 3
        assert _levenshtein("", "") == 0


# ═════════════════════════════════════════════════════════════════════════════
# T12 — Column Validation (plan_validator.py)
# ═════════════════════════════════════════════════════════════════════════════

def _make_schema_info(tables=None, join_hints=None, term_mappings=None):
    return SchemaInfo(
        relevant_tables=tables or [],
        join_hints=join_hints or [],
        term_mappings=term_mappings or [],
    )


def _make_plan(subqueries=None, merge_strategy="none"):
    return QueryExecutionPlan(
        subqueries=subqueries or [],
        merge_strategy=merge_strategy,
        total_estimated_cost="low",
    )


def _make_subquery(
    id="sq1", db="operations", tables=None, intent="test",
    metrics=None, filters=None, group_by=None, order_by=None,
    limit=None, temporal=None,
):
    return SubquerySpec(
        id=id, db=db, tables=tables or ["loan_applications"],
        intent=intent, metrics=metrics or ["COUNT(*) AS total"],
        filters=filters or [], group_by=group_by or [],
        order_by=order_by, limit=limit, temporal=temporal,
    )


_OPS_LA_COLS = [
    {"name": "id", "type": "integer"},
    {"name": "application_id", "type": "varchar"},
    {"name": "status", "type": "varchar"},
    {"name": "approved_amount", "type": "numeric"},
    {"name": "product_type", "type": "varchar"},
    {"name": "branch_id", "type": "integer"},
    {"name": "submitted_at", "type": "timestamp"},
]
_OPS_LA_TS = TableSchema(db="operations", table="loan_applications", columns=_OPS_LA_COLS, row_estimate=300)

_OPS_DISB_COLS = [
    {"name": "id", "type": "integer"},
    {"name": "application_id", "type": "varchar"},
    {"name": "amount", "type": "numeric"},
    {"name": "disbursed_at", "type": "timestamp"},
    {"name": "method", "type": "varchar"},
    {"name": "branch_id", "type": "integer"},
]
_OPS_DISB_TS = TableSchema(db="operations", table="disbursements", columns=_OPS_DISB_COLS, row_estimate=200)


class TestColumnValidation:
    """T12: Column-existence validation."""

    def test_valid_plan_no_issues(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(metrics=["COUNT(id) AS total"], group_by=["status"])])
        assert validate_columns_exist(plan, si) == []

    def test_hallucinated_column_in_metrics(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(metrics=["SUM(approvel_amount) AS total"])])
        issues = validate_columns_exist(plan, si)
        assert len(issues) == 1
        assert issues[0].column == "approvel_amount"

    def test_hallucinated_column_in_group_by(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(group_by=["statuz"])])
        issues = validate_columns_exist(plan, si)
        bad_cols = {i.column for i in issues}
        assert "statuz" in bad_cols

    def test_hallucinated_column_in_filter_field(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(filters=[{"field": "product_typ", "operator": "=", "value": "personal"}])])
        issues = validate_columns_exist(plan, si)
        bad_cols = {i.column for i in issues}
        assert "product_typ" in bad_cols

    def test_hallucinated_column_in_temporal(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(temporal={"column": "created_date", "start": "2025-01-01", "end": "2025-12-31"})])
        issues = validate_columns_exist(plan, si)
        bad_cols = {i.column for i in issues}
        assert "created_date" in bad_cols

    def test_column_valid_in_join_table(self):
        si = _make_schema_info(tables=[_OPS_LA_TS, _OPS_DISB_TS])
        plan = _make_plan([_make_subquery(
            tables=["loan_applications", "disbursements"],
            metrics=["SUM(amount) AS total"],
        )])
        assert validate_columns_exist(plan, si) == []

    def test_sql_keywords_not_flagged(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(metrics=["SUM(approved_amount) AS total", "COUNT(*) AS cnt"])])
        assert validate_columns_exist(plan, si) == []

    def test_quoted_literals_not_flagged(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(
            metrics=["COUNT(id) AS total"],
            filters=[{"field": "status", "operator": "=", "value": "'disbursed'"}],
        )])
        issues = validate_columns_exist(plan, si)
        bad_cols = {i.column for i in issues}
        assert "disbursed" not in bad_cols

    def test_empty_plan_no_issues(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([])
        assert validate_columns_exist(plan, si) == []

    def test_empty_schema_all_flagged(self):
        si = _make_schema_info(tables=[])
        plan = _make_plan([_make_subquery(group_by=["status"])])
        issues = validate_columns_exist(plan, si)
        assert len(issues) >= 1
        assert issues[0].available == []

    def test_date_trunc_only_column_checked(self):
        si = _make_schema_info(tables=[_OPS_DISB_TS])
        plan = _make_plan([_make_subquery(
            db="operations", tables=["disbursements"],
            metrics=["DATE_TRUNC('month', disbursed_at) AS month_bucket"],
        )])
        assert validate_columns_exist(plan, si) == []

    def test_multiple_issues_in_one_subquery(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(
            metrics=["SUM(fake_col) AS total"],
            group_by=["fake_dim"],
        )])
        issues = validate_columns_exist(plan, si)
        bad_cols = {i.column for i in issues}
        assert "fake_col" in bad_cols
        assert "fake_dim" in bad_cols

    def test_alias_not_flagged(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(
            metrics=["SUM(approved_amount) AS total"],
            order_by="total DESC",
        )])
        issues = validate_columns_exist(plan, si)
        bad_cols = {i.column for i in issues}
        assert "total" not in bad_cols

    def test_star_not_flagged(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(metrics=["COUNT(*) AS cnt"])])
        assert validate_columns_exist(plan, si) == []

    def test_valid_complex_metric(self):
        si = _make_schema_info(tables=[_OPS_LA_TS])
        plan = _make_plan([_make_subquery(metrics=["COALESCE(approved_amount, 0) AS safe_amount"])])
        assert validate_columns_exist(plan, si) == []

    @pytest.mark.asyncio
    async def test_a04_retries_on_hallucinated_column(self):
        from backend.agents.a04_planner import SchemaPlannerAgent

        agent = SchemaPlannerAgent()
        bad_data = {
            "schema": {"relevant_tables": [{"db": "operations", "table": "loan_applications"}], "join_hints": [], "term_mappings": []},
            "plan": {"subqueries": [{"id": "sq1", "db": "operations", "tables": ["loan_applications"], "intent": "count", "metrics": ["COUNT(approvel_amount) AS total"], "filters": [], "group_by": []}], "merge_strategy": "none", "total_estimated_cost": "low"},
        }
        good_data = {
            "schema": {"relevant_tables": [{"db": "operations", "table": "loan_applications"}], "join_hints": [], "term_mappings": []},
            "plan": {"subqueries": [{"id": "sq1", "db": "operations", "tables": ["loan_applications"], "intent": "count", "metrics": ["COUNT(id) AS total"], "filters": [], "group_by": []}], "merge_strategy": "none", "total_estimated_cost": "low"},
        }
        state = make_state(
            enriched_context=make_enriched_context(
                intent="summary",
                entities=[{"type": "object", "value": "loan_applications"}],
            ),
        )
        with (
            patch("backend.agents.a04_planner.shortlist_tables") as mock_sl,
            patch("backend.agents.a04_planner.get_table_schema", new_callable=AsyncMock) as mock_gts,
            patch("backend.agents.a04_planner.get_discovered_schemas") as mock_gds,
            patch("backend.agents.a04_planner.get_discovered_sample_values") as mock_gsv,
            patch("backend.agents.a04_planner.get_discovered_join_hints") as mock_gjh,
            patch.object(agent, "call_llm_json", new_callable=AsyncMock) as mock_llm,
        ):
            mock_sl.return_value = [ScoredTable("operations", "loan_applications", 5.0, ["loan_applications"])]
            mock_gts.return_value = _OPS_LA_TS
            mock_gds.return_value = {"operations": {"loan_applications": _OPS_LA_TS}}
            mock_gsv.return_value = {}
            mock_gjh.return_value = []
            mock_llm.side_effect = [bad_data, good_data]

            result = await agent.run(state)

            assert mock_llm.call_count == 2
            retry_ok = [e for e in result.errors if e.get("type") == "schema_retry_success"]
            assert len(retry_ok) == 1

    @pytest.mark.asyncio
    async def test_a04_proceeds_when_retry_still_fails(self):
        from backend.agents.a04_planner import SchemaPlannerAgent

        agent = SchemaPlannerAgent()
        bad_data = {
            "schema": {"relevant_tables": [{"db": "operations", "table": "loan_applications"}], "join_hints": [], "term_mappings": []},
            "plan": {"subqueries": [{"id": "sq1", "db": "operations", "tables": ["loan_applications"], "intent": "count", "metrics": ["COUNT(fake_col) AS total"], "filters": [], "group_by": []}], "merge_strategy": "none", "total_estimated_cost": "low"},
        }
        state = make_state(
            enriched_context=make_enriched_context(
                intent="summary",
                entities=[{"type": "object", "value": "loan_applications"}],
            ),
        )
        with (
            patch("backend.agents.a04_planner.shortlist_tables") as mock_sl,
            patch("backend.agents.a04_planner.get_table_schema", new_callable=AsyncMock) as mock_gts,
            patch("backend.agents.a04_planner.get_discovered_schemas") as mock_gds,
            patch("backend.agents.a04_planner.get_discovered_sample_values") as mock_gsv,
            patch("backend.agents.a04_planner.get_discovered_join_hints") as mock_gjh,
            patch.object(agent, "call_llm_json", new_callable=AsyncMock) as mock_llm,
        ):
            mock_sl.return_value = [ScoredTable("operations", "loan_applications", 5.0, ["loan_applications"])]
            mock_gts.return_value = _OPS_LA_TS
            mock_gds.return_value = {"operations": {"loan_applications": _OPS_LA_TS}}
            mock_gsv.return_value = {}
            mock_gjh.return_value = []
            mock_llm.side_effect = [bad_data, bad_data]  # both calls return bad data

            result = await agent.run(state)

            assert mock_llm.call_count == 2
            warn = [e for e in result.errors if e.get("type") == "schema_validation"]
            assert len(warn) == 1
            assert result.query_plan is not None  # still proceeds


# ═════════════════════════════════════════════════════════════════════════════
# T13 — Plan Completeness (plan_validator.py)
# ═════════════════════════════════════════════════════════════════════════════

class TestPlanCompleteness:
    """T13: Plan completeness validation per intent."""

    def test_trend_without_temporal(self):
        plan = _make_plan([_make_subquery(group_by=["month"])])
        issues = validate_plan_completeness(plan, "trend")
        kinds = {i.kind for i in issues}
        assert "missing_temporal" in kinds

    def test_ranking_without_order_by(self):
        plan = _make_plan([_make_subquery(
            metrics=["application_id", "status", "approved_amount"],
            limit=10,
        )])
        issues = validate_plan_completeness(plan, "ranking")
        kinds = {i.kind for i in issues}
        assert "missing_order_by" in kinds

    def test_ranking_without_limit(self):
        plan = _make_plan([_make_subquery(
            metrics=["application_id", "status"],
            order_by="approved_amount DESC",
        )])
        issues = validate_plan_completeness(plan, "ranking")
        kinds = {i.kind for i in issues}
        assert "limit_missing_for_intent" in kinds

    def test_ranking_count_only(self):
        plan = _make_plan([_make_subquery(
            metrics=["COUNT(*) AS total"],
            order_by="total DESC",
            limit=10,
        )])
        issues = validate_plan_completeness(plan, "ranking")
        kinds = {i.kind for i in issues}
        assert "ranking_uses_aggregate_only" in kinds

    def test_detail_without_limit(self):
        plan = _make_plan([_make_subquery(
            metrics=["application_id", "status", "approved_amount"],
        )])
        issues = validate_plan_completeness(plan, "detail")
        kinds = {i.kind for i in issues}
        assert "limit_missing_for_intent" in kinds

    def test_distribution_without_group_by(self):
        plan = _make_plan([_make_subquery()])
        issues = validate_plan_completeness(plan, "distribution")
        kinds = {i.kind for i in issues}
        assert "missing_group_by" in kinds

    def test_comparison_without_group_by(self):
        plan = _make_plan([_make_subquery()])
        issues = validate_plan_completeness(plan, "comparison")
        kinds = {i.kind for i in issues}
        assert "missing_group_by" in kinds

    def test_summary_without_aggregate(self):
        plan = _make_plan([_make_subquery(metrics=["status", "product_type"])])
        issues = validate_plan_completeness(plan, "summary")
        kinds = {i.kind for i in issues}
        assert "summary_missing_aggregate" in kinds

    def test_kpi_without_aggregate(self):
        plan = _make_plan([_make_subquery(metrics=["status"])])
        issues = validate_plan_completeness(plan, "kpi")
        kinds = {i.kind for i in issues}
        assert "summary_missing_aggregate" in kinds

    def test_valid_trend_plan(self):
        plan = _make_plan([_make_subquery(
            metrics=["SUM(approved_amount) AS total"],
            group_by=["month"],
            temporal={"column": "submitted_at", "start": "2025-01-01", "end": "2025-12-31"},
        )])
        assert validate_plan_completeness(plan, "trend") == []

    def test_valid_ranking_plan(self):
        plan = _make_plan([_make_subquery(
            metrics=["application_id", "approved_amount", "status"],
            order_by="approved_amount DESC",
            limit=10,
        )])
        assert validate_plan_completeness(plan, "ranking") == []

    def test_valid_distribution_plan(self):
        plan = _make_plan([_make_subquery(group_by=["product_type"])])
        assert validate_plan_completeness(plan, "distribution") == []

    def test_valid_summary_plan(self):
        plan = _make_plan([_make_subquery(metrics=["COUNT(*) AS total", "AVG(approved_amount) AS avg_amt"])])
        assert validate_plan_completeness(plan, "summary") == []

    def test_multiple_issues_multi_subquery(self):
        plan = _make_plan([
            _make_subquery(id="sq1"),  # trend: missing temporal
            _make_subquery(id="sq2"),  # trend: missing temporal
        ])
        issues = validate_plan_completeness(plan, "trend")
        assert len(issues) == 2
        ids = {i.subquery_id for i in issues}
        assert ids == {"sq1", "sq2"}

    def test_trend_with_date_trunc_still_needs_temporal(self):
        plan = _make_plan([_make_subquery(
            metrics=["DATE_TRUNC('month', submitted_at) AS month_bucket", "COUNT(*) AS total"],
            group_by=["month_bucket"],
        )])
        issues = validate_plan_completeness(plan, "trend")
        kinds = {i.kind for i in issues}
        assert "missing_temporal" in kinds


# ═══════════════════════════════════════════════════════════════════════
# T14 — Widget Scored Rule Engine (Day 5)
# ═══════════════════════════════════════════════════════════════════════

from backend.agents.a11_widget_select import select_widget, WidgetSignals, _extract_signals, _score_candidates
from backend.agents.a12_data_mapper import _validate_data_shape


def _make_metadata(
    metrics: list[str] | None = None,
    dimensions: list[str] | None = None,
    time_column: str | None = None,
    dimension_cardinalities: dict[str, int] | None = None,
):
    """Build a minimal DataMetadata for widget selection tests."""
    from backend.models.data_quality import ColumnMeta, DataMetadata
    cols = []
    for m in (metrics or []):
        cols.append(ColumnMeta(name=m, display_label=m.replace("_", " ").title(), type="number", is_metric=True))
    for d in (dimensions or []):
        cols.append(ColumnMeta(name=d, display_label=d.replace("_", " ").title(), type="string", is_dimension=True))
    if time_column:
        cols.append(ColumnMeta(name=time_column, display_label=time_column.replace("_", " ").title(), type="date", is_dimension=True))
    return DataMetadata(
        columns=cols,
        row_count=0,
        primary_metric=(metrics[0] if metrics else None),
        primary_dimension=(dimensions[0] if dimensions else None),
        time_column=time_column,
        dimension_cardinalities=dimension_cardinalities or {},
    )


class TestWidgetScoredEngine:
    """T14: Core scored rule engine — intent-driven selection."""

    def test_kpi_intent_single_row_single_metric(self):
        md = _make_metadata(metrics=["total_leads"])
        assert select_widget("kpi", md, 1) == "kpi_card"

    def test_kpi_intent_multi_metric_small_rows(self):
        md = _make_metadata(metrics=["total_leads", "total_apps", "total_disbursed"])
        assert select_widget("kpi", md, 3) == "kpi_card"

    def test_summary_single_row_no_dim(self):
        md = _make_metadata(metrics=["avg_amount"])
        assert select_widget("summary", md, 1) == "kpi_card"

    def test_summary_multi_row_with_dim(self):
        md = _make_metadata(metrics=["count"], dimensions=["product_type"])
        assert select_widget("summary", md, 5) == "bar_chart"

    def test_trend_with_time(self):
        md = _make_metadata(metrics=["count"], time_column="month")
        assert select_widget("trend", md, 12) == "line_chart"

    def test_trend_no_time(self):
        md = _make_metadata(metrics=["count"], dimensions=["product_type"])
        result = select_widget("trend", md, 5)
        assert result != "line_chart"

    def test_distribution_small_cardinality(self):
        md = _make_metadata(metrics=["count"], dimensions=["status"])
        assert select_widget("distribution", md, 5) == "pie_chart"

    def test_distribution_high_cardinality(self):
        md = _make_metadata(metrics=["count"], dimensions=["lead_id"])
        assert select_widget("distribution", md, 15) == "bar_chart"

    def test_ranking_small_count(self):
        md = _make_metadata(metrics=["total_amount"], dimensions=["branch_id"])
        assert select_widget("ranking", md, 10) == "bar_chart"

    def test_detail_intent(self):
        md = _make_metadata(metrics=["amount"], dimensions=["status", "branch"])
        assert select_widget("detail", md, 50) == "data_table"


class TestWidgetShapeOverrides:
    """T15: Scored engine data-shape signal tests."""

    def test_comparison_two_metrics_no_time_scatter(self):
        """ID 85 fix: comparison with 2+ metrics and no time should prefer scatter."""
        md = _make_metadata(metrics=["credit_score", "approved_amount"])
        result = select_widget("comparison", md, 50)
        assert result == "scatter"

    def test_comparison_one_dim_multi_metric_stacked_bar(self):
        md = _make_metadata(metrics=["count_a", "count_b"], dimensions=["product_type"])
        result = select_widget("comparison", md, 5)
        assert result == "stacked_bar"

    def test_comparison_with_time_prefers_line(self):
        """ID 35 fix: comparison with time column and enough rows should prefer line."""
        md = _make_metadata(metrics=["count"], dimensions=["status"], time_column="month")
        result = select_widget("comparison", md, 12)
        assert result == "line_chart"

    def test_ranking_many_rows_table(self):
        md = _make_metadata(metrics=["amount"], dimensions=["lead_id"])
        result = select_widget("ranking", md, 60)
        assert result == "data_table"

    def test_wide_data_over_20_cols_table(self):
        many_metrics = [f"metric_{i}" for i in range(15)]
        many_dims = [f"dim_{i}" for i in range(8)]
        md = _make_metadata(metrics=many_metrics, dimensions=many_dims)
        result = select_widget("summary", md, 5)
        assert result == "data_table"

    def test_single_row_no_dim_summary_kpi(self):
        md = _make_metadata(metrics=["total"])
        result = select_widget("summary", md, 1)
        assert result == "kpi_card"

    def test_two_dims_one_metric_heatmap(self):
        md = _make_metadata(metrics=["value"], dimensions=["branch", "product"])
        result = select_widget("comparison", md, 20)
        assert result == "heatmap"

    def test_high_cardinality_dim_penalizes_pie(self):
        md = _make_metadata(
            metrics=["count"],
            dimensions=["lead_id"],
            dimension_cardinalities={"lead_id": 40},
        )
        result = select_widget("distribution", md, 5)
        assert result != "pie_chart"

    def test_multi_table_wide_boosts_table(self):
        """ID 92/93 fix: cross-DB merged results with wide columns prefer table."""
        from backend.models.query_plan import QueryExecutionPlan, SubquerySpec
        md = _make_metadata(
            metrics=["amount", "count", "npa_pct", "risk_score", "exposure"],
            dimensions=["branch"],
        )
        plan = QueryExecutionPlan(
            subqueries=[
                SubquerySpec(id="sq1", db="operations", tables=["disbursements"], intent="ranking", metrics=["amount"], filters=[], group_by=[]),
                SubquerySpec(id="sq2", db="risk", tables=["portfolio_risk"], intent="ranking", metrics=["npa_pct"], filters=[], group_by=[]),
            ],
            merge_strategy="join",
            merge_key="branch_id",
        )
        result = select_widget("ranking", md, 5, query_plan=plan)
        assert result == "data_table"

    def test_summary_two_metrics_no_time_avoids_scatter(self):
        """ID 112 fix: summary intent should not become scatter even with 2 metrics."""
        md = _make_metadata(metrics=["count", "avg_amount"], dimensions=["status"])
        result = select_widget("summary", md, 5)
        assert result != "scatter"


class TestDataShapePostChecks:
    """T16: A12 data-shape post-check validation."""

    def test_pie_negative_values_downgrades(self):
        props = {"data": [{"name": "A", "value": 10}, {"name": "B", "value": -5}], "nameKey": "name", "valueKey": "value"}
        md = _make_metadata(metrics=["value"], dimensions=["name"])
        valid, fallback, reason = _validate_data_shape("pie_chart", props, [], md)
        assert not valid
        assert fallback == "bar_chart"

    def test_pie_over_8_items_downgrades(self):
        props = {"data": [{"name": f"Cat{i}", "value": i} for i in range(12)], "nameKey": "name", "valueKey": "value"}
        md = _make_metadata(metrics=["value"], dimensions=["name"])
        valid, fallback, _ = _validate_data_shape("pie_chart", props, [], md)
        assert not valid
        assert fallback == "bar_chart"

    def test_line_less_than_3_points_downgrades(self):
        props = {"data": [{"x": 1}, {"x": 2}], "lines": [{"dataKey": "y"}], "xKey": "x"}
        md = _make_metadata(metrics=["y"])
        valid, fallback, _ = _validate_data_shape("line_chart", props, [], md)
        assert not valid
        assert fallback == "bar_chart"

    def test_line_1_point_single_metric_to_kpi(self):
        props = {"data": [{"x": 1}], "lines": [{"dataKey": "y"}], "xKey": "x"}
        md = _make_metadata(metrics=["y"])
        valid, fallback, _ = _validate_data_shape("line_chart", props, [], md)
        assert not valid
        assert fallback == "kpi_card"

    def test_bar_single_item_to_kpi(self):
        props = {"data": [{"name": "X", "value": 42}], "dataKey": "value", "nameKey": "name"}
        md = _make_metadata(metrics=["value"])
        valid, fallback, _ = _validate_data_shape("bar_chart", props, [], md)
        assert not valid
        assert fallback == "kpi_card"

    def test_kpi_empty_cards_to_table(self):
        props = {"cards": []}
        md = _make_metadata()
        valid, fallback, _ = _validate_data_shape("kpi_card", props, [], md)
        assert not valid
        assert fallback == "data_table"

    def test_stacked_bar_single_series_to_bar(self):
        props = {"data": [{"name": "A", "m1": 1}], "bars": [{"dataKey": "m1"}], "nameKey": "name"}
        md = _make_metadata(metrics=["m1"])
        valid, fallback, _ = _validate_data_shape("stacked_bar", props, [], md)
        assert not valid
        assert fallback == "bar_chart"

    def test_scatter_less_than_5_points(self):
        props = {"data": [{"x": 1, "y": 2}, {"x": 3, "y": 4}], "xKey": "x", "yKey": "y"}
        md = _make_metadata(metrics=["x", "y"])
        valid, fallback, _ = _validate_data_shape("scatter", props, [], md)
        assert not valid
        assert fallback == "data_table"

    def test_heatmap_less_than_4_cells(self):
        props = {"data": [{"x": "A", "y": "B", "value": 1}], "xKey": "x", "yKey": "y", "valueKey": "value"}
        md = _make_metadata(metrics=["value"], dimensions=["x", "y"])
        valid, fallback, _ = _validate_data_shape("heatmap", props, [], md)
        assert not valid
        assert fallback == "data_table"

    def test_data_table_always_valid(self):
        props = {"columns": [], "rows": []}
        md = _make_metadata()
        valid, fallback, _ = _validate_data_shape("data_table", props, [], md)
        assert valid
        assert fallback is None


class TestWidgetBenchmarkRegression:
    """T17: Regression tests for specific benchmark failing IDs."""

    def test_id35_comparison_time_line_not_stacked(self):
        """ID 35: comparison + time column should yield line_chart, not stacked_bar."""
        md = _make_metadata(metrics=["new_count", "converted_count"], dimensions=["status"], time_column="month")
        result = select_widget("comparison", md, 12)
        assert result == "line_chart"

    def test_id53_ranking_6_rows_bar_not_table(self):
        """ID 53: ranking with 6 rows should yield bar_chart."""
        md = _make_metadata(metrics=["conversion_rate"], dimensions=["source"])
        result = select_widget("ranking", md, 6)
        assert result == "bar_chart"

    def test_id79_comparison_wide_data_table(self):
        """ID 79: comparison with many columns → data_table."""
        md = _make_metadata(
            metrics=["amount", "count", "avg_amount", "total_disbursed", "avg_risk", "processing_days", "credit_score"],
            dimensions=["application_id"],
        )
        result = select_widget("comparison", md, 200)
        assert result == "data_table"

    def test_id85_comparison_two_metrics_scatter(self):
        """ID 85: comparison + 2 metrics + no time → scatter."""
        md = _make_metadata(metrics=["credit_score", "approved_amount"])
        result = select_widget("comparison", md, 50)
        assert result == "scatter"

    def test_id91_kpi_cross_db_multi_metric(self):
        """ID 91: kpi/summary intent with ≤4 metrics → kpi_card."""
        md = _make_metadata(metrics=["total_leads", "pipeline_value", "total_disbursed", "avg_npa"])
        result = select_widget("kpi", md, 1)
        assert result == "kpi_card"

    def test_id92_ranking_cross_db_wide_table(self):
        """ID 92: ranking cross-DB with wide columns → data_table."""
        from backend.models.query_plan import QueryExecutionPlan, SubquerySpec
        md = _make_metadata(
            metrics=["disbursed_amount", "npa_pct", "avg_risk", "count"],
            dimensions=["branch_id"],
        )
        plan = QueryExecutionPlan(
            subqueries=[
                SubquerySpec(id="sq1", db="operations", tables=["disbursements"], intent="ranking", metrics=["disbursed_amount"], filters=[], group_by=[]),
                SubquerySpec(id="sq2", db="risk", tables=["portfolio_risk"], intent="ranking", metrics=["npa_pct"], filters=[], group_by=[]),
            ],
            merge_strategy="join",
            merge_key="branch_id",
        )
        result = select_widget("ranking", md, 5, query_plan=plan)
        assert result == "data_table"

    def test_id93_comparison_cross_db_wide_table(self):
        """ID 93: comparison cross-DB with 4+ metrics → data_table."""
        from backend.models.query_plan import QueryExecutionPlan, SubquerySpec
        md = _make_metadata(
            metrics=["rejection_count", "npa_pct", "avg_risk", "approval_count"],
            dimensions=["product_type"],
        )
        plan = QueryExecutionPlan(
            subqueries=[
                SubquerySpec(id="sq1", db="operations", tables=["operations_metrics"], intent="comparison", metrics=["rejection_count"], filters=[], group_by=[]),
                SubquerySpec(id="sq2", db="risk", tables=["portfolio_risk"], intent="comparison", metrics=["npa_pct"], filters=[], group_by=[]),
            ],
            merge_strategy="join",
            merge_key="product_type",
        )
        result = select_widget("comparison", md, 5, query_plan=plan)
        assert result == "data_table"

    def test_id97_ranking_multi_metric_table(self):
        """ID 97: ranking with 4+ metrics → data_table (3 metrics now goes to bar_chart)."""
        md = _make_metadata(
            metrics=["exposure", "npa_amount", "provision_amount", "avg_risk_score"],
            dimensions=["product_type"],
        )
        result = select_widget("ranking", md, 5)
        assert result == "data_table"

    def test_id112_summary_leads_bar_not_scatter(self):
        """ID 112: summary intent with dims should not be scatter."""
        md = _make_metadata(metrics=["count", "avg_amount"], dimensions=["status"])
        result = select_widget("summary", md, 5)
        assert result != "scatter"
        assert result in ("bar_chart", "stacked_bar")

    def test_id131_distribution_small_pie(self):
        """ID 131: distribution + ≤8 rows → pie_chart (if NLU gets distribution right)."""
        md = _make_metadata(metrics=["count"], dimensions=["method"])
        result = select_widget("distribution", md, 3)
        assert result == "pie_chart"

    def test_id142_kpi_single_metric_kpi_card(self):
        """ID 142: kpi intent + 1 row → kpi_card."""
        md = _make_metadata(metrics=["min_processing_days"])
        result = select_widget("kpi", md, 1)
        assert result == "kpi_card"

    def test_id11_summary_kpi_single_count(self):
        """ID 11: summary + 1 row + 1 metric → kpi_card."""
        md = _make_metadata(metrics=["count"])
        result = select_widget("summary", md, 1)
        assert result == "kpi_card"


class TestErrorsBlockingResponseComposer:
    """T21 — fatal-error filter for Agent 15 vs benign diagnostics."""

    def test_warn_entity_ungrounded_not_blocking(self):
        from backend.flow.error_handler import errors_blocking_response_composer
        from backend.models.state import LoanState

        state = LoanState()
        state.errors = [
            {
                "agent": "nlu",
                "type": "entity_ungrounded",
                "severity": "warn",
                "message": "x",
            },
        ]
        assert errors_blocking_response_composer(state) == []

    def test_low_confidence_not_blocking(self):
        from backend.flow.error_handler import errors_blocking_response_composer
        from backend.models.state import LoanState

        state = LoanState()
        state.errors = [
            {"agent": "nlu", "type": "low_confidence", "severity": "warn", "message": "low"},
        ]
        assert errors_blocking_response_composer(state) == []

    def test_info_schema_retry_success_not_blocking(self):
        from backend.flow.error_handler import errors_blocking_response_composer
        from backend.models.state import LoanState

        state = LoanState()
        state.errors = [
            {
                "agent": "schema_planner",
                "type": "schema_retry_success",
                "severity": "info",
                "message": "ok",
            },
        ]
        assert errors_blocking_response_composer(state) == []

    def test_agent_error_is_blocking(self):
        from backend.flow.error_handler import errors_blocking_response_composer
        from backend.models.state import LoanState

        state = LoanState()
        state.errors = [
            {"agent": "foo", "type": "agent_error", "error": "boom"},
        ]
        assert len(errors_blocking_response_composer(state)) == 1

    def test_validation_and_security_skipped(self):
        from backend.flow.error_handler import errors_blocking_response_composer
        from backend.models.state import LoanState

        state = LoanState()
        state.errors = [
            {"agent": "validator", "type": "security", "reason": "no"},
            {"agent": "render_prep", "type": "validation", "errors": []},
        ]
        assert errors_blocking_response_composer(state) == []
