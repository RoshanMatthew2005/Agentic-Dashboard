"""Agent 10: Insight Generator — summarize data and generate AI-driven insight cards."""

import json
import statistics
from typing import Any, Optional

import structlog

from backend.agents.base import BaseAgent
from backend.models.data_quality import DataMetadata
from backend.models.insight import InsightCard
from backend.models.state import LoanState

logger = structlog.get_logger()


def _compute_column_stats(
    rows: list[dict[str, Any]], col: str,
) -> dict[str, Any]:
    """
    Compute summary statistics for a numeric column.

    Returns dict with min, max, mean, count, and optionally
    first, last, trend, change_pct for multi-value columns.
    """
    values = [
        float(row[col]) for row in rows
        if row.get(col) is not None
        and not isinstance(row.get(col), bool)
        and isinstance(row.get(col), (int, float))
    ]
    if not values:
        return {}

    stats: dict[str, Any] = {
        "min": round(min(values), 2),
        "max": round(max(values), 2),
        "mean": round(statistics.mean(values), 2),
        "count": len(values),
    }

    if len(values) >= 2:
        stats["first"] = round(values[0], 2)
        stats["last"] = round(values[-1], 2)

        # Simple trend detection: compare first-half mean to second-half mean
        mid = len(values) // 2
        first_half = statistics.mean(values[:mid])
        second_half = statistics.mean(values[mid:])

        if second_half > first_half * 1.05:
            stats["trend"] = "increasing"
        elif second_half < first_half * 0.95:
            stats["trend"] = "decreasing"
        else:
            stats["trend"] = "stable"

        # Percentage change (first-half to second-half)
        if first_half != 0:
            stats["change_pct"] = round(
                (second_half - first_half) / abs(first_half) * 100, 1
            )

    return stats


def _build_data_summary(
    rows: list[dict[str, Any]],
    metadata: Optional[DataMetadata],
) -> str:
    """
    Build a compact text summary of the data for the LLM prompt.

    Includes row/column counts, date range, per-metric stats,
    and a sample of the actual rows.
    """
    if not rows:
        return "Dataset: EMPTY (0 rows)"

    col_names = sorted(rows[0].keys()) if rows else []
    lines = [
        f"Dataset: {len(rows)} rows, {len(col_names)} columns {col_names}",
    ]

    if metadata:
        # Date range from time column
        if metadata.time_column:
            dates = [
                row.get(metadata.time_column) for row in rows
                if row.get(metadata.time_column) is not None
            ]
            if dates:
                lines.append(f"Date range: {dates[0]} — {dates[-1]}")

        lines.append("Key stats:")

        # Per-metric column stats
        for cm in metadata.columns:
            if cm.is_metric:
                stats = _compute_column_stats(rows, cm.name)
                if stats:
                    parts = [
                        f"min={stats['min']}", f"max={stats['max']}",
                        f"mean={stats['mean']}",
                    ]
                    if "last" in stats:
                        parts.append(f"latest={stats['last']}")
                    if "trend" in stats:
                        parts.append(f"trend={stats['trend']}")
                    if "change_pct" in stats:
                        parts.append(f"change={stats['change_pct']}%")
                    lines.append(
                        f"  {cm.display_label} ({cm.name}): "
                        f"{', '.join(parts)}"
                    )
    else:
        # No metadata — summarize all numeric-looking columns
        for col in col_names:
            stats = _compute_column_stats(rows, col)
            if stats:
                parts = [
                    f"min={stats['min']}", f"max={stats['max']}",
                    f"mean={stats['mean']}",
                ]
                if "trend" in stats:
                    parts.append(f"trend={stats['trend']}")
                lines.append(f"  {col}: {', '.join(parts)}")

    # Include data sample for context
    if len(rows) <= 5:
        lines.append(f"All data: {json.dumps(rows, default=str)}")
    else:
        lines.append(f"First 3 rows: {json.dumps(rows[:3], default=str)}")
        lines.append(f"Last 2 rows: {json.dumps(rows[-2:], default=str)}")

    return "\n".join(lines)


