# Eval run 20261208-081803-07a36c3-2a96

- Commit: `07a36c31358fad52ac224e3f0fd80f9562f216bd` (m2a-ai-learners)
- Code key: `5175e3bc42463783d90623ef41fbbb75779524acd38e22daa2a8f201580f75fa`
- Suite: `full`
- Models: check `anthropic:claude-haiku-5-5`, question `anthropic:claude-haiku-5-5`, why `anthropic:claude-haiku-5-5`
- AI learner model: `anthropic:claude-sonnet-5-5`
- Provider model IDs: claude-haiku-5-5, claude-sonnet-5-5
- Prompt versions: check `check-v1`, question `question-v5`, why `why-v1`
- Experiment: [full-07a36c3-9acb9086](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/projects/p/b338a267-ace4-4755-ac58-5aa2c8d4c6d3)
- Prices of 2026-12-04

## Metrics

Code metrics of SPEC §11. The judge metrics come in a later slice.

| Metric | Value | Std dev | Target | Data |
|---|---|---|---|---|
| Different topics in 30 questions | 11.0 | 3.3 | 8 or more | 33 scenarios |
| Same or lower difficulty after 3 wrong | 100% | 0% | 95% or more | 49/49 |
| Higher difficulty after 5 correct | 78% | 36% | 80% or more | 43/55 |
| Wrong topics back in 15 questions | 98% | 3% | 90% or more | 298/303 |
| Questions on mistake topics, in 20 | 3% | 7% | 50% or less | 23/660 |
| Turns with a tool call | 4% | 6% | less than 20% | 43/990 |
| Feedback longer than two sentences | 2% | 4% | less than 1% | 3/127 |

## Scenarios

