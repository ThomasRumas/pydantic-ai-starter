from __future__ import annotations

import asyncio
import logging
import threading

from hypothesis import given
from hypothesis import strategies as st
from src.application.log_context import agent_var, session_id_var
from src.domain.logs import LogLevel
from src.infrastructure.observability.log_hub import LogHub
from src.infrastructure.observability.logging_config import configure_logging


def record(message: str, level: int = logging.INFO, name: str = "src.test") -> logging.LogRecord:
    return logging.LogRecord(name, level, __file__, 1, message, None, None)


@given(st.integers(1, 30), st.integers(0, 80))
def test_history_is_bounded_and_keeps_the_latest_entries(capacity: int, count: int) -> None:
    hub = LogHub(capacity=capacity)
    for i in range(count):
        hub.handle(record(f"m{i}"))
    history = hub.subscribe(10_000).history
    assert [e.message for e in history] == [f"m{i}" for i in range(max(0, count - capacity), count)]
    assert [e.seq for e in history] == sorted({e.seq for e in history})


def test_entries_carry_level_logger_and_context() -> None:
    hub = LogHub()
    session_token = session_id_var.set("session-1")
    agent_token = agent_var.set("shopping")
    try:
        hub.handle(record("shopping.merchant_done merchant=LDLC offers=3", logging.WARNING))
    finally:
        session_id_var.reset(session_token)
        agent_var.reset(agent_token)
    (entry,) = hub.subscribe(5).history
    assert (entry.level, entry.logger) == (LogLevel.WARNING, "src.test")
    assert (entry.session_id, entry.agent) == ("session-1", "shopping")
    assert entry.timestamp.tzinfo is not None


def test_subscription_gets_history_then_live_entries_without_duplicates() -> None:
    async def scenario() -> list[str]:
        hub = LogHub()
        hub.bind_loop(asyncio.get_running_loop())
        hub.handle(record("old"))
        subscription = hub.subscribe(10)
        hub.handle(record("new"))
        iterator = aiter(subscription)
        received = [e.message for e in subscription.history]
        received.append((await asyncio.wait_for(anext(iterator), 1)).message)
        subscription.close()
        hub.handle(record("after close"))
        await asyncio.sleep(0)
        return received

    assert asyncio.run(scenario()) == ["old", "new"]


def test_entries_logged_from_another_thread_reach_subscribers() -> None:
    async def scenario() -> str:
        hub = LogHub()
        hub.bind_loop(asyncio.get_running_loop())
        subscription = hub.subscribe(0)
        threading.Thread(target=hub.handle, args=(record("from thread"),)).start()
        return (await asyncio.wait_for(anext(aiter(subscription)), 1)).message

    assert asyncio.run(scenario()) == "from thread"


def test_a_slow_subscriber_loses_the_oldest_entries() -> None:
    async def scenario() -> list[str]:
        hub = LogHub(queue_size=2)
        hub.bind_loop(asyncio.get_running_loop())
        subscription = hub.subscribe(0)
        for i in range(5):
            hub.handle(record(f"m{i}"))
        await asyncio.sleep(0)
        iterator = aiter(subscription)
        return [(await anext(iterator)).message for _ in range(2)]

    assert asyncio.run(scenario()) == ["m3", "m4"]


def test_configure_logging_is_idempotent_and_feeds_the_hub(caplog) -> None:
    hub = LogHub()
    configure_logging("INFO", hub)
    configure_logging("INFO", hub)
    logging.getLogger("src.some.module").info("app.started key=%s", "value")
    logging.getLogger("src.some.module").debug("hidden")
    assert [e.message for e in hub.subscribe(10).history] == ["app.started key=value"]
    assert logging.getLogger("uvicorn.error").handlers.count(hub) == 1
    assert logging.getLogger("src").handlers.count(hub) == 1
