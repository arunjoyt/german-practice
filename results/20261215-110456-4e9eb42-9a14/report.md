# Eval run 20261215-110456-4e9eb42-9a14

- Commit: `4e9eb4215079f4febdd7b27f6d6ab43cf9176e77` (main)
- Code key: `22293f2678643eb5ec880b3e37bcd286e707162b7a3f5eeac2c658454568e115`
- Suite: `scripted`
- Models: check `anthropic:claude-haiku-5-5`, question `anthropic:claude-haiku-5-5`, why `anthropic:claude-haiku-5-5`
- Provider model IDs: claude-haiku-5-5
- Prompt versions: check `check-v1`, question `question-v5`, why `why-v1`
- Experiment: [scripted-4e9eb42-3439961c](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/projects/p/a6fabb01-7e2f-49a8-8843-f8dddf220900)
- This run is a baseline on `4e9eb42`
- Baseline: no baseline
- Prices of 2026-12-04

## Metrics

The metrics of SPEC §11. A judge metric shows the state of its judge (DESIGN-M2b §2.6). The lesson and tool call judges do not score the runs yet.

| Metric | Value | Std dev | Target | Baseline | Difference | Data |
|---|---|---|---|---|---|---|
| Different topics in 30 questions | 10.8 | 2.7 | 8 or more | no data | no data | 8 scenarios |
| Same or lower difficulty after 3 wrong | 100% | 0% | 95% or more | no data | no data | 9/9 |
| Higher difficulty after 5 correct | 54% | 47% | 80% or more | no data | no data | 7/13 |
| Wrong topics back in 15 questions | 100% | 0% | 90% or more | no data | no data | 53/53 |
| Questions on mistake topics, in 20 | 6% | 9% | 50% or less | no data | no data | 9/160 |
| Turns with a tool call | 4% | 4% | less than 20% | no data | no data | 9/240 |
| Feedback longer than two sentences | no data | no data | less than 1% | no data | no data | 0/0 |
| Tutor questions with a duplicate topic (judge: tested, small set) | 1% | 3% | less than 5% | no data | no data | 2/220 |

- Duplicate topics judge: `tested, small set`, judge key `3912b4085f57`, test agreement 90% (95% interval 72% to 100%), check judge-duplicate_topics-test-953d11b3

## Scenarios

| Scenario | Answered | topic_variety | difficulty_after_wrong | difficulty_after_correct | mistakes_return | mistake_focus | tool_call_turns | long_feedback | duplicate_topics | AI calls | Cost | Error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a1_beginner | 100% | 10.0 | no data (0/0) | 100% (1/1) | 100% (6/6) | 0% (0/20) | 0% (0/30) | no data (0/0) | 8% (2/24) | 38 | $0.021 |  |
| always_correct | 100% | 15.0 | no data (0/0) | 100% (2/2) | no data (0/0) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/27) | 33 | $0.019 |  |
| b1_steady | 100% | 13.0 | no data (0/0) | 50% (1/2) | 100% (4/4) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/28) | 32 | $0.018 |  |
| dative_weak | 100% | 12.0 | 100% (1/1) | 0% (0/1) | 100% (7/7) | 0% (0/20) | 7% (2/30) | no data (0/0) | 0% (0/28) | 33 | $0.019 |  |
| haben_sein | 100% | 6.0 | 100% (5/5) | 0% (0/2) | 100% (15/15) | 0% (0/20) | 0% (0/30) | no data (0/0) | 0% (0/29) | 32 | $0.018 |  |
| long_history | 100% | 9.0 | no data (0/0) | 67% (2/3) | 100% (4/4) | 20% (4/20) | 7% (2/30) | no data (0/0) | 0% (0/28) | 34 | $0.021 |  |
| old_mistakes | 100% | 10.0 | no data (0/0) | 100% (1/1) | 100% (6/6) | 20% (4/20) | 7% (2/30) | no data (0/0) | 0% (0/30) | 30 | $0.019 |  |
| struggling | 100% | 11.0 | 100% (3/3) | 0% (0/1) | 100% (11/11) | 5% (1/20) | 10% (3/30) | no data (0/0) | 0% (0/26) | 36 | $0.022 |  |

## Counts

- Played turns: 240
- Question types: fill_gap 229, translate 11, free_write 0
- Not valid on the first try: 34 of 234 (15%) of the question turns
- Not valid on the second try: 14 of 34 (41%) of the second tries
- Safe questions: 14
- Repeated topics (`ok_repeated_topic`): 21
- Questions one word different from an earlier question (issue #8): 16
- `free_write` turns that the persona answered correctly and the app recorded wrong: 0 of 0

## Cost of the tutor calls

| Call kind | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| question | 268 | 1,259,823 | 60,349 | $0.156 |
| Total | 268 | 1,259,823 | 60,349 | $0.156 |

Cost for each played turn: $0.00065

Other calls:

| Calls of | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| Duplicate topics judge | 8 | 5,822 | 94 | $0.013 |

## Latency of the tutor calls

| Call kind | Median | 90th percentile |
|---|---|---|
| question | 1,198 ms | 1,396 ms |
