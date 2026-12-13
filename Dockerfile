# The container image of the chat page (DESIGN-M4b §2.1, ADR 0014).
# All settings come from environment variables. See docs/RUNBOOK.md, "Deploy".
#
# Build:  docker build -t german-practice .
# PROVIDERS names the extras of the model providers in use, for example "anthropic openai".

FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.11 /uv /bin/uv

ARG PROVIDERS="anthropic"
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_DEV=1 \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /app

# The dependencies first, so that a code change does not install them again. The cache mount keeps the
# downloads between builds.
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-install-project $(printf -- '--extra %s ' $PROVIDERS)

# Then the project. --inexact keeps the extras of the step above.
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --inexact

# The app reads its prompts, starter questions, model settings, prices, and migrations from /app. They come
# after the install, so that a change to them does not install the project again.
COPY config ./config
COPY data ./data
COPY migrations ./migrations
COPY prompts ./prompts

RUN useradd --system --no-create-home app
USER app

EXPOSE 8000
# A 503 from /health, or no answer in --timeout, makes the check fail.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"]
CMD ["/app/.venv/bin/german-practice-web", "--host", "0.0.0.0", "--port", "8000"]
