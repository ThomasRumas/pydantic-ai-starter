"""Framework-independent run and session metrics."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ModelTurnMetrics:
    index: int
    input_tokens: int
    output_tokens: int
    started_at_s: float
    duration_s: float
    model_name: str | None
    cache_read_tokens: int = 0


@dataclass(slots=True)
class ToolCallMetrics:
    index: int
    name: str
    arguments: dict[str, Any]
    result: Any
    started_at_s: float
    duration_s: float


@dataclass(slots=True)
class RunMetrics:
    total_duration_s: float = 0.0
    model_turns: list[ModelTurnMetrics] = field(default_factory=list)
    tool_calls: list[ToolCallMetrics] = field(default_factory=list)

    @property
    def input_tokens(self) -> int:
        return sum(turn.input_tokens for turn in self.model_turns)

    @property
    def output_tokens(self) -> int:
        return sum(turn.output_tokens for turn in self.model_turns)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def cached_tokens(self) -> int:
        return sum(turn.cache_read_tokens for turn in self.model_turns)


@dataclass(slots=True)
class SessionMetrics:
    total_duration_s: float = 0.0
    model_turns: int = 0
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def add(self, metrics: RunMetrics) -> None:
        self.total_duration_s += metrics.total_duration_s
        self.model_turns += len(metrics.model_turns)
        self.tool_calls += len(metrics.tool_calls)
        self.input_tokens += metrics.input_tokens
        self.output_tokens += metrics.output_tokens
        self.cached_tokens += metrics.cached_tokens
