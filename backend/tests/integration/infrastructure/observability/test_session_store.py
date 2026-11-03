from src.infrastructure.observability.session_store import InMemorySessionMetricsStore


def test_session_store_isolates_and_resets_sessions() -> None:
    store = InMemorySessionMetricsStore()
    first = store.get_or_create("first")
    second = store.get_or_create("second")
    first.input_tokens = 4
    assert second.input_tokens == 0
    assert store.get_or_create("first").input_tokens == 4
    store.reset("first")
    assert store.get_or_create("first").input_tokens == 0
