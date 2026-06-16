"""Regression tests for bounded LLM provider calls.

These tests keep SDK-level retries/timeouts under our control so a single
provider call cannot block the eval runner indefinitely.
"""

from __future__ import annotations

import sys
from types import SimpleNamespace

from backend.services import llm


def test_openai_client_uses_bounded_timeout_and_no_sdk_retries(monkeypatch):
    captured: dict = {}

    class FakeAsyncOpenAI:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(llm, "_openai_client", None)
    monkeypatch.setitem(
        sys.modules,
        "openai",
        SimpleNamespace(AsyncOpenAI=FakeAsyncOpenAI),
    )

    llm._get_openai_client()

    assert captured["timeout"] == llm.settings.llm_request_timeout_seconds
    assert captured["max_retries"] == 0


def test_anthropic_client_uses_bounded_timeout_and_no_sdk_retries(monkeypatch):
    captured: dict = {}

    class FakeAsyncAnthropic:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(llm, "_anthropic_client", None)
    monkeypatch.setitem(
        sys.modules,
        "anthropic",
        SimpleNamespace(AsyncAnthropic=FakeAsyncAnthropic),
    )

    llm._get_anthropic_client()

    assert captured["timeout"] == llm.settings.llm_request_timeout_seconds
    assert captured["max_retries"] == 0
