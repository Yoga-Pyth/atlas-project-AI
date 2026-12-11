
import pytest

from atlas_project_ai.exceptions import (
    AgentExecutionError,
    AtlasError,
    ModelValidationError,
    ResourceNotFoundError,
)


def test_atlas_error_is_base_exception():
    assert issubclass(AtlasError, Exception)


def test_model_validation_error_inheritance():
    assert issubclass(ModelValidationError, AtlasError)


def test_resource_not_found_error_inheritance():
    assert issubclass(ResourceNotFoundError, AtlasError)


def test_agent_execution_error_inheritance():
    assert issubclass(AgentExecutionError, AtlasError)


def test_atlas_error_message():
    with pytest.raises(AtlasError, match="Atlas error"):
        raise AtlasError("Atlas error")


def test_model_validation_error_message():
    with pytest.raises(ModelValidationError, match="Invalid model"):
        raise ModelValidationError("Invalid model")


def test_resource_not_found_error_message():
    with pytest.raises(ResourceNotFoundError, match="Ticket not found"):
        raise ResourceNotFoundError("Ticket not found")


def test_agent_execution_error_message():
    with pytest.raises(AgentExecutionError, match="Agent failed"):
        raise AgentExecutionError("Agent failed")
