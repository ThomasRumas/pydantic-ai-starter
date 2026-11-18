from __future__ import annotations

import asyncio

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from src.application.configuration import ConfigurationResolver
from src.application.model_discovery import DiscoverAgentModels
from src.domain.agents import (
    AGENT_ROLES,
    AgentConfiguration,
    AgentRole,
    AgentSettings,
    AgentSettingsOverride,
)
from src.domain.errors import ConfigError, ModelCatalogError
from src.domain.model_info import ModelMetadata

BASE_URL = "https://api.example/v1"


class RecordingCatalog:
    """ModelCatalog port fake: one canned list per provider key, counting every query."""

    def __init__(self, models: dict[tuple[str, str], list[ModelMetadata]]) -> None:
        self._models = models
        self.queries: list[tuple[str, str]] = []

    async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
        key = (settings.base_url, settings.api_key)
        self.queries.append(key)
        return self._models.get(key, [])


def _settings(api_key: str = "key", base_url: str = BASE_URL, model: str | None = None):
    return AgentSettings(api_key, base_url, model)


def _models(*names: str, context_window: int | None = None):
    return [ModelMetadata(name, context_window) for name in names]


def _run(configuration: AgentConfiguration, catalog: RecordingCatalog):
    return asyncio.run(DiscoverAgentModels(configuration, catalog).execute())


def test_selects_the_first_discovered_model_when_unconfigured() -> None:
    catalog = RecordingCatalog({(BASE_URL, "key"): _models("first", "second", context_window=4096)})

    discovered = _run(AgentConfiguration(_settings()), catalog)

    resolver = ConfigurationResolver(discovered.configuration)
    assert resolver.resolve(AgentRole.ORCHESTRATOR).model == "first"
    assert resolver.resolve(AgentRole.ORCHESTRATOR).context_window == 4096
    assert discovered.catalog is not None


def test_keeps_the_explicitly_configured_model() -> None:
    catalog = RecordingCatalog({(BASE_URL, "key"): _models("first", "configured")})

    discovered = _run(AgentConfiguration(_settings(model="configured")), catalog)

    resolver = ConfigurationResolver(discovered.configuration)
    assert resolver.resolve(AgentRole.ORCHESTRATOR).model == "configured"


def test_specialised_agents_inherit_the_resolved_defaults() -> None:
    catalog = RecordingCatalog({(BASE_URL, "key"): _models("first")})

    discovered = _run(AgentConfiguration(_settings()), catalog)

    resolver = ConfigurationResolver(discovered.configuration)
    assert resolver.resolve(AgentRole.WEB_RESEARCH).model == "first"
    assert resolver.resolve(AgentRole.SHOPPING).model == "first"


def test_per_role_provider_overrides_get_their_own_discovery() -> None:
    search_key = (BASE_URL, "search-key")
    catalog = RecordingCatalog(
        {(BASE_URL, "key"): _models("shared"), search_key: _models("search-only")}
    )
    configuration = AgentConfiguration(
        _settings(), {AgentRole.WEB_RESEARCH: AgentSettingsOverride(api_key="search-key")}
    )

    discovered = _run(configuration, catalog)

    resolver = ConfigurationResolver(discovered.configuration)
    assert resolver.resolve(AgentRole.WEB_RESEARCH).model == "search-only"
    assert resolver.resolve(AgentRole.SHOPPING).model == "shared"
    assert catalog.queries == [(BASE_URL, "key"), search_key]  # one query per distinct provider


def test_falls_back_to_the_internal_context_window_without_model_metadata() -> None:
    catalog = RecordingCatalog({(BASE_URL, "key"): _models("first", context_window=None)})

    discovered = _run(AgentConfiguration(_settings()), catalog)

    assert discovered.configuration.defaults.context_window == 64_000


def test_empty_provider_fails_with_the_provider_in_the_message() -> None:
    catalog = RecordingCatalog({})

    with pytest.raises(ModelCatalogError, match=BASE_URL):
        _run(AgentConfiguration(_settings()), catalog)


def test_unreachable_provider_error_propagates() -> None:
    class BrokenCatalog:
        async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
            raise ModelCatalogError("connection refused")

    with pytest.raises(ModelCatalogError, match="connection refused"):
        asyncio.run(DiscoverAgentModels(AgentConfiguration(_settings()), BrokenCatalog()).execute())


def test_configured_model_absent_from_the_provider_fails_with_agent_and_provider() -> None:
    catalog = RecordingCatalog({(BASE_URL, "key"): _models("only")})

    configuration = AgentConfiguration(
        _settings(), {AgentRole.WEB_RESEARCH: AgentSettingsOverride(model="missing-model")}
    )

    with pytest.raises(ConfigError) as raised:
        _run(configuration, catalog)

    assert "web_research" in str(raised.value)
    assert "missing-model" in str(raised.value)
    assert BASE_URL in str(raised.value)


PROVIDER_URLS = st.sampled_from(["https://a.example/v1", "https://b.example/v1"])
PROVIDER_KEYS = st.sampled_from(["key-a", "key-b"])


@settings(max_examples=25, deadline=None)
@given(
    provider=st.tuples(PROVIDER_URLS, PROVIDER_KEYS),
    search=st.one_of(
        st.none(), st.fixed_dictionaries({"api_key": PROVIDER_KEYS, "base_url": PROVIDER_URLS})
    ),
)
def test_discovery_queries_each_distinct_provider_exactly_once(
    provider: tuple[str, str], search: dict[str, str] | None
) -> None:
    defaults = _settings(api_key=provider[1], base_url=provider[0])
    overrides = (
        {}
        if search is None
        else {
            AgentRole.WEB_RESEARCH: AgentSettingsOverride(
                api_key=search["api_key"], base_url=search["base_url"]
            )
        }
    )
    expected_keys = {(defaults.base_url, defaults.api_key)}
    if search is not None:
        expected_keys.add((search["base_url"], search["api_key"]))
    catalog = RecordingCatalog(
        {key: _models(f"model-for-{key[0]}-{key[1]}") for key in expected_keys}
    )

    discovered = _run(AgentConfiguration(defaults, overrides), catalog)

    assert sorted(catalog.queries) == sorted(expected_keys)
    resolver = ConfigurationResolver(discovered.configuration)
    for role in AGENT_ROLES:
        resolved = resolver.resolve(role)
        assert resolved.model == f"model-for-{resolved.base_url}-{resolved.api_key}"
