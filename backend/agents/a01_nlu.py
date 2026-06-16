"""Agent 01: NLU (Natural Language Understanding) — parse prompts into structured intent."""

import re

import structlog

from backend.agents.base import BaseAgent
from backend.agents.a02_context import _looks_like_llm_followup_chip
from backend.models.nlu import NLUOutput, TemporalReference
from backend.models.state import LoanState
from backend.services.schema_registry import get_discovered_nlu_hints
from backend.services.term_normalizer import normalize_prompt

logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# Known schema terms for entity grounding pre-check (warn-only, never blocks)
# ---------------------------------------------------------------------------

_KNOWN_SCHEMA_TERMS: frozenset[str] = frozenset({
    # Tables
    "leads", "lead_interactions", "loan_applications", "disbursements",
    "operations_metrics", "risk_assessments", "defaults", "portfolio_risk",
    "users", "conversations", "pipeline_runs", "security_events", "agent_steps",
    # Numeric metrics
    "amount", "approved_amount", "requested_amount", "total_disbursed",
    "risk_score", "credit_score", "npa_percentage", "npa_amount",
    "processing_days", "interest_rate", "debt_to_income", "recovery_amount",
    "outstanding", "days_overdue", "total_exposure", "provision_amount",
    "avg_risk_score", "npa_rate", "approval_rate", "rejection_rate",
    "conversion_rate", "duration_seconds", "tenure_months", "installment_amount",
    # Dimensions
    "branch_id", "product_type", "status", "source", "officer_id",
    "agent_id", "risk_category", "recommendation", "model_version",
    "month", "type", "outcome", "method", "lead_status", "default_status",
    # Normalised aliases (from term_normalizer)
    "non_performing_asset", "processing_time", "written_off",
    "loan_to_value", "count", "total", "average", "rate",
    # Common informal values still in domain
    "personal", "home", "gold", "auto", "education",
    "disbursed", "submitted", "rejected", "under_review",
    "active", "recovered", "written_off",
    "very_high", "high", "medium", "low",
    "approve", "reject", "manual_review",
    "website", "referral", "walk_in", "social_media", "campaign",
})


_TEMPORAL_DIMS = re.compile(
    r"\b(by\s+month|by\s+quarter|by\s+year|by\s+week|by\s+day"
    r"|per\s+month|per\s+quarter|per\s+year"
    r"|over\s+time|month\s+by\s+month|monthly\s+trend|quarterly\s+trend"
    r"|year\s+over\s+year|month\s+over\s+month"
    r"|trending|trend\s+of|trend\s+for|trend\s+in)\b",
    re.IGNORECASE,
)
_TOP_N = re.compile(r"\b(top|bottom)\s+\d+\b", re.IGNORECASE)
_SUPERLATIVE = re.compile(r"\b(highest|lowest|most|least|best|worst)\b", re.IGNORECASE)
_COMPARISON_KW = re.compile(r"\b(versus|vs\.?|compare|compared\s+to|compared\s+with)\b", re.IGNORECASE)
_DISTRIBUTION_KW = re.compile(r"\b(distinct|unique|distribution|breakdown|proportion|percentage\s+of)\b", re.IGNORECASE)
_GROUP_DIM = re.compile(
    r"\bby\s+(branch|product|status|source|officer|type|category|method|risk_category|risk\s+category)\b",
    re.IGNORECASE,
)
_TEMPORAL_GROUP = re.compile(r"\bby\s+(month|quarter|year|week|day)\b", re.IGNORECASE)


_EACH_TEMPORAL = re.compile(
    r"\b(each|every|per)\s+(month|quarter|year|week|day)\b",
    re.IGNORECASE,
)
_EACH_DIMENSION = re.compile(
    r"\b(each|every|from\s+each)\s+"
    r"(source|branch|product|status|category|method|officer|type|agent)\b",
    re.IGNORECASE,
)
_SINGLE_VALUE_SUPERLATIVE = re.compile(
    r"\b(highest|lowest|maximum|minimum|max|min)\s+\w+(\s+\w+)?\s+"
    r"(recorded|for\s+any|in\s+the\s+\w+|across\s+all)\b",
    re.IGNORECASE,
)
_LIST_TERSE = re.compile(r"^\s*list\s+\w+", re.IGNORECASE)


