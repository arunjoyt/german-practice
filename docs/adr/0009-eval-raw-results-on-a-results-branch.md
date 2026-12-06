---
status: proposed
date: 2026-12-06
---

# Eval inputs are in git, eval results are in LangSmith and on a results branch

## Context

The evals have inputs (scenarios, personas, labeled sets, judge prompts, SPEC §11 targets) and results (experiments and scores). The inputs need a review. The results need a UI for comparison, and they must stay available after the LangSmith retention ends.

ADR 0006 kept the raw results as CI workflow artifacts. The evals now run on the developer's machine (ADR 0010), so CI has no run folder to keep. Workflow artifacts also expire after 90 days.

## Decision

Git has the inputs and the rules of the evals. Each run copies them to LangSmith datasets, and LangSmith keeps one experiment for each run. Each run also writes its raw results to a run folder. `evals post` pushes the run folder to the `eval-results` branch. This branch is an orphan branch: it shares no commits with `main`. See `DESIGN-M2a.md` §6, §7.1, and §9.4.

## Consequences

A change to an input gets a review. The raw results do not depend on LangSmith or on its retention, and they have no time limit.

A run needs LangSmith. If LangSmith is not available, the run stops and shows the cause.

`evals post` pushes to `eval-results` directly, with no pull request. Each clone of the repo also gets the results, about 40 KB for each `ci` run.

## Alternatives considered

- **Datasets edited in LangSmith:** a change gets no review, and git does not show which inputs a run used.
- **Results in files only:** no comparison UI, and no link from a score to its trace.
- **Run folders on the developer's machine only:** a disk failure or a deleted folder loses the history.
- **A separate repo for the results:** the main repo stays smaller, but there is a second repo to manage.
- **A GitHub release for each baseline:** keeps only the baselines, not the pull request runs.
