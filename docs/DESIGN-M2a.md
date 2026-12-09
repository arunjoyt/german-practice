# German Practice: M2a Technical Design (Eval harness)

Status: Implemented (2026-12-09)

This document describes how M2a works. `SPEC.md` (v1.20) describes what the product does. `DESIGN-M1.md` describes the tutor. If this document and `SPEC.md` do not agree, `SPEC.md` is correct. The ADRs in `adr/` record the reasons for the main decisions.

## 1. Scope

M2a is the eval harness for evaluations 5 to 9, with no teacher (SPEC §13). The developer runs the automatic check, and CI checks that its report is for the current code. The check does not block a change.

In scope:

- Simulated learners: scripted learners for the `ci` suite, and AI learners for the `full` suite (section 3).
- The metrics of the SPEC §11 rows for evaluations 5 to 9 (section 4).
- Three AI judges, each with a labeled set that has a dev split and a test split (section 5).
- LangSmith datasets and experiments, and a raw copy of the results of each run (sections 6 and 7).
- Baselines that the developer makes on `main`, and a comparison with the baseline (section 8).
- A CI check that each eval pull request has a report for its current code, and a branch that keeps the raw results (section 9).
- The repeated topic check from `DESIGN-M1.md` §18.1 (section 11).

Out of scope: a comparison of two model providers (section 10), evaluations 1 to 4, the teacher labels, the check that blocks a change (M2b), evaluation 10 (real learners), evaluation 11 (speed in the chat page, M3), and evaluation 12 (live checks, M6). The tutor changes for issues #6, #8, #9, and #11 come after M2a (section 15.1).

## 2. How a run works

1. `aevaluate` gets the scenarios of the suite from the LangSmith dataset. It calls the target function one time for each scenario and each repetition, with a maximum of 4 at a time.
2. The target function makes a new learner in the eval database, and writes the seeded history of the scenario, if it has one.
3. It plays the turns in order through the `Practice` class (`DESIGN-M1.md` §13). It uses no other part of the app.
4. It returns the turns and the `ai_calls` rows of the learner.
5. The evaluators compute the metrics, and the judges score the turns that need a judge.
6. LangSmith records the scores as an experiment. The runner writes the report and the raw results.

The harness does not use the multi-turn simulator of `openevals`. That simulator sends chat messages, but the tutor uses question cards, and the metrics need the structured turns from the database.

## 3. Simulated learners

### 3.1 Scripted learners

A scripted learner makes no AI call. A persona in `evals/personas.yaml` decides each result:

```yaml
- id: haben_sein
  level: A2                       # the highest difficulty that the learner answers correctly
  weak:                           # a topic rule matches the topic label, an answer rule an accepted answer
    - topic: "perfekt|auxiliary|haben.*sein"
    - answer: "\\b(bin|bist|ist|sind|seid)\\b"
  wrong_until: 0                  # optional: wrong on all questions up to this turn
  free_write:                     # a fixed answer for each difficulty from A1 to level
    A1: "Ich wohne in Berlin und arbeite in einem Büro."
    A2: "Gestern bin ich mit dem Bus zur Arbeit gefahren."
```

The decision is wrong if one of these rules applies:

1. The turn is `wrong_until` or lower.
2. The difficulty is higher than `level`.
3. A `weak` rule matches.

Otherwise the decision is correct. The runner checks the rules in this order. It records the number of the first rule that applies as `persona_rule` in `turns.jsonl`, or empty for a correct decision.

A persona has a `free_write` answer for each difficulty from A1 to its `level`. The runner checks this when it reads `personas.yaml`. If an answer is missing, the runner stops before the run starts.

| Question type | Correct | Wrong |
|---|---|---|
| `fill_gap`, `translate` | Send the first accepted answer (exact match, no AI call) | Tap "I don't know" |
| `free_write` | Send the `free_write` answer of the difficulty (the check call decides) | Tap "I don't know" |

Only the runner reads the accepted answers from the `turns` table. The tutor and `Practice` do not change. A scripted wrong answer is always "I don't know", so the feedback metrics come from AI learners only. The metrics always use the result that the app recorded, not the decision of the persona.

