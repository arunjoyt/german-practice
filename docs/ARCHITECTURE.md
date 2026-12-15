# German Practice: Architecture

Current as of: M4b (tag `m4b`, 2026-12-15)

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

The system now is a Python package with a chat page, a CLI, a Postgres database, and AI calls through LangChain. The chat page is a web server, on the developer's computer or in a container on a host (section 3.4). A learner signs in with Google (section 3.2). Daily limits cap the AI cost (section 3.3).

A separate package, `evals`, is the eval harness. It plays simulated learners through `Practice` and writes a report for each run (section 8).

```
browser (htmx) ──> web (FastAPI, Jinja2) ──┐
cli.py, evals ────────────────────────────┴──> open_practice (app.py) ──> App: Practice, Records

Practice (practice.py) ──> Tutor (tutor.py) ──> llm.py ──> model provider
       │                        │
       │                        └──> tools.py ──┐
       └──> match, checks, SafePicker, mistakes ┴──> db.py ──> Postgres
```

- `open_practice` is the composition root. It builds `Database`, `LLM`, `Tutor`, `SafePicker`, and the limits, and gives them to `Practice`. A client gets `App` and does not use `Database`.
- `Practice` declares the tutor interface that it uses (`TutorProtocol`) and does not import `tutor.py`. The `Practice` tests use plain stubs for the tutor and the safe picker.
- `domain.py` holds the plain data types that `db.py`, `llm.py`, and `tools.py` share (`AICallRecord`, `TopicStat`). It imports nothing from the project, so `llm.py` does not import `db.py`.
- LangChain code is only in `llm.py`, `tools.py`, and `usage.py` (ADR 0011).

## 2. Modules

| Module | Does | Details |
|---|---|---|
| `app.py` | `open_practice` loads the settings, starts the database, and returns `App` (`practice`, `records`). Each client starts here. Only the web server asks for the daily limits. | Issue #69, `DESIGN-M4b.md` §2.3 |
| `practice.py` | The learner interface: `create_learner`, `google_learner`, `learner_exists`, `database_ok`, `open_app`, `submit_answer`, `next_question`, `give_up`, `ask_why`, `get_history`. `ask_why` raises `TutorUnavailable` when the why call fails. A feedback has a milestone after every 10 answers. | `DESIGN-M1.md` §13, §18.2 |
| `records.py` | `Records`: read access to the saved turns and AI calls (`turn`, `last_turns`, `ai_calls`), for the CLI, the evals, and the tests. A turn here includes its accepted answers. | Issue #69 |
| `tutor.py` | The three AI calls: check, question, why. | `DESIGN-M1.md` §4 |
| `llm.py` | Models, the question agent, `ai_calls` records. With `tools.py` and `usage.py`, the only LangChain code. | `DESIGN-M1.md` §3, ADR 0011 |
| `usage.py` | Counts the tokens of each model call, also when a call fails. | `DESIGN-M1.md` §3.4 |
| `tools.py` | `search_turn_log` and `list_topics`, for the question call. | `DESIGN-M1.md` §6 |
| `match.py` | Exact match of an answer with the accepted answers. | `DESIGN-M1.md` §7 |
| `checks.py` | Checks each question from the tutor before the app uses it. | `DESIGN-M1.md` §8 |
| `safe.py` | Finds a safe question when the tutor question is late or not valid. | `DESIGN-M1.md` §9 |
| `limits.py` | `Limits`: the daily question limit and the daily cost limit (section 3.3). `NoLimits` for the CLI and the evals. | `DESIGN-M4b.md` §2.3 |
| `prices.py` | The model prices from `config/prices.toml`, for the daily cost limit and the eval cost. | `DESIGN-M2a.md` §7 |
| `mistakes.py` | Finds the mistake topics before each question call. | `DESIGN-M1.md` §4.3 |
| `starter.py` | Loads and checks `data/starter_questions.yaml`. | `DESIGN-M1.md` §12 |
| `turns.py` | Turn records and the turn format for the model. | `DESIGN-M1.md` §6.3 |
| `db.py` | The connection pool, all SQL, and the migration runner. | ADR 0003 |
| `domain.py` | `AICallRecord` and `TopicStat`. Imports nothing from the project. | Issue #69 |
| `config.py`, `prompts.py`, `schemas.py` | Settings, prompt loader, Pydantic schemas. | `DESIGN-M1.md` §3.1, §10, §11 |
| `cli.py` | Plays turns in the terminal and shows the latency of each AI call. | `DESIGN-M1.md` §14 |
| `web/` | The chat page (section 3.1) and sign-in (section 3.2). `server.py` builds the FastAPI app and starts it. `routes.py` has the routes, the health check route, and the error pages. `signin.py` has the Sign in page, the Google callback, and log out. `google.py` wraps Authlib. `templates/` and `static/` have the HTML, the CSS, and the pinned htmx file. | `DESIGN-M3.md` §2, `DESIGN-M4.md` §2, `DESIGN-M4b.md` §2, ADR 0012, ADR 0013 |

## 3. How a turn works