def _deterministic_intent_hint(prompt: str) -> tuple[str | None, float]:
    """Keyword-based intent pre-classifier to guard against LLM variance."""
    # Strip colon-prefix headers like "Operations metrics: total apps by month"
    m = re.match(r"^[A-Z][^:]{3,50}:\s+(.+)$", prompt)
    analyzable = m.group(1) if m else prompt
    lower = analyzable.lower()

    # 0. "Versus / vs / compare" wins over everything (explicit comparison signal)
    if _COMPARISON_KW.search(lower):
        return ("comparison", 0.90)

    # 1. "Top N / Bottom N" → ranking (very strong)
    if _TOP_N.search(lower):
        return ("ranking", 0.90)

    # 2. Single-value superlatives → kpi (not ranking)
    #    "Highest credit score recorded", "Minimum processing days for any application"
    if _SINGLE_VALUE_SUPERLATIVE.search(lower):
        return ("kpi", 0.85)

    # 3. "Each/every/per <temporal>" anywhere → trend
    #    Catches "interactions occurred each month", not just "by month"
    if _EACH_TEMPORAL.search(lower):
        return ("trend", 0.85)

    # 4. Normal "by month/quarter/year", "over time", "trend" → trend
    if _TEMPORAL_DIMS.search(lower):
        return ("trend", 0.85)

    # 5. "How did X change" → trend
    if re.search(r"\bhow\s+did\b.*\bchange\b", lower):
        return ("trend", 0.85)

    # 6. "Each/every/per <non-temporal dimension>" → distribution
    #    "How many leads came from each source"
    if _EACH_DIMENSION.search(lower):
        return ("distribution", 0.80)

    # 7. Plain superlatives without "recorded"/"any" → ranking
    if _SUPERLATIVE.search(lower):
        return ("ranking", 0.80)

    # 8. "distinct / unique / distribution / breakdown" → distribution
    if _DISTRIBUTION_KW.search(lower):
        if not _TEMPORAL_GROUP.search(lower):
            return ("distribution", 0.80)

    # 9. "by branch/product/status/source" (no temporal) → comparison
    if _GROUP_DIM.search(lower) and not _TEMPORAL_GROUP.search(lower):
        return ("comparison", 0.75)

    # 10. "List X" (terse command, no by/per/each) → detail
    if _LIST_TERSE.search(lower) and not re.search(r"\bby\s+\w+", lower):
        return ("detail", 0.75)

    # 11. "What is the total/average/overall/current X" (no group_by) → kpi
    if re.search(r"\bwhat\s+is\s+the\s+(total|average|avg|overall|current)\b", lower):
        if not re.search(r"\bby\s+\w+", lower):
            return ("kpi", 0.75)

    # 12. "How many X (total/overall/in total)" → kpi
    if re.search(r"\bhow\s+many\b.*\b(total|overall|in\s+total)\b", lower):
        if not re.search(r"\bby\s+\w+", lower):
            return ("kpi", 0.75)

    # 13. "Show me all/every X where/with/above/below" → detail
    if re.search(r"\bshow\s+me\s+(all|every)\b.*\b(where|with|above|below|over|under)\b", lower):
        return ("detail", 0.75)

    return (None, 0.0)


def _ground_entities(nlu_output: NLUOutput) -> list[str]:
    """Return entity values not found in known schema terms (potential hallucinations)."""
    unknown: list[str] = []
    for ent in nlu_output.entities:
        if isinstance(ent, dict):
            val = ent.get("value", "")
        else:
            val = getattr(ent, "value", "")
        if val and val.lower() not in _KNOWN_SCHEMA_TERMS:
            unknown.append(val)
    return unknown


def _build_fallback(prompt: str, reason: str) -> NLUOutput:
    """Build a low-confidence fallback NLUOutput."""
    return NLUOutput(
        intent="summary",
        entities=[],
        filters=[],
        confidence=0.0,
        ambiguities=[reason],
    )


