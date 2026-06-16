"""Insight card models for AI-generated data insights."""

from pydantic import BaseModel
from typing import Optional


class InsightCard(BaseModel):
    title: str                               # Short headline: "Disbursements up 23%"
    body: str                                # 1-2 sentence explanation
    severity: str                            # "positive", "negative", "neutral", "warning"
    metric: Optional[str] = None             # Which metric this insight relates to
    delta: Optional[float] = None            # Percentage change if applicable
    delta_direction: Optional[str] = None    # "up", "down", "flat"
