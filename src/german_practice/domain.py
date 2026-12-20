"""Plain data types that storage and the LLM layer share.

This module imports nothing from the project, so any module can import it.
"""

from dataclasses import dataclass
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
    latency_ms: int
    usage_complete: bool
    outcome: str
    turn_id: int | None = None
    provider_model: str = ""  # the model ID from the provider response; `model` is the configured string