class NLUAgent(BaseAgent):
    """Parse user prompts into structured NLUOutput."""

    def __init__(self):
        super().__init__("nlu_system.txt")
        self._base_system_prompt = self.system_prompt

    def _get_system_prompt(self) -> str:
        """Build system prompt with dynamically discovered entity hints."""
        hints = get_discovered_nlu_hints()
        if not hints or not hints.get("objects"):
            return self._base_system_prompt

        objects = ", ".join(hints.get("objects", [])[:20])
        dimensions = ", ".join(hints.get("dimensions", [])[:20])
        metrics = ", ".join(hints.get("metrics", [])[:20])

        dynamic_section = (
            "\n\n## Available Database Entities (auto-discovered)\n\n"
            f"- **Objects** (table names): {objects}\n"
            f"- **Dimensions** (grouping fields): {dimensions}\n"
            f"- **Metrics** (numeric columns): {metrics}\n"
            "\nUse these actual names when extracting entities. "
            "Prefer exact column/table names from this list over generic terms."
        )

        return self._base_system_prompt + dynamic_section

    async def run(self, state: LoanState) -> LoanState:
        """Parse the user prompt into structured NLU output."""
        # Guard: empty prompt
        if not state.prompt or not state.prompt.strip():
            logger.warning("nlu_empty_prompt")
            state.nlu = _build_fallback(state.prompt, "empty_prompt")
            return state

        # Expand synonyms/acronyms before sending to LLM
        normalized = normalize_prompt(state.prompt)
        if normalized != state.prompt:
            logger.debug("nlu_prompt_normalized", original=state.prompt, normalized=normalized)

        # Chip-aware: inject system note for follow-up chip prompts
        user_prompt = normalized
        if _looks_like_llm_followup_chip(state.prompt):
            user_prompt = (
                "[SYSTEM NOTE: This prompt is a follow-up suggestion chip from the "
                "previous turn. The user is requesting a continuation or drill-down "
                "of the prior query. Extract the NEW intent/entities from this chip, "
                "but set confidence >= 0.7 since the user explicitly chose this "
                "suggestion.]\n\n" + normalized
            )
            logger.info("nlu_chip_detected", prompt=state.prompt[:100])

        # Call LLM with dynamically enriched system prompt
        self.system_prompt = self._get_system_prompt()
        try:
            data = await self.call_llm_json(
                user_prompt=user_prompt,
                state=state,
            )
        except Exception as e:
            logger.error("nlu_llm_failed", error=str(e))
            state.nlu = _build_fallback(state.prompt, f"llm_error: {type(e).__name__}")
            return state

        # Parse into NLUOutput with Pydantic validation
        try:
            if data.get("temporal") and isinstance(data["temporal"], dict):
                data["temporal"] = TemporalReference(**data["temporal"])
            nlu_output = NLUOutput.model_validate(data)
        except Exception as e:
            logger.error(
                "nlu_validation_failed",
                error=str(e),
                raw_data=str(data)[:500],
            )
            state.nlu = _build_fallback(state.prompt, f"validation_error: {str(e)[:100]}")
            return state

        # Deterministic intent guard: override LLM when keyword signal is strong
        hint_intent, hint_conf = _deterministic_intent_hint(state.prompt)
        if (
            hint_intent
            and hint_conf >= 0.80
            and nlu_output.intent != hint_intent
            and nlu_output.confidence < 0.85
        ):
            logger.warning(
                "nlu_intent_override",
                llm_intent=nlu_output.intent,
                hint_intent=hint_intent,
                hint_confidence=hint_conf,
                llm_confidence=nlu_output.confidence,
            )
            nlu_output.intent = hint_intent

        # Entity grounding: flag unknown entity values (warn-only, never blocks)
        unknown_entities = _ground_entities(nlu_output)
        if unknown_entities:
            logger.warning("nlu_ungrounded_entities", entities=unknown_entities)
            state.errors.append({
                "agent": "nlu",
                "type": "entity_ungrounded",
                "severity": "warn",
                "message": f"Unrecognised entity values: {unknown_entities}",
            })

        # Confidence routing: flag low-confidence for downstream (A15 can add clarification)
        if nlu_output.confidence < 0.6:
            logger.warning(
                "nlu_low_confidence",
                confidence=nlu_output.confidence,
                intent=nlu_output.intent,
                ambiguities=nlu_output.ambiguities,
            )
            state.errors.append({
                "agent": "nlu",
                "type": "low_confidence",
                "severity": "warn",
                "message": (
                    f"NLU confidence {nlu_output.confidence:.2f} < 0.6 "
                    f"for intent '{nlu_output.intent}'"
                ),
            })

        state.nlu = nlu_output

        logger.info(
            "nlu_parsed",
            intent=nlu_output.intent,
            entity_count=len(nlu_output.entities),
            has_temporal=nlu_output.temporal is not None,
            filter_count=len(nlu_output.filters),
            confidence=nlu_output.confidence,
            ambiguities=nlu_output.ambiguities,
        )

        return state


# Module-level convenience for flow integration
_agent = NLUAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the NLU agent."""
    return await _agent.run(state)
