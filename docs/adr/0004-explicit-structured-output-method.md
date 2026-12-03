---
status: accepted, review after the first M2a provider comparison
---

# Set the structured output method on each call

If a call gives only the schema type, LangChain selects the method itself, and the default is different for each provider. Thus each call sets the method explicitly. The check and why calls use `method="function_calling"`, and the question agent uses `ToolStrategy`. This works the same way on all providers. `ProviderStrategy` can be more reliable, but not all providers support it. See `DESIGN-M1.md` §3.1 rule 4 and §3.2 rule 6.

M2a compares `ToolStrategy` and `ProviderStrategy` with two providers (`DESIGN-M2a.md` §16, item 1). Update this ADR with the result.
