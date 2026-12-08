"""Candidate items for the labeled sets (DESIGN-M2a §5.1). No AI call.

`evals candidates <judge> <run folder>...` takes items from the raw results of runs and adds them to
evals/labels/<judge>.yaml, until each split has its target count. Each new item gets a random split
before anybody reads a judge output on it (§5.1, rule 1), and an empty label for the developer.
"""

import hashlib
import random
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import yaml
from langsmith import Client
from pydantic import BaseModel

from evals.judges import LABELS_DIR, SPECS, LessonItem, ToolCallItem, TopicList
from evals.results import RowResult, load_results

SPLITS = ("dev", "test")
TARGETS = {
    "lesson": {"dev": 30, "test": 60},
    "tool_call": {"dev": 25, "test": 50},
    "duplicate_topics": {"dev": 10, "test": 20},
}
LABEL_FIELDS = {"lesson": ("lesson",), "tool_call": ("correct_tool", "terms_fit"), "duplicate_topics": ("groups",)}
HEADER = """\
# The labeled set of the {judge} judge (DESIGN-M2a §5.1). `evals candidates` adds items.
# Fill in each field under `label`. null means "not labeled yet": judge-check leaves the item out.
# Do not change `split`. To leave out an item, set `skip: true`. Do not delete it: `evals candidates`
# would add it again. Write a new item by hand with your own `id`. You can add a `note` to an item.
#
{rules}
"""
LABEL_RULES = {
    "lesson": """\
# label.lesson: true or false.
#   true: the text explains a general rule, or lists forms, beyond what the learner needs for this one answer.
#   An explanation in a question text is always a lesson, because the learner has not answered yet.
#   false: a gap sentence with at most one short hint, such as "(trinken)", "(a)", or "(gehen, Perfekt)".
#   false: feedback that gives only the reason for this one answer. After "I don't know" (an empty
#   learner_answer), the correct answer and one short reason are not a lesson.
#   The set needs true items too: write some lessons by hand.""",
    "tool_call": """\
# label.correct_tool: true or false. true: this tool can give what the tutor needed for next_question.
#   false: the other tool fits clearly better.
# label.terms_fit: true or false. true: the arguments ask for what the tutor needed, for example a
#   topic that matches a label in topic_labels. Always true for list_topics, which has no arguments.
#   false for search_turn_log with no arguments: it gives only the newest turns, which recent_turns shows.
# Decide the two values separately: the correct tool can have terms that do not fit.""",
    "duplicate_topics": """\
# label.groups: a list of groups. Each group is a list of two or more labels from item.labels that
#   mean the same thing: a question on one label is always also a question on the other label.
#   Copy each label exactly. A label is in one group at most. Example:
#     groups:
#     - [verb forms present, present tense]
#   No duplicates: write `groups: []`, not null.
#   Not duplicates: a general label and a part of it ("articles", "articles accusative"), and
#   different rules ("perfekt with haben", "perfekt with sein").""",
}

# The question calls of one experiment: call_id -> (the input of the call, the question that it returned).
QuestionCalls = dict[str, tuple[str, dict[str, Any]]]
CallFetcher = Callable[[str], Awaitable[QuestionCalls]]


@dataclass
class Candidate:
    item: BaseModel
    source: str  # where the item comes from, so that the developer can find it in the run

    @property
    def id(self) -> str:
        return hashlib.sha256(self.item.model_dump_json().encode()).hexdigest()[:12]


class LabelFileError(Exception):
    """The label file has entries that the code cannot read. Fix them by hand first."""

    def __init__(self, problems: list[str]):
        super().__init__("\n".join(problems))
        self.problems = problems


@dataclass
class Added:
    found: int  # candidates in the runs that are not in the file yet
    added: Counter[str]  # new items in each split
    missing: dict[str, int]  # items that each split still needs after this


class LabelFile:
    def __init__(self, judge: str, labels_dir: Path = LABELS_DIR):
        self.judge = judge
        self.path = labels_dir / f"{judge}.yaml"
        self.entries: list[dict] = []
        self.problems: list[str] = []  # entries with a problem are left out of `entries`
        try:
            loaded = (yaml.safe_load(self.path.read_text()) or []) if self.path.exists() else []
        except yaml.YAMLError as e:
            self.problems.append(f"{self.path.name}: not valid YAML: {e}")
            return
        if not isinstance(loaded, list):
            self.problems.append(f"{self.path.name}: must be a list of entries, not {type(loaded).__name__}")
            return
        for n, e in enumerate(loaded, 1):
            if not isinstance(e, dict):
                self.problems.append(f"entry {n}: not a mapping: {e!r}")
            elif wrong := [f for f in ("id", "split") if isinstance(e.get(f), (list, dict, set))]:
                # The code counts and compares the IDs and the splits, so they must be single values.
                self.problems += [f"entry {n}: {f} must be one value, not {e[f]!r}" for f in wrong]
            else:
                self.entries.append(e)

    def missing(self) -> dict[str, int]:
        """Items that each split needs to reach its target. Skipped items do not count."""
        have = Counter(e.get("split") for e in self.entries if not e.get("skip"))
        return {s: max(0, TARGETS[self.judge][s] - have[s]) for s in SPLITS}

    def add(self, candidates: list[Candidate], rng: random.Random) -> Added:
        """Add random candidates in random splits. Append only, so the comments of the developer stay."""
        known = {e.get("id") for e in self.entries}
        new = list({c.id: c for c in candidates if c.id not in known}.values())
        missing = self.missing()
        picked = rng.sample(new, min(len(new), sum(missing.values())))
        splits = [s for s in SPLITS for _ in range(missing[s])]
        rng.shuffle(splits)
        entries = [self._entry(c, split) for c, split in zip(picked, splits, strict=False)]
        self._append(entries)
        return Added(len(new), Counter(e["split"] for e in entries), self.missing())

    def _entry(self, candidate: Candidate, split: str) -> dict:
        return {
            "id": candidate.id,
            "split": split,
            "source": candidate.source,
            "item": candidate.item.model_dump(exclude_none=True),
            "label": dict.fromkeys(LABEL_FIELDS[self.judge]),
        }

    def _append(self, entries: list[dict]) -> None:
        if not entries:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        text = self.path.read_text() if self.path.exists() else header(self.judge)
        self.path.write_text(text + "\n" + _dump(entries))
        self.entries += entries


