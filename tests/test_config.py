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


def test_test_learner_has_a_default(env):
    env.delenv("TEST_LEARNER_ID", raising=False)
    assert str(Settings.from_env().test_learner_id) == "00000000-0000-4000-8000-000000000001"


def test_test_learner_from_the_environment(env):
    env.setenv("TEST_LEARNER_ID", "6f1c1a52-34a8-4c39-9a4e-0d4f3c1b2a10")
    assert str(Settings.from_env().test_learner_id) == "6f1c1a52-34a8-4c39-9a4e-0d4f3c1b2a10"


def test_test_learner_that_is_not_a_uuid_stops_with_a_message(env):
    env.setenv("TEST_LEARNER_ID", "abc")
    with pytest.raises(SystemExit, match="TEST_LEARNER_ID is not a UUID"):
        Settings.from_env()
