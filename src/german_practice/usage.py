"""Usage recorder (design §3.4): token counts and tool calls of each model call, also when the call fails."""

from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult


class UsageRecorder(BaseCallbackHandler):
    # Run in the event loop, not a thread, so the counts are final when the call ends.
    run_inline = True

    def __init__(self, tool_names: set[str] | frozenset[str] = frozenset()):
        self.tool_names = tool_names  # real tools; the structured output tool call is not counted
        self.started = 0
        self.with_usage = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.tools: list[dict] = []  # {"name", "args"} of each tool call the model asked for (M2a §12)
        self.provider_model = ""  # the model ID of the last provider response (M2a §12)

    @property
    def complete(self) -> bool:
        """False when a model call started and returned no token counts."""
        return self.with_usage >= self.started

    @property
    def tool_calls(self) -> int:
        return len(self.tools)

    def on_chat_model_start(self, serialized: Any, messages: Any, **kwargs: Any) -> None:
        self.started += 1

    def on_llm_end(self, response: LLMResult, **kwargs: Any) -> None:
        for generations in response.generations:
            for gen in generations:
                self._add(getattr(gen, "message", None))

    def _add(self, message: Any) -> None:
        if message is None:
            return
        usage = getattr(message, "usage_metadata", None)
        if usage:
            self.with_usage += 1
            self.input_tokens += usage.get("input_tokens", 0)
            self.output_tokens += usage.get("output_tokens", 0)
        # Every call the model asked for, also one that the tool limit then blocks. No tool results:
        # a result contains learner answers.
        calls = getattr(message, "tool_calls", None) or []
        self.tools += [{"name": c["name"], "args": c["args"]} for c in calls if c["name"] in self.tool_names]
        metadata = getattr(message, "response_metadata", None) or {}
        self.provider_model = metadata.get("model_name") or self.provider_model
