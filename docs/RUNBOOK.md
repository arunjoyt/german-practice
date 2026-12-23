# Runbook

This runbook tells you how to set up, run, test, and deploy the German practice app.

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
| `q` | Quit. The app prints the median time of each kind of AI call. |

After each AI call, the app prints a line in square brackets. This line shows the call kind, the time in ms, the outcome, and the token counts. If the tutor gives no question, the app asks you to press Enter to try again.

## Set up Google sign-in

The chat page needs a Google OAuth client and a cookie key. Do these steps one time.

1. In the Google Cloud console, open "APIs & Services", then "Credentials".
2. If the console asks for it, set up the OAuth consent screen. Use the "External" user type and the "Testing" status. Add your Google account as a test user.
3. Create an "OAuth client ID" of the type "Web application".
4. Add this URI to "Authorized redirect URIs":

   ```text
   http://127.0.0.1:8000/signin/google/callback
   ```

   The URI must match exactly. Use `127.0.0.1`, not `localhost`. If you use a different port, add the URI with that port too.
5. Put the client ID and the client secret in `.env`, in `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
6. Make a cookie key and put it in `SESSION_KEY` in `.env`:

   ```sh
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

The app asks Google only for the account ID (scope `openid`). It does not get the name or the email address.

If you change `SESSION_KEY`, all browsers must sign in again.

## Run the chat page

1. Start the server:

   ```sh
   uv run --env-file .env german-practice-web
   ```

2. Open `http://127.0.0.1:8000` in a browser.

The server listens on `127.0.0.1` only. To use a different port, add `--port <port>`. The container uses `--host 0.0.0.0` (see "Deploy").

The server stops if a value of "Set up Google sign-in" is not set. It also stops if `DAILY_QUESTION_LIMIT`, `DAILY_COST_LIMIT_USD`, or `TRACE_RETENTION_DAYS` is not set in `.env` (see "Deploy", "Settings"). On your computer, choose limit values that do not stop your own practice. The CLI does not use these settings.

A browser with no sign-in sees the Sign in page. The first sign-in with a Google account makes a learner, and a later sign-in opens the same learner. "Log out" on the chat page makes the browser a visitor again. The sign-in stays for 30 days after the last visit.

## Check the chat page with no AI calls

The stub server shows the chat page with a stub tutor. The stub tutor makes no AI calls. It repeats 3 questions, and it marks each answer wrong if the answer is not an exact match.

1. Make sure that the database is running.
2. Start the stub server:

   ```sh
   uv run python -m tests.stub_server
   ```

3. Open `http://127.0.0.1:8001` in a browser.

To use a different port, add `--port <port>`.

To see "Try again", add `--fail-every <n>`: each n-th question call fails, for example `--fail-every 3`.

To check the daily limits, add `--question-limit <number>`, for example `--question-limit 3`. The daily cost limit is then $1, or the value of `--cost-limit <US dollars>`. The stub tutor makes no AI call records, so its cost is 0.

The stub server needs no Google client. "Continue with Google" signs in at once, with no call to Google.

The stub server uses the test database (`TEST_DATABASE_URL`). After each start, the first sign-in makes a new learner. Do not run pytest while the stub server runs: pytest deletes all the data in the test database.

## Change the models

Each AI call has its own model setting in `.env`:

- `CHECK_MODEL` checks the answer.
- `QUESTION_MODEL` makes the next question.

Write each value as `provider:model`, for example `openai:gpt-5`. The default is `anthropic:claude-haiku-5-5` for `CHECK_MODEL` and `anthropic:claude-sonnet-5-5` for `QUESTION_MODEL`. The model of the question call must support `json_schema` output (ADR 0016).

To use a different provider:

1. Install its extra, for example `uv sync --extra openai` or `uv sync --extra google`.
2. Set its key in `.env`: `OPENAI_API_KEY` or `GOOGLE_API_KEY`.
3. Set the model variables to the new provider.

