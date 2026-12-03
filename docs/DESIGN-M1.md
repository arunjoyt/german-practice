# German Practice: M1 Technical Design (Tutor prototype)

Status: Implemented v0.19 (2026-12-02). M1 is merged and tagged `m1`. This document does not change. `ARCHITECTURE.md` describes the system as it is now.

This document describes how M1 works. `SPEC.md` (v1.18) describes what the product does. If the two documents do not agree, `SPEC.md` is correct. The ADRs in `adr/` record the reasons for the main decisions.

## 1. Scope

M1 is the tutor, the turn log, and the starter questions, with no UI (SPEC §13).

In scope:

- The tutor module: answer check, next question, and "why?".
- The turn log in Postgres.
- The starter questions as a data file.
- Exact match, mistake topics, question checks, and safe questions, in code.
- A command line tool that plays turns, so that a person can practice and see the speed of each AI call.
- A configuration that changes the model provider with no code change.

Out of scope: the chat page, the chat history, milestones, the preview, sign-in, settings, account deletion, usage limits, the daily cost limit, live quality checks, the LangSmith prompt hub, the repeated topic check, and tests with a second provider. M1 has learners with an ID only. The CLI has one user, so M1 does not handle two requests at the same time. Section 18 lists the work that later milestones add to this design.

## 2. Stack

| Part | Choice |
|---|---|
| Language | Python 3.12 (LangChain 1.5 needs 3.11 or later) |
| AI framework | `langchain` 1.5 and `langchain-core` 1.x, with a small set of features only (section 3) |
| Provider packages | `langchain-anthropic`, `langchain-openai`, `langchain-google-genai`, as optional extras |
| Data validation | Pydantic 2 |
| Database | Postgres 16, with `psycopg` 3 and plain SQL |
| Migrations | Plain SQL files in `migrations/`, applied in order. A `schema_migrations` table records the files that are applied. |
| Packaging | `uv` and `pyproject.toml` |
| Tests | `pytest` |
| Tracing | LangSmith, turned on with environment variables, in development and production. It is useful for the M2 evaluations. Each AI call sends trace metadata, so LangSmith groups the calls of one learner into a thread (section 3.3). |

`create_agent` runs on LangGraph, so LangGraph is a dependency. M1 does not build its own graphs and does not use a checkpointer. The turn log is the only record of the learner (SPEC §7.1). Each AI call gets its context from the turn log, so no call keeps state between turns. A checkpointer would also store a second copy of the learner's data, and the account deletion (SPEC §9) would have to delete it too (ADR 0002). The database uses plain SQL with no ORM (ADR 0003).

## 3. Use of LangChain

The app uses LangChain to change the model provider and to run the tool loop. It uses these features:

| Feature | Use |
|---|---|
| `init_chat_model` | Make a chat model from a `provider:model` string |
| `model.with_structured_output(Schema)` | Calls with no tools: check and why |
| `create_agent` | The call with tools: question (section 3.2) |
| `ToolStrategy` | The structured output of the agents |
| `ToolCallLimitMiddleware`, `ModelCallLimitMiddleware` | Limits per run |
| `@tool` and `ToolRuntime` | The tools, and the learner ID in the tools (section 6) |
| `BaseCallbackHandler` | The usage recorder in `usage.py`: token counts of each model call, also when a call fails (section 3.4) |
| Fake chat models from `langchain_core` | Tests with no AI calls |

The app does not use a checkpointer, a store, or other middleware.

All LangChain code is in `llm.py`. The other modules call only the functions of `llm.py` and get our own Pydantic schemas back. If we remove LangChain later, only `llm.py` changes (ADR 0001).

### 3.1 Model provider switch

Each AI call reads its model from configuration. `llm.py` calls `init_chat_model` with a `provider:model` string, so a new provider needs only a new string and its package.

```
CHECK_MODEL=anthropic:claude-haiku-5-5
QUESTION_MODEL=anthropic:claude-haiku-5-5
WHY_MODEL=anthropic:claude-haiku-5-5
```

Rules that keep the code independent of the provider:

1. Use only the features in the table in section 3.
2. Put provider settings (reasoning effort, timeout, retries) in `config/models.toml`, not in code. Do not set `temperature`: Claude Haiku 5.5 rejects it with a 400 error.
3. Record the model string and the prompt version for each AI call (section 5.3), so that M2 can compare providers.
4. Set the structured output method explicitly on each call. The check and why calls use `with_structured_output(Schema, method="function_calling", include_raw=True)`. The default method is different for each provider, so the calls do not behave the same way without it (section 3.2, rule 6).
5. Use `include_raw=True` on the check and why calls. The call then returns a dict with `raw`, `parsed`, and `parsing_error`. Output that does not match the schema does not raise an error. If `parsing_error` is set, `llm.py` raises an error, so that the check call fails as in section 4.4. The error keeps the `raw` output, so that M2 can see the output that failed. The token counts come from the usage recorder (section 3.4), not from `raw`.
6. Set `max_retries = 0`. Each provider timeout is longer than the time limit of its call (section 4.4), so the time limit of the app stops the call first.
7. `llm.py` logs a warning with the cause of each failed AI call. The CLI shows this warning. `ai_calls` keeps only the outcome.

Start with a fast model on all three calls, so that the turns meet the speed targets (SPEC §11). Change the model of one call only if an M2 evaluation needs it. The answer check is the most likely call to need a larger model (evaluation 1).

### 3.2 Agents

The question call uses an agent from `create_agent`. The agent runs the tool loop: the model asks for a tool, the agent runs it, sends the result back to the model, and calls the model again. This continues until the model returns the structured output.

`llm.py` makes each agent one time, at start:

```python
question_agent = create_agent(
    model=init_chat_model(settings.question_model, **settings.question_params),
    tools=[search_turn_log, list_topics],
    system_prompt=load_prompt("question"),
    context_schema=TutorContext,
    response_format=ToolStrategy(Question, handle_errors=False),
    middleware=[
        ToolCallLimitMiddleware(run_limit=1),
        ModelCallLimitMiddleware(run_limit=3, exit_behavior="error"),
    ],
)
```

