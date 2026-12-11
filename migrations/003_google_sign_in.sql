-- M4 Google sign-in (DESIGN-M4 §4).

-- The Google account ID (the "sub" claim) of the learner. Learners from the CLI and the evals have none.
ALTER TABLE learners ADD COLUMN google_sub text UNIQUE;
