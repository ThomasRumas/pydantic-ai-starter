from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

from pydantic_ai import ModelResponse, RunContext, TextPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.test import TestModel
from pydantic_ai.usage import RunUsage
from src.domain.agents import AgentSettings
from src.infrastructure.agents.orchestrator import build_orchestrator_agent
from src.infrastructure.agents.specialists import (
    build_custom_tools_agent,
    build_web_search_agent,
)

SAMPLE_SETTINGS = AgentSettings(
    api_key="sk-test-key",
    base_url="https://api.openai.com/v1",
    model="gpt-4o-mini",
)


def test_builders_wire_provider_settings() -> None:
    agent = build_orchestrator_agent(SAMPLE_SETTINGS)
    model = agent.model
    assert isinstance(model, OpenAIChatModel)
    assert model.model_name == SAMPLE_SETTINGS.model
    assert str(model.base_url).rstrip("/") == SAMPLE_SETTINGS.base_url.rstrip("/")
    assert model.client.api_key == SAMPLE_SETTINGS.api_key


def test_specialists_expose_only_assigned_tools() -> None:
    assert set(build_web_search_agent(SAMPLE_SETTINGS)._function_toolset.tools) == {
        "duckduckgo_search",
        "web_fetch",
    }
    assert set(build_custom_tools_agent(SAMPLE_SETTINGS)._function_toolset.tools) == {
        "hello_world",
    }
    assert set(build_orchestrator_agent(SAMPLE_SETTINGS)._function_toolset.tools) == {
        "delegate_web",
        "delegate_tools",
    }


def test_agent_runs_with_test_model() -> None:
    agent = build_custom_tools_agent(SAMPLE_SETTINGS)
    with agent.override(model=TestModel()):
        result = asyncio.run(agent.run("hello"))
    assert "hello_world" in result.output


def test_agent_runs_with_function_model() -> None:
    def model(_messages: list[Any], _info: Any) -> ModelResponse:
        return ModelResponse(parts=[TextPart(content="response")])

    agent = build_custom_tools_agent(SAMPLE_SETTINGS)
    with agent.override(model=FunctionModel(model)):
        result = asyncio.run(agent.run("hello"))
    assert result.output == "response"


def test_orchestrator_delegates_and_merges_usage() -> None:
    class Specialist:
        async def run(self, prompt: str, *, usage: RunUsage, event_stream_handler=None) -> Any:
            assert prompt == "research this"
            usage.incr(RunUsage(input_tokens=2, output_tokens=1))
            return SimpleNamespace(output="specialist answer")

    agent = build_orchestrator_agent(SAMPLE_SETTINGS, web_search_agent=Specialist())
    tool = agent._function_toolset.tools["delegate_web"]
    parent = RunUsage(input_tokens=4)
    context = RunContext(deps=None, model=TestModel(), usage=parent)
    result = asyncio.run(tool.function(context, "research this"))
    assert result == "specialist answer"
    assert parent.total_tokens == 7
