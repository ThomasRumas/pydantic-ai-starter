"""Shared Pydantic AI construction and provider compatibility."""

from __future__ import annotations

import copy
import dataclasses
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, Protocol, cast

from pydantic_ai import Agent, RunContext, Tool
from pydantic_ai.capabilities import Hooks, PrepareTools
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.settings import ModelSettings
from pydantic_ai.tools import ToolDefinition
from pydantic_ai.toolsets import AbstractToolset
from pydantic_ai_harness import ReportContextUsage
from pydantic_ai_harness.compaction import ContextUsage

from src.domain.agents import AgentSettings
from src.infrastructure.agents.compaction import build_compaction
from src.infrastructure.agents.prompts import load_prompt, todays_date_instruction

OnUsage = Callable[[ContextUsage], Awaitable[None] | None]


class Tracker(Protocol):
    def build_hooks(self) -> Hooks: ...


def _pop_key(node: object, key: str) -> None:
    if isinstance(node, dict):
        node.pop(key, None)
        for value in node.values():
            _pop_key(value, key)
    elif isinstance(node, list):
        for value in node:
            _pop_key(value, key)


def strip_strict_mode_flags(tool_defs: list[ToolDefinition]) -> list[ToolDefinition]:
    """Remove schema flags unsupported by some OpenAI-compatible servers."""
    return [
        dataclasses.replace(
            tool,
            strict=False,
            parameters_json_schema=_without_additional_properties(tool.parameters_json_schema),
        )
        for tool in tool_defs
    ]


def _without_additional_properties(schema: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(schema)
    _pop_key(result, "additionalProperties")
    return result


def prepare_tools(
    _run_context: RunContext[Any], tool_defs: list[ToolDefinition]
) -> list[ToolDefinition]:
    return strip_strict_mode_flags(tool_defs)


def build_chat_model(settings: AgentSettings) -> OpenAIChatModel:
    provider = OpenAIProvider(base_url=settings.base_url, api_key=settings.api_key)
    # Startup model discovery guarantees a concrete model before agents are built.
    return OpenAIChatModel(cast(str, settings.model), provider=provider)


def build_helper_agent(
    settings: AgentSettings,
    *,
    name: str,
    prompt_file: str,
    output_type: Any = str,  # noqa: ANN401
    toolsets: Sequence[AbstractToolset[None]] = (),
    with_date: bool = False,
) -> Agent[None, Any]:
    """Helper agent of a specialist: a Markdown prompt, no reasoning, tools only when given."""
    return Agent(
        build_chat_model(settings),
        name=name,
        instructions=[load_prompt(prompt_file), todays_date_instruction]
        if with_date
        else load_prompt(prompt_file),
        output_type=output_type,
        # The unified setting: the framework drops it for models without thinking control.
        model_settings=ModelSettings(thinking=False),
        retries=3,
        toolsets=list(toolsets),
        capabilities=[PrepareTools(prepare_tools)] if toolsets else [],
    )


def build_configured_agent(
    settings: AgentSettings,
    *,
    name: str,
    instructions: str | Sequence[str | Callable[[], str]],
    tools: Sequence[Tool[Any] | Callable[..., Any]],
    tracker: Tracker | None = None,
    context_window: int | None = None,
    on_usage: OnUsage | None = None,
    extra_capabilities: Sequence[Any] = (),
) -> Agent:
    model = build_chat_model(settings)
    capabilities: list[Any] = [PrepareTools(prepare_tools), *extra_capabilities]
    if tracker is not None:
        capabilities.append(tracker.build_hooks())
    capabilities.append(build_compaction(context_window=context_window))
    if on_usage is not None:
        capabilities.append(ReportContextUsage(on_usage=on_usage, context_window=context_window))
    return Agent(
        model, name=name, instructions=instructions, tools=list(tools), capabilities=capabilities
    )
