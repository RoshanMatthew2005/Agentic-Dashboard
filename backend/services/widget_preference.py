"""Resolve optional user-requested widget type from NLU field and/or prompt text."""

from __future__ import annotations

import re
from typing import Optional

ALLOWED_WIDGET_TYPES = frozenset({
    "line_chart",
    "bar_chart",
    "stacked_bar",
    "pie_chart",
    "kpi_card",
    "data_table",
    "scatter",
    "heatmap",
})

# Shorthand / variants from models or UI -> canonical
_ALIASES: dict[str, str] = {
    "line": "line_chart",
    "linechart": "line_chart",
    "bar": "bar_chart",
    "barchart": "bar_chart",
    "pie": "pie_chart",
    "piechart": "pie_chart",
    "table": "data_table",
    "grid": "data_table",
    "kpi": "kpi_card",
}

# (regex pattern, canonical type) — first match wins; order matters (specific before broad)
_PROMPT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bstacked\s+bar\b", re.I), "stacked_bar"),
    (re.compile(r"\bstacked[_\s-]*bar\s+chart\b", re.I), "stacked_bar"),
    (re.compile(r"\b(column|bar)\s+chart\b", re.I), "bar_chart"),
    (re.compile(r"\bbar\s+graph\b", re.I), "bar_chart"),
    (re.compile(r"\b(as|in|using|show|display)\s+(a\s+)?bar\s+chart\b", re.I), "bar_chart"),
    (re.compile(r"\bhorizontal\s+bar\b", re.I), "bar_chart"),
    (re.compile(r"\bvertical\s+bar\b", re.I), "bar_chart"),
    (re.compile(r"\bline\s+chart\b", re.I), "line_chart"),
    (re.compile(r"\bline\s+graph\b", re.I), "line_chart"),
    (re.compile(r"\b(as|in|using|show|display)\s+(a\s+)?line\s+chart\b", re.I), "line_chart"),
    (re.compile(r"\bpie\s+chart\b", re.I), "pie_chart"),
    (re.compile(r"\b(as|in|using|show|display)\s+(a\s+)?pie\s+chart\b", re.I), "pie_chart"),
    (re.compile(r"\bdonut\s+chart\b", re.I), "pie_chart"),
    (re.compile(r"\bscatter\s*(plot|chart)?\b", re.I), "scatter"),
    (re.compile(r"\bheat\s*map\b", re.I), "heatmap"),
    (re.compile(r"\bheatmap\b", re.I), "heatmap"),
    (re.compile(r"\bdata\s+table\b", re.I), "data_table"),
    (re.compile(r"\b(as|in)\s+(a\s+)?table\b", re.I), "data_table"),
    (re.compile(r"\btable\s+view\b", re.I), "data_table"),
    (re.compile(r"\bgrid\s+view\b", re.I), "data_table"),
    (re.compile(r"\bkpi\s+card\b", re.I), "kpi_card"),
    (re.compile(r"\b(as|in)\s+(a\s+)?kpi\b", re.I), "kpi_card"),
]


def normalize_widget_type(value: Optional[str]) -> Optional[str]:
    """Return canonical widget type or None if missing/unknown."""
    if value is None or not isinstance(value, str):
        return None
    raw = value.strip().lower().replace("-", "_")
    if not raw:
        return None
    raw_compact = raw.replace(" ", "")
    if raw in ALLOWED_WIDGET_TYPES:
        return raw
    if raw_compact in ALLOWED_WIDGET_TYPES:
        return raw_compact
    if raw in _ALIASES:
        return _ALIASES[raw]
    if raw_compact in _ALIASES:
        return _ALIASES[raw_compact]
    # e.g. "line_chart" already handled; "bar_chart" etc.
    return None


def infer_widget_from_prompt(prompt: str) -> Optional[str]:
    """Detect a requested visualization from free text (no NLU)."""
    if not prompt or not prompt.strip():
        return None
    for pattern, wtype in _PROMPT_PATTERNS:
        if pattern.search(prompt):
            return wtype
    return None


def resolve_preferred_widget(
    nlu_preferred: Optional[str],
    prompt: str,
) -> Optional[str]:
    """
    Prefer structured NLU value, then phrase detection on the prompt.

    Returns a member of ALLOWED_WIDGET_TYPES or None (use rule-based selection).
    """
    w = normalize_widget_type(nlu_preferred)
    if w:
        return w
    return infer_widget_from_prompt(prompt)
