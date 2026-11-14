"""Model catalog endpoint."""

from fastapi import APIRouter

from src.application.configuration import ConfigurationResolver
from src.application.model_info import GetModelInfo
from src.presentation.http.api.schemas.model_info import ModelsInfoResponse
from src.presentation.http.dependencies import (
    ConfigurationDep,
    MaxUploadBytesDep,
    ModelCatalogDep,
)


def create_model_info_router() -> APIRouter:
    router = APIRouter()

    @router.get("/models-info")
    async def models_info(
        configuration: ConfigurationDep,
        catalog: ModelCatalogDep,
        max_upload_bytes: MaxUploadBytesDep,
    ) -> ModelsInfoResponse:
        result = await GetModelInfo(
            resolve_settings=ConfigurationResolver(configuration).resolve,
            catalog=catalog,
        ).execute()
        return ModelsInfoResponse.from_domain(
            result.models, result.active_model, max_upload_bytes
        )

    return router
