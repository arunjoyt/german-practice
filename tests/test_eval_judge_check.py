"""judge-check without AI calls and without LangSmith (DESIGN-M2a §5.1): the labeled items, the agreement,
the intervals, the states, and the report."""

from types import SimpleNamespace
from typing import Literal

import pytest
import yaml
from pydantic import BaseModel

import evals.judge_check as judge_check
from evals.agreement import Agreement, item_agreement, wilson
from evals.judge_check import CheckResult, DatasetNotReady, JudgeCheck, LabeledSet, Outcome, split_difference
from evals.judge_report import JudgeReport
from evals.judges import SPECS, JudgeSpec

LESSON = {"text_kind": "question", "text": "Ich ___ müde.", "type": "fill_gap", "difficulty": "A1"}


class LessonItem(BaseModel):
    """The input item of a sample judge. M4c has no judges, so the tests register their own (DESIGN-M4c §2.7)."""

    text_kind: Literal["question", "feedback"]
    text: str
    type: str
    difficulty: Literal["A1", "A2", "B1", "B2"]


class LessonVerdict(BaseModel):
    lesson: bool
    reason: str


class PairItem(BaseModel):
    text: str


class PairVerdict(BaseModel):
    correct: bool
    clear: bool
    reason: str


@pytest.fixture(autouse=True)
def judges(monkeypatch):
    """Two sample judges: one with one label field, and one with two."""
    monkeypatch.setitem(SPECS, "lesson", JudgeSpec("lesson", LessonItem, LessonVerdict, ("lesson",)))
    monkeypatch.setitem(SPECS, "pair", JudgeSpec("pair", PairItem, PairVerdict, ("correct", "clear")))


def entry(id: str, label: dict, split: str = "dev", item: dict = LESSON, **extra) -> dict:
    return {"id": id, "split": split, "source": "test", "item": item, "label": label, **extra}


@pytest.fixture
def labels_dir(tmp_path):
    entries = [
        entry("done", {"lesson": True}),
        entry("open", {"lesson": None}),
        entry("skip", {"lesson": False}, skip=True),
        entry("test1", {"lesson": False}, split="test"),
    ]
    (tmp_path / "lesson.yaml").write_text(yaml.safe_dump(entries))
    return tmp_path


def outcome(id: str, label: dict, verdict: dict | None, item: dict = LESSON) -> Outcome:
    return Outcome(id, item, label, verdict, error=None if verdict else "timeout")


# The labeled items


def test_only_complete_labels_that_are_not_skipped_count(labels_dir):
    labeled = LabeledSet("lesson", labels_dir)
    assert [i.id for i in labeled.split("dev")] == ["done"]
    assert [i.id for i in labeled.split("test")] == ["test1"]
    assert labeled.examples()["done"] == {"inputs": LESSON, "outputs": {"lesson": True}, "split": "dev"}


def test_an_item_needs_all_its_labels(tmp_path):
    item = {"text": "x"}
    entries = [
        entry("half", {"correct": True, "clear": None}, item=item),
        entry("full", {"correct": True, "clear": False}, item=item),
    ]
    (tmp_path / "pair.yaml").write_text(yaml.safe_dump(entries))
    assert [i.id for i in LabeledSet("pair", tmp_path).items] == ["full"]


def test_a_bad_hand_written_entry_is_a_problem_and_not_a_crash(tmp_path):
    entries = [
        entry("level", {"lesson": True}, item=LESSON | {"difficulty": "a1"}),
        {"id": "nosplit", "item": LESSON, "label": {"lesson": True}},
        {"split": "dev", "item": LESSON, "label": {"lesson": True}},
        entry("good", {"lesson": False}),
    ]
    (tmp_path / "lesson.yaml").write_text(yaml.safe_dump(entries))
    labeled = LabeledSet("lesson", tmp_path)
    assert [p.split(":")[0] for p in labeled.problems] == ["level", "nosplit", "entry 3"]
    assert [i.id for i in labeled.items] == ["good"]


