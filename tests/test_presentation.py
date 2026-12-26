import pytest
from test_match import move, ready

from trivia_manie.match import acknowledge_display, prepare_display, status
from trivia_manie.storage.database import open_database


def test_preparing_a_question_leaves_its_clock_stopped_until_paint_is_acknowledged() -> None:
    with open_database(":memory:") as db:
        start = ready(db)
        preview = prepare_display(db, start.fixture_id, "show", slot=1, revision=start.revision)
        assert preview.prompt == "First?"
        assert preview.correct_choice is None
        assert preview.deadline_ms is None
        assert preview.allowed_actions == ()
        resumed = status(db, start.fixture_id, now_ms=999_000)
        assert resumed.phase == "ready" and resumed.prompt is None
        live = acknowledge_display(
            db, start.fixture_id, slot=1, revision=preview.revision, display_clock=lambda: 999_000
        )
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
        assert upcoming.prompt == "Second?" and upcoming.slot == 2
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
