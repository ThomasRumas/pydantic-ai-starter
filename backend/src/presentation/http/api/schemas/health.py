"""Health probe payload boundary model."""

from typing import Final, Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok"]


HEALTHY: Final = HealthResponse(status="ok")
