"""The code metrics and the counts on fixed turn lists (DESIGN-M2a §14, test 2)."""

from evals.counts import Counts, one_word_changed
from evals.metrics import (
    Ratio,
    Transcript,
    code_metrics,
    difficulty_after_correct,
    difficulty_after_wrong,
    long_feedback,
    mistake_focus,
    mistakes_return,
    open_mistakes,
    sentence_count,
    summary_metrics,
    tool_call_turns,
    topic_variety,
)


def turn(seq: int, result: str | None = "correct", difficulty: str = "A1", topic: str = "t", **fields) -> dict:
    base = dict(
        id=seq,
        seq=seq,
        result=result,
        difficulty=difficulty,
        topic=topic,
        type="fill_gap",
        source="tutor",
        prompt=f"Frage {seq} ___.",
        answered_at=f"2026-12-06T10:{seq:02d}:00+00:00",
        reason=None,
        persona_rule=None,
    )
    return base | fields


def seeded(t: dict) -> dict:
    t = t | {"seeded": True}
    t.pop("persona_rule")
    return t


def transcript(turns: list[dict], ai_calls: list[dict] | None = None) -> Transcript:
    return Transcript(turns, ai_calls or [])


def test_topic_variety():
    turns = [turn(i, topic=f"topic {i % 9}") for i in range(1, 41)]
    assert topic_variety(transcript(turns)) == 9.0
    # Only the first 30 played questions count, and labels are compared after normalization.
    assert topic_variety(transcript([turn(1, topic="Dativ"), turn(2, topic="dativ ")])) == 1.0
    assert topic_variety(transcript([])) is None


def test_difficulty_after_wrong():
    wrong3 = [turn(1, "wrong", "A2"), turn(2, "wrong", "A2"), turn(3, "wrong", "B1")]
    assert difficulty_after_wrong(transcript([*wrong3, turn(4, difficulty="B1")])) == Ratio(1, 1)
    assert difficulty_after_wrong(transcript([*wrong3, turn(4, difficulty="B2")])) == Ratio(0, 1)
    # A null result ends a run. The last turn of the run has no next question.
    broken = [turn(1, "wrong"), turn(2, None), turn(3, "wrong"), turn(4, "wrong")]
    assert difficulty_after_wrong(transcript(broken)) == Ratio(0, 0)
    # Six wrong answers in a row are two events, not four.
    six = [turn(i, "wrong") for i in range(1, 7)] + [turn(7)]
    assert difficulty_after_wrong(transcript(six)) == Ratio(2, 2)


def test_difficulty_after_correct():
    five = [turn(i, difficulty="A2") for i in range(1, 6)]
    up = [turn(6, difficulty="A2"), turn(7, difficulty="A2"), turn(8, difficulty="B1")]
    assert difficulty_after_correct(transcript(five + up)) == Ratio(1, 1)
    assert difficulty_after_correct(transcript(five + up[:2] + [turn(8, difficulty="A1")])) == Ratio(0, 1)
    # Fewer than 3 next questions, or B2: no event.
    assert difficulty_after_correct(transcript(five + up[:2])) == Ratio(0, 0)
    b2 = [turn(i, difficulty="B2") for i in range(1, 9)]
    assert difficulty_after_correct(transcript(b2)) == Ratio(0, 0)


def test_mistakes_return():
    back = [turn(1, "wrong", topic="dativ")] + [turn(i, topic="x") for i in range(2, 16)] + [turn(16, topic="dativ")]
    assert mistakes_return(transcript(back)) == Ratio(1, 1)
    gone = [turn(1, "wrong", topic="dativ")] + [turn(i, topic="x") for i in range(2, 17)]
    assert mistakes_return(transcript(gone)) == Ratio(0, 1)
    # Near the end of the run, a topic that did not come back yet is no event.
    assert mistakes_return(transcript(gone[:10])) == Ratio(0, 0)


def test_seeded_turns_are_history_only():
    history = [seeded(turn(i, "wrong", topic="old")) for i in range(1, 4)]
    played = [turn(4, topic="new"), turn(5, topic="new")]
    tr = transcript(history + played)
    assert tr.played == played
    assert topic_variety(tr) == 1.0
    # The first played question follows 3 seeded wrong answers, so it is judged.
    assert difficulty_after_wrong(tr) == Ratio(1, 1)
    # Only the last seeded wrong answer has a played turn next.
    assert mistakes_return(tr) == Ratio(0, 0)


def test_open_mistakes():
    """DESIGN-M1 §4.3: last result wrong, not in the last 10 answers, oldest first, at most 5."""
    old = [turn(i, "wrong", topic=f"old {i}") for i in range(1, 8)]
    closed = [turn(8, "wrong", topic="closed"), turn(9, topic="closed")]
    unchecked = [turn(10, None, topic="old 1")]  # a null result does not close a mistake topic
    recent = [turn(i, topic=f"recent {i}") for i in range(11, 21)]
    assert open_mistakes(old + closed + unchecked + recent) == ["old 2", "old 3", "old 4", "old 5", "old 6"]
    assert open_mistakes(old) == []  # all in the last 10 answers


