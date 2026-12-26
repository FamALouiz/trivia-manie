import json
from pathlib import Path

import pytest

from tests.question_data import supplied
from trivia_manie.questions import load_question, load_question_set, parse_question_set


def test_loads_questions_in_supplied_order(tmp_path: Path) -> None:
    path = tmp_path / "set.json"
    path.write_text(json.dumps([supplied("second"), supplied("first")]), encoding="utf-8-sig")
    questions = load_question_set(path, per_team=1)
    assert [question.id for question in questions] == ["second", "first"]
    assert questions[0].choices == ("3", "5", "8", "9")
    assert questions[0].correct_choice == "C"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("id", "   "),
        ("type", "essay"),
        ("prompt", "   "),
        ("choices", ["A", "B", "C"]),
        ("choices", ["A", "  ", "C", "D"]),
        ("choices", ["Straße", "strasse ", "C", "D"]),
        ("correct_choice", "secret-invalid-answer"),
    ],
)
def test_identifies_invalid_item_and_field_without_its_contents(field: str, value: object) -> None:
    invalid = supplied("second")
    invalid[field] = value
    with pytest.raises(ValueError) as error:
        parse_question_set([supplied("first"), invalid], per_team=1)
    assert f"Question 2.{field}" in str(error.value)
    assert "secret-invalid-answer" not in str(error.value)


def test_checks_size_item_shape_and_unique_ids() -> None:
    with pytest.raises(ValueError, match="exactly 4"):
        parse_question_set([supplied("one")], per_team=2)
    with pytest.raises(ValueError, match="Question 2 must be an object"):
        parse_question_set([supplied("one"), None], per_team=1)
    with pytest.raises(ValueError, match="Question 2.id"):
        parse_question_set([supplied("one"), supplied("one")], per_team=1)
    with pytest.raises(ValueError, match="positive whole number"):
        parse_question_set([], per_team=0)


def test_loads_single_spare(tmp_path: Path) -> None:
    path = tmp_path / "spare.json"
    path.write_text(json.dumps(supplied("spare")), encoding="utf-8")
    assert load_question(path).id == "spare"
