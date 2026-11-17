"""Agent administration endpoint."""

from fastapi import APIRouter

from src.application.agent_configuration import GetAgentConfiguration
from src.application.configuration import ConfigurationResolver
from src.presentation.http.api.schemas.agents import AgentConfigurationsResponse
from src.presentation.http.dependencies import ConfigurationDep, ModelCatalogDep


def create_agents_router() -> APIRouter:
    router = APIRouter()

    @router.get("/agents")
    async def list_agents(
        configuration: ConfigurationDep,
        catalog: ModelCatalogDep,
    ) -> AgentConfigurationsResponse:
        views = await GetAgentConfiguration(
            resolve_settings=ConfigurationResolver(configuration).resolve,
            catalog=catalog,
        ).execute()
        return AgentConfigurationsResponse.from_domain(views)

    return router