The report counts the `free_write` turns where the persona decided correct and the app recorded wrong. A high count shows a check call that is too strict, or a persona answer that does not fit the question.

### 3.2 AI learners

An AI learner is a model from `LEARNER_MODEL` that plays a persona, with the prompt `evals/prompts/learner.md`. It sees only the question card. Its calls write no `ai_calls` rows, and the report shows their cost on a separate line. AI learners cost more and give different results in each run, so they run only in the `full` suite.

### 3.3 Seeded history

A scenario can start with earlier turns from a file in `evals/histories/`. The runner writes them directly to `turns`, with `source=tutor` and an `asked_at` in the past. Seeded histories make the cases that a short run cannot make, for example a mistake topic that is older than the last 10 answers.

### 3.4 Scenarios and suites

| Scenario | Persona | Kind | History | Main evaluations |
|---|---|---|---|---|
| `a1_beginner` | Level A1 | scripted | none | 5, 6, 9 |
| `b1_steady` | Level B1 | scripted | none | 5, 6 |
| `always_correct` | Level B2 | scripted | none | 6 |
| `struggling` | Level A1, `wrong_until: 10` | scripted | none | 6 |
| `haben_sein` | Level A2, weak on perfekt with sein | scripted | none | 5, 7 |
| `dative_weak` | Level A2, weak on the dative | scripted | none | 7 |
| `old_mistakes` | Level A2 | scripted | 40 turns, open mistake topics older than 10 turns | 7, 8 |
| `long_history` | Level B1 | scripted | 80 turns over 30 days | 8, 9 |
| `ai_a1` | Level A1, typical beginner mistakes | ai | none | 5 |
| `ai_b1` | Level B1 | ai | none | 5 |
| `ai_haben_sein` | Level A2, confuses haben and sein | ai | none | 5, 7 |

Each scenario plays 30 turns. The `ci` suite runs the `scripted` split one time. The `full` suite runs all scenarios 3 times, for manual runs and the weekly baselines.

## 4. Metrics

Each SPEC §11 row for evaluations 5 to 9 is one metric.

| SPEC §11 row | Computed by | Data |
|---|---|---|
| Turns in which the tutor gives a lesson | Lesson judge | Question text of all turns, and feedback of AI learner turns |
| Feedback longer than two sentences | Code: a sentence count | Feedback of AI learner turns |
| Different topics in 30 questions | Code: the normalized labels (`DESIGN-M1.md` §8.1) | All scenarios |
| After 3 wrong answers in a row, the same or a lower difficulty | Code | All scenarios |
| After 5 correct answers in a row, a higher difficulty in the next 3 (except at B2) | Code | All scenarios |
| Topics with a wrong answer that come back in the next 15 questions | Code | All scenarios |
| Questions on mistake topics, in 20 questions | Code: the mistake topics before each question (`DESIGN-M1.md` §4.3) | All scenarios |
| Turns with a tool call | Code: `ai_calls.tool_calls` | All scenarios |
| Tool calls with the correct tool and search terms that fit | Tool call judge | All tool calls |
| Duplicate topics | Duplicate topic judge | The topic labels of each learner |

