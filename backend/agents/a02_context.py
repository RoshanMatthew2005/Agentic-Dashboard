"""Agent 02: Context Enrichment — resolve pronouns, inherit temporal, apply business rules."""

import json
import re
from datetime import datetime, timezone

import asyncpg
import structlog

from backend.agents.base import BaseAgent
from backend.config import settings
from backend.models.nlu import EnrichedContext, NLUOutput, TemporalReference
from backend.models.state import LoanState
from backend.services.widget_preference import (
    normalize_widget_type,
    resolve_preferred_widget,
)

logger = structlog.get_logger()

# Metric aliases: user-friendly terms → canonical metric names
METRIC_ALIASES: dict[str, str] = {
    "disbursement efficiency": "approval_rate",
    "loan efficiency": "approval_rate",
    "turnaround time": "processing_time",
    "tat": "processing_time",
    "bad loans": "defaults",
    "non-performing": "npa",
    "non performing assets": "npa",
    "new business": "applications",
    "pipeline": "applications",
    "conversion": "conversion_rate",
    "success rate": "approval_rate",
}

# Pronoun indicators — words that suggest the user is referring to a previous query
_PRONOUN_WORDS = {"it", "that", "those", "them", "this", "these", "they", "same"}

# Continuation indicators — compiled patterns with word boundaries to avoid
# substring false positives (e.g. "now" matching "know").
_CONTINUATION_PATTERNS = [
    re.compile(r'\b' + re.escape(w) + r'\b', re.IGNORECASE)
    for w in ["over time", "by month", "by quarter", "by week", "trending", "now", "trend"]
]

# Session staleness threshold (seconds)
_SESSION_STALE_SECONDS = 3600  # 60 minutes


def _get_audit_db_url() -> str:
    """Get the asyncpg-compatible connection URL for the audit database."""
    return settings.audit_db_url.replace("postgresql+asyncpg://", "postgresql://")


async def _fetch_conversation_history(
    session_id: str, limit: int = 5
) -> list[dict]:
    """
    Fetch the last N conversation turns for a session from audit_db.

    Returns list of dicts with keys: turn_number, user_prompt, system_response,
    intent, entities, created_at.
    """
    if not session_id:
        return []

    try:
        dsn = _get_audit_db_url()
        conn = await asyncpg.connect(dsn, timeout=10)
        try:
            rows = await conn.fetch(
                """
                SELECT turn_number, user_prompt, system_response,
                       intent, entities, created_at
                FROM conversations
                WHERE session_id = $1
                ORDER BY turn_number DESC
                LIMIT $2
                """,
                session_id,
                limit,
            )
            return [
                {
                    "turn_number": row["turn_number"],
                    "user_prompt": row["user_prompt"],
                    "system_response": (
                        json.loads(row["system_response"])
                        if isinstance(row["system_response"], str)
                        else row["system_response"]
                    ),
                    "intent": row["intent"],
                    "entities": (
                        json.loads(row["entities"])
                        if isinstance(row["entities"], str)
                        else row["entities"]
                    ),
                    "created_at": row["created_at"],
                }
                for row in rows
            ]
        finally:
            await conn.close()
    except Exception as e:
        logger.warning("context_history_fetch_failed", error=str(e))
        return []


def _has_pronouns(prompt: str) -> bool:
    """Check if the prompt contains pronoun-like references (punctuation-safe)."""
    words = set(re.findall(r'\b\w+\b', prompt.lower()))
    return bool(words & _PRONOUN_WORDS)


def _has_continuation(prompt: str) -> bool:
    """Check if the prompt implies temporal continuation (word-boundary safe)."""
    return any(pat.search(prompt) for pat in _CONTINUATION_PATTERNS)


# Typical Agent 15 follow-up chips pasted as the next user message (no pronouns).
_LLM_FOLLOWUP_CHIP_STARTS: tuple[str, ...] = (
    "would you like",
    "would you want",
    "can you show",
    "can we see",
    "can i show",
    "do you want to see",
    "do you want to",
    "should i show",
    "shall we look",
)


def _looks_like_llm_followup_chip(prompt: str) -> bool:
    p = (prompt or "").strip().lower()
    if not p:
        return False
    head = p[:240]
    if any(head.startswith(s) for s in _LLM_FOLLOWUP_CHIP_STARTS):
        return True
    window = head[:140]
    return (
        "would you like" in window
        or "do you want to" in window
        or "can you show" in window
        or "can we see" in window
    )


