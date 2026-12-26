import json
import sqlite3

from trivia_manie.questions import parse_question

from .state import MatchState, transition


def replace_question(db: sqlite3.Connection, state: MatchState, replacement: object) -> None:
    """Validate the spare and replace the displayed slot in the match action's transaction."""
    spare = parse_question(replacement, "Spare")
    if db.execute(
        "SELECT 1 FROM seen_questions WHERE league_id = ? AND question_id = ?",
        (state.league_id, spare.id),
    ).fetchone():
        raise ValueError("This spare has already been shown in the league")
    if db.execute(
        "SELECT 1 FROM match_slots WHERE fixture_id = ? AND question_id = ?",
        (state.fixture_id, spare.id),
    ).fetchone():
        raise ValueError("This spare is already queued for the match")
    db.execute(
        """INSERT INTO voided_questions (
               fixture_id, slot, revision, question_id, prompt, choices_json,
               correct_choice, opening_choice, reversed_award_team_id
           )
           SELECT fixture_id, slot, ?, question_id, prompt, choices_json,
                  correct_choice, opening_choice, awarded_team_id
           FROM match_slots WHERE fixture_id = ? AND slot = ?""",
        (state.revision, state.fixture_id, state.slot),
    )
    db.execute(
        """UPDATE match_slots SET question_id = ?, prompt = ?, choices_json = ?,
                  correct_choice = ?, opening_choice = NULL, awarded_team_id = NULL
           WHERE fixture_id = ? AND slot = ?""",
        (
            spare.id,
            spare.prompt,
            json.dumps(spare.choices, ensure_ascii=False),
            spare.correct_choice,
            state.fixture_id,
            state.slot,
        ),
    )
    transition(db, state, "ready")
