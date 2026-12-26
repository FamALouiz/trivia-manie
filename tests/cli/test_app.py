import shutil
import subprocess
from pathlib import Path

import pytest

from trivia_manie.cli import main


def test_installed_command_displays_help() -> None:
    executable = shutil.which("trivia-manie")
    assert executable is not None
    result = subprocess.run([executable, "--help"], capture_output=True, text=True, check=True)
    assert "Trivia Manie" in result.stdout


def test_unavailable_database_exits_with_an_operator_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing_parent = tmp_path / "missing" / "game.db"
    assert main(["--db", str(missing_parent), "league", "list"]) == 1
    assert "Database error" in capsys.readouterr().err