def _should_merge_history_entities(prompt: str) -> bool:
    """Pronouns or pasted LLM follow-up suggestion — carry entity scope across turns."""
    return _has_pronouns(prompt) or _looks_like_llm_followup_chip(prompt)


def _merge_pronouns_entities_from_history(
    entities: list[dict],
    history: list[dict],
    prompt: str,
    applied_rules: list[str],
) -> list[dict]:
    """
    Union entity values from recent audit turns (newest first, up to 5) when the user
    refers to prior context via pronouns **or** pastes an LLM follow-up chip (often
    starts with 'Would you like...'). Multi-turn union avoids losing turn-1 scope
    when turn-2 entities are narrower (e.g. only product_type).
    """
    if not history or not _should_merge_history_entities(prompt):
        return list(entities)

    out = [dict(e) for e in entities]
    seen = {str(e.get("value", "")).lower() for e in out if e.get("value")}
    merged_from_turns: list[int] = []

    for turn in history[:5]:
        turn_entities = turn.get("entities")
        if not isinstance(turn_entities, list) or len(turn_entities) == 0:
            continue
        turn_no = int(turn["turn_number"])
        added_any = False
        for e in turn_entities:
            v = str(e.get("value", "")).lower()
            if v and v not in seen:
                out.append(dict(e))
                seen.add(v)
                added_any = True
        if added_any:
            merged_from_turns.append(turn_no)

    if merged_from_turns:
        tag = "_".join(str(t) for t in merged_from_turns[:5])
        if not entities:
            applied_rules.append(f"history_entity_resolution_turns_{tag}")
        else:
            applied_rules.append(f"history_entity_merge_turns_{tag}")
        logger.info(
            "history_entity_merge",
            turns=merged_from_turns,
            prompt_has_pronoun=_has_pronouns(prompt),
            prompt_looks_like_chip=_looks_like_llm_followup_chip(prompt),
            merged_count=len(merged_from_turns),
        )

    return out


def _inherit_filters_from_history(
    current_filters: list[dict],
    history: list[dict],
    applied_rules: list[str],
) -> list[dict]:
    """Inherit filters from the most recent turn if the current turn has none."""
    if current_filters:
        return current_filters

    for turn in history[:3]:
        resp = turn.get("system_response", {})
        if isinstance(resp, dict):
            prior_filters = resp.get("resolved_filters", [])
            if prior_filters and isinstance(prior_filters, list):
                applied_rules.append(
                    f"filter_inherited_from_turn_{turn['turn_number']}"
                )
                return list(prior_filters)

    return current_filters


def _is_session_stale(history: list[dict]) -> bool:
    """Check if the most recent conversation turn is too old (>60 min)."""
    if not history:
        return True
    most_recent = history[0]["created_at"]
    if most_recent.tzinfo is None:
        most_recent = most_recent.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    age_seconds = (now - most_recent).total_seconds()
    return age_seconds > _SESSION_STALE_SECONDS


def _apply_role_filters(
    nlu: NLUOutput, state: LoanState, applied_rules: list[str]
) -> list[dict[str, str]]:
    """
    Auto-apply role-based filters.

    - Telecaller: auto-add assigned_to = user_id for leads queries
    - Loan officer/Manager: auto-add branch_id filter if not already present
    """
    filters = list(nlu.filters)

    if state.user_role == "telecaller":
        # Check if any entity references leads
        has_leads = any(
            e.get("value") in ("leads", "new_leads", "lead_source", "conversion_rate")
            for e in nlu.entities
        )
        if has_leads:
            existing = {f.get("field") for f in filters}
            if "assigned_to" not in existing:
                filters.append({
                    "field": "assigned_to",
                    "operator": "=",
                    "value": str(state.user_id),
                })
                applied_rules.append(f"role_auto_filter_assigned_to={state.user_id}")

    elif state.user_role in ("loan_officer", "manager"):
        if state.branch_id is not None:
            existing = {f.get("field") for f in filters}
            if "branch_id" not in existing:
                filters.append({
                    "field": "branch_id",
                    "operator": "=",
                    "value": str(state.branch_id),
                })
                applied_rules.append(f"role_auto_filter_branch_id={state.branch_id}")

    return filters


def _resolve_metric_aliases(
    entities: list[dict[str, str]], applied_rules: list[str]
) -> list[dict[str, str]]:
    """Resolve metric aliases to canonical names."""
    resolved = []
    for entity in entities:
        value = entity.get("value", "").lower()
        if value in METRIC_ALIASES:
            canonical = METRIC_ALIASES[value]
            resolved.append({**entity, "value": canonical})
            applied_rules.append(f"metric_alias_{value}_to_{canonical}")
        else:
            resolved.append(entity)
    return resolved


