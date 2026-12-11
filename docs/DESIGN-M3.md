# German Practice: M3 Technical Design (Chat page)

Status: Draft v0.2 (2026-12-11)

This document describes the changes that M3 makes. `ARCHITECTURE.md` describes the system as it is now. `SPEC.md` (v1.22) describes what the product does. If this document and `SPEC.md` do not agree, `SPEC.md` is correct.

Version 0.2 sets the scope and the tech stack. Later versions fill in the sections that say "Added in a later version."

## 1. Scope

M3 adds the chat page (SPEC §13, item 4).

In scope:

1. **Chat page:** as SPEC §6 and §8 describe it.
2. **One test learner:** the page has no sign-in.
3. **Requests at the same time:** two requests from the same learner give one result, for example after a double tap on "send".
4. **Speed:** measure evaluation 11 (SPEC §11).

Out of scope:

- The preview and sign-in. These come in M4.
- The settings page and accounts. These come in M5.
- Usage limits, the daily cost limit, the privacy note, and the live quality checks. These come in M6.
- Hosting and more than one learner. The developer tests on the local machine only.
- Changes to the tutor and to evaluations 1 to 9.

## 2. How it works

Section 2.1 sets the tech stack. Later versions add the rest of this section.

### 2.1 Tech stack

| Part | Choice |
|---|---|
| Web server | FastAPI on Uvicorn |
| Pages | HTML that the server makes with Jinja2 templates |
| Page updates | htmx 4, one pinned file in the repository |
| Style | Plain CSS, with no build step |
| Route tests | The FastAPI test client |
| Browser tests and evaluation 11 | Playwright for Python, with network throttling |

The web layer is a new client of `App`, in the same way as `cli.py` and the evals. The server keeps the app state in Postgres. The browser keeps no second copy of it. The turn log stays the only record of the learner (ADR 0002).

The developer runs and tests the server on the local machine only. M3 has no hosting.

[ADR 0012](adr/0012-fastapi-with-server-made-html-and-htmx.md) records the server framework and the page approach.

## 3. Alternatives considered

| Decision | Options not used | Reason |
|---|---|---|
| Page approach | A single-page app (React, Svelte, or Vue) with a JSON API | It adds a second language, a Node toolchain, and more JavaScript on slow phones. It also keeps a second copy of the app state. ADR 0012. |
| Server framework | Django | Its ORM and migrations do not agree with ADR 0003. ADR 0012. |
| Server framework | Litestar, or Starlette alone | Both work. FastAPI has a larger community and uses Pydantic, as the code does now. ADR 0012. |
| htmx version | htmx 2 | htmx 4 is the current major version. New code on htmx 4 needs no upgrade later. |
| Hosting | Fly.io, Render, Railway, Cloud Run | Not needed. The developer tests on the local machine only. |

## 4. Data model

Added in a later version.

## 5. Project layout

Added in a later version.

## 6. Risks

| Risk | How we see it | What we do |
|---|---|---|
| The pages are slow on a slow network. | Evaluation 11 medians are above the SPEC §11 targets. | Make the pages smaller. |
| htmx 4 is new and has fewer examples than htmx 2. | A feature does not work as the documents say. | Pin the version. If a blocking problem stays, use htmx 2. |

## 7. Tests

Added in a later version.

## 8. Done criteria for M3

Added in a later version.

## 9. Open design questions

1. **Evaluation 11:** SPEC §10, item 13, puts evaluation 11 in the automatic check. Does it join the check in M3? Does the measurement use real AI calls (cost) or a stub tutor (no cost, but not the real speed)?
