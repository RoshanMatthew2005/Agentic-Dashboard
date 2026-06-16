"""Pipeline state model — central data contract for all 16 agents."""

from pydantic import BaseModel, Field
from typing import Any, Optional
from datetime import datetime, timezone
import uuid

from backend.models.nlu import NLUOutput, EnrichedContext
from backend.models.query_plan import SchemaInfo, QueryExecutionPlan
from backend.models.sql import GeneratedQuery, ValidatedQuery, QueryResult
from backend.models.data_quality import DataQualityReport, DataMetadata
from backend.models.insight import InsightCard
from backend.models.widget import WidgetSpec, WidgetPayload


class LoanState(BaseModel):
    # --- Metadata ---
    run_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str = ""
    user_id: int = 0
    user_role: str = ""
    branch_id: Optional[int] = None
    prompt: str = ""
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # --- Agent Outputs ---
    # Step 1: NLU
    nlu: Optional[NLUOutput] = None

    # Step 2: Context
    enriched_context: Optional[EnrichedContext] = None

    # Step 3: Schema
    schema_info: Optional[SchemaInfo] = None

    # Step 4: Plan
    query_plan: Optional[QueryExecutionPlan] = None

    # Step 5: SQL
    generated_sql: list[GeneratedQuery] = []

    # Step 6: Validation
    validated_sql: list[ValidatedQuery] = []

    # Step 7: Execution
    raw_results: list[QueryResult] = []

    # Step 8: Quality
    quality_report: Optional[DataQualityReport] = None
    cleaned_data: list[dict[str, Any]] = []

    # Step 9: Normalization
    normalized_data: list[dict[str, Any]] = []
    data_metadata: Optional[DataMetadata] = None

    # Step 10: Insights
    insights: list[InsightCard] = []

    # Step 11: Widget Selection
    widget_spec: Optional[WidgetSpec] = None

    # Step 12: Data Mapping
    widget_payload: Optional[WidgetPayload] = None

    # Step 13: Render
    render_ready: bool = False

    # Step 15: Response
    response_text: str = ""
    follow_up: str = ""

    # --- Timing & Metrics ---
    agent_timings: list[dict[str, Any]] = []
    total_tokens: int = 0
    errors: list[dict[str, Any]] = []
    attempt_number: int = 1