The limits of each call, such as `max_tokens` and `timeout`, are in `config/models.toml`.

## Run the tests

1. Make sure that the database is running.
2. One time only, install the browser for the browser tests of the chat page:

   ```sh
   uv run playwright install chromium-headless-shell
   ```

3. One time only, install the Git hook that runs ruff on the staged files before each commit:

   ```sh
   uv run pre-commit install
   ```

4. Run the tests:

   ```sh
   uv run --env-file .env pytest
   ```

   To see the lines that no test runs, add `--cov`. The report does not make a test fail.

The tests use `TEST_DATABASE_URL`. The smoke tests call the real API. Pytest skips them when `ANTHROPIC_API_KEY` is not set.

The container tests build the image and run it, so they take some minutes. Pytest runs them only when `CONTAINER_TESTS=1` is set and Docker runs. CI does not run them. Run them before a change to the `Dockerfile`, to `deploy/`, or to the start of the web server:

```sh
CONTAINER_TESTS=1 uv run pytest tests/test_container.py
```

## Trace calls in LangSmith

1. Set `LANGSMITH_API_KEY` in `.env`.
2. Set `LANGSMITH_TRACING=true`.
3. If your account is in the EU region, set `LANGSMITH_ENDPOINT=https://eu.api.smith.langchain.com`.

The traces go to the project in `LANGSMITH_PROJECT`.

## Run the evals

The eval harness asks the tutor for questions and records an experiment in LangSmith (DESIGN-M2b §2.1). An eval run makes real AI calls. With Claude Sonnet 5.5, a question costs about $0.0034.

1. Set `ANTHROPIC_API_KEY` and `LANGSMITH_API_KEY` in `.env`.
2. Install the dependencies with the `evals` group:

   ```sh
   uv sync --extra anthropic --group evals
   ```

3. Start a run:

   ```sh
   uv run --env-file .env python -m evals run
   ```

The run has 1 learner with 10 questions. To change the size, add `--learners <n>` or `--questions <n>`, from 1 to 99. `--questions` is the number for each learner.

The run uses no database. A learner is only a list of sentences: each question call gets the learner's earlier sentences, as in the app.

During the run, the command writes one line after each row: the rows done, the seconds since the start, and the AI cost so far. A row with no valid question also writes a line with its outcome.

The run writes its files to `evals/results/<run-id>/`: `report.md`, `run.json`, `rows.jsonl`, and the labeling sheet `labels.csv`. The command shows the paths of the report and the sheet, and the link to the experiment. If a row fails, the command exits with code 1.

### Label the questions

The sheet has one row for each question that passed the question check of the app (DESIGN-M2b §2.2). The answer is in square brackets in the sentence.

1. Send `labels.csv` to the teacher. It opens in a spreadsheet program. The columns are separated by semicolons.
2. The teacher writes `pass` or `fail` in these columns, and can write a comment:

   | Column | `pass` means |
   |---|---|
   | `correct_german` | The full sentence is correct German. |
   | `a1` | The sentence and its answer are at A1 level. |
   | `meaning_matches` | The English sentence has the same meaning as the German sentence. |

   An empty label is not scored. Do not change the `row` column. The comments go on the public `eval-results` branch and in the report, so do not write names in them.

3. Save the sheet as CSV with the same name in the run folder. A CSV file with commas or tabs is also correct.
4. Make the report again:

   ```sh
   uv run python -m evals report evals/results/<run-id>
   ```

If a label or a row is wrong, the command shows the row and stops.

### The report

If LangSmith is not available, the run stops before it makes an AI call. If `CHECK_MODEL` or `QUESTION_MODEL` has no provider, or a provider that the app does not know, the run stops before it makes an AI call.

