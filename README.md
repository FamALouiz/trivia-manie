# Trivia Manie

Trivia Manie runs a local trivia league on a single host device. Game rules are in [the specification](GAME_SPEC.md) and implementation tasks are in [the backlog](IMPLEMENTATION_PLAN.md).

## Set up on Windows

Install Python 3.12 and uv, then open PowerShell in this directory. The lockfile fixes the development dependencies and uv creates the project environment in `.venv`.

```powershell
uv sync --locked
uv run trivia-manie --help
```

## Play on the shared screen

Start the host from the project directory and open the local address it prints in a browser on the same device.

```powershell
uv run trivia-manie --db game-night.sqlite3 serve
```

In the Studio layout, the two teams share a scoreboard above the question. Use the sound control to mute or enable the final three countdown bells.

For a quick first match, create a league, set **questions per team** to **1**, and add two teams. Select their fixture and choose [the two-question example](examples/quick-match.json) as its question file. **Show question** starts the opening timer. Use [the spare question](examples/spare.json) to try a correction. The league is saved in `game-night.sqlite3`. Run the same command to reopen it on another game night.

## Play a two-team league in the terminal

From the project directory, run the following in PowerShell. The example creates a new league on each run and keeps earlier leagues in the same local database.

```powershell
$gameDb = Join-Path $PWD 'game-night.sqlite3'
function Trivia { uv run --locked trivia-manie --db $gameDb @args }

$league = Trivia league create "Friday quiz" | ConvertFrom-Json
Trivia league configure $league.id --questions-per-team 1 --opening-seconds 30 --steal-seconds 15
Trivia team add $league.id "Lions"
Trivia team add $league.id "Owls"
$fixture = @(Trivia fixtures $league.id | ConvertFrom-Json)[0]
Trivia questions check examples/quick-match.json --per-team 1
Trivia start $fixture.id examples/quick-match.json
Trivia host $fixture.id
```

In the host, type the control printed for the current screen and press Enter. For a match with two correct opening answers, type `0 show`, `1 C`, `2 next`, `3 A`, and `4 confirm`, one line at a time. Both teams finish with one league point. A wrong answer, a pass, or a timeout starts a steal and changes the screen numbers. Follow the controls shown on the host.

To try a correction, enter the current screen number followed by `replace examples/spare.json`. To take a break between questions, leave the review on screen. Type `quit` to close the host and use the same host command to resume. A displayed live attempt keeps its deadline while the host is closed.

```powershell
Trivia host $fixture.id
Trivia standings $league.id | ConvertFrom-Json | Format-Table rank,name,played,wins,draws,losses,league_points
```

For a larger league, register the additional teams before starting the first fixture. List the fixtures, then supply a fresh ordered question file at each kickoff. Each fixture needs twice as many questions as the configured questions per team. The [supplier contract](GAME_SPEC.md#question-supplier-contract) describes the format.

## Development checks

The Python package lives in `trivia_manie/`. League rules, fixtures, and standings live in `league/`. Match play from kickoff through confirmation lives in `match/`. The `cli/` and `web/` folders contain the two hosts. SQLite and its SQL migrations live in `storage/`.

The folders under `tests/` follow the same layout. For example, run `uv run pytest tests/match` to check match play. Playwright tests live in `tests/web/browser/` and run separately.

```powershell
uv run ruff check .
uv run ruff format --check .
uv run mypy trivia_manie tests --exclude tests/web/browser
uv run pytest
```

### Browser acceptance

The browser suite plays a fixture through the real local server. It checks display timing, interruption recovery, duplicate clicks, and confirmation when a standings refresh fails. Install the matching Chromium build once, then run the suite.

```powershell
uv sync --locked --group browser
uv run --locked --group browser playwright install chromium
uv run --locked --group browser pytest -q tests/web/browser
```

To run with an existing Chrome installation, set `$env:TRIVIA_BROWSER_CHANNEL = 'chrome'` in PowerShell and run the pytest command. The browser CI job uses Playwright’s Chromium build.
