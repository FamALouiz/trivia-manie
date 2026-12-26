import json
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, replace

from trivia_manie.clock import epoch_ms
from trivia_manie.league.standings import Standing, get_standings
from trivia_manie.storage.database import transaction

from .attempts import apply_attempt
from .replacement import replace_question
from .results import confirm_result
from .state import MatchState, load_state, reconcile, transition


@dataclass(frozen=True)
class TeamScore:
    id: int
    name: str
    score: int


@dataclass(frozen=True)
class MatchView:
    fixture_id: int
    league_id: int
    league_status: str
    slot: int
    total_slots: int
    revision: int
    phase: str
    opener_id: int
    next_opener_id: int | None
    active_team_id: int | None
    teams: tuple[TeamScore, ...]
    allowed_actions: tuple[str, ...]
    deadline_ms: int | None
    prompt: str | None
    choices: tuple[str, ...]
    disabled_choices: tuple[str, ...]
    correct_choice: str | None
    awarded_team_id: int | None
    standings: tuple[Standing, ...]


def _actions(state: MatchState) -> tuple[str, ...]:
    if state.phase == "review":
        return ("next" if state.slot < state.total_slots else "confirm", "replace")
    return {
        "ready": ("show",),
        "opening_live": ("answer", "pass", "replace"),
        "steal_ready": ("start-steal", "replace"),
        "steal_live": ("answer", "pass", "replace"),
        "confirmed": (),
    }[state.phase]


def _public_view(db: sqlite3.Connection, state: MatchState) -> MatchView:
    rows = db.execute(
        """SELECT t.id, t.name, COUNT(s.awarded_team_id) AS score
           FROM teams t LEFT JOIN match_slots s ON s.fixture_id = ? AND s.awarded_team_id = t.id
           WHERE t.id IN (?, ?) GROUP BY t.id ORDER BY t.id""",
        (state.fixture_id, state.team_a_id, state.team_b_id),
    )
    revealed = state.phase in ("review", "confirmed")
    displayed = state.phase in ("opening_live", "steal_live") or revealed
    return MatchView(
        fixture_id=state.fixture_id,
        league_id=state.league_id,
        league_status=state.league_status,
        slot=state.slot,
        total_slots=state.total_slots,
        revision=state.revision,
        phase=state.phase,
        opener_id=state.opener_id,
        next_opener_id=state.opponent_id if state.slot < state.total_slots else None,
        active_team_id={"opening_live": state.opener_id, "steal_live": state.opponent_id}.get(
            state.phase
        ),
        teams=tuple(TeamScore(**row) for row in rows),
        allowed_actions=_actions(state),
        deadline_ms=state.deadline_ms,
        prompt=state.prompt if displayed else None,
        choices=tuple(json.loads(state.choices_json)) if displayed else (),
        disabled_choices=(state.opening_choice,)
        if state.phase == "steal_live" and state.opening_choice
        else (),
        correct_choice=state.correct_choice if revealed else None,
        awarded_team_id=state.awarded_team_id if revealed else None,
        standings=get_standings(db, state.league_id) if state.phase == "confirmed" else (),
    )


def _host_time(now_ms: int | None) -> int:
    return epoch_ms() if now_ms is None else now_ms


def status(db: sqlite3.Connection, fixture_id: int, *, now_ms: int | None = None) -> MatchView:
    now = _host_time(now_ms)
    with transaction(db):
        state = reconcile(db, load_state(db, fixture_id), now)
        return _public_view(db, state)


def _display_opening(db: sqlite3.Connection, state: MatchState, slot: int, now: int) -> None:
    db.execute(
        """INSERT INTO seen_questions (league_id, question_id)
           SELECT ?, question_id FROM match_slots WHERE fixture_id = ? AND slot = ?""",
        (state.league_id, state.fixture_id, slot),
    )
    transition(db, state, "opening_live", slot=slot, deadline_ms=now + 1000 * state.opening_seconds)


