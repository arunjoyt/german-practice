# The eval baseline comes from the merge base

A pull request can start from an older commit of `main`. The newest baseline on `main` can then contain other merged changes, and the comparison mixes them with the change of the pull request. Thus the runner uses the newest baseline on the merge base of the run commit and `main`, or on an ancestor of the merge base. CI needs the full git history for this (`fetch-depth: 0`). See `DESIGN-M2a.md` §8.1.
