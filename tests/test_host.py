import sqlite3
from collections.abc import Iterator

from trivia_manie.cli.terminal import HostInput, run_host
from trivia_manie.league import Rules, add_team, create_league
from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.match import act, status
from trivia_manie.match.kickoff import start_fixture
from trivia_manie.storage.database import open_database


def new_game(db: sqlite3.Connection) -> int:
    league = create_league(db, "League", Rules(1))
    for name in ("Red", "Green"):
        add_team(db, league.id, name)
    fixture = list_fixtures(db, league.id)[0]
    start_fixture(
        db,
        fixture.id,
        [
            {
                "id": str(i),
                "type": "multiple_choice",
                "prompt": f"Prompt {i}",
                "choices": ["One", "Two", "Three", "Four"],
                "correct_choice": "B",
            }
            for i in range(2)
        ],
    )
    return fixture.id


class Script:
    def __init__(self, now: int, events: list[HostInput]) -> None:
        self.now = now
        self.events: Iterator[HostInput] = iter(events)
        self.next = next(self.events)
        self.output: list[str] = []

    def wait(self, timeout: float) -> HostInput | None:
        wake = self.now + round(timeout * 1000)
        if self.next.received_ms > wake:
            self.now = wake
            return None
        event = self.next
        self.now = event.received_ms
        self.next = next(self.events, event)
        return event

    def run(self, db: sqlite3.Connection, fixture: int) -> None:
        run_host(
            db, fixture, clock=lambda: self.now, wait_input=self.wait, write=self.output.append
        )


def test_idle_opening_times_out_and_stale_line_cannot_answer_the_steal() -> None:
    with open_database(":memory:") as db:
        fixture = new_game(db)
        script = Script(
            100_000,
            [HostInput("0 show", 100_000), HostInput("1 B", 130_001), HostInput("quit", 131_000)],
        )
        script.run(db, fixture)
        view = status(db, fixture, now_ms=131_000)
        assert view.phase == "steal_live"
        assert view.deadline_ms == 145_000
        assert [team.score for team in view.teams] == [0, 0]


def test_reopen_preserves_time_and_leaves_an_undisplayed_steal_pending() -> None:
    with open_database(":memory:") as db:
        fixture = new_game(db)
        act(db, fixture, "show", slot=1, revision=0, now_ms=100_000)
        early = Script(112_000, [HostInput("quit", 112_000)])
        early.run(db, fixture)
        assert "18s remaining" in early.output
        late = Script(131_000, [HostInput("quit", 140_000)])
        late.run(db, fixture)
        pending = status(db, fixture, now_ms=140_000)
        assert pending.phase == "steal_ready" and pending.deadline_ms is None
        restored = Script(
            140_000, [HostInput("2 start-steal", 142_000), HostInput("quit", 142_001)]
        )
        restored.run(db, fixture)
        assert status(db, fixture, now_ms=142_001).deadline_ms == 157_000
        expired = Script(157_001, [HostInput(None, 157_001)])
        expired.run(db, fixture)
        assert "No point." in expired.output[0]
        assert status(db, fixture, now_ms=157_001).phase == "review"


def test_host_recovers_from_a_bad_command_and_duplicate_activation() -> None:
    with open_database(":memory:") as db:
        fixture = new_game(db)
        script = Script(
            100_000,
            [
                HostInput("0 fizz", 100_000),
                HostInput("0 show", 100_010),
                HostInput("1 B", 100_050),
                HostInput("1 B", 100_060),
                HostInput("quit", 100_070),
            ],
        )
        script.run(db, fixture)
        view = status(db, fixture, now_ms=100_100)
        assert view.phase == "review"
        assert [team.score for team in view.teams] == [1, 0]
        assert any("Cannot fizz" in line for line in script.output)


def test_second_host_scores_before_the_local_operator_submits_a_stale_choice() -> None:
    with open_database(":memory:") as db:
        fixture = new_game(db)
        act(db, fixture, "show", slot=1, revision=0, now_ms=0)
        events = iter([HostInput("1 B", 10), HostInput("quit", 20)])

        def wait(seconds: float) -> HostInput:
            event = next(events)
            if event.received_ms == 10:
                act(db, fixture, "answer", slot=1, revision=1, choice="C", now_ms=9)
            return event

        run_host(db, fixture, wait_input=wait, clock=lambda: 10, write=lambda text: None)
        view = status(db, fixture, now_ms=20)
        assert view.phase == "steal_live"
        assert view.disabled_choices == ("C",)
        assert [team.score for team in view.teams] == [0, 0]
