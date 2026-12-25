import shutil
import subprocess


def test_installed_command_displays_help() -> None:
    executable = shutil.which("trivia-manie")
    assert executable is not None
    result = subprocess.run([executable, "--help"], capture_output=True, text=True, check=True)
    assert "Trivia Manie" in result.stdout
