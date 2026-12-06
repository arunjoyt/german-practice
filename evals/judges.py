"""The judges (DESIGN-M2a §5): AI calls that score text that the tutor wrote.

Each judge has a prompt in evals/prompts/, an input item, and an output schema. A labeled item
has the same fields as the input item (§5.1).
"""

import os
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from evals import EVALS_DIR
from german_practice.prompts import Prompt, read_prompt
from german_practice.schemas import Level, QuestionType

JUDGE_FILE = EVALS_DIR / "judge.toml"
PROMPTS_DIR = EVALS_DIR / "prompts"


class LessonItem(BaseModel):
    """One question text or one feedback text."""

    text_kind: Literal["question", "feedback"]
    text: str
    type: QuestionType
    difficulty: Level
    question: str | None = Field(default=None, description="Feedback only: the question text.")
    learner_answer: str | None = Field(default=None, description="Feedback only. Empty: the learner gave up.")


class LessonVerdict(BaseModel):
    lesson: bool
    reason: str = Field(description="One or two sentences.")


class ToolCallItem(BaseModel):
    question_input: str = Field(description="The input of the question call, from _question_input in tutor.py.")
    tool: str
    args: dict[str, Any]
    next_question: dict[str, Any] = Field(description="The question that followed the tool call.")


class ToolCallVerdict(BaseModel):
    correct_tool: bool
    terms_fit: bool
    reason: str = Field(description="One or two sentences.")


class TopicList(BaseModel):
    """All topic labels of one learner."""

    labels: list[str]


class DuplicateGroups(BaseModel):
    groups: list[list[str]] = Field(
        description="Each group has two or more labels from the input that mean the same thing. "
        "A label is in one group at most. Copy each label exactly."
    )


@dataclass(frozen=True)
class JudgeSpec:
    name: str
    item: type[BaseModel]
    verdict: type[BaseModel]


SPECS = {
    s.name: s
    for s in (
        JudgeSpec("lesson", LessonItem, LessonVerdict),
        JudgeSpec("tool_call", ToolCallItem, ToolCallVerdict),
        JudgeSpec("duplicate_topics", TopicList, DuplicateGroups),
    )
}


@dataclass
class JudgeResult:
    verdict: Any  # the verdict schema of the judge
    model: str  # the provider:model string, as in ai_calls.model
    provider_model: str
    input_tokens: int
    output_tokens: int  # includes the thinking tokens
    thinking_tokens: int | None  # None when the provider does not report them
    latency_ms: int


class JudgeFailed(Exception):
    pass


class Judge:
    def __init__(self, spec: JudgeSpec, prompt: Prompt, model: BaseChatModel, model_name: str):
        self.spec = spec
        self.prompt = prompt
        self.model_name = model_name
        # json_schema, not function_calling: the judge model thinks, and thinking does not allow a forced tool.
        self.runnable = model.with_structured_output(spec.verdict, method="json_schema", include_raw=True)

    @property
    def name(self) -> str:
        return self.spec.name

    async def score(self, item: BaseModel) -> JudgeResult:
        if not isinstance(item, self.spec.item):
            raise TypeError(f"{self.name} judge needs a {self.spec.item.__name__}, not {type(item).__name__}")
        # The fixed prompt first and the item after it, for caching (§5).
        messages = [SystemMessage(self.prompt.text), HumanMessage(item.model_dump_json(exclude_none=True))]
        config: RunnableConfig = {"run_name": f"judge_{self.name}", "metadata": {"prompt_version": self.prompt.version}}
        start = time.monotonic()
        out = cast(dict[str, Any], await self.runnable.ainvoke(messages, config=config))
        if out["parsing_error"] is not None or out["parsed"] is None:
            raise JudgeFailed(f"{self.name}: output does not match schema: {out['parsing_error']}")
        return _result(out["parsed"], out["raw"], self.model_name, start)


def load_judges(path: Path = JUDGE_FILE) -> dict[str, Judge]:
    """All judges, with one model. JUDGE_MODEL overrides the model in judge.toml."""
    config = tomllib.loads(path.read_text())
    model_name: str = os.environ.get("JUDGE_MODEL") or config["model"]
    model = init_chat_model(model_name, **config.get("params", {}))
    return {
        name: Judge(spec, read_prompt(PROMPTS_DIR / f"{name}.md"), model, model_name) for name, spec in SPECS.items()
    }


def _result(verdict: BaseModel, raw: AIMessage, model_name: str, start: float) -> JudgeResult:
    usage = raw.usage_metadata or {}
    details = usage.get("output_token_details") or {}
    return JudgeResult(
        verdict=verdict,
        model=model_name,
        provider_model=raw.response_metadata.get("model_name", ""),
        input_tokens=usage.get("input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        thinking_tokens=details.get("reasoning"),
        latency_ms=int((time.monotonic() - start) * 1000),
    )
