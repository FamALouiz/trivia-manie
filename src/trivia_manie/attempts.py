import sqlite3

from .match_state import MatchState, close_slot, transition


def apply_attempt(
    db: sqlite3.Connection, state: MatchState, action: str, choice: str | None, now_ms: int
) -> None:
    """Settle an action already bound to the displayed attempt by the match engine."""
    if action == "start-steal":
        transition(db, state, "steal_live", deadline_ms=now_ms + 1000 * state.steal_seconds)
        return

    opening = state.phase == "opening_live"
    if action == "answer":
        if choice not in ("A", "B", "C", "D"):
            raise ValueError("Choose A, B, C, or D")
        if not opening and choice == state.opening_choice:
            raise ValueError("That choice was already tried by the opening team")
        if opening:
            db.execute(
                "UPDATE match_slots SET opening_choice = ? WHERE fixture_id = ? AND slot = ?",
                (choice, state.fixture_id, state.slot),
            )
        if choice == state.correct_choice:
            close_slot(db, state, state.opener_id if opening else state.opponent_id)
            return

    if opening:
        transition(db, state, "steal_ready")
    else:
        close_slot(db, state, None)
