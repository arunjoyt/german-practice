"""Settings from environment variables and config/models.toml (design §3.1)."""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "anthropic:claude-haiku-5-5"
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
    why: CallConfig
    google_client_id: str = ""
    google_client_secret: str = field(default="", repr=False)
    session_key: str = field(default="", repr=False)
    secure_cookie: bool = False  # true behind HTTPS (DESIGN-M4b §2.2)
    prompts_dir: Path = ROOT / "prompts"
    starter_path: Path = ROOT / "data" / "starter_questions.yaml"
    migrations_dir: Path = ROOT / "migrations"

    @classmethod
    def from_env(cls) -> "Settings":
        params = tomllib.loads((ROOT / "config" / "models.toml").read_text())
        return cls(
            database_url=os.environ.get("DATABASE_URL", DEFAULT_DB),
            check=_call("CHECK_MODEL", params.get("check", {})),
            question=_call("QUESTION_MODEL", params.get("question", {})),
            why=_call("WHY_MODEL", params.get("why", {})),
            google_client_id=os.environ.get("GOOGLE_CLIENT_ID", ""),
            google_client_secret=os.environ.get("GOOGLE_CLIENT_SECRET", ""),
            session_key=os.environ.get("SESSION_KEY", ""),
            secure_cookie=_flag("SECURE_COOKIE"),
        )

    def missing_keys(self) -> list[str]:
        """The API key variables that the configured providers need and that are not set."""
        providers = {c.model.split(":", 1)[0] for c in (self.check, self.question, self.why)}
        needed = {PROVIDER_KEYS[p] for p in providers if p in PROVIDER_KEYS}
        return sorted(k for k in needed if not os.environ.get(k))

    def require_keys(self) -> None:
        """Stop if a key is not set. Without a key, every AI call fails and the app shows only safe questions."""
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


def _flag(env_name: str) -> bool:
    """A true or false setting. Not set is false. Any other value than true or false stops the app."""
    value = os.environ.get(env_name, "false").strip().lower()
    if value not in ("true", "false"):
        raise SystemExit(f"{env_name} must be true or false, not {value!r}.")
    return value == "true"


def _call(env_name: str, params: dict) -> CallConfig:
    return CallConfig(model=os.environ.get(env_name, DEFAULT_MODEL), params=params)
