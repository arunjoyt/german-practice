# German Practice

[![tests](https://github.com/arunjoyt/german-practice/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/arunjoyt/german-practice/actions/workflows/tests.yml)

German Practice is an AI tutor for German learners at level A1. The tutor asks one short gap question at a time, checks the answer, and brings back the questions that the learner got wrong.

- **Tutor:** an AI call writes each new question: an A1 sentence with one gap and its English meaning. The code checks each question. Fixed rules in the code bring back a wrong question, with no AI call.
- **Chat page:** a web page with Google sign-in, and a CLI.
- **Eval harness:** the harness asks the tutor for 90 questions. The report shows the questions that pass the question check and the cost, and compares the run with a baseline.
- **Observability:** each AI call writes a row with the model, the prompt version, the tokens, the latency, and the outcome. It also writes a LangSmith trace.

Stack: Python 3.12, FastAPI, LangChain, Anthropic (default model provider), PostgreSQL, LangSmith, and GitHub Actions.

<img src="docs/images/chat-page-mobile.png" alt="The chat page on a phone: two correct answers, then an open fill-the-gap card with the umlaut buttons" width="300">&nbsp;&nbsp;&nbsp;&nbsp;<img src="docs/images/chat-session.gif" alt="A session on the chat page: a correct translation, a wrong fill-the-gap answer with a separable verb, the feedback and the longer reason from &quot;why?&quot;, then a new question on the same topic and two correct answers" width="300">

## Status

This project is a work in progress. The tutor works as a chat page on a server for a small group of test learners, and as a CLI on the developer's computer.

| Milestone | Status | What it adds |
|---|---|---|
| M1, Tutor prototype | Done: tag `m1` (2026-12-02) ([DESIGN-M1](docs/DESIGN-M1.md)) | The tutor, the turn log, and the starter questions, in a CLI. |
| M2a, Eval harness | Done: tag `m2a` (2026-12-09) ([DESIGN-M2a](docs/DESIGN-M2a.md)) | Simulated learners, the code metrics, AI judges checked against labeled sets, and the cost and latency of each run. |
| M2b, Question evals | Done: tag `m2b` (2026-12-23) ([DESIGN-M2b](docs/DESIGN-M2b.md)) | A German teacher labels the questions of an eval run. The report shows three question metrics. |
| M2c, Answer checks, judges, and blocking | Not started | Answer checks, and AI judges that are tested against the teacher's labels. The eval check in CI starts to block a change. |
| M3, Chat page | Done: tag `m3` (2026-12-11) ([DESIGN-M3](docs/DESIGN-M3.md)) | A chat page for one test user. |
| M4, Sign-in | Done: tag `m4` (2026-12-11) ([DESIGN-M4](docs/DESIGN-M4.md)) | Google sign-in on the chat page. |
| M4b, Test launch | Done: tag `m4b` (2026-12-15) ([DESIGN-M4b](docs/DESIGN-M4b.md)) | The app on a server for a small group of test learners, with a daily question limit, a daily cost limit, and the privacy note. |
| M4c, Simpler practice | Done: tag `m4c` (2026-12-20) ([DESIGN-M4c](docs/DESIGN-M4c.md)) | Only A1 gap questions. Wrong questions come back by fixed rules. "Try again" when the tutor gives no question. |
| M5 and M6 | Not started | Accounts, and a beta with 50 test learners. |

## Quick start

1. Install Python 3.12, [uv](https://docs.astral.sh/uv/), and Docker.
2. Copy `.env.example` to `.env`, and set `ANTHROPIC_API_KEY`.
3. Start the database: `docker compose up -d db`.
4. Install the dependencies: `uv sync --extra anthropic`.
5. Start a session in the CLI: `uv run --env-file .env german-practice`.

The chat page also needs a Google OAuth client. To see the chat page with no Google client and no AI calls, use the stub server. `docs/RUNBOOK.md` has the steps for both, and the troubleshooting.

## What works now

### Tutor (M1, M4c)

- The tutor asks one A1 gap question at a time, with the English meaning of the sentence, and checks the answer. An exact match needs no AI call.
- An AI call writes each new question. The call gets the learner's recent sentences, so that it does not repeat a question. It gets no learner answers.
- The code checks each question from the AI. If a question is not valid or is late, the page shows "Try again".
- A wrong question comes back 3 turns later, and an open mistake comes back every 5th question. These rules need no AI call.
- If the check call fails, the answer is "unchecked", not wrong.
- A setting selects the model for each AI call. Anthropic is the default. OpenAI and Google are optional installs.

### Eval harness (M2a, M2b)

- `python -m evals run` asks the tutor for questions: 1 learner with 10 questions by default. Each question call gets the learner's earlier sentences. The run writes a labeling sheet for a German teacher, and a report with the three question metrics and the cost.
- Each run is a LangSmith experiment. A labeled run can be a baseline, and the report compares a run with its baseline.
- On a pull request, CI checks that the eval report is for the current code. The check does not block a merge.
- `python -m evals judge-check` compares AI judges with labeled sets. M4c removed the old judges. M2c adds new judges.

### Chat page (M3)

- The page shows the question card, the umlaut buttons, "I don't know", and the feedback. A wrong answer shows "Correct answer:" and a reason.
- The page opens with the newest 20 answered turns. It loads older turns when the learner scrolls to the top.
- Two requests at the same time, for example a double tap on "send", save one answer.

### Sign-in (M4)

- A visitor sees only the Sign in page, with "Continue with Google".
- The first Google sign-in makes a learner. A later sign-in opens the same learner. The app gets only the Google account ID, not the name or the email address.
- "Log out" on the chat page makes the browser a visitor again.

### Test launch (M4b)

- The app runs as one container with PostgreSQL. A `v*` tag makes CI test and publish the container image. The repository names no host.
- Each learner can answer a fixed number of questions a day. When the AI cost of the day reaches a limit, or a learner has too many failed question calls, practice stops until the next day. The page shows when the learner can continue.
- The Sign in page shows the privacy note.
- The chat page shows the learner ID under "Your ID", for problem reports and deletion requests.

### Known problems

- Some questions from the AI are not valid. The learner then taps "Try again". The eval report shows how many questions fail the question check.
- New learners get similar first questions.
- Open bugs, for example [#8](https://github.com/arunjoyt/german-practice/issues/8).

Each fix gets a measured before and after against the baselines ([ADR 0008](docs/adr/0008-tutor-changes-after-the-harness.md)).

## Eval results

### Question quality (M2b)

The baseline on `main` at commit `cb7688a` (2026-12-23): 1 learner with 10 questions. The tutor uses `claude-sonnet-5-5` for the questions. A German teacher labeled each question.

| Metric (SPEC §11) | Target | Result |
|---|---|---|
| Questions that are not correct German | less than 2% | 0 of 10 |
| Questions at A1 level | 90% or more | 10 of 10 |
| Questions whose English meaning matches | 95% or more | 10 of 10 |

The run is small. It shows that there is no clear problem, but it does not show that a target is met. The 10 questions cost $0.027.

The full report is on the `eval-results` branch: [report](https://github.com/arunjoyt/german-practice/blob/eval-results/results/20261223-101151-9a2acb4-7a1d/report.md).

### Older results (M4b)

These results are for the M4b code. M4c and M2b removed these metrics.

The baselines on `main` at commit `4e9eb42` (2026-12-15). The tutor uses `claude-haiku-5-5` for all its AI calls.

- **`scripted` suite:** 8 scripted learners, 240 turns.
- **`ai` suite:** 3 AI learners (`claude-sonnet-5-5`), each played 3 times, 270 turns.

| Metric (SPEC §11) | Target | `scripted` | `ai` |
|---|---|---|---|
| Different topics in 30 questions | 8 or more | 10.8 | 10.7 |
| Same or lower difficulty after 3 wrong | 95% or more | 100% | 100% |
| Higher difficulty after 5 correct | 80% or more | **54%** | **69%** |
| Wrong topics back in 15 questions | 90% or more | 100% | 99% |
| Questions on mistake topics, in 20 | 50% or less | 6% | 1% |
| Turns with a tool call | less than 20% | 4% | 6% |
| Feedback longer than two sentences | less than 1% | no data | 0% |
| Questions with a duplicate topic (AI judge) | less than 5% | 1% | 0% |

| Tutor calls | `scripted` | `ai` |
|---|---|---|
| Cost for each turn | $0.00065 | $0.00075 |
| Question call latency, median / 90th percentile | 1.2 s / 1.4 s | 1.2 s / 1.4 s |

The duplicate topics judge agrees with its labeled test set in 90% of the cases (95% interval 72% to 100%). A wrong answer of a `scripted` learner is "I don't know", which gets no feedback reason, so that suite has no feedback length data.

The full reports are on the `eval-results` branch: [`scripted`](https://github.com/arunjoyt/german-practice/blob/eval-results/results/20261215-110456-4e9eb42-9a14/report.md) and [`ai`](https://github.com/arunjoyt/german-practice/blob/eval-results/results/20261215-111114-4e9eb42-86ac/report.md).

## Where to start reading

1. [docs/adr/](docs/adr/): the main decisions and their reasons.
2. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): the modules, the AI calls, and the data model.
3. [`src/german_practice/practice.py`](src/german_practice/practice.py): the entry point for each turn.
4. [`src/german_practice/llm.py`](src/german_practice/llm.py): the models and the AI calls. LangChain code is only in this module and `usage.py` ([ADR 0011](docs/adr/0011-langchain-only-in-three-modules.md)).
5. [docs/DESIGN-M2a.md](docs/DESIGN-M2a.md): the design of the eval harness.
6. [docs/DESIGN-M2b.md](docs/DESIGN-M2b.md): the design of the newest milestone, question evals.

## Documents

| Document | Contents |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | The product: users, goals, behavior, quality targets, and milestones. |
| [CONTEXT.md](CONTEXT.md) | The glossary of domain terms. |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | The system as it is now: modules, AI calls, data model, and the rules that the code keeps. |
| [docs/DESIGN-M1.md](docs/DESIGN-M1.md) | The technical design of M1, the tutor prototype. |
| [docs/DESIGN-M2a.md](docs/DESIGN-M2a.md) | The technical design of M2a, the eval harness. |
| [docs/DESIGN-M2b.md](docs/DESIGN-M2b.md) | The technical design of M2b, question evals. |
| [docs/DESIGN-M3.md](docs/DESIGN-M3.md) | The technical design of M3, the chat page. |
| [docs/DESIGN-M4.md](docs/DESIGN-M4.md) | The technical design of M4, Google sign-in. |
| [docs/DESIGN-M4b.md](docs/DESIGN-M4b.md) | The technical design of M4b, the test launch. |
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