@pytest.mark.parametrize(
    "judge, label, item",
    [
        ("lesson", {"lesson": "false"}, LESSON),
        ("pair", {"correct": True, "clear": "yes"}, {"text": "x"}),
    ],
)
def test_a_label_of_the_wrong_type_is_a_problem_and_not_a_disagreement(tmp_path, judge, label, item):
    (tmp_path / f"{judge}.yaml").write_text(yaml.safe_dump([entry("bad", label, item=item)]))
    labeled = LabeledSet(judge, tmp_path)
    assert len(labeled.problems) == 1 and labeled.problems[0].startswith("bad: label ")
    assert labeled.items == []


def test_an_entry_or_a_label_that_is_not_a_mapping_is_a_problem(tmp_path):
    entries = [entry("good", {"lesson": True}), "todo", entry("flat", True)]  # type: ignore[arg-type]
    (tmp_path / "lesson.yaml").write_text(yaml.safe_dump(entries))
    labeled = LabeledSet("lesson", tmp_path)
    assert [p.split(":")[0] for p in labeled.problems] == ["entry 2", "flat"]
    assert [i.id for i in labeled.items] == ["good"]


def test_an_id_or_a_split_that_is_a_list_or_a_mapping_is_a_problem_and_not_a_crash(tmp_path):
    entries = [entry("good", {"lesson": True}), entry(["abc"], {"lesson": True}), entry("x", {"lesson": True})]  # type: ignore[arg-type]
    entries[2]["split"] = {"dev": 1}
    (tmp_path / "lesson.yaml").write_text(yaml.safe_dump(entries))
    labeled = LabeledSet("lesson", tmp_path)
    assert labeled.problems == [
        "entry 2: id must be one value, not ['abc']",
        "entry 3: split must be one value, not {'dev': 1}",
    ]
    assert [i.id for i in labeled.items] == ["good"]


def test_a_label_file_that_is_not_a_list_is_a_problem(tmp_path):
    (tmp_path / "lesson.yaml").write_text("id: one\n")
    assert LabeledSet("lesson", tmp_path).problems == ["lesson.yaml: must be a list of entries, not dict"]


def test_a_label_file_that_is_not_valid_yaml_is_a_problem(tmp_path):
    (tmp_path / "lesson.yaml").write_text("- id: one\n  label: {lesson: true\n")
    problems = LabeledSet("lesson", tmp_path).problems
    assert len(problems) == 1 and problems[0].startswith("lesson.yaml: not valid YAML: ")


def test_an_id_that_two_entries_have_is_a_problem(tmp_path):
    entries = [entry("manual1", {"lesson": True}), entry("manual1", {"lesson": False}, split="test")]
    (tmp_path / "lesson.yaml").write_text(yaml.safe_dump(entries))
    assert LabeledSet("lesson", tmp_path).problems == ["manual1: two or more entries have this id"]


# The LangSmith split before the AI calls


def example(id: str, label: dict) -> SimpleNamespace:
    return SimpleNamespace(metadata={"item": id}, inputs=LESSON, outputs=label)


def wanted(*ids: str) -> dict[str, dict]:
    return {i: {"inputs": LESSON, "outputs": {"lesson": True}, "split": "dev"} for i in ids}


def test_a_split_that_matches_the_labels_has_no_difference():
    assert split_difference([example("a", {"lesson": True})], wanted("a")) is None  # type: ignore[list-item]


@pytest.mark.parametrize(
    "examples, difference",
    [
        ([], "LangSmith has 0 examples, the labels have 1 items"),
        ([example("a", {"lesson": True})] * 2, "LangSmith has 2 examples, the labels have 1 items"),
        ([example("b", {"lesson": True})], "LangSmith has 1 examples, the labels have 1 items"),
        ([example("a", {"lesson": False})], "LangSmith has old values for a"),
    ],
)
def test_a_split_that_does_not_match_the_labels_has_a_difference(examples, difference):
    assert split_difference(examples, wanted("a")) == difference


class SlowClient:
    """LangSmith that shows the synced split only after `ready` reads."""

    def __init__(self, ready: int):
        self.reads, self.ready = 0, ready

    def list_examples(self, dataset_name: str, splits: list[str]):
        self.reads += 1
        return [example("done", {"lesson": True})] if self.reads >= self.ready else []


