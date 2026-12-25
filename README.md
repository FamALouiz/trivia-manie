# Trivia Manie

Trivia Manie runs a local trivia league on a single host device. Game rules are in [the specification](GAME_SPEC.md) and implementation tasks are in [the backlog](IMPLEMENTATION_PLAN.md).

## Set up on Windows

Install Python 3.12 and uv, then open PowerShell in this directory. The lockfile fixes the development dependencies and uv creates the project environment in `.venv`.

```powershell
uv sync --locked
uv run trivia-manie --help
```

## Development checks

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest
```
