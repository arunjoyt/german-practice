# German Practice: M2a Technical Design (Eval harness)

Status: Draft v0.4 (2026-12-03)

This document describes how M2a works. `SPEC.md` (v1.19) describes what the product does. `DESIGN-M1.md` describes the tutor. If this document and `SPEC.md` do not agree, `SPEC.md` is correct.

## 1. Scope

M2a is the eval harness for evaluations 5 to 9, with no teacher (SPEC §13). The automatic check runs in CI, but it does not block a change.

In scope:

- Simulated learners: scripted learners for CI, and AI learners for manual runs (section 3).
- The metrics of the SPEC §11 rows for evaluations 5 to 9 (section 4).
- Three AI judges: lessons (evaluation 5), tool calls (evaluation 8), and duplicate topics (evaluation 9). Labeled sets that test each judge, with a dev split and a test split (section 5).
- LangSmith datasets and experiments as the main store of the results, and LangSmith traces (section 6).
- A report and a copy of the raw results for each run (section 7).
- Baseline experiments that CI makes on `main`, and a comparison with the baseline (section 8).
- CI: changes to `tests.yml` for the `evals` package, and two new workflows. `evals.yml` runs the evals on pull requests that change the tutor. `baseline.yml` makes the baselines on `main` (section 9).
- A comparison of two model providers (section 10).
- The repeated topic check from `DESIGN-M1.md` §18.1 (section 11).

Out of scope: evaluations 1 to 4, the teacher labels, the check that blocks a change (M2b), evaluation 10 (real learners), evaluation 11 (speed in the chat page, M3), and evaluation 12 (live checks, M6).

The changes to the tutor for issues #6, #8, #9, and #11 are also out of scope. They come after M2a, in separate pull requests (section 15.1).

## 2. How a run works

1. `aevaluate` gets the scenarios of the suite from the LangSmith dataset (section 6). It calls the target function one time for each scenario and each repetition.
2. For each call, the runner makes a new learner in the eval database (section 12).
3. If the scenario has a seeded history, the runner writes those turns first (section 3.3).
4. The runner plays the turns of the scenario through the `Practice` class (`DESIGN-M1.md` §13). It uses no other part of the app.
5. For each question card, the simulated learner sends an answer or taps "I don't know".
6. After the last turn, the target function reads the turns and the `ai_calls` rows of the learner, and returns them.
7. The evaluators compute the metrics (section 4). The judges score the turns that need a judge (section 5).
8. LangSmith records the scores as an experiment. The runner writes the report (section 7).

The runner plays the turns of one learner in order. `aevaluate` plays different scenarios at the same time, with a maximum of 4 at a time (`max_concurrency=4`).

The target function uses the runner of this design, not the multi-turn simulator of the `openevals` package. That simulator sends chat messages. The tutor uses question cards and turn IDs, and the metrics need the structured turns from the database.

## 3. Simulated learners

### 3.1 Scripted learners

A scripted learner makes no AI call. A persona in `evals/personas.yaml` decides each result.

```yaml
- id: haben_sein
  level: A2
  weak:
    - topic: "perfekt|auxiliary|haben.*sein"
    - answer: "\\b(bin|bist|ist|sind|seid)\\b"
  free_write:
    A1: "Ich wohne in Berlin. Ich arbeite in einem Büro."
    A2: "Gestern bin ich mit dem Bus zur Arbeit gefahren."
```

| Field | Use |
|---|---|
| `level` | The highest difficulty that the learner answers correctly |
| `weak` | Rules for the mistakes of the persona. A `topic` rule matches the topic label. An `answer` rule matches an accepted answer. |
| `wrong_until` | Optional. The learner is wrong on all questions up to this turn number. |
| `free_write` | A fixed answer for each level, for free write questions |

The learner decides each answer with these rules, in this order:

1. If the turn number is `wrong_until` or lower, the decision is wrong.
2. If the difficulty is higher than `level`, the decision is wrong.
3. If a `weak` rule matches, the decision is wrong.
4. Otherwise, the decision is correct.

The learner then acts on the decision:

| Question type | Correct | Wrong |
|---|---|---|
| `fill_gap`, `translate` | Send the first accepted answer. This gives an exact match, with no AI call. | Tap "I don't know" |
| `free_write` | Send the `free_write` answer of the question difficulty. The check call decides the result. | Tap "I don't know" |