The report shows the three question metrics of SPEC §11 and each question with a fail. Before the teacher labels the run, it shows "Not labeled". It also shows the questions that pass and fail the question check, the late and failed calls, and the cost of the tutor calls. With 10 questions, one fail changes a metric by 10 points, so read each fail. The cost is information, not a metric. It comes from the prices in `config/prices.toml`. If a model has no price there, the report shows "no price". When the provider changes its prices, update the file and its date.

To make the report again after a change to the metrics or the prices, run the `report` command on the run folder. This command makes no AI call and does not use LangSmith:

```sh
uv run python -m evals report evals/results/<run-id>
```

## Check the judges

Each judge has a labeled set in `evals/labels/<judge>.yaml`, with a `dev` split and a `test` split (DESIGN-M2a §5.1). M4c removed the `lesson`, `tool_call`, and `duplicate_topics` judges (DESIGN-M4c §2.7). Now there are no judges, and `judge-check` makes no AI call. M2b adds the question judges.

1. Add items to a labeled set by hand.
2. Fill in each `label` field. The top of each file has the rules. Do not change `split`.
3. Compare the judges with the labels of the `dev` split:

   ```sh
   uv run --env-file .env python -m evals judge-check
   ```

   To check one judge, give its name. The command makes one AI call for each labeled item. Items with a `null` label are not used, so a set with no labels makes no AI call.

4. Change a judge prompt only with the `dev` split. When the prompt is finished, measure it on the `test` split:

   ```sh
   uv run --env-file .env python -m evals judge-check --split test
   ```

`judge-check` copies each labeled set to the LangSmith dataset `german-practice-judge-<judge>`, and records an experiment for each judge. It shows the agreement, its 95% interval, and each item where the judge and the label do not agree. On the `test` split, it also shows the state of the judge: `tested`, `tested, small set`, or `not tested`.

The report shows each failed judge call with the disagreements. A failed call counts as a disagreement. A `test` check with a failed call has the state `not tested`. Run the check again. It writes `report.md` and `items.jsonl` to `evals/results/judge-<time>-<judge>-<split>/`.

The judge model is the `model` in `evals/judge.toml`. `JUDGE_MODEL` overrides it. Write it as `provider:model`, with the provider `anthropic`, `openai`, or `google_genai`. Before it reads the labels, the command stops if the model has no provider, if the provider is not one of these, or if the provider key or `LANGSMITH_API_KEY` is not set.

After it copies the labeled set to LangSmith, the command waits up to 15 seconds until the split in LangSmith has the same items as the labels. If it does not, the command stops before any AI call. Run it again.

Before it makes an AI call, the command checks the labeled items. It stops and shows the `id` of each item that has one of these problems:

- No `id`, or an `id` that another item also has.
- A `split` that is not `dev` or `test`.
- An `item` with a missing or wrong field.
- A `label` value of the wrong type.

## Post the eval report

CI does not run the evals. It makes no AI call and has no API keys. On a pull request that changes a watched path, the `evals` check passes only when the pull request has a `quality` report for its head commit (DESIGN-M2a §9, DESIGN-M2b §2.4). A report of an older suite (`scripted`, `ai`, or `ci`) does not count. Run the evals and post again. The report can be "Not labeled".

The watched paths are `prompts/`, `config/`, `src/german_practice/`, `evals/`, `migrations/`, and `uv.lock`. The code key is a hash of their contents in a commit. `evals run` writes the code key to `run.json` and to the top of `report.md`.

1. Commit all changes in the watched paths. If a watched path has uncommitted changes, the report has no code key and cannot pass the check.
2. Push the branch and open the pull request.
3. Run the evals:

   ```sh
   uv run --env-file .env python -m evals run
   ```

4. Post the run. You must be logged in to the `gh` CLI:

   ```sh
   uv run python -m evals post evals/results/<run-id>
   ```

`evals post` does these steps:

1. It makes `report.md` again, with the newest labels, and posts it as a comment on the pull request.
2. It pushes the run folder to `results/<run-id>/` on the `eval-results` branch. Nothing merges this branch into `main`.
3. It starts the newest `evals` check of the branch again.

