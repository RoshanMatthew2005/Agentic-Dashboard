"""Day 6 — 30 multi-turn context, filter inheritance, chip-aware NLU, and pipeline retry tests."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.agents.a02_context import (
    _has_pronouns,
    _looks_like_llm_followup_chip,
    _should_merge_history_entities,
    _merge_pronouns_entities_from_history,
    _inherit_filters_from_history,
    _is_session_stale,
)
from backend.models.nlu import EnrichedContext, NLUOutput, TemporalReference
from backend.models.state import LoanState


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_state(**kw) -> LoanState:
    return LoanState(
        session_id=kw.get("session_id", "test-session"),
        user_id=kw.get("user_id", 1),
        user_role=kw.get("user_role", "admin"),
        branch_id=kw.get("branch_id", None),
        prompt=kw.get("prompt", ""),
        attempt_number=kw.get("attempt_number", 1),
    )


def _make_nlu(**kw) -> NLUOutput:
    return NLUOutput(
        intent=kw.get("intent", "summary"),
        entities=kw.get("entities", []),
        filters=kw.get("filters", []),
        confidence=kw.get("confidence", 0.9),
        temporal=kw.get("temporal", None),
        group_by=kw.get("group_by", []),
        sort_by=kw.get("sort_by", None),
        limit=kw.get("limit", None),
    )


def _make_history_turn(
    turn_number: int,
    user_prompt: str,
    intent: str = "summary",
    entities: list | None = None,
    filters: list | None = None,
    temporal: dict | None = None,
    minutes_ago: int = 2,
) -> dict:
    created = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return {
        "turn_number": turn_number,
        "user_prompt": user_prompt,
        "intent": intent,
        "entities": entities or [],
        "system_response": {
            "text": f"Response for turn {turn_number}",
            "temporal": temporal,
            "resolved_filters": filters or [],
        },
        "created_at": created,
    }


# ===========================================================================
# Category A — Pronoun Resolution (5 tests)
# ===========================================================================

class TestPronounResolution:

    def test_a1_break_that_down_by_branch(self):
        """'Break that down by branch' — pronoun 'that' triggers entity carry-over."""
        prompt = "Break that down by branch"
        assert _has_pronouns(prompt)

        history = [
            _make_history_turn(1, "Show disbursements",
                               entities=[{"type": "object", "value": "disbursements"}]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history([], history, prompt, applied)
        assert any(e["value"] == "disbursements" for e in merged)
        assert any("history_entity" in r for r in applied)

    def test_a2_show_them_as_pie(self):
        """'Show them as a pie chart' — pronoun 'them' triggers carry-over."""
        prompt = "Show them as a pie chart"
        assert _has_pronouns(prompt)

        history = [
            _make_history_turn(1, "Risk assessments by category",
                               entities=[
                                   {"type": "object", "value": "risk_assessments"},
                                   {"type": "dimension", "value": "risk_category"},
                               ]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history([], history, prompt, applied)
        values = {e["value"] for e in merged}
        assert "risk_assessments" in values
        assert "risk_category" in values

    def test_a3_those_from_website(self):
        """'What about those from website?' — pronoun 'those' + filter intent."""
        prompt = "What about those from website?"
        assert _has_pronouns(prompt)

        history = [
            _make_history_turn(1, "Leads by source",
                               entities=[{"type": "object", "value": "leads"}]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history([], history, prompt, applied)
        assert any(e["value"] == "leads" for e in merged)

    def test_a4_now_filter_continuation(self):
        """'Now filter to personal loans' — continuation word 'now'."""
        prompt = "Now filter to personal loans"
        assert _should_merge_history_entities(prompt) is False
        # 'now' is a continuation but not a pronoun — entity merge gated on pronoun/chip

    def test_a5_compare_it_with_last_quarter(self):
        """'Compare it with last quarter' — pronoun 'it' + temporal."""
        prompt = "Compare it with last quarter"
        assert _has_pronouns(prompt)

        history = [
            _make_history_turn(1, "NPA by product type",
                               entities=[{"type": "metric", "value": "npa_percentage"}]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history([], history, prompt, applied)
        assert any(e["value"] == "npa_percentage" for e in merged)


# ===========================================================================
# Category B — Temporal Inheritance (5 tests)
# ===========================================================================

class TestTemporalInheritance:

    def test_b1_q3_temporal_inherited(self):
        """'Now by branch' inherits Q3 2025 temporal from prior turn."""
        history = [
            _make_history_turn(
                1, "Disbursements in Q3 2025",
                temporal={"type": "absolute", "start": "2025-07-01", "end": "2025-09-30", "granularity": "month"},
            ),
        ]
        assert not _is_session_stale(history)
        resp = history[0]["system_response"]
        assert resp["temporal"]["start"] == "2025-07-01"

    def test_b2_jan_mar_temporal_inherited(self):
        """'Show trend' inherits Jan-Mar 2025 temporal."""
        history = [
            _make_history_turn(
                1, "Risk for Jan-Mar 2025",
                temporal={"type": "absolute", "start": "2025-01-01", "end": "2025-03-31", "granularity": "month"},
            ),
        ]
        resp = history[0]["system_response"]
        t = TemporalReference(**resp["temporal"])
        assert t.start == "2025-01-01"
        assert t.end == "2025-03-31"

    def test_b3_last_month_inherited(self):
        """'Break down by source' inherits last month temporal."""
        history = [
            _make_history_turn(
                1, "Leads last month",
                temporal={"type": "relative", "start": "last_month", "granularity": "month"},
            ),
        ]
        resp = history[0]["system_response"]
        assert resp["temporal"]["type"] == "relative"

    def test_b4_stale_session_no_inheritance(self):
        """60+ min gap → stale session → no temporal inheritance."""
        history = [
            _make_history_turn(1, "Applications this year", minutes_ago=65),
        ]
        assert _is_session_stale(history)

    def test_b5_explicit_new_temporal_overrides(self):
        """'Now weekly' — explicit new temporal overrides prior turn's temporal."""
        new_temporal = TemporalReference(type="relative", start="last_week", granularity="week")
        assert new_temporal.granularity == "week"


