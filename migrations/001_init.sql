-- M1 schema (design §5).

CREATE TABLE learners (
    id          uuid PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE turns (
    id                bigserial PRIMARY KEY,
    learner_id        uuid NOT NULL REFERENCES learners (id) ON DELETE CASCADE,
    seq               int NOT NULL,
    source            text NOT NULL CHECK (source IN ('starter', 'tutor', 'safe')),
    starter_id        text,
    type              text NOT NULL CHECK (type IN ('fill_gap', 'translate', 'free_write')),
    difficulty        text NOT NULL CHECK (difficulty IN ('A1', 'A2', 'B1', 'B2')),
    topic             text NOT NULL,
    theme             text NOT NULL,
    prompt            text NOT NULL,
    meaning_en        text,
    accepted_answers  text[] NOT NULL DEFAULT '{}',
    asked_at          timestamptz NOT NULL DEFAULT now(),
    answer            text,
    answered_at       timestamptz,
    result            text CHECK (result IN ('correct', 'wrong')),
    checked_by        text CHECK (checked_by IN ('exact', 'exact_spelling', 'tutor', 'code', 'none', 'gave_up')),
    correct_answer    text,
    reason            text,
    why_text          text,
    why_example       text,
    why_at            timestamptz,
    -- An answered turn always has checked_by; an open turn has neither.
    CHECK ((answered_at IS NULL) = (checked_by IS NULL))
);

CREATE UNIQUE INDEX turns_learner_seq ON turns (learner_id, seq);
CREATE INDEX turns_learner_topic ON turns (learner_id, topic);
CREATE INDEX turns_learner_result ON turns (learner_id, result, answered_at);
CREATE UNIQUE INDEX turns_one_open ON turns (learner_id) WHERE answered_at IS NULL;

CREATE TABLE ai_calls (
    id              bigserial PRIMARY KEY,
    learner_id      uuid REFERENCES learners (id) ON DELETE SET NULL,
    call_id         uuid NOT NULL UNIQUE,
    turn_id         bigint REFERENCES turns (id) ON DELETE SET NULL,
    kind            text NOT NULL CHECK (kind IN ('check', 'question', 'why')),
    model           text NOT NULL,
    prompt_version  text NOT NULL,
    input_tokens    int NOT NULL DEFAULT 0,
    output_tokens   int NOT NULL DEFAULT 0,
    tool_calls      int NOT NULL DEFAULT 0,
    latency_ms      int NOT NULL,
    usage_complete  boolean NOT NULL,
    outcome         text NOT NULL CHECK (outcome IN ('ok', 'invalid_question', 'timeout', 'error')),
    created_at      timestamptz NOT NULL DEFAULT now()
);
