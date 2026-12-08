# Eval run 20261208-093530-f0c08c2-6ffa

- Commit: `f0c08c29d18fb8880e61127afeefd019b03864b9` (m2a-baselines)
- Code key: `8914f7b2fa914a03fbce5220e3189488d37f7688b8b048543ba889913fdcd25b`
- Suite: `ci`
- Models: check `anthropic:claude-haiku-5-5`, question `anthropic:claude-haiku-5-5`, why `anthropic:claude-haiku-5-5`
- Provider model IDs: claude-haiku-5-5
- Prompt versions: check `check-v1`, question `question-v5`, why `why-v1`
- Experiment: [ci-f0c08c2-788b608c](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/projects/p/a41c27c8-7570-4c3e-bcfa-c38d1b80e232)
- This run is a baseline on `b1f2267`
- Baseline: no baseline
- Prices of 2026-12-04

## Metrics

Code metrics of SPEC §11. The judge metrics come in a later slice.

| Metric | Value | Std dev | Target | Baseline | Difference | Data |
|---|---|---|---|---|---|---|
| Different topics in 30 questions | 10.9 | 1.8 | 8 or more | no data | no data | 8 scenarios |
| Same or lower difficulty after 3 wrong | 100% | 0% | 95% or more | no data | no data | 8/8 |
| Higher difficulty after 5 correct | 100% | 0% | 80% or more | no data | no data | 12/12 |
| Wrong topics back in 15 questions | 100% | 0% | 90% or more | no data | no data | 60/60 |
| Questions on mistake topics, in 20 | 4% | 7% | 50% or less | no data | no data | 7/160 |
| Turns with a tool call | 2% | 3% | less than 20% | no data | no data | 5/240 |
| Feedback longer than two sentences | no data | no data | less than 1% | no data | no data | 0/0 |

## Scenarios

| Scenario | Answered | topic_variety | difficulty_after_wrong | difficulty_after_correct | mistakes_return | mistake_focus | tool_call_turns | long_feedback | AI calls | Cost | Error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a1_beginner | 100% | 11.0 | 100% (1/1) | 100% (2/2) | 100% (7/7) | 0% (0/20) | 0% (0/30) | no data (0/0) | 35 | $0.020 |  |
| always_correct | 100% | 14.0 | no data (0/0) | 100% (2/2) | no data (0/0) | 0% (0/20) | 0% (0/30) | no data (0/0) | 31 | $0.017 |  |
| b1_steady | 100% | 13.0 | no data (0/0) | 100% (2/2) | 100% (4/4) | 0% (0/20) | 0% (0/30) | no data (0/0) | 35 | $0.020 |  |
| dative_weak | 100% | 10.0 | 100% (1/1) | 100% (1/1) | 100% (9/9) | 0% (0/20) | 7% (2/30) | no data (0/0) | 33 | $0.020 |  |
| haben_sein | 100% | 9.0 | 100% (3/3) | 100% (1/1) | 100% (13/13) | 0% (0/20) | 3% (1/30) | no data (0/0) | 32 | $0.018 |  |
| long_history | 100% | 9.0 | no data (0/0) | 100% (3/3) | 100% (7/7) | 15% (3/20) | 0% (0/30) | no data (0/0) | 43 | $0.025 |  |
| old_mistakes | 100% | 10.0 | no data (0/0) | no data (0/0) | 100% (8/8) | 15% (3/20) | 0% (0/30) | no data (0/0) | 34 | $0.020 |  |
| struggling | 100% | 11.0 | 100% (3/3) | 100% (1/1) | 100% (12/12) | 5% (1/20) | 7% (2/30) | no data (0/0) | 31 | $0.018 |  |

## Counts

- Played turns: 240
- Question types: fill_gap 232, translate 8, free_write 0
- Not valid on the first try: 40 of 234 (17%) of the question turns
- Not valid on the second try: 15 of 40 (38%) of the second tries
- Safe questions: 15
- Repeated topics (`ok_repeated_topic`): 16
- Questions one word different from an earlier question (issue #8): 8
- `free_write` turns that the persona answered correctly and the app recorded wrong: 0 of 0

## Cost of the tutor calls

| Call kind | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| question | 274 | 1,270,372 | 61,445 | $0.158 |
| Total | 274 | 1,270,372 | 61,445 | $0.158 |

Cost for each played turn: $0.00066

## Latency of the tutor calls

| Call kind | Median | 90th percentile |
|---|---|---|
| question | 1,174 ms | 1,289 ms |
