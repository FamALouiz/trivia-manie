import sqlite3
from dataclasses import dataclass

from trivia_manie.storage.database import transaction

from .fixtures import refresh_draft_fixtures


@dataclass(frozen=True)
class Rules:
    questions_per_team: int = 10
    opening_seconds: int = 30
    steal_seconds: int = 15

    def __post_init__(self) -> None:
        for field in ("questions_per_team", "opening_seconds", "steal_seconds"):
            value = getattr(self, field)
            if type(value) is not int or value <= 0:
                raise ValueError(f"{field} must be a positive whole number")


@dataclass(frozen=True)
class Team:
    id: int
    name: str


@dataclass(frozen=True)
class League:
    id: int
    name: str
    status: str
    rules: Rules
    teams: tuple[Team, ...]


def _name(value: str) -> str:
    name = value.strip()
    if not name:
        raise ValueError("A name is required")
    return name


def get_league(db: sqlite3.Connection, league_id: int) -> League:
    row = db.execute("SELECT * FROM leagues WHERE id = ?", (league_id,)).fetchone()
    if row is None:
        raise ValueError(f"Unknown league {league_id}")
    teams = db.execute("SELECT id, name FROM teams WHERE league_id = ? ORDER BY id", (league_id,))
    return League(
        row["id"],
        row["name"],
        row["status"],
        Rules(row["questions_per_team"], row["opening_seconds"], row["steal_seconds"]),
        tuple(Team(team["id"], team["name"]) for team in teams),
    )


def create_league(db: sqlite3.Connection, name: str, rules: Rules = Rules()) -> League:
    with transaction(db):
        row = db.execute(
            """INSERT INTO leagues (name, questions_per_team, opening_seconds, steal_seconds)
               VALUES (?, ?, ?, ?) RETURNING id""",
            (_name(name), rules.questions_per_team, rules.opening_seconds, rules.steal_seconds),
        ).fetchone()
        return get_league(db, row["id"])


def _editable_league(db: sqlite3.Connection, league_id: int) -> League:
    league = get_league(db, league_id)
    if league.status != "setup":
        raise ValueError("League setup is locked after kickoff")
    return league


def configure_league(
    db: sqlite3.Connection,
    league_id: int,
    *,
    questions_per_team: int | None = None,
    opening_seconds: int | None = None,
    steal_seconds: int | None = None,
) -> League:
    with transaction(db):
        current = _editable_league(db, league_id).rules
        rules = Rules(
            current.questions_per_team if questions_per_team is None else questions_per_team,
            current.opening_seconds if opening_seconds is None else opening_seconds,
            current.steal_seconds if steal_seconds is None else steal_seconds,
        )
        db.execute(
            """UPDATE leagues SET questions_per_team = ?, opening_seconds = ?, steal_seconds = ?
               WHERE id = ?""",
            (rules.questions_per_team, rules.opening_seconds, rules.steal_seconds, league_id),
        )
        return get_league(db, league_id)


def add_team(db: sqlite3.Connection, league_id: int, name: str) -> Team:
    with transaction(db):
        _editable_league(db, league_id)
        name = _name(name)
        try:
            row = db.execute(
                "INSERT INTO teams (league_id, name, name_key) VALUES (?, ?, ?) RETURNING id",
                (league_id, name, name.casefold()),
            ).fetchone()
        except sqlite3.IntegrityError as exc:
            raise ValueError("A team with this name already exists in this league") from exc
        refresh_draft_fixtures(db, league_id)
        return Team(row["id"], name)


def rename_team(db: sqlite3.Connection, league_id: int, team_id: int, name: str) -> Team:
    with transaction(db):
        _editable_league(db, league_id)
        name = _name(name)
        try:
            row = db.execute(
                """UPDATE teams SET name = ?, name_key = ?
                   WHERE league_id = ? AND id = ? RETURNING id""",
                (name, name.casefold(), league_id, team_id),
            ).fetchone()
        except sqlite3.IntegrityError as exc:
            raise ValueError("A team with this name already exists in this league") from exc
        if row is None:
            raise ValueError(f"Unknown team {team_id} in league {league_id}")
        return Team(team_id, name)


def remove_team(db: sqlite3.Connection, league_id: int, team_id: int) -> None:
    with transaction(db):
        _editable_league(db, league_id)
        removed = db.execute(
            "DELETE FROM teams WHERE id = ? AND league_id = ?", (team_id, league_id)
        )
        if removed.rowcount == 0:
            raise ValueError(f"Unknown team {team_id} in league {league_id}")
        refresh_draft_fixtures(db, league_id)


def list_leagues(db: sqlite3.Connection) -> tuple[League, ...]:
    return tuple(
        get_league(db, row["id"]) for row in db.execute("SELECT id FROM leagues ORDER BY id")
    )
