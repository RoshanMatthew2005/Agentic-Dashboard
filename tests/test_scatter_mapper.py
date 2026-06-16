"""Unit tests for scatter mapping safeguards."""

from backend.agents.a12_data_mapper import _map_scatter
from backend.models.data_quality import ColumnMeta, DataMetadata


def _meta(columns: list[ColumnMeta]) -> DataMetadata:
    return DataMetadata(columns=columns, row_count=0)


def test_scatter_ignores_string_id_columns_for_axes() -> None:
    metadata = _meta([
        ColumnMeta(
            name="application_id",
            display_label="Application Id",
            type="number",
            is_metric=True,
            is_dimension=True,
        ),
        ColumnMeta(
            name="interest_rate",
            display_label="Interest Rate",
            type="percentage",
            is_metric=True,
        ),
        ColumnMeta(
            name="tenure_months",
            display_label="Tenure Months",
            type="number",
            is_metric=True,
        ),
    ])

    props = _map_scatter(
        data=[
            {"application_id": "APP-1001", "interest_rate": 8.5, "tenure_months": 24},
            {"application_id": "APP-1002", "interest_rate": 9.25, "tenure_months": 36},
        ],
        metadata=metadata,
    )

    assert props["xLabel"] == "Tenure Months"
    assert props["yLabel"] == "Interest Rate"
    assert props["data"] == [
        {"x": 24.0, "y": 8.5, "label": "App-1001"},
        {"x": 36.0, "y": 9.25, "label": "App-1002"},
    ]


def test_scatter_coerces_numeric_strings_and_drops_invalid_rows() -> None:
    metadata = _meta([
        ColumnMeta(
            name="interest_rate",
            display_label="Interest Rate",
            type="percentage",
            is_metric=True,
        ),
        ColumnMeta(
            name="tenure_months",
            display_label="Tenure Months",
            type="number",
            is_metric=True,
        ),
    ])

    props = _map_scatter(
        data=[
            {"interest_rate": "10.4", "tenure_months": "48"},
            {"interest_rate": "11.1", "tenure_months": "60"},
            {"interest_rate": "N/A", "tenure_months": "72"},
        ],
        metadata=metadata,
    )

    assert props["data"] == [{"x": 48.0, "y": 10.4}, {"x": 60.0, "y": 11.1}]


def test_scatter_prefers_debt_to_income_vs_risk_score_pair() -> None:
    metadata = _meta([
        ColumnMeta(
            name="credit_score",
            display_label="Credit Score",
            type="number",
            is_metric=True,
        ),
        ColumnMeta(
            name="debt_to_income",
            display_label="Debt To Income",
            type="number",
            is_metric=True,
        ),
        ColumnMeta(
            name="risk_score",
            display_label="Risk Score",
            type="number",
            is_metric=True,
        ),
        ColumnMeta(
            name="application_id",
            display_label="Application Id",
            type="string",
            is_dimension=True,
        ),
    ])

    props = _map_scatter(
        data=[
            {
                "credit_score": 720,
                "debt_to_income": 28.4,
                "risk_score": 31.2,
                "application_id": "LA-2025-00001",
            },
            {
                "credit_score": 640,
                "debt_to_income": 41.8,
                "risk_score": 54.7,
                "application_id": "LA-2025-00002",
            },
        ],
        metadata=metadata,
    )

    assert props["xLabel"] == "Debt To Income"
    assert props["yLabel"] == "Risk Score"
    assert props["data"][0]["x"] == 28.4
    assert props["data"][0]["y"] == 31.2


def test_scatter_does_not_use_json_like_dimension_as_label() -> None:
    metadata = _meta([
        ColumnMeta(
            name="debt_to_income",
            display_label="Debt To Income",
            type="number",
            is_metric=True,
        ),
        ColumnMeta(
            name="risk_score",
            display_label="Risk Score",
            type="number",
            is_metric=True,
        ),
        ColumnMeta(
            name="factors",
            display_label="Factors",
            type="string",
            is_dimension=True,
        ),
    ])

    props = _map_scatter(
        data=[
            {
                "debt_to_income": 22.8,
                "risk_score": 19.1,
                "factors": '{"income_stability":"high","existing_loans":1}',
            },
            {
                "debt_to_income": 31.4,
                "risk_score": 42.3,
                "factors": '{"income_stability":"medium","existing_loans":2}',
            },
        ],
        metadata=metadata,
    )

    assert all("label" not in point for point in props["data"])