Each call starts a new run with new messages and no LangGraph thread ID. The `config` holds only the trace metadata (section 3.3):

```python
result = await asyncio.wait_for(
    question_agent.ainvoke(
        {"messages": messages}, context=TutorContext(learner_id, db), config=config,
    ),
    timeout=10,
)
question = result["structured_response"]
```

Rules:

1. **Tool limit:** `ToolCallLimitMiddleware` with `run_limit` only. `run_limit` needs no checkpointer. The limit is 1. When the model asks for more tools, the middleware blocks the call and tells the model. The model then returns its output (`exit_behavior="continue"`, the default). `ToolStrategy` returns the output as a tool call too. The middleware does not count this output call, so `run_limit=1` is correct. `tests/test_llm.py` tests this.
2. **Model call limit:** `ModelCallLimitMiddleware` stops a run that does not end. The limit is 3. At the limit, the agent raises an error.
3. **Parallel tool calls:** the agent can run more than one tool from one reply. The tool limit counts each call.
4. **Output that does not match the schema:** `handle_errors=False` raises an error and does not ask the model again, because a second try adds time. The question call then uses a safe question (section 9).
5. **Time limit:** 10 seconds for the question call. At the limit, the question call uses a safe question.
6. **Strategy:** use `ToolStrategy` explicitly. If the schema type is given alone, LangChain selects the provider-native method when the provider supports it, and then the providers do not behave the same way. M2 compares the two methods (section 17, ADR 0004).
7. **Records:** `llm.py` writes one `ai_calls` row with the counts of the usage recorder (section 3.4). It writes the row also when the run fails or reaches the time limit.

### 3.3 Trace metadata

Each AI call passes metadata in its run config. All three calls do this, with and without tools:

```python
config = {
    "run_name": kind,                # check, question, why
    "metadata": {
        "thread_id": str(learner_id),
        "call_id": str(call_id),     # new UUID for each AI call
        "kind": kind,                # check, question, why
        "turn_id": turn_id,          # None for the question call
        "prompt_version": prompt_version,
    },
}
```

Rules:

1. `thread_id` is in `metadata`, not in `configurable`. LangSmith uses it to group the traces of one learner into a thread. LangGraph does not see it, so the run still has no checkpointer and keeps no state (section 2).
2. The `ai_calls` row of the call has the same `call_id` (section 5.3). Match a trace and its row by `call_id`.
3. `run_name` is the call kind (`check`, `question`, or `why`). LangSmith shows it as the trace name.
4. The question call has `turn_id` null in the metadata, because its turn does not exist yet. The code sets `turn_id` in the `ai_calls` row later (section 4.5).
5. When tracing is off, the metadata does nothing.
6. The traces contain the learner's answers, so they are a copy of learner data outside the database. M1 has no real learners. Trace deletion on account deletion and the trace retention are later work (section 18). `thread_id` in the metadata makes the deletion possible.

### 3.4 Token counts

A call that fails or reaches the time limit returns no result. If `llm.py` reads the token counts from the result, the tokens of these calls are lost, and the daily cost limit (M6) counts too little. Thus each AI call passes a usage recorder in `config["callbacks"]`, next to the trace metadata (section 3.3).

The usage recorder is a small `BaseCallbackHandler` in `usage.py`. LangChain calls it for each model call in the run, also for the model calls inside the agent.

1. In `on_chat_model_start`, the recorder counts the model calls that start.
2. In `on_llm_end`, the recorder adds the `usage_metadata` token counts of the AI message and the number of its tool calls.
3. After the AI call, `llm.py` writes one `ai_calls` row from the recorder. It does this when the call succeeds, when it fails, and when it reaches the time limit.
4. If a model call started and returned no token counts, `llm.py` sets `usage_complete` to false in the row. This happens when the time limit stops a model call. The provider can still charge for that model call.

The counts in a row with `usage_complete` false are too low. M6 adds an estimate for these rows (section 18.4).

## 4. The three AI calls

SPEC calls all AI work "the tutor". M1 divides it into three calls, because each call has a different input, speed target, and evaluation.

| Call | When | Tools | Output | Evaluation |
|---|---|---|---|---|
| Check | The answer does not match an accepted answer, or the question is free write | None | `CheckResult` | 1, 4 |
| Question | After each answer, and when there is no open card | `search_turn_log`, `list_topics`. Maximum 1 call. | `Question` | 3, 5, 6, 7, 8, 9, 10 |
| Why | The learner taps "why?" | None | `WhyResult` | 2 |

Reasons for a separate check call:

- The feedback shows before the next question (SPEC §6.2). The check is a small call with no tools, so it is fast. The UI does not need to read partial JSON from a stream.
- Evaluation 1 tests the check alone, with the teacher's labeled answers.
- On an exact match, the app does not call the check. Only the question call runs.

### 4.1 Turn flow

When the learner sends an answer (`submit_answer`):

1. If the turn is not open, return its saved feedback. This makes a repeated send safe.
2. Apply NFC normalization to the answer. If the answer is empty or too long, reject it with no AI call. The maximum is 300 characters, and 1000 characters for free write.
3. Compare the answer with the accepted answers (exact match, section 7).
4. If it matches, the result is `correct` and `checked_by` is `exact` or `exact_spelling`.
5. If it does not match, run the check call (section 4.4). If the check call says the answer is correct, compare the answer with the `correct_answer` of the check call, with the match function (section 7). If the result is `exact_spelling`, the feedback shows the spelling, as for an exact match. Otherwise the feedback shows only "correct". `checked_by` is `tutor` in both cases (section 4.1.1).
6. Save the answer, the result, the correct answer, and the reason in one statement.
7. Return the feedback.

#### 4.1.1 Feedback after a correct answer from the tutor

When the tutor says that an answer is correct, the feedback does not show a different correct answer. A different sentence after a correct answer looks like the learner was wrong. The feedback shows a spelling only when the learner wrote "ae", "oe", "ue", or "ss" in place of "ä", "ö", "ü", or "ß" (SPEC §6.4).

