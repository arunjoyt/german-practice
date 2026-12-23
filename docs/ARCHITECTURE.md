# German Practice: Architecture

Current as of: M2b (tag `m2b`, 2026-12-23)

This document describes the system as it is now. `SPEC.md` describes what the product does. The design documents describe the changes of each milestone, and the ADRs in `adr/` record the reasons for the main decisions. If this document and the code do not agree, the code is correct and this document has an error.

<!--
How to keep this document current:

1. The pull request that sets a design document to "Implemented" also updates this document and the "Current as of" line.
2. A pull request that changes a part in this document, with no design document, updates it too.
3. Write what is true now. Do not write plans. Plans go in a design document or an issue.
4. Keep the document to about 2,500 words. Count the words with `wc -w`. This is a target, not a hard limit. If the document is longer, replace details with a link to a design section or an ADR.
-->

## 1. Overview

German Practice is an AI tutor for German learners at level A1. Each question is an A1 sentence with one gap. The tutor writes new questions and checks the answers. A question with a wrong answer comes back by fixed rules, with no AI call (`DESIGN-M4c.md` §2.2).

The system now is a Python package with a chat page, a CLI, a Postgres database, and AI calls through LangChain. The chat page is a web server, on the developer's computer or in a container on a host (section 3.4). A learner signs in with Google (section 3.2). Daily limits cap the AI cost (section 3.3).

A separate package, `evals`, is the eval harness. It asks the tutor for questions with no app and no database, and a German teacher labels them (section 8).

```
browser (htmx) ──> web (FastAPI, Jinja2) ──┐
cli.py ───────────────────────────────────┴──> open_practice (app.py) ──> App: Practice, Records

Practice (practice.py) ──> Tutor (tutor.py) ──> llm.py ──> model provider
       │
       └──> match, mistakes, limits ──> db.py ──> Postgres
```

- `open_practice` is the composition root. It builds `Database`, `LLM`, `Tutor`, and the limits, and gives them to `Practice`. A client gets `App` and does not use `Database`.
- `Practice` declares the tutor interface that it uses (`TutorProtocol`) and does not import `tutor.py`. The `Practice` tests use a plain stub for the tutor.
- `domain.py` holds `AICallRecord`, the plain data type that `db.py` and `llm.py` share. It imports nothing from the project, so `llm.py` does not import `db.py`.
- LangChain code is only in `llm.py` and `usage.py`. The rule of ADR 0011 still holds for these two modules.

## 2. Modules

| Module | Does | Details |
|---|---|---|
| `app.py` | `open_practice` loads the settings, starts the database, and returns `App` (`practice`, `records`). Each client starts here. Only the web server asks for the daily limits. | Issue #69, `DESIGN-M4b.md` §2.3 |
| `practice.py` | The learner interface: `create_learner`, `google_learner`, `learner_exists`, `database_ok`, `open_app`, `submit_answer`, `next_question`, `give_up`, `get_history`. `next_question` raises `TutorUnavailable` when the tutor gives no question. | `DESIGN-M1.md` §13, `DESIGN-M4c.md` §2.2 |
| `records.py` | `Records`: read access to the saved turns and AI calls (`turn`, `last_turns`, `ai_calls`), for the CLI and the tests. A turn here includes its accepted answers. | Issue #69 |
| `tutor.py` | The two AI calls: check and question. The question call gets the sentences of the learner's last 20 turns and no learner answers. The tutor selects the setting. | `DESIGN-M1.md` §4, `DESIGN-M4c.md` §2.3 |
| `llm.py` | Models, the two calls, `ai_calls` records. With `usage.py`, the only LangChain code. | `DESIGN-M1.md` §3, ADR 0011 |
| `usage.py` | Counts the tokens of each model call, also when a call fails. | `DESIGN-M1.md` §3.4 |
| `match.py` | Exact match of an answer with the accepted answers. A spelling mistake of an accepted answer is wrong with no AI call, and gets a reason from the code. | `DESIGN-M1.md` §7 |
| `checks.py` | Makes the question from the tutor's output and checks it before the app uses it. The gap must be one word that is in the sentence one time. | `DESIGN-M1.md` §8, `DESIGN-M4c.md` §2.3 |
| `limits.py` | `Limits`: the daily question limit, the daily cost limit, and the cap on failed question calls (section 3.3). `NoLimits` for the CLI. | `DESIGN-M4b.md` §2.3 |
| `prices.py` | The model prices from `config/prices.toml`, for the daily cost limit and the eval cost. | `DESIGN-M2a.md` §7 |
| `mistakes.py` | The mistake rules: which mistake question comes next. No AI call. | `DESIGN-M4c.md` §2.2 |
| `turns.py` | Turn records, and the draft of a new turn: a tutor question or a mistake question. | `DESIGN-M1.md` §5.2, `DESIGN-M4c.md` §4 |
| `db.py` | The connection pool, all SQL, and the migration runner. | ADR 0003 |
| `domain.py` | `AICallRecord`. Imports nothing from the project. | Issue #69 |
| `config.py`, `prompts.py`, `schemas.py` | Settings, prompt loader, Pydantic schemas. | `DESIGN-M1.md` §3.1, §10, §11 |
| `cli.py` | Plays turns in the terminal and shows the latency of each AI call. | `DESIGN-M1.md` §14 |
| `web/` | The chat page (section 3.1) and sign-in (section 3.2). `server.py` builds the FastAPI app and starts it. `routes.py` has the routes, the health check route, and the error pages. `signin.py` has the Sign in page, the Google callback, and log out. `google.py` wraps Authlib. `templates/` and `static/` have the HTML, the CSS, and the pinned htmx file. | `DESIGN-M3.md` §2, `DESIGN-M4.md` §2, `DESIGN-M4b.md` §2, ADR 0012, ADR 0013 |

