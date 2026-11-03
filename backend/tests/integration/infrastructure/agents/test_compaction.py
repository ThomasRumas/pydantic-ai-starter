from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st
from pydantic_ai_harness import (
    ClearToolResults,
    DeduplicateFileReads,
    SummarizingCompaction,
    TieredCompaction,
)
from src.infrastructure.agents.compaction import (
    COMPACT_THRESHOLD,
    build_compaction,
)


@given(window=st.none() | st.integers(1, 2_000_000))
def test_compaction_preserves_window_and_tier_order(window: int | None) -> None:
    strategy = build_compaction(context_window=window)
    assert isinstance(strategy, TieredCompaction)
    assert strategy.target_fraction == COMPACT_THRESHOLD
    assert strategy.context_window == window
    assert isinstance(strategy.tiers[0], DeduplicateFileReads)
    assert isinstance(strategy.tiers[1], ClearToolResults)
    assert isinstance(strategy.tiers[2], SummarizingCompaction)


def test_compaction_strategy_can_be_built_without_model_call() -> None:
    strategy = build_compaction(context_window=8192)
    assert strategy.context_window == 8192
