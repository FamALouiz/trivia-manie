import sqlite3

from .match_state import MatchState, transition


def confirm_result(db: sqlite3.Connection, state: MatchState) -> None:
    """Finalize the reviewed fixture inside the match action's transaction."""
    db.execute(
        """INSERT INTO fixture_results (fixture_id, score_a, score_b)
           SELECT ?, COUNT(*) FILTER (WHERE awarded_team_id = ?),
                     COUNT(*) FILTER (WHERE awarded_team_id = ?)
           FROM match_slots WHERE fixture_id = ?""",
        (state.fixture_id, state.team_a_id, state.team_b_id, state.fixture_id),
    )
    db.execute("UPDATE fixtures SET status = 'confirmed' WHERE id = ?", (state.fixture_id,))
    db.execute(
        """UPDATE leagues SET status = 'complete'
           WHERE id = ? AND NOT EXISTS (
               SELECT 1 FROM fixtures WHERE league_id = leagues.id AND status != 'confirmed'
           )""",
        (state.league_id,),
    )
    transition(db, state, "confirmed")
