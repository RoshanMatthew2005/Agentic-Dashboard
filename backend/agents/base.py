"""Base agent class with LLM calling, JSON parsing, and token budget enforcement."""

import json
import re
from pathlib import Path

import structlog

from backend.config import settings
from backend.models.state import LoanState
from backend.services.llm import LLMError, TokenBudgetExceeded, call_llm

logger = structlog.get_logger()

# Resolve the prompts directory relative to this file's location:
# backend/agents/base.py  →  backend/prompts/
_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


class BaseAgent:
    """Base class for agents that call the LLM."""

    def __init__(self, system_prompt_file: str):
        """
        Initialize with a system prompt loaded from file.

        Args:
            system_prompt_file: Filename in backend/prompts/ directory.
        """
        prompt_path = _PROMPTS_DIR / system_prompt_file
        self.system_prompt = prompt_path.read_text(encoding="utf-8")
        self.agent_name = self.__class__.__name__

    async def call_llm_json(self, user_prompt: str, state: LoanState) -> dict:
        """
        Call the LLM and parse the response as JSON.

        Tracks cumulative token usage in state.total_tokens and raises
        TokenBudgetExceeded if the session budget is breached.  Strips
        markdown code-block wrappers before attempting JSON parsing.

        Args:
            user_prompt: The user-facing prompt to send to the LLM.
            state: Pipeline state used for token tracking and budget enforcement.

        Returns:
            Parsed JSON dict from the LLM response.

        Raises:
            TokenBudgetExceeded: If cumulative tokens exceed settings.session_token_budget.
            LLMError: If JSON parsing fails after stripping markdown.
        """
        response = await call_llm(
            system_prompt=self.system_prompt,
            user_prompt=user_prompt,
        )

        # Track tokens — call_llm() returns LLMResponse(text, input_tokens, output_tokens)
        state.total_tokens += response.input_tokens + response.output_tokens

        logger.info(
            "agent_llm_call",
            agent=self.agent_name,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            total_tokens=state.total_tokens,
        )

        # Enforce session token budget AFTER accumulating (we need the actual count)
        if state.total_tokens > settings.session_token_budget:
            raise TokenBudgetExceeded(
                f"Token budget exceeded: {state.total_tokens}/{settings.session_token_budget}"
            )

        # Strip markdown wrappers, then parse JSON
        text = self._strip_markdown(response.text)

        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            logger.error(
                "agent_json_parse_failed",
                agent=self.agent_name,
                error=str(e),
                raw_text=text[:500],
            )
            raise LLMError(
                f"{self.agent_name}: Failed to parse LLM response as JSON: {e}\n"
                f"Raw text (first 500 chars): {text[:500]}"
            ) from e

    @staticmethod
    def _strip_markdown(text: str) -> str:
        """
        Strip markdown code-block wrappers from an LLM response.

        Handles:
        - ```json\\n...\\n```
        - ```\\n...\\n```
        - Leading/trailing whitespace
        - No newline after opening fence (edge case)
        - Prose before/after the fenced block
        """
        text = text.strip()

        # Try to extract a fenced block from anywhere in the response
        fence_match = re.search(
            r'```(?:json|JSON)?\s*\n(.*?)\n\s*```', text, re.DOTALL
        )
        if fence_match:
            return fence_match.group(1).strip()

        # Legacy handling: text starts with ``` but regex didn't match
        # (e.g. no newline after opening fence)
        if text.startswith("```"):
            text = text.split("\n", 1)[1] if "\n" in text else text[3:]
            if text.endswith("```"):
                text = text[:-3]
            text = text.strip()
        return text
