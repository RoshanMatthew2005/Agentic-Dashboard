"""Unit tests for line chart mapping behavior."""

from backend.agents.a12_data_mapper import _map_line_chart
from backend.models.data_quality import ColumnMeta, DataMetadata


def _meta(
    columns: list[ColumnMeta],
    *,
    primary_metric: str | None = None,
    primary_dimension: str | None = None,
    time_column: str | None = None,
) -> DataMetadata:
    return DataMetadata(
        columns=columns,
        row_count=0,
        primary_metric=primary_metric,
        primary_dimension=primary_dimension,
        time_column=time_column,
    )


def test_line_chart_pivots_single_metric_into_branch_series() -> None:
    metadata = _meta(
        [
            ColumnMeta(
                name="month",
                display_label="Month",
                type="date",
                is_dimension=True,
            ),
            ColumnMeta(
                name="branch_id",
                display_label="Branch Id",
                type="number",
                is_dimension=True,
            ),
            ColumnMeta(
                name="total_applications",
                display_label="Applications",
                type="number",
                is_metric=True,
            ),
        ],
        primary_metric="total_applications",
        primary_dimension="branch_id",
        time_column="month",
    )

    props = _map_line_chart(
        data=[
            {"month": "2025-01-01", "branch_id": 1, "total_applications": 10},
            {"month": "2025-01-01", "branch_id": 2, "total_applications": 20},
            {"month": "2025-02-01", "branch_id": 1, "total_applications": 11},
            {"month": "2025-02-01", "branch_id": 2, "total_applications": 19},
        ],
        metadata=metadata,
    )

    assert props["xKey"] == "month"
    assert props["xLabel"] == "Month"
    assert props["yLabel"] == "Applications"
    assert len(props["lines"]) == 2

    line_keys = {line["name"]: line["dataKey"] for line in props["lines"]}
    assert set(line_keys.keys()) == {"Branch 1", "Branch 2"}

    assert props["data"] == [
        {
            "month": "Jan 2025",
            line_keys["Branch 1"]: 10,
            line_keys["Branch 2"]: 20,
        },
        {
            "month": "Feb 2025",
            line_keys["Branch 1"]: 11,
            line_keys["Branch 2"]: 19,
        },
    ]


def test_line_chart_keeps_metric_series_when_multiple_metrics_exist() -> None:
    metadata = _meta(
        [
            ColumnMeta(
                name="month",
                display_label="Month",
                type="date",
                is_dimension=True,
            ),
            ColumnMeta(
                name="total_applications",
                display_label="Applications",
                type="number",
                is_metric=True,
            ),
            ColumnMeta(
                name="approved_count",
                display_label="Approved",
                type="number",
                is_metric=True,
            ),
        ],
        primary_metric="total_applications",
        time_column="month",
    )

    props = _map_line_chart(
        data=[
            {
                "month": "2025-01-01",
                "total_applications": 30,
                "approved_count": 18,
            },
            {
                "month": "2025-02-01",
                "total_applications": 28,
                "approved_count": 17,
            },
        ],
        metadata=metadata,
    )

    assert [line["dataKey"] for line in props["lines"]] == [
        "total_applications",
        "approved_count",
    ]
    assert props["data"][0]["month"] == "Jan 2025"
    assert props["data"][1]["month"] == "Feb 2025"
