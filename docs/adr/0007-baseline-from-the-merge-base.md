---
status: accepted
date: 2026-12-03
---

# The eval baseline comes from the merge base

## Context

A pull request can start from an older commit of `main`. The newest baseline on `main` can then contain other merged changes, and the comparison mixes them with the change of the pull request.

## Decision

The runner uses the newest baseline on the merge base of the run commit and `main`, or on an ancestor of the merge base. See `DESIGN-M2a.md` §8.1.

## Consequences

CI needs the full git history for this (`fetch-depth: 0`). A pull request on an old merge base gets an old baseline, or no baseline.

## Alternatives considered

- **The newest baseline on `main`:** the comparison mixes other merged changes with the change of the pull request.
- **A new baseline run on the merge base for each pull request:** gives an exact comparison, but doubles the cost and the time of each eval run.