The code decides this, not the tutor. The check call returns the learner's text with spelling fixes only, in `correct_answer`. The code compares it with the answer, with the same match function as an exact match. Thus the same code that `match.py` tests decides all spelling notes.

The turn saves `correct_answer` in all cases, for the M2 evaluations. `Feedback.correct_answer` contains it only when the feedback shows the spelling (section 13).

When the learner taps "I don't know" (`give_up`):

1. If the turn is not open, return its saved feedback.
2. Set `answer` null, `result=wrong`, and `checked_by=gave_up`. Set `answered_at`. For `fill_gap` and `translate`, set `correct_answer` to the first accepted answer. For `free_write`, leave `correct_answer` null. Leave `reason` empty. This needs no AI call. Save in one statement, as in step 6 of `submit_answer`.
3. Return the feedback.

The code saves the answer and the result together, after the check call. Thus a failed check never leaves a turn with an answer and no result.

When the app needs the next question (`next_question`):

1. If an open turn exists, return it. This needs no AI call.
2. If the learner has no turns, use a random starter question with `preview: false` (section 12). This needs no AI call (SPEC §6.1). Go to step 5.
3. Run the question call. Check the question (section 8).
4. If the question is valid, use it. If it is not valid, use a safe question (section 9).
5. Save the question as a new open turn (section 4.5).
6. Return the new question.

`submit_answer` and `next_question` are two functions, so that M3 can send the feedback first and the next card after it.

When the learner opens the app (`open_app`), the code does the same steps as `next_question`.

When the learner taps "why?" (`ask_why`):

1. If the result of the turn is not `wrong`, reject the request. SPEC §6.3 shows "why?" only after a wrong answer. This also rejects unchecked turns (`checked_by` is `none` or `code`), because their result is null.
2. If `checked_by` is `gave_up` and the type is `free_write`, reject the request. The turn has no correct answer.
3. If `why_text` exists in the turn, return `why_text` and `why_example` as a `WhyResult`.
4. Run the why call (section 4.4).
5. Save `reason` in `why_text` and `example` in `why_example`, in one statement. Set `why_at`.
6. Return the `WhyResult`.

### 4.2 Context for the question call

The question call gets this input:

- The last 10 answered turns, oldest first, in a compact format (section 6.3).
- The result of the turn that the learner just answered.
- The number of answered turns of the learner. The tutor uses it to follow the A1 rule (SPEC §7.2). The code checks the rule separately (section 8, rule 7).
- The mistake topics (section 4.3).
- The topic labels of the learner (section 4.2.1).

The prompt does not include the full turn log. The tutor uses the tools to get more history.

#### 4.2.1 Topic labels in the input

SPEC §7.3 rule 7 tells the tutor to check the topic list before it writes a new topic. If the list is only in the `list_topics` tool, the tutor must use its one tool call on most turns, and evaluation 8 expects few tool calls. Thus the question call gets the topic labels in its input, with no tool call.

1. The code reads the distinct topic labels of the learner from the turn log, with no AI call.
2. It sends the labels only, with no counts or results. The labels are short, so the input stays small.
3. It sends a maximum of 100 labels, the most recently practiced first.
4. The code does not store the list. It reads it from the turn log before each question call, like the mistake topics (section 4.3).

The tutor uses `list_topics` only when it needs the counts, the last results, or the dates of the topics.

### 4.3 Mistake topics

Before each question call, the code finds a maximum of 5 topics with old mistakes. It uses the query of `list_topics` (section 6.2). This needs no AI call.

1. Keep the topics whose last result is `wrong`. The last result is the result of the newest turn on the topic with a result that is not null. A turn with `checked_by` equal to `none` or `code` has `result` null, so it does not open or close a mistake topic.
2. Remove the topics of the last 10 answered turns. The question call already gets these turns.
3. Sort the topics by the date of the last practice, oldest first.
4. Keep the first 5 topics.

A topic stops being a mistake topic when the learner answers a question on it correctly. A topic that was wrong in the past and is correct now is not a mistake topic. The tutor can find it with `list_topics`.

The question call gets the topics in this order. The tutor decides if and when it asks about them (SPEC §7.1). The code does not store the list. The list is always current, and the app stores no scores or review dates.

### 4.4 Check and why calls

The check call gets one turn in the format of section 6.3, with these fields: `type`, `difficulty`, `prompt`, `meaning_en`, `accepted_answers`, and `learner_answer`. It gets no history.

The why call gets one turn in the same format, with these fields: `type`, `difficulty`, `prompt`, `learner_answer`, `correct_answer`, and `reason`. It gets no history.

Time limits:

| Call | Time limit |
|---|---|
| Check | 6 seconds |
| Question | 10 seconds (section 3.2) |
| Why | 10 seconds |

If the check call fails (time limit, error, or output that does not match the schema):

1. Record `outcome=timeout` or `outcome=error` in `ai_calls`.
2. Set `checked_by=none` and leave `result` null. Leave `reason` empty.
3. For a `fill_gap` or `translate` question, set `correct_answer` to the first accepted answer.
4. The feedback tells the learner that the tutor could not check the answer. For a `fill_gap` or `translate` question, it also shows the correct answer.

A failed check never records a wrong answer. Thus a failure does not add a false mistake to the turn log, the mistake topics, or the safe questions.

If the why call fails, record the outcome in `ai_calls` and save nothing in the turn. The learner can tap "why?" again.

### 4.5 New turns

The code saves a new open turn in one transaction:

1. Set `seq` to the highest `seq` of the learner plus 1.
2. Insert the turn.
3. If question calls ran, set `turn_id` of their `ai_calls` rows to the new turn. Find the rows by `call_id`. There are two rows when the code asked again after a question that was not valid (section 8.2). Do this also when the new turn is a safe question.

The unique indexes (section 5.2) stop a second open turn or a repeated `seq` with an error. M3 adds a lock so that requests at the same time do not cause this error (section 18.2).

## 5. Data model

The turn log is the source of all learner data. The topic list is a query on the turn log. There is no topic table and no score table.

### 5.1 `learners`

