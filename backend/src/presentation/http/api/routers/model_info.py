"""Model information endpoint."""

from fastapi import APIRouter

from src.application.configuration import ConfigurationResolver
from src.application.model_info import GetModelInfo
from src.presentation.http.dependencies import ConfigurationDep, ModelCatalogDep
from src.presentation.http.schemas import ModelInfoResponse


def create_model_info_router() -> APIRouter:
    router = APIRouter()

    @router.get("/model-info")
    async def model_info(
        configuration: ConfigurationDep, catalog: ModelCatalogDep
    ) -> ModelInfoResponse:
        result = await GetModelInfo(
            resolve_settings=ConfigurationResolver(configuration).resolve,
            catalog=catalog,
        ).execute()
        return ModelInfoResponse(name=result.name, context_size=result.context_size)

    return router
