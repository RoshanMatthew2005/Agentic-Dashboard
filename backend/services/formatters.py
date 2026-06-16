"""Centralized formatting functions and type-to-format registry.

Single source of truth for display formatting used by A09 (normalizer),
A11 (widget selector), and A12 (data mapper).
"""

from datetime import datetime
from typing import Any


FORMAT_REGISTRY: dict[str, str | None] = {
    "currency": "#,##0.00",
    "percentage": "0.0%",
    "date": "MMM YYYY",
    "number": None,
    "string": None,
}


def get_format_string(col_type: str) -> str | None:
    return FORMAT_REGISTRY.get(col_type)


def snake_to_title(name: str) -> str:
    for prefix in ("total_", "avg_", "sum_", "count_"):
        if name.startswith(prefix) and len(name) > len(prefix):
            name = name[len(prefix):]
            break
    return name.replace("_", " ").title()


def format_currency_indian(value: float | int) -> str:
    if value is None:
        return "Rs 0"
    abs_val = abs(float(value))
    sign = "-" if float(value) < 0 else ""
    if abs_val >= 10_000_000:
        return f"{sign}Rs {abs_val / 10_000_000:.2f}Cr"
    if abs_val >= 100_000:
        return f"{sign}Rs {abs_val / 100_000:.2f}L"
    if abs_val >= 1_000:
        return f"{sign}Rs {abs_val / 1_000:.2f}K"
    return f"{sign}Rs {abs_val:,.0f}"


def format_percentage(value: float | int, col_name: str | None = None) -> str:
    if value is None:
        return "0.0%"
    numeric = float(value)
    abs_val = abs(numeric)
    lower_name = (col_name or "").lower()
    is_rate_like = "rate" in lower_name or "ratio" in lower_name
    is_explicit_percent_like = "pct" in lower_name or "percentage" in lower_name
    if is_rate_like and not is_explicit_percent_like and abs_val <= 1:
        numeric *= 100
    return f"{numeric:.1f}%"


def format_number(value: float | int) -> str:
    if value is None:
        return "0"
    if isinstance(value, float):
        if value == int(value):
            return f"{int(value):,}"
        return f"{value:,.2f}"
    return f"{value:,}"


def format_date_display(value: Any) -> str:
    if value is None:
        return ""
    s = str(value)
    try:
        if "T" in s:
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        else:
            dt = datetime.fromisoformat(s)
        return dt.strftime("%b %Y")
    except (ValueError, AttributeError):
        return s


def format_value(value: Any, col_type: str, col_name: str | None = None) -> str:
    if value is None:
        return "N/A"
    if col_type == "currency":
        return format_currency_indian(value)
    if col_type == "percentage":
        return format_percentage(value, col_name)
    if col_type == "date":
        return format_date_display(value)
    if col_type == "number":
        return format_number(value)
    return str(value)
