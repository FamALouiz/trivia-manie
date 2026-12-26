import sqlite3
from dataclasses import asdict

from trivia_manie.league import Rules, add_team, create_league
from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.match import MatchView, act, status
from trivia_manie.match.kickoff import start_fixture
from trivia_manie.storage.database import open_database


def ready(db: sqlite3.Connection) -> MatchView:
    league = create_league(db, "League", Rules(1))
    add_team(db, league.id, "Lions")
    add_team(db, league.id, "Owls")
    fixture = list_fixtures(db, league.id)[0]
    start_fixture(
        db,
        fixture.id,
        [
            {
                "id": name,
                "prompt": name + "?",
                "type": "multiple_choice",
                "choices": ["One", "Two", "Three", "Four"],
                "correct_choice": "B",
            }
            for name in ("First", "Second")
        ],
    )
    return status(db, fixture.id, now_ms=100_000)


def move(
    db: sqlite3.Connection, view: MatchView, action: str, now: int, choice: str | None = None
) -> MatchView:
    return act(
        db,
        view.fixture_id,
        action,
        slot=view.slot,
        revision=view.revision,
        choice=choice,
        now_ms=now,
    )


def test_opening_attempts_play_a_complete_draw_before_confirmation() -> None:
    with open_database(":memory:") as db:
        initial = ready(db)
        assert initial.prompt is None
        first = move(db, initial, "show", 100_000)
        assert first.prompt == "First?"
        assert first.deadline_ms == 130_000
        assert first.correct_choice is None
        assert "Second?" not in str(asdict(first))
        review = move(db, first, "answer", 129_999, "B")
        assert review.phase == "review"
        assert review.correct_choice == "B"
        assert review.deadline_ms is None
        assert [team.score for team in review.teams] == [1, 0]
        assert move(db, first, "answer", 129_999, "B") == review
        second = move(db, review, "next", 140_000)
        assert second.opener_id == review.next_opener_id != first.opener_id
        assert second.deadline_ms == 170_000
        assert move(db, review, "next", 140_001) == second
        final = move(db, second, "answer", 141_000, "B")
        assert [team.score for team in final.teams] == [1, 1]
        assert final.next_opener_id is None
        assert "next" not in final.allowed_actions


def test_exact_deadline_commits_timeout_and_cannot_answer_for_new_team() -> None:
    with open_database(":memory:") as db:
        first = move(db, ready(db), "show", 100_000)
        at_zero = move(db, first, "answer", 130_000, "B")
        assert at_zero.phase == "steal_ready"
        assert at_zero.deadline_ms is None
        assert at_zero.correct_choice is None
        assert [team.score for team in at_zero.teams] == [0, 0]
        assert status(db, first.fixture_id, now_ms=140_000) == at_zero
