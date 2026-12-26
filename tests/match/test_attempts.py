import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from trivia_manie.league import Rules, add_team, create_league
from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.match import MatchView, act, status
from trivia_manie.match.kickoff import start_fixture
from trivia_manie.storage.database import open_database


def opening(db: sqlite3.Connection) -> MatchView:
    league = create_league(db, "Worked match", Rules(2, 30, 7))
    add_team(db, league.id, "A")
    add_team(db, league.id, "B")
    fixture = list_fixtures(db, league.id)[0]
    questions = [
        {
            "id": str(number),
            "type": "multiple_choice",
            "prompt": f"Prompt {number}",
            "choices": ["One", "Two", "Three", "Four"],
            "correct_choice": "B",
        }
        for number in range(1, 5)
    ]
    ready = start_fixture(db, fixture.id, questions)
    return act(db, ready.fixture_id, "show", slot=1, revision=ready.revision, now_ms=100_000)


def play(
    db: sqlite3.Connection, view: MatchView, action: str, now: int, choice: str | None = None
) -> MatchView:
    return act(
        db,
        view.fixture_id,
        action,
        slot=view.slot,
        revision=view.revision,
        now_ms=now,
        choice=choice,
    )


def test_wrong_answer_offers_fresh_steal_and_disables_only_the_tried_choice() -> None:
    with open_database(":memory:") as db:
        first = opening(db)
        pending = play(db, first, "answer", 105_000, "C")
        steal = play(db, pending, "start-steal", 105_250)
        assert steal.prompt == first.prompt
        assert steal.choices == first.choices
        assert steal.correct_choice is None
        assert steal.disabled_choices == ("C",)
        assert steal.deadline_ms == 112_250
        assert steal.active_team_id != first.active_team_id
        with pytest.raises(ValueError, match="already"):
            play(db, steal, "answer", 105_300, "C")
        assert status(db, first.fixture_id, now_ms=105_300) == steal


def test_worked_match_preserves_openers_after_a_steal_and_reaches_one_to_two() -> None:
    with open_database(":memory:") as db:
        first = opening(db)
        missed = play(db, first, "answer", 101_000, "D")
        steal = play(db, missed, "start-steal", 101_000)
        review = play(db, steal, "answer", 101_100, "B")
        assert [team.score for team in review.teams] == [0, 1]

        second = play(db, review, "next", 102_000)
        assert second.opener_id == steal.active_team_id
        review = play(db, second, "answer", 103_000, "B")
        assert [team.score for team in review.teams] == [0, 2]

        third = play(db, review, "next", 104_000)
        missed = play(db, third, "pass", 104_000)
        steal = play(db, missed, "start-steal", 104_000)
        assert steal.disabled_choices == ()
        review = status(db, first.fixture_id, now_ms=111_000)
        assert review.phase == "review"
        assert review.awarded_team_id is None

        fourth = play(db, review, "next", 112_000)
        missed = play(db, fourth, "answer", 142_000, "B")
        assert missed.phase == "steal_ready"
        steal = play(db, missed, "start-steal", 142_100)
        assert steal.disabled_choices == ()
        # A click targeted to the expired opening phase must not submit for A.
        assert play(db, fourth, "answer", 142_200, "B") == steal
        final = play(db, steal, "answer", 149_099, "B")
        assert final.phase == "review"
        assert final.next_opener_id is None
        assert [team.score for team in final.teams] == [1, 2]


@pytest.mark.parametrize(("action", "choice"), [("pass", None), ("answer", "A")])
def test_failed_steal_closes_without_awarding_a_point(action: str, choice: str | None) -> None:
    with open_database(":memory:") as db:
        first = opening(db)
        pending = play(db, first, "pass", 100_000)
        steal = play(db, pending, "start-steal", 100_000)
        review = play(db, steal, action, 100_001, choice)
        assert review.phase == "review"
        assert review.correct_choice == "B"
        assert review.awarded_team_id is None
        assert [team.score for team in review.teams] == [0, 0]


def test_answer_and_timeout_racing_at_deadline_leave_steal_pending(tmp_path: Path) -> None:
    path = tmp_path / "attempt.sqlite3"
    with open_database(path) as db:
        first = opening(db)
    ready = Barrier(2)

    def at_deadline(action: str) -> MatchView:
        with open_database(path) as db:
            ready.wait(timeout=10)
            if action == "answer":
                return play(db, first, "answer", 130_000, "B")
            return status(db, first.fixture_id, now_ms=130_000)

    with ThreadPoolExecutor(max_workers=2) as pool:
        answer, expired = pool.map(at_deadline, ["answer", "timeout"])
    assert answer == expired
    assert expired.phase == "steal_ready"
    assert expired.revision == first.revision + 1
    assert [team.score for team in expired.teams] == [0, 0]
