import json
import sqlite3
from dataclasses import dataclass
from typing import Literal

from trivia_manie.league import get_league
from trivia_manie.questions import parse_question_set
from trivia_manie.storage.database import transaction


@dataclass(frozen=True)
class ReadyMatch:
    fixture_id: int
    opener_id: int
    total_slots: int
    slot: int = 1
    revision: int = 0
    phase: Literal["ready"] = "ready"


def start_fixture(db: sqlite3.Connection, fixture_id: int, question_data: object) -> ReadyMatch:
    """Validate the set and admit a single active match to its league."""
    with transaction(db):
        fixture = db.execute("SELECT * FROM fixtures WHERE id = ?", (fixture_id,)).fetchone()
        if fixture is None:
            raise ValueError(f"Unknown fixture {fixture_id}")
        league = get_league(db, fixture["league_id"])
        if len(league.teams) < 2:
            raise ValueError("A fixture requires at least two registered teams")
        active = db.execute(
            "SELECT id FROM fixtures WHERE league_id = ? AND status = 'active'", (league.id,)
        ).fetchone()
        if active is not None:
            raise ValueError(f"Resume active fixture {active['id']} before starting another")
        if fixture["status"] != "unplayed" or league.status == "complete":
            raise ValueError(f"Fixture {fixture_id} has already been played")
        questions = parse_question_set(question_data, league.rules.questions_per_team)
        db.execute("INSERT INTO matches (fixture_id) VALUES (?)", (fixture_id,))
        for slot, question in enumerate(questions, start=1):
            seen = db.execute(
                "SELECT 1 FROM seen_questions WHERE league_id = ? AND question_id = ?",
                (league.id, question.id),
            ).fetchone()
            if seen is not None:
                raise ValueError(f"Question {slot}.id has already been shown in this league")
            db.execute(
                """INSERT INTO match_slots
                   (fixture_id, slot, question_id, prompt, choices_json, correct_choice)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    fixture_id,
                    slot,
                    question.id,
                    question.prompt,
                    json.dumps(question.choices, ensure_ascii=False),
                    question.correct_choice,
                ),
            )
        db.execute("UPDATE fixtures SET status = 'active' WHERE id = ?", (fixture_id,))
        db.execute("UPDATE leagues SET status = 'active' WHERE id = ?", (league.id,))
        return ReadyMatch(fixture_id, fixture["starter_id"], len(questions))