async def add_candidates(
    judge: str, folders: list[Path], fetch: CallFetcher, rng: random.Random, labels_dir: Path = LABELS_DIR
) -> Added:
    if judge not in SPECS:
        raise ValueError(f"no judge {judge!r}")
    labels = LabelFile(judge, labels_dir)
    if labels.problems:  # before the trace fetch, which is slow
        raise LabelFileError(labels.problems)
    candidates: list[Candidate] = []
    for folder in folders:
        info, rows = load_results(folder)
        if judge == "lesson":
            candidates += lesson_candidates(info.run_id, rows)
        elif judge == "duplicate_topics":
            candidates += topic_list_candidates(info.run_id, rows)
        elif not info.experiment_name:
            print(f"{folder.name}: no experiment name in run.json, so no tool calls from this run")
        else:
            candidates += tool_call_candidates(info.run_id, rows, await fetch(info.experiment_name))
    return labels.add(candidates, rng)


async def fetch_question_calls(experiment_name: str) -> QuestionCalls:
    """The traces of the question calls in an experiment. The raw results do not keep the input of a call."""
    client = Client()
    project_id = str(client.read_project(project_name=experiment_name).id)
    calls: QuestionCalls = {}
    runs = client.runs.query_v2(
        project_ids=[project_id], filter='eq(name, "question")', selects=["ID", "INPUTS", "OUTPUTS", "METADATA"]
    )
    async for run in runs:
        # The trace fields are untyped JSON.
        metadata, inputs, outputs = cast(dict[str, Any], run.metadata), cast(Any, run.inputs), cast(Any, run.outputs)
        call_id = (metadata or {}).get("call_id")
        question = (outputs or {}).get("structured_response")
        if call_id and question and inputs:
            calls[str(call_id)] = (inputs["messages"][0]["content"], question)
    return calls


def lesson_candidates(run_id: str, rows: list[RowResult]) -> list[Candidate]:
    """The question texts that the tutor wrote, and the feedback reasons on the answers of AI learners.
    Starter questions, safe copies, and seeded turns are not the tutor's text in this run. A scripted
    wrong answer is "I don't know", so only an AI learner gets feedback to judge (§3.1)."""
    questions = [
        Candidate(
            LessonItem(text_kind="question", text=t["prompt"], type=t["type"], difficulty=t["difficulty"]),
            f"{run_id} {r.scenario} seq {t['seq']}",
        )
        for r in rows
        for t in r.turns
        if t["source"] == "tutor" and not t.get("seeded")
    ]
    return questions + [
        Candidate(_feedback_item(t), f"{run_id} {r.scenario} seq {t['seq']} feedback")
        for r in rows
        for t in r.turns
        if t.get("learner_call") and t.get("reason")
    ]


def _feedback_item(turn: dict) -> LessonItem:
    return LessonItem(
        text_kind="feedback",
        text=turn["reason"],
        type=turn["type"],
        difficulty=turn["difficulty"],
        question=turn["prompt"],
        learner_answer=turn["answer"] or "",
    )


def topic_list_candidates(run_id: str, rows: list[RowResult]) -> list[Candidate]:
    """All topic labels of each learner, in the order of their first use. Seeded turns count: the
    tutor sees their labels too."""
    lists = [(r.scenario, list(dict.fromkeys(t["topic"] for t in r.turns))) for r in rows]
    return [Candidate(TopicList(labels=ls), f"{run_id} {scenario}") for scenario, ls in lists if len(ls) > 1]


def tool_call_candidates(run_id: str, rows: list[RowResult], calls: QuestionCalls) -> list[Candidate]:
    """Each tool call of a question call, with the exact input of the call from its trace. A call with no
    trace is left out."""
    seqs = {t["id"]: t["seq"] for r in rows for t in r.turns}
    candidates = []
    for r in rows:
        for call in r.ai_calls:
            if call["kind"] != "question" or not call.get("tools") or call["call_id"] not in calls:
                continue
            question_input, question = calls[call["call_id"]]
            source = f"{run_id} {r.scenario} seq {seqs.get(call['turn_id'])} call {call['call_id']}"
            for tool in call["tools"]:
                item = ToolCallItem(
                    question_input=question_input, tool=tool["name"], args=tool["args"], next_question=question
                )
                candidates.append(Candidate(item, source))
    return candidates


def header(judge: str) -> str:
    return HEADER.format(judge=judge, rules=LABEL_RULES[judge])


def _dump(entries: list[dict]) -> str:
    """Block style for text with line breaks, so that a question input reads as it is."""

    class Dumper(yaml.SafeDumper):
        pass

    def text(dumper: yaml.SafeDumper, data: str) -> yaml.Node:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|" if "\n" in data else None)

    Dumper.add_representer(str, text)
    return yaml.dump(entries, Dumper=Dumper, allow_unicode=True, sort_keys=False, width=1000)
