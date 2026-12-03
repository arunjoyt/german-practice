---
status: accepted
date: 2026-12-03
---

# Tutor changes come after the eval harness, not with it

## Context

Issues #6, #8, #9, and #11 are tutor problems that the M2a harness measures. A new harness is not yet tested.

## Decision

M2a builds the eval harness. It does not change the tutor for these issues. After M2a, each tutor change gets its own pull request, and `evals.yml` compares it with the baseline. See `DESIGN-M2a.md` §15.1.

## Consequences

Known tutor problems stay until M2a is done. Each tutor fix then has a measured result.

## Alternatives considered

- **Fix the tutor during M2a:** if the harness and a tutor change come together, an error in one can hide an error in the other.
- **Fix the tutor before M2a:** the fixes then have no measurement.
