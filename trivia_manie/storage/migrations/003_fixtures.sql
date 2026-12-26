CREATE UNIQUE INDEX team_in_league ON teams (league_id, id);

CREATE TABLE fixtures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    league_id INTEGER NOT NULL REFERENCES leagues(id),
    team_a_id INTEGER NOT NULL,
    team_b_id INTEGER NOT NULL,
    starter_id INTEGER NOT NULL CHECK (starter_id IN (team_a_id, team_b_id)),
    status TEXT NOT NULL DEFAULT 'unplayed' CHECK (status IN ('unplayed', 'active', 'confirmed')),
    CHECK (team_a_id < team_b_id),
    UNIQUE (league_id, team_a_id, team_b_id),
    FOREIGN KEY (league_id, team_a_id) REFERENCES teams(league_id, id) ON DELETE CASCADE,
    FOREIGN KEY (league_id, team_b_id) REFERENCES teams(league_id, id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX active_fixture_per_league ON fixtures (league_id) WHERE status = 'active';
