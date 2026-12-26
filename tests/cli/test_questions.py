import json
from pathlib import Path

import pytest

from tests.question_data import supplied
from trivia_manie.cli import main


def test_preflight_returns_count_without_opening_database(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    database = tmp_path / "unused.sqlite3"
    path = tmp_path / "input.json"
    path.write_text(json.dumps([supplied(str(index)) for index in range(4)]), encoding="utf-8")
    args = ["--db", str(database), "questions", "check", str(path), "--per-team", "2"]
    assert main(args) == 0
    assert capsys.readouterr().out.strip() == "Validated 4 questions."
    assert not database.exists()
    path.write_text('{"secret-answer":', encoding="utf-8")
    assert main(args) != 0
    error = capsys.readouterr().err
    assert "invalid JSON" in error and "secret-answer" not in error
    path.unlink()
    assert main(args) != 0