@pytest.mark.parametrize("ready, found", [(3, True), (99, False)])
async def test_the_check_waits_for_the_split_and_stops_when_it_never_matches(labels_dir, monkeypatch, ready, found):
    monkeypatch.setattr(judge_check, "SYNC_WAITS", (0, 0, 0))
    client = SlowClient(ready)
    check = JudgeCheck(None, "dev", client)  # type: ignore[arg-type]
    if found:
        assert len(await check._examples("ds", LabeledSet("lesson", labels_dir))) == 1
        assert client.reads == 3
    else:
        with pytest.raises(DatasetNotReady, match="ds, split dev: LangSmith has 0 examples"):
            await check._examples("ds", LabeledSet("lesson", labels_dir))
        assert client.reads == 4


# The agreement and the interval


def test_wilson_interval():
    low, high = wilson(9, 10)
    assert low == pytest.approx(0.5958, abs=1e-4) and high == pytest.approx(0.9821, abs=1e-4)
    assert wilson(10, 10)[1] == 1.0 and wilson(0, 0) == (None, None)


def test_an_item_agrees_only_when_all_values_agree():
    a = item_agreement(
        [
            {"correct": True, "clear": True},
            {"correct": True, "clear": False},
            {"correct": False, "clear": True},
            {"correct": True, "clear": True},
        ]
    )
    assert a.value == 0.5 and a.size == 4
    assert a.parts == {"correct": 0.75, "clear": 0.75}


@pytest.mark.parametrize(
    "value, low, state",
    [(0.97, 0.91, "tested"), (0.95, 0.9, "tested"), (0.95, 0.85, "tested, small set"), (0.89, 0.8, "not tested")],
)
def test_state(value, low, state):
    assert Agreement(value, low, 1.0, 100).state == state


# The result and the report


def lesson_result(split: str) -> CheckResult:
    outcomes = [outcome(f"ok{n}", {"lesson": False}, {"lesson": False, "reason": "A hint."}) for n in range(8)]
    outcomes += [
        outcome("wrong", {"lesson": True}, {"lesson": False, "reason": "Only a hint."}),
        outcome("failed", {"lesson": False}, None),
    ]
    return CheckResult("lesson", split, "k" * 64, outcomes)


def test_a_failed_judge_call_counts_as_a_disagreement():
    result = lesson_result("test")
    assert result.agreement.value == 0.8
    assert [o.id for o in result.disagreements()] == ["wrong", "failed"]
    assert [o.id for o in result.failed] == ["failed"]


def test_a_failed_call_makes_the_state_not_tested():
    outcomes = [outcome(f"ok{n}", {"lesson": False}, {"lesson": False, "reason": "A hint."}) for n in range(99)]
    result = CheckResult("lesson", "test", "k", [*outcomes, outcome("failed", {"lesson": False}, None)])
    assert result.agreement.state == "tested"
    assert result.state == "not tested"


def test_only_the_test_split_has_a_state():
    assert lesson_result("dev").state == "not tested"
    text = JudgeReport(lesson_result("dev"), "anthropic:m", "lesson-v1", "", 0.01).text()
    assert "State: none" in text


def test_the_report_shows_the_agreement_and_each_disagreement():
    text = JudgeReport(lesson_result("test"), "anthropic:m", "lesson-v1", "https://x", None).text()
    assert "Agreement: 80.0% (95% interval" in text
    assert "State: not tested (target 90%)" in text
    assert "Cost: no price" in text
    assert "### wrong" in text and "- lesson: label True, judge False" in text and "Only a hint." in text
    assert "### failed" in text and "Judge call failed: timeout" in text
    assert "### ok1" not in text


def test_the_cost_of_a_check_with_a_failed_call_says_it_is_not_complete():
    assert "Cost: $0.01, successful calls only" in JudgeReport(lesson_result("dev"), "m", "v", "", 0.01).text()
    ok = CheckResult("lesson", "dev", "k", [outcome("ok", {"lesson": False}, {"lesson": False, "reason": "r"})])
    assert "Cost: $0.01\n" in JudgeReport(ok, "m", "v", "", 0.01).text()