| Column | Type | Note |
|---|---|---|
| `id` | `uuid` primary key | |
| `created_at` | `timestamptz` | |

M4 and M5 add the account columns in new migrations (section 18).

### 5.2 `turns`

One row is one turn: the question, the answer, and the response.

| Column | Type | Note |
|---|---|---|
| `id` | `bigserial` primary key | |
| `learner_id` | `uuid` | Foreign key to `learners`, `on delete cascade` |
| `seq` | `int` | 1, 2, 3, … per learner. Unique with `learner_id`. |
| `source` | `text` | `starter`, `tutor`, or `safe` |
| `starter_id` | `text` null | Set when the question is a starter question |
| `type` | `text` | `fill_gap`, `translate`, or `free_write` |
| `difficulty` | `text` | `A1`, `A2`, `B1`, or `B2` |
| `topic` | `text` | Short label, normalized (section 8.1) |
| `theme` | `text` | For example `work` |
| `prompt` | `text` | The question text |
| `meaning_en` | `text` null | The English meaning, for A1 and A2 |
| `accepted_answers` | `text[]` | Empty for free write |
| `asked_at` | `timestamptz` | |
| `answer` | `text` null | Null while the turn is open, and when the learner tapped "I don't know" |
| `answered_at` | `timestamptz` null | Null while the turn is open. A turn is open when `answered_at` is null. |
| `result` | `text` null | `correct` or `wrong`. Null while the turn is open, and when nobody checked the answer (`checked_by` is `code` or `none`, section 5.2.1). |
| `checked_by` | `text` null | `exact`, `exact_spelling`, `tutor`, `code`, `none`, or `gave_up` (section 5.2.1). Null while the turn is open. |
| `correct_answer` | `text` null | After an exact match, the matched accepted answer. `Feedback` shows it only as section 13 says. |
| `reason` | `text` null | One or two sentences |
| `why_text` | `text` null | The reason of the why call. Set when the learner taps "why?". |
| `why_example` | `text` null | The German example of the why call. Set with `why_text`. |
| `why_at` | `timestamptz` null | |

Indexes:

- `(learner_id, seq)` unique.
- `(learner_id, topic)`.
- `(learner_id, result, answered_at)`.
- A partial unique index on `(learner_id)` where `answered_at is null`. Each learner has a maximum of one open turn.

Constraints:

- `checked_by` is set when, and only when, `answered_at` is set.

#### 5.2.1 Values of `checked_by`

| Value | Who checked the answer | `result` |
|---|---|---|
| `exact` | The code. The answer matches an accepted answer (section 7). | `correct` |
| `exact_spelling` | The code. The answer matches only after the umlaut step (section 7). | `correct` |
| `tutor` | The check call | `correct` or `wrong` |
| `code` | Nobody. The daily cost limit stopped the check call. The answer does not match, or the question is free write (SPEC §9). | null |
| `none` | Nobody. The check call failed (section 4.4). | null |
| `gave_up` | The learner tapped "I don't know" (section 4.1). | `wrong` |

The app uses `code` only for answers under the daily cost limit (M6). Preview answers stay in the browser and never become turns (SPEC §8.1). M1 does not make `code` turns. `code` and `none` both have `result` null. They differ only in the cause.

A wrong answer comes from one of two sources only: the check call (`tutor`), or the learner's choice (`gave_up`). A strict accepted answers list can miss a correct answer, so the code never records a wrong answer from a comparison. A comparison can only record a correct answer (`exact`, `exact_spelling`).

### 5.3 `ai_calls`

One row per AI call. M1 uses it to measure speed. M6 uses it for the cost per learner (SPEC §9).

| Column | Type |
|---|---|
| `id` | `bigserial` primary key |
| `learner_id` | `uuid` null, foreign key to `learners`, `on delete set null` |
| `call_id` | `uuid` unique. The same value as `call_id` in the trace metadata (section 3.3). |
| `turn_id` | `bigint` null, foreign key to `turns`, `on delete set null`. For a question call, the turn that the call made (section 4.5). |
| `kind` | `text` (`check`, `question`, `why`) |
| `model` | `text` |
| `prompt_version` | `text` |
| `input_tokens`, `output_tokens` | `int` |
| `tool_calls` | `int`. The calls to `search_turn_log` and `list_topics` that the model asked for, also the calls that the tool limit blocked. The `ToolStrategy` output call does not count. |
| `latency_ms` | `int` |
| `usage_complete` | `boolean`. False when a model call started and returned no token counts (section 3.4). |
| `outcome` | `text` (`ok`, `invalid_question`, `timeout`, `error`) |
| `created_at` | `timestamptz` |

When a learner deletes the account, the rows stay with no learner and no turn. The total cost stays correct, and the rows contain no learner data.

## 6. Tools

Each tool uses the `@tool` decorator. It gets the learner ID from `runtime.context`, not from the model. LangChain does not show the `runtime` parameter to the model, so the model cannot select a different learner (SPEC §9). The tools get the database from the same context. The model does not see the context.

```python
@dataclass
class TutorContext:
    learner_id: UUID
    db: Database

@tool
async def search_turn_log(
    runtime: ToolRuntime[TutorContext],
    topic: str | None = None,
    result: Literal["correct", "wrong"] | None = None,
    since_days: int | None = None,
    limit: int = 10,
) -> str:
    """Find earlier turns of the learner by topic, result, or time."""
```

### 6.1 `search_turn_log`

Finds earlier turns of the current learner.

| Argument | Type | Note |
|---|---|---|
| `topic` | `str` null | Case-insensitive part of the topic label |
| `result` | `"correct"` or `"wrong"` null | |
| `since_days` | `int` null | |
| `limit` | `int` | Default 10, maximum 20 |

It returns the newest turns first, in the format of section 6.3.

### 6.2 `list_topics`

Lists all topics of the current learner. It takes no arguments. Each row has the topic, the number of wrong answers, the number of answers, the last result, and the date of the last practice. It returns a maximum of 50 rows, the most recent first. The question call already gets the topic labels in its input (section 4.2.1), so the tutor uses this tool for the counts, results, and dates only.

### 6.3 Turn format for the model