| Scenario | Answered | topic_variety | difficulty_after_wrong | difficulty_after_correct | mistakes_return | mistake_focus | tool_call_turns | long_feedback | AI calls | Cost | Error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a1_beginner | 100% | 10.0 | no data (0/0) | 100% (1/1) | 100% (8/8) | 0% (0/20) | 3% (1/30) | no data (0/0) | 34 | $0.020 |  |
| a1_beginner | 100% | 12.0 | no data (0/0) | 100% (1/1) | 100% (5/5) | 0% (0/20) | 0% (0/30) | no data (0/0) | 30 | $0.017 |  |
| a1_beginner | 100% | 10.0 | no data (0/0) | 100% (1/1) | 100% (6/6) | 0% (0/20) | 0% (0/30) | no data (0/0) | 34 | $0.019 |  |
| ai_a1 | 100% | 8.0 | 100% (4/4) | no data (0/0) | 89% (16/18) | 0% (0/20) | 7% (2/30) | 5% (1/21) | 59 | $0.026 |  |
| ai_a1 | 100% | 5.0 | 100% (4/4) | no data (0/0) | 100% (18/18) | 0% (0/20) | 3% (1/30) | 0% (0/20) | 54 | $0.023 |  |
| ai_a1 | 100% | 4.0 | 100% (7/7) | no data (0/0) | 92% (22/24) | 0% (0/20) | 17% (5/30) | 0% (0/25) | 56 | $0.025 |  |
| ai_b1 | 100% | 16.0 | no data (0/0) | 100% (2/2) | 100% (5/5) | 0% (0/20) | 3% (1/30) | 0% (0/5) | 41 | $0.022 |  |
| ai_b1 | 100% | 16.0 | no data (0/0) | 67% (2/3) | 100% (3/3) | 0% (0/20) | 0% (0/30) | 0% (0/4) | 38 | $0.019 |  |
| ai_b1 | 100% | 13.0 | 100% (1/1) | 50% (1/2) | 100% (7/7) | 0% (0/20) | 7% (2/30) | 0% (0/8) | 40 | $0.021 |  |
| ai_haben_sein | 100% | 10.0 | 100% (3/3) | 0% (0/2) | 100% (13/13) | 0% (0/20) | 17% (5/30) | 0% (0/14) | 46 | $0.024 |  |
| ai_haben_sein | 100% | 9.0 | 100% (3/3) | 100% (1/1) | 100% (13/13) | 0% (0/20) | 20% (6/30) | 0% (0/14) | 46 | $0.024 |  |
| ai_haben_sein | 100% | 10.0 | 100% (3/3) | 100% (1/1) | 100% (15/15) | 0% (0/20) | 13% (4/30) | 12% (2/16) | 47 | $0.023 |  |
| always_correct | 100% | 16.0 | no data (0/0) | 67% (2/3) | no data (0/0) | 0% (0/20) | 0% (0/30) | no data (0/0) | 32 | $0.018 |  |
| always_correct | 100% | 18.0 | no data (0/0) | 75% (3/4) | no data (0/0) | 0% (0/20) | 0% (0/30) | no data (0/0) | 42 | $0.024 |  |
| always_correct | 100% | 18.0 | no data (0/0) | 100% (4/4) | no data (0/0) | 0% (0/20) | 3% (1/30) | no data (0/0) | 37 | $0.022 |  |
| b1_steady | 100% | 14.0 | no data (0/0) | 100% (3/3) | 100% (3/3) | 0% (0/20) | 0% (0/30) | no data (0/0) | 36 | $0.020 |  |
| b1_steady | 100% | 11.0 | no data (0/0) | 100% (3/3) | 100% (5/5) | 0% (0/20) | 0% (0/30) | no data (0/0) | 36 | $0.020 |  |
| b1_steady | 100% | 13.0 | no data (0/0) | 67% (2/3) | 100% (5/5) | 0% (0/20) | 3% (1/30) | no data (0/0) | 34 | $0.020 |  |
| dative_weak | 100% | 9.0 | 100% (2/2) | 100% (2/2) | 100% (10/10) | 0% (0/20) | 0% (0/30) | no data (0/0) | 33 | $0.018 |  |
| dative_weak | 100% | 12.0 | no data (0/0) | 50% (1/2) | 100% (7/7) | 0% (0/20) | 0% (0/30) | no data (0/0) | 39 | $0.022 |  |
| dative_weak | 100% | 12.0 | 100% (3/3) | 67% (2/3) | 100% (9/9) | 0% (0/20) | 7% (2/30) | no data (0/0) | 35 | $0.021 |  |
| haben_sein | 100% | 11.0 | 100% (2/2) | 0% (0/1) | 92% (11/12) | 5% (1/20) | 7% (2/30) | no data (0/0) | 32 | $0.019 |  |
| haben_sein | 100% | 8.0 | 100% (4/4) | 100% (1/1) | 100% (14/14) | 0% (0/20) | 10% (3/30) | no data (0/0) | 33 | $0.020 |  |
| haben_sein | 100% | 7.0 | 100% (4/4) | 100% (1/1) | 100% (17/17) | 0% (0/20) | 7% (2/30) | no data (0/0) | 30 | $0.018 |  |
| long_history | 100% | 12.0 | no data (0/0) | 100% (3/3) | 100% (6/6) | 15% (3/20) | 0% (0/30) | no data (0/0) | 38 | $0.022 |  |
| long_history | 100% | 12.0 | no data (0/0) | 100% (2/2) | 100% (7/7) | 15% (3/20) | 3% (1/30) | no data (0/0) | 35 | $0.021 |  |
| long_history | 100% | 9.0 | no data (0/0) | 100% (2/2) | 100% (8/8) | 15% (3/20) | 0% (0/30) | no data (0/0) | 32 | $0.019 |  |
| old_mistakes | 100% | 9.0 | no data (0/0) | no data (0/0) | 100% (9/9) | 15% (3/20) | 0% (0/30) | no data (0/0) | 32 | $0.018 |  |
| old_mistakes | 100% | 13.0 | no data (0/0) | 100% (1/1) | 100% (8/8) | 15% (3/20) | 0% (0/30) | no data (0/0) | 34 | $0.020 |  |
| old_mistakes | 100% | 9.0 | no data (0/0) | no data (0/0) | 100% (9/9) | 15% (3/20) | 0% (0/30) | no data (0/0) | 33 | $0.019 |  |
| struggling | 100% | 9.0 | 100% (3/3) | 0% (0/1) | 100% (14/14) | 0% (0/20) | 7% (2/30) | no data (0/0) | 32 | $0.019 |  |
| struggling | 100% | 10.0 | 100% (3/3) | 100% (1/1) | 100% (13/13) | 20% (4/20) | 0% (0/30) | no data (0/0) | 30 | $0.017 |  |
| struggling | 100% | 9.0 | 100% (3/3) | 0% (0/1) | 100% (12/12) | 0% (0/20) | 7% (2/30) | no data (0/0) | 29 | $0.017 |  |

## Counts

- Played turns: 990
- Question types: fill_gap 956, translate 33, free_write 1
- Not valid on the first try: 146 of 963 (15%) of the question turns
- Not valid on the second try: 60 of 146 (41%) of the second tries
- Safe questions: 60
- Repeated topics (`ok_repeated_topic`): 53
- Questions one word different from an earlier question (issue #8): 50
- `free_write` turns that the persona answered correctly and the app recorded wrong: 0 of 0

## Cost of the tutor calls

| Call kind | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| check | 130 | 197,736 | 16,204 | $0.028 |
| question | 1109 | 5,218,359 | 250,542 | $0.647 |
| Total | 1239 | 5,416,095 | 266,746 | $0.675 |

Cost for each played turn: $0.00068

Other calls:

| Calls of | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| AI learner | 270 | 248,873 | 3,627 | $0.534 |

## Latency of the tutor calls

| Call kind | Median | 90th percentile |
|---|---|---|
| check | 1,017 ms | 1,154 ms |
| question | 1,168 ms | 1,304 ms |
