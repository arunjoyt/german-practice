# German Practice: M4b Technical Design (Test launch)

Status: Implemented v0.3 (2026-12-15). M4b is merged and tagged `m4b`. This document does not change. `ARCHITECTURE.md` describes the system as it is now.

This document describes the changes that M4b makes. `ARCHITECTURE.md` describes the system as it is now. `SPEC.md` (v1.28) describes what the product does. If this document and `SPEC.md` do not agree, `SPEC.md` is correct.

## 1. Scope

M4b puts the app on a server for a small group of test learners (SPEC §13, item 6).

In scope:

1. **Deployment:** the repository gives a container image and a list of what a host must give. The repository does not name a host. Each operator chooses one.
2. **Sign-in on a public address:** any Google account can sign in (SPEC §13). The sign-in session works over HTTPS.
3. **Daily question limit:** each learner can answer a fixed number of questions a day (SPEC §9).
4. **Daily cost limit:** when the AI cost of the day for all learners reaches the limit, practice stops until the next day (SPEC §9).
5. **Privacy note:** the Sign in page shows the note (SPEC §8.1, §9).
6. **Trace retention:** the tracing service keeps traces for a limited time that the operator sets (SPEC §9).
7. **Learner ID:** the app shows the learner ID, for problem reports and deletion requests (SPEC §9).
8. **Releases:** a release tag makes CI publish a tested container image and tell the deployment team ([ADR 0015](adr/0015-releases-are-images-that-ci-publishes.md)).

Out of scope:

- Safe questions under the daily cost limit. These come in M6. In M4b, practice stops.
- The Settings page and account deletion by the learner. These come in M5. In M4b, a learner asks the team to delete the account and sends the learner ID (SPEC §9).
- Live quality checks, the alert for unusual use, and speed. These come in M6.
- More than one app instance.
- Changes to the tutor and to evaluations 1 to 9.

## 2. How it works

```
learner ──HTTPS──> reverse proxy (host) ──> app container ──> Postgres (host)
                                               │
                                               └──> limits ──> Practice ──> AI provider, tracing service
```

### 2.1 Deployment

The app runs as one container with a PostgreSQL database. The host is the operator's choice. [ADR 0014](adr/0014-one-container-and-postgres-on-any-host.md) records this decision.

| The repository gives | The host gives |
|---|---|
| A tested container image for each release, in a public registry | A way to run the container and restart it when it stops |
| All settings from environment variables, with a list of each setting | A safe place for the secrets |
| A health check route | PostgreSQL |
| An example that runs the app and Postgres on one server | HTTPS in front of the app |
| A "Deploy" section in `RUNBOOK.md`, with the operator steps | Database backups, kept outside the server |
| | A public address for the Google sign-in callback |

### 2.2 Sign-in on a public address

Sign-in works as in M4 (`DESIGN-M4.md` §2), over HTTPS on a public address.

### 2.3 Limits

Before each action that can cause an AI call, the app checks the daily question limit of the learner and the daily cost limit for all learners. The actions are: send an answer, "I don't know", "why?", and get the next question. If a limit is reached, the app makes no AI call. Practice stops, and the app shows when the learner can continue (SPEC §9).

**Daily question limit.** The app counts the questions that the learner answered in the current day. An answer and "I don't know" each count as one question. "Why?" and the next question do not count. Each question causes at most three AI calls: the answer check, one "why?", and the next question. Thus the limit caps the AI cost of one learner. A turn allows a fixed number of "why?" attempts, so that a failed "why?" call cannot repeat with no end.

**Daily cost limit.** The app calculates the AI cost of the current day from the AI call records and a price for each model.

A day starts at 00:00 UTC for both limits.

The operator sets the limit values in the environment of each deployment. The repository holds no limit values. The app does not start if a limit value is not set.

### 2.4 Privacy note

The Sign in page shows the privacy note before the first sign-in. The note says that answers go to an AI provider, and that the tracing service stores them for a number of days, for quality checks (SPEC §9). The number of days is a setting.

### 2.5 Trace retention

The operator sets the trace retention in the tracing service to the same number of days as the privacy note.

### 2.6 Releases

```
v* tag ──> CI: tests ──> image ──> container check ──> registry ──> release event ──> deployment repository (operator)
```

A release starts when a developer pushes a `v*` tag on `main`. CI publishes the image only if all checks pass. The image has the version and the commit. The release event gives the deployment repository the version and the image digest. The operator's pipeline pulls the image and deploys it. This repository has no access to the host.

