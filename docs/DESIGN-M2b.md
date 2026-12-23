# German Practice: M2b Technical Design (Question evals)

Status: Implemented v0.8 (2026-12-23)

This document describes the changes that M2b makes. `ARCHITECTURE.md` describes the system as it is now. `SPEC.md` (v1.35) describes what the product does. If this document and `SPEC.md` do not agree, `SPEC.md` is correct.

Version 0.8 follows SPEC v1.35 and replaces the earlier versions. M2b now measures only the quality of questions, with labels from a German teacher. The answer checks and the AI judges move to M2c. A run now has learners, so that each question call gets recent sentences as in the app.

## 1. Scope

In scope:

- The question run: learners that ask the tutor for questions one after the other (SPEC §10.3).
- The labeling sheet for the teacher (SPEC §10.1).
- The report: the three question metrics of SPEC §11, and the AI cost as information.
- The automatic check shows the results and compares them with the baseline. It does not block (SPEC §10.5).
- The `scripted` suite, the scripted learners, and the eval database go.
- A labeled baseline on `main`.

Out of scope:

- The answer cases, the answer checks, the AI judges, and a blocking check (M2c).
- A metric for repeated questions. SPEC §11 has none.
- Changes to the app, the chat page, and the database of the app.

## 2. How it works

```
python -m evals run
   └─ for each learner: question call ──> question check ──> sentence goes to the learner's list ──> next call
        └─> raw results, labeling sheet, report with cost

teacher labels the sheet ──> report with the three metrics ──> evals post ──> PR comment, eval-results branch
```

### 2.1 The question run

A run has a number of learners and a number of questions for each learner. A learner in a run is only a list of recent sentences. It has no persona, gives no answers, and is not in a database.

The list is empty at the start. Each question call gets the sentences of the learner's earlier questions, with the same maximum and the same order as in the app (SPEC §7.1). The calls of one learner thus run one after the other. A question that fails the question check does not go into the list, and it is not labeled.

The run uses the same prompt, model, and question check as the app.

The default is 1 learner with 10 questions. A baseline uses the same size. The developer can set both numbers for a run.

The developer runs it on the developer machine ([ADR 0010](adr/0010-evals-run-on-the-developer-machine.md)).

### 2.2 The labeling sheet

The run writes one sheet that opens in a spreadsheet program. It has one row for each question that passed the question check: the full sentence with the gap marked, the answer, the English meaning, one pass or fail column for each item, and a comment column.

| Item | Passes when |
|---|---|
| Correct German | The full sentence, with the accepted answer in the gap, is correct German. |
| A1 | The sentence and its answer are at A1 level. |
| Meaning matches | The English sentence has the same meaning as the full German sentence. |

The rows keep the order of each learner, so that a reader can see repeated questions. The sheet does not show the model, the prompt version, or the baseline, so that they do not influence the teacher.

An empty label is not scored. The report shows the number of empty labels. A label that is not pass, fail, or empty stops the report with an error that names the row.

### 2.3 The report

The report shows:

- The three question metrics of SPEC §11, each with its target, its baseline, the difference, and the number of labeled questions.
- "Not labeled" in place of the metrics, until the teacher labels the run.
- Each fail, with the teacher's comment.
- The number of questions that failed the question check, and the late and failed calls.
- The size of the run and its AI cost. The cost is information, not a metric.

`evals report` makes the report again from the raw results and the sheet, with no AI call.

### 2.4 Baselines and the automatic check

The baseline rules of `DESIGN-M2a.md` §8 and [ADR 0007](adr/0007-baseline-from-the-merge-base.md) stay, with one more rule: only a labeled run can be a baseline. A difference that is larger than the SPEC §11 margin is marked in the report. It does not block a merge.

The `evals` check stays. It checks that a report comment has the code key of the head commit. A run with no labels is enough for the check. After the teacher labels the run, the developer posts the report again.