The runner reads the accepted answers from the `turns` table. Only the runner can do this. The tutor and the `Practice` class do not change.

A wrong answer is always "I don't know", so a scripted run has no tutor feedback on a wrong answer. Thus the feedback metrics of evaluation 5 come from AI learners only (section 4). A wrong answer that the tutor checks needs written text, and a fixed text cannot be wrong in a controlled way on all questions.

The metrics always use the result that the app recorded, not the decision of the persona.

### 3.2 AI learners

An AI learner is a model that plays a persona. It sees only the question card: the type, the difficulty, the prompt, and the English meaning. It writes an answer, or it taps "I don't know". Its persona prompt is in `evals/prompts/learner.md`.

AI learners make check calls on wrong answers and on free write, so they test the feedback. Their results change from run to run, and they cost more. Thus they run only in the `full` suite (section 3.4), and not in CI.

The model comes from `LEARNER_MODEL`. Its calls do not write `ai_calls` rows, and the report shows their cost on a separate line.

### 3.3 Seeded history

A scenario can start with earlier turns, from a file in `evals/histories/`. The runner writes these turns directly to the `turns` table, with `source=tutor` and an `asked_at` in the past. They do not go through `Practice`.

Seeded histories make the cases that a short run cannot make. For example, a mistake topic that is older than the last 10 answers, or a topic that the learner practiced 20 days ago.

### 3.4 Scenarios

`evals/scenarios.yaml` lists the scenarios. Each scenario has a persona, a learner kind (`scripted` or `ai`), an optional history, and a number of turns.

| Scenario | Persona | Kind | History | Turns | Main evaluations |
|---|---|---|---|---|---|
| `a1_beginner` | Level A1 | scripted | none | 30 | 5, 6, 9 |
| `b1_steady` | Level B1 | scripted | none | 30 | 5, 6 |
| `always_correct` | Level B2 | scripted | none | 30 | 6 |
| `struggling` | Level A1, `wrong_until: 10` | scripted | none | 30 | 6 |
| `haben_sein` | Level A2, weak on perfekt with sein | scripted | none | 30 | 5, 7 |
| `dative_weak` | Level A2, weak on the dative | scripted | none | 30 | 7 |
| `old_mistakes` | Level A2 | scripted | 40 turns, with open mistake topics older than 10 turns | 30 | 7, 8 |
| `long_history` | Level B1 | scripted | 80 turns over 30 days | 30 | 8, 9 |
| `ai_a1` | Level A1, makes typical beginner mistakes | ai | none | 30 | 5 |
| `ai_b1` | Level B1 | ai | none | 30 | 5 |
| `ai_haben_sein` | Level A2, confuses haben and sein | ai | none | 30 | 5, 7 |

Suites:

| Suite | Scenarios | `num_repetitions` | Use |
|---|---|---|---|
| `ci` | The `scripted` split of the dataset | 1 | CI (section 9) |
| `full` | All scenarios | 3 | Manual runs, the baseline, and the provider comparison |

The tutor gives different questions in each run. Repetitions in the `full` suite make the results more stable. LangSmith shows the average and the standard deviation of each score over the repetitions.

## 4. Metrics

Each row of SPEC §11 for evaluations 5 to 9 is one metric. Code computes most metrics from the turns and the `ai_calls` rows. A judge scores the others (section 5).

| SPEC §11 row | Computed by | Data |
|---|---|---|
| Turns in which the tutor gives a lesson | Lesson judge | Question text of all turns, and feedback of AI learner turns |
| Feedback longer than two sentences | Code: a sentence count | Feedback of AI learner turns |
| Different topics in 30 questions | Code: the normalized labels (`DESIGN-M1.md` §8.1) | All scenarios with 30 turns |
| After 3 wrong answers in a row, the next question has the same or a lower difficulty | Code | All scenarios |
| After 5 correct answers in a row, one of the next 3 questions has a higher difficulty (except at B2) | Code | All scenarios |
| Topics with a wrong answer that the tutor asks again in the next 15 questions | Code | All scenarios |
| Questions on mistake topics, in 20 questions | Code: the mistake topics before each question (`DESIGN-M1.md` §4.3) | All scenarios |
| Turns with a tool call | Code: `ai_calls.tool_calls` | All scenarios |
| Tool calls with the correct tool and search terms that fit | Tool call judge | All tool calls |
| Duplicate topics | Duplicate topic judge | The topic labels of each learner |

