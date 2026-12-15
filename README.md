# German Practice

[![tests](https://github.com/arunjoyt/german-practice/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/arunjoyt/german-practice/actions/workflows/tests.yml)

German Practice is an AI tutor for German learners at levels A1 to B2. The tutor asks one short question at a time, checks the answer, and chooses the next question from the learner's history.

- **Tutor:** an AI agent writes each question from the recent turns and the open mistake topics. The code checks each question, and a safe question replaces a question that is not valid.
- **Chat page:** a web page with Google sign-in, and a CLI.
- **Eval harness:** simulated learners play through the tutor. The report shows the code metrics, the cost, and the latency, and compares the run with a baseline. AI judges are checked against labeled sets.
- **Observability:** each AI call writes a row with the model, the prompt version, the tokens, the latency, and the outcome. It also writes a LangSmith trace.

Stack: Python 3.12, FastAPI, LangChain, Anthropic (default model provider), PostgreSQL, LangSmith, and GitHub Actions.

<img src="docs/images/chat-page-mobile.png" alt="The chat page on a phone: two correct answers, then an open fill-the-gap card with the umlaut buttons" width="300">

## Status

This project is a work in progress. The tutor works as a chat page on a server for a small group of test learners, and as a CLI on the developer's computer. M2b waits for a German teacher. The next milestone is M5.

| Milestone | Status | What it adds |
|---|---|---|
| M1, Tutor prototype | Done: tag `m1` (2026-12-02) ([DESIGN-M1](docs/DESIGN-M1.md)) | The tutor, the turn log, and the starter questions, in a CLI. |
| M2a, Eval harness | Done: tag `m2a` (2026-12-09) ([DESIGN-M2a](docs/DESIGN-M2a.md)) | Simulated learners, the code metrics, AI judges checked against labeled sets, and the cost and latency of each run. |
| M2b, Teacher labels and blocking | Waits for a German teacher ([#1](https://github.com/arunjoyt/german-practice/issues/1)) | Answer checks against teacher labels. The eval check in CI starts to block a change. |
| M3, Chat page | Done: tag `m3` (2026-12-11) ([DESIGN-M3](docs/DESIGN-M3.md)) | A chat page for one test user. |
| M4, Sign-in | Done: tag `m4` (2026-12-11) ([DESIGN-M4](docs/DESIGN-M4.md)) | Google sign-in on the chat page. |
| M4b, Test launch | Done: tag `m4b` (2026-12-15) ([DESIGN-M4b](docs/DESIGN-M4b.md)) | The app on a server for a small group of test learners, with a daily question limit, a daily cost limit, and the privacy note. |
| M5 and M6 | Not started | Accounts, and a beta with 50 test learners. |

## Quick start

1. Install Python 3.12, [uv](https://docs.astral.sh/uv/), and Docker.
2. Copy `.env.example` to `.env`, and set `ANTHROPIC_API_KEY`.
3. Start the database: `docker compose up -d db`.
4. Install the dependencies: `uv sync --extra anthropic`.
5. Start a session in the CLI: `uv run --env-file .env german-practice`.

The chat page also needs a Google OAuth client. To see the chat page with no Google client and no AI calls, use the stub server. `docs/RUNBOOK.md` has the steps for both, and the troubleshooting.

## What works now

### Tutor (M1)

- The tutor asks one question at a time and checks the answer. An exact match needs no AI call.
- An AI call writes the next question from the last 10 turns and the open mistake topics. It can call a tool to search older history.
- The code checks each question from the AI. If a question is not valid or is late, the tutor shows a safe question from the history or the starter set.
- If the check call fails, the answer is "unchecked", not wrong.
- A setting selects the model for each AI call. Anthropic is the default. OpenAI and Google are optional installs.

### Eval harness (M2a)

- `python -m evals run` plays scripted and AI learners through the tutor, and writes a report with the code metrics, the cost, and the latency.
- Each run is a LangSmith experiment. A run can be a baseline, and the report compares a run with its baseline.
- On a pull request, CI checks that the eval report is for the current code. The check does not block a merge.
- `python -m evals judge-check` compares each AI judge with its labeled set. The judges do not score the turns of a run yet.

### Chat page (M3)

- The page shows the question card, the umlaut buttons, "I don't know", the feedback, and "why?".
- After every 10 answers, the feedback shows a milestone, for example "8 of 10 correct! 🎉".
- The page opens with the newest 20 answered turns. It loads older turns when the learner scrolls to the top.
- Two requests at the same time, for example a double tap on "send", save one answer.

### Sign-in (M4)

- A visitor sees only the Sign in page, with "Continue with Google".
- The first Google sign-in makes a learner. A later sign-in opens the same learner. The app gets only the Google account ID, not the name or the email address.
- "Log out" on the chat page makes the browser a visitor again.

### Test launch (M4b)

- The app runs as one container with PostgreSQL. A `v*` tag makes CI test and publish the container image. The repository names no host.
- Each learner can answer a fixed number of questions a day. When the AI cost of the day reaches a limit, practice stops until the next day. The page shows when the learner can continue.
- The Sign in page shows the privacy note.
- The chat page shows the learner ID under "Your ID", for problem reports and deletion requests.

### Known problems

The open bugs, for example [#9](https://github.com/arunjoyt/german-practice/issues/9) and [#11](https://github.com/arunjoyt/german-practice/issues/11), have results from the first eval baseline. That baseline used the old `full` suite. New baselines use the `scripted` and `ai` suites. Each fix gets a measured before and after ([ADR 0008](docs/adr/0008-tutor-changes-after-the-harness.md)).

## Where to start reading

1. [docs/adr/](docs/adr/): the main decisions and their reasons.
2. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): the modules, the AI calls, and the data model.
3. [`src/german_practice/practice.py`](src/german_practice/practice.py): the entry point for each turn.
4. [`src/german_practice/llm.py`](src/german_practice/llm.py): the models and the question agent. LangChain code is only in this module, `tools.py`, and `usage.py` ([ADR 0011](docs/adr/0011-langchain-only-in-three-modules.md)).
5. [docs/DESIGN-M2a.md](docs/DESIGN-M2a.md): the design of the eval harness.
6. [docs/DESIGN-M4.md](docs/DESIGN-M4.md): the design of the newest milestone, Google sign-in.

## Documents

| Document | Contents |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | The product: users, goals, behavior, quality targets, and milestones. |
| [CONTEXT.md](CONTEXT.md) | The glossary of domain terms. |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | The system as it is now: modules, AI calls, data model, and the rules that the code keeps. |
| [docs/DESIGN-M1.md](docs/DESIGN-M1.md) | The technical design of M1, the tutor prototype. |
| [docs/DESIGN-M2a.md](docs/DESIGN-M2a.md) | The technical design of M2a, the eval harness. |
| [docs/DESIGN-M2b.md](docs/DESIGN-M2b.md) | The technical design of M2b, teacher labels and blocking (draft). |
| [docs/DESIGN-M3.md](docs/DESIGN-M3.md) | The technical design of M3, the chat page. |
| [docs/DESIGN-M4.md](docs/DESIGN-M4.md) | The technical design of M4, Google sign-in. |
| [docs/DESIGN-TEMPLATE.md](docs/DESIGN-TEMPLATE.md) | The template for a new design document. |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | How to set up and run the CLI, the chat page, the tests, and the evals. |
| [docs/adr/](docs/adr/) | The architecture decision records (ADRs): one short file for each main decision. |

If a design document and `SPEC.md` do not agree, `SPEC.md` is correct.

## Checks

CI runs these checks on each pull request. Run them before you push:

```sh
uv run ruff check src tests evals
uv run ruff format --check src tests evals
uv run pyright
uv run --env-file .env pytest
```

To see the lines that no test runs, add `--cov` to the pytest command. CI shows this report in the log of the "Tests" step.

To run ruff on the staged files before each commit, set up the Git hook once: `uv run pre-commit install`.

## How we work

1. Each change goes to `main` through a pull request. Nobody pushes to `main` directly.
2. Each milestone has a design document before its code. The design gets a review in a pull request.
3. Each issue belongs to a milestone. A pull request refers to its issues, for example `Closes #12`.
4. Each finished milestone gets a git tag, for example `m1`.
5. From M2b, each design document starts from `docs/DESIGN-TEMPLATE.md` and has a target of about 3,500 words (see the template). A decision that is hard to reverse gets an ADR in `docs/adr/` (see `docs/adr/README.md`).
6. A design document describes the changes of one milestone. It does not change after its status is "Implemented". The pull request that sets this status also updates `docs/ARCHITECTURE.md`.

## License

This project uses the MIT License. See [LICENSE](LICENSE).
