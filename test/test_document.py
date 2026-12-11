
import pytest

from atlas_project_ai.models import Document


def test_create_document():
    document = Document(
        document_id="D001",
        title="Python Guide",
        content="Python programming basics",
        source="Knowledge Base"
    )

    assert document.document_id == "D001"
    assert document.title == "Python Guide"
    assert document.content == "Python programming basics"
    assert document.source == "Knowledge Base"


def test_document_invalid_id():
    with pytest.raises(ValueError):
        Document("", "Python Guide", "Python basics", "Wiki")


def test_document_invalid_title():
    with pytest.raises(ValueError):
        Document("D001", "", "Python basics", "Wiki")


def test_document_invalid_content():
    with pytest.raises(ValueError):
        Document("D001", "Python Guide", "", "Wiki")


def test_document_invalid_source():
    with pytest.raises(ValueError):
        Document("D001", "Python Guide", "Python basics", "")
