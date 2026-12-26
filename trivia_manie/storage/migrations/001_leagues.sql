CREATE TABLE leagues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'setup' CHECK (status IN ('setup', 'active', 'complete')),
    questions_per_team INTEGER NOT NULL CHECK (questions_per_team > 0),
    opening_seconds INTEGER NOT NULL CHECK (opening_seconds > 0),
    steal_seconds INTEGER NOT NULL CHECK (steal_seconds > 0)
);

CREATE TABLE teams (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    league_id INTEGER NOT NULL REFERENCES leagues(id),
    name TEXT NOT NULL,
    name_key TEXT NOT NULL,
    UNIQUE (league_id, name_key)
);