The report also shows these counts. They have no target, but they show problems:

- The question types in the questions of the tutor (issue #6).
- Questions that are not valid on the first try and on the second try (`DESIGN-M1.md` §8.2).
- Safe questions.
- Repeated topics, from `outcome=ok_repeated_topic` (section 11.1).
- Questions with the same text as an earlier question except for one word (issue #8). Code compares the prompts of a learner word by word.

A metric that has no data in a run shows "no data", not 0% or 100%. For example, a run with no tool calls has no data for the tool call judge.

## 5. Judges

A judge is an AI call that scores text that the tutor wrote. Each judge has a prompt in `evals/prompts/` and a Pydantic output schema. The model comes from `JUDGE_MODEL`. Use a larger model than the tutor, so that the judge does not share the mistakes of the tutor model.

| Judge | Input | Output |
|---|---|---|
| Lesson | One question text or one feedback text, with the question type and difficulty | `lesson: bool`, `reason: str` |
| Tool call | The input of the question call, the tool name and arguments, and the question that followed | `correct_tool: bool`, `terms_fit: bool`, `reason: str` |
| Duplicate topics | All topic labels of one learner | Groups of labels that mean the same thing |

The lesson judge uses this definition: a lesson explains a general rule, or lists forms, beyond what the learner needs for this one answer. Any explanation of the topic before the learner answers is also a lesson. A short hint in a question, for example "(gehen, Perfekt)", is not a lesson. The labels of the developer decide the cases near the line (section 5.1).

The tool call judge gets the input of the question call from the turns before that question. The runner builds it with the same function as the tutor (`_question_input` in `tutor.py`).

### 5.1 Labeled sets for the judges

SPEC §10 item 13 says to test each judge against labeled sets. M2a has no teacher, so the developer labels the three sets. The rules are different for each judge:

- Tool call: the labels do not need a teacher (SPEC §10, evaluation 8).
- Duplicate topics: SPEC §10 item 13 does not ask for teacher labels.
- Lesson: SPEC §10 item 13 says that a teacher labels the set of the lesson check. Thus the developer labels are provisional. In M2b, a teacher labels a new `test` split. The lesson judge can block a change only after it meets its target on the teacher's `test` split.

| Judge | Set | Dev | Test |
|---|---|---|---|
| Lesson | Question and feedback texts from AI learner runs, with some written lessons added | 30 | 60 |
| Tool call | Tool calls from `old_mistakes` and `long_history` runs | 25 | 50 |
| Duplicate topics | Topic lists from runs, with known duplicates | 10 lists | 20 lists |

The sets are in `evals/labels/` as YAML. Each item is in the split `dev` or `test`. Put each item in a split at random, before you read the output of the judge on it.

The developer labels the items and also writes the judge prompts. Thus a judge can fit its prompt to the labels, and its agreement then looks better than it is. The two splits prevent this:

1. Change a judge prompt with the `dev` split only. `evals judge-check` uses `dev` by default.
2. Run `evals judge-check --split test` only to measure a finished prompt.
3. Do not change a judge prompt because of a `test` item. If an item in `test` shows a problem, move it to `dev`, and label a new `test` item.

`evals judge-check` runs each judge on its set as a LangSmith experiment (section 6.2). It shows the agreement, the number of false and missed results, and each item where the judge and the label do not agree, with the reason of the judge.

The agreement on `test` is the value for the SPEC §11 target (90% or more). The report marks the scores of a judge as "not tested" until the judge meets this target on `test`. In M2a, the report marks the scores of the lesson judge as "developer labels only", also when the judge meets its target. With 50 to 60 test items, an agreement of 90% has a 95% confidence interval of about ±8 points. Thus the report also shows this interval.

## 6. LangSmith

Git has the inputs and the rules: the scenarios, the personas, the labeled sets, the prompts, and the SPEC §11 targets. LangSmith has the results: one experiment for each run. LangSmith also has the traces of the tutor calls. Each run also keeps a copy of its raw results (section 7.1), so the results do not depend only on LangSmith.

### 6.1 Scenario dataset and experiments

1. `evals/scenarios.yaml` is the only source of the scenarios. Each run copies it to the LangSmith dataset `german-practice-scenarios` before it starts. If the file changed, the dataset gets a new version.
2. Each example has the scenario as its inputs: the persona, the learner kind, the history, and the number of turns. Each example is in the split `scripted` or `ai`.
3. The runner calls `aevaluate` from the `langsmith` package. The target function plays one scenario (section 2). The suite sets the splits and `num_repetitions` (section 3.4).
4. Row evaluators compute the metrics of one scenario, and the cost of the scenario (section 7).
5. Summary evaluators compute the metrics over all scenarios of the run. The SPEC §11 targets use these values.
6. The experiment metadata has the suite, the model profile, the model of each call, the prompt version of each call, and the judge model. It also has the model IDs that the provider reported in its responses (section 12). LangSmith adds the git commit and the branch.

The tutor calls in a run send their own traces (`DESIGN-M1.md` §3.3). Each trace has the learner ID of its scenario, so LangSmith also shows the turns of one scenario as one thread.

### 6.2 Judge datasets and experiments

1. The files in `evals/labels/` are the only source of the labels. `evals judge-check` copies each set to a LangSmith dataset, `german-practice-judge-<judge>`, before it starts. Each item is in the split `dev` or `test` of the dataset (section 5.1).
2. It calls `aevaluate` on one split. The target function is the judge. A row evaluator compares the output of the judge with the label.
3. A summary evaluator computes the agreement of the judge and its confidence interval. SPEC §11 uses the value of the `test` split.
4. The experiment metadata has the judge model and the prompt version of the judge.

### 6.3 When LangSmith is not available

The runner gets the scenarios and the baseline from LangSmith, and records the scores there. Thus a run needs LangSmith. If LangSmith is not available, the run stops and shows the cause. In CI, the job then posts no results (section 9.2).

The raw results of earlier runs stay in their run folders and in the CI artifacts (section 7.1), also when LangSmith is not available.

### 6.4 Later milestones

LangSmith has online evaluators for multi-turn threads, and annotation queues. They fit data that comes from live traces. M6 uses them for the live quality checks (SPEC §10, evaluation 12).

## 7. Report

Each run writes `evals/results/<run-id>/report.md`, from the scores of its experiment. The `evals/results/` folder is not in git. The report is a short view for the terminal and for CI. LangSmith has the full results.

The report has these parts:

1. The run: the commit, the suite, the model profile, and the prompt versions.
2. One row for each metric of section 4: the value, the standard deviation over the repetitions, the SPEC §11 target, the baseline value, and the difference.
3. The counts of section 4.
4. Cost: the cost of the tutor calls for each call kind, for each turn, and in total. The cost of the judges and of the AI learners is on separate lines.
5. Latency: the median and the 90th percentile of `latency_ms` for each call kind.
6. A link to the experiment, and a link to the comparison with the baseline.

The cost comes from the token counts in `ai_calls` and the prices in `config/prices.toml`. The prices file has the input and output price per million tokens for each model string. Take the prices from the price page of each provider, and write the date of the prices in the file. If a model has no price, the report shows "no price" for its cost.

The runner computes the cost itself, and records it as scores. The cost in the LangSmith experiment stats also contains the calls of the judges and the AI learners, so it is not the cost of the tutor.

### 7.1 Raw results

Each run also writes its raw results to `evals/results/<run-id>/`, next to `report.md`:

| File | Content |
|---|---|
| `run.json` | The run metadata of section 6.1, and the link to the experiment |
| `turns.jsonl` | One line for each turn of each scenario and repetition |
| `ai_calls.jsonl` | One line for each `ai_calls` row of the run |
| `scores.jsonl` | One line for each score of each scenario, and the summary scores |

These files are a second copy of the results. They do not depend on the retention of LangSmith (section 16, item 5). They let the developer compute a metric again, or compute a new metric for an old run. All learners in a run are simulated, so the files contain no data of real learners.

In CI, the job uploads the run folder as a workflow artifact (section 9).

## 8. Baseline

A baseline is an experiment with the metadata `baseline=true`. The `--baseline` flag adds this value. The runner accepts the flag only on `main`, with no uncommitted changes.

### 8.1 How baselines are made

CI makes the baselines (section 9.3). No person needs to remember to make them.

1. After each merge to `main` that changes the tutor, CI runs the `ci` suite with `--baseline`.
2. After each merge to `main` that changes a judge prompt, a judge model, or a labeled set, CI runs `evals judge-check --split test --baseline`.
3. The `full` suite costs more, so CI does not run it on each merge. Start the baseline workflow by hand after a change to the tutor that the `full` suite must measure. CI also runs it each week, with each model profile.
4. To show the comparison in the LangSmith UI, set the newest `full` baseline as the baseline of the dataset.

### 8.2 Which baseline a run uses

The baseline of a run must not contain changes that are not in the run. A pull request can start from an older commit of `main`. The newest baseline on `main` can then contain other merged changes, and the comparison mixes them with the change of the pull request.

Thus the runner chooses the baseline with these rules:

1. Find the merge base of the run commit and `main`.
2. Find the experiments that have `baseline=true`, the same suite, and the same model profile.
3. Of these, use the experiment of the newest commit that is the merge base or an ancestor of it.
4. If no experiment fits, the report shows "no baseline" for each difference.

CI needs the full git history for step 3 (`fetch-depth: 0`).

### 8.3 Model versions

A provider can change the model behind a model name with no change in this repository. The metrics can then change, and the cause is not in the code.

1. In `config/models.toml` and `evals/model_profiles.toml`, use the dated snapshot ID of each model, if the provider has one. Do not use an alias that moves to a new snapshot.
2. The tutor records the model ID that the provider reported in each response (section 12).
3. If a reported model ID is different from the one in the baseline, the report shows the warning "model changed" at the top. Then a difference from the baseline can come from the model and not from the change.

### 8.4 Comparison

The report compares each metric with the baseline. In M2a, a difference that is larger than the SPEC §11 margin shows a warning. It does not block a change (SPEC §10, item 13). `evals compare <experiment> <experiment>` writes one report with two experiments side by side.

## 9. CI

Pull request #13 added `tests.yml`. M2a changes it for the `evals` package, and adds two GitHub Actions workflows: `evals.yml` and `baseline.yml`.

### 9.1 `tests.yml`

The workflow on `main` does these steps:

1. Run on each pull request and on each push to `main`.
2. Start Postgres 16 as a service container.
3. Install with `uv sync --locked --extra anthropic`.
4. Run `ruff check` and `ruff format --check` on `src` and `tests`. Run `pyright` on `src`. Issue #15 adds `tests` to pyright.
5. Run `pytest`. The smoke test (`DESIGN-M1.md` §15, item 6) has no API key here, so it does not run.

The pull request that adds the `evals` package makes these changes:

1. Add `--group evals` to the install in step 3. Without the group, pyright cannot find the `langsmith` package.
2. Add `evals` to the `ruff check` and `ruff format --check` commands in step 4.
3. Add `evals` to `[tool.pyright] include` in `pyproject.toml`.

### 9.2 `evals.yml`

1. Run on a pull request that changes one of these paths: `prompts/**`, `config/models.toml`, `src/german_practice/**`, or `evals/**`.
2. Check out the full git history (`fetch-depth: 0`), for the choice of the baseline (section 8.2).
3. Start Postgres 16 as a service container.
4. Install with `uv sync --locked --extra anthropic --group evals`.
5. Run `evals run --suite ci`. The runner gets the baseline from LangSmith (section 8).
6. Write `report.md` to the job summary, and post it as a comment on the pull request.
7. Upload the run folder as a workflow artifact, with `retention-days: 90` (section 7.1). Do this step also when an earlier step fails.
8. Fail the job only when the harness fails, or when LangSmith is not available. A metric below its target or outside its margin does not fail the job in M2a.

The workflow needs two repository secrets: `ANTHROPIC_API_KEY` and `LANGSMITH_API_KEY`. The `ci` suite uses only the Anthropic profile, so it does not need `OPENAI_API_KEY`. A new push to the same pull request cancels the run that is in progress.

M2b changes step 8, so that a result below its target or outside its margin fails the job.

### 9.3 `baseline.yml`

1. Run on each push to `main` that changes one of the paths of section 9.2.
2. Also run by hand (`workflow_dispatch`), with the suite and the model profile as inputs.
3. Also run each week (`schedule`), with the `full` suite and each model profile.
4. Start Postgres 16 as a service container.
5. Install with `uv sync --locked --extra anthropic --extra openai --group evals`.
6. On a push, run `evals run --suite ci --baseline`. If the push changes `evals/prompts/judge_*.md`, `evals/labels/**`, or `JUDGE_MODEL`, also run `evals judge-check --split test --baseline`.
7. On a manual run or a weekly run, run `evals run` with the suite and the profile, and `--baseline`.
8. Upload each run folder as a workflow artifact, with `retention-days: 90`.

The workflow uses the same secrets as `evals.yml`, and also `OPENAI_API_KEY` for the OpenAI profile (section 10). A manual run or a weekly run with a profile whose key is missing fails at the start, before it plays a scenario. Only one baseline run is active at a time. A new run waits until the earlier run is complete, so that the baselines keep the order of the commits.

## 10. Two providers

The model of each call comes from the configuration (`DESIGN-M1.md` §3.1). The runner takes `--models <profile>`. A profile in `evals/model_profiles.toml` sets `CHECK_MODEL`, `QUESTION_MODEL`, and `WHY_MODEL`.

```toml
# Use the dated snapshot ID of each model, if the provider has one (section 8.3).
[anthropic]
check = "anthropic:claude-haiku-5-5"
question = "anthropic:claude-haiku-5-5"
why = "anthropic:claude-haiku-5-5"

[openai]
check = "openai:<model>"
question = "openai:<model>"
why = "openai:<model>"
```

`pyproject.toml` has only an `anthropic` extra. M2a adds an `openai` extra with the `langchain-openai` package. A run with the OpenAI profile needs this extra (section 9.3).

Use one OpenAI model for the three calls. Choose a model in the same price and speed class as Claude Haiku 5.5, so that the comparison is fair. Write its dated snapshot ID in this section before the first `full` run with this profile (section 16, item 7).

Run the `full` suite one time with each profile. `evals compare` writes one report with the two experiments side by side. The LangSmith comparison view also shows them. The provider settings in `config/models.toml` may need a section for each provider, if a setting does not work on both.

This replaces the OpenAI smoke test of `DESIGN-M1.md` §18.1.

## 11. Items from DESIGN-M1 §18.1

### 11.1 Repeated topic check

As written in `DESIGN-M1.md` §18.1. The check records `outcome=ok_repeated_topic` in `ai_calls`. Migration 002 adds this value (section 12). The report counts these outcomes (section 4).

### 11.2 Prompt hub: not planned

`DESIGN-M1.md` §18.1 planned a copy of the prompts in the LangSmith prompt hub. M2a does not make it. The app reads the prompts from git only (`DESIGN-M1.md` §11.1), so the hub would be a second copy that can be different from git. The experiment metadata and the trace metadata already have the prompt version of each call (section 6.1). To change a prompt in the Playground, open a trace of the call in the Playground. This does not need the hub.

## 12. Data model and the eval database

Migration `002_tool_calls.sql`:

1. Add `ok_repeated_topic` to the values of `ai_calls.outcome`.
2. Add `ai_calls.tools jsonb NOT NULL DEFAULT '[]'`. It has one item for each tool call that the model asked for: `{"name": ..., "args": {...}}`. It has no tool results, because a result contains learner answers.
3. Add `ai_calls.provider_model text`. It has the model ID that the provider reported in its response. It is empty if the response has no model ID. The `model` column keeps the model string of the configuration.

`llm.py` fills `tools` from the tool calls of the question agent. The tool call judge reads it. `llm.py` fills `provider_model` from the metadata of the response. Section 8.3 uses it.

The runs use a separate database, `german_practice_eval`, in the same Postgres. `scripts/create_eval_db.sql` makes it. The runner never uses the database of the CLI. Each scenario makes a new learner, so the runs do not need a reset.

## 13. Project layout

```
evals/
    __main__.py          # evals run | judge-check | compare
    runner.py            # the target function and aevaluate (sections 2 and 6)
    learners.py          # scripted and AI learners (section 3)
    seed.py              # seeded history (section 3.3)
    metrics.py           # code metrics (section 4)
    judges.py            # the three judges (section 5)
    report.py            # report.md (section 7)
    cost.py              # prices and cost (section 7)
    personas.yaml
    scenarios.yaml
    model_profiles.toml
    histories/
    labels/
    prompts/             # learner.md, judge_lesson.md, judge_tool_call.md, judge_topics.md
    results/             # not in git
config/prices.toml
migrations/002_tool_calls.sql
scripts/create_eval_db.sql
.github/workflows/tests.yml
.github/workflows/evals.yml
.github/workflows/baseline.yml
```

The `evals` package is not part of the app. The app does not import it. Its dependencies (`langsmith`) are in an `evals` dependency group in `pyproject.toml`. The `openai` extra has the OpenAI provider package (section 10).

## 14. Tests

1. Unit tests for the scripted learner: each decision rule, in the order of section 3.1, and the action for each question type.
2. Unit tests for each code metric in section 4, with fixed turn lists. Include the "no data" case.
3. Unit tests for the cost: a model with a price, and a model with no price.
4. A test that writes a seeded history and checks that `Practice` sees it.
5. A test of the target function on a short scenario (5 turns), with the fake chat model of `tests/fakes.py`. It makes no AI calls and does not use LangSmith. Then a test of the row and summary evaluators on its output.
6. A test that the `tools` column records the name and the arguments of each tool call, also for a call that the tool limit blocked.
7. The repeated topic test of `DESIGN-M1.md` §18.1.
8. Unit tests for the choice of the baseline (section 8.2): a baseline on the merge base, a baseline only on an ancestor, a newer baseline that is not an ancestor, and no baseline.
9. A test that `provider_model` records the model ID of the response, and a test of the "model changed" warning.
10. A test that the target function of item 5 writes the raw result files of section 7.1.

## 15. Done criteria for M2a

1. `evals run --suite ci` plays all scripted scenarios and writes a report with all metrics of section 4, the cost, and the latency.
2. Each run is a LangSmith experiment, with the metadata of section 6.1 and the scores of section 4. Each run also writes the raw result files of section 7.1.
3. `tests.yml` runs on each pull request. `evals.yml` runs on a pull request that changes a prompt, posts the report, and uploads the run folder.
4. The three judges have labeled sets with a `dev` split and a `test` split. `evals judge-check` runs each judge as a LangSmith experiment, and shows its agreement, the confidence interval, and each disagreement.
5. The `full` suite runs with the Anthropic profile and the OpenAI profile, and `evals compare` shows the two experiments.
6. `baseline.yml` made a baseline experiment on `main` for each suite and each model profile, and for each judge. The runner chooses the baseline from the merge base (section 8.2).
7. Each of issues #6, #8, #9, and #11 has the result of the first `full` baseline, or a note that the report does not measure it yet.
8. The SPEC §11 targets for evaluations 5 to 9 are reviewed with the M2a results. Proposed changes go to the SPEC after approval.
9. The repeated topic check works.
10. All tests in section 14 and in `DESIGN-M1.md` §15 pass.

### 15.1 Changes to the tutor after M2a

M2a does not change the tutor for issues #6, #8, #9, and #11. A harness that measures its own changes in the same milestone is not yet tested. Thus an error in the harness and an error in the change can hide each other.

After M2a is done:

1. Make one pull request for each issue.
2. Let `evals.yml` compare each pull request with the baseline.
3. Copy the result of the report to the issue.
4. After the merge, `baseline.yml` makes the next baseline.

## 16. Open design questions

1. Structured output: compare `ToolStrategy` and `ProviderStrategy` (`DESIGN-M1.md` §17). The provider profiles (section 10) can add a setting for the strategy. Decide after the first provider comparison.
2. Variation: 3 repetitions may not make the results stable enough for the SPEC §11 margins. Read the standard deviation of each score in the first `full` runs, and change `num_repetitions` if necessary.
3. Price of a CI run: measure the cost of the `ci` suite in the first runs. If it is too high, run fewer turns in CI.
4. Teacher labels (M2b): a teacher who does not use git cannot label in YAML. Compare a LangSmith annotation queue, with an export to git, and a simple labeling page.
5. Retention: find the retention of experiments and their traces on the LangSmith plan. The CI artifacts keep the raw results for 90 days (section 7.1). Decide if a baseline needs a longer record, for example in a storage bucket.
6. Weekly `full` runs: measure their cost in the first weeks (section 9.3). If it is too high, run them each month, or with one model profile.
7. OpenAI model: choose the model of the OpenAI profile (section 10). Decide before done criterion 5.
8. Variation in the `ci` suite: the `ci` suite runs each scenario one time, and the tutor is not deterministic. The spread of a score from run to run can be larger than its SPEC §11 margin, for example 5 points for tool calls and 2 points for duplicate topics. Then the comparison with the baseline shows false warnings in M2a, and blocks changes in error in M2b. Run the `ci` suite 3 times on the same commit, and compare the spread of each score with its margin. If the spread is larger, change the margin, the number of turns, or `num_repetitions` of the `ci` suite. Decide before M2b.
