
import pytest

from atlas_project_ai.models import Ticket


def test_create_ticket():
    ticket = Ticket(
        ticket_id="T001",
        title="Login Issue",
        description="Unable to login"
    )

    assert ticket.ticket_id == "T001"
    assert ticket.title == "Login Issue"
    assert ticket.description == "Unable to login"


def test_ticket_default_status():
    ticket = Ticket("T001", "Login Issue", "Login problem")

    assert ticket.status == "open"


def test_ticket_default_priority():
    ticket = Ticket("T001", "Login Issue", "Login problem")

    assert ticket.priority == "medium"


def test_ticket_invalid_id():
    with pytest.raises(ValueError):
        Ticket("", "Login Issue", "Login problem")


def test_ticket_invalid_title():
    with pytest.raises(ValueError):
        Ticket("T001", "", "Login problem")


def test_ticket_invalid_status():
    with pytest.raises(ValueError):
        Ticket(
            "T001",
            "Login Issue",
            "Login problem",
            status="unknown"
        )


def test_ticket_invalid_priority():
    with pytest.raises(ValueError):
        Ticket(
            "T001",
            "Login Issue",
            "Login problem",
            priority="urgent"
        )
