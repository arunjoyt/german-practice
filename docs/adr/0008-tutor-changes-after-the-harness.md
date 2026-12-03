# Tutor changes come after the eval harness, not with it

M2a builds the eval harness. It does not change the tutor for the issues that the harness measures (#6, #8, #9, #11). A new harness is not yet tested. If the harness and a tutor change come together, an error in one can hide an error in the other. After M2a, each tutor change gets its own pull request, and `evals.yml` compares it with the baseline. See `DESIGN-M2a.md` §15.1.
