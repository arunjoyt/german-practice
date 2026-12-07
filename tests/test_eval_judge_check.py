"""judge-check without AI calls and without LangSmith (DESIGN-M2a §5.1): the labeled items, the agreement,
the intervals, the states, and the report."""

from types import SimpleNamespace

import pytest
import yaml

import evals.judge_check as judge_check
from evals.agreement import Agreement, item_agreement, pair_agreement, pairs, wilson
from evals.judge_check import CheckResult, DatasetNotReady, JudgeCheck, LabeledSet, Outcome, split_difference
from evals.judge_report import JudgeReport

LESSON = {"text_kind": "question", "text": "Ich ___ müde.", "type": "fill_gap", "difficulty": "A1"}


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


def test_a_tool_call_item_needs_both_labels(tmp_path):
    item = {"question_input": "x", "tool": "list_topics", "args": {}, "next_question": {}}
    entries = [
        entry("half", {"correct_tool": True, "terms_fit": None}, item=item),
        entry("full", {"correct_tool": True, "terms_fit": False}, item=item),
    ]
    (tmp_path / "tool_call.yaml").write_text(yaml.safe_dump(entries))
    assert [i.id for i in LabeledSet("tool_call", tmp_path).items] == ["full"]


def test_no_duplicates_is_a_label_but_null_is_not(tmp_path):
    item = {"labels": ["a", "b"]}
    entries = [entry("none", {"groups": []}, item=item), entry("open", {"groups": None}, item=item)]
    (tmp_path / "duplicate_topics.yaml").write_text(yaml.safe_dump(entries))
    assert [i.id for i in LabeledSet("duplicate_topics", tmp_path).items] == ["none"]


def test_a_group_with_an_unknown_or_single_label_is_a_problem(tmp_path):
    item = {"labels": ["present tense", "verb forms present", "modal verbs"]}
    entries = [
        entry("typo", {"groups": [["present tense", "verb form present"]]}, item=item),
        entry("one", {"groups": [["modal verbs"]]}, item=item),
        entry("good", {"groups": [["present tense", "verb forms present"]]}, item=item),
    ]
    (tmp_path / "duplicate_topics.yaml").write_text(yaml.safe_dump(entries))
    problems = LabeledSet("duplicate_topics", tmp_path).problems
    assert [p.split(":")[0] for p in problems] == ["typo", "one"]


def test_a_label_in_two_groups_is_a_problem(tmp_path):
    item = {"labels": ["present tense", "verb forms present", "Präsens"]}
    groups = [["present tense", "verb forms present"], ["present tense", "Präsens"]]
    (tmp_path / "duplicate_topics.yaml").write_text(yaml.safe_dump([entry("twice", {"groups": groups}, item=item)]))
    assert LabeledSet("duplicate_topics", tmp_path).problems == ["twice: 'present tense' is in more than one group"]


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
        ("tool_call", {"correct_tool": True, "terms_fit": "yes"}, None),
        ("duplicate_topics", {"groups": True}, {"labels": ["a", "b"]}),
        ("duplicate_topics", {"groups": [["a", 1]]}, {"labels": ["a", "b"]}),
    ],
)
def test_a_label_of_the_wrong_type_is_a_problem_and_not_a_disagreement(tmp_path, judge, label, item):
    item = item or {"question_input": "q", "tool": "t", "args": {}, "next_question": {}}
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


def test_a_tool_call_item_agrees_only_when_both_values_agree():
    a = item_agreement(
        [
            {"correct_tool": True, "terms_fit": True},
            {"correct_tool": True, "terms_fit": False},
            {"correct_tool": False, "terms_fit": True},
            {"correct_tool": True, "terms_fit": True},
        ]
    )
    assert a.value == 0.5 and a.size == 4
    assert a.parts == {"correct_tool": 0.75, "terms_fit": 0.75}


def test_pairs_of_a_group():
    assert pairs([["a", "b", "c"], ["d", "e"]]) == {
        frozenset(p) for p in [("a", "b"), ("a", "c"), ("b", "c"), ("d", "e")]
    }


