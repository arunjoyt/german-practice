# Eval run 20261220-110535-338847a-2bab

- Commit: `338847acfb8187ab0313ec5abdfb251f42465f11` (simpler-practice)
- Code key: `15a41bc9e955445ed55d8c9f0ada885ab7750417d3b32b109efce580fedeaeec`
- Suite: `scripted`
- Models: check `anthropic:claude-haiku-5-5`, question `anthropic:claude-haiku-5-5`
- Provider model IDs: claude-haiku-5-5
- Prompt versions: check `check-v2`, question `question-v6`
- Experiment: [scripted-338847a-a83fe80f](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/projects/p/a1f3b502-7857-4af0-b22b-98fb41345fdc)
- Baseline: run `20261215-110456-4e9eb42-9a14` on `4e9eb42`, experiment scripted-4e9eb42-3439961c, [comparison](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/datasets/baaf960d-bc53-4d27-b2e4-3d54ca647d6f/compare?selectedSessions=a6fabb01-7e2f-49a8-8843-f8dddf220900,a1f3b502-7857-4af0-b22b-98fb41345fdc)
- Prices of 2026-12-04

## Values

No target and no block (DESIGN-M4c §2.7). The app does not ask the tutor again, so each question call is one
request for a question. A mistake question that comes back makes no call.

| Value | This run | Baseline |
|---|---|---|
| Questions that are not valid | 2% | 18% |
| Question calls with no question ("Try again") | 2% | 18% |
| AI cost for each played turn | $0.00022 | $0.00043 |
| Median latency of a question call | 1,051 ms | 1,198 ms |

- Question calls: 100. Valid 98, not valid 2, late 0, failed 0.
- Mistake questions that came back: 22

## Scenarios

| Scenario | Answered | Mistake questions | Question calls | Not valid | AI calls | Cost | Error |
| --- | --- | --- | --- | --- | --- | --- | --- |
| dative_weak | 100% | 0 | 30 | 0 of 30 (0%) | 30 | $0.008 |  |
| haben_sein | 100% | 12 | 18 | 0 of 18 (0%) | 18 | $0.005 |  |
| steady | 100% | 0 | 32 | 2 of 32 (6%) | 32 | $0.009 |  |
| struggling | 100% | 10 | 20 | 0 of 20 (0%) | 20 | $0.005 |  |

## Cost of the tutor calls

| Call kind | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| question | 100 | 191,874 | 14,894 | $0.027 |
| Total | 100 | 191,874 | 14,894 | $0.027 |

Cost for each played turn: $0.00022

## Latency of the tutor calls

| Call kind | Median | 90th percentile |
|---|---|---|
| question | 1,051 ms | 1,199 ms |
