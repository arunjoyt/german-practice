-- M4c simpler practice (DESIGN-M4c §2.6, §4).

-- The history reset: delete the turns of all learners once. The learners stay.
-- The ai_calls rows stay for the cost records. Their turn_id becomes null (ON DELETE SET NULL).
DELETE FROM turns;

-- Only gap questions: no question type, level, topic label, starter question, or "why?".
DROP INDEX turns_learner_topic;
ALTER TABLE turns
    DROP COLUMN type,
    DROP COLUMN difficulty,
    DROP COLUMN topic,
    DROP COLUMN starter_id,
    DROP COLUMN why_text,
    DROP COLUMN why_example,
    DROP COLUMN why_at;

-- Each question has its English meaning.
ALTER TABLE turns ALTER COLUMN meaning_en SET NOT NULL;

-- A turn is a new question from the tutor, or a mistake question that comes back.
ALTER TABLE turns DROP CONSTRAINT turns_source_check;
ALTER TABLE turns ADD CONSTRAINT turns_source_check CHECK (source IN ('tutor', 'mistake'));

-- A mistake question refers to the first turn of its question. A tutor question refers to no turn.
ALTER TABLE turns ADD COLUMN origin_turn_id bigint REFERENCES turns (id) ON DELETE CASCADE;
ALTER TABLE turns ADD CONSTRAINT turns_origin_check CHECK ((source = 'mistake') = (origin_turn_id IS NOT NULL));
CREATE INDEX turns_origin ON turns (origin_turn_id) WHERE origin_turn_id IS NOT NULL;

-- No answer is checked by code now.
ALTER TABLE turns DROP CONSTRAINT turns_checked_by_check;
ALTER TABLE turns ADD CONSTRAINT turns_checked_by_check
    CHECK (checked_by IN ('exact', 'exact_spelling', 'tutor', 'none', 'gave_up'));

-- The cap on failed question calls counts the question calls of one learner in a day (DESIGN-M4c §2.5).
CREATE INDEX ai_calls_learner_day ON ai_calls (learner_id, created_at);
