import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class MatchState:
    """Private snapshot used by command handlers inside a single transaction."""

    fixture_id: int
    league_id: int
    league_status: str
    slot: int
    phase: str
    revision: int
    deadline_ms: int | None
    display_revision: int | None
    team_a_id: int
    team_b_id: int
    starter_id: int
    questions_per_team: int
    opening_seconds: int
    steal_seconds: int
    question_id: str
    prompt: str
    choices_json: str
    correct_choice: str
    opening_choice: str | None
    awarded_team_id: int | None

    @property
    def total_slots(self) -> int:
        return self.questions_per_team * 2

    @property
    def opener_id(self) -> int:
        if self.slot % 2:
            return self.starter_id
        return self.team_b_id if self.starter_id == self.team_a_id else self.team_a_id

    @property
    def opponent_id(self) -> int:
        return self.team_b_id if self.opener_id == self.team_a_id else self.team_a_id


def load_state(db: sqlite3.Connection, fixture_id: int) -> MatchState:
    row = db.execute(
        """SELECT m.fixture_id, f.league_id, l.status AS league_status,
                  m.slot, m.phase, m.revision, m.deadline_ms, m.display_revision,
                  f.team_a_id, f.team_b_id,
                  f.starter_id, l.questions_per_team, l.opening_seconds, l.steal_seconds,
                  s.question_id, s.prompt, s.choices_json, s.correct_choice,
                  s.opening_choice, s.awarded_team_id
           FROM matches m
           JOIN fixtures f ON f.id = m.fixture_id
           JOIN leagues l ON l.id = f.league_id
           JOIN match_slots s ON s.fixture_id = m.fixture_id AND s.slot = m.slot
           WHERE m.fixture_id = ?""",
        (fixture_id,),
    ).fetchone()
    if row is None:
        raise ValueError(f"No match has started for fixture {fixture_id}")
    return MatchState(**row)


def transition(
    db: sqlite3.Connection,
    state: MatchState,
    phase: str,
    *,
    deadline_ms: int | None = None,
    slot: int | None = None,
    display_revision: int | None = None,
) -> None:
    db.execute(
        """UPDATE matches SET phase = ?, deadline_ms = ?, slot = ?, display_revision = ?,
                              revision = revision + 1
           WHERE fixture_id = ?""",
        (
            phase,
            deadline_ms,
            state.slot if slot is None else slot,
            display_revision,
            state.fixture_id,
        ),
    )


def close_slot(db: sqlite3.Connection, state: MatchState, awarded_team_id: int | None) -> None:
    db.execute(
        "UPDATE match_slots SET awarded_team_id = ? WHERE fixture_id = ? AND slot = ?",
        (awarded_team_id, state.fixture_id, state.slot),
    )
    transition(db, state, "review")


def reconcile(db: sqlite3.Connection, state: MatchState, now_ms: int) -> MatchState:
    if state.deadline_ms is None or now_ms < state.deadline_ms:
        return state
    if state.phase == "opening_live":
        transition(db, state, "steal_ready")
    elif state.phase == "steal_live":
        close_slot(db, state, None)
    return load_state(db, state.fixture_id)