def test_pair_agreement_adds_the_pairs_of_all_lists():
    first = (pairs([["a", "b"], ["c", "d"]]), pairs([["a", "b"]]))  # one extra pair from the judge
    second = (set(), pairs([["x", "y"]]))  # one missed pair
    a = pair_agreement([first, second])
    assert a.value == pytest.approx(1 / 3)
    assert a.parts == {"precision": 0.5, "recall": 0.5}
    assert a.size == 2


def test_a_judge_that_finds_no_duplicates_gets_zero():
    assert pair_agreement([(set(), pairs([["a", "b"]]))]).value == 0


def test_no_pairs_at_all_gives_no_value():
    a = pair_agreement([(set(), set())])
    assert a.value is None and a.state == "not tested"


def test_the_bootstrap_interval_contains_the_value_and_repeats():
    lists = [(pairs([["a", "b"]]), pairs([["a", "b"]]))] * 9 + [(set(), pairs([["c", "d"]]))]
    a = pair_agreement(lists)
    assert a.low is not None and a.high is not None
    assert a.low <= a.value <= a.high  # type: ignore[operator]
    assert pair_agreement(lists) == a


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


def test_a_failed_topic_list_is_a_disagreement_but_not_a_match():
    item = {"labels": ["a", "b", "c"]}
    lists = [outcome("good", {"groups": [["a", "b"]]}, {"groups": [["a", "b"]]}, item=item)]
    lists += [outcome("failed", {"groups": []}, None, item=item)]
    result = CheckResult("duplicate_topics", "test", "k", lists)
    assert [o.id for o in result.disagreements()] == ["failed"]
    assert result.agreement.size == 1
    assert result.state == "not tested"
    text = JudgeReport(result, "m", "v", "", 0.0).text()
    assert "The agreement leaves these lists out. So the state is not tested." in text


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


def test_the_report_shows_the_pairs_that_differ():
    item = {"labels": ["a", "b", "c"]}
    o = outcome("list1", {"groups": [["a", "b"]]}, {"groups": [["b", "c"]]}, item=item)
    text = JudgeReport(CheckResult("duplicate_topics", "dev", "k", [o]), "m", "v", "", 0.0).text()
    assert "- Only the label: a = b" in text and "- Only the judge: b = c" in text
    assert "precision: 0.0%" in text


def test_the_report_counts_the_pairs_and_the_lists_with_no_pair():
    item = {"labels": ["a", "b", "c"]}
    lists = [outcome("pair", {"groups": [["a", "b"]]}, {"groups": [["a", "b"]]}, item=item)]
    lists += [outcome(f"none{n}", {"groups": []}, {"groups": []}, item=item) for n in range(3)]
    text = JudgeReport(CheckResult("duplicate_topics", "dev", "k", lists), "m", "v", "", 0.0).text()
    assert "- Pairs: 1 in the labels, 1 from the judge" in text
    assert "- Lists with no pair in the label or the judge: 3." in text
    assert "The labels have no duplicate pair" not in text


def test_the_report_says_when_the_labels_have_no_pair():
    item = {"labels": ["a", "b"]}
    lists = [outcome("none", {"groups": []}, {"groups": []}, item=item)]
    text = JudgeReport(CheckResult("duplicate_topics", "test", "k", lists), "m", "v", "", 0.0).text()
    assert "Agreement: n/a" in text and "The labels have no duplicate pair." in text


def test_the_cost_of_a_check_with_a_failed_call_says_it_is_not_complete():
    assert "Cost: $0.01, successful calls only" in JudgeReport(lesson_result("dev"), "m", "v", "", 0.01).text()
    ok = CheckResult("lesson", "dev", "k", [outcome("ok", {"lesson": False}, {"lesson": False, "reason": "r"})])
    assert "Cost: $0.01\n" in JudgeReport(ok, "m", "v", "", 0.01).text()
