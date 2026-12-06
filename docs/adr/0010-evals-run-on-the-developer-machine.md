---
status: accepted
date: 2026-12-06
---

# The developer runs the evals, and CI checks the report

## Context

An eval run makes real AI calls. A `ci` run costs about $0.17 now, and about $1.55 with the judges (`DESIGN-M2a.md` Appendix A). If CI runs the evals on each push to a pull request, each push costs one run, and GitHub must keep the `ANTHROPIC_API_KEY`, `LANGSMITH_API_KEY`, and `OPENAI_API_KEY` secrets.

## Decision

The developer runs the evals on their own machine, and `evals post` posts the report on the pull request. The report has a code key: a hash of the git object IDs of the paths that the evals watch. `evals.yml` makes no AI call and uses no secrets. It fails when no report on the pull request has the code key of the head commit. The developer also makes the baselines on `main`. See `DESIGN-M2a.md` §9.

## Consequences

GitHub keeps no API keys. The developer decides when to spend tokens, and a pull request with many pushes needs only one run before review.

CI cannot prove that a report is real. It can only prove that the report is for the current code. The check accepts only comments from the owner or a collaborator of the repo.

Each change to a watched path needs a manual run before review, also after a merge of `main` into the branch. If the developer forgets a baseline, a pull request gets an older baseline or "no baseline".

ADR 0007 says that CI needs the full git history to find the merge base. That is no longer true: the runner on the developer's machine finds the merge base with `origin/main`, and `evals.yml` reads only the head commit. The decision of ADR 0007 does not change.

Before M2b makes the check block a change, decide if this is enough (`DESIGN-M2a.md` §16, item 11).

## Alternatives considered

- **Evals in CI with secrets in GitHub:** runs with no manual step, but each push costs a run, and GitHub keeps the keys.
- **A self-hosted runner on the developer's machine:** the keys stay local, but a pull request from a fork can run its code on that machine.
- **OIDC from GitHub to a cloud secret store:** GitHub keeps no keys, but it needs a cloud account and its setup.
