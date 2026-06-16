"""NLU and context enrichment models."""

from pydantic import BaseModel, Field
from typing import Optional


class TemporalReference(BaseModel):
    type: str                            # "absolute", "relative", "range"
    start: Optional[str] = None          # ISO date or relative like "last_quarter"
    end: Optional[str] = None
    granularity: str = "month"           # day, week, month, quarter, year


class NLUOutput(BaseModel):
    intent: str                          # trend, comparison, ranking, detail, summary, kpi, distribution
    sub_intent: Optional[str] = None     # e.g., "time_series", "top_n", "breakdown"
    entities: list[dict[str, str]]       # [{"type": "metric", "value": "disbursements"}, ...]
    temporal: Optional[TemporalReference] = None
    filters: list[dict[str, str]]        # [{"field": "branch_id", "operator": "=", "value": "5"}]
    group_by: list[str] = []             # ["product_type", "branch_id"]
    sort_by: Optional[str] = None        # "amount_desc", "date_asc"
    limit: Optional[int] = None          # top N
    confidence: float = Field(ge=0.0, le=1.0)
    ambiguities: list[str] = []          # Fields the model was uncertain about
    preferred_widget: Optional[str] = None  # line_chart, bar_chart, ... if user asked


class EnrichedContext(BaseModel):
    resolved_intent: str
    resolved_entities: list[dict[str, str]]
    resolved_temporal: Optional[TemporalReference] = None
    resolved_filters: list[dict[str, str]]
    resolved_group_by: list[str] = []
    resolved_sort_by: Optional[str] = None
    resolved_limit: Optional[int] = None
    resolved_preferred_widget: Optional[str] = None  # honors user chart request; None = auto
    conversation_context: list[dict] = []   # Last N turns
    applied_rules: list[str] = []           # Which business rules were applied
