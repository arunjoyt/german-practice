---
status: proposed
date: 2026-12-11
---

# FastAPI with server-made HTML and htmx

## Context

M3 adds a chat page. Most users use a phone browser, and many have a slow or unstable network (SPEC §2). SPEC §11 sets speed targets for a slow phone network. The code is Python only. `App` already has two clients: `cli.py` and the evals. The turn log is the only record of the learner (ADR 0002). The app uses plain SQL with no ORM (ADR 0003).

## Decision

The web server is FastAPI. The server makes the HTML pages, and htmx updates parts of a page. The app is not a single-page app: the browser keeps no second copy of the app state. See `DESIGN-M3.md` §2.1.

## Consequences

The project has one language and no Node toolchain. The pages send little JavaScript to the phone.

Each page change needs a server request.

## Alternatives considered

- **A single-page app (React, Svelte, or Vue) with a JSON API:** it adds a second language, a Node toolchain, and more JavaScript on slow phones. It also keeps a second copy of the app state in the browser.
- **Django:** its ORM and migrations do not agree with ADR 0003.
- **Litestar, or Starlette alone:** both work. FastAPI has a larger community and uses Pydantic, as the code does now.
