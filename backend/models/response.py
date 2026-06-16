"""API request and response models."""

from pydantic import BaseModel


class QueryRequest(BaseModel):
    prompt: str
    session_id: str


class QueryResponse(BaseModel):
    text: str
    follow_up: str
    widget: dict               # {type, spec, payload}
    insights: list[dict]
    quality_summary: dict
    run_id: str
    duration_ms: int


class TraceQueryResponse(QueryResponse):
    trace_markdown_file: str
