
from dataclasses import dataclass


@dataclass
class Ticket:
    ticket_id: str
    title: str
    description: str
    status: str = "open"
    priority: str = "medium"

    def __post_init__(self) -> None:
        if not self.ticket_id.strip():
            raise ValueError("Ticket ID cannot be empty")

        if not self.title.strip():
            raise ValueError("Ticket title cannot be empty")

        if self.status not in {"open", "in_progress", "closed"}:
            raise ValueError("Invalid ticket status")

        if self.priority not in {"low", "medium", "high"}:
            raise ValueError("Invalid ticket priority")