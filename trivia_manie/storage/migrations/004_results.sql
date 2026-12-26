CREATE TABLE fixture_results (
    fixture_id INTEGER PRIMARY KEY REFERENCES fixtures(id),
    score_a INTEGER NOT NULL CHECK (score_a >= 0),
    score_b INTEGER NOT NULL CHECK (score_b >= 0)
);
