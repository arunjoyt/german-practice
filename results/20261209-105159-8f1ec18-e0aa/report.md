# Eval run 20261209-105159-8f1ec18-e0aa

- Commit: `8f1ec1847b9b83e3c778957fb39e06a0fb347c6f` (main)
- Code key: `f9c58f187431a57b67f7e0d8e0525ecd3e9e7a8d7284b06dabf0bbe77352c4b7`
- Suite: `full`
- Models: check `anthropic:claude-haiku-5-5`, question `anthropic:claude-haiku-5-5`, why `anthropic:claude-haiku-5-5`
- AI learner model: `anthropic:claude-sonnet-5-5`
- Provider model IDs: claude-haiku-5-5, claude-sonnet-5-5
- Prompt versions: check `check-v1`, question `question-v5`, why `why-v1`
- Experiment: [full-8f1ec18-2036bb37](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/projects/p/1b67fbd4-dfa6-4a3c-b85c-9d7512893b2e)
- This run is a baseline on `8f1ec18`
- Baseline: run `20261208-081803-07a36c3-2a96` on `1ca25cc`, experiment full-07a36c3-9acb9086, [comparison](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/datasets/baaf960d-bc53-4d27-b2e4-3d54ca647d6f/compare?selectedSessions=b338a267-ace4-4755-ac58-5aa2c8d4c6d3,1b67fbd4-dfa6-4a3c-b85c-9d7512893b2e)
- Prices of 2026-12-04

## Metrics

The metrics of SPEC §11. A judge metric shows the state of its judge (DESIGN-M2b §2.6). The lesson and tool call judges do not score the runs yet.

| Metric | Value | Std dev | Target | Baseline | Difference | Data |
|---|---|---|---|---|---|---|
| Different topics in 30 questions | 11.7 | 3.0 | 8 or more | 11.0 | +0.7 | 33 scenarios |
| Same or lower difficulty after 3 wrong | 100% | 0% | 95% or more | 100% | +0.0 points | 49/49 |
| Higher difficulty after 5 correct | 90% | 20% | 80% or more | 78% | +11.8 points | 45/50 |
| Wrong topics back in 15 questions | 97% | 7% | 90% or more | 98% | -1.8 points | 281/291 |
| Questions on mistake topics, in 20 | 3% | 6% | 50% or less | 3% | +0.0 points | 23/660 |
| Turns with a tool call | 2% | 4% | less than 20% | 4% | -2.5 points | 18/990 |
| Feedback longer than two sentences | 0% | 0% | less than 1% | 0% | +0.0 points | 0/124 |
| Tutor questions with a duplicate topic (judge: tested, small set) | 1% | 4% | less than 5% | no data | no data | 10/886 |

- Duplicate topics judge: `tested, small set`, judge key `3912b4085f57`, test agreement 90% (95% interval 72% to 100%), check judge-duplicate_topics-test-953d11b3

## Scenarios

