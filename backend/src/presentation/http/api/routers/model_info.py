"""Model information endpoint."""

from fastapi import APIRouter

from src.application.configuration import ConfigurationResolver
from src.application.model_info import GetModelInfo
from src.presentation.http.api.schemas.model_info import ModelInfoResponse
from src.presentation.http.dependencies import ConfigurationDep, ModelCatalogDep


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
        return ModelInfoResponse.from_domain(result)

    return router
