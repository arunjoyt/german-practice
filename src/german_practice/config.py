"""Settings from environment variables and config/models.toml (design §3.1)."""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from german_practice.prices import PRICES_FILE, Prices

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CHECK_MODEL = "anthropic:claude-haiku-5-5"
DEFAULT_QUESTION_MODEL = "anthropic:claude-sonnet-5-5"
DEFAULT_DB = "postgresql://german:german@127.0.0.1:5433/german_practice"
# The provider packages read these keys from the environment only when they call the API.
PROVIDER_KEYS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "google_genai": "GOOGLE_API_KEY",
}


@dataclass(frozen=True)
class CallConfig:
    model: str
    params: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Settings:
    database_url: str
    check: CallConfig
    question: CallConfig
    google_client_id: str = ""
    google_client_secret: str = field(default="", repr=False)
    session_key: str = field(default="", repr=False)
    secure_cookie: bool = False  # true behind HTTPS (DESIGN-M4b §2.2)
    daily_question_limit: int | None = None  # the web server needs both limits (DESIGN-M4b §2.3)
    daily_cost_limit_usd: float | None = None
    trace_retention_days: int | None = None  # the days in the privacy note (DESIGN-M4b §2.4)
    prompts_dir: Path = ROOT / "prompts"
    prices_path: Path = PRICES_FILE
    migrations_dir: Path = ROOT / "migrations"

    @classmethod
    def from_env(cls) -> "Settings":
        params = tomllib.loads((ROOT / "config" / "models.toml").read_text())
        return cls(
            database_url=os.environ.get("DATABASE_URL", DEFAULT_DB),
            check=_call("CHECK_MODEL", DEFAULT_CHECK_MODEL, params.get("check", {})),
            question=_call("QUESTION_MODEL", DEFAULT_QUESTION_MODEL, params.get("question", {})),
            google_client_id=os.environ.get("GOOGLE_CLIENT_ID", ""),
            google_client_secret=os.environ.get("GOOGLE_CLIENT_SECRET", ""),
            session_key=os.environ.get("SESSION_KEY", ""),
            secure_cookie=_flag("SECURE_COOKIE"),
            daily_question_limit=_whole("DAILY_QUESTION_LIMIT"),
            daily_cost_limit_usd=_positive("DAILY_COST_LIMIT_USD"),
            trace_retention_days=_whole("TRACE_RETENTION_DAYS"),
        )

    def missing_keys(self) -> list[str]:
        """The API key variables that the configured providers need and that are not set.

        Stops when a model has no provider or an unknown provider (see check_model).
        """
        models = {"CHECK_MODEL": self.check.model, "QUESTION_MODEL": self.question.model}
        needed = {PROVIDER_KEYS[check_model(model, name)] for name, model in models.items()}
        return sorted(k for k in needed if not os.environ.get(k))

    def require_keys(self) -> None:
        """Stop if a key is not set. Without a key, every AI call fails and the app shows only "Try again"."""
        if missing := self.missing_keys():
            raise SystemExit(f"Not set: {', '.join(missing)}. See .env.example.")

    def require_sign_in(self) -> None:
        """Stop the web server if a sign-in key is not set. The CLI and the evals do not need them."""
        keys = {
            "GOOGLE_CLIENT_ID": self.google_client_id,
            "GOOGLE_CLIENT_SECRET": self.google_client_secret,
            "SESSION_KEY": self.session_key,
        }
        if missing := [name for name, value in keys.items() if not value]:
            raise SystemExit(f"Not set: {', '.join(missing)}. See .env.example and docs/RUNBOOK.md.")

    def require_limits(self) -> Prices:
        """Stop the web server if a limit is not set, or if a model in use has no price (DESIGN-M4b §2.3).

        The repository holds no limit values. The CLI and the evals do not use the limits.
        """
        limits = {"DAILY_QUESTION_LIMIT": self.daily_question_limit, "DAILY_COST_LIMIT_USD": self.daily_cost_limit_usd}
        if missing := [name for name, value in limits.items() if value is None]:
            raise SystemExit(f'Not set: {", ".join(missing)}. See docs/RUNBOOK.md, "Deploy".')
        prices = Prices.load(self.prices_path)
        if unpriced := prices.missing([c.model for c in (self.check, self.question)]):
            raise SystemExit(f"No price in {self.prices_path.name}: {', '.join(unpriced)}.")
        return prices

    def require_retention(self) -> int:
        """The days of the privacy note. The web server stops if it is not set (DESIGN-M4b §2.4, §2.5).

        The repository holds no value: the operator sets the same days as the trace retention in the tracing service.
        """
        if self.trace_retention_days is None:
            raise SystemExit('Not set: TRACE_RETENTION_DAYS. See docs/RUNBOOK.md, "Deploy".')
        return self.trace_retention_days


def check_model(model: str, name: str) -> str:
    """Return the provider of a "provider:model" string. Stop when the model has no provider, or a provider that is
    not in PROVIDER_KEYS: the app never lets the model library guess a provider. `name` says where the model is set."""
    provider, sep, _ = model.partition(":")
    known = ", ".join(PROVIDER_KEYS)
    if not sep:
        raise SystemExit(
            f"The model {model!r} in {name} has no provider. Write it as provider:model, with one of: {known}."
        )
    if provider not in PROVIDER_KEYS:
        raise SystemExit(f"Unknown provider {provider!r} in {name}. Use one of: {known}.")
    return provider


def _whole(env_name: str) -> int | None:
    """A whole number above 0, or None when not set. Any other value stops the app."""
    number = _positive(env_name)
    if number is not None and not number.is_integer():
        raise SystemExit(f"{env_name} must be a whole number above 0, not {os.environ[env_name]!r}.")
    return None if number is None else int(number)


def _positive(env_name: str) -> float | None:
    """A number above 0, or None when not set. Any other value stops the app."""
    value = os.environ.get(env_name, "").strip()
    if not value:
        return None
    try:
        number = float(value)
    except ValueError:
        number = 0.0
    if not 0 < number < float("inf"):
        raise SystemExit(f"{env_name} must be a number above 0, not {value!r}.")
    return number


def _flag(env_name: str) -> bool:
    """A true or false setting. Not set is false. Any other value than true or false stops the app."""
    value = os.environ.get(env_name, "false").strip().lower()
    if value not in ("true", "false"):
        raise SystemExit(f"{env_name} must be true or false, not {value!r}.")
    return value == "true"


def _call(env_name: str, default: str, params: dict) -> CallConfig:
    return CallConfig(model=os.environ.get(env_name, default), params=params)
