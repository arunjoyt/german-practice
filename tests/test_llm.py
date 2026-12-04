"""Agent and usage recorder tests with a fake model (design §15, item 4). No AI calls."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, ToolMessage

from german_practice.llm import AICallFailed, _Call
from german_practice.tools import TutorContext
from tests.fakes import Rows, Slow, call, fake_db, make_llm, reply

Q = dict(
    type="fill_gap",
    difficulty="A1",
    topic="sein present",
    theme="daily life",
    prompt="Ich ___ da.",
    meaning_en=None,
    accepted_answers=["bin"],
)
CHECK = dict(correct=False, correct_answer="bin", reason="With 'ich', use 'bin'.")


def ctx():
    return TutorContext(uuid4(), fake_db(topic_stats=[], search_turns=[]))


async def ask(llm, validate=lambda q: []):
    c = ctx()
    return await llm.question(c.learner_id, c, "data", validate)


def tool_messages(fake) -> list[ToolMessage]:
    return [m for m in fake.seen[-1] if isinstance(m, ToolMessage)]


async def test_question_without_tools():
    rows = Rows()
    llm, _ = make_llm(rows, question=[reply(call("Question", **Q))])
    out = await ask(llm)
    (row,) = rows.rows
    assert out.question.prompt == "Ich ___ da." and out.call_id == row.call_id
    assert (row.kind, row.outcome, row.tool_calls, row.turn_id) == ("question", "ok", 0, None)
    assert (row.model, row.prompt_version) == ("fake:question", "question-test")


async def test_tool_limit_does_not_count_output_tool_call():
    # Design §3.2 rule 1: with run_limit=1, one real tool call and then the output both work.
    rows = Rows()
    llm, fake = make_llm(rows, question=[reply(call("list_topics")), reply(call("Question", **Q))])
    await ask(llm)
    assert [m.content for m in tool_messages(fake["question"])] == ["No topics yet."]
    assert rows.rows[0].tool_calls == 1


async def test_second_tool_call_is_blocked():
    rows = Rows()
    llm, fake = make_llm(
        rows,
        question=[
            reply(call("list_topics")),
            reply(call("search_turn_log", topic="x")),
            reply(call("Question", **Q)),
        ],
    )
    await ask(llm)
    contents = [m.content for m in tool_messages(fake["question"])]
    assert contents[0] == "No topics yet." and "limit" in contents[1].lower()
    # M2a §12: the tools column keeps the call that the limit blocked. It has no tool results.
    blocked = {"name": "search_turn_log", "args": {"topic": "x"}}
    assert rows.rows[0].tools == [{"name": "list_topics", "args": {}}, blocked]
    assert rows.rows[0].tool_calls == 2


async def test_parallel_tool_calls_count_each_call():
    llm, fake = make_llm(
        question=[
            reply(call("list_topics"), call("search_turn_log")),
            reply(call("Question", **Q)),
        ]
    )
    await ask(llm)
    contents = sorted(m.content for m in tool_messages(fake["question"]))
    assert len(contents) == 2 and sum("limit" in c.lower() for c in contents) == 1


async def test_model_call_limit_raises():
    rows = Rows()
    llm, fake = make_llm(rows, question=[reply(call("list_topics")) for _ in range(5)])
    with pytest.raises(AICallFailed) as e:
        await ask(llm)
    assert e.value.outcome == "error" and fake["question"].calls == 3
    assert rows.rows[0].outcome == "error" and rows.rows[0].call_id == e.value.call_id


async def test_question_output_not_matching_schema():
    rows = Rows()
    llm, fake = make_llm(rows, question=[reply(call("Question", type="poem")), reply(call("Question", **Q))])
    with pytest.raises(AICallFailed):
        await ask(llm)
    assert fake["question"].calls == 1  # handle_errors=False: no second try
    assert rows.rows[0].outcome == "error"


async def test_invalid_question_outcome():
    rows = Rows()
    llm, _ = make_llm(rows, question=[reply(call("Question", **Q))])
    with pytest.raises(AICallFailed) as e:
        await ask(llm, validate=lambda q: ["bad"])
    assert e.value.outcome == "invalid_question" and rows.rows[0].outcome == "invalid_question"


async def test_time_limit_after_one_model_call_records_its_tokens():
    rows = Rows()
    llm, _ = make_llm(
        rows,
        time_limits={"question": 0.2},
        question=[reply(call("list_topics")), Slow(2, reply(call("Question", **Q)))],
    )
    with pytest.raises(AICallFailed) as e:
        await ask(llm)
    (row,) = rows.rows
    assert e.value.outcome == "timeout" and row.outcome == "timeout"
    assert (row.input_tokens, row.output_tokens, row.usage_complete) == (100, 20, False)


async def test_trace_metadata():
    learner = uuid4()
    llm, fake = make_llm(check=[reply(call("CheckResult", **CHECK))], question=[reply(call("Question", **Q))])
    await llm.check(learner, 7, "data")
    meta = fake["check"].run_metadata[0]
    assert (meta["thread_id"], meta["turn_id"], meta["kind"]) == (str(learner), 7, "check")
    assert meta["prompt_version"] == "check-test" and meta["call_id"]
    out = await ask(llm)
    meta = fake["question"].run_metadata[0]
    assert (meta["kind"], meta["turn_id"], meta["call_id"]) == ("question", None, str(out.call_id))


async def test_check_ok():
    rows = Rows()
    llm, fake = make_llm(rows, check=[reply(call("CheckResult", **CHECK))])
    result = await llm.check(uuid4(), 7, "data")
    assert result.correct_answer == "bin"
    assert (rows.rows[0].turn_id, rows.rows[0].input_tokens, rows.rows[0].usage_complete) == (7, 100, True)
    system, human = fake["check"].seen[0]
    assert system.content == "check system prompt" and human.content == "data"


@pytest.mark.parametrize(
    "bad",
    [
        reply(call("CheckResult", correct="maybe")),
        AIMessage(
            content="no tool call", usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}
        ),
    ],
)
async def test_check_output_not_matching_schema_records_tokens(bad):
    rows = Rows()
    llm, _ = make_llm(rows, check=[bad])
    with pytest.raises(AICallFailed) as e:
        await llm.check(uuid4(), 7, "data")
    assert e.value.outcome == "error" and e.value.raw is not None
    assert (rows.rows[0].outcome, rows.rows[0].input_tokens, rows.rows[0].usage_complete) == ("error", 100, True)


async def test_check_time_limit():
    rows = Rows()
    llm, _ = make_llm(rows, time_limits={"check": 0.1}, check=[Slow(1, reply(call("CheckResult", **CHECK)))])
    with pytest.raises(AICallFailed):
        await llm.check(uuid4(), 7, "data")
    assert (rows.rows[0].outcome, rows.rows[0].usage_complete) == ("timeout", False)


async def test_provider_error():
    rows = Rows()
    llm, _ = make_llm(rows, why=[RuntimeError("503")])
    with pytest.raises(AICallFailed):
        await llm.why(uuid4(), 7, "data")
    assert rows.rows[0].outcome == "error" and rows.rows[0].kind == "why"


async def test_failed_call_logs_its_cause(caplog):
    llm, _ = make_llm(Rows(), why=[RuntimeError("401 invalid x-api-key")])
    with pytest.raises(AICallFailed):
        await llm.why(uuid4(), 7, "data")
    assert "why call error: RuntimeError('401 invalid x-api-key')" in caplog.text


async def test_run_name_is_the_call_kind():
    seen = []

    class RootNames(BaseCallbackHandler):
        def on_chain_start(self, serialized, inputs, *, parent_run_id=None, **kwargs):
            if parent_run_id is None:
                seen.append(kwargs.get("name"))

    llm, _ = make_llm(check=[reply(call("CheckResult", **CHECK))], question=[reply(call("Question", **Q))])
    with patch.object(_Call, "config", lambda self, f=_Call.config: f(self) | {"callbacks": [self.usage, RootNames()]}):
        await llm.check(uuid4(), 7, "data")
        await ask(llm)
    assert seen == ["check", "question"]


async def test_provider_model_comes_from_the_response():
    rows = Rows()
    named = AIMessage(content="", tool_calls=[call("list_topics")], response_metadata={"model_name": "claude-x-1"})
    llm, _ = make_llm(rows, question=[named, reply(call("Question", **Q))], check=[reply(call("CheckResult", **CHECK))])
    await ask(llm)
    await llm.check(uuid4(), 7, "data")
    question_row, check_row = rows.rows
    # A later reply with no model ID does not clear the ID. `model` keeps the configured string.
    assert (question_row.model, question_row.provider_model) == ("fake:question", "claude-x-1")
    assert (check_row.provider_model, check_row.tools) == ("", [])
