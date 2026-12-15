# Eval run 20261215-111114-4e9eb42-86ac

- Commit: `4e9eb4215079f4febdd7b27f6d6ab43cf9176e77` (main)
- Code key: `22293f2678643eb5ec880b3e37bcd286e707162b7a3f5eeac2c658454568e115`
- Suite: `ai`
- Models: check `anthropic:claude-haiku-5-5`, question `anthropic:claude-haiku-5-5`, why `anthropic:claude-haiku-5-5`
- AI learner model: `anthropic:claude-sonnet-5-5`
- Provider model IDs: claude-haiku-5-5, claude-sonnet-5-5
- Prompt versions: check `check-v1`, question `question-v5`, why `why-v1`
- Experiment: [ai-4e9eb42-d5dcc2eb](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/projects/p/f647f632-ae8f-445a-b854-5c1833668331)
- This run is a baseline on `4e9eb42`
- Baseline: no baseline
- Prices of 2026-12-04

## Metrics

The metrics of SPEC §11. A judge metric shows the state of its judge (DESIGN-M2b §2.6). The lesson and tool call judges do not score the runs yet.

| Metric | Value | Std dev | Target | Baseline | Difference | Data |
|---|---|---|---|---|---|---|
| Different topics in 30 questions | 10.7 | 4.7 | 8 or more | no data | no data | 9 scenarios |
| Same or lower difficulty after 3 wrong | 100% | 0% | 95% or more | no data | no data | 19/19 |
| Higher difficulty after 5 correct | 69% | 37% | 80% or more | no data | no data | 9/13 |
| Wrong topics back in 15 questions | 99% | 3% | 90% or more | no data | no data | 112/113 |
| Questions on mistake topics, in 20 | 1% | 2% | 50% or less | no data | no data | 2/180 |
| Turns with a tool call | 6% | 6% | less than 20% | no data | no data | 15/270 |
| Feedback longer than two sentences | 0% | 0% | less than 1% | no data | no data | 0/121 |
| Tutor questions with a duplicate topic (judge: tested, small set) | 0% | 0% | less than 5% | no data | no data | 0/237 |

- Duplicate topics judge: `tested, small set`, judge key `3912b4085f57`, test agreement 90% (95% interval 72% to 100%), check judge-duplicate_topics-test-953d11b3

## Scenarios

| Scenario | Answered | topic_variety | difficulty_after_wrong | difficulty_after_correct | mistakes_return | mistake_focus | tool_call_turns | long_feedback | duplicate_topics | AI calls | Cost | Error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ai_a1 | 100% | 3.0 | 100% (5/5) | no data (0/0) | 100% (22/22) | 0% (0/20) | 10% (3/30) | 0% (0/23) | 0% (0/29) | 53 | $0.023 |  |
| ai_a1 | 100% | 13.0 | 100% (2/2) | 0% (0/1) | 92% (12/13) | 5% (1/20) | 0% (0/30) | 0% (0/15) | 0% (0/23) | 54 | $0.025 |  |
| ai_a1 | 100% | 8.0 | 100% (3/3) | no data (0/0) | 100% (19/19) | 5% (1/20) | 0% (0/30) | 0% (0/21) | 0% (0/22) | 60 | $0.025 |  |
| ai_b1 | 100% | 17.0 | no data (0/0) | 50% (1/2) | 100% (4/4) | 0% (0/20) | 0% (0/30) | 0% (0/4) | 0% (0/27) | 38 | $0.020 |  |
| ai_b1 | 100% | 17.0 | no data (0/0) | 75% (3/4) | 100% (2/2) | 0% (0/20) | 3% (1/30) | 0% (0/2) | 0% (0/23) | 38 | $0.021 |  |
| ai_b1 | 100% | 13.0 | no data (0/0) | 67% (2/3) | 100% (5/5) | 0% (0/20) | 0% (0/30) | 0% (0/5) | 0% (0/27) | 39 | $0.020 |  |
| ai_haben_sein | 100% | 9.0 | 100% (2/2) | 100% (1/1) | 100% (14/14) | 0% (0/20) | 7% (2/30) | 0% (0/15) | 0% (0/28) | 47 | $0.022 |  |
| ai_haben_sein | 100% | 9.0 | 100% (4/4) | 100% (1/1) | 100% (18/18) | 0% (0/20) | 13% (4/30) | 0% (0/19) | 0% (0/29) | 51 | $0.024 |  |
| ai_haben_sein | 100% | 7.0 | 100% (3/3) | 100% (1/1) | 100% (16/16) | 0% (0/20) | 17% (5/30) | 0% (0/17) | 0% (0/29) | 47 | $0.023 |  |

## Counts

- Played turns: 270
- Question types: fill_gap 258, translate 12, free_write 0
- Not valid on the first try: 40 of 261 (15%) of the question turns
- Not valid on the second try: 24 of 40 (60%) of the second tries
- Safe questions: 24
- Repeated topics (`ok_repeated_topic`): 9
- Questions one word different from an earlier question (issue #8): 15
- `free_write` turns that the persona answered correctly and the app recorded wrong: 0 of 0

## Cost of the tutor calls

| Call kind | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| check | 126 | 191,562 | 15,589 | $0.027 |
| question | 301 | 1,411,773 | 68,324 | $0.175 |
| Total | 427 | 1,603,335 | 83,913 | $0.202 |

Cost for each played turn: $0.00075

Other calls:

| Calls of | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| AI learner | 270 | 248,514 | 3,503 | $0.532 |
| Duplicate topics judge | 9 | 6,430 | 90 | $0.014 |

## Latency of the tutor calls

| Call kind | Median | 90th percentile |
|---|---|---|
| check | 1,098 ms | 1,295 ms |
| question | 1,196 ms | 1,414 ms |
