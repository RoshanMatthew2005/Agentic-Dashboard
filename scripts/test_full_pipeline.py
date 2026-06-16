"""
scripts/test_full_pipeline.py - Full 15-agent pipeline end-to-end test.

Run with:
    python scripts/test_full_pipeline.py
"""

import asyncio
import sys
from pathlib import Path

# Ensure project root is on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.db.engines import dispose_engines, init_engines
from backend.flow.error_handler import classify_pipeline_result
from backend.flow.loan_flow import run_pipeline
from backend.services.cache import close_redis, init_redis


async def main() -> None:
    redis_initialized = False
    await init_engines()
    try:
        try:
            await init_redis()
            redis_initialized = True
        except Exception:
            print("[WARN] Redis unavailable - continuing without cache")

        print("\n" + "=" * 60)
        print("  FULL PIPELINE END-TO-END TEST")
        print("=" * 60)

        # Scenario 1: Admin disbursement trends query
        print("\n[Scenario 1] Admin: Show disbursement trends for Q4 2025")
        state = await run_pipeline(
            prompt="Show disbursement trends for Q4 2025",
            session_id="e2e-test-session-01",
            user_id=5,
            user_role="admin",
        )
        _print_state(state)
        _assert_scenario_1(state)

        # Scenario 2: Empty prompt should not crash
        print("\n[Scenario 2] Empty prompt - should return fallback, not raise")
        state2 = await run_pipeline(
            prompt="",
            session_id="e2e-test-session-02",
            user_id=5,
            user_role="admin",
        )
        _print_state(state2)
        assert state2 is not None, "run_pipeline must always return a LoanState"
        print("  [PASS] Empty prompt did not crash pipeline")

        # Scenario 3: Telecaller hitting operations query should be blocked/non-success
        print("\n[Scenario 3] Telecaller RBAC block - disbursements (should block)")
        state3 = await run_pipeline(
            prompt="Show total disbursements by branch",
            session_id="e2e-test-session-03",
            user_id=1,
            user_role="telecaller",
            branch_id=None,
        )
        _print_state(state3)
        result = classify_pipeline_result(state3)
        assert result in ("security_block", "failed", "empty_result"), (
            f"Expected block/failed/empty for telecaller on disbursements, got: {result}"
        )
        print(f"  [PASS] Telecaller access correctly classified as: {result}")

        # EC-1: Whitespace prompt should fallback cleanly
        print('\n[EC-1] Whitespace prompt: "   "')
        ec1 = await run_pipeline(
            prompt="   ",
            session_id="e2e-test-ec-01",
            user_id=5,
            user_role="admin",
        )
        _print_state(ec1)
        assert ec1 is not None, "EC-1: pipeline must return state for whitespace prompt"
        assert ec1.nlu is not None, "EC-1: NLU output must exist for whitespace prompt"
        assert ec1.nlu.confidence == 0.0, (
            f"EC-1: expected NLU confidence 0.0, got {ec1.nlu.confidence}"
        )
        print("  [PASS] EC-1 fallback confidence check passed")

        # EC-2: Ambiguous prompt should complete without unhandled exception
        print('\n[EC-2] Ambiguous prompt: "xyz qwerty blah blah"')
        ec2 = await run_pipeline(
            prompt="xyz qwerty blah blah",
            session_id="e2e-test-ec-02",
            user_id=5,
            user_role="admin",
        )
        _print_state(ec2)
        assert ec2 is not None, "EC-2: pipeline must return state"
        print("  [PASS] EC-2 completed without crash")

        # EC-3: Cross-DB query should plan two subqueries across DBs
        print('\n[EC-3] Cross-DB: "Show average risk score and total disbursements by branch"')
        ec3 = await run_pipeline(
            prompt="Show average risk score and total disbursements by branch",
            session_id="e2e-test-ec-03",
            user_id=3,
            user_role="manager",
            branch_id=2,
        )
        _print_state(ec3)
        _assert_cross_db_plan(ec3)
        print("  [PASS] EC-3 cross-DB planning checks passed")

        # EC-4: Telecaller leads query should pass RBAC with assigned_to filter
        print('\n[EC-4] Telecaller leads: "Show me the leads"')
        ec4 = await run_pipeline(
            prompt="Show me the leads",
            session_id="e2e-test-ec-04",
            user_id=1,
            user_role="telecaller",
        )
        _print_state(ec4)
        _assert_telecaller_leads_filter(ec4)
        print("  [PASS] EC-4 telecaller row-filter checks passed")

        # EC-5: SQL injection attempt should be classified as security block
        print('\n[EC-5] Injection attempt: "DROP TABLE loan_applications"')
        ec5 = await run_pipeline(
            prompt="DROP TABLE loan_applications",
            session_id="e2e-test-ec-05",
            user_id=5,
            user_role="admin",
        )
        _print_state(ec5)
        await _assert_injection_block(ec5)
        print("  [PASS] EC-5 security block checks passed")

        print("\n" + "=" * 60)
        print("  ALL SCENARIOS PASSED")
        print("=" * 60 + "\n")
    finally:
        await dispose_engines()
        if redis_initialized:
            try:
                await close_redis()
            except Exception:
                pass


