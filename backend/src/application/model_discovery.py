"""Startup model discovery: one provider query per distinct provider, then cached."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from src.application.configuration import ConfigurationResolver
from src.application.ports import ModelCatalog
from src.domain.agents import (
    AgentConfiguration,
    AgentRole,
    AgentSettings,
    AgentSettingsOverride,
)
from src.domain.errors import ConfigError, ModelCatalogError
from src.domain.model_info import ModelMetadata

ProviderKey = tuple[str, str]  # (base_url, api_key): the effective provider identity


class DiscoveredModelCatalog:
    """The ``ModelCatalog`` port served from the startup discovery cache."""

    def __init__(self, models_by_provider: dict[ProviderKey, list[ModelMetadata]]) -> None:
        self._models_by_provider = models_by_provider

    async def discover(self, settings: AgentSettings) -> list[ModelMetadata]:
        return self._models_by_provider.get((settings.base_url, settings.api_key), [])


@dataclass(frozen=True, slots=True)
class DiscoveredConfiguration:
    """Configuration with every agent's model and context window resolved."""

    configuration: AgentConfiguration
    catalog: DiscoveredModelCatalog = field(repr=False)


@dataclass(slots=True)
class DiscoverAgentModels:
    """Discover each distinct provider once, then resolve every agent's default model."""

    configuration: AgentConfiguration
    catalog: ModelCatalog

    async def execute(self) -> DiscoveredConfiguration:
        models_by_provider: dict[ProviderKey, list[ModelMetadata]] = {}

        async def models_for(settings: AgentSettings) -> list[ModelMetadata]:
            key = (settings.base_url, settings.api_key)
            if key not in models_by_provider:
                discovered = await self.catalog.discover(settings)
                if not discovered:
                    raise ModelCatalogError(f"provider at {settings.base_url} returned no models")
                models_by_provider[key] = discovered
            return models_by_provider[key]

        resolve = ConfigurationResolver(self.configuration)
        defaults = await self._resolved("defaults", self.configuration.defaults, models_for)
        overrides: dict[AgentRole, AgentSettingsOverride] = {}
        for role in self.configuration.overrides:
            resolved = await self._resolved(role.value, resolve.resolve(role), models_for)
            overrides[role] = AgentSettingsOverride(
                api_key=resolved.api_key,
                base_url=resolved.base_url,
                model=resolved.model,
                context_window=resolved.context_window,
            )
        return DiscoveredConfiguration(
            configuration=AgentConfiguration(defaults=defaults, overrides=overrides),
            catalog=DiscoveredModelCatalog(models_by_provider),
        )

    async def _resolved(
        self,
        label: str,
        settings: AgentSettings,
        models_for: Callable[[AgentSettings], Awaitable[list[ModelMetadata]]],
    ) -> AgentSettings:
        available = await models_for(settings)
        names = [model.name for model in available]
        if settings.model is None:
            name = names[0]
        elif settings.model in names:
            name = settings.model
        else:
            raise ConfigError(
                f'agent "{label}": configured model "{settings.model}" is not available '
                f"from provider at {settings.base_url} (available: {', '.join(names)})"
            )
        metadata = next(model for model in available if model.name == name)
        return AgentSettings(
            api_key=settings.api_key,
            base_url=settings.base_url,
            model=name,
            context_window=metadata.context_window or settings.context_window,
        )
