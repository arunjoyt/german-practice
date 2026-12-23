-- The tutor selects the setting of a question and does not write it back (SPEC v1.32 §7.2).
ALTER TABLE turns DROP COLUMN theme;