class InsightAgent(BaseAgent):
    """Generate AI-driven insight cards from normalized data."""

    def __init__(self):
        super().__init__("insight_system.txt")

    async def run(self, state: LoanState) -> LoanState:
        """
        Generate 2-4 insight cards from normalized data.

        Args:
            state: Pipeline state with normalized_data and data_metadata populated.

        Returns:
            Updated state with insights populated.
        """
        # Handle empty data — no LLM call needed
        if not state.normalized_data:
            logger.warning("insight_no_data")
            state.insights = [
                InsightCard(
                    title="No Data Available",
                    body=(
                        "The query returned no results for the specified "
                        "criteria. Try broadening your date range or "
                        "adjusting filters."
                    ),
                    severity="neutral",
                )
            ]
            return state

        data_summary = _build_data_summary(
            state.normalized_data, state.data_metadata,
        )

        intent = "summary"
        if state.enriched_context:
            intent = state.enriched_context.resolved_intent

        user_prompt = "\n".join([
            "## Data Summary",
            data_summary,
            "",
            f"## Query Intent: {intent}",
            f"## Original Query: {state.prompt}",
            "",
            "Generate 2-4 InsightCard objects as a JSON array.",
        ])

        try:
            data = await self.call_llm_json(
                user_prompt=user_prompt, state=state,
            )
        except Exception as e:
            logger.error("insight_llm_failed", error=str(e))
            state.insights = self._generate_fallback_insights(
                state.normalized_data, state.data_metadata,
            )
            return state

        # Parse LLM response — expect a JSON array of InsightCard dicts,
        # but also handle a single flat InsightCard dict.
        try:
            if isinstance(data, list):
                cards_data = data
            elif isinstance(data, dict) and "title" in data:
                cards_data = [data]
            elif isinstance(data, dict):
                cards_data = data.get("insights", data.get("cards", []))
            else:
                cards_data = []
            insights = [InsightCard.model_validate(c) for c in cards_data]
        except Exception as e:
            logger.error(
                "insight_validation_failed",
                error=str(e),
                raw_data=str(data)[:500],
            )
            state.insights = self._generate_fallback_insights(
                state.normalized_data, state.data_metadata,
            )
            return state

        # Cap at 4 insights
        state.insights = insights[:4]

        logger.info(
            "insights_generated",
            count=len(state.insights),
            severities=[i.severity for i in state.insights],
        )

        return state

    @staticmethod
    def _generate_fallback_insights(
        rows: list[dict[str, Any]],
        metadata: Optional[DataMetadata],
    ) -> list[InsightCard]:
        """
        Generate basic programmatic insights when LLM fails.

        Produces 1-2 insights based on row count and primary metric stats.
        """
        insights: list[InsightCard] = []

        if not rows:
            return [InsightCard(
                title="No Data Available",
                body="The query returned no results.",
                severity="neutral",
            )]

        # Insight 1: Row count summary
        insights.append(InsightCard(
            title=f"{len(rows)} Records Found",
            body=f"Your query returned {len(rows)} data points for analysis.",
            severity="neutral",
        ))

        # Insight 2: Primary metric summary (if available)
        if metadata and metadata.primary_metric:
            stats = _compute_column_stats(rows, metadata.primary_metric)
            if stats:
                label = metadata.primary_metric.replace("_", " ").title()
                trend = stats.get("trend", "stable")
                change = stats.get("change_pct")

                severity = "neutral"
                delta_dir = "flat"
                if trend == "increasing":
                    severity = "positive"
                    delta_dir = "up"
                elif trend == "decreasing":
                    severity = "negative"
                    delta_dir = "down"

                body = (
                    f"{label} ranges from {stats['min']} to {stats['max']} "
                    f"(avg: {stats['mean']})."
                )
                if change is not None:
                    body += f" Overall change: {change:+.1f}%."

                insights.append(InsightCard(
                    title=f"{label} is {trend.title()}",
                    body=body,
                    severity=severity,
                    metric=metadata.primary_metric,
                    delta=change,
                    delta_direction=delta_dir,
                ))

        return insights


# Module-level convenience for flow integration
_agent = InsightAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the Insight Generator agent."""
    return await _agent.run(state)
