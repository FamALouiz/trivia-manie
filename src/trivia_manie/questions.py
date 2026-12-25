import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, cast
import random

ChoiceLetter = Literal["A", "B", "C", "D"]


@dataclass(frozen=True, slots=True)
class Question:
    id: str
    prompt: str
    choices: tuple[str, ...]
    correct_choice: ChoiceLetter = field(repr=False)


def _text(value: object, location: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{location} must be nonblank text.")
    return value.strip()


def parse_question(value: object, location: str = "Question") -> Question:
    """Validate a supplier object without including its contents in diagnostics."""
    if not isinstance(value, dict):
        raise ValueError(f"{location} must be an object.")
    if value.get("type") != "multiple_choice":
        raise ValueError(f"{location}.type must be multiple_choice.")
    question_id = _text(value.get("id"), f"{location}.id")
    prompt = _text(value.get("prompt"), f"{location}.prompt")
    raw_choices = value.get("choices")
    if not isinstance(raw_choices, list) or len(raw_choices) != 4:
        raise ValueError(f"{location}.choices must contain exactly four choices.")
    choices = tuple(
        _text(raw, f"{location}.choices[{index}]") for index, raw in enumerate(raw_choices)
    )
    if len({choice.casefold() for choice in choices}) != len(choices):
        raise ValueError(f"{location}.choices must contain four distinct choices.")
    correct = value.get("correct_choice")
    if correct not in ("A", "B", "C", "D"):
        raise ValueError(f"{location}.correct_choice must be one letter from A to D.")
    return Question(question_id, prompt, choices, cast(ChoiceLetter, correct))


def read_question_file(path: Path) -> object:
    """Decode supplier JSON before opening a database transaction."""
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path.name} must be UTF-8 encoded.") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{path.name} has invalid JSON at line {exc.lineno}, column {exc.colno}."
        ) from exc


def load_question(path: Path) -> Question:
    """Read a single replacement question."""
    return parse_question(read_question_file(path))


def load_question_set(path: Path, per_team: int) -> tuple[Question, ...]:
    return parse_question_set(read_question_file(path), per_team)


def parse_question_set(value: object, per_team: int) -> tuple[Question, ...]:
    """Return all validated questions before the caller starts a fixture."""
    if type(per_team) is not int or per_team < 1:
        raise ValueError("Questions per team must be a positive whole number.")
    if not isinstance(value, list) or len(value) < per_team:
        raise ValueError(f"Supply a JSON list of at least {per_team} questions.")
    questions: list[Question] = []
    seen: set[str] = set()
    random.shuffle(value)
    for index, raw in enumerate(value, start=1):
        question = parse_question(raw, f"Question {index}")
        if question.id in seen:
            raise ValueError(f"Question {index}.id duplicates an earlier question ID.")
        seen.add(question.id)
        questions.append(question)
    return tuple(questions)
