import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any, cast

from trivia_manie.match import status
from trivia_manie.storage.database import open_database

Row = dict[str, Any]
EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


class GameCLI:
    """Run each command as a fresh host process, just as a PowerShell operator would."""

    def __init__(self, path: Path) -> None:
        self.path = path
        executable = shutil.which("trivia-manie", path=str(Path(sys.executable).parent))
        assert executable, "Install the project with uv sync --locked before running acceptance"
        self.command = [executable, "--db", str(path)]
        questions = json.loads((EXAMPLES / "quick-match.json").read_text(encoding="utf-8"))
        spare = json.loads((EXAMPLES / "spare.json").read_text(encoding="utf-8"))
        self.answers = {q["prompt"]: q["correct_choice"] for q in [*questions, spare]}

    def run(self, *args: object, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            self.command + [str(arg) for arg in args],
            text=True,
            capture_output=True,
            check=check,
            timeout=30,
        )

    def one(self, *args: object) -> Row:
        return cast(Row, json.loads(self.run(*args).stdout))

    def rows(self, *args: object) -> list[Row]:
        return cast(list[Row], json.loads(self.run(*args).stdout))

    def move(self, view: Row, action: str, *args: object) -> Row:
        return self.one(
            "match",
            view["fixture_id"],
            action,
            *args,
            "--slot",
            view["slot"],
            "--revision",
            view["revision"],
        )

    def answer_correctly(self, view: Row) -> Row:
        return self.move(view, "answer", self.answers[view["prompt"]])


def register(cli: GameCLI, *teams: str) -> int:
    league = int(cli.one("league", "create", "Game night")["id"])
    cli.run("league", "configure", league, "--questions-per-team", 1)
    for team in teams:
        cli.run("team", "add", league, team)
    return league


def fresh_set(directory: Path, label: str) -> Path:
    questions = json.loads((EXAMPLES / "quick-match.json").read_text(encoding="utf-8"))
    for question in questions:
        question["id"] = f"{label}-{question['id']}"
    path = directory / f"{label}.json"
    path.write_text(json.dumps(questions), encoding="utf-8")
    return path


def test_three_team_season_resumes_corrects_and_finishes_from_installed_cli(tmp_path: Path) -> None:
    cli = GameCLI(tmp_path / "season.sqlite3")
    league = register(cli, "A", "B", "C")
    ab, ac, bc = cli.rows("fixtures", league)
    original = EXAMPLES / "quick-match.json"
    spare = EXAMPLES / "spare.json"

    # B–C plays first. Reopen after B's opening deadline and start C's pending steal.
    opening = cli.move(cli.one("start", bc["id"], original), "show")
    with open_database(cli.path) as db:
        status(db, bc["id"], now_ms=opening["deadline_ms"])
    pending = cli.one("match", bc["id"], "status")
    assert pending["phase"] == "steal_ready" and pending["deadline_ms"] is None
    steal = cli.move(pending, "start-steal")
    scored = cli.answer_correctly(steal)
    assert scored["awarded_team_id"] == bc["team_b_id"]
    corrected = cli.move(scored, "replace", spare)
    assert [team["score"] for team in corrected["teams"]] == [0, 0]
    corrected = cli.answer_correctly(cli.move(corrected, "show"))
    final = cli.answer_correctly(cli.move(corrected, "next"))
    assert all(row["played"] == 0 for row in cli.rows("standings", league))
    cli.move(final, "confirm")

    # The voided ID from the previous fixture is still spent. Both remaining
    # starters win 2–0 by answering their opener and stealing the next slot.
    rejected = cli.run("start", ab["id"], original, check=False)
    assert rejected.returncode != 0 and "already been shown" in rejected.stderr
    for fixture, label in ((ab, "ab"), (ac, "ac")):
        ready = cli.one("start", fixture["id"], fresh_set(tmp_path, label))
        opener_wins = cli.answer_correctly(cli.move(ready, "show"))
        passed = cli.move(cli.move(opener_wins, "next"), "pass")
        final = cli.answer_correctly(cli.move(passed, "start-steal"))
        cli.move(final, "confirm")
    assert cli.one("league", "show", league)["status"] == "complete"
    standings = cli.rows("standings", league)
    assert [(r["rank"], r["name"], r["played"], r["league_points"]) for r in standings] == [
        (1, "C", 2, 4),
        (2, "A", 2, 3),
        (3, "B", 2, 1),
    ]


def test_confirmation_and_replacement_use_one_final_review_revision(tmp_path: Path) -> None:
    cli = GameCLI(tmp_path / "race.sqlite3")
    league = register(cli, "A", "B")
    fixture = cli.rows("fixtures", league)[0]
    recorded = cli.one("start", fixture["id"], EXAMPLES / "quick-match.json")
    first = cli.answer_correctly(cli.move(recorded, "show"))
    final = cli.answer_correctly(cli.move(first, "next"))
    barrier = Barrier(2)

    def finish(action: str) -> Row:
        barrier.wait(timeout=10)
        if action == "replace":
            return cli.move(final, action, EXAMPLES / "spare.json")
        return cli.move(final, action)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(finish, ["replace", "confirm"]))
    restored = cli.one("match", fixture["id"], "status")
    assert results == [restored, restored]
    assert restored["revision"] == final["revision"] + 1
    standings = cli.rows("standings", league)
    if restored["phase"] == "confirmed":
        assert [row["league_points"] for row in standings] == [1, 1]
    else:
        assert restored["phase"] == "ready" and restored["slot"] == 2
        assert [team["score"] for team in restored["teams"]] == [1, 0]
        assert all(row["played"] == 0 for row in standings)
