"""The duplicate topics metric, evaluation 9 (DESIGN-M2b §2.1 to §2.3). No AI call: it reads the judge
calls that the run saved, so `evals report` can compute it again."""

from evals.metrics import Metric, Ratio, Transcript
from german_practice.checks import normalize_topic

JUDGE = "duplicate_topics"


def topic_labels(turns: list[dict]) -> list[str]:
    """The judge input: the normalized labels of all turns, also the seeded, starter, and safe turns,
    because the tutor sees all of them in `topic_labels`."""
    return sorted({normalize_topic(t["topic"]) for t in turns})


def clean_groups(labels: list[str], groups: list[list[str]]) -> tuple[list[list[str]], int]:
    """The groups with only known labels, each label in one group, and two or more labels in a group.
    Also return the number of removed labels. A label of a dropped group is not counted as removed."""
    known, seen = set(labels), set()
    clean: list[list[str]] = []
    removed = 0
    for group in groups:
        kept = []
        for label in group:
            if label in known and label not in seen:
                kept.append(label)
                seen.add(label)
            else:
                removed += 1
        if len(kept) >= 2:
            clean.append(kept)
        else:
            seen.difference_update(kept)  # a later group can still use it
    return clean, removed


def judge_groups(tr: Transcript) -> list[list[str]] | None:
    """The cleaned groups of the duplicate topics judge. None when the judge did not give a verdict."""
    call = next((c for c in tr.judge_calls if c["judge"] == JUDGE and c.get("verdict") is not None), None)
    if call is None:
        return None
    return clean_groups(call["input"]["labels"], call["verdict"]["groups"])[0]


def removed_labels(tr: Transcript) -> int:
    calls = [c for c in tr.judge_calls if c["judge"] == JUDGE and c.get("verdict") is not None]
    return sum(clean_groups(c["input"]["labels"], c["verdict"]["groups"])[1] for c in calls)


def duplicate_topics(tr: Transcript) -> Ratio | None:
    """Played tutor questions whose topic is in a group. The tutor did not select the topics of the
    starter and safe questions, so they are not events."""
    groups = judge_groups(tr)
    if groups is None:
        return None
    grouped = {label for group in groups for label in group}
    questions = [t for t in tr.played if t["source"] == "tutor"]
    return Ratio(sum(normalize_topic(t["topic"]) in grouped for t in questions), len(questions))


LABEL = "Tutor questions with a duplicate topic"
DUPLICATE_TOPICS = Metric(JUDGE, LABEL, "less than 5%", duplicate_topics, 0.02, False)
JUDGE_METRICS = [DUPLICATE_TOPICS]
