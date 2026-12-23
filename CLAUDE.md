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

Run these before a commit that changes code. A commit that changes only documents (for example, files in `docs/` or Markdown files) does not need them. CI runs the same checks (`.github/workflows/tests.yml`):

```sh
uv run ruff check src tests evals
uv run ruff format --check src tests evals
uv run pyright
uv run pytest
```

Without `--env-file .env`, pytest skips the smoke tests, which call the real API.

The pre-commit hook runs only ruff. Before a commit that changes code, run pyright and pytest too.

When a ruff `S` (security) rule gives a false positive in `src`, add `# noqa: <code> - <reason>` on that line. Do not add the rule to the ignore list in `pyproject.toml`: the rule must stay active for new code in `src`.

## Know if a run was done

Do not say that a run was done, or that it passed, from memory or from an old message. Find the record:

- Tests: each pytest run adds one line to `test-runs.jsonl`. The line has the commit, `dirty` (the working tree had changes), the arguments, and the counts. A line is a record of the current code only if `commit` is HEAD, `dirty` is false, and `args` select all tests. The `skipped` list gives the name and the reason of each skipped test.
- Smoke tests: they ran only if `tests/test_smoke.py` is not in the `skipped` list. Without `--env-file .env` they skip with the reason "needs ANTHROPIC_API_KEY". If the database is not available, they and the database tests skip with the reason "test database not available".
- Do not read the test result from `.pytest_cache`. It has no commit and can name tests that do not exist now.
- The ruff and pyright checks write no record. They cost nothing, so run them again.
- Pushed commits: use `gh run list` to see the CI result.
- Evals: each run writes `evals/results/<run-id>/run.json`. Compare its `commit` and `suite` with HEAD and the suite that you need. LangSmith also has the experiment.

`test-runs.jsonl` and `evals/results/` are on this computer only. A new clone or a cloud session does not have them.

## Commands that cost money

`python -m evals run` makes real AI calls. A run makes 10 question calls by default. `--learners` and `--questions` change the number. Ask before you start a run. To make a report again from old results, use `python -m evals report <run folder>`. It makes no AI call. See `docs/RUNBOOK.md`.

## Writing

Write documents, commit messages, and pull request descriptions in Simplified Technical English: short sentences, active voice, and one name for one thing.