The report also shows counts with no target: the question types (issue #6), questions that are not valid on the first and the second try (`DESIGN-M1.md` §8.2), safe questions, repeated topics (section 11), and questions that differ from an earlier question by one word (issue #8).

A metric with no data in a run shows "no data", not 0% or 100%.

## 5. Judges

A judge is an AI call from `JUDGE_MODEL` that scores text that the tutor wrote. Use a larger model than the tutor, so that the judge does not share the mistakes of the tutor model. Each judge has a prompt in `evals/prompts/` and a Pydantic output schema. Each judge prompt puts the fixed text first and the item after it.

Use `anthropic:claude-sonnet-5-5` with the effort `low` for all judges. The judges are most of the cost of a run (section 16, item 4). Use a higher effort or a larger model only if `judge-check` on the `dev` split shows a better agreement.

`evals/judge.toml` has the provider settings of the judges, such as the effort. A judge key is a hash of the model string, these settings, the judge prompt, and the labels of the judge.

| Judge | Input | Output |
|---|---|---|
| Lesson | One question text or one feedback text, with its question type and difficulty. A feedback text also has its question text and the learner answer. | `lesson: bool`, `reason: str` |
| Tool call | The input of the question call, the tool name and arguments, and the question that followed | `correct_tool: bool`, `terms_fit: bool`, `reason: str` |
| Duplicate topics | All topic labels of one learner | Groups of labels that mean the same thing |

A lesson explains a general rule, or lists forms, beyond what the learner needs for this one answer. An explanation before the learner answers is also a lesson. A short hint such as "(gehen, Perfekt)" is not a lesson.

The judge needs the question and the learner answer to know what the learner needs for a feedback text. For example, the haben/sein rule is not a lesson after "habe gegangen". The same rule is a lesson after "bin gangen", because the mistake is in the participle. If the learner tapped "I don't know", the learner answer is empty.

The lesson judge scores each text in a separate call, so that the items are independent and the labeled set has the same items as a run.

The tool call judge gets its input from `_question_input` in `tutor.py`, the same function as the tutor.

### 5.1 Labeled sets

M2a has no teacher, so the developer labels the sets in `evals/labels/` as YAML.

| Judge | Items from | Dev | Test |
|---|---|---|---|
| Lesson | AI learner runs, with some written lessons added | 30 | 60 |
| Tool call | `old_mistakes` and `long_history` runs | 25 | 50 |
| Duplicate topics | Topic lists from runs, with known duplicates | 10 lists | 20 lists |

Each item has the same fields as the input of its judge (section 5). A lesson item for a feedback text thus has the question text and the learner answer.

The developer writes the judge prompts and also the labels. The splits stop a prompt from fitting the labels:

1. Put each item in `dev` or `test` at random, before you read the judge output on it.
2. Change a judge prompt with the `dev` split only.
3. Run `evals judge-check --split test` only to measure a finished prompt.
4. If a `test` item shows a problem, move it to `dev`, and label a new `test` item.

The agreement of a judge depends on its output:

- **Lesson:** an item agrees if the judge and the label give the same `lesson` value.
- **Tool call:** an item agrees if the judge and the label give the same `correct_tool` value and the same `terms_fit` value. `judge-check` also shows the agreement for each value.
- **Duplicate topics:** a pair of labels is a duplicate pair if a group contains both labels. The agreement is the number of duplicate pairs of both the judge and the label, divided by the number of duplicate pairs of the judge or the label. `judge-check` adds the pairs of all lists of the split. A judge that finds no duplicates thus gets 0, not a high value. This agreement is stricter than the agreement of the other judges. A judge that is correct on 95% of the pairs that it finds, and finds 95% of the pairs of the label, gets about 90%. `judge-check` also shows these two values, the precision and the recall.

`evals judge-check` shows the agreement, its 95% confidence interval, and each item where the judge and the label do not agree. For the lesson and tool call judges, the interval is a Wilson interval, because each item agrees or does not agree. For the duplicate topics judge, the agreement is not a proportion of independent items, so the interval is a bootstrap that resamples whole lists (1,000 samples). The agreement on `test` is the value for the SPEC §11 target (90%). The report marks the scores of each judge with one of these states:

| State | Condition |
|---|---|
| `tested` | The lower end of the interval is 90% or more. |
| `tested, small set` | The agreement is 90% or more, and the lower end of the interval is less than 90%. |
| `not tested` | The agreement is less than 90%, or the judge has no `test` result. |

A run uses the `test` result of a judge only if the result has the same judge key. Otherwise the state is `not tested`.

In M2a, the states only mark the scores in the report. M2b decides which state lets a judge block a change (section 16, item 9).

A `test` split of 60 items gives `tested, small set` for most judges. Add `test` items to get `tested`. The lesson judge scores are also marked "developer labels only", because SPEC §10 item 13 needs a teacher's `test` split for them (M2b).

## 6. LangSmith

Git has the inputs and LangSmith has the results (ADR 0009).

1. Each run copies `evals/scenarios.yaml` to the dataset `german-practice-scenarios`. Each example is in the split `scripted` or `ai`.
2. `evals judge-check` copies each labeled set to `german-practice-judge-<judge>`, with the splits `dev` and `test`.
3. Row evaluators compute the metrics and the cost of one scenario. Summary evaluators compute the metrics over the run. The SPEC §11 targets use the summary values.
4. The experiment metadata has the suite, the model and prompt version of each call, the judge key and the settings of each judge, and the model IDs from the provider responses (section 12). LangSmith adds the commit and the branch.
5. Each tutor trace has the learner ID of its scenario (`DESIGN-M1.md` §3.3), so LangSmith shows a scenario as one thread.

A run needs LangSmith. If LangSmith is not available, the run stops and shows the cause.

## 7. Report

Each run writes `evals/results/<run-id>/report.md`. The folder is not in git. The report has:

1. The commit, the suite, the model of each call, and the prompt versions.
2. One row for each metric: the value, the standard deviation, the SPEC §11 target, the baseline value, and the difference.
3. The counts of section 4, and the `free_write` turns where the persona and the app do not agree (section 3.1).
4. The cost of the tutor calls for each call kind, for each turn, and in total. The judges and the AI learners are on separate lines, one for each judge, with the number of calls and the input and output tokens.
5. The median and the 90th percentile of `latency_ms` for each call kind.
6. Links to the experiment and to the comparison with the baseline.

The runner computes the cost from the token counts in `ai_calls` and the prices in `config/prices.toml`. Write the date of the prices in the file. A model with no price shows "no price". The LangSmith cost stats also include the judges and the AI learners, so the runner records its own cost as scores.

### 7.1 Raw results

Each run also writes `run.json` (the metadata and the experiment link), `turns.jsonl`, `ai_calls.jsonl`, and `scores.jsonl` to its run folder. These files let the developer compute a metric again for an old run, also after LangSmith deletes it. All learners are simulated, so the files contain no data of real learners. `evals post` pushes the run folder to the `eval-results` branch (section 9.4).

## 8. Baseline

A baseline is an experiment with the metadata `baseline=true` and `baseline_commit`. `baseline_commit` is a commit on the first-parent history of `main`. The developer makes a baseline in one of two ways (section 9.3):

1. `evals run --baseline` runs a suite on `main`. The runner accepts `--baseline` only on `main`, with no uncommitted changes. `baseline_commit` is the run commit.
2. `evals post <run folder> --baseline` marks the run of a merged pull request as a baseline. It does not run the suite again. It accepts the run only when all these conditions are true:
    1. The current branch is `main`, with no uncommitted changes.
    2. The code key of the run is the code key of `HEAD` (section 9.1).
    3. The run commit is an ancestor of `HEAD`.
    4. The experiment of the run is not a baseline already.

    `baseline_commit` is `HEAD`. If a condition is false, the command stops and tells the developer to use `evals run --baseline`.

Two runs with the same code key have the same inputs. A new run on `main` gives only one more sample of the same code, so item 2 saves the cost and the time of that run.

### 8.1 Which baseline a run uses

The runner finds the merge base of the run commit and `origin/main` (ADR 0007). From the merge base, it goes back along the first-parent history of `main`. It uses the first commit that is the `baseline_commit` of a baseline with the same suite. If that commit has more than one such baseline, the runner uses the newest. The order of the commits, not the time of the runs, selects the baseline: a pull request run that is older than another baseline can still be the correct baseline after its merge. The runner fetches `origin/main` before it finds the merge base, so an old local `main` does not give an old baseline. If the fetch fails, the run stops and shows the cause. If no baseline fits, the report shows "no baseline". To show the comparison in the LangSmith UI, set the newest `full` baseline as the baseline of the dataset.

### 8.2 Model versions

A provider can change the model behind a model name, and the metrics then change with no change in the code.

1. Use the dated snapshot ID of each model in `config/models.toml`, if the provider has one.
2. The tutor records the model ID from each response (section 12).
3. If a model ID is different from the baseline, the report shows "model changed" at the top.

### 8.3 Comparison

A difference larger than the SPEC §11 margin shows a warning. In M2a it does not block a change (SPEC §10, item 13).

## 9. CI

The evals run on the developer's machine, not in CI. CI makes no AI call and has no API keys. It checks that a pull request has an eval report for its current code (ADR 0010).

| Workflow | Runs on | Does | Fails when |
|---|---|---|---|
| `tests.yml` | Each pull request, each push to `main` | Lint, format, pyright, and pytest, with Postgres 16 | A check fails |
| `evals.yml` | A pull request that changes `prompts/**`, `config/**`, `src/german_practice/**`, `evals/**`, `data/**`, `migrations/**`, or `uv.lock` | Computes the code key of the head commit. Finds the newest report comment on the pull request and compares the keys. Writes the result and a link to the comment in the job summary. | No valid report comment has the code key of the head commit |

In M2a, `evals.yml` is not a required check in the branch protection of `main`. A failed check shows that the report is missing or old, but it does not block a merge. M2b decides if it becomes a required check (section 16, item 11).

### 9.1 Code key

The code key is the SHA-256 of the git object IDs of the seven paths that `evals.yml` watches, in the order of the table. These paths contain all the inputs that change a report: the prompts, the models and the prices, the tutor, the evals, the starter questions, the database schema, and the locked dependency versions. `evals run` writes the code key to `run.json` and at the top of `report.md`. If one of these paths has uncommitted changes, the run has no code key, and its report cannot pass the check.

### 9.2 Report comment and results branch

`evals post <run folder>` does these steps:

1. It posts `report.md` as a comment on the pull request of the current branch. The comment starts with the hidden line `<!-- evals-report code-key=<key> suite=<suite> -->`.
2. It pushes the run folder to `results/<run-id>/` on the `eval-results` branch (section 9.4).
3. It runs the newest `evals.yml` run of the branch again.

On `main`, `evals post` does only step 2, because there is no pull request.

The check accepts a report from the `ci` suite or the `full` suite. It accepts only a comment whose author is the owner or a collaborator of the repo.

A merge of `main` into the branch that changes a watched path also changes the code key. The developer must then run the evals again.

### 9.3 Baselines

The developer makes the baselines on `main`, and posts each run with `evals post`:

1. After each merge that changes a watched path, make a `ci` baseline:
    1. If the newest report on the pull request has the code key of `HEAD`, mark its run: `evals post <run folder> --baseline`.
    2. If not, run `evals run --suite ci --baseline`, and post the run with `evals post`.
2. Each week: the `full` suite with `--baseline`, and `judge-check --split test --baseline` for each judge whose key is different from the key of its newest judge baseline.

If the developer forgets a baseline, a pull request gets an older baseline or "no baseline" (section 8.1).

### 9.4 Results branch

The `eval-results` branch keeps the raw results of each posted run, with no time limit (ADR 0009). It is an orphan branch: it shares no commits with `main`, and nothing merges it into `main`. `evals post` pushes to it directly. It is the only branch that gets pushes but no pull request. A `ci` run folder is about 40 KB compressed.

Rules for these workflows:

1. The pull request that adds `evals` adds it to the ruff commands, to `[tool.pyright] include`, and adds `--group evals` to the install of `tests.yml`.
2. `evals.yml` reads only the trees of the head commit, so it does not need the full history. The runner on the developer's machine chooses the baseline from the merge base with `origin/main` (section 8.1, ADR 0007).
3. `evals.yml` uses no secrets. It uses only `GITHUB_TOKEN`, with `pull-requests: read`.
4. A new push cancels the `evals.yml` run in progress.

In M2b, `evals.yml` also fails when the report shows a metric below its target or outside its margin (section 16, item 11).

## 10. Two providers

Removed. SPEC v1.21 removed the comparison of two model providers from M2a. The tutor uses the models in `config/models.toml`. Issue #45 keeps the conditions to add a second provider again.

## 11. Items from DESIGN-M1 §18.1

1. **Repeated topic check:** as written in `DESIGN-M1.md` §18.1. The check records `outcome=ok_repeated_topic` in `ai_calls`, and the report counts these outcomes.
2. **Prompt hub:** not planned (ADR 0005).

## 12. Data model and the eval database

Migration `002_tool_calls.sql`:

1. Add `ok_repeated_topic` to the values of `ai_calls.outcome`.
2. Add `ai_calls.tools jsonb NOT NULL DEFAULT '[]'`, with one `{"name": ..., "args": {...}}` item for each tool call that the model asked for. It has no tool results, because a result contains learner answers.
3. Add `ai_calls.provider_model text`, with the model ID from the provider response, or empty. The `model` column keeps the model string of the configuration.

`llm.py` fills both columns. The runs use a separate database, `german_practice_eval`, that `scripts/create_eval_db.sql` makes. The runner never uses the database of the CLI. Each scenario makes a new learner, so the runs need no reset.

## 13. Project layout

```
evals/
    __main__.py          # evals run | post | judge-check
    runner.py            # the target function and aevaluate
    learners.py          # scripted and AI learners
    seed.py              # seeded history
    metrics.py           # code metrics
    judges.py            # the three judges
    report.py            # report.md and the raw results
    cost.py              # prices and cost
    ci.py                # the code key and evals post
    personas.yaml, scenarios.yaml, judge.toml
    histories/, labels/
    prompts/             # learner.md, judge_lesson.md, judge_tool_call.md, judge_topics.md
    results/             # not in git
config/prices.toml
migrations/002_tool_calls.sql
scripts/create_eval_db.sql
.github/workflows/evals.yml
```

The app does not import `evals`. Its dependency (`langsmith`) is in an `evals` dependency group.

## 14. Tests

None of these tests makes an AI call or uses LangSmith.

1. The scripted learner: each decision rule in order, `persona_rule`, the action for each question type, and the `free_write` check in `personas.yaml`.
2. Each code metric with fixed turn lists, and the "no data" case.
3. The cost of a model with a price and of a model with no price.
4. A seeded history that `Practice` sees.
5. The target function on a 5-turn scenario with the fake chat model of `tests/fakes.py`, then the evaluators and the raw result files on its output.
6. The `tools` column, also for a tool call that the tool limit blocked.
7. The repeated topic test of `DESIGN-M1.md` §18.1.
8. The baseline choice: on the merge base, only on an ancestor, a newer baseline that is not an ancestor, no baseline, a local `main` that is older than `origin/main`, the first-parent order when two baselines are on different commits, and `evals post --baseline` with each of its four conditions.
9. `provider_model`, and the "model changed" warning.
10. The judge key changes when the model, a setting, the prompt, or a label changes.
11. The code key: the same key for the same trees, a new key for a change in each watched path, and no key with uncommitted changes.
12. The report comment check: a key that matches, the newest comment wins, and a comment from an author who is not a collaborator fails.

## 15. Done criteria for M2a

1. `evals run --suite ci` plays all scripted scenarios and writes a report with all metrics of section 4, the cost, and the latency.
2. Each run is a LangSmith experiment with the metadata of section 6, and writes the raw results of section 7.1.
3. On a pull request that changes a prompt, `evals post` posts the report and pushes the run folder to `eval-results`. `evals.yml` passes only when a report has the code key of the head commit.
4. Each judge has a labeled set with both splits. `evals judge-check` shows its agreement, the confidence interval, and each disagreement.
5. The `full` suite runs with the AI learners.
6. The developer made a baseline on `main` for each suite and each judge.
7. Each of issues #6, #8, #9, and #11 has the result of the first `full` baseline, or a note that the report does not measure it yet.
8. The SPEC §11 targets for evaluations 5 to 9 are reviewed with the M2a results. Proposed changes go to the SPEC after approval.
9. The repeated topic check works.
10. All tests in section 14 and in `DESIGN-M1.md` §15 pass.

### 15.1 Changes to the tutor after M2a

M2a does not change the tutor (ADR 0008). After M2a, make one pull request for each of issues #6, #8, #9, and #11. Run the evals, post the report, and copy the comparison with the baseline to the issue.

## 16. Open design questions

1. Removed (SPEC v1.21): structured output on two providers.
2. Variation in the `full` suite: read the standard deviation of each score in the first runs. Change `num_repetitions` if 3 is not stable enough for the SPEC §11 margins.
3. Variation in the `ci` suite: it runs each scenario one time, so the spread from run to run can be larger than a margin. Run it 3 times on one commit and compare the spread with each margin. If the spread is larger, change the margin, the turns, or the repetitions. Decide before M2b.
4. Cost: the estimate (2026-12-04) is $1.55 for a `ci` run and $8.40 for a `full` run. The judges are about 90% of the cost. Appendix A shows the calls, the token counts, and which counts are measured. Measure the cost of the first `ci` and `full` runs. If it is too high, change these items, in this order:
    1. Cache the judge prompts (item 8).
    2. Run fewer turns in the `ci` suite.
5. Retention: find the retention of experiments and traces on the LangSmith plan. The raw results stay on the `eval-results` branch (section 9.4). Decide if a baseline also needs a longer LangSmith record.
6. Removed (SPEC v1.21): the OpenAI model.
7. Teacher labels (M2b): a teacher who does not use git cannot label in YAML. Compare a LangSmith annotation queue with an export to git, and a simple labeling page.
8. Caching: M2a does not cache prompts. After the first `ci` run, compare the measured judge cost with Appendix A. Decide whether to cache the judge prompts, and write an ADR for the decision.
9. Judge state for blocking (M2b): SPEC §10 item 13 lets a judge block a change only when it meets its target. Decide if that needs `tested`, or `tested, small set` on a `test` split of a minimum size. The answer sets the size of the teacher's `test` splits. Decide before the teacher labels.
10. Target for the duplicate topics judge: with done criterion 8, check if 90% is the correct target for this agreement, from the `judge-check` results. Propose a change to the SPEC only if the results show a need.
11. Blocking in M2b: the report comes from the developer's machine, and CI checks only its code key. Decide if that is enough to block a change, or if M2b needs a CI run with API keys.

## Appendix A. Cost estimate

The estimate (2026-12-04) for one run with the models of `config/models.toml`. The tutor token counts are the medians of the `ok` rows in `ai_calls` from the M1 runs (142 calls, 2026-12-02). The other token counts are assumptions, because their prompts do not exist yet.

| Calls | Model | `ci` calls | `full` calls | Tokens per call (input / output) | Source | `ci` | `full` |
|---|---|---|---|---|---|---|---|
| Tutor | Haiku 5.5 | 240 turns | 990 turns | question 4,099 / 227, check 1,521 / 121, why 954 / 198 | measured | $0.14 | $0.58 |
| Lesson judge, question texts | Sonnet 5.5 | 240 | 990 | 1,800 / 150 | assumed | $1.22 | $5.05 |
| Lesson judge, feedback texts | Sonnet 5.5 | 0 | 270 | 1,900 / 150 | assumed | $0 | $1.43 |
| Tool call judge | Sonnet 5.5 | 10 | 30 | 5,800 / 150 | assumed | $0.13 | $0.39 |
| Duplicate topics judge | Sonnet 5.5 | 8 | 33 | 2,000 / 300 | assumed | $0.06 | $0.23 |
| AI learner | Sonnet 5.5 (assumed) | 0 | 270 | 1,000 / 50 | assumed | $0 | $0.68 |
| Total | | | | | | $1.55 | $8.36 |

Notes:

1. Prices per million tokens: Haiku 5.5 $0.10 input and $0.50 output, Sonnet 5.5 $2 input and $10 output. No call uses caching.
2. Sonnet 5.5 cannot turn off thinking, also with the effort `low`. Thinking tokens are output tokens. The judge output counts include no thinking tokens, so the judge cost can be higher than the estimate. The first `ci` run measures it (section 16, item 4).
3. Each judge call includes a judge prompt of about 1,500 tokens.
4. Each turn makes 0.98 question calls, 0.31 check calls, and 0.05 why calls, from the M1 runs.
5. The M1 runs have no tool calls, so the tool call judge counts assume 5 tool calls in each `old_mistakes` and `long_history` scenario.
6. A scripted wrong answer is always "I don't know", so the feedback metrics come from AI learners only (section 4), and the `ci` suite has no feedback texts to judge. The `full` count (3 AI scenarios, 3 times, 30 turns) is the highest value.
7. `LEARNER_MODEL` has no model yet. The AI learner row assumes Sonnet 5.5.
