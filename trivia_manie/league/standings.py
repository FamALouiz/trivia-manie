import sqlite3
from dataclasses import dataclass


@dataclass(frozen=True)
class Standing:
    rank: int
    team_id: int
    name: str
    played: int
    wins: int
    draws: int
    losses: int
    points_for: int
    points_against: int
    difference: int
    league_points: int


def get_standings(db: sqlite3.Connection, league_id: int) -> tuple[Standing, ...]:
    if not db.execute("SELECT 1 FROM leagues WHERE id = ?", (league_id,)).fetchone():
        raise ValueError(f"Unknown league {league_id}")
    rows = db.execute(
        """
        WITH confirmed AS (
            SELECT f.team_a_id, f.team_b_id, r.score_a, r.score_b
            FROM fixtures AS f JOIN fixture_results AS r ON r.fixture_id = f.id
            WHERE f.league_id = :league AND f.status = 'confirmed'
        ), team_scores(team_id, scored, conceded) AS (
            SELECT team_a_id, score_a, score_b FROM confirmed
            UNION ALL
            SELECT team_b_id, score_b, score_a FROM confirmed
        ), totals AS (
            SELECT t.id AS team_id, t.name, t.name_key, COUNT(s.team_id) AS played,
                   COUNT(*) FILTER (WHERE scored > conceded) AS wins,
                   COUNT(*) FILTER (WHERE scored = conceded) AS draws,
                   COUNT(*) FILTER (WHERE scored < conceded) AS losses,
                   COALESCE(SUM(scored), 0) AS points_for,
                   COALESCE(SUM(conceded), 0) AS points_against
            FROM teams AS t LEFT JOIN team_scores AS s ON s.team_id = t.id
            WHERE t.league_id = :league GROUP BY t.id
        ), table_points AS (
            SELECT *, points_for - points_against AS difference, 3 * wins + draws AS league_points
            FROM totals
        )
        SELECT RANK() OVER (ORDER BY league_points DESC, difference DESC, points_for DESC) AS rank,
               team_id, name, played, wins, draws, losses,
               points_for, points_against, difference, league_points
        FROM table_points ORDER BY rank, name_key
        """,
        {"league": league_id},
    )
    return tuple(Standing(**row) for row in rows)
