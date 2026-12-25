ALTER TABLE matches ADD COLUMN display_revision INTEGER CHECK (display_revision >= 0);
