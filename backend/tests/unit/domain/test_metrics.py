from hypothesis import given
from hypothesis import strategies as st
from src.domain.metrics import ModelTurnMetrics, RunMetrics, SessionMetrics


@given(
    input_tokens=st.integers(min_value=0, max_value=10000),
    output_tokens=st.integers(min_value=0, max_value=10000),
)
def test_run_total_tokens_equal_turn_totals(input_tokens: int, output_tokens: int) -> None:
    metrics = RunMetrics(model_turns=[ModelTurnMetrics(1, input_tokens, output_tokens, 0, 0, None)])
    assert metrics.total_tokens == input_tokens + output_tokens


def test_session_accumulates_run_metrics() -> None:
    session = SessionMetrics()
    session.add(RunMetrics(model_turns=[ModelTurnMetrics(1, 2, 3, 0, 0, None)]))
    assert session.input_tokens == 2
    assert session.output_tokens == 3
    assert session.total_tokens == 5
