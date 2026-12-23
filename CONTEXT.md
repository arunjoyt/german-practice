# German Practice: Glossary

This file defines the domain terms. [`docs/SPEC.md`](docs/SPEC.md) §5 has the other product terms.

## Mistake question

A question whose most recent checked answer was wrong. A wrong answer or "I don't know" makes a mistake question. One correct answer closes it. An unchecked answer does not open or close a mistake question. The app selects mistake questions by the rules in SPEC §6.2, with no AI call.

Not the same as: a question that has a wrong answer somewhere in its history. That is only practice history.

Avoid: "review question", "old mistake" (when it means any past wrong answer).

## Unchecked answer

An answer that does not match an accepted answer, and that the tutor did not check. This happens when the tutor check failed. An unchecked answer is not correct and not wrong. It does not open or close a mistake question.

Not the same as: a wrong answer. An answer is wrong only when the tutor says so, when it is a spelling mistake of an accepted answer, or when the learner taps "I don't know".
