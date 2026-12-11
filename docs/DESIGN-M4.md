# German Practice: M4 Technical Design (Sign-in)

Status: Implemented v0.1 (2026-12-11). M4 is merged and tagged `m4`. This document does not change. `ARCHITECTURE.md` describes the system as it is now.

This document describes the changes that M4 makes. `ARCHITECTURE.md` describes the system as it is now. `SPEC.md` (v1.25) describes what the product does. If this document and `SPEC.md` do not agree, `SPEC.md` is correct.

Version 0.1 gives the scope and the main design at a high level. A later version adds the details.

## 1. Scope

M4 adds Google sign-in and the Sign in page (SPEC §13, item 5).

In scope:

1. **Sign in page:** one "Continue with Google" button. A visitor sees only this page (SPEC §8).
2. **Google sign-in:** the first sign-in creates the learner (SPEC §8.1).
3. **The learner of a request:** each request gets the learner from the sign-in session, not from the test learner setting.
4. **Log out:** a log out link on the chat page, so that the developer can test the visitor case again.

Out of scope:

- The settings page, display name, and account deletion. These come in M5. M5 puts log out on the settings page.
- The privacy note on the Sign in page. This comes in M6 (SPEC §8.1, §13).
- Usage limits, the daily cost limit, live quality checks, and speed. These come in M6.
- Hosting. The developer runs and tests the app on the local machine only. Google sign-in works with a local address.
- Sign-in methods other than Google (SPEC §2).
- Changes to the tutor and to evaluations 1 to 9.

## 2. How it works

```
visitor ──> Sign in page ──> Google sign-in ──> sign-in session ──> learner ──> chat page (as in M3)
```

### 2.1 Visitor and learner

A request comes from a visitor or from a learner. A request with a valid sign-in session is from a learner. All other requests are from visitors.

- A learner gets the chat page, as in M3.
- A visitor gets the Sign in page. A visitor request never calls the tutor and never writes to the database (SPEC §9).

M3 put the learner of a request in one function (`DESIGN-M3.md` §2.2). M4 changes only this function and adds the visitor case. The practice routes do not change.

### 2.2 Sign-in

- Google is the only sign-in method. The app asks Google only for the account ID.
- The first sign-in with a Google account creates a learner. A later sign-in with the same account opens the same learner.
- The first question of a new learner is a starter question, as in M1.

### 2.3 Sign-in session

The sign-in session is a signed cookie that holds the learner ID. The server keeps no session record. A cookie whose learner does not exist counts as a visitor. [ADR 0013](adr/0013-sign-in-session-in-a-signed-cookie.md) records this decision.

Log out deletes the cookie. Then the browser is a visitor again.

## 3. Alternatives considered

| Decision | Options not used | Reason |
|---|---|---|
| Sign-in method | Email links, passwords | SPEC §8.1: Google only in v1. |
| Sign-in session | A session table on the server | [ADR 0013](adr/0013-sign-in-session-in-a-signed-cookie.md). |
| Privacy note | Add it in M4 | The note names the trace retention time, which M6 sets. In M4 only the developer signs in. |
| First screen of a visitor | A preview of 5 questions with no sign-in | SPEC v1.25 removes the preview. The app is not public, so a preview gives little value for its cost. |

## 4. Data model

A learner gets a link to one Google account. No other table changes. The turn log stays the only record of a learner (ADR 0002).

## 5. Project layout

The changes are in the web layer, the settings, and one new migration. The test learner setting stays for the CLI and the evals only.

## 6. Risks

| Risk | How we see it | What we do |
|---|---|---|
| A bug gives one learner the history of another learner | Tests with two learners | The learner always comes from the sign-in session. The browser never sends a learner ID. |
| A visitor request calls the tutor | A test counts the AI calls of a visitor | Visitor requests never reach the tutor. |
| The Google client secret goes into git | Review, the secret scan | The secret is only in the local `.env`. |
| The cookie key goes into git, or a cookie is forged | Review, the secret scan | The key is only in the local `.env`. The server checks the signature of each cookie. |
| Google sign-in is not available | The sign-in fails | The app shows an error and the visitor can try again. |
| The tests need a real Google account | — | The automatic tests replace Google with a stub. The developer tests real sign-in by hand. |

## 7. Tests

- Route tests for the visitor and the learner cases, with a stub for Google.
- Browser tests for sign-in and the chat page, with the stub tutor.
- No test makes a real AI call or a real Google call.

## 8. Done criteria for M4

1. A visitor sees only the Sign in page.
2. A visitor never causes an AI call or a database write.
3. A developer can sign in with Google on the local machine. The first sign-in creates a learner, and a second sign-in opens the same learner.
4. After log out, the browser is a visitor again.
5. `ARCHITECTURE.md` describes the system after M4.

## 9. Open design questions

None. Version 0.1 settled the privacy note, the sign-in session, and log out.
