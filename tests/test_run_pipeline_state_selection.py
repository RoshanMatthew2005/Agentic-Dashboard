"""Tests for run_pipeline behavior in read-only CrewAI state mode."""

from backend.flow import loan_flow
from backend.models.state import LoanState
from backend.models.widget import WidgetPayload, WidgetSpec


async def test_run_pipeline_read_only_state_uses_sequential_fallback(monkeypatch) -> None:
    """When Flow.state has no setter, sequential fallback should preserve rows."""
    rich_rows = [{"application_id": "LA-2025-00001", "approved_amount": 900000}]

    class DummyFlow:
        def __init__(self) -> None:
            self._session_id = ""
            self._state = LoanState(
                prompt="degraded",
                session_id="degraded-session",
                user_id=0,
                user_role="admin",
            )

        @property
        def state(self) -> LoanState | None:
            return self._state

        async def kickoff_async(self, inputs=None):  # pragma: no cover - fallback path skips this
            raise AssertionError("kickoff_async should not be called in read-only fallback mode")

    async def fake_data_mapper(state: LoanState) -> LoanState:
        out = state.model_copy(deep=True)
        out.widget_spec = WidgetSpec(type="data_table", title="Results")
        out.widget_payload = WidgetPayload(
            widget_type="data_table",
            props={
                "columns": [{"header": "Application Id", "accessorKey": "application_id"}],
                "rows": rich_rows,
            },
            color_scheme=[],
            empty=False,
        )
        out.render_ready = True
        return out

    captured: dict[str, list[dict]] = {}

    async def fake_audit_run(state: LoanState) -> LoanState:
        payload = state.widget_payload
        rows = []
        if payload and isinstance(payload.props, dict):
            maybe_rows = payload.props.get("rows")
            if isinstance(maybe_rows, list):
                rows = maybe_rows
        captured["rows"] = rows
        return state

    monkeypatch.setattr(loan_flow, "LoanFlow", DummyFlow)
    monkeypatch.setattr(loan_flow.a14_audit, "run", fake_audit_run)
    monkeypatch.setattr(
        loan_flow,
        "_SEQUENTIAL_AGENT_CHAIN",
        [
            ("data_mapper", fake_data_mapper),
            ("audit", fake_audit_run),
        ],
    )

    out = await loan_flow.run_pipeline(
        prompt="List the top loans",
        session_id="test-state-selection",
        user_id=5,
        user_role="admin",
    )

    assert out.widget_payload is not None
    assert out.widget_payload.props.get("rows") == rich_rows
    assert captured.get("rows") == rich_rows
