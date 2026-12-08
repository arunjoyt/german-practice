"""AI learners (DESIGN-M2a §3.2): a model that plays a persona and answers question cards.

An AI learner sees only the question card. Its calls write no `ai_calls` rows; the runner keeps
their tokens on the turn rows, and the report shows their cost on a separate line.
"""

import json
import os
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, Field

from evals import EVALS_DIR
from evals.learners import Action, AiPersona
from german_practice.prompts import Prompt, read_prompt
from german_practice.schemas import QuestionCard

LEARNER_FILE = EVALS_DIR / "learner.toml"
LEARNER_PROMPT = EVALS_DIR / "prompts" / "learner.md"


class LearnerAnswer(BaseModel):
    answer: str | None = Field(description="The learner's answer. Null to tap \"I don't know\".")


class LearnerFailed(Exception):
    pass


@dataclass(frozen=True)
class LearnerConfig:
    """The learner model and its provider settings."""

    model: str
    params: dict[str, Any]

    @classmethod
    def load(cls, path: Path = LEARNER_FILE) -> "LearnerConfig":
        """LEARNER_MODEL overrides the model in learner.toml."""
        data = tomllib.loads(path.read_text())
        return cls(os.environ.get("LEARNER_MODEL") or data["model"], data.get("params", {}))


class AiLearner:
    def __init__(self, persona: AiPersona, prompt: Prompt, model_name: str, model: BaseChatModel):
        self.persona = persona
        self.prompt = prompt
        self.model_name = model_name
        # json_schema, not function_calling: the learner model can think, and thinking does not allow a forced tool.
        self.runnable = model.with_structured_output(LearnerAnswer, method="json_schema", include_raw=True)

    async def act(self, card: QuestionCard) -> tuple[Action, dict]:
        """The action and the call record: model, tokens, and latency."""
        config: RunnableConfig = {"run_name": "ai_learner", "metadata": {"prompt_version": self.prompt.version}}
        start = time.monotonic()
        out = cast(dict[str, Any], await self.runnable.ainvoke(self._messages(card), config=config))
        if out["parsing_error"] is not None or out["parsed"] is None:
            raise LearnerFailed(f"output does not match schema: {out['parsing_error']}")
        answer = (out["parsed"].answer or "").strip() or None
        return Action(answer=answer, persona_rule=None), self._record(out["raw"], start)

    def _messages(self, card: QuestionCard) -> list:
        """The fixed prompt first, then the persona and the card, for caching (§5)."""
        item = {
            "persona": {"level": self.persona.level, "behavior": self.persona.behavior},
            "card": card.model_dump(include={"type", "difficulty", "prompt", "meaning_en"}),
        }
        return [SystemMessage(self.prompt.text), HumanMessage(json.dumps(item, ensure_ascii=False))]

    def _record(self, raw: AIMessage, start: float) -> dict:
        usage = raw.usage_metadata or {}
        return {
            "model": self.model_name,
            "provider_model": raw.response_metadata.get("model_name", ""),
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "latency_ms": int((time.monotonic() - start) * 1000),
        }


class LearnerFactory:
    """Makes an AI learner for a persona. The model is made once and shared."""

    def __init__(self, config: LearnerConfig, model: BaseChatModel | None = None, prompt: Prompt | None = None):
        self.config = config
        self.model = model or init_chat_model(config.model, **config.params)
        self.prompt = prompt or read_prompt(LEARNER_PROMPT)

    def learner(self, persona: AiPersona) -> AiLearner:
        return AiLearner(persona, self.prompt, self.config.model, self.model)