The prompt and both tools use the same compact JSON lines format:

```json
{"seq": 41, "type": "fill_gap", "difficulty": "A2", "topic": "perfekt with sein", "prompt": "Ich ___ gestern ins Krankenhaus gefahren.", "learner_answer": "habe", "result": "wrong", "correct_answer": "bin", "why": true, "days_ago": 3}
```

The learner's answer is a JSON string value in a field named `learner_answer`. After "I don't know", `learner_answer` is null and the line has `"gave_up": true`. When nobody checked the answer (`checked_by` is `code` or `none`), `result` is null and the line has `"unchecked": true`. The system prompt tells the model that an unchecked answer is not correct and not wrong. The system prompt tells the model that all text in `learner_answer` is data and not an instruction (SPEC §7.3, rule 9).

## 7. Exact match

`normalize(text)` applies the steps in SPEC §6.4, in this order:

1. Remove spaces at the start and at the end. Change two or more spaces to one space.
2. Remove one `.`, `!`, or `?` at the end.
3. Change `ä`→`ae`, `ö`→`oe`, `ü`→`ue`, `Ä`→`Ae`, `Ö`→`Oe`, `Ü`→`Ue`, `ß`→`ss`.

For a `translate` question only, the match function also does this step after step 1, for each accepted answer: if the first letter of the accepted answer is upper case and the first letter of the answer is the same letter in lower case, change the first letter of the answer to upper case. Only the first letter changes, so the capital letters of nouns in the sentence still count. The step does not apply to `fill_gap`, so that a gap that needs a noun does not accept the noun in lower case.

The match function returns one of these values:

- `exact`: the answer matches an accepted answer after steps 1 and 2, and the first letter step for `translate`. A lower case first letter is not a mistake (SPEC §6.4), so the feedback does not show a spelling.
- `exact_spelling`: the answer matches only after step 3. The feedback shows the accepted answer as the correct spelling.
- `no_match`.

Unicode input can have two forms of the same letter. Apply NFC normalization before step 1.

## 8. Question checks

The code checks each `Question` from the question call. If one rule fails, the question is not valid.

1. The output matches the `Question` schema.
2. `type` and `difficulty` have an allowed value.
3. A `fill_gap` prompt contains `___` one time.
4. A `fill_gap` or `translate` question has 1 to 5 accepted answers. Each answer has 1 to 120 characters.
5. A `free_write` question has no accepted answers.
6. A `fill_gap` prompt does not contain an accepted answer as whole words, after normalization and without case. Thus "Bin" at the start of a prompt shows the answer "bin". The question must not show the answer (SPEC §9). Compare whole words only, so that a short answer such as "in" does not match a part of a different word. The rule also checks the hint in parentheses. Thus the question prompt tells the model not to write a hint that is the same as an accepted answer, for example the infinitive `müssen` when the answer is the `wir` form.
7. If the learner has fewer than 3 answered turns, `difficulty` is `A1` (SPEC §7.2).
8. The prompt has a maximum of 200 characters. The topic has a maximum of 40 characters.
9. The question is not the same as the question of one of the last 20 turns of the learner, open or answered. Two questions are the same when they have the same `type` and the same `prompt` after `normalize` (section 7), as in section 9. The question call gets only the last 10 turns (section 4.2), so the model cannot see an older question and can ask it again. The code reads the last 20 turns for this rule only. It does not add them to the input of the question call.

If the question is not valid, the code records `outcome=invalid_question` in `ai_calls` and asks the model one more time (section 8.2). If the second question is also not valid, the code uses a safe question. M2 measures the number of questions that are not valid.

Rules 1 to 8 protect correctness. Rule 9 stops a question that the learner saw a short time ago. M2 adds a style check for repeated topics (section 18.1).

### 8.1 Topic labels

The code normalizes each topic label before it saves it and before it compares it:

1. Change all letters to lower case.
2. Remove spaces at the start and at the end. Change two or more spaces to one space.

Thus "Dativ" and "dativ " are the same topic in `list_topics` and in the mistake topics. The normalization does not find topics that mean the same thing with different words. Evaluation 9 measures those.

### 8.2 One more try after a question that is not valid

In the play tests with question prompt v1 to v3, the checks rejected 20% to 40% of the questions. The model then often wrote the same question again in the next turn, because each question call has no record of the rejected question. A second call takes about 1.4 seconds, so one more try is in the SPEC §11 time target of 6 seconds.

1. Only an `invalid_question` outcome gets one more try. A time limit, a provider error, or output that does not match the schema does not (section 3.2, item 4).
2. The second call gets the same input as the first call, and two more parts at the end: `rejected_question`, the rejected question as JSON, and `rejected_because`, the failed rules from section 8. The question prompt tells the model to write a different question that passes the rules. For rule 9, `rejected_because` says that the learner saw the same question a short time ago.
3. The second call is a new AI call with its own `call_id`, `ai_calls` row, and time limit. Thus the `ai_calls` table has a row for each try, and M2 can count the questions that fail one time and two times.
4. There is a maximum of one more try. If the second question is not valid, the code uses a safe question.
5. Both rows get the `turn_id` of the new turn (section 4.5).

## 9. Safe questions

The code selects a safe question in tiers. It uses the first tier that has a question. Free write turns are never used. A question that is in the last 20 turns is never used, as in section 8 rule 9.

Tiers 1 and 2 copy old questions into new turns, so the same question can be in many turns with different IDs. Thus the code compares questions by their text, not by turn ID. Two turns have the same question when they have the same `type` and the same `prompt` after `normalize` (section 7). The code removes each candidate turn whose question is the same as the question of one of the last 20 turns. If two or more candidates have the same question, the code keeps only the newest one, so that a question with many copies is not more likely to be selected.

1. **Mistake topics:** the newest wrong turn of each mistake topic (section 4.3). Select one at random.
2. **Old questions:** turns with `result=wrong`, or with `checked_by` equal to `exact` or `exact_spelling`. Select one at random.
3. **Starter questions:** a random starter question that is not in the last 20 turns. If all starter questions are in the last 20 turns, select the starter question that the learner got the longest time ago.

