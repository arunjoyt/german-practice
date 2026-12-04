# German Practice: Architecture

Current as of: M1 (tag `m1`, 2026-12-02)

This document describes the system as it is now. `SPEC.md` describes what the product does. The design documents describe the changes of each milestone, and the ADRs in `adr/` record the reasons for the main decisions. If this document and the code do not agree, the code is correct and this document has an error.

<!--
How to keep this document current:

1. The pull request that sets a design document to "Implemented" also updates this document and the "Current as of" line.
2. A pull request that changes a part in this document, with no design document, updates it too.
3. Write what is true now. Do not write plans. Plans go in a design document or an issue.
4. Keep the document to about 2,500 words. Count the words with `wc -w`. This is a target, not a hard limit. If the document is longer, replace details with a link to a design section or an ADR.
-->

## 1. Overview

German Practice is an AI tutor for German learners at levels A1 to B2. The tutor asks one short question at a time, checks the answer, and chooses the next question from the learner's history.

The system now is a Python package with a CLI, a Postgres database, and AI calls through LangChain. It has no server and no UI. One person uses the CLI at a time.

```
cli.py ──> Practice (practice.py) ──> tutor.py ──> llm.py ──> model provider
                 │                        │
                 │                        └──> tools.py ──┐
                 └──> match, checks, safe, mistakes ──────┴──> db.py ──> Postgres
```

## 2. Modules

| Module | Does | Details |
|---|---|---|
| `practice.py` | The only entry point for other parts of the system: `open_app`, `submit_answer`, `next_question`, `give_up`, `ask_why`. | `DESIGN-M1.md` §13 |
| `tutor.py` | The three AI calls: check, question, why. | `DESIGN-M1.md` §4 |
| `llm.py` | All LangChain code: models, the question agent, `ai_calls` records. | `DESIGN-M1.md` §3, ADR 0001 |
| `usage.py` | Counts the tokens of each model call, also when a call fails. | `DESIGN-M1.md` §3.4 |
| `tools.py` | `search_turn_log` and `list_topics`, for the question call. | `DESIGN-M1.md` §6 |
| `match.py` | Exact match of an answer with the accepted answers. | `DESIGN-M1.md` §7 |
| `checks.py` | Checks each question from the tutor before the app uses it. | `DESIGN-M1.md` §8 |
| `safe.py` | Finds a safe question when the tutor question is late or not valid. | `DESIGN-M1.md` §9 |
| `mistakes.py` | Finds the mistake topics before each question call. | `DESIGN-M1.md` §4.3 |
| `starter.py` | Loads and checks `data/starter_questions.yaml`. | `DESIGN-M1.md` §12 |
| `turns.py` | Turn records and the turn format for the model. | `DESIGN-M1.md` §6.3 |
| `db.py` | The connection pool, all SQL, and the migration runner. | ADR 0003 |
| `config.py`, `prompts.py`, `schemas.py` | Settings, prompt loader, Pydantic schemas. | `DESIGN-M1.md` §3.1, §10, §11 |
| `cli.py` | Plays turns in the terminal and shows the latency of each AI call. | `DESIGN-M1.md` §14 |

## 3. How a turn works

1. `submit_answer` compares the answer with the accepted answers. If it matches, the result is correct, with no AI call.
2. If it does not match, the check call decides. If the check call fails, the answer stays unchecked.
3. `next_question` runs the question call. The call gets the last 10 turns, the mistake topics, and the topic labels. It can use one tool.
4. The code checks the question. If it is not valid, or the call is late, the app uses a safe question.
5. The app saves the question as a new open turn.

`DESIGN-M1.md` §4.1 has the full flow, with "I don't know" and "why?".

## 4. AI calls

| Call | Tools | Time limit | Prompt |
|---|---|---|---|
| Check | None | 6 s | `prompts/check.md` |
| Question | `search_turn_log`, `list_topics`, max 1 call | 10 s | `prompts/question.md` |
| Why | None | 10 s | `prompts/why.md` |

- `config/models.toml` and the `*_MODEL` variables set the model of each call. A provider change needs no code change (`DESIGN-M1.md` §3.1).
- Each call sets its structured output method explicitly (ADR 0004).
- The prompts are in git only (ADR 0005).
- Each call writes one `ai_calls` row, also when it fails.
- Each call sends trace metadata to LangSmith. The traces of one learner are one thread (`DESIGN-M1.md` §3.3).

## 5. Data model

The turn log is the only record of a learner (ADR 0002). There is no topic table and no score table.

| Table | One row is | Details |
|---|---|---|
| `learners` | One learner. Only an ID now. | `DESIGN-M1.md` §5.1 |
| `turns` | One question, its answer, and the response. | `DESIGN-M1.md` §5.2 |
| `ai_calls` | One AI call: model, prompt version, tokens, latency, outcome. | `DESIGN-M1.md` §5.3 |
| `schema_migrations` | One applied migration file. | ADR 0003 |

Migrations: `001_init.sql`.

## 6. Rules that the code keeps

These rules hold in all modules. A change that breaks one needs a SPEC or ADR change first.

1. The code never records a wrong answer from a comparison. Only the check call or "I don't know" records a wrong answer.
2. A failed check leaves the answer unchecked: not correct and not wrong.
3. Each learner has a maximum of one open turn.
4. A tool gets the learner ID from the context, never from the model.
5. The question card never contains the accepted answers.
6. The model sees the learner's answers as data in `learner_answer`, never as instructions.
7. A safe question is never free write.

## 7. External services

| Service | Use | If it is not available |
|---|---|---|
| Model provider (Anthropic now) | The three AI calls | The call fails. The app uses an unchecked answer or a safe question. |
| LangSmith | Traces | The app works with no traces. |
| Postgres 16 | All data | The app does not start. |

The LangSmith traces contain learner answers. Their deletion and retention are not built yet (issues #22, #23).

## 8. Not built yet

| Part | Milestone | Where |
|---|---|---|
| Eval harness | M2a | `DESIGN-M2a.md` |
| Teacher labels, blocking eval check | M2b | SPEC §13 |
| Chat page, requests at the same time, chat history | M3 | `DESIGN-M1.md` §18.2, issues #16 to #18 |
| Preview, sign-in, accounts | M4, M5 | `DESIGN-M1.md` §18.3, issues #19 to #21 |
| Usage limits, daily cost limit, privacy, live checks | M6 | `DESIGN-M1.md` §18.4, issues #22 to #24 |