On `main`, `evals post` makes the report again and does step 2, with no comment.

After the teacher labels the run, post the same run folder again. The code must be the same as in the run.

If you push a new commit that changes a watched path, the code key changes. Run the evals and post again. A merge of `main` into the branch can also change the code key.

The check reads only the newest `quality` report comment from the owner or a collaborator of the repo.

### `evals post` stops with an error

- "The run has no code key": a watched path had uncommitted changes during the run. Commit them and run again.
- "The code changed after the run": the watched paths now differ from the run. Run again.
- "The branch has no pull request": open the pull request, then post again.

## Make the baselines

A baseline is a labeled run that the reports of later runs compare with (DESIGN-M2a §8, DESIGN-M2b §2.4). Make the baselines on `main`, with no uncommitted changes.

After a merge that changes a watched path, make a baseline:

1. Update `main`: `git switch main && git pull`.
2. If the newest report on the pull request has the code key of `HEAD`, use the run of the pull request. If not, start a new run on `main`.
3. If the run has no labels, the teacher labels it. See "Label the questions".
4. Mark the run as the baseline. This makes no AI call:

   ```sh
   uv run --env-file .env python -m evals post evals/results/<run-id> --baseline
   ```

The code key must stay the same until the run is marked. If a watched path changes on `main` before the teacher is done, the run cannot become a baseline.

Check each judge whose prompt, model, settings, or labels changed since its last baseline:

```sh
uv run --env-file .env python -m evals judge-check --split test --baseline
```

A judge check with a failed call does not become a baseline. The command tells you.

`evals post --baseline` marks the run only when all these conditions are true. If one is false, start a new run on `main` and label it.

1. The current branch is `main`, with no uncommitted changes.
2. The code key of the run is the code key of `HEAD`.
3. The run commit is an ancestor of `HEAD`.
4. The experiment of the run is not a baseline already.
5. Each of the three metrics has a label, and no row of the run failed.

### Which baseline a report uses

Before any AI call, `evals run` fetches `origin/main` and finds the merge base of the run commit and `origin/main`. From the merge base, it goes back along the first-parent history of `main`, and uses the first commit that has a baseline of the same suite. If the fetch fails, the run stops.

The report shows the baseline value next to each value of the run. If a model ID from the provider is different from the baseline, the report shows "Model changed" at the top. If no baseline fits, the report shows "no baseline".

The report reads the raw results of the baseline from `evals/results/` or from the `eval-results` branch. Thus post each baseline run. `evals report` also finds the baseline in these places.

To show the comparison in the LangSmith UI, set the newest baseline as the baseline of the dataset `german-practice-questions`.

Runs from before the run had learners are in the old dataset `german-practice-quality`. They have no labels and are never a baseline.

Runs of the `scripted` suite, from before M2b, have other files. `evals report` cannot read them, and they are never a baseline of a `quality` run.

## Deploy

The app runs as one container with a PostgreSQL database (ADR 0014). This repository names no host. You choose one.

### What a host must give

- A way to run the container and to start it again when it stops.
- PostgreSQL 16 or later.
- HTTPS in front of the app, from a reverse proxy. The proxy sends `X-Forwarded-Proto` and `X-Forwarded-For`.
- The proxy keeps the `Host` header of the request. The app makes the Google sign-in callback URL from this header. With nginx, set `proxy_set_header Host $host;`. If the proxy sends its own address, Google stops the sign-in with `redirect_uri_mismatch`.
- A public address for the Google sign-in callback.
- A safe place for the secrets.
- Database backups, kept outside the server.

### What the repository gives

- `Dockerfile`: the container image. It runs the web server on port 8000 of the container.
- A tested image for each release, at `ghcr.io/arunjoyt/german-practice:<version>`. See "Release".
- The health check route `GET /health`. It needs no sign-in. It answers `200 ok` when the database answers, and `503` when it does not. The image has a Docker health check on this route.
- `deploy/compose.yml`: an example that runs the app and Postgres on one server. It is not a tested deploy for a host.
- `deploy/app.env.example`: the settings of the container, with no real values.

