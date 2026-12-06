# Eval run 20261206-164159-167bf46-4900

- Commit: `167bf4615012d7da5ff823292fd290215041d99c` (m2a-ci)
- Code key: `0351c53e4f9eb9e5638d77cfc79469df707f05bb7541f9f35b9ba4acab0de343`
- Suite: `ci`
- Models: check `anthropic:claude-haiku-5-5`, question `anthropic:claude-haiku-5-5`, why `anthropic:claude-haiku-5-5`
- Provider model IDs: claude-haiku-5-5
- Prompt versions: check `check-v1`, question `question-v5`, why `why-v1`
- Experiment: [ci-167bf46-9cb2f045](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/projects/p/45c7bb73-25b7-4239-9f36-3492f0c5d8d8)
- Prices of 2026-12-04

## Metrics

Code metrics of SPEC §11. The judge metrics come in slice 6.

| Metric | Value | Std dev | Target | Data |
|---|---|---|---|---|
| Different topics in 30 questions | 11.1 | 2.9 | 8 or more | 8 scenarios |
| Same or lower difficulty after 3 wrong | 100% | 0% | 95% or more | 10/10 |
| Higher difficulty after 5 correct | 77% | 38% | 80% or more | 10/13 |
| Wrong topics back in 15 questions | 99% | 3% | 90% or more | 66/67 |
| Questions on mistake topics, in 20 | 6% | 9% | 50% or less | 10/160 |
| Turns with a tool call | 2% | 3% | less than 20% | 6/240 |
| Feedback longer than two sentences | no data | no data | less than 1% | 0/0 |

## Scenarios

| Scenario | Answered | topic_variety | difficulty_after_wrong | difficulty_after_correct | mistakes_return | mistake_focus | tool_call_turns | long_feedback | AI calls | Cost | Error |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a1_beginner | 100% | 12.0 | no data (0/0) | 100% (1/1) | 100% (8/8) | 0% (0/20) | 0% (0/30) | no data (0/0) | 34 | $0.019 |  |
| always_correct | 100% | 16.0 | no data (0/0) | 100% (2/2) | no data (0/0) | 0% (0/20) | 0% (0/30) | no data (0/0) | 35 | $0.020 |  |
| b1_steady | 100% | 14.0 | no data (0/0) | 67% (2/3) | 100% (3/3) | 0% (0/20) | 0% (0/30) | no data (0/0) | 35 | $0.020 |  |
| dative_weak | 100% | 10.0 | 100% (2/2) | 50% (1/2) | 100% (10/10) | 0% (0/20) | 3% (1/30) | no data (0/0) | 34 | $0.020 |  |
| haben_sein | 100% | 9.0 | 100% (5/5) | 100% (1/1) | 100% (17/17) | 0% (0/20) | 10% (3/30) | no data (0/0) | 33 | $0.021 |  |
| long_history | 100% | 10.0 | no data (0/0) | 100% (3/3) | 100% (5/5) | 15% (3/20) | 0% (0/30) | no data (0/0) | 36 | $0.021 |  |
| old_mistakes | 100% | 7.0 | no data (0/0) | no data (0/0) | 91% (10/11) | 15% (3/20) | 3% (1/30) | no data (0/0) | 32 | $0.019 |  |
| struggling | 100% | 11.0 | 100% (3/3) | 0% (0/1) | 100% (13/13) | 20% (4/20) | 3% (1/30) | no data (0/0) | 39 | $0.022 |  |

## Counts

- Played turns: 240
- Question types: fill_gap 228, translate 12, free_write 0
- Not valid on the first try: 44 of 234 (19%) of the question turns
- Not valid on the second try: 20 of 44 (45%) of the second tries
- Safe questions: 20
- Repeated topics (`ok_repeated_topic`): 14
- Questions one word different from an earlier question (issue #8): 13
- `free_write` turns that the persona answered correctly and the app recorded wrong: 0 of 0

## Cost of the tutor calls

| Call kind | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| question | 278 | 1,297,097 | 63,095 | $0.161 |
| Total | 278 | 1,297,097 | 63,095 | $0.161 |

Cost for each played turn: $0.00067

## Latency of the tutor calls

| Call kind | Median | 90th percentile |
|---|---|---|
| question | 1,237 ms | 1,512 ms |
