"""LLM client wrapper with retry logic, timeout, and structured logging.

Supports both Anthropic (Claude) and OpenAI (GPT) backends.
Provider is auto-selected based on which API key is configured.
If both are present, Anthropic is preferred.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass

import structlog

from backend.config import settings

logger = structlog.get_logger()

# Retry configuration
MAX_RETRIES = 5
RETRY_DELAYS = [1, 3, 8, 20, 45]  # seconds — exponential backoff for sustained rate limits


class LLMError(Exception):
    """Raised when LLM call fails after all retries."""
    pass


class TokenBudgetExceeded(Exception):
    """Raised when the session token budget is exceeded."""
    pass


@dataclass(frozen=True)
class LLMResponse:
    """Normalized LLM response — provider-agnostic."""
    text: str
    input_tokens: int
    output_tokens: int


# ---------------------------------------------------------------------------
# Provider clients — lazy singletons
# ---------------------------------------------------------------------------

_anthropic_client = None
_openai_client = None


def _get_anthropic_client():
    global _anthropic_client
    if _anthropic_client is None:
        from anthropic import AsyncAnthropic
        _anthropic_client = AsyncAnthropic(
            api_key=settings.anthropic_api_key,
            timeout=settings.llm_request_timeout_seconds,
            max_retries=0,
        )
    return _anthropic_client


def _get_openai_client():
    global _openai_client
    if _openai_client is None:
        from openai import AsyncOpenAI
        _openai_client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            timeout=settings.llm_request_timeout_seconds,
            max_retries=0,
        )
    return _openai_client


def _retryable_error(e: Exception) -> bool:
    """Check if an exception is retryable (timeout or rate-limit) for either provider."""
    # Anthropic exceptions
    try:
        from anthropic import APITimeoutError as AnthropicTimeout, RateLimitError as AnthropicRate
        if isinstance(e, (AnthropicTimeout, AnthropicRate)):
            return True
    except ImportError:
        pass

    # OpenAI exceptions
    try:
        from openai import APITimeoutError as OpenAITimeout, RateLimitError as OpenAIRate
        if isinstance(e, (OpenAITimeout, OpenAIRate)):
            return True
    except ImportError:
        pass

    if isinstance(e, asyncio.TimeoutError):
        return True

    return False


# ---------------------------------------------------------------------------
# OpenAI model quirks (GPT-5 / o-series chat completions)
# ---------------------------------------------------------------------------

def _openai_uses_max_completion_tokens(model: str) -> bool:
    """Newer chat models reject ``max_tokens``; use ``max_completion_tokens``."""
    m = (model or "").strip().lower()
    return (
        m.startswith("gpt-5")
        or m.startswith("o1")
        or m.startswith("o3")
        or m.startswith("o4")
    )


def _openai_omit_temperature(model: str) -> bool:
    """GPT-5 and some reasoning models reject non-default ``temperature``."""
    return _openai_uses_max_completion_tokens(model)


# ---------------------------------------------------------------------------
# Provider-specific call functions
# ---------------------------------------------------------------------------

async def _call_anthropic(
    system_prompt: str,
    user_prompt: str,
    model: str,
    max_tokens: int,
    temperature: float,
) -> LLMResponse:
    client = _get_anthropic_client()
    response = await asyncio.wait_for(
        client.messages.create(
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
        ),
        timeout=settings.llm_request_timeout_seconds,
    )
    if not response.content:
        raise LLMError("Anthropic returned empty content list (possible content filter)")
    text = response.content[0].text
    if not text:
        raise LLMError("Anthropic returned empty text (possible content filter)")
    return LLMResponse(
        text=text,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )


async def _call_openai(
    system_prompt: str,
    user_prompt: str,
    model: str,
    max_tokens: int,
    temperature: float,
) -> LLMResponse:
    client = _get_openai_client()
    kwargs: dict = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    if _openai_uses_max_completion_tokens(model):
        kwargs["max_completion_tokens"] = max_tokens
    else:
        kwargs["max_tokens"] = max_tokens
    if not _openai_omit_temperature(model):
        kwargs["temperature"] = temperature

    response = await asyncio.wait_for(
        client.chat.completions.create(**kwargs),
        timeout=settings.llm_request_timeout_seconds,
    )
    text = response.choices[0].message.content
    if text is None:
        raise LLMError("OpenAI returned null content (possible content filter refusal)")
    return LLMResponse(
        text=text,
        input_tokens=response.usage.prompt_tokens,
        output_tokens=response.usage.completion_tokens,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def call_llm(
    system_prompt: str,
    user_prompt: str,
    *,
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> LLMResponse:
    """
    Call the configured LLM provider with retry logic.

    Auto-selects Anthropic or OpenAI based on which API key is set.
    Returns a normalized LLMResponse (text, input_tokens, output_tokens).

    Raises:
        LLMError: If all retries are exhausted.
        Other provider errors: For non-retryable failures (auth, bad request, etc.).
    """
    provider = settings.llm_provider
    effective_model = model or settings.effective_llm_model
    effective_max_tokens = max_tokens or settings.llm_max_tokens
    effective_temperature = temperature if temperature is not None else settings.llm_temperature

    call_fn = _call_anthropic if provider == "anthropic" else _call_openai

    last_error: Exception | None = None  # noqa: F841

    for attempt in range(MAX_RETRIES + 1):
        try:
            response = await call_fn(
                system_prompt,
                user_prompt,
                effective_model,
                effective_max_tokens,
                effective_temperature,
            )
            logger.info(
                "llm_call_success",
                provider=provider,
                model=effective_model,
                attempt=attempt + 1,
                input_tokens=response.input_tokens,
                output_tokens=response.output_tokens,
            )
            return response

        except Exception as e:
            if _retryable_error(e):
                last_error = e
                if attempt < MAX_RETRIES:
                    delay = RETRY_DELAYS[attempt] + random.uniform(0, 1)
                    logger.warning(
                        "llm_call_retry",
                        provider=provider,
                        model=effective_model,
                        attempt=attempt + 1,
                        delay_s=delay,
                        error=str(e),
                        error_type=type(e).__name__,
                    )
                    await asyncio.sleep(delay)
                    continue
                # Final attempt failed
                logger.error(
                    "llm_call_failed",
                    provider=provider,
                    model=effective_model,
                    attempts=MAX_RETRIES + 1,
                    error=str(e),
                    error_type=type(e).__name__,
                )
                raise LLMError(
                    f"LLM call failed after {MAX_RETRIES + 1} attempts: {e}"
                ) from e
            else:
                # Non-retryable — raise immediately
                logger.error(
                    "llm_call_error",
                    provider=provider,
                    model=effective_model,
                    attempt=attempt + 1,
                    error=str(e),
                    error_type=type(e).__name__,
                )
                raise


async def close_llm_clients() -> None:
    """Close LLM provider HTTP clients. Call from app shutdown."""
    global _anthropic_client, _openai_client
    if _anthropic_client is not None:
        try:
            await _anthropic_client.close()
        except Exception:
            pass
        _anthropic_client = None
    if _openai_client is not None:
        try:
            await _openai_client.close()
        except Exception:
            pass
        _openai_client = None
