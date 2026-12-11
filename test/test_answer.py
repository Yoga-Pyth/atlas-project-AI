
import pytest

from atlas_project_ai.models import Answer


def test_create_answer():
    answer = Answer(
        answer_id="A001",
        ticket_id="T001",
        text="Please reset your password",
        confidence=0.95
    )

    assert answer.answer_id == "A001"
    assert answer.ticket_id == "T001"
    assert answer.text == "Please reset your password"
    assert answer.confidence == 0.95


def test_answer_default_confidence():
    answer = Answer(
        "A001",
        "T001",
        "Please reset your password"
    )

    assert answer.confidence == 1.0


def test_answer_invalid_id():
    with pytest.raises(ValueError):
        Answer("", "T001", "Password reset")


def test_answer_invalid_ticket_id():
    with pytest.raises(ValueError):
        Answer("A001", "", "Password reset")


def test_answer_invalid_text():
    with pytest.raises(ValueError):
        Answer("A001", "T001", "")


def test_answer_confidence_above_limit():
    with pytest.raises(ValueError):
        Answer("A001", "T001", "Answer", 1.5)


def test_answer_confidence_below_limit():
    with pytest.raises(ValueError):
        Answer("A001", "T001", "Answer", -0.5)


def test_answer_confidence_boundary_values():
    low = Answer("A001", "T001", "Answer", 0.0)
    high = Answer("A002", "T001", "Answer", 1.0)

    assert low.confidence == 0.0
    assert high.confidence == 1.0