For tiers 1 and 2, the code copies the question into a new turn with `source=safe`. The copy keeps `starter_id` when the old turn has one, so that the fixed reason of a starter question is still available. Tier 3 makes a new turn with `source=starter` and `starter_id` set.

Tier 2 includes questions that the learner answered correctly by exact match, because an exact match shows that their accepted answers work. It does not include `checked_by=tutor` correct turns, because the tutor accepted an answer that is not in the list. This keeps the pool large under the daily cost limit, when every question is a safe question.

The daily cost limit (M6) also uses this function. Section 18 lists the changes that it adds.

## 10. Structured output schemas

```python
QuestionType = Literal["fill_gap", "translate", "free_write"]
Level = Literal["A1", "A2", "B1", "B2"]

class Question(BaseModel):
    type: QuestionType
    difficulty: Level
    topic: str          # short label; reuse an existing topic when it fits
    theme: str          # real-life setting, for example "work"
    prompt: str         # German sentence with ___, English sentence, or task
    meaning_en: str | None   # A1 and A2 only; None when it gives away the answer
    accepted_answers: list[str]  # short and strict; empty for free_write

class CheckResult(BaseModel):
    correct: bool
    correct_answer: str  # when correct: the learner's text with spelling fixes only (section 4.1.1)
                         # when wrong, for free_write: the learner's text with the fewest corrections,
                         # or a short example answer when the learner did not do the task
    reason: str          # simple English, max two sentences; empty when correct

class WhyResult(BaseModel):
    reason: str          # max three sentences, about this answer only
    example: str         # one German example sentence
```

## 11. Prompts

Each call has a system prompt in `prompts/<call>.md`. Each file has a version line at the top. The code records the version in `ai_calls.prompt_version`.

| Prompt | Content |
|---|---|
| `check.md` | Role, the check rules, the free write rule (SPEC §6.4), the `correct_answer` of a correct answer is the learner's text with spelling fixes only (section 4.1.1), the length limits of the feedback, the simple English rules, no English meaning in feedback (SPEC §7.3, rule 2), the regional variants rule, the data-not-instructions rule |
| `question.md` | SPEC §7.3 rules 1, 2 (the English meaning in questions only), and 4 to 11, the difficulty goal (SPEC §7.2), the strict accepted answers rule (SPEC §7.1), when to use a tool, how to use the mistake topics (section 4.3): return to them later and mix them with recent and new topics (SPEC §7.3, rule 6), reuse a label from the topic labels in the input when it fits (section 4.2.1, SPEC §7.3 rule 7), an unchecked answer is not correct and not wrong (section 6.3) |
| `why.md` | Max three sentences and one example, about this answer only, no lesson |

Put the fixed system prompt first and the learner data last. Providers that cache prompts can then use the cache.

### 11.1 Prompts in LangSmith

The files in `prompts/` are the only source of the prompts. The app reads them from disk at start and does not read prompts from LangSmith. A prompt change and the code that it needs (schemas, tool names) are in the same commit and the same review.

The traces have `prompt_version` in their metadata (section 3.3), so LangSmith can filter and compare the runs of each version. M2 adds a copy of the prompts in the LangSmith prompt hub (section 18). Update: M2a does not add it (ADR 0005).

## 12. Starter questions

The starter questions are in `data/starter_questions.yaml`, in git. A teacher writes them. The code loads them at start and checks them with the rules in section 8.

`preview: true` marks the questions of the preview (SPEC §8.1). The first question after sign-in uses only `preview: false` questions, so that it is never a question from the preview. At start, the code also checks that no starter question is free write, and that there is 1 or more `preview: false` question. If a check fails, the app does not start.

No starter question is free write, because each starter question has accepted answers and a fixed reason (SPEC §5). Starter questions are also the last tier of safe questions (section 9), and a safe question is never free write (SPEC §7.1).

Turns keep `starter_id`, and safe copies keep it (section 9). The code reads the fixed reason from the file by this ID, for example under the daily cost limit (section 18.4). Thus an ID must always mean the same question:

1. Never change or reuse an `id`.
2. Do not delete a starter question. To remove it, set `retired: true`. `retired` is optional, and the default is false.
3. The code never selects a retired question: not for the first question, the preview, or safe question tier 3. It still finds the fixed reason of a retired question by its ID.
4. To change `type`, `prompt`, or `accepted_answers`, retire the question and add a new question with a new `id`. A change to `reason`, `topic`, `theme`, or `meaning_en` keeps the ID.
5. At start, the code checks that each `id` is unique. The start checks in this section and in section 18.3 count only questions that are not retired.
6. If a turn has a `starter_id` that is not in the file, the code uses no fixed reason.

```yaml
- id: s01
  type: fill_gap
  difficulty: A1
  topic: sein present
  theme: daily life
  prompt: "Ich ___ müde."
  meaning_en: "I am tired."
  accepted_answers: ["bin"]
  reason: "With 'ich', the verb 'sein' is 'bin'."
  preview: true
- id: s02
  type: translate
  difficulty: A1
  topic: present tense
  theme: work
  prompt: "I work in a hospital."
  meaning_en: null
  accepted_answers: ["Ich arbeite in einem Krankenhaus."]
  reason: "'arbeiten' with 'ich' is 'arbeite'. 'Krankenhaus' is neuter, so 'in einem'."
  preview: false
```

## 13. Module interface

M3 (server) and M2 (evaluations) use only the `Practice` class in `practice.py`. It has these five methods:

```python
class Practice:
    async def open_app(self, learner_id: UUID) -> QuestionCard
    async def submit_answer(self, learner_id: UUID, turn_id: int, answer: str) -> Feedback
    async def next_question(self, learner_id: UUID) -> QuestionCard
    async def give_up(self, learner_id: UUID, turn_id: int) -> Feedback
    async def ask_why(self, learner_id: UUID, turn_id: int) -> WhyResult
```

`submit_answer` and `next_question` are separate (section 4.1). Each method makes sure that the turn belongs to the learner.