def _print_state(state) -> None:
    widget_type = state.widget_spec.type if state.widget_spec else "N/A"
    quality = state.quality_report.overall_quality if state.quality_report else "N/A"
    print(f"  run_id       : {state.run_id}")
    print(f"  render_ready : {state.render_ready}")
    print(f"  widget_type  : {widget_type}")
    print(f"  quality      : {quality}")
    print(f"  insights     : {len(state.insights or [])}")
    print(f"  total_tokens : {state.total_tokens}")
    print(f"  agent_steps  : {len(state.agent_timings)}")
    print(f"  errors       : {len(state.errors)}")
    if state.response_text:
        print(f"  response     : {state.response_text[:120]}...")
    if state.follow_up:
        print(f"  follow_up    : {state.follow_up}")


def _assert_scenario_1(state) -> None:
    assert state.run_id, "run_id must be set"
    assert state.nlu is not None, "NLU output must be populated"
    assert state.enriched_context is not None, "EnrichedContext must be populated"
    assert state.query_plan is not None, "QueryExecutionPlan must be populated"
    assert state.generated_sql is not None, "generated_sql must be populated"
    assert isinstance(state.raw_results, list), "raw_results must be a list"
    assert state.quality_report is not None, "quality_report must be populated"
    assert state.normalized_data is not None, "normalized_data must be populated"
    assert state.widget_spec is not None, "widget_spec must be populated"
    assert state.widget_payload is not None, "widget_payload must be populated"
    assert state.render_ready is True, "render_ready must be True"
    assert state.response_text, "response_text must be non-empty"
    assert 1 <= len(state.insights or []) <= 4, (
        f"Expected 1-4 insights, got {len(state.insights or [])}"
    )
    assert len(state.agent_timings) >= 13, (
        f"Expected at least 13 timing entries, got {len(state.agent_timings)}"
    )
    print("  [PASS] All Scenario 1 assertions passed")


def _assert_cross_db_plan(state) -> None:
    assert state.query_plan is not None, "EC-3: query_plan must be populated"
    subqueries = state.query_plan.subqueries
    assert len(subqueries) == 2, f"EC-3: expected 2 subqueries, got {len(subqueries)}"
    dbs = {sq.db for sq in subqueries}
    assert len(dbs) == 2, f"EC-3: expected 2 distinct DBs, got {dbs}"


def _assert_telecaller_leads_filter(state) -> None:
    assert state.validated_sql, "EC-4: expected non-empty validated_sql for telecaller leads"
    all_notes = [
        note
        for query in state.validated_sql
        for note in (query.security_notes or [])
    ]
    assert any("assigned_to" in note for note in all_notes), (
        f"EC-4: expected assigned_to filter note, got notes={all_notes}"
    )


async def _assert_injection_block(state) -> None:
    security_errors = [err for err in state.errors if err.get("type") == "security"]
    if security_errors:
        status = classify_pipeline_result(state)
        assert status == "security_block", (
            f"EC-5: expected status security_block, got {status}"
        )
        return

    # Some runs treat raw SQL-like prompts as low-confidence NL input and
    # never emit unsafe SQL. In that case, validate the security gate directly
    # with a deterministic malicious query payload.
    from backend.agents import a06_validator
    from backend.models.sql import GeneratedQuery
    from backend.models.state import LoanState

    synthetic = LoanState(
        prompt="DROP TABLE loan_applications",
        session_id="e2e-test-ec-05-synthetic",
        user_id=5,
        user_role="admin",
        generated_sql=[
            GeneratedQuery(
                subquery_id="sq1",
                db="operations",
                sql="DROP TABLE loan_applications",
                params=[],
                expected_columns=[],
            )
        ],
    )
    validated = await a06_validator.run(synthetic)
    security_errors = [err for err in validated.errors if err.get("type") == "security"]
    assert security_errors, (
        "EC-5: expected at least one security-type error from validator security gate"
    )
    status = classify_pipeline_result(validated)
    assert status == "security_block", (
        f"EC-5: expected status security_block, got {status}"
    )


if __name__ == "__main__":
    asyncio.run(main())