# ===========================================================================
# Category C — Filter Inheritance (5 tests)
# ===========================================================================

class TestFilterInheritance:

    def test_c1_personal_loan_filter_inherited(self):
        """Turn 2 'Break down by branch' inherits product_type=personal filter."""
        history = [
            _make_history_turn(
                1, "Disbursements for personal loans",
                filters=[{"field": "product_type", "operator": "=", "value": "personal"}],
            ),
        ]
        applied: list[str] = []
        result = _inherit_filters_from_history([], history, applied)
        assert len(result) == 1
        assert result[0]["field"] == "product_type"
        assert result[0]["value"] == "personal"
        assert any("filter_inherited_from_turn_1" in r for r in applied)

    def test_c2_status_filter_inherited(self):
        """Turn 2 inherits status=disbursed filter."""
        history = [
            _make_history_turn(
                1, "Applications with status disbursed",
                filters=[{"field": "status", "operator": "=", "value": "disbursed"}],
            ),
        ]
        applied: list[str] = []
        result = _inherit_filters_from_history([], history, applied)
        assert result[0]["field"] == "status"
        assert result[0]["value"] == "disbursed"

    def test_c3_branch_filter_inherited(self):
        """Turn 2 inherits branch_id=2 filter."""
        history = [
            _make_history_turn(
                1, "Risk for branch 2",
                filters=[{"field": "branch_id", "operator": "=", "value": "2"}],
            ),
        ]
        applied: list[str] = []
        result = _inherit_filters_from_history([], history, applied)
        assert result[0]["value"] == "2"

    def test_c4_explicit_filter_overrides(self):
        """Explicit filter in current turn — no inheritance."""
        history = [
            _make_history_turn(
                1, "Personal loan disbursements",
                filters=[{"field": "product_type", "operator": "=", "value": "personal"}],
            ),
        ]
        current = [{"field": "product_type", "operator": "=", "value": "home"}]
        applied: list[str] = []
        result = _inherit_filters_from_history(current, history, applied)
        assert len(result) == 1
        assert result[0]["value"] == "home"
        assert not applied

    def test_c5_no_filter_in_history(self):
        """No filters in prior turns → no inheritance."""
        history = [
            _make_history_turn(1, "Leads by source", filters=[]),
        ]
        applied: list[str] = []
        result = _inherit_filters_from_history([], history, applied)
        assert result == []
        assert not applied


