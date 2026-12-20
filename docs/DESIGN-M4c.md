# German Practice: M4c Technical Design (Simpler practice)

Status: Implemented v0.3 (2026-12-20). M4c is merged and tagged `m4c`. This document does not change. `ARCHITECTURE.md` describes the system as it is now.

This document describes the changes that M4c makes. `ARCHITECTURE.md` describes the system as it is now. `SPEC.md` (v1.29) describes what the product does. If this document and `SPEC.md` do not agree, `SPEC.md` is correct.

## 1. Scope

M4c makes practice simpler: only A1 gap questions, and mistake questions that come back by fixed rules (SPEC §13, item 7).

In scope:

1. **Gap questions only:** each question is an A1 sentence with one gap and its English meaning (SPEC §6.4).
2. **Mistake questions:** the app selects them by the rules of SPEC §6.2, with no AI call.
3. **The tutor:** it writes new questions and checks answers. It has no tools (SPEC §7).
4. **"Try again":** a late or not valid question shows a message and a "Try again" button (SPEC §7.1).
5. **Feedback:** a wrong answer shows "Correct answer:" and a short reason (SPEC §6.5).
6. **Removed parts:** translate and free write questions, "why?", changes of difficulty, topic labels, the tutor tools, safe questions, starter questions, and the milestone after every 10 answers.
7. **Evals:** only the `scripted` suite. The report shows the share of questions that are not valid, the AI cost, and the latency (SPEC §13).
8. **History reset:** the release deletes the old practice history of all learners once. The accounts stay (SPEC §13).

Out of scope:

- The four question judges and the answer checks with teacher labels (evaluations 1 and 2). These come in M2b.
- Feedback quality, variety, and speed (evaluations 3 to 5). These come in M6.
- A second request to the tutor before "Try again" (SPEC §12, Q4). The M4c eval runs measure the share of questions that are not valid. The team decides after M4c.
- The Settings page and account deletion by the learner. These come in M5.

## 2. How it works

```
Practice ──> next question ──> mistake rules (code) ──> due mistake question ──> new turn, copy of the question
                                      │
                                      └──> none due ──> question call (tutor) ──> question checks ──> new turn
                                                                                       │
                                                                                       └──> late or not valid ──> "Try again"
```

### 2.1 A turn

1. The learner answers the open question card, or taps "I don't know".
2. The app compares the answer with the accepted answers (exact match, SPEC §6.4). This step does not change.
3. If the answer does not match, the check call decides. The check call gives the result and, for a wrong answer, a reason. If the check call fails, the answer stays unchecked. This step does not change.
4. The app gets the next question (section 2.2).

### 2.2 The next question

Before each new question, the app applies the mistake rules of SPEC §6.2. The rules use only the turn log ([ADR 0002](adr/0002-turn-log-is-the-only-learner-record.md)):

- A mistake question is due 3 turns after its last wrong answer.
- Every 5th question is the oldest open mistake question, if there is one.

If a mistake question is due, the app makes a new turn with the same question: the same sentence, English meaning, and accepted answers. The new turn refers to the first turn of the question. This makes no AI call, and it does not count as a question that is not valid.

If no mistake question is due, the question call writes a new question.

### 2.3 The question call

The question call writes one question: a sentence with one gap, the English meaning of the full sentence, the accepted answers, and a theme. It has no tools. It writes no question type, level, or topic label.

The question call gets no turns of the learner. Thus it gets no learner answers. SPEC §12, Q3 decides in M6 if it needs its recent questions.

The code checks each question before it shows it (`DESIGN-M1.md` §8). These checks stay:

- The sentence has exactly one gap.
- The question has 1 to 5 accepted answers, and each answer has a length limit.
- The sentence has a length limit.
- The sentence does not contain an accepted answer.

The English meaning becomes a required part of the question. The checks of the topic label, the level, and a repeat of a recent question go. Variety comes in M6 (evaluation 4).

If the call is late or the question is not valid, the app saves no turn. The second request to the tutor after a question that is not valid goes. The chat shows a short message and a "Try again" button. "Try again" asks for the next question again, as a new action. The app does not try again by itself (SPEC §7.1).

### 2.4 Chat page

- The question card shows the sentence, the English meaning, the text input, the ä, ö, ü, and ß buttons, "send", and "I don't know" (SPEC §6.4).
- The "why?" button and its route go.
- The milestone after every 10 answers goes.
- A wrong answer shows "Correct answer:" and the reason. "I don't know" shows one correct answer with no reason.

The flow of the page does not change: the feedback shows first, then the next card (`DESIGN-M3.md` §2.4).

### 2.5 Limits

The daily question limit and the daily cost limit do not change (`DESIGN-M4b.md` §2.3). "Try again" checks the limits, as the next question does. The cap on "why?" attempts goes with "why?".

In M4b, each question caused at most three AI calls, so the daily question limit capped the AI cost of one learner. In M4c, a question call that fails saves no turn, and "Try again" makes a new question call. The daily question limit does not count these calls.

Thus M4c adds a cap on failed question calls for each learner in a day. At the cap, practice stops until the next day, and the app shows when the learner can continue, as at the other limits. The cap replaces the cap on "why?" attempts.

### 2.6 History reset

A database migration deletes all turns once. The learners stay, so a learner keeps the same account and learner ID. The AI call records stay for the cost records, without their link to a turn. The release that has this migration does the reset when the app starts.

The tracing service deletes the old traces after the retention days (`DESIGN-M4b.md` §2.5). The reset does not delete them.

### 2.7 Evals

The `scripted` suite plays scripted learners through `Practice`, as now. Its report shows three values, with no target and no block:

