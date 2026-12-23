# German Practice: M2b Technical Design (Quality evals)

Status: Accepted v0.7 (2026-12-23)

This document describes the changes that M2b makes. `ARCHITECTURE.md` describes the system as it is now. `SPEC.md` (v1.34) describes what the product does. If this document and `SPEC.md` do not agree, `SPEC.md` is correct.

Version 0.4 replaces versions 0.1 to 0.3. SPEC v1.31 changed the scope of M2b: M2b measures the quality of questions and answer checks, with labels from the developer. Teacher labels and blocking move to M2c. Version 0.5 answers the open design questions: the number of questions, the size of the labeled sets, and the answer cases. Version 0.6 follows SPEC v1.32: the tutor selects the setting of a question, so the run asks for a fixed number of questions and not a number for each theme. A case can also have more than one mistake, and the reason must name each one. Version 0.7 follows SPEC v1.33: the question call gets the recent questions, and the run gives it an empty list.

## 1. Scope

In scope:

- The quality run: the eval run calls the tutor directly, with no learner and an empty list of recent questions (SPEC §10.3).
- The three question judges: Correct German, A1, and Meaning matches (SPEC §10.1).
- The answer cases and the answer judge (SPEC §10.2).
- A labeled set and a judge check for each judge, with labels from the developer (SPEC §10.4).
- The report: the four metrics of SPEC §11, the judge state, and the AI cost as information.
- The automatic check shows the results and compares them with the baseline. It does not block (SPEC §10.5).
- The `scripted` suite, the scripted learners, and the eval database go.
- A new baseline on `main`.

Out of scope:

- Teacher labels and a blocking check (M2c).
- Changes to the tutor and its prompts. A tutor change comes after M2b, in its own pull request, with a measured result ([ADR 0008](adr/0008-tutor-changes-after-the-harness.md)).
- Changes to the app, the chat page, and the database of the app.

## 2. How it works

```
python -m evals run
   ├─ N questions ──────────────────> question call ──> question check ──> 3 question judges
   ├─ for each answer case ─────────> check call ─────────────────────────> answer judge
   └─> metrics, cost ──> report and raw results ──> evals post ──> PR comment, eval-results branch
```

### 2.1 The quality run

A run has two parts, and both call the tutor directly:

1. **Questions.** The run asks the question call for a fixed number of questions. Each question goes through the app's question check (SPEC §7). A question that fails the check is not scored.
2. **Answer cases.** The run sends each answer case to the check call: the question, its accepted answers, and the wrong answer.

The run uses the same prompts, models, and question check as the app. It does not use `Practice`, a learner, or a database, because the judges score each question alone (SPEC §10.3).

There is one suite. It asks for 90 questions. If the baselines are too noisy, a later change asks for more questions. The developer runs it on the developer machine ([ADR 0010](adr/0010-evals-run-on-the-developer-machine.md)).

### 2.2 The question judges

Each question judge checks one item and gives pass or fail, with a reason for a fail:

| Judge | Passes when |
|---|---|
| Correct German | The full sentence, with each accepted answer in the gap, is correct German. |
| A1 | The sentence and its answers are at A1 level. |
| Meaning matches | The English sentence has the same meaning as the full German sentence. |

Each judge scores one question in a separate call. The items are thus independent, and the labeled set has the same items as a run. The judges use the judge framework and judge model of `DESIGN-M2a.md` §5.

### 2.3 The answer cases and the answer judge

The developer writes a fixed set of answer cases in git. Each case has a question, its accepted answers, a wrong answer, and each mistake of the answer in a few words. The wrong answer matches no accepted answer, so the app sends it to the check call.

A case result is one of these:

| Tutor result | Case |
|---|---|
| Marks the answer correct | Fails. No judge call. |
| Marks the answer wrong | The answer judge compares the tutor's reason with the mistakes of the case. The case passes when the reason names each mistake of the case, and no mistake that is not in the answer. |

The set has 50 cases, 10 for each kind of A1 mistake:

| Kind | Example |
|---|---|
| Verb forms | *ich gehst* |
| Articles and case endings | *mit der Freund* |
| Prepositions | *in Montag* |
| Spelling and umlauts | *Muller*, *grosse* |
| Wrong word | The correct form of a different verb |

Word order is not a kind, because a question with one gap seldom tests it.

### 2.4 Labeled sets and the judge check

Each of the four judges has a labeled set with labels from the developer. Each set has 30 items in `dev` and 60 items in `test`, as in M2a. With 60 items, a judge can be `tested` with one disagreement at most. The split rules of `DESIGN-M2a.md` §5.1 apply: the developer changes a judge prompt with `dev` only, and measures a finished prompt on `test`.

The items of the question sets come from question runs. Real questions seldom fail, so about one third of the items in each set are fails that the developer makes from real questions, for example with a wrong ending, a B1 word, or an English meaning that does not match. The items of the answer judge set are tutor reasons for answer cases, with some reasons that name a different mistake added.

