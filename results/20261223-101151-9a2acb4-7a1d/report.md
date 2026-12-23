# Eval run 20261223-101151-9a2acb4-7a1d

- Commit: `9a2acb491917dce6a01e1308247c69eaf0d02106` (question-run)
- Code key: `5594743723e6de670bf547d904606506e1868ac4dde7ba5313e8877588b4ae6a`
- Suite: `quality`
- Size: 1 × 10 (learners × questions for each learner)
- Models: check `anthropic:claude-haiku-5-5`, question `anthropic:claude-sonnet-5-5`
- Provider model IDs: claude-sonnet-5-5
- Prompt versions: check `check-v3`, question `question-v12`
- Experiment: [quality-9a2acb4-b2797fc1](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/projects/p/a39972f3-4748-4afb-92b0-e02a1b0bf083)
- This run is a baseline on `cb7688a`
- Baseline: no baseline
- Prices of 2026-12-04

## Question quality

| Metric | Target | This run | Baseline | Difference |
|---|---|---|---|---|
| Questions that are not correct German | Less than 2% | 0 of 10 (0%) | no data | no data |
| Questions at A1 level | 90% or more | 10 of 10 (100%) | no data | no data |
| Questions whose English meaning matches | 95% or more | 10 of 10 (100%) | no data | no data |

Empty labels: 0. An empty label is not scored.

## Question check

Each question goes through the question check of the app. Only a question that passes the check is labeled.

| Questions | This run | Baseline |
|---|---|---|
| Pass the question check | 10 of 10 (100%) | no data |
| Fail the question check | 0 of 10 (0%) | no data |
| Late calls | 0 of 10 (0%) | no data |
| Failed calls | 0 of 10 (0%) | no data |

## Cost of the tutor calls

The cost is information, not a metric.

| Call kind | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| question | 10 | 9,550 | 747 | $0.027 |
| Total | 10 | 9,550 | 747 | $0.027 |
