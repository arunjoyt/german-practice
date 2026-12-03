# Prompts are in git only, with no prompt hub

The files in `prompts/` are the only source of the prompts. The app reads them from disk at start and never reads prompts from LangSmith. A prompt change and the code that it needs (schemas, tool names) are in the same commit and the same review. Each prompt file has a version line, and each trace and each `ai_calls` row records it.

## Considered options

`DESIGN-M1.md` §18.1 planned a copy of the prompts in the LangSmith prompt hub. M2a does not make it. The hub would be a second copy that can be different from git. To change a prompt in the Playground, open a trace of the call in the Playground. This does not need the hub.
