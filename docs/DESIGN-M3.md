# German Practice: M3 Technical Design (Chat page)

Status: Draft v0.1 (2026-12-11)

This document describes the changes that M3 makes. `ARCHITECTURE.md` describes the system as it is now. `SPEC.md` (v1.22) describes what the product does. If this document and `SPEC.md` do not agree, `SPEC.md` is correct.

Version 0.1 sets only the tech stack. Later versions add the scope, the interfaces, the data model, the tests, and the done criteria.

## 1. Tech stack

| Part | Choice |
|---|---|
| Web server | FastAPI on Uvicorn |
| Pages | HTML that the server makes with Jinja2 templates |
| Page updates | htmx 4, one pinned file in the repository |
| Style | One plain CSS file, with no build step |
| Browser JavaScript | Only htmx |
| Route tests | The FastAPI test client |
| Browser tests and evaluation 11 | Playwright for Python, with network throttling |

The web layer is a new client of `App`, in the same way as `cli.py` and the evals. The server keeps all state in Postgres. The turn log stays the only record of the learner (ADR 0002).

The developer runs and tests the server on the local machine only. M3 has no hosting.

ADR 0012 (to write) records the server framework and the page approach.

## 2. Alternatives considered

| Decision | Options not used | Reason |
|---|---|---|
| Page approach | A single-page app (React, Svelte, or Vue) with a JSON API | It adds a second language, a Node toolchain, and more JavaScript on slow phones. It also keeps a second copy of the state. ADR 0012. |
| Server framework | Django | Its ORM and migrations do not agree with ADR 0003. ADR 0012. |
| Server framework | Litestar, or Starlette alone | Both work. FastAPI has a larger community and uses Pydantic, as the code does now. ADR 0012. |
| Feedback and next card | One stream with Server-Sent Events or WebSockets | A stream is harder to resume on an unstable network and harder to test. Two plain requests are simpler. |
| htmx version | htmx 2 | htmx 4 is the current major version. New code on htmx 4 needs no upgrade later. |
| Hosting | Fly.io, Render, Railway, Cloud Run | Not needed. The developer tests on the local machine only. |

## 3. Risks

| Risk | How we see it | What we do |
|---|---|---|
| The pages are slow on a slow network. | Evaluation 11 medians are above the SPEC §11 targets. | Make the pages smaller first. Then consider a stream for the feedback and the next card. |
| htmx 4 is new and has fewer examples than htmx 2. | A feature does not work as the documents say. | Pin the version. If a blocking problem stays, use htmx 2. |
