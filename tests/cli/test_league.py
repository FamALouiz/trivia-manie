import json
from pathlib import Path

import pytest

from trivia_manie.cli import main


def test_host_registers_a_team_and_recovers_it_via_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = ["--db", str(tmp_path / "host.sqlite3")]
    assert main([*base, "league", "create", "Friday"]) == 0
    league_id = str(json.loads(capsys.readouterr().out)["id"])
    assert main([*base, "team", "add", league_id, "Foxes"]) == 0
    team = json.loads(capsys.readouterr().out)
    assert main([*base, "league", "show", league_id]) == 0
    assert json.loads(capsys.readouterr().out)["teams"] == [team]
    with pytest.raises(SystemExit) as invalid:
        main([*base, "league", "configure", league_id, "--opening-seconds", "0.5"])
    assert invalid.value.code == 2
