"""Pydantic AI harness compaction adapter."""

from __future__ import annotations

from collections.abc import Callable
from typing import Final

from pydantic_ai.messages import ModelMessage, ToolCallPart
from pydantic_ai.models import Model
from pydantic_ai_harness import (
    ClearToolResults,
    DeduplicateFileReads,
    SummarizingCompaction,
    TieredCompaction,
)
from pydantic_ai_harness.compaction import compact_now

COMPACT_THRESHOLD: Final[float] = 0.8


def _default_file_key(call: ToolCallPart) -> str | None:
    if call.tool_name != "read_file":
        return None
    return call.args_as_dict().get("path")


def build_compaction(
    *,
    context_window: int | None,
    model: str | Model | None = None,
    tokenizer: Callable[[str], int] | None = None,
) -> TieredCompaction:
    return TieredCompaction(
        tiers=[
            DeduplicateFileReads(file_key=_default_file_key),
            ClearToolResults(max_tokens=1, keep_pairs=3),
            SummarizingCompaction(model=model, max_messages=1, keep_messages=5),
        ],
        target_fraction=COMPACT_THRESHOLD,
        context_window=context_window,
        tokenizer=tokenizer,
    )


async def compact_history(
    strategy: TieredCompaction,
    history: list[ModelMessage],
    *,
    model: Model | str,
) -> list[ModelMessage]:
    return await compact_now(strategy.tiers[2], history, model=model)
