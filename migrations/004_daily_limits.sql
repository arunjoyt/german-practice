-- M4b daily limits (DESIGN-M4b §2.3).

-- The daily cost limit adds up the AI calls of the current day.
CREATE INDEX ai_calls_created_at ON ai_calls (created_at);
-- The "why?" attempts of a turn.
CREATE INDEX ai_calls_turn ON ai_calls (turn_id, kind);
