# German Practice

German Practice is an AI tutor for German learners at levels A1 to B2. The tutor asks one short question at a time, checks the answer, and chooses the next question from the learner's history.

The current version is a CLI. It has no UI yet.

## Documents

| Document | Contents |
|---|---|
| [docs/SPEC.md](docs/SPEC.md) | The product: users, goals, behavior, quality targets, and milestones. |
| [CONTEXT.md](CONTEXT.md) | The glossary of domain terms. |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | The system as it is now: modules, AI calls, data model, and the rules that the code keeps. |
| [docs/DESIGN-M1.md](docs/DESIGN-M1.md) | The technical design of M1, the tutor prototype. |
| [docs/DESIGN-M2a.md](docs/DESIGN-M2a.md) | The technical design of M2a, the eval harness. |
| [docs/RUNBOOK.md](docs/RUNBOOK.md) | How to set up, run, and test the CLI. |
| [docs/adr/](docs/adr/) | The architecture decision records (ADRs): one short file for each main decision. |

If a design document and `SPEC.md` do not agree, `SPEC.md` is correct.

## Quick start

1. Install Python 3.12, [uv](https://docs.astral.sh/uv/), and Docker.
2. Copy `.env.example` to `.env`, and set `ANTHROPIC_API_KEY`.
3. Start the database: `docker compose up -d db`.
4. Install the dependencies: `uv sync --extra anthropic`.
5. Start a session: `uv run --env-file .env german-practice`.

`docs/RUNBOOK.md` has the full steps and the troubleshooting.

## Checks

CI runs these checks on each pull request. Run them before you push:

```sh
uv run ruff check src tests
uv run ruff format --check src tests
uv run pyright
uv run --env-file .env pytest
```

## How we work

1. Each change goes to `main` through a pull request. Nobody pushes to `main` directly.
2. Each milestone has a design document before its code. The design gets a review in a pull request.
3. Each issue belongs to a milestone. A pull request refers to its issues, for example `Closes #12`.
4. Each finished milestone gets a git tag, for example `m1`.
5. From M2b, each design document starts from `docs/DESIGN-TEMPLATE.md` and has a target of about 3,500 words (see the template). A decision that is hard to reverse gets an ADR in `docs/adr/` (see `docs/adr/README.md`).
6. A design document describes the changes of one milestone. It does not change after its status is "Implemented". The pull request that sets this status also updates `docs/ARCHITECTURE.md`.
