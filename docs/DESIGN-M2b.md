# German Practice: M2b Technical Design (Teacher labels and blocking)

Status: Draft v0.3 (2026-12-10)

This document describes the changes that M2b makes. `ARCHITECTURE.md` describes the system as it is now. `SPEC.md` (v1.22) describes what the product does. If this document and `SPEC.md` do not agree, `SPEC.md` is correct.

Version 0.2 describes issue #58: the duplicate topics judge scores the eval runs. Version 0.3 adds section 2.9: the eval suites `scripted` and `ai` replace `ci` and `full`. Later versions add the other parts of M2b.

## 1. Scope

In scope:

- The duplicate topics judge scores the topic labels of each learner in an eval run (#58).
- The duplicate topics metric (evaluation 9) in the report, with the state of the judge.
- The judge results in the raw results, so that `evals report` makes the report again with no AI call.
- The suites `scripted` and `ai` replace the suites `ci` and `full` (section 2.9).
- New `scripted` and `ai` baselines.

Out of scope:

- The other parts of M2b: the teacher labels, evaluation 1, the judges for evaluations 2 to 4, and the check that blocks a change. Later versions of this document add them.
- The rule for when a judge state lets a judge block a change (DESIGN-M2a §16, item 9). The check does not block a change in this version, so the state only marks the scores.
- The lesson judge (#60) and the tool call judge (#61) in the runs.
- The changes of #55 and #56 to the metrics and the margins.
- A scenario with a long history to test topic drift (#57).

## 2. How it works

### 2.1 The judge input

The judge scores one topic list for each scenario row. A row is one repetition of one scenario, with one learner. The `scripted` suite has 8 rows. The `ai` suite has 9 rows.

The topic list has the topic labels of all turns of the learner. It includes the seeded turns and the starter and safe questions. The tutor gets these labels in `topic_labels` (`DESIGN-M1.md` §4.3), so a new label that means the same as an old label is a duplicate. Each label is normalized with `normalize_topic`, the same function as the topic variety metric. The list has each label one time, in sorted order.

The input type is `TopicList` and the output type is `DuplicateGroups`, as in `judge-check` (DESIGN-M2a §5).

### 2.2 The judge call

The judge call is a row evaluator in `aevaluate`, after the scenario plays (DESIGN-M2a §2, step 5). It uses `Judge.score` from `evals/judges.py`, with the model and the settings of `evals/judge.toml`. The `MAX_CONCURRENCY` of the run also limits the judge calls.

The code cleans the output before it uses the groups:

1. It removes each label that is not in the input.
2. It removes each label that is already in an earlier group.
3. It removes each group that then has fewer than two labels.

The report shows the number of labels that the code removed. A high number tells the developer to check the judge prompt.

### 2.3 The metric

The metric key is `duplicate_topics`. It is a `Ratio` (DESIGN-M2a §4):

- An event is a played turn with `source=tutor`. Seeded turns, starter questions, and safe questions are not events, because the tutor did not select their topics.
- A hit is an event whose normalized topic is in a group.

The metric counts each question in a group, also the questions on the first label of the group. Section 3 gives the reason.

The SPEC §11 target is "less than 5%", so `higher_is_better` is false. The margin is 2 points. The report sums the events of all rows, as for the other ratio metrics (`Summary.of`).

### 2.4 A failed judge call

If the judge call fails, the row has no `duplicate_topics` score. The metric of that row shows "no data". The report lists each failed judge call with its scenario and the error. The runner does not call the judge again.

A run with a failed judge call does not become a baseline. This is the same rule as for a run with a failed scenario (DESIGN-M2a §8).

### 2.5 The judge state

Before the first AI call, the runner computes the judge key of the duplicate topics judge (DESIGN-M2a §5). Then it gets the newest `judge-check` experiment with `split=test` and the same `judge_key` from LangSmith. The check need not be a baseline, so a pull request that changes the judge can show its own `test` result.

- If a check exists, the run uses its state, agreement, and interval.
- If no check exists, the state is `not tested`.
- If LangSmith does not answer, the run stops before the first AI call and shows the cause.

The runner writes the judge key, the state, the agreement, the interval, and the experiment link to `run.json`. `evals report` reads them from there and does not call LangSmith.

### 2.6 The report

The report changes in three places:

1. The metrics table has a `duplicate_topics` row. The row shows the state of the judge after the label, for example "Tutor questions with a duplicate topic (judge: not tested)".
2. The cost section has one line for the duplicate topics judge, with the number of calls, the tokens, and the cost (DESIGN-M2a §7, item 4).
3. A new part lists the failed judge calls and the number of removed labels. It is not in the report when both are zero.

A difference larger than the margin shows a warning. It does not block a change.

### 2.7 Code key and baselines

The judge prompt, `evals/judge.toml`, and the labels are in `evals/`, a watched path (DESIGN-M2a §9.1). A change to one of them changes the code key, so the pull request needs a new eval report.

After the merge, make new `scripted` and `ai` baselines (RUNBOOK). Also run `judge-check duplicate_topics --split test --baseline` on `main`, if the judge key changed after the last `test` check.

### 2.8 Cost

The `dev` check of 2026-12-09 cost $0.03 for 20 topic lists, about $0.0015 for each list.

| Suite | Judge calls | Judge cost |
|---|---|---|
| `scripted` | 8 | about $0.01 |
| `ai` | 9 | about $0.015 |

The run lists can be longer than the labeled lists, so the real cost can be higher. The first `scripted` run measures it.

### 2.9 The suites

The suites `scripted` and `ai` replace the suites `ci` and `full` of DESIGN-M2a §3.4. Each suite plays one split of the scenario dataset:

| Suite | Split | Repetitions | Rows | Use |
|---|---|---|---|---|
| `scripted` | `scripted` | 1 | 8 | The report on each pull request, and the baseline after each merge |
| `ai` | `ai` | 3 | 9 | Manual runs and the weekly baseline |

`scripted` is the default suite of `evals run`.

The reasons:

- The name `ci` tells the reader that GitHub CI runs the suite. CI does not run any suite (ADR 0010).
- A `full` report mixes the scripted and the AI results. It also plays the scripted scenarios again, and the `ci` runs already measure them.

The `evals` check of DESIGN-M2a §9.2 counts only a report of the `scripted` suite. An `ai` report does not play the scripted scenarios, so it cannot show the change of a pull request in them. A newer `ai` report does not hide an older `scripted` report.

A baseline belongs to one suite (DESIGN-M2a §8). The `ci` and `full` baselines do not count for the new suites. Before the first new baselines, a report shows "no baseline". The `full` baseline on `1ca25cc` keeps its mark in LangSmith, but no suite uses it.

## 3. Alternatives considered

| Decision | Options not used | Reason |
|---|---|---|
| Judge input | Only the labels of the played turns | The tutor sees the labels of the seeded turns in `topic_labels`. A new label that repeats an old label is the drift that evaluation 9 measures. |
| What a hit is | Count only the questions on the second and later labels of a group | The first label of a group is not always the correct one, and SPEC evaluation 9 counts each tutor question whose topic means the same as another topic of the same learner. If the results show that this counts too much, change the SPEC first. |
| When the judge runs | A separate pass after `aevaluate`, with the scores added as LangSmith feedback | The row evaluator keeps the score with its row in the experiment, as DESIGN-M2a §2 describes. A separate pass needs its own code for concurrency and errors. |
| Which `test` result counts | Only a baseline check from `main` | A pull request that changes the judge prompt would always show `not tested`. The judge key already makes sure that the result is for the same prompt, model, settings, and labels. |
| A failed judge call | Call the judge again, or stop the run | One more call can fail again and adds cost. A stopped run loses the paid tutor calls. "No data" and no baseline keep the result honest. |
| Suites | Rename `ci` to `pr` and keep `full`. Or keep `full` and add an `ai` suite. | A `full` report still mixes the scripted and the AI results. Two suites with one split each give one report for each kind of scenario. |
| Scripted scenarios 3 times | Keep the 3 repetitions of the scripted scenarios in a weekly suite | The `scripted` baseline after each merge already gives many runs of the scripted scenarios. |
| Normalized labels | The raw labels | The labeled set has normalized labels, and the other topic metric uses them. Two labels that differ only in case are not a duplicate that the judge must find. |

## 4. Data model

No change to the app database or the eval database.

The run folder gets one new file, `judges.jsonl`. It has one line for each judge call:

| Field | Value |
|---|---|
| `scenario`, `learner_id` | The row, as in the other raw result files |
| `judge` | `duplicate_topics` |
| `judge_key` | The judge key of the call |
| `input` | The `TopicList` |
| `verdict` | The `DuplicateGroups` from the judge, before the code cleans it, or null |
| `error` | The error of a failed call, or null |
| `model`, `input_tokens`, `output_tokens`, `latency_ms` | The call, as in `ai_calls.jsonl` |

`run.json` gets a `judges` object with the judge key and the state of section 2.5. `evals post` pushes the new file to the `eval-results` branch with the other files (DESIGN-M2a §9.4).

## 5. Project layout

| File | Change |
|---|---|
| `evals/run_judges.py` (new) | The row evaluator, the cleaning of the output, and the lookup of the `test` result |
| `evals/metrics.py` | The `duplicate_topics` metric, which reads the cleaned groups |
| `evals/runner.py` | Adds the row evaluator and the state lookup to a run |
| `evals/results.py` | Writes and reads `judges.jsonl` and the `judges` object of `run.json` |
| `evals/report.py` | The metric row with the state, the cost line, and the failed calls |
| `evals/runner.py`, `evals/__main__.py` | The suites `scripted` and `ai` (section 2.9) |
| `evals/ci.py` | The check counts only a `scripted` report |
| `tests/` | Tests with a fake judge: the input, the cleaning, the metric, a failed call, and the state lookup |

## 6. Risks

| Risk | How we see it | What we do |
|---|---|---|
| The judge finds duplicates that are not duplicates, or misses real ones | The `test` agreement is below 90%, and the report shows `not tested` | Change the prompt with the `dev` split. Add labeled lists. |
| The runs have almost no duplicates, so the metric is always about 0% | The M2a `full` baseline had 0 duplicates inside one learner | The metric still detects a change that makes duplicates. The long history scenario of #57 tests drift. |
| The judge gives different groups for the same list | The `ai` baseline shows a large standard deviation for the metric | Compare the spread with the 2-point margin before the check blocks a change. |
| The judge output has labels that are not in the input | The report shows the number of removed labels | Change the prompt if the number is not small. |
| LangSmith does not answer during the state lookup | The run stops before the first AI call | Run again. No money is lost. |
| The cost is higher than section 2.8 | The cost line of the first `scripted` run | The judge cost is small next to the tutor cost ($0.16 for `scripted`). Check it again if it is more than $0.05 for `scripted`. |