def _passthrough(nlu: NLUOutput, state: LoanState) -> EnrichedContext:
    """Pass NLU output through unchanged (first turn or no history)."""
    applied_rules = ["passthrough"]

    # Still apply role filters and metric aliases on passthrough
    entities = _resolve_metric_aliases(list(nlu.entities), applied_rules)
    filters = _apply_role_filters(nlu, state, applied_rules)

    return EnrichedContext(
        resolved_intent=nlu.intent,
        resolved_entities=entities,
        resolved_temporal=nlu.temporal,
        resolved_filters=filters,
        resolved_group_by=list(nlu.group_by),
        resolved_sort_by=nlu.sort_by,
        resolved_limit=nlu.limit,
        resolved_preferred_widget=resolve_preferred_widget(
            nlu.preferred_widget, state.prompt
        ),
        conversation_context=[],
        applied_rules=applied_rules,
    )


class ContextAgent(BaseAgent):
    """Resolve pronouns, inherit temporal, and apply business rules using conversation history."""

    def __init__(self):
        super().__init__("context_system.txt")

    async def run(self, state: LoanState) -> LoanState:
        """
        Enrich the NLU output with conversation context.

        Args:
            state: Pipeline state with state.nlu populated.

        Returns:
            Updated state with state.enriched_context populated.
        """
        nlu = state.nlu
        if nlu is None:
            logger.warning("context_no_nlu")
            state.enriched_context = EnrichedContext(
                resolved_intent="summary",
                resolved_entities=[],
                resolved_filters=[],
                resolved_preferred_widget=resolve_preferred_widget(None, state.prompt),
                applied_rules=["no_nlu_input"],
            )
            return state

        # Fetch conversation history
        history = await _fetch_conversation_history(state.session_id)

        # Check if session is stale or no history
        if not history or _is_session_stale(history):
            if history and _is_session_stale(history):
                logger.info("context_stale_session", session_id=state.session_id)
            state.enriched_context = _passthrough(nlu, state)
            if history and _is_session_stale(history):
                state.enriched_context.applied_rules.append("stale_session_reset")
            return state

        # Determine if we need LLM-based resolution
        needs_llm = (
            _has_pronouns(state.prompt)
            or (not nlu.entities and _has_continuation(state.prompt))
            or (nlu.confidence < 0.5)
        )

        if needs_llm:
            enriched = await self._resolve_with_llm(nlu, state, history)
        else:
            enriched = self._resolve_programmatic(nlu, state, history)

        state.enriched_context = enriched

        logger.info(
            "context_enriched",
            resolved_intent=enriched.resolved_intent,
            entity_count=len(enriched.resolved_entities),
            has_temporal=enriched.resolved_temporal is not None,
            applied_rules=enriched.applied_rules,
        )

        return state

    async def _resolve_with_llm(
        self,
        nlu: NLUOutput,
        state: LoanState,
        history: list[dict],
    ) -> EnrichedContext:
        """Use LLM to resolve complex pronoun/reference ambiguities."""
        history_text = self._format_history(history)

        user_prompt = (
            f"## Current Query\n"
            f"User prompt: \"{state.prompt}\"\n\n"
            f"## Current NLU Parse\n"
            f"{json.dumps(nlu.model_dump(mode='json'), indent=2, default=str)}\n\n"
            f"## Conversation History (most recent first)\n"
            f"{history_text}\n\n"
            f"## User Context\n"
            f"Role: {state.user_role}\n"
            f"Branch ID: {state.branch_id}\n"
            f"User ID: {state.user_id}\n\n"
            f"Resolve any ambiguous references and return the enriched context JSON."
        )

        try:
            data = await self.call_llm_json(
                user_prompt=user_prompt,
                state=state,
            )

            # Parse temporal if present
            if data.get("resolved_temporal") and isinstance(data["resolved_temporal"], dict):
                data["resolved_temporal"] = TemporalReference(**data["resolved_temporal"])

            enriched = EnrichedContext.model_validate(data)

            llm_pw = normalize_widget_type(enriched.resolved_preferred_widget)
            fallback_pw = resolve_preferred_widget(nlu.preferred_widget, state.prompt)
            enriched.resolved_preferred_widget = llm_pw or fallback_pw

            # Add conversation context
            enriched.conversation_context = [
                {"turn": h["turn_number"], "prompt": h["user_prompt"], "intent": h.get("intent")}
                for h in history[:5]
            ]

            # Apply role filters and metric aliases on top of LLM resolution.
            # Build a temporary NLUOutput from *enriched* data so that
            # _apply_role_filters starts from LLM-resolved filters/entities
            # rather than the original NLU output.
            applied = list(enriched.applied_rules)
            merged_entities = _merge_pronouns_entities_from_history(
                list(enriched.resolved_entities or []),
                history,
                state.prompt,
                applied,
            )
            enriched.resolved_entities = _resolve_metric_aliases(
                merged_entities, applied
            )
            # Inherit filters from prior turn if LLM returned empty
            llm_filters = list(enriched.resolved_filters or [])
            llm_filters = _inherit_filters_from_history(llm_filters, history, applied)
            enriched.resolved_filters = llm_filters

            temp_nlu = NLUOutput(
                intent=enriched.resolved_intent,
                entities=enriched.resolved_entities,
                filters=enriched.resolved_filters,
                confidence=nlu.confidence,
            )
            enriched.resolved_filters = _apply_role_filters(temp_nlu, state, applied)
            enriched.applied_rules = applied

            return enriched

        except Exception as e:
            logger.warning("context_llm_resolution_failed", error=str(e))
            return self._resolve_programmatic(nlu, state, history)

    def _resolve_programmatic(
        self,
        nlu: NLUOutput,
        state: LoanState,
        history: list[dict],
    ) -> EnrichedContext:
        """Programmatic context resolution without LLM call."""
        applied_rules: list[str] = []
        entities = list(nlu.entities or [])
        temporal = nlu.temporal
        filters = list(nlu.filters)
        group_by = list(nlu.group_by)
        sort_by = nlu.sort_by
        limit = nlu.limit
        intent = nlu.intent

        # 1. Pronoun resolution — copy or merge entities from most recent turn
        entities = _merge_pronouns_entities_from_history(
            entities, history, state.prompt, applied_rules
        )

        # 2. Temporal inheritance
        if temporal is None and _has_continuation(state.prompt):
            inherited = False
            for turn in history:
                resp = turn.get("system_response", {})
                if isinstance(resp, dict) and resp.get("temporal"):
                    try:
                        temporal = TemporalReference(**resp["temporal"])
                        applied_rules.append(
                            f"temporal_inherited_from_turn_{turn['turn_number']}"
                        )
                        inherited = True
                        break
                    except Exception:
                        pass
            if not inherited:
                temporal = TemporalReference(
                    type="relative",
                    start="last_6_months",
                    granularity="month",
                )
                applied_rules.append("temporal_default_last_6_months")

        # 3. Resolve metric aliases
        entities = _resolve_metric_aliases(entities, applied_rules)

        # 4. Inherit filters from prior turn if current turn has none
        filters = _inherit_filters_from_history(filters, history, applied_rules)

        # 5. Apply role-based auto-filters
        temp_nlu = NLUOutput(
            intent=intent,
            entities=entities,
            filters=filters,
            confidence=nlu.confidence,
        )
        filters = _apply_role_filters(temp_nlu, state, applied_rules)

        # Build conversation context summary
        conversation_context = [
            {"turn": h["turn_number"], "prompt": h["user_prompt"], "intent": h.get("intent")}
            for h in history[:5]
        ]

        if not applied_rules:
            applied_rules.append("no_resolution_needed")

        return EnrichedContext(
            resolved_intent=intent,
            resolved_entities=entities,
            resolved_temporal=temporal,
            resolved_filters=filters,
            resolved_group_by=group_by,
            resolved_sort_by=sort_by,
            resolved_limit=limit,
            resolved_preferred_widget=resolve_preferred_widget(
                nlu.preferred_widget, state.prompt
            ),
            conversation_context=conversation_context,
            applied_rules=applied_rules,
        )

    @staticmethod
    def _format_history(history: list[dict]) -> str:
        """Format conversation history for the LLM prompt."""
        lines = []
        for turn in history[:5]:
            lines.append(
                f"Turn {turn['turn_number']}: \"{turn['user_prompt']}\"\n"
                f"  Intent: {turn.get('intent', 'unknown')}\n"
                f"  Entities: {json.dumps(turn.get('entities') or [])}"
            )
        return "\n".join(lines) if lines else "No previous conversation history."


# Module-level convenience for flow integration
_agent = ContextAgent()


async def run(state: LoanState) -> LoanState:
    """Module-level entry point for the Context agent."""
    return await _agent.run(state)
