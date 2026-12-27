import sqlite3
from dataclasses import asdict

import pytest

from trivia_manie.league import Rules, add_team, create_league
from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.match import MatchView, acknowledge_display, act, prepare_display, status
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
        assert first.prompt in ("First?", "Second?")
        next_prompt = "Second?" if first.prompt == "First?" else "First?"
        assert first.deadline_ms == 130_000
        assert first.correct_choice is None
        assert next_prompt not in str(asdict(first))
        review = move(db, first, "answer", 129_999, "B")
        assert review.phase == "review"
        assert review.correct_choice == "B"
        assert review.deadline_ms is None
        assert [team.score for team in review.teams] == [1, 0]
        assert move(db, first, "answer", 129_999, "B") == review
        second = move(db, review, "next", 140_000)
        assert second.prompt == next_prompt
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


def test_preparing_a_question_leaves_its_clock_stopped_until_paint_is_acknowledged() -> None:
    with open_database(":memory:") as db:
        start = ready(db)
        preview = prepare_display(db, start.fixture_id, "show", slot=1, revision=start.revision)
        assert preview.prompt in ("First?", "Second?")
        assert preview.correct_choice is None
        assert preview.deadline_ms is None
        assert preview.allowed_actions == ()
        resumed = status(db, start.fixture_id, now_ms=999_000)
        assert resumed.phase == "ready" and resumed.prompt is None
        live = acknowledge_display(
            db, start.fixture_id, slot=1, revision=preview.revision, display_clock=lambda: 999_000
        )
        assert live.prompt == preview.prompt
        assert live.deadline_ms == 1_029_000
        assert (
            acknowledge_display(
                db,
                start.fixture_id,
                slot=1,
                revision=preview.revision,
                display_clock=lambda: 1_000_000,
            )
            == live
        )


def test_prepared_next_locks_previous_review_and_cli_can_resume_the_pending_display() -> None:
    with open_database(":memory:") as db:
        live = move(db, ready(db), "show", 100_000)
        review = move(db, live, "answer", 100_100, "B")
        upcoming = prepare_display(
            db, live.fixture_id, "next", slot=1, revision=review.revision, now_ms=100_200
        )
        assert upcoming.slot == 2
        assert {live.prompt, upcoming.prompt} == {"First?", "Second?"}
        stale = move(db, review, "replace", 100_300)
        assert stale.phase == "ready" and stale.slot == 2 and stale.deadline_ms is None
        assert move(db, stale, "show", 200_000).deadline_ms == 230_000


@pytest.mark.parametrize("ack_first", [False, True])
def test_choice_during_a_delayed_acknowledgement_is_accepted_once(ack_first: bool) -> None:
    with open_database(":memory:") as db:
        start = ready(db)
        p = prepare_display(db, start.fixture_id, "show", slot=1, revision=start.revision)
        if ack_first:
            acknowledge_display(
                db, p.fixture_id, slot=1, revision=p.revision, display_clock=lambda: 10
            )
        result = acknowledge_display(
            db,
            p.fixture_id,
            slot=1,
            revision=p.revision,
            display_clock=lambda: 300,
            received_ms=100,
            action="answer",
            choice="B",
        )
        replay = acknowledge_display(
            db,
            p.fixture_id,
            slot=1,
            revision=p.revision,
            display_clock=lambda: 600,
        )
        assert replay == result
        assert replay.phase == "review"
        assert [team.score for team in replay.teams] == [1, 0]


def test_stale_presentation_cannot_start_or_answer_a_new_attempt() -> None:
    with open_database(":memory:") as db:
        start = ready(db)
        p = prepare_display(db, start.fixture_id, "show", slot=1, revision=start.revision)
        opening = acknowledge_display(
            db, p.fixture_id, slot=1, revision=p.revision, display_clock=lambda: 100
        )
        pending = move(db, opening, "answer", 200, "C")
        steal = prepare_display(db, p.fixture_id, "start-steal", slot=1, revision=pending.revision)
        assert steal.phase == "presenting_steal"
        assert steal.disabled_choices == ("C",) and steal.correct_choice is None
        late = acknowledge_display(
            db,
            p.fixture_id,
            slot=1,
            revision=p.revision,
            display_clock=lambda: 900_000,
            action="answer",
            choice="B",
        )
        assert late.phase == "steal_ready" and late.deadline_ms is None
        assert [team.score for team in late.teams] == [0, 0]
        assert (
            acknowledge_display(
                db, p.fixture_id, slot=1, revision=steal.revision, display_clock=lambda: 900_000
            ).deadline_ms
            == 915_000
        )
