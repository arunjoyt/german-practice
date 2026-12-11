"""Settings from environment variables and config/models.toml (design §3.1)."""

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "anthropic:claude-haiku-5-5"
DEFAULT_DB = "postgresql://german:german@127.0.0.1:5433/german_practice"
# The one learner of the chat page until M4 adds sign-in (DESIGN-M3 §2.2).
DEFAULT_TEST_LEARNER = UUID("00000000-0000-4000-8000-000000000001")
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
    test_learner_id: UUID = DEFAULT_TEST_LEARNER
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
            test_learner_id=_test_learner(),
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


def _call(env_name: str, params: dict) -> CallConfig:
    return CallConfig(model=os.environ.get(env_name, DEFAULT_MODEL), params=params)


def _test_learner() -> UUID:
    value = os.environ.get("TEST_LEARNER_ID")
    if not value:
        return DEFAULT_TEST_LEARNER
    try:
        return UUID(value)
    except ValueError:
        raise SystemExit(f"TEST_LEARNER_ID is not a UUID: {value!r}. See .env.example.") from None