```python
class QuestionCard(BaseModel):  # an open question card (SPEC §5)
    turn_id: int
    seq: int
    type: QuestionType
    difficulty: Level
    prompt: str
    meaning_en: str | None

class Feedback(BaseModel):
    turn_id: int
    result: Literal["correct", "wrong"] | None   # None: not checked (section 4.4)
    checked_by: Literal["exact", "exact_spelling", "tutor", "code", "none", "gave_up"]
    correct_answer: str | None  # when result is correct: the spelling, only when the match
                                # result is exact_spelling (section 4.1.1). Otherwise: the correct answer, if any.
    reason: str | None
    can_ask_why: bool           # true when result is wrong, checked_by is tutor or gave_up,
                                # and the turn has a correct answer
```

`QuestionCard` does not contain the accepted answers. In this document, "turn" always means the full record in `turns`. The app never shows the answer before the learner answers (SPEC §9). M3 must not send other columns of the turn to the browser.
## 14. Project layout

```
pyproject.toml
.env.example         # environment variables, with tracing (section 3.3)
config/models.toml
migrations/001_init.sql
prompts/check.md, question.md, why.md
data/starter_questions.yaml
src/german_practice/
    config.py        # settings and model strings
    llm.py           # models, agents, ai_calls records
    usage.py         # usage recorder (section 3.4)
    prompts.py       # prompt loader (section 11)
    schemas.py       # Pydantic schemas (section 10)
    db.py            # connection pool and SQL
    match.py         # exact match (section 7)
    mistakes.py      # mistake topics (section 4.3)
    checks.py        # question checks (section 8)
    safe.py          # safe questions (section 9)
    starter.py       # starter question loader
    tools.py         # search_turn_log, list_topics
    tutor.py         # the three AI calls
    turns.py         # turn records and the turn format (section 6.3)
    practice.py      # module interface (section 13)
    cli.py           # play turns in the terminal
tests/
```

The CLI takes `--learner <uuid>`. Without it, the CLI makes a new learner and shows its ID, so that a person can continue with the same learner later.

The CLI stops at start when a configured provider has no API key. It shows the names of the variables that are not set (`Settings.missing_keys()` in `config.py`).

## 15. Tests

1. Unit tests for `match.py`: umlauts, `ß`, spaces, final punctuation, NFC, case. Include the first letter step: `translate` accepts "ich arbeite in einem Krankenhaus", `translate` rejects "ich arbeite in einem krankenhaus", and `fill_gap` rejects "krankenhaus" for "Krankenhaus".
2. Unit tests for `checks.py`: one test for each rule in section 8, a whole-word test for rule 6, and the topic normalization (section 8.1). Tests for the starter question loader: a free write starter question, no `preview: false` question, or a repeated `id` stops the start. A retired question is never selected, but its fixed reason is still found by ID (section 12).
3. Database tests for the tools, mistake topics, topic labels (section 4.2.1), and safe questions, on a test Postgres database. Include a test that a tool cannot read the turns of a different learner. For safe questions, include a test that a question in the last 20 turns is not used again when it has a different turn ID (a copy), and a test that a copy keeps `starter_id`. For rule 9, include a test that a question with the same `type` and `prompt` as a question in the last 20 turns is not valid, and that a question from turn 21 or older is valid.
4. Tests for the agents with a fake chat model that returns fixed tool calls: the tool limit, the model call limit, parallel tool calls, output that does not match the schema, and the time limit. Include a test that shows if the tool limit counts the output tool call of `ToolStrategy` (section 3.2, rule 1). Make sure first that the fake model in `langchain_core` supports `bind_tools`. If it does not, write a small fake model in `tests/`. Tests for the usage recorder (section 3.4): a run that reaches the time limit after one model call records the tokens of that call and `usage_complete=false`. A check call whose output does not match the schema records its tokens.
5. Flow tests for `practice.py` with a fake chat model that returns fixed outputs. These tests make no AI calls. Include these cases:
   - The same answer sent two times, one after the other, returns the saved feedback.
   - An answer that is empty or too long.
   - A check call that fails, for each question type (section 4.4).
   - A correct answer from the tutor: with "ae" in place of "ä", the feedback shows the spelling. With no spelling fix, `Feedback.correct_answer` is None (section 4.1.1).
   - "why?" on a correct turn is rejected.
   - "I don't know" on each question type: no AI call, `result=wrong`, a mistake topic, and "why?" allowed only when the type is not free write.
   - A second "why?" on the same turn returns the saved reason and example, with no AI call.
   - The `ai_calls` row of a question call gets the `turn_id` of the new turn, also for a safe question.
   - The first question of a new learner is a starter question with `preview: false`, with no AI call.
   - A check call whose output does not match the schema (`parsing_error` set) gives `checked_by=none` (section 3.1, rule 5).
6. A smoke test that runs 5 real turns with the configured model. It runs only when an API key is set. It also checks that `input_tokens` and `output_tokens` in `ai_calls` are not zero, and that `usage_complete` is true.

## 16. Done criteria for M1

1. A person plays 20 or more turns in the CLI, with the turns saved in the turn log.
2. The CLI shows the latency of each AI call.
3. The model of each call comes from the configuration (section 3.1). The smoke test (section 15, item 6) passes with Anthropic. M2 tests a second provider (section 18.1).
4. All tests in section 15 pass.
5. A first measurement on a fast network: the median latency of the check call and of the question call, and the median time from the answer to the next question card (SPEC §11). The CLI shows this time after each turn.
6. Tracing works. Run the play of item 1 with tracing on (`.env.example`). In LangSmith:
   - Each AI call has one trace, with the metadata of section 3.3.
   - All traces of the learner are in one thread.
   - For one call of each kind (check, question, why), the `call_id` of the trace is the same as the `call_id` of its `ai_calls` row.

## 17. Open design questions

1. Structured output: the agents use `ToolStrategy` (section 3.2). This works the same way on all providers. `ProviderStrategy` can be more reliable, but not all providers support it. Compare the two in M2 (ADR 0004).

## 18. Deferred to later milestones

M1 does not build these parts. They are written here so that the later designs do not lose them.