`evals post` puts the labeled sheet on the `eval-results` branch with the raw results ([ADR 0009](adr/0009-eval-raw-results-on-a-results-branch.md)). The labels are thus kept for the judge checks of M2c. The sheet does not contain the name of the teacher.

### 2.5 What goes

These parts go: the `scripted` suite, the scripted learners and personas, the scenarios, the runs through `Practice`, the eval database, and the metric for latency. The fixed list of 90 questions with no recent sentences also goes. The judge framework stays for M2c.

## 3. Alternatives considered

| Decision | Options not used | Reason |
|---|---|---|
| A learner is a list of recent sentences | Each question call gets an empty list | With an empty list, the tutor writes nearly the same first questions again and again. The teacher then labels many copies. |
| | Runs through `Practice` with simulated learners | The question call gets no learner answers, so a simulated learner adds nothing. It needs a database. |
| Labels from a teacher | Labels from the developer | The developer is not a German teacher, and wrong labels give wrong numbers. |
| | AI judges now | A judge needs labels first, to show that it is reliable. The teacher's labels come first, and M2c uses them. |
| A sheet in a file | A labeling page in the app or in LangSmith | A sheet needs no code for a page and no account for the teacher. |
| A run of 10 questions | 90 or 100 questions for each run | The teacher's time is the limit. A small run is enough to see a clear problem. |

This design has no new ADR. Each decision follows from SPEC §10 or is easy to change.

## 4. Data model

The app's data model does not change.

The raw results contain, for each question, the learner number, the question number, the recent sentences that the call got, the tutor output, the result of the question check, and the cost. The labels are in the sheet. The scenarios and personas go.

## 5. Project layout

The `evals` package gets the learners of the run and the labeling sheet. The parts of section 2.5 go. The report, the baselines, and `evals post` stay.

The app code does not change. The eval code imports the tutor call and the question check, and the app never imports the eval code.

## 6. Risks

| Risk | How we see it | What we do |
|---|---|---|
| No teacher is available, so a run has no quality numbers. | The report shows "Not labeled". | The developer reads the sheet for clear problems, but the report has no metrics. Do not make a baseline. |
| A small run gives noisy numbers. In a run of 10, one fail changes a metric by 10 points, which is more than each SPEC §11 margin. A run of 10 cannot show that a target is met. | The number of labeled questions next to each metric. | Read the result as a check for clear problems, and read each fail. Use a larger run when a decision needs better numbers. |
| The questions of one learner depend on each other. | Similar sentences in the rows of one learner. | In a larger run, use more learners, not only more questions for each learner. |
| The tutor repeats questions, or gives each new learner similar first questions. | Similar sentences in one sheet, or in the sheets of two runs. | Read the sheets for repeats before a release. No metric covers this. |
| The labels of one teacher contain errors. | A fail with a comment that the developer does not understand. | Ask the teacher about the row. |

## 7. Tests

- The run, the sheet, and the report have tests with a stub tutor. A test makes no real AI call.
- A test checks that each question call gets the learner's earlier sentences, and no sentence of a different learner.
- A test checks the metrics from a sheet with pass, fail, and empty labels, and the error for a different label.
- A test checks that `evals report` makes the same report from the raw results and the sheet.
- The run is done once on the M2b code, and its report goes in the pull request.

## 8. Done criteria for M2b

1. A run has a number of learners and of questions for each learner, with the default 1 × 10. Each question call gets the learner's earlier sentences.
2. A run writes a labeling sheet.
3. The report shows the three question metrics of SPEC §11 from a labeled sheet, with the baseline and the AI cost.
4. The `evals` check shows the results on a pull request and does not block a merge.
5. The `scripted` suite, the scripted learners, and the eval database are gone.
6. A baseline on `main` exists, from a run that a teacher labeled.
7. `ARCHITECTURE.md` describes the system after M2b.

## 9. Open design questions

None.
