"""Domain failure types shared by every layer."""

from __future__ import annotations


class DomainError(Exception):
    """Base for expected failures the presentation layer translates once."""


class ModelCatalogError(DomainError):
    """Model catalog is unreachable or unusable."""


class ModelNotFoundError(ModelCatalogError):
    """Configured model is unavailable from the provider."""


class UnknownAgentError(DomainError):
    """Raised when a caller requests an unknown agent role."""


class ConfigError(DomainError):
    """Configuration file is missing or otherwise unusable."""


__all__ = [
    "ConfigError",
    "DomainError",
    "ModelCatalogError",
    "ModelNotFoundError",
    "UnknownAgentError",
]