| Scenario | Answered | topic_variety | difficulty_after_wrong | difficulty_after_correct | mistakes_return | mistake_focus | tool_call_turns | long_feedback | duplicate_topics | AI calls | Cost | Error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a1_beginner | 100% | 11.0 | no data (0/0) | 100% (1/1) | 100% (8/8) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/28) | 32 | $0.018 |  |
| a1_beginner | 100% | 11.0 | no data (0/0) | 100% (1/1) | 100% (6/6) | 0% (0/20) | 0% (0/30) | no data (0/0) | 7% (2/28) | 33 | $0.018 |  |
| a1_beginner | 100% | 14.0 | no data (0/0) | 100% (2/2) | 100% (7/7) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/24) | 37 | $0.021 |  |
| ai_a1 | 100% | 5.0 | 100% (4/4) | no data (0/0) | 100% (18/18) | 0% (0/20) | 3% (1/30) | 0% (0/18) | 0% (0/29) | 51 | $0.023 |  |
| ai_a1 | 100% | 9.0 | 100% (6/6) | no data (0/0) | 90% (19/21) | 0% (0/20) | 0% (0/30) | 0% (0/23) | 0% (0/24) | 59 | $0.025 |  |
| ai_a1 | 100% | 4.0 | 100% (6/6) | no data (0/0) | 100% (21/21) | 0% (0/20) | 10% (3/30) | 0% (0/24) | 0% (0/29) | 59 | $0.026 |  |
| ai_b1 | 100% | 16.0 | no data (0/0) | 100% (2/2) | 100% (1/1) | 0% (0/20) | 0% (0/30) | 0% (0/1) | 0% (0/27) | 38 | $0.021 |  |
| ai_b1 | 100% | 15.0 | no data (0/0) | 100% (2/2) | 100% (3/3) | 0% (0/20) | 0% (0/30) | 0% (0/3) | 0% (0/29) | 37 | $0.020 |  |
| ai_b1 | 100% | 13.0 | no data (0/0) | 100% (2/2) | 100% (3/3) | 0% (0/20) | 0% (0/30) | 0% (0/4) | 0% (0/27) | 40 | $0.021 |  |
| ai_haben_sein | 100% | 11.0 | 100% (2/2) | 100% (1/1) | 100% (14/14) | 0% (0/20) | 0% (0/30) | 0% (0/15) | 0% (0/27) | 48 | $0.022 |  |
| ai_haben_sein | 100% | 10.0 | 100% (3/3) | 100% (1/1) | 100% (14/14) | 0% (0/20) | 7% (2/30) | 0% (0/15) | 0% (0/29) | 48 | $0.023 |  |
| ai_haben_sein | 100% | 9.0 | 100% (6/6) | 100% (1/1) | 100% (20/20) | 0% (0/20) | 17% (5/30) | 0% (0/21) | 0% (0/29) | 51 | $0.025 |  |
| always_correct | 100% | 17.0 | no data (0/0) | 100% (2/2) | no data (0/0) | 0% (0/20) | 0% (0/30) | no data (0/0) | 19% (5/27) | 35 | $0.020 |  |
| always_correct | 100% | 15.0 | no data (0/0) | 50% (1/2) | no data (0/0) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/27) | 36 | $0.020 |  |
| always_correct | 100% | 16.0 | no data (0/0) | 100% (2/2) | no data (0/0) | 0% (0/20) | 0% (0/30) | no data (0/0) | 4% (1/23) | 39 | $0.022 |  |
| b1_steady | 100% | 14.0 | no data (0/0) | 50% (1/2) | 100% (5/5) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/28) | 34 | $0.019 |  |
| b1_steady | 100% | 15.0 | no data (0/0) | 100% (3/3) | 100% (3/3) | 0% (0/20) | 0% (0/30) | no data (0/0) | 4% (1/28) | 37 | $0.021 |  |
| b1_steady | 100% | 14.0 | no data (0/0) | 100% (2/2) | 100% (4/4) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/27) | 33 | $0.019 |  |
| dative_weak | 100% | 14.0 | 100% (1/1) | 100% (2/2) | 100% (8/8) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/24) | 37 | $0.021 |  |
| dative_weak | 100% | 11.0 | 100% (1/1) | 100% (2/2) | 100% (8/8) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/29) | 33 | $0.018 |  |
| dative_weak | 100% | 12.0 | 100% (1/1) | 50% (1/2) | 100% (8/8) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/27) | 33 | $0.019 |  |
| haben_sein | 100% | 9.0 | 100% (5/5) | 100% (1/1) | 100% (17/17) | 0% (0/20) | 7% (2/30) | no data (0/0) | 0% (0/29) | 32 | $0.019 |  |
| haben_sein | 100% | 10.0 | 100% (3/3) | 100% (1/1) | 100% (12/12) | 0% (0/20) | 3% (1/30) | no data (0/0) | 0% (0/29) | 29 | $0.017 |  |
| haben_sein | 100% | 12.0 | 100% (2/2) | 100% (1/1) | 93% (13/14) | 0% (0/20) | 0% (0/30) | no data (0/0) | 4% (1/28) | 31 | $0.017 |  |
| long_history | 100% | 10.0 | no data (0/0) | 100% (4/4) | 100% (5/5) | 15% (3/20) | 0% (0/30) | no data (0/0) | 0% (0/27) | 38 | $0.022 |  |
| long_history | 100% | 13.0 | no data (0/0) | 100% (3/3) | 100% (5/5) | 15% (3/20) | 0% (0/30) | no data (0/0) | 0% (0/25) | 39 | $0.023 |  |
| long_history | 100% | 9.0 | no data (0/0) | 100% (2/2) | 100% (6/6) | 15% (3/20) | 0% (0/30) | no data (0/0) | 0% (0/25) | 36 | $0.022 |  |
| old_mistakes | 100% | 9.0 | no data (0/0) | no data (0/0) | 100% (9/9) | 15% (3/20) | 0% (0/30) | no data (0/0) | 0% (0/29) | 37 | $0.022 |  |
| old_mistakes | 100% | 10.0 | no data (0/0) | 100% (1/1) | 100% (7/7) | 15% (3/20) | 3% (1/30) | no data (0/0) | 0% (0/30) | 33 | $0.020 |  |
| old_mistakes | 100% | 12.0 | no data (0/0) | no data (0/0) | 100% (7/7) | 15% (3/20) | 3% (1/30) | no data (0/0) | 0% (0/25) | 38 | $0.023 |  |
| struggling | 100% | 11.0 | 100% (3/3) | 50% (1/2) | 92% (12/13) | 15% (3/20) | 0% (0/30) | no data (0/0) | 0% (0/24) | 37 | $0.021 |  |
| struggling | 100% | 13.0 | 100% (3/3) | 100% (1/1) | 75% (9/12) | 5% (1/20) | 3% (1/30) | no data (0/0) | 0% (0/20) | 39 | $0.022 |  |
| struggling | 100% | 12.0 | 100% (3/3) | 50% (1/2) | 75% (9/12) | 5% (1/20) | 3% (1/30) | no data (0/0) | 0% (0/25) | 35 | $0.020 |  |

## Counts

- Played turns: 990
- Question types: fill_gap 946, translate 44, free_write 0
- Not valid on the first try: 184 of 963 (19%) of the question turns
- Not valid on the second try: 76 of 184 (41%) of the second tries
- Safe questions: 77
- Repeated topics (`ok_repeated_topic`): 31
- Questions one word different from an earlier question (issue #8): 40
- `free_write` turns that the persona answered correctly and the app recorded wrong: 0 of 0

## Cost of the tutor calls

| Call kind | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| check | 127 | 193,365 | 15,758 | $0.027 |
| question | 1147 | 5,286,813 | 261,189 | $0.659 |
| Total | 1274 | 5,480,178 | 276,947 | $0.686 |

Cost for each played turn: $0.00069

Other calls:

| Calls of | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| AI learner | 270 | 249,089 | 3,452 | $0.533 |
| Duplicate topics judge | 33 | 24,064 | 402 | $0.052 |

## Latency of the tutor calls

| Call kind | Median | 90th percentile |
|---|---|---|
| check | 1,394 ms | 1,578 ms |
| question | 1,422 ms | 1,806 ms |
