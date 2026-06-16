"""Synonym/alias expansion for NLU preprocessing.

Expands common business acronyms and informal terms to canonical form before
the NLU LLM call, so the model always sees standard terminology.
Pure stdlib — no backend imports, no circular dependencies.
"""
from __future__ import annotations

import re

# Ordered list so longer patterns are checked before shorter ones.
# Use word boundaries (\b) to prevent partial-word replacement.
_SYNONYM_PATTERNS: list[tuple[str, str]] = [
    # Multi-word phrases first (before single-word patterns)
    (r"\bnon[- ]performing assets?\b", "non_performing_asset"),
    (r"\bnon[- ]performing\b", "non_performing_asset"),
    (r"\bturnaround time\b", "processing_time"),
    (r"\bturn[- ]around time\b", "processing_time"),
    (r"\bbad loans?\b", "defaults"),
    (r"\bwrite[- ]?offs?\b", "written_off"),
    # Single-word acronyms
    (r"\bnpa\b", "non_performing_asset"),
    (r"\btat\b", "processing_time"),
    (r"\bemi\b", "installment_amount"),
    (r"\broi\b", "interest_rate"),
    (r"\bltv\b", "loan_to_value"),
    (r"\bdti\b", "debt_to_income"),
    # Common informal terms
    (r"\boverdue amount\b", "outstanding_amount"),
    (r"\bexposure\b", "total_exposure"),
    (r"\bprovision\b", "provision_amount"),
    (r"\brecovery\b", "recovery_amount"),
]

_COMPILED: list[tuple[re.Pattern[str], str]] = [
    (re.compile(pat, re.IGNORECASE), repl)
    for pat, repl in _SYNONYM_PATTERNS
]


def normalize_prompt(prompt: str) -> str:
    """Expand synonyms and acronyms in a user prompt before NLU parsing.

    Only expands when the canonical form is unambiguously clearer. Table names
    (applications, disbursements, etc.) are NOT expanded here — the LLM
    already handles them correctly.
    """
    result = prompt
    for pattern, replacement in _COMPILED:
        result = pattern.sub(replacement, result)
    return result
