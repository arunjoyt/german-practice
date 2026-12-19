"""The judge runner (DESIGN-M2a §5): AI calls that score text that the tutor wrote.

Each judge has a prompt in evals/prompts/, an input item, and an output schema. A labeled item
has the same fields as the input item (§5.1). DESIGN-M4c §2.7 keeps the runner for the judges of M2b.
"""

import hashlib
import json
import os
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import yaml
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel

from evals import EVALS_DIR
from german_practice.prompts import Prompt, read_prompt

JUDGE_FILE = EVALS_DIR / "judge.toml"
PROMPTS_DIR = EVALS_DIR / "prompts"
LABELS_DIR = EVALS_DIR / "labels"


@dataclass(frozen=True)
class JudgeSpec:
    """A judge: its input item, its output schema, and the verdict fields that a label gives (§5.1)."""

    name: str
    item: type[BaseModel]
    verdict: type[BaseModel]
    label_fields: tuple[str, ...]


# The judges, by name. M4c removed the lesson, tool call, and duplicate topics judges (DESIGN-M4c §2.7).
# M2b adds the four question judges of SPEC §10, evaluation 2.
SPECS: dict[str, JudgeSpec] = {}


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


@dataclass(frozen=True)
class JudgeConfig:
    """The judge model and its provider settings, the same for all judges."""

    model: str
    params: dict[str, Any]

    @classmethod
    def load(cls, path: Path = JUDGE_FILE) -> "JudgeConfig":
        """JUDGE_MODEL overrides the model in judge.toml."""
        data = tomllib.loads(path.read_text())
        return cls(os.environ.get("JUDGE_MODEL") or data["model"], data.get("params", {}))


class Judge:
    def __init__(self, spec: JudgeSpec, prompt: Prompt, config: JudgeConfig, model: BaseChatModel):
        self.spec = spec
        self.prompt = prompt
        self.config = config
        # json_schema, not function_calling: the judge model thinks, and thinking does not allow a forced tool.
        self.runnable = model.with_structured_output(spec.verdict, method="json_schema", include_raw=True)

    @property
    def name(self) -> str:
        return self.spec.name

    def key(self, labels_dir: Path = LABELS_DIR) -> str:
        return judge_key(self.config, self.prompt, labels_dir / f"{self.name}.yaml")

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
        return _result(out["parsed"], out["raw"], self.config.model, start)


def load_judges(path: Path = JUDGE_FILE) -> dict[str, Judge]:
    """All judges, with one model."""
    config = JudgeConfig.load(path)
    if not SPECS:
        return {}
    model = init_chat_model(config.model, **config.params)
    return {name: Judge(spec, read_prompt(PROMPTS_DIR / f"{name}.md"), config, model) for name, spec in SPECS.items()}


def judge_key(config: JudgeConfig, prompt: Prompt, labels_path: Path) -> str:
    """A hash of the model, the settings, the prompt, and the labels (§5). A test result counts for a run
    only with the same key (§5.1). The labels are parsed first, so a change in comments or layout keeps the key.
    A judge with no labels file yet has the labels None."""
    labels = yaml.safe_load(labels_path.read_text()) if labels_path.exists() else None
    parts = {
        "model": config.model,
        "params": config.params,
        "prompt": {"version": prompt.version, "text": prompt.text},
        "labels": labels,
    }
    text = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode()).hexdigest()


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
