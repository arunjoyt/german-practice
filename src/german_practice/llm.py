"""Models, the two AI calls, and `ai_calls` records (design §3). Other modules get our own schemas back."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, cast
from uuid import UUID, uuid4

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from german_practice.checks import to_question
from german_practice.config import Settings
from german_practice.domain import AICallRecord
from german_practice.prompts import Prompt, Prompts
from german_practice.schemas import CheckResult, Question, QuestionDraft
from german_practice.usage import UsageRecorder

TIME_LIMITS = {"check": 6.0, "question": 10.0}
# json_schema for the question call: its model does not support a forced tool call (ADR 0016).
OUTPUT_METHODS = {"check": "function_calling", "question": "json_schema"}

log = logging.getLogger(__name__)

Recorder = Callable[[AICallRecord], Awaitable[None]]
Validator = Callable[[QuestionDraft], list[str]]


class AICallFailed(Exception):
    """The call gave no usable output. `outcome` is the ai_calls outcome."""

    def __init__(self, outcome: str, detail: str = "", raw: Any = None):
        super().__init__(f"{outcome}: {detail}")
        self.outcome = outcome
        self.detail = detail
        self.raw = raw  # the output that failed, for example a question that is not valid
        self.call_id: UUID | None = None  # set by _Call.run


@dataclass
class CallModel:
    model: BaseChatModel
    name: str  # the provider:model string, for ai_calls


@dataclass
class QuestionOutput:
    question: Question
    call_id: UUID


class LLM:
    def __init__(
        self,
        models: dict[str, CallModel],
        prompts: Prompts,
        record: Recorder,
        time_limits: dict[str, float] | None = None,
    ):
        self.models = models
        self.prompts = prompts
        self.record = record
        self.time_limits = TIME_LIMITS | (time_limits or {})

    @classmethod
    def from_settings(cls, settings: Settings, prompts: Prompts, record: Recorder) -> "LLM":
        calls = {"check": settings.check, "question": settings.question}
        models = {k: CallModel(init_chat_model(c.model, **c.params), c.model) for k, c in calls.items()}
        return cls(models, prompts, record)

    async def check(self, learner_id: UUID, turn_id: int, data: str) -> CheckResult:
        call = _Call(self, "check", learner_id, turn_id)
        return await call.run(self._structured(call, CheckResult, data))

    async def question(self, learner_id: UUID, data: str, validate: Validator) -> QuestionOutput:
        """Write one question, with no tools (SPEC §7.1). A question that fails `validate` raises invalid_question."""
        call = _Call(self, "question", learner_id, turn_id=None)

        async def run() -> Question:
            draft = await self._structured(call, QuestionDraft, data)
            if errors := validate(draft):
                raise AICallFailed("invalid_question", "; ".join(errors), raw=draft)
            return to_question(draft)

        return QuestionOutput(await call.run(run()), call.call_id)

    async def _structured(self, call: "_Call", schema: type[BaseModel], data: str) -> Any:
        runnable = self.models[call.kind].model.with_structured_output(
            schema, method=OUTPUT_METHODS[call.kind], include_raw=True
        )
        messages = [SystemMessage(self.prompts[call.kind].text), HumanMessage(data)]
        # include_raw=True: the output is a dict with raw, parsed, and parsing_error
        out = cast(dict[str, Any], await runnable.ainvoke(messages, config=call.config()))
        if out["parsing_error"] is not None or out["parsed"] is None:
            raise AICallFailed("error", f"output does not match schema: {out['parsing_error']}", out["raw"])
        return out["parsed"]


class _Call:
    """One AI call: time limit, trace metadata, usage recorder, and its ai_calls row."""

    def __init__(self, llm: LLM, kind: str, learner_id: UUID, turn_id: int | None):
        self.llm = llm
        self.kind = kind
        self.learner_id = learner_id
        self.turn_id = turn_id
        self.call_id = uuid4()
        self.prompt: Prompt = llm.prompts[kind]
        self.usage = UsageRecorder()

    def config(self) -> RunnableConfig:
        return {
            "run_name": self.kind,  # the trace name in LangSmith, in place of LangGraph or RunnableSequence
            "callbacks": [self.usage],
            "metadata": {
                "thread_id": str(self.learner_id),  # in metadata, not configurable: no checkpointer
                "call_id": str(self.call_id),
                "kind": self.kind,
                "turn_id": self.turn_id,
                "prompt_version": self.prompt.version,
            },
        }

    async def run(self, work: Awaitable):
        start = time.monotonic()
        outcome = None
        try:
            result = await asyncio.wait_for(work, timeout=self.llm.time_limits[self.kind])
            outcome = "ok"
            return result
        except Exception as e:  # time limit, provider errors, schema errors, a question that is not valid
            failure = _as_failure(e)
            failure.call_id = self.call_id
            outcome = failure.outcome
            # The learner sees only "Try again" or an unchecked answer, so this log is the only place the cause shows.
            log.warning("%s call %s: %r", self.kind, outcome, e)
            if failure is e:
                raise
            raise failure from e
        finally:
            await self.llm.record(self._row(outcome or "error", start))

    def _row(self, outcome: str, start: float) -> AICallRecord:
        return AICallRecord(
            call_id=self.call_id,
            learner_id=self.learner_id,
            turn_id=self.turn_id,
            kind=self.kind,
            model=self.llm.models[self.kind].name,
            prompt_version=self.prompt.version,
            input_tokens=self.usage.input_tokens,
            output_tokens=self.usage.output_tokens,
            provider_model=self.usage.provider_model,
            latency_ms=int((time.monotonic() - start) * 1000),
            usage_complete=self.usage.complete,
            outcome=outcome,
        )


def _as_failure(e: Exception) -> AICallFailed:
    if isinstance(e, AICallFailed):
        return e
    if isinstance(e, TimeoutError):
        return AICallFailed("timeout")
    return AICallFailed("error", repr(e))
