"""A fake chat model that supports bind_tools. The fakes in langchain_core do not (design §15, item 4)."""

import asyncio
from itertools import count
from types import SimpleNamespace
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

from german_practice.domain import AICallRecord
from german_practice.limits import Limits, NoLimits
from german_practice.llm import LLM, CallModel, QuestionOutput
from german_practice.practice import Practice
from german_practice.prompts import Prompt
from german_practice.safe import SafePicker
from german_practice.schemas import CheckResult, WhyResult
from german_practice.tutor import Tutor

_ids = count(1)
USAGE = {"input_tokens": 100, "output_tokens": 20, "total_tokens": 120}


def call(name: str, **args) -> dict:
    return {"name": name, "args": args, "id": f"call_{next(_ids)}", "type": "tool_call"}


def reply(*calls: dict, usage: dict | None = USAGE) -> AIMessage:
    return AIMessage(content="", tool_calls=list(calls), usage_metadata=usage)


class Slow:
    """A reply that comes after a delay."""

    def __init__(self, seconds: float, message: AIMessage):
        self.seconds = seconds
        self.message = message


class FakeModel(BaseChatModel):
    replies: list[Any]
    _next: int = PrivateAttr(default=0)
    seen: list[list] = []  # the messages of each model call
    run_metadata: list[dict] = []  # the run metadata of each model call

    @property
    def _llm_type(self) -> str:
        return "fake-tools"

    @property
    def calls(self) -> int:
        return self._next

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        raise NotImplementedError("use the async API")

    async def _agenerate(self, messages, stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.seen.append(list(messages))
        self.run_metadata.append(dict(run_manager.metadata) if run_manager else {})
        if self._next >= len(self.replies):
            raise RuntimeError("fake model has no more replies")
        item = self.replies[self._next]
        self._next += 1
        if isinstance(item, Slow):
            await asyncio.sleep(item.seconds)
            item = item.message
        if isinstance(item, Exception):
            raise item
        return ChatResult(generations=[ChatGeneration(message=item)])


PROMPTS = {k: Prompt(version=f"{k}-test", text=f"{k} system prompt") for k in ("check", "question", "why")}


class Rows:
    """Collects ai_calls rows, in place of the database."""

    def __init__(self):
        self.rows: list[AICallRecord] = []

    async def __call__(self, row: AICallRecord) -> None:
        self.rows.append(row)


def make_llm(record=None, time_limits=None, **replies: list) -> tuple[LLM, dict[str, FakeModel]]:
    fakes = {k: FakeModel(replies=replies.get(k, []), seen=[], run_metadata=[]) for k in ("check", "question", "why")}
    models = {k: CallModel(m, f"fake:{k}") for k, m in fakes.items()}
    return LLM(models, PROMPTS, record or Rows(), time_limits), fakes


def fake_db(**methods):
    """A stand-in for Database in the tools: only the named async methods."""

    def wrap(value):
        async def method(*args, **kwargs):
            return value

        return method

    return SimpleNamespace(**{name: wrap(value) for name, value in methods.items()})


def make_practice(db, starters, llm: LLM) -> Practice:
    """The real Practice and Tutor around the given LLM, built like open_practice builds them."""
    return Practice(db, starters, Tutor(db, llm), SafePicker(db, starters))


def stub_practice(db, starters, tutor, limits: Limits | None = None) -> Practice:
    """The real Practice around a stub tutor."""
    return Practice(db, starters, tutor, SafePicker(db, starters), limits or NoLimits())


def check(correct: bool, correct_answer: str, reason: str = "") -> CheckResult:
    return CheckResult(correct=correct, correct_answer=correct_answer, reason=reason)


class StubTutor:
    """A plain stand-in for the tutor in the Practice tests: no LLM, no database.

    Each method gives the next queued result. A queued exception is raised. A call with an empty queue fails the test.
    """

    def __init__(self, check: list | None = None, why: list | None = None, question: list | None = None):
        self.queued = {"check": check or [], "why": why or [], "question": question or []}
        self.calls = {"check": 0, "why": 0, "question": 0}

    @property
    def total_calls(self) -> int:
        return sum(self.calls.values())

    async def check(self, turn, answer: str) -> CheckResult:
        return self._next("check")

    async def why(self, turn) -> WhyResult:
        return self._next("why")

    async def question(self, learner_id) -> QuestionOutput:
        return self._next("question")

    def _next(self, kind: str) -> Any:
        self.calls[kind] += 1
        if not self.queued[kind]:
            raise AssertionError(f"unexpected {kind} call")
        item = self.queued[kind].pop(0)
        if isinstance(item, BaseException):
            raise item
        return item