`evals judge-check` shows the agreement of each judge with its labels, and its confidence interval. The report marks each judge with the states of `DESIGN-M2a.md` §5.1. A metric from a judge that is not `tested` shows its state next to it.

### 2.5 The report

The report shows:

- The four metrics of SPEC §11, each with its target, its baseline, and the difference.
- The state of each judge.
- The number of questions that failed the question check. They are not scored.
- Each fail, with the reason of the judge, so that the developer can improve the tutor. The reasons are not scored.
- The AI cost of the run, split into tutor calls and judge calls. The cost is information, not a metric.

`evals report` makes the report again from the raw results, with no AI call. The raw results thus contain the judge verdicts and reasons.

### 2.6 Baselines and the automatic check

The baseline rules of `DESIGN-M2a.md` §8 and [ADR 0007](adr/0007-baseline-from-the-merge-base.md) stay. A difference that is larger than the SPEC §11 margin is marked in the report. It does not block a merge.

The `evals` check stays. It checks that a report comment has the code key of the head commit. The code key now also contains the answer cases and the judge prompts.

After the merge, the developer runs the suite on `main` and marks the run as the baseline.

### 2.7 What goes

These parts go: the `scripted` suite, the scripted learners and personas, the scenarios, the runs through `Practice`, the eval database, and the metrics for questions that are not valid and for latency.

## 3. Alternatives considered

| Decision | Options not used | Reason |
|---|---|---|
| The run calls the tutor directly | Keep the runs through `Practice` with scripted learners | A learner adds only the recent questions, and the judges score each question alone. The runs through `Practice` need a database and measured no quality. |
| One judge call for each question and judge | One call that gives all three verdicts for a question | Separate calls keep each judge simple and each labeled set independent. A single call is cheaper, but one wrong reading of the sentence can fail all three items. |
| Fixed answer cases from the developer | Wrong answers from AI learners | A fixed case has a known mistake, so the result is the same input on each run. An AI learner gives a different input on each run and no known mistake. |
| An AI judge compares the reason with the mistake | Match the words of the reason with the words of the mistake | The tutor can name the same mistake in many words. A word match fails correct reasons. |
| Labels from the developer | Wait for a teacher | Without a teacher, M2b has no quality numbers. Teacher labels come in M2c, and they replace or check the developer labels. |

This design has no new ADR. Each decision follows from SPEC §10 or is easy to change.

## 4. Data model

The app's data model does not change.

The eval inputs in git change:

- The answer cases: a new file.
- The labeled sets: one for each of the four judges, with a `dev` split and a `test` split.
- The judge prompts: one for each judge.
- The scenarios and personas go.

The raw results contain, for each question and each answer case, the tutor output, the judge verdicts, the judge reasons, and the cost.

## 5. Project layout

The `evals` package gets the quality run, the four judges, the answer cases, and the labeled sets. The parts of section 2.7 go. The judge framework, the report, the baselines, and `evals post` stay.

The app code does not change. The eval code imports the tutor calls and the question check, and the app never imports the eval code.

## 6. Risks

| Risk | How we see it | What we do |
|---|---|---|
| The developer writes both the judge prompts and the labels, so a prompt fits the labels. | The agreement on `test` is much lower than on `dev`. | Follow the split rules of `DESIGN-M2a.md` §5.1. Teacher labels in M2c check the developer labels. |
| The developer's German is not good enough to label Correct German or A1. | Items where the developer is not sure. | Leave out an item that the developer cannot label with confidence. Mark such items for the teacher in M2c. |
| The labeled sets are small, so the confidence interval is wide. | The judge state is `tested, small set`. | Add items to `test`. The report shows the state next to each metric. |
| The answer cases are too easy, so the metric is high but says little. | Almost all cases pass on each run. | Add cases with harder mistakes, for example a wrong case ending in a correct word. |
| Each run gives different questions, so the metrics are noisy. | The difference to the baseline changes between two runs of the same code. | Use enough questions. The check does not block in M2b. M2c decides the margins with this data. |
| The judges cost too much. | The AI cost in the report. | Keep the judge effort low. Use fewer questions. |

## 7. Tests

- The quality run, the judges, and the report have tests with a stub tutor and stub judges. A test makes no real AI call.
- A test checks each case result of section 2.3.
- A test checks that `evals report` makes the same report from the raw results.
- The suite runs once on the M2b code, and its report goes in the pull request.

## 8. Done criteria for M2b

1. A run calls the tutor directly, with a fixed number of questions, and checks all answer cases.
2. The three question judges and the answer judge score each run.
3. Each judge has a labeled set from the developer, and `evals judge-check` shows its agreement and state.
4. The report shows the four metrics of SPEC §11 with the baseline, the judge states, and the AI cost.
5. The `evals` check shows the results on a pull request and does not block a merge.
6. The `scripted` suite, the scripted learners, and the eval database are gone.
7. A baseline on `main` exists.
8. `ARCHITECTURE.md` describes the system after M2b.

## 9. Open design questions

None. Version 0.5 answers the questions of version 0.4 in sections 2.1, 2.3, and 2.4.
