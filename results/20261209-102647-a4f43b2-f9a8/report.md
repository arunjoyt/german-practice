# Eval run 20261209-102647-a4f43b2-f9a8

- Commit: `a4f43b287eda402121fafef633e23d22574981cf` (m2b-judge-runs)
- Code key: `f9c58f187431a57b67f7e0d8e0525ecd3e9e7a8d7284b06dabf0bbe77352c4b7`
- Suite: `ci`
- Models: check `anthropic:claude-haiku-5-5`, question `anthropic:claude-haiku-5-5`, why `anthropic:claude-haiku-5-5`
- Provider model IDs: claude-haiku-5-5
- Prompt versions: check `check-v1`, question `question-v5`, why `why-v1`
- Experiment: [ci-a4f43b2-d729f362](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/projects/p/62a4ceb9-d60d-4aea-be40-580f5d01792c)
- This run is a baseline on `8f1ec18`
- Baseline: run `20261208-093530-f0c08c2-6ffa` on `b1f2267`, experiment ci-f0c08c2-788b608c, [comparison](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/datasets/baaf960d-bc53-4d27-b2e4-3d54ca647d6f/compare?selectedSessions=a41c27c8-7570-4c3e-bcfa-c38d1b80e232,62a4ceb9-d60d-4aea-be40-580f5d01792c)
- Prices of 2026-12-04

## Metrics

The metrics of SPEC §11. A judge metric shows the state of its judge (DESIGN-M2b §2.6). The lesson and tool call judges do not score the runs yet.

| Metric | Value | Std dev | Target | Baseline | Difference | Data |
|---|---|---|---|---|---|---|
| Different topics in 30 questions | 12.5 | 3.6 | 8 or more | 10.9 | +1.6 | 8 scenarios |
| Same or lower difficulty after 3 wrong | 100% | 0% | 95% or more | 100% | +0.0 points | 6/6 |
| Higher difficulty after 5 correct | 85% | 16% | 80% or more | 100% | -15.4 points | 11/13 |
| Wrong topics back in 15 questions | 100% | 0% | 90% or more | 100% | +0.0 points | 57/57 |
| Questions on mistake topics, in 20 | 4% | 7% | 50% or less | 4% | -0.6 points | 6/160 |
| Turns with a tool call | 1% | 2% | less than 20% | 2% | -1.2 points | 2/240 |
| Feedback longer than two sentences | no data | no data | less than 1% | no data | no data | 0/0 |
| Tutor questions with a duplicate topic (judge: not tested) | 0% | 0% | less than 5% | no data | no data | 0/214 |

Worse than the baseline by more than the SPEC §11 margin. This does not block yet:

- ⚠ Higher difficulty after 5 correct: margin 5 points

- Duplicate topics judge: `not tested`, judge key `3912b4085f57`, no `test` check with this judge key

## Scenarios

| Scenario | Answered | topic_variety | difficulty_after_wrong | difficulty_after_correct | mistakes_return | mistake_focus | tool_call_turns | long_feedback | duplicate_topics | AI calls | Cost | Error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a1_beginner | 100% | 9.0 | no data (0/0) | 100% (1/1) | 100% (7/7) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/29) | 31 | $0.017 |  |
| always_correct | 100% | 19.0 | no data (0/0) | 100% (2/2) | no data (0/0) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/28) | 34 | $0.019 |  |
| b1_steady | 100% | 14.0 | no data (0/0) | 67% (2/3) | 100% (3/3) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/28) | 35 | $0.020 |  |
| dative_weak | 100% | 15.0 | 100% (1/1) | 100% (2/2) | 100% (9/9) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/23) | 36 | $0.020 |  |
| haben_sein | 100% | 13.0 | 100% (2/2) | 100% (1/1) | 100% (9/9) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/23) | 37 | $0.021 |  |
| long_history | 100% | 12.0 | no data (0/0) | 67% (2/3) | 100% (5/5) | 15% (3/20) | 3% (1/30) | no data (0/0) | 0% (0/26) | 38 | $0.023 |  |
| old_mistakes | 100% | 10.0 | no data (0/0) | no data (0/0) | 100% (9/9) | 15% (3/20) | 0% (0/30) | no data (0/0) | 0% (0/30) | 35 | $0.021 |  |
| struggling | 100% | 8.0 | 100% (3/3) | 100% (1/1) | 100% (15/15) | 0% (0/20) | 3% (1/30) | no data (0/0) | 0% (0/27) | 35 | $0.020 |  |

## Counts

- Played turns: 240
- Question types: fill_gap 225, translate 15, free_write 0
- Not valid on the first try: 47 of 234 (20%) of the question turns
- Not valid on the second try: 20 of 47 (43%) of the second tries
- Safe questions: 20
- Repeated topics (`ok_repeated_topic`): 8
- Questions one word different from an earlier question (issue #8): 7
- `free_write` turns that the persona answered correctly and the app recorded wrong: 0 of 0

## Cost of the tutor calls

| Call kind | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| question | 281 | 1,287,549 | 63,935 | $0.161 |
| Total | 281 | 1,287,549 | 63,935 | $0.161 |

Cost for each played turn: $0.00067

Other calls:

| Calls of | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| Duplicate topics judge | 8 | 5,895 | 155 | $0.013 |

## Latency of the tutor calls

| Call kind | Median | 90th percentile |
|---|---|---|
| question | 1,451 ms | 1,694 ms |
