# Eval inputs are in git, eval results are in LangSmith

Git has the inputs and the rules of the evals: the scenarios, the personas, the labeled sets, the judge prompts, and the SPEC §11 targets. Each run copies them to LangSmith datasets, and LangSmith keeps one experiment for each run. Each run also writes its raw results to files, and CI keeps them as workflow artifacts. Thus a change to an input gets a review, and the results do not depend only on LangSmith or on its retention. See `DESIGN-M2a.md` §6 and §7.1.

## Consequences

A run needs LangSmith. If LangSmith is not available, the run stops and shows the cause.
