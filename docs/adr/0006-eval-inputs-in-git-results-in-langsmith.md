---
status: superseded by 0009
date: 2026-12-03
---

# Eval inputs are in git, eval results are in LangSmith

## Context

The evals have inputs (scenarios, personas, labeled sets, judge prompts, SPEC §11 targets) and results (experiments and scores). The inputs need a review. The results need a UI for comparison, and they must stay available after the LangSmith retention ends.

## Decision

Git has the inputs and the rules of the evals. Each run copies them to LangSmith datasets, and LangSmith keeps one experiment for each run. Each run also writes its raw results to files, and CI keeps them as workflow artifacts. See `DESIGN-M2a.md` §6 and §7.1.

## Consequences

A change to an input gets a review. The results do not depend only on LangSmith or on its retention.

A run needs LangSmith. If LangSmith is not available, the run stops and shows the cause.

## Alternatives considered

- **Datasets edited in LangSmith:** a change gets no review, and git does not show which inputs a run used.
- **Results in files only:** no comparison UI, and no link from a score to its trace.
