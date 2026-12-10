"""Candidate items for the labeled sets (DESIGN-M2a §5.1). No AI call, no LangSmith."""

import random

import pytest
import yaml

from evals.candidates import LabelFile, LabelFileError, add_candidates, lesson_candidates, tool_call_candidates
from evals.judges import SPECS
from evals.results import RowResult, RunInfo, write_results

QUESTION = {"type": "fill_gap", "difficulty": "A1", "topic": "sein present", "prompt": "Heute ___ wir zu Hause. (be)"}


def turn(seq: int, prompt: str, topic: str, source: str = "tutor", seeded: bool = False) -> dict:
    return {
        "id": 100 + seq,
        "seq": seq,
        "source": source,
        "type": "fill_gap",
        "difficulty": "A1",
        "topic": topic,
        "prompt": prompt,
        "seeded": seeded,
    }


def question_call(turn_id: int, call_id: str, tools: list[dict]) -> dict:
    return {"kind": "question", "call_id": call_id, "turn_id": turn_id, "tools": tools}


def row(scenario: str, n: int) -> RowResult:
    turns = [
        turn(1, "Ich ___ müde.", "sein present", source="starter"),
        turn(2, "Er ___ alt.", "sein present", seeded=True),
        *[turn(s, f"{scenario} question {s} ___.", f"{scenario} topic {s % 4}") for s in range(3, 3 + n)],
    ]
    calls = [question_call(103, f"{scenario}-call", [{"name": "list_topics", "args": {}}])]
    return RowResult(scenario, "learner", turns, calls, scores=[])


@pytest.fixture
def run(tmp_path):
    folder = tmp_path / "results" / "run1"
    info = RunInfo("run1", "scripted", "abc", "main", "2026-12-06", {}, {}, experiment_name="scripted-abc")
    write_results(folder, info, [row("a1", 60), row("b1", 60)])
    return folder


async def no_calls(experiment_name: str) -> dict:
    return {}


async def add(judge, run, labels_dir, fetch=no_calls, seed=1):
    return await add_candidates(judge, [run], fetch, random.Random(seed), labels_dir)


async def test_lesson_takes_only_the_tutor_questions_of_the_run(run, tmp_path):
    await add("lesson", run, tmp_path)
    texts = {e["item"]["text"] for e in LabelFile("lesson", tmp_path).entries}
    assert texts and all("question" in t for t in texts)  # no starter question, no seeded turn


async def test_each_split_gets_its_target_and_no_more(run, tmp_path):
    added = await add("lesson", run, tmp_path)
    assert added.found == 120
    assert added.added == {"dev": 30, "test": 60}
    assert added.missing == {"dev": 0, "test": 0}
    assert (await add("lesson", run, tmp_path)).added.total() == 0


async def test_a_new_item_has_an_empty_label_and_a_valid_input(run, tmp_path):
    await add("lesson", run, tmp_path)
    entry = LabelFile("lesson", tmp_path).entries[0]
    assert entry["label"] == {"lesson": None}
    assert entry["split"] in ("dev", "test")
    SPECS["lesson"].item.model_validate(entry["item"])
    assert "# label.lesson: true or false." in (tmp_path / "lesson.yaml").read_text()  # the label rules


async def test_a_skipped_item_is_replaced_and_not_added_again(run, tmp_path):
    await add("lesson", run, tmp_path)
    path = tmp_path / "lesson.yaml"
    entries = yaml.safe_load(path.read_text())
    skipped = entries[0] | {"skip": True}
    path.write_text("# my notes\n" + yaml.safe_dump([skipped, *entries[1:]], allow_unicode=True))

    added = await add("lesson", run, tmp_path, seed=2)

    assert added.added == {skipped["split"]: 1}
    text = path.read_text()
    assert text.startswith("# my notes\n")
    assert text.count(f"id: {skipped['id']}") == 1


async def test_duplicate_topics_takes_one_list_for_each_learner(run, tmp_path):
    added = await add("duplicate_topics", run, tmp_path)
    assert added.found == 2
    labels = LabelFile("duplicate_topics", tmp_path).entries[0]["item"]["labels"]
    assert labels[0] == "sein present" and len(labels) == len(set(labels))


async def test_tool_call_uses_the_input_from_the_trace(run, tmp_path):
    async def fetch(experiment_name):
        assert experiment_name == "scripted-abc"
        return {"a1-call": ("answered_turns: 2\n\nlast_result: correct", QUESTION)}

    added = await add("tool_call", run, tmp_path, fetch)

    assert added.found == 1  # the call of b1 has no trace
    entry = LabelFile("tool_call", tmp_path).entries[0]
    assert entry["item"]["question_input"] == "answered_turns: 2\n\nlast_result: correct"
    assert entry["item"]["tool"] == "list_topics" and entry["item"]["next_question"] == QUESTION
    assert entry["label"] == {"correct_tool": None, "terms_fit": None}
    assert "seq 3" in entry["source"]
    assert "|" in (tmp_path / "tool_call.yaml").read_text()  # the input reads as block text


def test_each_tool_of_a_call_is_one_candidate():
    tools = [{"name": "list_topics", "args": {}}, {"name": "search_turn_log", "args": {"topic": "dative"}}]
    rows = [RowResult("a1", "learner", [], [question_call(1, "c1", tools)], scores=[])]
    candidates = tool_call_candidates("run1", rows, {"c1": ("input", QUESTION)})
    assert [c.item.model_dump()["tool"] for c in candidates] == ["list_topics", "search_turn_log"]


async def test_a_bad_label_file_stops_before_the_runs_are_read(tmp_path):
    (tmp_path / "lesson.yaml").write_text("- todo\n")
    with pytest.raises(LabelFileError, match="entry 1: not a mapping: 'todo'"):
        await add_candidates("lesson", [tmp_path / "no-run"], no_calls, random.Random(0), tmp_path)


def test_lesson_takes_the_feedback_on_the_answers_of_ai_learners():
    ai_turn = turn(3, "Ich ___ Anna.", "sein present") | {
        "answer": "bist",
        "reason": "With ich, sein is bin.",
        "learner_call": {"model": "fake"},
    }
    # "I don't know" gets the correct answer and no reason from the app, so it has no feedback text.
    gave_up = turn(4, "Du ___ nett.", "sein present") | {
        "answer": None,
        "reason": None,
        "learner_call": {"model": "fake"},
    }
    scripted = turn(5, "Er ___ alt.", "sein present") | {"answer": "sind", "reason": "Er ist."}
    candidates = lesson_candidates("run1", [RowResult("ai_a1", "l", [ai_turn, gave_up, scripted], [], [])])
    feedback = [c.item for c in candidates if c.item.text_kind == "feedback"]  # type: ignore[attr-defined]
    assert [f.model_dump(exclude_none=True) for f in feedback] == [
        {
            "text_kind": "feedback",
            "text": "With ich, sein is bin.",
            "type": "fill_gap",
            "difficulty": "A1",
            "question": "Ich ___ Anna.",
            "learner_answer": "bist",
        }
    ]
