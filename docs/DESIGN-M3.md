# German Practice: M3 Technical Design (Chat page)

Status: Implemented v0.5 (2026-12-11). M3 is merged and tagged `m3`. This document does not change. `ARCHITECTURE.md` describes the system as it is now.

This document describes the changes that M3 makes. `ARCHITECTURE.md` describes the system as it is now. `SPEC.md` (v1.23) describes what the product does. If this document and `SPEC.md` do not agree, `SPEC.md` is correct.

Version 0.2 set the scope and the tech stack. Version 0.3 added the design: sections 2.2 to 2.8 and sections 4 to 9. Version 0.5 moves evaluation 11 (speed) to M6, as SPEC v1.23 does.

## 1. Scope

M3 adds the chat page (SPEC §13, item 4).

In scope:

1. **Chat page:** as SPEC §6 and §8 describe it.
2. **One test learner:** the page has no sign-in.
3. **Requests at the same time:** two requests from the same learner give one result, for example after a double tap on "send".

Out of scope:

- The preview and sign-in. These come in M4.
- The settings page and accounts. These come in M5.
- Usage limits, the daily cost limit, the privacy note, and the live quality checks. These come in M6.
- Hosting and more than one learner. The developer tests on the local machine only.
- Changes to the tutor and to evaluations 1 to 9.
- Speed (evaluation 11). This comes in M6.

## 2. How it works

```
browser (htmx) ──> web server (FastAPI) ──> App: Practice, Records ──> Postgres
                        │
                        └──> Jinja2 templates ──> HTML fragments
```

### 2.1 Tech stack

| Part | Choice |
|---|---|
| Web server | FastAPI on Uvicorn |
| Pages | HTML that the server makes with Jinja2 templates |
| Page updates | htmx 4, one pinned file in the repository |
| Style | Plain CSS, with no build step |
| Route tests | The FastAPI test client |
| Browser tests | Playwright for Python |

The web layer is a new client of `App`, in the same way as `cli.py` and the evals. The server keeps the app state in Postgres. The browser keeps no second copy of it. The turn log stays the only record of the learner (ADR 0002).

The developer runs and tests the server on the local machine only. M3 has no hosting.

[ADR 0012](adr/0012-fastapi-with-server-made-html-and-htmx.md) records the server framework and the page approach.

### 2.2 The learner of a request

Each route gets the learner ID from one function. In M3, this function returns the test learner ID from the settings. At start, the server makes the test learner if it does not exist (`create_learner` with the ID).

M4 replaces only this function: it then returns the learner of the sign-in session. The routes do not change.

The browser never sends a learner ID. A request names a turn by its turn ID, and `Practice` makes sure that the turn belongs to the learner (`DESIGN-M1.md` §13).

### 2.3 Routes

Each route calls one `Practice` method and returns HTML. Only the page route returns a full page. The other routes return a fragment that htmx puts into the chat.

| Request | `Practice` method | Returns |
|---|---|---|
| Open the app | `open_app`, `get_history` | The chat page: the greeting, the newest answered turns, and the open question card |
| Send an answer | `submit_answer` | The learner's answer and the feedback |
| "I don't know" | `give_up` | The feedback |
| Next question | `next_question` | The open question card |
| "why?" | `ask_why` | The longer reason below the feedback |
| Older turns | `get_history` with `before_seq` | The answered turns before the oldest turn on the page |

A request that changes the turn log uses POST. The others use GET.

The templates get only `QuestionCard`, `Feedback`, `WhyResult`, and `HistoryTurn`. These types never contain the accepted answers of an open turn (ARCHITECTURE §6, rule 5). The routes do not use `Records`.

### 2.4 Feedback, then the next card

SPEC §6.2, item 3, shows the feedback first and the next card when it is ready. The page uses two requests for this:

1. "send" posts the answer. The response is the feedback. An exact match returns with no AI call. A check call can take up to 6 s.
2. When the feedback shows, the feedback fragment asks for the next card. The question call can take up to 10 s.

`submit_answer` and `next_question` are already separate (`DESIGN-M1.md` §4.1), so this needs no change to `Practice`. If the learner reloads the page between the two requests, `open_app` makes or returns the open card.

"why?" on a feedback does not close the open card (SPEC §6.3). The response adds the reason below its feedback, and the card stays below it.

### 2.5 Requests at the same time

M3 adds the rules of `DESIGN-M1.md` §18.2 to `Practice` and `db.py`:

1. An answer saves only on an open turn. If a different request saved the turn first, the request returns the saved feedback.
2. A new turn takes a lock on the learner. If an open turn exists, a different request made it first, and the request returns that turn.

Two requests can both make an AI call, but only one result is saved. The browser can also send fewer requests, for example when it disables "send" during a request, but the server rules do not depend on it.

### 2.6 Milestones and chat history

M3 adds `Feedback.milestone` and `Practice.get_history`, as `DESIGN-M1.md` §18.2 describes them. The template writes the milestone text, for example "8 of 10 correct! 🎉" (SPEC §6.2, item 7).

The page opens with the newest answered turns. When the learner scrolls to the top of the chat, the page asks for the turns before the oldest turn on the page (SPEC §8). A history turn shows its saved "why?" reason, if any. A "why?" button on an old feedback works in the same way as on the newest feedback.

### 2.7 Errors