## 3. How a turn works

1. `submit_answer` compares the answer with the accepted answers. If it matches, the result is correct, with no AI call.
2. If it does not match, the check call decides. If the check call fails, the answer stays unchecked.
3. `next_question` applies the mistake rules. If a mistake question is due, the app makes a new turn with the same question, with no AI call. The new turn refers to the first turn of the question.
4. Else the question call writes a new question, and the code checks it.
5. The app saves the question as a new open turn. If the call is late or the question is not valid, the app saves no turn and raises `TutorUnavailable`. The app does not ask the tutor again by itself.

"I don't know" records a wrong answer with no AI call, and shows the first accepted answer. `DESIGN-M4c.md` §2 has the full flow.

Two requests for the same learner at the same time give one result. An answer saves only on an open turn: a second send gets the saved feedback. A new turn locks the learner row: a second request gets the open turn (`DESIGN-M3.md` §2.5).

### 3.1 Chat page

Each route gets the learner from one function and calls one `Practice` method. Only `GET /` returns a full page: the newest 20 answered turns and the open card. The other routes return an HTML fragment that htmx puts into the page.

| Route | `Practice` method |
|---|---|
| `GET /` | `open_app`, `get_history` |
| `GET /history?before_seq=<n>` | `get_history` |
| `POST /turns/{turn_id}/answer` | `submit_answer` |
| `POST /turns/{turn_id}/give-up` | `give_up` |
| `POST /next` | `next_question`, also for "Try again" |
| `GET /health` | `database_ok`, with no sign-in |