1. `submit_answer` compares the answer with the accepted answers. If it matches, the result is correct, with no AI call.
2. If it does not match, the check call decides. If the check call fails, the answer stays unchecked.
3. `next_question` runs the question call. The call gets the last 10 turns, the mistake topics, and the topic labels. It can use one tool.
4. The code checks the question. If it is not valid, or the call is late, the app uses a safe question.
5. The app saves the question as a new open turn.

`DESIGN-M1.md` §4.1 has the full flow, with "I don't know" and "why?".

Two requests for the same learner at the same time give one result. An answer saves only on an open turn: a second send gets the saved feedback. A new turn locks the learner row: a second request gets the open turn (`DESIGN-M3.md` §2.5).

### 3.1 Chat page

Each route gets the learner from one function and calls one `Practice` method. Only `GET /` returns a full page: the newest 20 answered turns and the open card. The other routes return an HTML fragment that htmx puts into the page.

| Route | `Practice` method |
|---|---|
| `GET /` | `open_app`, `get_history` |
| `GET /history?before_seq=<n>` | `get_history` |
| `POST /turns/{turn_id}/answer` | `submit_answer` |
| `POST /turns/{turn_id}/give-up` | `give_up` |
| `POST /next` | `next_question` |
| `POST /turns/{turn_id}/why` | `ask_why` |
| `GET /health` | `database_ok`, with no sign-in |

- The page asks for the feedback first and the next card after it, in two requests (`DESIGN-M3.md` §2.4).
- The templates get only `QuestionCard`, `Feedback`, `WhyResult`, and `HistoryTurn`. The routes do not use `Records`.
- Jinja2 escapes all text. On the developer's computer, the server listens on `127.0.0.1` only. The `--host` option sets another address for the container.
- `page.html` has htmx and one short script. The script controls the scroll, shows a limit time in the browser's time zone, and copies the learner ID.
- `NotFound` gives 404, `Rejected` gives 400, and a failed why call gives a message in place of the reason (`DESIGN-M3.md` §2.7).
- `tests/stub_server.py` runs the page with no AI calls (`RUNBOOK.md`).

### 3.2 Sign-in

A request with a valid sign-in session is from a learner. All other requests are from visitors (`DESIGN-M4.md` §2.1).

| Route | Does |
|---|---|
| `GET /signin` | The Sign in page. A learner goes to `/`. |
| `GET /signin/google` | Sends the browser to Google. |
| `GET /signin/google/callback` | Gets the Google account ID, then the learner (`google_learner`), and puts the learner ID in the session. |
| `POST /logout` | Clears the session. |

- The app uses OpenID Connect through Authlib, with the scope `openid` only. It gets no name and no email address. Authlib checks the state, the nonce, and the ID token.
- The first sign-in with a Google account makes a learner. A later sign-in opens the same learner.
- The session is a cookie that the server signs with `SESSION_KEY` (ADR 0013). It holds the learner ID and expires 30 days after the last visit. The server keeps no session record.
- A visitor on a practice route goes to `/signin`. An htmx request gets a "You are signed out" message with a link. A visitor request never calls `Practice`.
- With `SECURE_COOKIE=true`, the browser sends the cookie over HTTPS only.
- The web server stops if `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, or `SESSION_KEY` is not set.
- The Sign in page shows the privacy note with `TRACE_RETENTION_DAYS`. The chat page header shows the learner ID of the session under "Your ID".
- The tests use a fake Google (`tests/fake_google.py`) with the real Authlib checks.

### 3.3 Daily limits

Only the web server uses the limits (`DESIGN-M4b.md` §2.3). The CLI and the evals use `NoLimits`.

- Before an answer, "I don't know", and the next question, `Practice` checks the questions that the learner answered today and the AI cost of today for all learners. Before "why?", it checks the cost and a cap of 3 why calls for each turn. A day starts at 00:00 UTC.
- The cost comes from the `ai_calls` token counts and `config/prices.toml`.
- At a limit, `LimitReached` stops practice with no AI call, and the page shows when the learner can continue.
- The web server stops if `DAILY_QUESTION_LIMIT` or `DAILY_COST_LIMIT_USD` is not set, or if a model in use has no price.

### 3.4 Deployment and releases

The app runs as one container with PostgreSQL on a host that the operator chooses (ADR 0014). The repository names no host.

- The container reads all settings from environment variables. The host gives HTTPS, the secrets, and the backups (`RUNBOOK.md`, "Deploy").
- A `v*` tag starts `release.yml`: tests, image, container check, push to GHCR, and a release event to the deployment repository (ADR 0015).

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
- A question on the same topic as the previous turn, after an answer that was not wrong, is still valid. The question call records the outcome `ok_repeated_topic` (`DESIGN-M2a.md` §11).
- Each call sends trace metadata to LangSmith. The traces of one learner are one thread (`DESIGN-M1.md` §3.3).

## 5. Data model

The turn log is the only record of a learner (ADR 0002). There is no topic table and no score table.

| Table | One row is | Details |
|---|---|---|
| `learners` | One learner: an ID, and `google_sub`, the Google account ID of a learner who signs in on the chat page. CLI and eval learners have no `google_sub`. | `DESIGN-M1.md` §5.1, `DESIGN-M4.md` §4 |
| `turns` | One question, its answer, and the response. | `DESIGN-M1.md` §5.2 |
| `ai_calls` | One AI call: model, prompt version, tokens, latency, outcome. | `DESIGN-M1.md` §5.3 |
| `schema_migrations` | One applied migration file. | ADR 0003 |

`ai_calls` also records the tool calls that the model asked for (`tools`, with no tool results) and the model ID from the provider response (`provider_model`).

Migrations: `001_init.sql`, `002_tool_calls.sql`, `003_google_sign_in.sql`, `004_daily_limits.sql` (indexes for the daily limits).

## 6. Rules that the code keeps

These rules hold in all modules. A change that breaks one needs a SPEC or ADR change first.

1. The code never records a wrong answer from a comparison. Only the check call or "I don't know" records a wrong answer.
2. A failed check leaves the answer unchecked: not correct and not wrong.
3. Each learner has a maximum of one open turn.
4. A tool gets the learner ID from the context, never from the model.
5. The question card never contains the accepted answers.
6. The model sees the learner's answers as data in `learner_answer`, never as instructions.
7. A safe question is never free write.
8. The chat page gets the learner ID only from the signed session cookie, never from the request data.
9. On the web server, each action that can cause an AI call checks the daily limits first.

## 7. External services

| Service | Use | If it is not available |
|---|---|---|
| Model provider (Anthropic now) | The three AI calls | The call fails. The app uses an unchecked answer or a safe question. |
| LangSmith | Traces. For the evals: the datasets and the experiments. | The app works with no traces. An eval run stops. |
| Postgres 16 | All data | The app does not start. |
| Google sign-in | Sign-in on the chat page | The Sign in page shows "Sign-in did not work. Try again." A learner with a valid session can still practice. |
| GitHub Container Registry | The release images | A release fails. The running app does not change. |
| htmx 4 | Page updates. A pinned file in the repository, not a network service. | — |

The LangSmith traces contain learner answers. The operator sets their retention to `TRACE_RETENTION_DAYS`, the days of the privacy note. Their deletion is not built yet (issue #22).

## 8. Eval harness

The `evals` package tests the tutor with simulated learners, for evaluations 5 to 9 (`DESIGN-M2a.md`). The app never imports it.

```
python -m evals run ──> aevaluate (LangSmith) ──> runner.py ──> Practice ──> eval database
        │                                              │
        └──> metrics, counts, cost ──> report.md and raw results ──> evals post ──> PR comment, eval-results branch