| Error | Response |
|---|---|
| `NotFound` | 404, with a short message |
| `Rejected` (empty or too long answer, "why?" not allowed) | 400, with the message next to the card |
| `TutorUnavailable` (the why call failed) | A short message in place of the reason. The learner can tap "why?" again. |
| A request that does not reach the server | The page shows a message with a "try again" button. |

A failed check call or question call is not an error for the page. `Practice` already returns an unchecked answer or a safe question (ARCHITECTURE §3).

### 2.8 Safety of the page

1. Jinja2 escapes all text. The learner's answer and the tutor text are data, never HTML.
2. The server listens on `127.0.0.1` only.
3. M3 has no sign-in and no cookies, so it has no session and no CSRF token. M4 adds them with the sign-in.

## 3. Alternatives considered

| Decision | Options not used | Reason |
|---|---|---|
| Page approach | A single-page app (React, Svelte, or Vue) with a JSON API | It adds a second language, a Node toolchain, and more JavaScript on slow phones. It also keeps a second copy of the app state. ADR 0012. |
| Server framework | Django | Its ORM and migrations do not agree with ADR 0003. ADR 0012. |
| Server framework | Litestar, or Starlette alone | Both work. FastAPI has a larger community and uses Pydantic, as the code does now. ADR 0012. |
| htmx version | htmx 2 | htmx 4 is the current major version. New code on htmx 4 needs no upgrade later. |
| Hosting | Fly.io, Render, Railway, Cloud Run | Not needed. The developer tests on the local machine only. |
| Speed | Measure evaluation 11 in M3 | M3 builds the page first. M6 measures the speed of the finished pages. |
| Feedback, then the next card | One streamed response (server-sent events) with the feedback and then the card | It needs a stream that stays open for up to 16 s on a slow network, and more code in the server and the page. Two short requests use the existing methods, and a reload recovers from a lost request. |
| The learner in M3 | A cookie with a new learner for each browser | It is a small sign-in system that M4 replaces. One test learner from the settings is enough for local tests. |
| One open turn | A unique index on the open turn of a learner | The lock of `DESIGN-M1.md` §18.2 lets the second request return the first turn with no error. The index stops the second save with an error that the code must catch. Both keep ARCHITECTURE §6, rule 3. |
| History pages | Offset and limit | Turn `seq` already orders the turns. A page that starts before a `seq` does not change when a new turn is added. |

## 4. Data model

No new table and no new column. The rules of section 2.5 use the existing `turns` columns.

New types in `schemas.py`, as in `DESIGN-M1.md` §18.2:

- `Feedback.milestone`: `(correct, 10)` after every 10 answers, otherwise null.
- `HistoryTurn`: one answered turn, with its question card, answer, feedback, and "why?" reason.

New setting: `TEST_LEARNER_ID`, the learner of section 2.2. `.env.example` gets it.

## 5. Project layout

| File | Change |
|---|---|
| `src/german_practice/web/` (new) | The FastAPI app, the routes, and the learner function of section 2.2 |
| `src/german_practice/web/templates/` (new) | The page and the fragments: card, feedback, reason, history |
| `src/german_practice/web/static/` (new) | The pinned htmx file and the CSS |
| `practice.py`, `db.py` | The rules of section 2.5, `get_history`, and the milestone |
| `schemas.py` | `Feedback.milestone` and `HistoryTurn` |
| `config.py` | `TEST_LEARNER_ID` |
| `pyproject.toml` | FastAPI, Uvicorn, and Jinja2 in the dependencies. Playwright in a dev group. A script that starts the server. |
| `tests/` | The tests of section 7 |

## 6. Risks

| Risk | How we see it | What we do |
|---|---|---|
| The pages are slow on a slow network, and M3 does not measure it. | The evaluation 11 medians in M6 are above the SPEC §11 targets. | Keep the pages small in M3: no JavaScript other than htmx, and no large files. Change the pages when the measurement shows a problem. |
| htmx 4 is new and has fewer examples than htmx 2. | A feature does not work as the documents say. | Pin the version. If a blocking problem stays, use htmx 2. |
| A template shows the accepted answers of an open turn. | A route test finds an accepted answer in the HTML. | The templates get only the types of section 2.3. The test fails the build. |
| A double tap saves two answers or makes two open turns. | The tests of section 7, item 2, fail. | The rules of section 2.5. |

## 7. Tests

The tests use the test Postgres database and a stub tutor, as the `Practice` tests do now. They make no AI calls.

1. **Route tests** with the FastAPI test client: each route of section 2.3 returns the correct fragment and status, also for each error of section 2.7. No response contains an accepted answer of an open turn. A learner answer with HTML in it shows as text.
2. **Requests at the same time** in `Practice`: two sends of the same answer at the same time save one result. Two `next_question` calls at the same time make one open turn.
3. **Milestone and history** in `Practice`, as `DESIGN-M1.md` §18.2 lists them.
4. **Browser tests** with Playwright and the stub tutor: open the page, answer, see the feedback and the next card, tap "why?", tap "I don't know", reload between the feedback and the next card, and load older turns.

## 8. Done criteria for M3

1. The developer plays 20 or more turns on the chat page on the local machine. The turns are saved in the turn log.
2. The page shows all parts of SPEC §6 and §8 that are in scope: the card, the umlaut buttons, "I don't know", the feedback, "why?", the milestone, and the older turns.
3. A double tap on "send" saves one answer.
4. All tests of section 7 pass.
5. `ARCHITECTURE.md` describes the system after M3.

## 9. Open design questions

None. Version 0.5 removed the only question: evaluation 11 is not in M3.
