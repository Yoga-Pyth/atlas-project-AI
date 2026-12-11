
from dataclasses import dataclass


@dataclass
class Answer:
    answer_id: str
    ticket_id: str
    text: str
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if not self.answer_id.strip():
            raise ValueError("Answer ID cannot be empty")

        if not self.ticket_id.strip():
            raise ValueError("Ticket ID cannot be empty")

        if not self.text.strip():
            raise ValueError("Answer text cannot be empty")

        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("Confidence must be between 0 and 1")