-- M2a eval harness (DESIGN-M2a §12).

ALTER TABLE ai_calls DROP CONSTRAINT ai_calls_outcome_check;
ALTER TABLE ai_calls ADD CONSTRAINT ai_calls_outcome_check
    CHECK (outcome IN ('ok', 'ok_repeated_topic', 'invalid_question', 'timeout', 'error'));

-- One {"name": ..., "args": {...}} item for each tool call that the model asked for.
-- No tool results: a result contains learner answers.
ALTER TABLE ai_calls ADD COLUMN tools jsonb NOT NULL DEFAULT '[]';

-- The model ID from the provider response, or empty. `model` keeps the configured string.
ALTER TABLE ai_calls ADD COLUMN provider_model text NOT NULL DEFAULT '';
