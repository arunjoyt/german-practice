import pytest

from german_practice.config import Settings


@pytest.fixture
def env(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY", "CHECK_MODEL", "QUESTION_MODEL", "WHY_MODEL"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_missing_anthropic_key(env):
    assert Settings.from_env().missing_keys() == ["ANTHROPIC_API_KEY"]


def test_key_set(env):
    env.setenv("ANTHROPIC_API_KEY", "x")
    assert Settings.from_env().missing_keys() == []


def test_each_provider_in_use_needs_its_key(env):
    env.setenv("ANTHROPIC_API_KEY", "x")
    env.setenv("CHECK_MODEL", "openai:gpt-5")
    env.setenv("WHY_MODEL", "google_genai:gemini-3-flash")
    assert Settings.from_env().missing_keys() == ["GOOGLE_API_KEY", "OPENAI_API_KEY"]


def test_unknown_provider_is_not_checked(env):
    for name in ("CHECK_MODEL", "QUESTION_MODEL", "WHY_MODEL"):
        env.setenv(name, "ollama:llama4")
    assert Settings.from_env().missing_keys() == []
