"""Agent 15: Response Composer — LLM-generated natural language summary."""

import structlog

from backend.agents.base import BaseAgent
from backend.flow.error_handler import errors_blocking_response_composer
from backend.models.state import LoanState
from backend.services.llm import LLMError

logger = structlog.get_logger()

# Widget type -> natural language descriptor
_WIDGET_PHRASES: dict[str, str] = {
    "line_chart":  "a line chart",
    "bar_chart":   "a bar chart",
    "stacked_bar": "a stacked bar chart",
    "pie_chart":   "a pie chart",
    "kpi_card":    "KPI cards",
    "data_table":  "a table",
    "scatter":     "a scatter plot",
    "heatmap":     "a heatmap",
}


class ResponseAgent(BaseAgent):
    """Generate natural-language response text and follow-up suggestion."""

    def __init__(self) -> None:
        super().__init__("response_system.txt")

    async def run(self, state: LoanState) -> LoanState:
        """
        Compose response_text and follow_up for the completed pipeline run.

        Args:
            state: Pipeline state with widget_spec, insights, and metadata.

        Returns:
            Updated state with response_text and follow_up populated.
        """
        # --- Guard: real pipeline failures only (not NLU/planner diagnostics or validation fallbacks) ---
        fatal_errors = errors_blocking_response_composer(state)
        if fatal_errors:
            state.response_text = (
                "I encountered an issue processing your query. "
                "Please try rephrasing or adjusting your filters."
            )
            state.follow_up = "Would you like to try a simpler query?"
            logger.warning(
                "response_pipeline_error",
                error_count=len(fatal_errors),
            )
            return state

        # --- Guard: ranking/detail vs aggregate-only result (mismatch_guard) ---
        mismatch = next(
            (e for e in state.errors if e.get("agent") == "mismatch_guard"),
            None,
        )
        if mismatch:
            state.response_text = (
                "I couldn't retrieve the individual records you asked for "
                "(for example a ranked list or detailed rows). The query returned "
                "only an aggregate count. Try asking for specific columns in a table, "
                "e.g. application id and approved amount, with an explicit limit."
            )
            state.follow_up = (
                "Would you like a table of the top N applications with application_id, "
                "applicant_name, and approved_amount?"
            )
            logger.warning("response_mismatch_guard", error=mismatch.get("error"))
            return state

        # --- Guard: empty data ---
        if not state.normalized_data:
            state.response_text = (
                "I wasn't able to find any data matching your query. "
                "Try broadening the date range or adjusting filters."
            )
            state.follow_up = "Would you like to try a different time period?"
            logger.warning("response_empty_data")
            return state

        # --- Build user prompt ---
        user_prompt = self._build_prompt(state)

        # --- LLM call ---
        try:
            result = await self.call_llm_json(user_prompt, state)
            state.response_text = result.get("text", "")
            state.follow_up = (
                result.get("followUp")
                or result.get("follow_up")
                or "Would you like to explore this further?"
            )

            if not state.response_text:
                raise ValueError("Empty text in LLM response")

            logger.info(
                "response_composed",
                widget_type=state.widget_spec.type if state.widget_spec else "unknown",
                has_follow_up=bool(state.follow_up),
                response_length=len(state.response_text),
            )

        except (LLMError, ValueError, KeyError) as exc:
            logger.warning("response_llm_failed", error=str(exc))
            state.response_text, state.follow_up = self._build_fallback(state)

        return state

    def _build_prompt(self, state: LoanState) -> str:
        """Construct the user prompt with all context for the LLM."""
        widget_type = (
            state.widget_spec.type if state.widget_spec else "data_table"
        )
        widget_title = (
            state.widget_spec.title if state.widget_spec else "Results"
        )
        widget_phrase = _WIDGET_PHRASES.get(widget_type, "a chart")

        intent = "summary"
        if state.enriched_context:
            intent = state.enriched_context.resolved_intent

        # Top insight
        top_insight = ""
        if state.insights:
            top_insight = (
                f"Top insight: [{state.insights[0].severity.upper()}] "
                f"{state.insights[0].title} -- {state.insights[0].body}"
            )
            if state.insights[0].delta is not None:
                delta_str = f" (delta: {state.insights[0].delta}%"
                if state.insights[0].delta_direction:
                    delta_str += f" {state.insights[0].delta_direction}"
                delta_str += ")"
                top_insight += delta_str

        # Data summary
        row_count = len(state.normalized_data)
        primary_metric = ""
        primary_dimension = ""
        if state.data_metadata:
            primary_metric = state.data_metadata.primary_metric or ""
            primary_dimension = state.data_metadata.primary_dimension or ""

        # Confidence flag
        confidence_low = (
            state.nlu is not None and state.nlu.confidence < 0.7
        )

        additional_insights = (
            "\n".join(
                f"- [{c.severity.upper()}] {c.title}: {c.body}"
                for c in state.insights[1:]
            )
            if len(state.insights) > 1
            else "(none)"
        )

        return f"""User query: "{state.prompt}"

Intent: {intent}
Widget type: {widget_type} ({widget_phrase})
Widget title: {widget_title}
Data rows: {row_count}
Primary metric: {primary_metric}
Primary dimension: {primary_dimension}

{top_insight}

Additional insights:
{additional_insights}

confidence_low: {str(confidence_low).lower()}
"""

    def _build_fallback(self, state: LoanState) -> tuple[str, str]:
        """
        Programmatic fallback when LLM call fails.

        Returns (response_text, follow_up) without calling the LLM.
        """
        widget_type = (
            state.widget_spec.type if state.widget_spec else "data_table"
        )
        widget_phrase = _WIDGET_PHRASES.get(widget_type, "a visualization")
        title = state.widget_spec.title if state.widget_spec else "the results"

        text = f"Here is {widget_phrase} showing {title}."
        if state.insights:
            text += f" {state.insights[0].body}"
        text += f" The result contains {len(state.normalized_data)} records."

        follow_up = "Would you like to see this broken down further?"
        if state.enriched_context:
            intent = state.enriched_context.resolved_intent
            if intent == "trend":
                follow_up = "Would you like to compare this with the previous period?"
            elif intent == "ranking":
                follow_up = "Would you like to drill into the top performer?"
            elif intent == "comparison":
                follow_up = "Would you like to see the trend over time?"

        return text, follow_up


# Module-level convenience for flow integration
_agent = ResponseAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the Response agent."""
    return await _agent.run(state)
