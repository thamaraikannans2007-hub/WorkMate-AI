import asyncio
from collections.abc import Sequence
from typing import Any

from langchain_core.messages import BaseMessage
from langchain_groq import ChatGroq

from app.config import Settings, settings


class LLMConfigurationError(RuntimeError):
    """Raised when the Groq model cannot be configured safely."""


class LLMInvocationError(RuntimeError):
    """Raised when a Groq request fails without exposing provider details."""


def create_chat_model(configuration: Settings = settings) -> ChatGroq:
    if configuration.groq_api_key is None or not configuration.groq_api_key.get_secret_value():
        raise LLMConfigurationError("Groq API configuration is incomplete.")
    if configuration.groq_model is None or not configuration.groq_model.strip():
        raise LLMConfigurationError("Groq API configuration is incomplete.")

    try:
        return ChatGroq(
            model=configuration.groq_model.strip(),
            api_key=configuration.groq_api_key.get_secret_value(),
            temperature=configuration.groq_temperature,
            max_tokens=configuration.groq_max_tokens,
        )
    except Exception:
        raise LLMConfigurationError("Groq model configuration is unavailable.") from None


async def invoke_chat_model(model: Any, messages: Sequence[BaseMessage]) -> Any:
    """Invoke the provider with a hard timeout so a slow call cannot hang a request."""
    try:
        async with asyncio.timeout(settings.groq_timeout_seconds):
            return await model.ainvoke(messages)
    except Exception:
        raise LLMInvocationError("The language model is temporarily unavailable.") from None