The items of sections 18.2 to 18.4 are tracked in issues #16 to #24, in the milestones M3 to M6. `DESIGN-M2a.md` §11 takes over section 18.1.

### 18.1 M2: Second provider, repeated topics, and the prompt hub

Second provider: a change to `QUESTION_MODEL` in the configuration changes the provider, with no code change. Run the smoke test (section 15, item 6) one time with OpenAI.

Repeated topic check: a style rule in `checks.py`. A failure does not make the question invalid.

1. The check fails when the topic is the same as the topic of the previous turn, and the previous answer was not wrong (SPEC §7.3, rule 6). Compare the normalized labels (section 8.1).
2. The code uses the question and records `outcome=ok_repeated_topic` in `ai_calls`. A safe question is usually a worse question than a valid question on the same topic.
3. M2 counts these outcomes. If there are many, change the prompt.
4. Test: a repeated topic gives a valid question, with `ok_repeated_topic`.

Prompts in the LangSmith prompt hub (not planned, ADR 0005):

1. `scripts/push_prompts.py` pushes each file in `prompts/` to the LangSmith prompt hub as `german-practice-<call>`. The prompt has one system message, with `template_format="mustache"`, so single braces in the prompt text stay as text.
2. The script tags each commit with the version line of the file, for example `v3`. If the tag exists, the script skips the file.
3. Run the script after a prompt change is merged.
4. To change a prompt from the Playground, copy the new text into `prompts/<call>.md`, change the version line, and merge it. Do not use a prompt from LangSmith that is not in `prompts/`.

### 18.2 M3: Requests at the same time, milestones, and chat history

The server can get two requests for the same learner at the same time. M3 adds these rules:

1. `submit_answer` and `give_up` save with `update turns ... where id = $1 and answered_at is null`. If the update changed no row, a different request saved the turn first. Read the turn and return its saved feedback. Two requests can both run the check call. Only the first one saves.
2. A new turn (section 4.5) first gets `pg_advisory_xact_lock` on the learner ID. If an open turn exists, a different request made it first. Return that turn and do not save the new question. Two requests can both run the question call, but only the first one saves its question. The `ai_calls` row of the other question call keeps `turn_id` null.
3. Tests: two sends of the same answer at the same time save one result. Two `next_question` calls at the same time make one open turn.

Milestones: `Feedback` gets `milestone: tuple[int, int] | None`, `(correct, 10)` after every 10 answers. It is set when the number of answered turns of the learner is a multiple of 10. It contains the number of correct answers in the last 10 turns (SPEC §6.2, item 7). An answer with `result` null (section 4.4) does not count as correct. The UI writes the text. Test: the milestone after 10 answers.

Chat history: `get_history(learner_id, before_seq=None, limit=20) -> list[HistoryTurn]` loads older turns when the learner scrolls up (SPEC §8). `limit` has a maximum of 50.

1. Read the answered turns of the learner with `seq` less than `before_seq`, newest first, up to `limit`. Without `before_seq`, start at the newest answered turn. The open turn is never in the history. `open_app` returns it.
2. Return the turns oldest first, so that the UI can add them above the chat. This needs no AI call.

```python
class HistoryTurn(BaseModel):  # one answered turn in the chat history
    question: QuestionCard
    answer: str | None          # None after "I don't know"
    feedback: Feedback
    why: WhyResult | None       # set when the learner tapped "why?"
```

`HistoryTurn` contains only answered turns, so the accepted answers of the open turn are never in it. In `feedback`, `can_ask_why` and `milestone` are calculated in the same way as for a new answer. The milestone of a turn uses the answered turns up to and including that turn.

Test: `get_history` returns answered turns only, oldest first, with the saved "why?" text, and pages correctly with `before_seq`. It never returns the open turn.

### 18.3 M4 and M5: Accounts

1. New migrations add `learners.google_sub` (`text` unique null, M4) and `learners.display_name` (`text` null, M5).
2. M4: at start, the code checks that there are 5 or more `preview: true` starter questions (SPEC §8.1). If not, the app does not start.
3. M5: account deletion (SPEC §9) deletes the learner's traces with the LangSmith API "delete runs" by metadata, with `thread_id` equal to the learner ID (section 3.3). If this call fails, the app tries it again later. The account deletion does not wait for it.
4. Datasets made from traces (M2 evaluations) stay after their traces are deleted. Do not put the answers of real learners in a dataset unless the dataset is also deleted on account deletion.

### 18.4 M6: Daily cost limit and privacy

1. Set the LangSmith project to the base trace retention (14 days). This is the "limited time" of the privacy note (SPEC §9). Do not upgrade traces to extended retention.
2. Under the daily cost limit, every question is a safe question (section 9), and the app does not run the check call. An answer that does not match gets `result` null and `checked_by=code` (section 5.2.1). It does not open a mistake topic and does not count as correct in the milestone. The feedback shows "One correct answer:" and the first accepted answer, and does not say that the answer is wrong. The reason is the fixed reason of a starter question, or empty for other questions.
3. A free write card can be open when the app reaches the limit, because the question call made it before the limit. The app does not run the check call for it. The cost limit stays strict, with no extra call. The answer gets `result` null and `checked_by=code`, with no `correct_answer` and no reason. The feedback says that the tutor cannot check free writing now, for example "Thanks! The tutor can't check free writing right now." It does not say that the answer is correct or wrong. The next question is a safe question, which is never free write. This is the same result as a failed check call on a free write question (section 4.4).
4. Under the limit, in each tier of section 9, the code selects a `fill_gap` question when one exists, and a `translate` question only when there is no `fill_gap` question. A `fill_gap` question has fewer correct answers that are not in the accepted answers.
5. Under the limit, `ask_why` rejects every request, and `can_ask_why` is false (SPEC §9).
6. The daily cost uses the token counts in `ai_calls` and a price for each model in `config/models.toml`. For a row with `usage_complete` false, the code uses the larger of two values: the counts in the row, or the median counts of the `ok` rows with the same `kind` and `model`. The estimate can be wrong, but the hard monthly spending limit of the provider account stops large errors (SPEC §9).