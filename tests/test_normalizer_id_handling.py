"""Regression tests for Normalizer handling of ID-like columns."""

from backend.agents.a09_normalizer import NormalizerAgent, _infer_column_type
from backend.models.nlu import EnrichedContext
from backend.models.state import LoanState


def test_infer_column_type_treats_string_application_id_as_string() -> None:
    assert _infer_column_type(
        "application_id",
        ["LA-2025-00001", "LA-2025-00002"],
    ) == "string"


async def test_ranking_with_string_ids_sorts_by_numeric_metric_without_crash() -> None:
    state = LoanState(
        prompt="List top applications by approved amount",
        session_id="test-normalizer-id",
        user_id=1,
        user_role="admin",
    )
    state.cleaned_data = [
        {"application_id": "LA-2025-00002", "approved_amount": 500000, "_subquery_id": "sq1"},
        {"application_id": "LA-2025-00001", "approved_amount": 700000, "_subquery_id": "sq1"},
    ]
    state.enriched_context = EnrichedContext(
        resolved_intent="ranking",
        resolved_entities=[],
        resolved_filters=[],
        resolved_group_by=[],
        resolved_sort_by="approved_amount_desc",
    )

    out = await NormalizerAgent().run(state)

    assert out.data_metadata.primary_metric == "approved_amount"
    assert [r["approved_amount"] for r in out.normalized_data] == [700000, 500000]
