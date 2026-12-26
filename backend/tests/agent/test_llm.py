import asyncio
from unittest.mock import Mock

import pytest
from pydantic import SecretStr

from app.agent import llm
from app.agent.llm import LLMConfigurationError, LLMInvocationError
from app.config import Settings


def test_create_chat_model_requires_api_key():
    configuration = Settings(_env_file=None, groq_api_key=None, groq_model="demo-model")

    with pytest.raises(LLMConfigurationError, match="configuration is incomplete"):
        llm.create_chat_model(configuration)


def test_create_chat_model_requires_configured_model():
    configuration = Settings(
        _env_file=None,
        groq_api_key=SecretStr("test-api-key"),
        groq_model=None,
    )

    with pytest.raises(LLMConfigurationError, match="configuration is incomplete"):
        llm.create_chat_model(configuration)


def test_create_chat_model_uses_configured_values(monkeypatch):
    constructor = Mock(return_value=object())
    monkeypatch.setattr(llm, "ChatGroq", constructor)
    configuration = Settings(
        _env_file=None,
        groq_api_key=SecretStr("test-api-key"),
        groq_model="configured-model",
        groq_temperature=0.25,
        groq_max_tokens=512,
    )

    result = llm.create_chat_model(configuration)

    assert result is constructor.return_value
    constructor.assert_called_once_with(
        model="configured-model",
        api_key="test-api-key",
        temperature=0.25,
        max_tokens=512,
    )


@pytest.mark.anyio
async def test_model_failure_is_wrapped_without_provider_details():
    model = Mock()
    model.ainvoke = Mock(side_effect=RuntimeError("private provider response"))

    with pytest.raises(LLMInvocationError) as error:
        await llm.invoke_chat_model(model, [])

    assert "private provider response" not in str(error.value)


@pytest.mark.anyio
async def test_slow_provider_call_is_bounded_by_the_configured_timeout(monkeypatch):
    class SlowModel:
        async def ainvoke(self, messages):
            await asyncio.sleep(0.2)
            return "late provider response"

    monkeypatch.setattr(llm.settings, "groq_timeout_seconds", 0.01)

    with pytest.raises(LLMInvocationError) as error:
        await llm.invoke_chat_model(SlowModel(), [])

    assert "late provider response" not in str(error.value)
