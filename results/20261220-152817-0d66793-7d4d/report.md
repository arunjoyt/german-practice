# Eval run 20261220-152817-0d66793-7d4d

- Commit: `0d66793be50925de3083cd41f7b8eb829e4c35b1` (quality-run)
- Code key: `c67e17c56aadd52b288d2f8002c8b197ec5d80093930cc586da38e50d511bfc4`
- Suite: `quality`
- Models: check `anthropic:claude-haiku-5-5`, question `anthropic:claude-haiku-5-5`
- Provider model IDs: claude-haiku-5-5
- Prompt versions: check `check-v2`, question `question-v6`
- Experiment: [quality-0d66793-8508fc2c](https://aws.smith.langchain.com/o/3b6552f7-e6be-428d-a038-69643758b071/projects/p/c42ae856-cfd0-4d5f-ab97-672ac4a49f12)
- This run is a baseline on `9e42b20`
- Baseline: no baseline
- Prices of 2026-12-04

## Questions

The run asks the tutor for 10 questions for each theme. Each question goes through the
question check of the app. Only a question that passes the check is scored.

| Questions | This run | Baseline |
|---|---|---|
| Pass the question check | 88 of 90 (98%) | no data |
| Fail the question check | 2 of 90 (2%) | no data |
| Late calls | 0 of 90 (0%) | no data |
| Failed calls | 0 of 90 (0%) | no data |

## Questions that failed the question check

| Row | Sentence | Answers | Failed rules |
|---|---|---|---|
| housing-06 | Meine Wohnung ___ im dritten Stock. (sein: er/sie/es form not needed; use ist)  | ist | the sentence contains an accepted answer |
| travel-07 | Im Urlaub ___ wir jeden Tag am Strand. (liegen) | liegen | the sentence contains an accepted answer |

## Cost of the tutor calls

The cost is information, not a metric.

| Call kind | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|
| question | 90 | 172,690 | 13,393 | $0.024 |
| Total | 90 | 172,690 | 13,393 | $0.024 |
