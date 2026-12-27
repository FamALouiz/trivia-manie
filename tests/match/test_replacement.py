import json
import sqlite3
from pathlib import Path

import pytest

from trivia_manie.league import Rules, add_team, create_league
from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.match import MatchView, act, status
from trivia_manie.match.kickoff import start_fixture
from trivia_manie.storage.database import open_database


def question(key: str) -> dict[str, object]:
    return {
        "id": key,
        "type": "multiple_choice",
        "prompt": f"Prompt {key}",
        "choices": ["One", "Two", "Three", "Four"],
        "correct_choice": "B",
    }


def opening(db: sqlite3.Connection) -> MatchView:
    league = create_league(db, "League", Rules(1))
    for name in ("A", "B"):
        add_team(db, league.id, name)
    fixture = list_fixtures(db, league.id)[0]
    ready = start_fixture(db, fixture.id, [question("first"), question("second")])
    return act(db, fixture.id, "show", slot=1, revision=ready.revision, now_ms=1000)


def replace(db: sqlite3.Connection, view: MatchView, spare: object, now: int = 1001) -> MatchView:
    return act(
        db,
        view.fixture_id,
        "replace",
        slot=view.slot,
        revision=view.revision,
        replacement=spare,
        now_ms=now,
    )


def test_replacing_scored_question_reopens_current_slot_without_its_point() -> None:
    with open_database(":memory:") as db:
        view = opening(db)
        assert view.prompt in ("Prompt first", "Prompt second")
        shown_id = view.prompt.removeprefix("Prompt ")
        review = act(
            db, view.fixture_id, "answer", slot=1, revision=view.revision, choice="B", now_ms=1001
        )
        assert sum(team.score for team in review.teams) == 1
        ready = replace(db, review, question("fresh"))
        assert (ready.phase, ready.slot, ready.opener_id) == ("ready", 1, view.opener_id)
        assert (ready.prompt, ready.deadline_ms) == (None, None)
        assert sum(team.score for team in ready.teams) == 0
        fresh = act(db, view.fixture_id, "show", slot=1, revision=ready.revision, now_ms=2000)
        assert (fresh.prompt, fresh.deadline_ms) == ("Prompt fresh", 32_000)
        with pytest.raises(ValueError, match="shown"):
            replace(db, fresh, question(shown_id), now=2001)
        second_spare = replace(db, fresh, question("another"), now=2002)
        assert (second_spare.slot, second_spare.opener_id) == (1, view.opener_id)
        history = db.execute(
            "SELECT * FROM voided_questions WHERE fixture_id = ? ORDER BY revision",
            (view.fixture_id,),
        ).fetchall()
        assert [
            (row["slot"], row["question_id"], row["reversed_award_team_id"]) for row in history
        ] == [(1, shown_id, view.opener_id), (1, "fresh", None)]
        assert history[0]["prompt"] == view.prompt
        assert json.loads(history[0]["choices_json"]) == ["One", "Two", "Three", "Four"]
        assert (history[0]["correct_choice"], history[0]["opening_choice"]) == ("B", "B")


@pytest.mark.parametrize("phase", ["opening_live", "steal_ready", "steal_live", "review"])
def test_current_attempt_can_be_replaced_through_steal_review(phase: str) -> None:
    with open_database(":memory:") as db:
        view = opening(db)
        if phase != "opening_live":
            view = act(db, view.fixture_id, "pass", slot=1, revision=view.revision, now_ms=1001)
        if phase in ("steal_live", "review"):
            view = act(
                db, view.fixture_id, "start-steal", slot=1, revision=view.revision, now_ms=1002
            )
        if phase == "review":
            view = act(
                db,
                view.fixture_id,
                "answer",
                slot=1,
                revision=view.revision,
                choice="B",
                now_ms=1003,
            )
            assert view.awarded_team_id != view.opener_id
        assert view.phase == phase
        ready = replace(db, view, question("fresh"), now=1004)
        assert (ready.phase, ready.opener_id, ready.slot) == ("ready", view.opener_id, view.slot)
        assert all(team.score == 0 for team in ready.teams)


@pytest.mark.parametrize("spare", [None, {}, question("first"), question("second")])
def test_invalid_spare_preserves_question_deadline_and_award(spare: object) -> None:
    with open_database(":memory:") as db:
        view = opening(db)
        with pytest.raises(ValueError):
            replace(db, view, spare)
        assert status(db, view.fixture_id, now_ms=1002) == view
        review = act(
            db, view.fixture_id, "answer", slot=1, revision=view.revision, choice="B", now_ms=1003
        )
        with pytest.raises(ValueError):
            replace(db, review, spare, now=1004)
        assert status(db, view.fixture_id, now_ms=1005) == review


def test_failure_between_slot_and_phase_writes_recovers_original_question(tmp_path: Path) -> None:
    path = tmp_path / "correction.db"
    with open_database(path) as db:
        view = opening(db)
        db.execute(
            """CREATE TEMP TRIGGER break_replacement BEFORE UPDATE ON matches
               BEGIN SELECT RAISE(ABORT, 'interrupted'); END"""
        )
        with pytest.raises(sqlite3.IntegrityError, match="interrupted"):
            replace(db, view, question("fresh"))
    with open_database(path) as db:
        assert status(db, view.fixture_id, now_ms=1002) == view
        assert db.execute("SELECT COUNT(*) FROM voided_questions").fetchone()[0] == 0
        assert replace(db, view, question("fresh"), now=1003).phase == "ready"