### Settings

The container reads all settings from environment variables. It reads no `.env` file.

| Setting | Needed | Value |
|---|---|---|
| `DATABASE_URL` | Yes | The PostgreSQL URL. |
| `ANTHROPIC_API_KEY` | Yes, for the default models | The API key of each model provider in use: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GOOGLE_API_KEY`. |
| `CHECK_MODEL`, `QUESTION_MODEL` | No | The model of each AI call, as `provider:model`. The defaults are `anthropic:claude-haiku-5-5` for the check and `anthropic:claude-sonnet-5-5` for the question. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Yes | The Google OAuth client. |
| `SESSION_KEY` | Yes | The key that signs the sign-in cookie. |
| `SECURE_COOKIE` | Yes, behind HTTPS | `true`: the browser sends the sign-in cookie over HTTPS only. The default is `false`. If the server listens on an address other than `127.0.0.1` and the value is not `true`, the server shows a warning when it starts. |
| `FORWARDED_ALLOW_IPS` | Yes, behind a proxy | The addresses of the proxies that the app trusts for `X-Forwarded-Proto`. Without it, the app makes an `http://` callback URL, and Google sign-in fails. With `deploy/compose.yml`, the value is the gateway of its network, `172.30.0.1`. `*` trusts all addresses: it is safe only if nothing but the proxy can reach the app port. |
| `DAILY_QUESTION_LIMIT` | Yes | The number of questions that one learner can answer in a day. An answer and "I don't know" each count as one question. |
| `DAILY_COST_LIMIT_USD` | Yes | The AI cost in US dollars of all learners in a day. At the limit, practice stops until the next day. |
| `TRACE_RETENTION_DAYS` | Yes | The number of days in the privacy note of the Sign in page. It must be the same as the trace retention in the tracing service. On LangSmith Cloud, use `14`: base retention is 14 days, and you cannot change it. |
| `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, `LANGSMITH_ENDPOINT` | No | LangSmith tracing. See "Trace calls in LangSmith". |

The server stops if a needed setting is not set. It also stops if a model in use has no price in `config/prices.toml`, because the daily cost limit needs the price.

A day starts at 00:00 UTC for both limits. The app calculates the daily cost from the AI call records and the prices in `config/prices.toml`.

The image has the Anthropic provider only. For other providers, build with `--build-arg PROVIDERS="anthropic openai"`.

### Deploy with the example

On the server:

1. Copy the settings file and fill it in:

   ```sh
   cp deploy/app.env.example deploy/app.env
   ```

2. Put a database password in `deploy/.env`. Use only letters and digits, because the password goes into a URL:

   ```sh
   echo "POSTGRES_PASSWORD=$(python3 -c 'import secrets; print(secrets.token_hex(24))')" > deploy/.env
   ```

3. Build and start:

   ```sh
   docker compose -f deploy/compose.yml up -d --build
   ```

4. Check the health check route:

   ```sh
   curl http://127.0.0.1:8000/health
   ```

5. Send HTTPS traffic for your address to `127.0.0.1:8000` from the reverse proxy of the server.

The app makes its tables when it starts. Run one container only (DESIGN-M4b §1).

To update, get the new code, then do step 3 again.

### Operator steps

Do these steps before test learners use the app.

1. **Google sign-in:** in the Google client, add `https://<your address>/signin/google/callback` to "Authorized redirect URIs". Set the OAuth consent screen to "In production", so that any Google account can sign in. The app asks only for the account ID (scope `openid`).
2. **Daily limits:** set `DAILY_QUESTION_LIMIT` and `DAILY_COST_LIMIT_USD` in `deploy/app.env`. The repository holds no values. Check that `config/prices.toml` has the current prices of the models in use.
3. **AI provider spending limit:** set a hard monthly spending limit in the AI provider account (SPEC §9).
4. **Trace retention:** the privacy note says that the tracing service keeps answers for `TRACE_RETENTION_DAYS` days. Make this true in LangSmith:
   - Use a separate project (in the UI, an "agent environment") for the deployment in `LANGSMITH_PROJECT`. Do not use the project of the evals.
   - Set the retention of the project to Base. On LangSmith Cloud, base retention is 14 days, so set `TRACE_RETENTION_DAYS=14`. On a self-hosted LangSmith, use its short-lived TTL.
   - Do not upgrade traces to extended retention. Do not add the traces to an annotation queue: this upgrades them by default. Turn off "Extend Data Retention" in each automation rule and online evaluator of the project.
   - Do not add the traces to a dataset. A dataset keeps its data until you delete it.
   - On an Enterprise plan, turn on "Disable Extended Trace Retention" for the workspace.
