CREATE TABLE voided_questions (
    fixture_id INTEGER NOT NULL,
    slot INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    question_id TEXT NOT NULL,
    prompt TEXT NOT NULL,
    choices_json TEXT NOT NULL,
    correct_choice TEXT NOT NULL,
    opening_choice TEXT,
    reversed_award_team_id INTEGER REFERENCES teams(id),
    PRIMARY KEY (fixture_id, revision),
    FOREIGN KEY (fixture_id, slot) REFERENCES match_slots(fixture_id, slot)
);