def prepare_display(
    db: sqlite3.Connection,
    fixture_id: int,
    action: str,
    *,
    slot: int,
    revision: int,
    now_ms: int | None = None,
) -> MatchView:
    """Reserve one screen revision and return just the material the room will see."""
    with transaction(db):
        state = reconcile(db, load_state(db, fixture_id), _host_time(now_ms))
        if (state.slot, state.revision) != (slot, revision):
            return _public_view(db, state)
        if action not in ("show", "next", "start-steal") or action not in _actions(state):
            raise ValueError(f"Cannot prepare {action} during {state.phase}")
        steal = action == "start-steal"
        transition(
            db,
            state,
            "steal_ready" if steal else "ready",
            slot=slot + int(action == "next"),
            display_revision=state.revision + 1,
        )
        pending = load_state(db, fixture_id)
        return replace(
            _public_view(db, pending),
            phase="presenting_steal" if steal else "presenting_opening",
            active_team_id=pending.opponent_id if steal else pending.opener_id,
            prompt=pending.prompt,
            choices=tuple(json.loads(pending.choices_json)),
            disabled_choices=(pending.opening_choice,) if steal and pending.opening_choice else (),
            allowed_actions=(),
        )


def acknowledge_display(
    db: sqlite3.Connection,
    fixture_id: int,
    *,
    slot: int,
    revision: int,
    display_clock: Callable[[], int],
    action: str | None = None,
    choice: str | None = None,
    received_ms: int | None = None,
) -> MatchView:
    """Start the clock only for the preparation acknowledged by the visible host."""
    with transaction(db):
        state = load_state(db, fixture_id)
        if action not in (None, "answer", "pass"):
            raise ValueError("A displayed attempt accepts an answer or pass")
        now = display_clock()
        if state.display_revision == revision and (state.slot, state.revision) == (slot, revision):
            if state.phase == "ready":
                _display_opening(db, state, slot, now)
            else:
                apply_attempt(db, state, "start-steal", None, now)
            db.execute(
                "UPDATE matches SET display_revision = ? WHERE fixture_id = ?",
                (revision, fixture_id),
            )
            state = load_state(db, fixture_id)
        # A visible host can submit its choice while the acknowledgement response
        # is still in transit. Both requests refer to the same reserved revision.
        arrived = now if received_ms is None else received_ms
        state = reconcile(db, state, arrived if action else now)
        if (
            action is not None
            and state.display_revision == revision
            and state.slot == slot
            and state.revision == revision + 1
            and state.phase in ("opening_live", "steal_live")
        ):
            apply_attempt(db, state, action, choice, arrived)
            state = load_state(db, fixture_id)
        return _public_view(db, state)


def act(
    db: sqlite3.Connection,
    fixture_id: int,
    action: str,
    *,
    slot: int,
    revision: int,
    choice: str | None = None,
    replacement: object = None,
    now_ms: int | None = None,
    display_clock: Callable[[], int] | None = None,
) -> MatchView:
    """Apply a command to its displayed revision, returning the latest public view on replay."""
    now = _host_time(now_ms)
    with transaction(db):
        displayed = load_state(db, fixture_id)
        state = reconcile(db, displayed, now)
        if action == "confirm" and state.phase == "confirmed":
            return _public_view(db, state)
        if state.revision != displayed.revision or slot != state.slot or revision != state.revision:
            return _public_view(db, state)
        if action not in _actions(state):
            raise ValueError(f"Cannot {action} during {state.phase}")
        if action in ("show", "next", "start-steal"):
            now = display_clock() if display_clock else _host_time(now_ms)
        if action in ("show", "next"):
            _display_opening(db, state, state.slot + int(action == "next"), now)
        elif action in ("answer", "pass", "start-steal"):
            apply_attempt(db, state, action, choice, now)
        elif action == "confirm":
            confirm_result(db, state)
        elif action == "replace":
            replace_question(db, state, replacement)
        else:
            raise ValueError(f"Unsupported match action {action}")
        return _public_view(db, load_state(db, fixture_id))
