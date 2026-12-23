"""The AI calls and the usage recorder with a fake model (design §15, item 4). No AI calls."""

from unittest.mock import patch
from uuid import uuid4

import pytest
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage

from german_practice.llm import AICallFailed, _Call
from tests.fakes import Rows, Slow, call, make_llm, reply

Q = dict(sentence="Ich bin da.", meaning_en="I am here.", gap="bin")
CHECK = dict(correct=False, correct_answer="bin", reason="With 'ich', use 'bin'.")


async def ask(llm, validate=lambda q: []):
    return await llm.question(uuid4(), "data", validate)


async def test_question_ok():
    rows = Rows()
    llm, fake = make_llm(rows, question=[reply(call("QuestionDraft", **Q))])
    out = await ask(llm)
    (row,) = rows.rows
    assert out.question.prompt == "Ich ___ da." and out.call_id == row.call_id
    assert (row.kind, row.outcome, row.turn_id) == ("question", "ok", None)
    assert (row.model, row.prompt_version) == ("fake:question", "question-test")
    system, human = fake["question"].seen[0]
    assert system.content == "question system prompt" and human.content == "data"


async def test_question_is_one_model_call():
    """No tools and no second request (SPEC §7.1)."""
    rows = Rows()
    broken = reply(call("QuestionDraft", meaning_en="x"))
    llm, fake = make_llm(rows, question=[broken, reply(call("QuestionDraft", **Q))])
    with pytest.raises(AICallFailed) as e:
        await ask(llm)
    assert fake["question"].calls == 1
    assert e.value.outcome == "error" and rows.rows[0].outcome == "error"


async def test_invalid_question_outcome():
    rows = Rows()
    llm, _ = make_llm(rows, question=[reply(call("QuestionDraft", **Q))])
    with pytest.raises(AICallFailed) as e:
        await ask(llm, validate=lambda q: ["bad", "worse"])
    assert e.value.outcome == "invalid_question" and rows.rows[0].outcome == "invalid_question"
    assert e.value.detail == "bad; worse" and e.value.raw.sentence == "Ich bin da."


async def test_question_time_limit_records_the_call():
    rows = Rows()
    llm, _ = make_llm(rows, time_limits={"question": 0.1}, question=[Slow(1, reply(call("QuestionDraft", **Q)))])
    with pytest.raises(AICallFailed) as e:
        await ask(llm)
    (row,) = rows.rows
    assert e.value.outcome == "timeout" and row.outcome == "timeout"
    assert (row.input_tokens, row.usage_complete) == (0, False)


async def test_trace_metadata():
    learner = uuid4()
    llm, fake = make_llm(check=[reply(call("CheckResult", **CHECK))], question=[reply(call("QuestionDraft", **Q))])
    await llm.check(learner, 7, "data")
    meta = fake["check"].run_metadata[0]
    assert (meta["thread_id"], meta["turn_id"], meta["kind"]) == (str(learner), 7, "check")
    assert meta["prompt_version"] == "check-test" and meta["call_id"]
    out = await ask(llm)
    meta = fake["question"].run_metadata[0]
    assert (meta["kind"], meta["turn_id"], meta["call_id"]) == ("question", None, str(out.call_id))


async def test_each_call_sets_its_output_method():
    """The question model does not support a forced tool call (ADR 0016)."""
    llm, fake = make_llm(check=[reply(call("CheckResult", **CHECK))], question=[reply(call("QuestionDraft", **Q))])
    await llm.check(uuid4(), 7, "data")
    await ask(llm)
    assert (fake["check"].methods, fake["question"].methods) == (["function_calling"], ["json_schema"])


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
    llm, _ = make_llm(rows, question=[RuntimeError("503")])
    with pytest.raises(AICallFailed):
        await ask(llm)
    assert rows.rows[0].outcome == "error" and rows.rows[0].kind == "question"


async def test_failed_call_logs_its_cause(caplog):
    llm, _ = make_llm(Rows(), question=[RuntimeError("401 invalid x-api-key")])
    with pytest.raises(AICallFailed):
        await ask(llm)
    assert "question call error: RuntimeError('401 invalid x-api-key')" in caplog.text


async def test_run_name_is_the_call_kind():
    seen = []

    class RootNames(BaseCallbackHandler):
        def on_chain_start(self, serialized, inputs, *, parent_run_id=None, **kwargs):
            if parent_run_id is None:
                seen.append(kwargs.get("name"))

    llm, _ = make_llm(check=[reply(call("CheckResult", **CHECK))], question=[reply(call("QuestionDraft", **Q))])
    with patch.object(_Call, "config", lambda self, f=_Call.config: f(self) | {"callbacks": [self.usage, RootNames()]}):
        await llm.check(uuid4(), 7, "data")
        await ask(llm)
    assert seen == ["check", "question"]


async def test_provider_model_comes_from_the_response():
    rows = Rows()
    meta = {"model_name": "claude-x-1"}
    named = AIMessage(content="", tool_calls=[call("QuestionDraft", **Q)], response_metadata=meta)
    llm, _ = make_llm(rows, question=[named], check=[reply(call("CheckResult", **CHECK))])
    await ask(llm)
    await llm.check(uuid4(), 7, "data")
    question_row, check_row = rows.rows
    # `model` keeps the configured string.
    assert (question_row.model, question_row.provider_model) == ("fake:question", "claude-x-1")
    assert check_row.provider_model == ""
