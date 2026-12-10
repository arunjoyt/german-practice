"""Plain data types that storage, the LLM layer, and the tools share.

This module imports nothing from the project, so any module can import it.
"""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID


@dataclass
class AICallRecord:
    call_id: UUID
    learner_id: UUID
    kind: str
    model: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    tool_calls: int
    latency_ms: int
    usage_complete: bool
    outcome: str
    turn_id: int | None = None
    tools: list[dict] = field(default_factory=list)  # {"name", "args"} per tool call, no results
    provider_model: str = ""  # the model ID from the provider response; `model` is the configured string


@dataclass
class TopicStat:
    topic: str
    wrong: int
    answers: int
    last_result: str | None
    last_practiced: datetime | None
