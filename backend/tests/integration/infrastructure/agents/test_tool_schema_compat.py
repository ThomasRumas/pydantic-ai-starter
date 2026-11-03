from __future__ import annotations

import copy
from typing import Any, cast

from hypothesis import given
from hypothesis import strategies as st
from pydantic_ai import RunContext
from pydantic_ai.tools import ToolDefinition
from src.infrastructure.agents.common import prepare_tools, strip_strict_mode_flags


def _definition(schema: dict[str, Any], strict: bool | None = True) -> ToolDefinition:
    return ToolDefinition(
        name="tool",
        description="tool",
        parameters_json_schema=schema,
        strict=strict,
    )


def _assert_flag_free(node: Any) -> None:
    if isinstance(node, dict):
        assert "additionalProperties" not in node
        for value in node.values():
            _assert_flag_free(value)
    elif isinstance(node, list):
        for value in node:
            _assert_flag_free(value)


@given(
    value=st.recursive(
        st.integers() | st.text(), lambda child: st.lists(child) | st.dictionaries(st.text(), child)
    )
)
def test_schema_normalization_never_mutates_input(value: Any) -> None:
    schema = {"properties": {"value": value}, "additionalProperties": False}
    original = copy.deepcopy(schema)
    result = strip_strict_mode_flags([_definition(schema)])[0]
    assert schema == original
    assert result.strict is False
    _assert_flag_free(result.parameters_json_schema)


def test_prepare_tools_uses_normalized_definitions() -> None:
    result = prepare_tools(
        cast(RunContext[Any], object()), [_definition({"additionalProperties": False})]
    )
    assert result[0].strict is False
    _assert_flag_free(result[0].parameters_json_schema)
