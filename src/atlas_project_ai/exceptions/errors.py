class AtlasError(Exception):
    """Base exception for Atlas Copilot."""


class ModelValidationError(AtlasError):
    """Raised when domain model data is invalid."""


class ResourceNotFoundError(AtlasError):
    """Raised when a requested resource does not exist."""


class AgentExecutionError(AtlasError):
    """Raised when an agent execution fails."""