```

| Module | Does | Details |
|---|---|---|
| `runner.py`, `scenarios.py`, `seed.py` | Plays each scenario of a suite: a new learner, an optional seeded history, and its turns. | `DESIGN-M2a.md` §2, §3.3, §3.4 |
| `learners.py`, `ai_learner.py` | Scripted learners (no AI call) and AI learners (`evals/learner.toml`). | `DESIGN-M2a.md` §3.1, §3.2 |
| `metrics.py`, `counts.py`, `cost.py` | The code metrics of SPEC §11, the counts with no target, and the cost and latency. | `DESIGN-M2a.md` §4, §7 |
| `report.py`, `results.py` | `report.md` and the raw results. `evals report` makes a report again with no AI call. | `DESIGN-M2a.md` §7 |
| `baseline.py` | Marks a run as a baseline, finds the baseline of a run, and compares. | `DESIGN-M2a.md` §8, ADR 0007 |
| `ci.py` | The code key and `evals post`. `evals.yml` runs it with no install and no secrets. | `DESIGN-M2a.md` §9, ADR 0010 |
| `judges.py`, `judge_check.py`, `agreement.py`, `candidates.py` | The lesson, tool call, and duplicate topics judges (`evals/judge.toml`), and their agreement with the labeled sets. | `DESIGN-M2a.md` §5 |
| `run_judges.py`, `duplicates.py` | The duplicate topics judge in a run, its test state, and the duplicate topics metric (evaluation 9). | `DESIGN-M2b.md` §2 |

- Suites: `scripted` plays the scripted scenarios one time. `ai` plays the AI scenarios three times. The `evals` check counts only a `scripted` report.
- The runs use a separate database, `german_practice_eval`. Each scenario makes a new learner.
- The inputs are in git. The results are LangSmith experiments, and the raw results are on the `eval-results` branch (ADR 0006, ADR 0009).
- The developer runs the evals (ADR 0010). On a pull request that changes a watched path, `evals.yml` checks that a report comment has the code key of the head commit. The check does not block a merge.
- The duplicate topics judge scores the topic labels of each learner in a run. The report shows its metric with the state of the judge from its newest `test` check. The lesson and tool call judges score only the labeled sets in `evals judge-check` (issues #60, #61).

## 9. Not built yet

| Part | Milestone | Where |
|---|---|---|
| Teacher labels, blocking eval check | M2b | SPEC §13, issues #55 to #57 |
| Settings page, display name, account deletion by the learner | M5 | SPEC §13, issues #21, #22 |
| Safe questions at the daily cost limit, live checks, the alert for unusual use | M6 | SPEC §13, issue #24 |
