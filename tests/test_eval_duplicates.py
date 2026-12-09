"""The duplicate topics judge in a run (DESIGN-M2b §2). No AI call: the judge and LangSmith are fakes."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from langsmith.utils import LangSmithNotFoundError

from evals.duplicates import clean_groups, duplicate_topics, judge_groups, removed_labels, topic_labels
from evals.judges import DuplicateGroups, JudgeResult
from evals.metrics import Ratio, Transcript
from evals.run_judges import RunJudges, judge_state

KEY = "k" * 64


def turn(seq: int, topic: str, source: str = "tutor", seeded: bool = False) -> dict:
    return {"seq": seq, "topic": topic, "source": source, "seeded": seeded}


def judge_call(labels: list[str], groups: list[list[str]] | None) -> dict:
    verdict = None if groups is None else {"groups": groups}
    return {"judge": "duplicate_topics", "judge_key": KEY, "input": {"labels": labels}, "verdict": verdict}


TURNS = [
    turn(1, "Genitive", seeded=True),
    turn(2, "articles", source="starter"),
    turn(3, "genitive case"),
    turn(4, "genitive case"),
    turn(5, "negation"),
    turn(6, "articles"),
]


def test_the_judge_input_has_all_labels_normalized_once():
    assert topic_labels(TURNS) == ["articles", "genitive", "genitive case", "negation"]


def test_clean_groups_removes_unknown_and_repeated_labels():
    labels = ["a", "b", "c", "d"]
    groups = [["a", "b", "x"], ["b", "c"], ["c", "d"]]
    # x is unknown, b is in the first group already. The second group then has only c, so c stays free.
    assert clean_groups(labels, groups) == ([["a", "b"], ["c", "d"]], 2)


def test_clean_groups_keeps_a_correct_output():
    assert clean_groups(["a", "b", "c"], [["a", "b"]]) == ([["a", "b"]], 0)


def test_the_metric_counts_played_tutor_questions_in_a_group():
    calls = [judge_call(topic_labels(TURNS), [["genitive", "genitive case"]])]
    tr = Transcript(TURNS, [], calls)
    # Turns 3 to 6 are played tutor questions. Turns 3 and 4 are on a label of the group.
    assert duplicate_topics(tr) == Ratio(2, 4)
    assert judge_groups(tr) == [["genitive", "genitive case"]]


def test_the_metric_has_no_data_without_a_verdict():
    assert duplicate_topics(Transcript(TURNS, [])) is None
    assert duplicate_topics(Transcript(TURNS, [], [judge_call(topic_labels(TURNS), None)])) is None


def test_removed_labels_counts_each_call():
    calls = [judge_call(["a", "b"], [["a", "b", "zz"]])]
    assert removed_labels(Transcript([], [], calls)) == 1


class FakeJudge:
    def __init__(self, groups: list[list[str]] | Exception):
        self.groups = groups
        self.items = []

    async def score(self, item):
        self.items.append(item)
        if isinstance(self.groups, Exception):
            raise self.groups
        verdict = DuplicateGroups(groups=self.groups)
        return JudgeResult(verdict, "anthropic:claude-sonnet-5-5", "claude-sonnet-5-5-x", 100, 20, 5, 300)


OUTPUTS = {"learner_id": "l1", "turns": TURNS}


async def test_the_evaluator_scores_a_row_and_keeps_the_call():
    judges = RunJudges(FakeJudge([["genitive", "genitive case"]]), KEY)  # type: ignore[arg-type]
    score = await judges.duplicate_topics({}, OUTPUTS)
    assert score == {"key": "duplicate_topics", "score": 0.5, "comment": "2/4"}
    call = judges.calls["l1"]
    assert call["input"] == {"labels": topic_labels(TURNS)} and call["judge_key"] == KEY
    assert call["verdict"] == {"groups": [["genitive", "genitive case"]]} and call["error"] is None
    assert call["input_tokens"] == 100 and call["model"] == "anthropic:claude-sonnet-5-5"
    assert judges.failed() == []


async def test_a_failed_judge_call_gives_no_data():
    judges = RunJudges(FakeJudge(RuntimeError("timeout")), KEY)  # type: ignore[arg-type]
    score = await judges.duplicate_topics({}, OUTPUTS)
    assert score == {"key": "duplicate_topics", "score": None, "comment": "the judge call failed"}
    assert judges.failed() == [judges.calls["l1"]] and "timeout" in judges.calls["l1"]["error"]


async def test_a_failed_scenario_makes_no_judge_call():
    fake = FakeJudge([])
    judges = RunJudges(fake, KEY)  # type: ignore[arg-type]
    assert (await judges.duplicate_topics({}, None))["score"] is None
    assert fake.items == [] and judges.calls == {}


def project(name: str, day: int, **metadata) -> SimpleNamespace:
    md = {"split": "test", "judge_key": KEY, "state": "tested, small set", "agreement": 0.9, "low": 0.8, "high": 1.0}
    return SimpleNamespace(name=name, start_time=datetime(2026, 12, day, tzinfo=UTC), metadata=md | metadata)


class FakeClient:
    def __init__(self, projects: list | Exception):
        self.projects = projects
        self.asked = None

    def list_projects(self, *, reference_dataset_name, metadata):
        self.asked = (reference_dataset_name, metadata)
        if isinstance(self.projects, Exception):
            raise self.projects
        return iter(self.projects)


def test_the_state_comes_from_the_newest_test_check_with_the_same_key():
    client = FakeClient(
        [
            project("old", 1, state="not tested"),
            project("new", 9),
            project("other key", 10, judge_key="x"),
            project("dev", 11, split="dev"),
        ]
    )
    state = judge_state(client, KEY)
    assert state == {
        "judge_key": KEY,
        "state": "tested, small set",
        "agreement": 0.9,
        "low": 0.8,
        "high": 1.0,
        "experiment": "new",
    }
    assert client.asked == ("german-practice-judge-duplicate_topics", {"split": "test", "judge_key": KEY})


@pytest.mark.parametrize("projects", [[], LangSmithNotFoundError("no dataset")])
def test_no_test_check_is_not_tested(projects):
    assert judge_state(FakeClient(projects), KEY) == {"judge_key": KEY, "state": "not tested", "experiment": None}


def test_another_langsmith_error_stops():
    with pytest.raises(ConnectionError):
        judge_state(FakeClient(ConnectionError("down")), KEY)
