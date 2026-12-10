"""Models, the question agent, and `ai_calls` records (design §3). Other modules get our own schemas back."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, cast
from uuid import UUID, uuid4

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, ModelCallLimitMiddleware, ToolCallLimitMiddleware
from langchain.agents.structured_output import ToolStrategy
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from german_practice.config import Settings
from german_practice.domain import AICallRecord
from german_practice.prompts import Prompt, Prompts
from german_practice.schemas import CheckResult, Question, WhyResult
from german_practice.tools import TOOLS, TutorContext
from german_practice.usage import UsageRecorder

TIME_LIMITS = {"check": 6.0, "question": 10.0, "why": 10.0}
TOOL_LIMIT = 1
MODEL_CALL_LIMIT = 3

log = logging.getLogger(__name__)

Recorder = Callable[[AICallRecord], Awaitable[None]]
Validator = Callable[[Question], list[str]]
StyleCheck = Callable[[Question], str | None]  # the ok outcome for a valid question with a style problem


def _no_style(question: Question) -> str | None:
    return None


class AICallFailed(Exception):
    """The call gave no usable output. `outcome` is the ai_calls outcome."""

    def __init__(self, outcome: str, detail: str = "", raw: Any = None):
        super().__init__(f"{outcome}: {detail}")
        self.outcome = outcome
        self.detail = detail
        self.raw = raw  # the output that failed: the rejected question for the retry (§8.2)
        self.call_id: UUID | None = None  # set by _Call.run
        self.earlier_call_ids: list[UUID] = []  # rejected question calls before this one (§8.2)

    @property
    def call_ids(self) -> list[UUID]:
        return [*self.earlier_call_ids, *([self.call_id] if self.call_id else [])]


@dataclass
class CallModel:
    model: BaseChatModel
    name: str  # the provider:model string, for ai_calls


@dataclass
class QuestionOutput:
    question: Question
    call_id: UUID
    earlier_call_ids: list[UUID] = field(default_factory=list)  # rejected question calls (§8.2)

    @property
    def call_ids(self) -> list[UUID]:
        return [*self.earlier_call_ids, self.call_id]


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
        self.question_agent = self._make_question_agent()

    @classmethod
    def from_settings(cls, settings: Settings, prompts: Prompts, record: Recorder) -> "LLM":
        calls = {"check": settings.check, "question": settings.question, "why": settings.why}
        models = {k: CallModel(init_chat_model(c.model, **c.params), c.model) for k, c in calls.items()}
        return cls(models, prompts, record)

    async def check(self, learner_id: UUID, turn_id: int, data: str) -> CheckResult:
        return await self._structured("check", CheckResult, learner_id, turn_id, data)

    async def why(self, learner_id: UUID, turn_id: int, data: str) -> WhyResult:
        return await self._structured("why", WhyResult, learner_id, turn_id, data)

    async def question(
        self, learner_id: UUID, context: TutorContext, data: str, validate: Validator, style: StyleCheck = _no_style
    ) -> QuestionOutput:
        """Run the question agent. A question that fails `validate` raises invalid_question.

        A question that fails `style` is still used, with the outcome that `style` returns (M2a §11).
        """
        call = _Call(self, "question", learner_id, turn_id=None, tool_names=frozenset(t.name for t in TOOLS))

        async def run() -> Question:
            result = await self.question_agent.ainvoke(
                {"messages": [HumanMessage(data)]}, context=context, config=call.config()
            )
            question = result.get("structured_response")
            if not isinstance(question, Question):
                raise AICallFailed("error", "no structured response")
            if errors := validate(question):
                raise AICallFailed("invalid_question", "; ".join(errors), raw=question)
            call.ok_outcome = style(question) or "ok"
            return question

        return QuestionOutput(await call.run(run()), call.call_id)

    async def _structured(self, kind: str, schema: type[BaseModel], learner_id: UUID, turn_id: int, data: str):
        call = _Call(self, kind, learner_id, turn_id)
        runnable = self.models[kind].model.with_structured_output(schema, method="function_calling", include_raw=True)
        messages = [SystemMessage(self.prompts[kind].text), HumanMessage(data)]

        async def run():
            # include_raw=True: the output is a dict with raw, parsed, and parsing_error
            out = cast(dict[str, Any], await runnable.ainvoke(messages, config=call.config()))
            if out["parsing_error"] is not None or out["parsed"] is None:
                raise AICallFailed("error", f"output does not match schema: {out['parsing_error']}", out["raw"])
            return out["parsed"]

        return await call.run(run())

    def _make_question_agent(self):
        middleware: list[AgentMiddleware[Any, Any]] = [
            ToolCallLimitMiddleware(run_limit=TOOL_LIMIT),
            ModelCallLimitMiddleware(run_limit=MODEL_CALL_LIMIT, exit_behavior="error"),
        ]
        return create_agent(
            model=self.models["question"].model,
            tools=TOOLS,
            system_prompt=self.prompts["question"].text,
            context_schema=TutorContext,
            response_format=ToolStrategy(Question, handle_errors=False),
            middleware=middleware,
        )


class _Call:
    """One AI call: time limit, trace metadata, usage recorder, and its ai_calls row."""

    def __init__(
        self, llm: LLM, kind: str, learner_id: UUID, turn_id: int | None, tool_names: frozenset[str] = frozenset()
    ):
        self.llm = llm
        self.kind = kind
        self.learner_id = learner_id
        self.turn_id = turn_id
        self.call_id = uuid4()
        self.prompt: Prompt = llm.prompts[kind]
        self.usage = UsageRecorder(tool_names)
        self.ok_outcome = "ok"  # the outcome when the work succeeds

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
            outcome = self.ok_outcome
            return result
        except Exception as e:  # time limit, provider errors, model call limit, schema errors
            failure = _as_failure(e)
            failure.call_id = self.call_id
            outcome = failure.outcome
            # The caller falls back to a safe question, so this log is the only place the cause shows.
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
            tool_calls=self.usage.tool_calls,
            tools=self.usage.tools,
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
