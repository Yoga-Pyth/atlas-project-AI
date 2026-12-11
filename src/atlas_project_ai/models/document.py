
from dataclasses import dataclass


@dataclass
class Document:
    document_id: str
    title: str
    content: str
    source: str

    def __post_init__(self) -> None:
        if not self.document_id.strip():
            raise ValueError("Document ID cannot be empty")

        if not self.title.strip():
            raise ValueError("Document title cannot be empty")

        if not self.content.strip():
            raise ValueError("Document content cannot be empty")

        if not self.source.strip():
            raise ValueError("Document source cannot be empty")