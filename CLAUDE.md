# CLAUDE.md

Instructions for AI coding agents in this repository.

## Read before you answer a question about process

The rules for how work is done are in these files. Read the file before you answer a question about process, documents, or decisions. Do not use git history as the rule. Older commits can follow a rule that changed later.

- `README.md`, section "How we work": pull requests, milestones, design documents, and tags.
- `docs/DESIGN-TEMPLATE.md`: the parts of a design document and its status values.
- `docs/adr/README.md`: when to write an ADR, and how to change one.

## Which document is correct

- `docs/SPEC.md` describes what the product does. If a design document and `SPEC.md` do not agree, `SPEC.md` is correct.
- A design document (`docs/DESIGN-M<n>.md`) is the plan for the changes of one milestone. Do not update it to match the code. It does not change after its status is "Implemented".
- `docs/ARCHITECTURE.md` describes the system as it is now. If it and the code do not agree, the code is correct. The pull request that sets a design to "Implemented" also updates `ARCHITECTURE.md`.
- When the code differs from the design, write the difference in the pull request description. The reviewer decides if the code changes.
- Do not change the decision of an `accepted` ADR. Write a new ADR that supersedes it.

## Checks

Run these before a commit. CI runs the same checks (`.github/workflows/tests.yml`):

```sh
uv run ruff check src tests evals
uv run ruff format --check src tests evals
uv run pyright
uv run pytest
```

Without `--env-file .env`, pytest skips the smoke tests, which call the real API.

## Commands that cost money

`python -m evals run` makes real AI calls. A `ci` run costs about $0.17 and takes about 8 minutes. Ask before you start a run. To make a report again from old results, use `python -m evals report <run folder>`. It makes no AI call. See `docs/RUNBOOK.md`.

## Writing

Write documents, commit messages, and pull request descriptions in Simplified Technical English: short sentences, active voice, and one name for one thing.
