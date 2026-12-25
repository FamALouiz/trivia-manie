import json
import sqlite3
import time
from dataclasses import dataclass

from .database import transaction
from .match_state import MatchState, close_slot, load_state, reconcile, transition
from .standings import Standing, get_standings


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
    return time.time_ns() // 1_000_000 if now_ms is None else now_ms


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
) -> MatchView:
    """Apply a command to its displayed revision, returning the latest public view on replay."""
    now = _host_time(now_ms)
    with transaction(db):
        displayed = load_state(db, fixture_id)
        state = reconcile(db, displayed, now)
        if state.revision != displayed.revision or slot != state.slot or revision != state.revision:
            return _public_view(db, state)
        if action not in _actions(state):
            raise ValueError(f"Cannot {action} during {state.phase}")
        if action in ("show", "next"):
            _display_opening(db, state, state.slot + int(action == "next"), now)
        elif action == "answer" and state.phase == "opening_live":
            if choice not in ("A", "B", "C", "D"):
                raise ValueError("Choose A, B, C, or D")
            db.execute(
                "UPDATE match_slots SET opening_choice = ? WHERE fixture_id = ? AND slot = ?",
                (choice, fixture_id, slot),
            )
            if choice == state.correct_choice:
                close_slot(db, state, state.opener_id)
            else:
                transition(db, state, "steal_ready")
        else:
            raise ValueError(f"Unsupported match action {action}")
        return _public_view(db, load_state(db, fixture_id))
