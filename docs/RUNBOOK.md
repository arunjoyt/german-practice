# Runbook

This runbook tells you how to set up, run, and test the German practice CLI.

## Prerequisites

- Python 3.12 or later
- [uv](https://docs.astral.sh/uv/)
- Docker with Docker Compose
- An API key for each model provider in use. The default provider is Anthropic.

## First setup

1. Copy the example environment file:

   ```sh
   cp .env.example .env
   ```

2. Open `.env` and set `ANTHROPIC_API_KEY`.
3. Start the database:

   ```sh
   docker compose up -d db
   ```

4. Install the dependencies with the Anthropic provider:

   ```sh
   uv sync --extra anthropic
   ```

The database listens on `127.0.0.1:5433`. On the first start, Docker also makes the test database `german_practice_test`.

The app makes its tables when it starts. You do not run a separate migration step.

## Run the CLI

The app does not read `.env` by itself. Give the file to `uv run`:

```sh
uv run --env-file .env german-practice
```

To skip the flag, add this line to your shell profile. Then run `uv run german-practice` from the project root.

```sh
export UV_ENV_FILE=.env
```

### Continue as a learner

On the first run, the app makes a new learner and prints its ID. To continue as that learner, give the ID:

```sh
uv run --env-file .env german-practice --learner <learner-id>
```

If no learner has this ID, the app makes a learner with this ID.

### Commands in a session

| Input | Action |
|---|---|
| Your answer | The tutor checks the answer. |
| `?` | You do not know the answer. The tutor shows it. |
| `why` | After the feedback, the tutor gives a longer reason. |
| `q` | Quit. The app prints the median time of each kind of AI call. |

After each AI call, the app prints a line in square brackets. This line shows the call kind, the time in ms, the outcome, the token counts, and the tool calls.

## Change the models

Each AI call has its own model setting in `.env`:

- `CHECK_MODEL` checks the answer.
- `QUESTION_MODEL` makes the next question.
- `WHY_MODEL` gives the longer reason.

Write each value as `provider:model`, for example `openai:gpt-5`. The default is `anthropic:claude-haiku-5-5`.

To use a different provider:

1. Install its extra, for example `uv sync --extra openai` or `uv sync --extra google`.
2. Set its key in `.env`: `OPENAI_API_KEY` or `GOOGLE_API_KEY`.
3. Set the model variables to the new provider.

The limits of each call, such as `max_tokens` and `timeout`, are in `config/models.toml`.

## Run the tests

1. Make sure that the database is running.
2. Run the tests:

   ```sh
   uv run --env-file .env pytest
   ```

The tests use `TEST_DATABASE_URL`. The smoke tests call the real API. Pytest skips them when `ANTHROPIC_API_KEY` is not set.

## Trace calls in LangSmith

1. Set `LANGSMITH_API_KEY` in `.env`.
2. Set `LANGSMITH_TRACING=true`.
3. If your account is in the EU region, set `LANGSMITH_ENDPOINT=https://eu.api.smith.langchain.com`.

The traces go to the project in `LANGSMITH_PROJECT`.

## Run the evals

The eval harness plays the scenarios of `evals/scenarios.yaml` and records an experiment in LangSmith (DESIGN-M2a §2). A `ci` run makes real AI calls. It costs about $0.15.

1. Make sure that the database is running.
2. Set `ANTHROPIC_API_KEY` and `LANGSMITH_API_KEY` in `.env`.
3. Install the dependencies with the `evals` group:

   ```sh
   uv sync --extra anthropic --group evals
   ```

4. Run the `ci` suite:

   ```sh
   uv run --env-file .env python -m evals run --suite ci
   ```

The run uses the database in `EVAL_DATABASE_URL`. The name of this database must end in `_eval`. Each scenario makes a new learner, so you do not reset the database.

Docker makes the `german_practice_eval` database only when it creates the `pgdata` volume. If the run stops with `database "german_practice_eval" does not exist`, your volume is older than the eval database. Make the database:

```sh
docker compose exec db createdb -U german german_practice_eval
```

The run writes its files to `evals/results/<run-id>/`: `report.md`, `run.json`, `turns.jsonl`, `ai_calls.jsonl`, and `scores.jsonl`. The command shows the path of the report and the link to the experiment. If a scenario fails, the command exits with code 1.

If LangSmith is not available, the run stops before it makes an AI call.

The report shows the code metrics, the counts, the cost, and the latency of the tutor calls (DESIGN-M2a §7). The cost comes from the prices in `config/prices.toml`. If a model has no price there, the report shows "no price". When the provider changes its prices, update the file and its date.

To make the report again after a change to the metrics or the prices, run the `report` command on the run folder. This command makes no AI call and does not use LangSmith:

```sh
uv run python -m evals report evals/results/<run-id>
```

## Troubleshooting

### The app stops with "Not set: ANTHROPIC_API_KEY"

The app did not get the key. Do one of these steps:

- Add `--env-file .env` to the command.
- Set `UV_ENV_FILE=.env` in your shell.
- Make sure that the key in `.env` has a value.

### The app cannot connect to the database

1. Check that the container runs: `docker compose ps`.
2. If the container does not run, start it: `docker compose up -d db`.
3. If you changed `DATABASE_URL`, make sure that it points to port `5433`.

### The tests cannot find `german_practice_test`

Docker makes the test database only when it makes a new data volume. If your volume is older, make the test database yourself:

```sh
docker compose exec db psql -U german -d german_practice -c "CREATE DATABASE german_practice_test;"
```

The eval harness uses a third database, `german_practice_eval` (DESIGN-M2a §12). Docker makes it on a new volume. If your volume is older, make it yourself:

```sh
docker compose exec db psql -U german -d german_practice -c "CREATE DATABASE german_practice_eval;"
```

### An AI call fails

The app prints the cause of each failed call in square brackets. When a call fails, the app shows a safe question or an unchecked answer, so the session continues.

- If the cause is a 401 error, check the API key.
- If the cause is a timeout, check your network. You can also increase `timeout` in `config/models.toml`.
- If the cause is a 400 error about `temperature`, remove `temperature` from `config/models.toml`. Claude Haiku 5.5 does not accept it.

## Stop and reset

To stop the database and keep the data:

```sh
docker compose down
```

To delete all data, including all learners and their history:

```sh
docker compose down -v
```

Do not run `down -v` if you want to keep the learner history.
