"""Domain failure types shared by every layer."""

from __future__ import annotations


class DomainError(Exception):
    """Base for expected failures the presentation layer translates once."""


class ModelCatalogError(DomainError):
    """Model catalog is unreachable or unusable."""


class UnknownAgentError(DomainError):
    """Raised when a caller requests an unknown agent role."""


class ConfigError(DomainError):
    """Configuration file is missing or otherwise unusable."""


class InvalidModelSelectionError(DomainError):
    """A runtime model selection is not available from the orchestrator's provider."""


class FileTooLargeError(DomainError):
    """Raised when an uploaded file part exceeds the configured per-file cap."""


__all__ = [
    "ConfigError",
    "DomainError",
    "FileTooLargeError",
    "InvalidModelSelectionError",
    "ModelCatalogError",
    "UnknownAgentError",
]