def test_mistake_focus():
    history = [seeded(turn(i, "wrong", topic="dativ")) for i in range(1, 2)]
    history += [seeded(turn(i, topic=f"t{i}")) for i in range(2, 12)]
    played = [turn(12, topic="dativ"), turn(13, topic="other")]
    assert mistake_focus(transcript(history + played)) == Ratio(1, 2)


def test_tool_call_turns():
    calls = [{"turn_id": 2, "tool_calls": 1, "kind": "question"}, {"turn_id": 3, "tool_calls": 0, "kind": "question"}]
    assert tool_call_turns(transcript([turn(1), turn(2), turn(3)], calls)) == Ratio(1, 3)


def test_long_feedback():
    reasons = ["Use 'bist'.", "One. Two. Three.", "Wie geht's? Gut! Danke."]
    turns = [turn(i, "wrong", reason=r) for i, r in enumerate(reasons, 1)] + [turn(4)]
    assert long_feedback(transcript(turns)) == Ratio(2, 3)
    assert sentence_count("Use 'bist', not 'bin'. Du bist nett.") == 2
    assert sentence_count("Richtig! Gut gemacht? Ja.") == 3
    assert sentence_count("") == 0


def test_sentence_count_skips_abbreviations_and_numbers():
    assert sentence_count("Use the dative here, e.g. mit dem Mann. The verb takes the dative.") == 2
    assert sentence_count("Nach mit kommt der Dativ, z. B. mit dem Mann.") == 1
    assert sentence_count("Das ist die 1. Person. Sie ist Singular.") == 2
    assert sentence_count("Verben wie sein, bleiben usw. nehmen den Nominativ, d. h. kein Akkusativ.") == 1


def test_sentence_count_skips_gaps():
    assert sentence_count('The full sentence should read "Gestern bin ich ... gefahren."') == 1
    assert sentence_count('The verb must be split: "rufe ... an". You wrote the infinitive.') == 2
    assert sentence_count('Use "(...)" for the gap. Then write the verb.') == 2
    assert sentence_count("Ich weiß nicht... Vielleicht morgen.") == 2


def test_no_data():
    assert code_metrics({}, None)["results"][0]["score"] is None
    results = {r["key"]: r for r in code_metrics({}, {"turns": [], "ai_calls": []})["results"]}
    assert results["topic_variety"]["score"] is None
    assert results["long_feedback"] == {"key": "long_feedback", "score": None, "comment": "0/0"}


def test_summary_adds_the_events_of_all_scenarios():
    one = {"turns": [turn(1, "wrong"), turn(2, "wrong"), turn(3, "wrong"), turn(4)], "ai_calls": []}
    up = {"turns": [*one["turns"][:3], turn(4, difficulty="B1")], "ai_calls": []}
    results = {r["key"]: r["score"] for r in summary_metrics([one, up, None])}
    assert results["run_difficulty_after_wrong"] == 0.5
    assert results["run_topic_variety"] == 1.0
    assert results["run_long_feedback"] is None


def test_counts():
    turns = [
        turn(1, source="starter"),
        turn(2, source="safe"),
        turn(3, source="starter"),  # the last safe tier
        turn(4, type="free_write", result="wrong"),
        turn(5, type="free_write", result="wrong", persona_rule=1),
    ]
    calls = [
        {"id": 1, "turn_id": 2, "kind": "question", "outcome": "invalid_question"},
        {"id": 2, "turn_id": 2, "kind": "question", "outcome": "invalid_question"},
        {"id": 3, "turn_id": 4, "kind": "question", "outcome": "invalid_question"},
        {"id": 4, "turn_id": 4, "kind": "question", "outcome": "ok"},
        {"id": 5, "turn_id": 5, "kind": "question", "outcome": "ok_repeated_topic"},
        {"id": 6, "turn_id": 4, "kind": "check", "outcome": "ok"},
    ]
    c = Counts()
    c.add(transcript(turns, calls))
    assert c.question_types == {"fill_gap": 3, "free_write": 2}
    assert (c.question_turns, c.invalid_first_try, c.invalid_second_try) == (3, 2, 1)
    assert (c.safe_questions, c.repeated_topics) == (2, 1)
    assert (c.free_write_persona_correct, c.free_write_app_wrong) == (1, 1)


def test_counts_with_a_call_that_has_no_turn():
    calls = [
        {"id": 1, "turn_id": 2, "kind": "question", "outcome": "ok"},
        {"id": 2, "turn_id": None, "kind": "question", "outcome": "ok_repeated_topic"},
    ]
    c = Counts()
    c.add(transcript([turn(1), turn(2)], calls))
    assert (c.question_turns, c.invalid_first_try, c.repeated_topics) == (1, 0, 1)


def test_one_word_changed():
    prompts = [
        "Am Abend ___ ich meine Freundin an.",
        "Am Abend ___ ich meine Mutter an.",  # one word replaced
        "Ich wohne in Berlin.",
        "Ich wohne in Berlin.",  # the same question is not counted here
        "Jeden Abend ___ ich meine liebe Mutter an.",  # two words
        "Abend ___ ich meine Mutter an.",  # one word removed
    ]
    turns = [turn(i, prompt=p) for i, p in enumerate(prompts, 1)]
    assert one_word_changed(transcript(turns)) == 2