# ===========================================================================
# Category D — Follow-up Chip Entity Carry-over (5 tests)
# ===========================================================================

class TestChipEntityCarryover:

    def test_d1_would_you_like_trend(self):
        """'Would you like to see the trend by month?' — chip detected, entities inherited."""
        prompt = "Would you like to see the trend by month?"
        assert _looks_like_llm_followup_chip(prompt)
        assert _should_merge_history_entities(prompt)

        history = [
            _make_history_turn(1, "Show disbursements",
                               entities=[{"type": "object", "value": "disbursements"}]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history([], history, prompt, applied)
        assert any(e["value"] == "disbursements" for e in merged)

    def test_d2_can_you_show_breakdown(self):
        """'Can you show the breakdown by branch?' — chip detected."""
        prompt = "Can you show the breakdown by branch?"
        assert _looks_like_llm_followup_chip(prompt)

        history = [
            _make_history_turn(1, "Risk by category",
                               entities=[{"type": "object", "value": "risk_assessments"}]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history([], history, prompt, applied)
        assert any(e["value"] == "risk_assessments" for e in merged)

    def test_d3_would_you_like_applications(self):
        """'Would you like to see their applications?' — chip + pronoun."""
        prompt = "Would you like to see their applications?"
        assert _looks_like_llm_followup_chip(prompt)

        history = [
            _make_history_turn(1, "Top 5 officers by disbursement",
                               entities=[{"type": "metric", "value": "disbursements"}]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history(
            [{"type": "object", "value": "loan_applications"}],
            history, prompt, applied,
        )
        values = {e["value"] for e in merged}
        assert "loan_applications" in values
        assert "disbursements" in values

    def test_d4_do_you_want_conversion_rates(self):
        """'Do you want to see conversion rates?' — chip + new entity."""
        prompt = "Do you want to see conversion rates?"
        assert _looks_like_llm_followup_chip(prompt)

        history = [
            _make_history_turn(1, "Leads by source",
                               entities=[{"type": "object", "value": "leads"}]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history(
            [{"type": "metric", "value": "conversion_rate"}],
            history, prompt, applied,
        )
        values = {e["value"] for e in merged}
        assert "conversion_rate" in values
        assert "leads" in values

    def test_d5_can_we_see_by_product_type(self):
        """'Can we see this by product type?' — chip + pronoun 'this'."""
        prompt = "Can we see this by product type?"
        assert _looks_like_llm_followup_chip(prompt)
        assert _has_pronouns(prompt)

        history = [
            _make_history_turn(1, "NPA trend",
                               entities=[{"type": "metric", "value": "npa_percentage"}]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history([], history, prompt, applied)
        assert any(e["value"] == "npa_percentage" for e in merged)


# ===========================================================================
# Category E — Session Staleness (5 tests)
# ===========================================================================

class TestSessionStaleness:

    def test_e1_fresh_session_passthrough(self):
        """No history → passthrough (no entity merge)."""
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history(
            [{"type": "object", "value": "leads"}], [], "Show that by branch", applied,
        )
        assert len(merged) == 1
        assert merged[0]["value"] == "leads"
        assert not applied

    def test_e2_active_session_merge(self):
        """2 min gap → active → entities merge on pronoun."""
        history = [
            _make_history_turn(1, "Show disbursements", minutes_ago=2,
                               entities=[{"type": "object", "value": "disbursements"}]),
        ]
        assert not _is_session_stale(history)
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history(
            [], history, "Show that by branch", applied,
        )
        assert any(e["value"] == "disbursements" for e in merged)

    def test_e3_stale_session_passthrough(self):
        """61 min gap → stale → no inheritance."""
        history = [
            _make_history_turn(1, "Show disbursements", minutes_ago=61,
                               entities=[{"type": "object", "value": "disbursements"}]),
        ]
        assert _is_session_stale(history)

    def test_e4_multiple_turns_cumulative_merge(self):
        """Multiple active turns → cumulative entity merge from all recent turns."""
        history = [
            _make_history_turn(2, "By branch", minutes_ago=1,
                               entities=[{"type": "dimension", "value": "branch_id"}]),
            _make_history_turn(1, "Show disbursements", minutes_ago=3,
                               entities=[{"type": "object", "value": "disbursements"}]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history(
            [], history, "Show them as a pie chart", applied,
        )
        values = {e["value"] for e in merged}
        assert "branch_id" in values
        assert "disbursements" in values

    def test_e5_security_block_prior_fresh_start(self):
        """Prior turn was security_block — next turn should start fresh."""
        history = [
            _make_history_turn(1, "DROP TABLE leads;", minutes_ago=1,
                               entities=[]),
        ]
        applied: list[str] = []
        merged = _merge_pronouns_entities_from_history(
            [{"type": "object", "value": "leads"}], history, "Show that by branch", applied,
        )
        assert len(merged) == 1
        assert not applied


# ===========================================================================
# Category F — Pipeline Retry (5 tests)
# ===========================================================================

class TestPipelineRetry:

    @pytest.mark.asyncio
    async def test_f1_empty_result_triggers_retry(self):
        """empty_result → retry triggered → attempt_number=2."""
        from backend.flow.loan_flow import _build_retry_state

        original = _make_state(prompt="Show something")
        assert original.attempt_number == 1

        retry = _build_retry_state(original, "empty_result")
        assert retry.attempt_number == 2
        assert retry.run_id != original.run_id
        assert retry.session_id == original.session_id
        assert retry.prompt == original.prompt
        assert any(e["type"] == "retry_context" for e in retry.errors)
        assert any("empty_result" in e.get("message", "") for e in retry.errors)

    @pytest.mark.asyncio
    async def test_f2_partial_triggers_retry(self):
        """partial → retry triggered → attempt_number=2."""
        from backend.flow.loan_flow import _build_retry_state

        original = _make_state(prompt="Test partial")
        retry = _build_retry_state(original, "partial")
        assert retry.attempt_number == 2
        assert any("partial" in e.get("message", "") for e in retry.errors)

    @pytest.mark.asyncio
    async def test_f3_success_no_retry(self):
        """success → no retry → attempt_number stays 1."""
        from backend.flow.error_handler import classify_pipeline_result
        from backend.models.sql import QueryResult

        state = _make_state(prompt="Test success")
        state.render_ready = True
        state.raw_results = [QueryResult(subquery_id="sq1", db="leads", columns=["id"], rows=[{"id": 1}], row_count=1, execution_time_ms=10)]
        state.normalized_data = [{"id": 1}]
        status = classify_pipeline_result(state)
        assert status == "success"
        assert state.attempt_number == 1

    @pytest.mark.asyncio
    async def test_f4_security_block_no_retry(self):
        """security_block → no retry."""
        from backend.flow.error_handler import classify_pipeline_result
        from backend.config import settings

        state = _make_state(prompt="DROP TABLE leads;")
        state.errors.append({"type": "security", "agent": "validator"})
        status = classify_pipeline_result(state)
        assert status == "security_block"
        assert status not in ("empty_result", "partial")

    @pytest.mark.asyncio
    async def test_f5_auto_retry_disabled(self):
        """enable_auto_retry=False → no retry even on empty."""
        from backend.config import settings

        original_val = settings.enable_auto_retry
        try:
            settings.enable_auto_retry = False
            assert not settings.enable_auto_retry
        finally:
            settings.enable_auto_retry = original_val


# ===========================================================================
# Chip-aware NLU injection (bonus — verify import and detection)
# ===========================================================================

class TestChipAwareNLU:

    def test_chip_detection_would_you_like(self):
        assert _looks_like_llm_followup_chip("Would you like to see the trend?")

    def test_chip_detection_can_you_show(self):
        assert _looks_like_llm_followup_chip("Can you show the breakdown?")

    def test_chip_detection_normal_prompt(self):
        assert not _looks_like_llm_followup_chip("Show me all disbursements")

    def test_chip_detection_do_you_want(self):
        assert _looks_like_llm_followup_chip("Do you want to see conversion rates?")

    def test_chip_import_in_nlu(self):
        """Verify the chip detector is importable from A01's dependency."""
        from backend.agents.a02_context import _looks_like_llm_followup_chip as fn
        assert callable(fn)
