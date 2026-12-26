import sqlite3
from dataclasses import dataclass
from itertools import combinations

from trivia_manie.storage.database import transaction


@dataclass(frozen=True)
class Fixture:
    id: int
    league_id: int
    team_a_id: int
    team_b_id: int
    starter_id: int
    status: str


def refresh_draft_fixtures(db: sqlite3.Connection, league_id: int) -> None:
    """Reconcile the pairings inside the caller's roster transaction."""
    team_ids = [
        row["id"]
        for row in db.execute("SELECT id FROM teams WHERE league_id = ? ORDER BY id", (league_id,))
    ]
    existing = {
        (row["team_a_id"], row["team_b_id"]): row["starter_id"]
        for row in db.execute(
            "SELECT team_a_id, team_b_id, starter_id FROM fixtures WHERE league_id = ?",
            (league_id,),
        )
    }
    # An even roster has one imaginary seat after its last registration.
    circle_size = len(team_ids) if len(team_ids) % 2 else len(team_ids) + 1
    for (i, first), (j, second) in combinations(enumerate(team_ids), 2):
        starter = first if j - i <= circle_size // 2 else second
        if existing.get((first, second)) != starter:
            db.execute(
                """INSERT INTO fixtures (league_id, team_a_id, team_b_id, starter_id)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(league_id, team_a_id, team_b_id)
                   DO UPDATE SET starter_id = excluded.starter_id""",
                (league_id, first, second, starter),
            )


def list_fixtures(db: sqlite3.Connection, league_id: int) -> tuple[Fixture, ...]:
    with transaction(db):
        league = db.execute("SELECT status FROM leagues WHERE id = ?", (league_id,)).fetchone()
        if league is None:
            raise ValueError(f"Unknown league {league_id}")
        if league["status"] == "setup":
            # Also populates drafts created before fixture support was installed.
            refresh_draft_fixtures(db, league_id)
        rows = db.execute(
            """SELECT id, league_id, team_a_id, team_b_id, starter_id, status FROM fixtures
               WHERE league_id = ? ORDER BY team_a_id, team_b_id""",
            (league_id,),
        )
        return tuple(Fixture(**dict(row)) for row in rows)
