CREATE TABLE matches (
    fixture_id INTEGER PRIMARY KEY REFERENCES fixtures(id),
    slot INTEGER NOT NULL DEFAULT 1 CHECK (slot > 0),
    phase TEXT NOT NULL DEFAULT 'ready'
        CHECK (phase IN ('ready', 'opening_live', 'steal_ready', 'steal_live', 'review', 'confirmed')),
    revision INTEGER NOT NULL DEFAULT 0 CHECK (revision >= 0),
    deadline_ms INTEGER
);

CREATE TABLE match_slots (
    fixture_id INTEGER NOT NULL REFERENCES matches(fixture_id),
    slot INTEGER NOT NULL CHECK (slot > 0),
    question_id TEXT NOT NULL,
    prompt TEXT NOT NULL,
    choices_json TEXT NOT NULL,
    correct_choice TEXT NOT NULL CHECK (correct_choice IN ('A', 'B', 'C', 'D')),
    opening_choice TEXT CHECK (opening_choice IN ('A', 'B', 'C', 'D')),
    awarded_team_id INTEGER REFERENCES teams(id),
    PRIMARY KEY (fixture_id, slot),
    UNIQUE (fixture_id, question_id)
);

CREATE TABLE seen_questions (
    league_id INTEGER NOT NULL REFERENCES leagues(id),
    question_id TEXT NOT NULL,
    PRIMARY KEY (league_id, question_id)
);