CI has no AI provider key. The smoke tests and the evals run on the developer machine ([ADR 0010](adr/0010-evals-run-on-the-developer-machine.md)).

[ADR 0015](adr/0015-releases-are-images-that-ci-publishes.md) records this decision.

## 3. Alternatives considered

| Decision | Options not used | Reason |
|---|---|---|
| Hosting | A host named in the repository, files for one provider | [ADR 0014](adr/0014-one-container-and-postgres-on-any-host.md). |
| How a release gets to the host | The operator builds from the source, a release for each merge, CI deploys to the server | [ADR 0015](adr/0015-releases-are-images-that-ci-publishes.md). |
| Who can sign in | A list of invited emails, invite links | SPEC v1.27. An email list needs the email from Google, which the app does not ask for. The limits protect the cost. |
| Find the learner of a problem report or a deletion request | The email from Google, a display name, the turn log | The app shows the learner ID. The ID is unique and adds no personal data. Only the signed-in learner sees it, which is enough proof for a small test group. The display name comes in M5. |
| Sign-in session | A session table on the server | ADR 0013 asks for a check before real learners use the app. The signed cookie is enough for M4b: the test group is small, and the limits cap the cost of one learner. To stop a learner, the team deletes the account. |
| At the daily cost limit | Safe questions with no tutor checks | SPEC §9: safe questions come in M6. M4b stops practice. |
| What the daily question limit counts | Actions (answers, "I don't know", and "why?"), AI calls, AI cost per learner | A learner understands a count of questions from one sentence. A question causes at most three AI calls, so a count of "why?" adds no protection. |
| Limits per learner | A limit per hour and a limit per day | A second limit is hard to explain in one sentence. The daily question limit and the daily cost limit cap the cost. A limit per hour does not stop one person with many Google accounts. |
| Start of a day | The time zone of each learner | One start for all learners keeps the daily cost limit simple. |

## 4. Data model

No new table. The daily question limit uses the turn log. The daily cost limit uses the AI call records and the model prices.

## 5. Risks

| Risk | How we see it | What we do |
|---|---|---|
| A person who is not a tester finds the address and uses the app | New learners in the database | The daily question limit and the daily cost limit cap the cost. The AI provider account has a hard monthly spending limit (SPEC §9). |
| One person makes many Google accounts | The team checks the number of new learners and the cost per learner by hand. M6 adds the alert. | The daily cost limit caps the total cost. |
| The daily cost limit stops practice for all testers | Learners see the stop message | The team checks the cost of each learner and changes the daily cost limit or the daily question limit. |
| Two requests at the same time go over a limit | The cost of the day is higher than the limit | Accept a small overrun. The provider spending limit is the hard stop. |
| Another person gets a learner ID, for example from a screenshot, and asks to delete that account | The learner reports a lost account | Accept the risk for a small test group. M5 adds deletion by the signed-in learner. |
| The database is lost | The host's backup check | The host keeps backups outside the server. `RUNBOOK.md` lists this as a need. |
| Secrets go into git | Review, the secret scan | Secrets come from the environment only. The example file has no real values. |
| The model prices go out of date | The daily cost is lower than the provider bill | The hard monthly spending limit of the AI provider account stops the cost (SPEC §9). |
| The privacy note and the trace retention do not agree | The operator steps in `RUNBOOK.md` | The operator sets both to the same number of days. |
| A release publishes an image that does not start | The container check in CI | CI publishes only after the container check passes. |
| The release event does not get to the deployment repository | The CI run of the release | The operator can deploy the image of the version by hand. |

## 6. Tests

Each limit and the cost calculation have tests with no real AI call. A test checks that the container starts. CI runs the container check before it publishes a release image.

## 7. Done criteria for M4b

1. The container image starts with settings from the environment only, and the health check route answers.
2. The repository names no host, and `RUNBOOK.md` lists what a host must give.
3. `RUNBOOK.md` lists the operator steps: the limit values, the AI provider spending limit, the trace retention, and the backups.
4. At the daily question limit or at the daily cost limit, the app makes no AI call and shows when the learner can continue.
5. The Sign in page shows the privacy note.
6. A signed-in learner can see the learner ID.
7. The app runs on a host over HTTPS, and a tester can sign in with Google.
8. `ARCHITECTURE.md` describes the system after M4b.
9. A `v*` tag publishes a tested image, and the deployment team deploys that image.

## 8. Open design questions

None.