5. **Backups:** back up the database every day to a place outside the server. Check one restore.
6. **Secrets:** keep `deploy/app.env` and `deploy/.env` on the server only. Do not commit them.

## Release

A release is a container image that CI tests and publishes (ADR 0015). The `release` workflow does the steps. It makes no AI call.

### Make a release

1. On `main`, change `version` in `pyproject.toml`, for example to `0.2.0`. Merge this change with a pull request.
2. Tag the commit on `main` and push the tag:

   ```sh
   git switch main && git pull
   git tag v0.2.0
   git push origin v0.2.0
   ```

3. Look at the result: `gh run list --workflow release`.

The first release with M4c deletes all turns one time, with migration `005_simpler_practice.sql` (DESIGN-M4c §2.6). The learners and their accounts stay. The `ai_calls` rows stay, with no turn. Tell the test learners before you release it.

The workflow stops with no image if:

- The tagged commit is not on `main`.
- The tag is not `v` and the version in `pyproject.toml`.
- A check of the `tests` workflow fails.
- The container does not start, or `/health` does not answer.

If all checks pass, the workflow does these steps:

1. It pushes the image to `ghcr.io/arunjoyt/german-practice:<version>`. The image has the labels `org.opencontainers.image.version` and `org.opencontainers.image.revision` (the commit). There is no `latest` tag.
2. It records the build provenance of the image. To check it: `gh attestation verify oci://ghcr.io/arunjoyt/german-practice:<version> --repo arunjoyt/german-practice`.
3. It sends the release event to the deployment repository.

### Set up the release, one time

1. **Public image:** after the first release, open the `german-practice` package on GitHub. In "Package settings", set the visibility to Public. CI cannot change this setting.
2. **Deployment repository:** in the repository settings, under "Secrets and variables", then "Actions":
   - Add the variable `DEPLOY_REPOSITORY` with the value `<owner>/<repository>`.
   - Add the secret `DEPLOY_DISPATCH_TOKEN`. Use a fine-grained token that can access only the deployment repository, with the permission "Contents: Read and write".

   If `DEPLOY_REPOSITORY` is not set, the workflow sends no event. If it is set and the secret is not set, the workflow fails after it publishes the image.

### The release event

The workflow sends a `repository_dispatch` event to the deployment repository:

| Field | Value |
|---|---|
| `event_type` | `german-practice-release` |
| `client_payload.version` | The version, for example `0.2.0`. |
| `client_payload.commit` | The commit of the release. |
| `client_payload.image` | The image with its digest: `ghcr.io/arunjoyt/german-practice@sha256:...`. Deploy this value, not the tag. |

The deployment repository starts its pipeline with `on: repository_dispatch: types: [german-practice-release]`.

If the event does not arrive, deploy the image of the version by hand.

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


### An AI call fails

The app prints the cause of each failed call in square brackets. When the check call fails, the answer stays unchecked, so the session continues. When the question call fails, the app shows "Try again".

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