- The share of questions that are not valid.
- The AI cost.
- The latency of each AI call.

The share of questions that are not valid counts one request for each question, because the app does not try again.

These parts go: the `ai` suite and the AI learners, the seeded histories, the metrics of the old evaluations 5 to 9, and the lesson, tool call, and duplicate topics judges with their labeled sets. The `evals` check stays. It counts the `scripted` report, and it does not block a merge.

The judge framework stays: the judge runner and the agreement check with a labeled set. M2b uses it for the four question judges (evaluation 2).

## 3. Alternatives considered

| Decision | Options not used | Reason |
|---|---|---|
| Who selects a mistake question | The tutor, with tools and topic labels | SPEC §6.2. Fixed rules are predictable and need no AI call. The evals on the M4b code showed that the tools gave little. |
| A mistake question that comes back | A new question from the tutor on the same topic | SPEC §6.2: the same question, with the same accepted answers. It needs no AI call and no topic labels. |
| A late or not valid question | Safe questions, one more request to the tutor | SPEC §7.1. Safe questions need a question bank and topics. One more request is SPEC §12, Q4, after the M4c measurement. |
| How the gap is made | The code chooses the gap, the tutor marks words and the code makes the gap | The tutor writes the sentence with the gap and the answers, as now. This keeps the question call simple. |
| History reset | An operator step in `RUNBOOK.md`, keep the old turns and mark them | A migration is one step that each deployment runs in the same way. Old turns with translate and free write questions would need code that M4c removes. |
| Evals in M4c | Keep the `ai` suite and the judges until M2b | They measure behavior that M4c removes. Their results are not comparable with the new tutor. |
| Input of the question call | The last 10 turns, the sentences of the last 10 questions | The tutor selects no mistake question, so it does not need the history. No learner answers go to the question call. SPEC §12, Q3 decides in M6. |
| Repeats of recent questions | Keep the check of the last 20 turns | With no history in its input, the tutor cannot avoid a repeat. A repeat then shows "Try again" more often. M6 measures variety. |
| The judge framework | Remove all judge code, and M2b builds it again | M2b needs the same parts for evaluation 2. |
| Cost of "Try again" | No cap, with the daily cost limit as the only stop | One learner could then use the daily cost limit of all learners. |
| ADR 0011 | A new ADR that names two modules | The rule of ADR 0011 still holds. M4c only removes one of the modules. |

## 4. Data model

`turns`:

- A turn has a source: a new question from the tutor, or a mistake question. The starter and safe sources go.
- A mistake question turn refers to the first turn of the question.
- These columns go: question type, level, topic, starter ID, and the "why?" fields.
- The sentence with the gap, the English meaning, the accepted answers, and the theme stay.

`ai_calls`: the why call and the tool calls go from new records. Old records keep their values.

`learners`: no change.

The migration deletes all turns before it changes the columns (section 2.6).

## 5. Project layout

These parts go: the tutor tools, the safe questions, the starter questions and their file, the topic-based mistake search, and the why prompt.

A new module holds the mistake rules of section 2.2.

After this change, LangChain code is only in `llm.py` and `usage.py`. [ADR 0011](adr/0011-langchain-only-in-three-modules.md) does not change: its rule still holds for the two modules that stay.

## 6. Risks

| Risk | How we see it | What we do |
|---|---|---|
| The migration deletes the turns on a deployment by mistake, for example before the team tells the testers | The operator release steps | The team tells the testers before the release. The operator makes a backup before the release. |
| The reset cannot be undone after the release | — | The backup is the only copy. The team accepts this: SPEC §13 asks for the reset. |
| Many questions are not valid, so learners often see "Try again" | The share in the `scripted` report. The `ai_calls` outcomes on the host. | The team decides SPEC §12, Q4 after M4c. |
| The tutor repeats questions, because it gets no history and no check stops a repeat | Learners report it. Evaluation 4 comes in M6. | SPEC §12, Q3 is open for M6. |
| One learner taps "Try again" many times | Failed question calls of one learner in the `ai_calls` records | The cap on failed question calls stops practice for that learner until the next day (section 2.5). |
| A mistake question comes back too often or never | Tests of the mistake rules | The rules are code with no AI call, so tests cover each case. |
| A gap answer of several words does not match | Unchecked or tutor-checked answers in the turn log | The tutor check decides. The exact match rules do not change. |
| The M2b design and labels refer to parts that M4c removes | Review of `DESIGN-M2b.md` | M2b gets a new design version before its work starts again. |

## 7. Tests

- The mistake rules have tests for each rule of SPEC §6.2, with no AI call.
- The question checks have tests for each reason that a question is not valid.
- The chat page tests use the stub tutor, also for "Try again".
- A test checks that the migration deletes the turns and keeps the learners.
- The `scripted` suite runs once on the M4c code, and its report goes in the pull request.

## 8. Done criteria for M4c

1. Each question is an A1 sentence with one gap and its English meaning.
2. A mistake question comes back by the rules of SPEC §6.2, with no AI call.
3. A late or not valid question shows "Try again", and the app does not ask the tutor again by itself. A cap on failed question calls stops practice for one learner until the next day.
4. The app has no translate or free write questions, no "why?", no topic labels, no tutor tools, no safe questions, and no starter questions.
5. A wrong answer shows "Correct answer:" and a reason.
6. The `scripted` report shows the share of questions that are not valid, the AI cost, and the latency.
7. The release deletes the old turns once, and each learner keeps the account.
8. `ARCHITECTURE.md` describes the system after M4c.

## 9. Open design questions

None.