- The page asks for the feedback first and the next card after it, in two requests (`DESIGN-M3.md` §2.4).
- The templates get only `QuestionCard`, `Feedback`, and `HistoryTurn`. The routes do not use `Records`.
- Jinja2 escapes all text. On the developer's computer, the server listens on `127.0.0.1` only. The `--host` option sets another address for the container.
- `page.html` has htmx and one short script. The script controls the scroll, shows a limit time in the browser's time zone, and copies the learner ID.
- `NotFound` gives 404 and `Rejected` gives 400 (`DESIGN-M3.md` §2.7). `TutorUnavailable` gives a short message and a "Try again" button. "Try again" asks for the next question as a new action (`DESIGN-M4c.md` §2.3).
- Each feedback uses "Correct answer:" for the answer that it shows (issue #81).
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

Only the web server uses the limits (`DESIGN-M4b.md` §2.3). The CLI uses `NoLimits`.

- Before an answer, "I don't know", and the next question, `Practice` checks the questions that the learner answered today, the failed question calls of the learner today, and the AI cost of today for all learners. A day starts at 00:00 UTC.
- The cap on failed question calls is 20. A failed question call saves no turn, so the daily question limit does not count it (`DESIGN-M4c.md` §2.5).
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
| Question | None | 10 s | `prompts/question.md` |

- `config/models.toml` and the `*_MODEL` variables set the model of each call. A provider change needs no code change (`DESIGN-M1.md` §3.1).
- Each call sets its structured output method explicitly: `function_calling` for the check call and `json_schema` for the question call (ADR 0016).
- The prompts are in git only (ADR 0005).
- Each call writes one `ai_calls` row, also when it fails.
- The question call gets one JSON line with `recent_questions`: the full sentences of the learner's last 20 turns, newest first, each sentence once. A full sentence has the first accepted answer in the gap. It gets no learner answers, so no learner text (SPEC v1.33 §7.1). The prompt tells the tutor not to repeat a recent question. The eval runs give an empty list. The tutor selects the setting of the question and does not return it (SPEC v1.32 §7.2).
- The question call returns, in this order, the full sentence, its English meaning, and the gap: one word of the sentence. The code puts ___ in place of the gap. The gap is the one accepted answer, and the check call decides other answers.
- Each call sends trace metadata to LangSmith. The traces of one learner are one thread (`DESIGN-M1.md` §3.3).

## 5. Data model

The turn log is the only record of a learner (ADR 0002). There is no topic table and no score table. The mistake rules read only the turn log.

| Table | One row is | Details |
|---|---|---|
| `learners` | One learner: an ID, and `google_sub`, the Google account ID of a learner who signs in on the chat page. CLI learners have no `google_sub`. | `DESIGN-M1.md` §5.1, `DESIGN-M4.md` §4 |
| `turns` | One question, its answer, and the response. The source is `tutor` or `mistake`. A mistake turn refers to the first turn of its question (`origin_turn_id`). | `DESIGN-M1.md` §5.2, `DESIGN-M4c.md` §4 |
| `ai_calls` | One AI call: model, prompt version, tokens, latency, outcome. | `DESIGN-M1.md` §5.3 |
| `schema_migrations` | One applied migration file. | ADR 0003 |

`ai_calls` also records the model ID from the provider response (`provider_model`). Old rows can have tool calls and why calls. New rows have none.

Migrations: `001_init.sql`, `002_tool_calls.sql`, `003_google_sign_in.sql`, `004_daily_limits.sql` (indexes for the daily limits), `005_simpler_practice.sql` (deletes all turns once, drops the columns of the removed parts, adds `origin_turn_id`), `006_no_theme.sql` (drops `turns.theme`), `007_spelling.sql` (adds the `spelling` value of `checked_by`).

## 6. Rules that the code keeps

These rules hold in all modules. A change that breaks one needs a SPEC or ADR change first.

1. The code records a wrong answer from a comparison only when the answer is a spelling mistake of an accepted answer. All other wrong answers come from the check call or "I don't know".
2. A failed check leaves the answer unchecked: not correct and not wrong.
3. Each learner has a maximum of one open turn.
4. The question card never contains the accepted answers.
5. The model sees the learner's answers as data in `learner_answer`, never as instructions. The question call gets only the learner's recent question sentences, which the tutor wrote, and no learner answers.
6. A mistake question comes back by the mistake rules, never by an AI call.
7. The chat page gets the learner ID only from the signed session cookie, never from the request data.
8. On the web server, each action that can cause an AI call checks the daily limits first.

## 7. External services

| Service | Use | If it is not available |
|---|---|---|
| Model provider (Anthropic now) | The two AI calls | The call fails. The answer stays unchecked, or the chat shows "Try again". |
| LangSmith | Traces. For the evals: the datasets and the experiments. | The app works with no traces. An eval run stops. |
| Postgres 16 | All data | The app does not start. |
| Google sign-in | Sign-in on the chat page | The Sign in page shows "Sign-in did not work. Try again." A learner with a valid session can still practice. |
| GitHub Container Registry | The release images | A release fails. The running app does not change. |
| htmx 4 | Page updates. A pinned file in the repository, not a network service. | — |

The LangSmith traces contain learner answers. The operator sets their retention to `TRACE_RETENTION_DAYS`, the days of the privacy note. Their deletion is not built yet (issue #22).

## 8. Eval harness

The `evals` package measures the quality of the questions (`DESIGN-M2b.md`). A run asks the tutor for questions, and a German teacher labels them. The app never imports the package.

```
python -m evals run ──> aevaluate (LangSmith) ──> runner.py ──> Tutor ──> question check
        └──> raw results, labels.csv, report.md with the cost

teacher fills in labels.csv ──> evals report ──> evals post ──> PR comment, eval-results branch
```

| Module | Does | Details |
|---|---|---|
| `runner.py` | Asks the questions of each learner, one after the other. | `DESIGN-M2b.md` §2.1 |
| `dataset.py` | The size of a run, and its examples in the LangSmith dataset `german-practice-questions`. | `DESIGN-M2b.md` §2.1 |
| `sheet.py` | Writes and reads the labeling sheet. | `DESIGN-M2b.md` §2.2 |
| `metrics.py`, `cost.py` | The three question metrics of SPEC §11, the question check results, and the cost. | `DESIGN-M2b.md` §2.3 |
| `report.py`, `results.py` | `report.md` and the raw results. `evals report` makes a report again with no AI call. | `DESIGN-M2b.md` §2.3, §4 |
| `baseline.py` | Marks a labeled run as a baseline, and finds the baseline of a run. | `DESIGN-M2a.md` §8, `DESIGN-M2b.md` §2.4, ADR 0007 |
| `ci.py` | The code key and `evals post`. `evals.yml` runs it with no install and no secrets. | `DESIGN-M2a.md` §9, ADR 0010 |
| `judges.py`, `judge_check.py`, `judge_report.py`, `agreement.py`, `labels.py` | The judge framework: the judge runner and the agreement check with a labeled set. It has no judges now. | `DESIGN-M2a.md` §5 |

- A learner of a run is only a list of its earlier sentences. Each question call gets the newest 20, as in the app. A run uses no database. The default is 1 learner with 10 questions.
- The teacher gives pass or fail for three items: Correct German, A1, and Meaning matches. Without labels, the report shows "Not labeled". An empty label is not scored.
- The results are LangSmith experiments. The raw results and the labels are on the public `eval-results` branch (ADR 0006, ADR 0009).
- The developer runs the evals (ADR 0010). On a pull request that changes a watched path, `evals.yml` checks that a report comment has the code key of the head commit. The check does not need labels, and it does not block a merge.

## 9. Not built yet

| Part | Milestone | Where |
|---|---|---|
| Answer checks, AI judges, blocking eval check | M2c | SPEC §13, issues #56, #112, #114 |
| Settings page, display name, account deletion by the learner | M5 | SPEC §13, issues #21, #22 |
| Feedback quality, variety, and speed checks | M6 | SPEC §13 |
