import pytest

from german_practice.config import Settings


@pytest.fixture
def env(monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY", "CHECK_MODEL", "QUESTION_MODEL"):
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_default_models(env):
    settings = Settings.from_env()
    assert settings.check.model == "anthropic:claude-haiku-5-5"
    assert settings.question.model == "anthropic:claude-sonnet-5-5"


def test_missing_anthropic_key(env):
    assert Settings.from_env().missing_keys() == ["ANTHROPIC_API_KEY"]


def test_key_set(env):
    env.setenv("ANTHROPIC_API_KEY", "x")
    assert Settings.from_env().missing_keys() == []


def test_each_provider_in_use_needs_its_key(env):
    env.setenv("CHECK_MODEL", "openai:gpt-5")
    env.setenv("QUESTION_MODEL", "google_genai:gemini-3-flash")
    assert Settings.from_env().missing_keys() == ["GOOGLE_API_KEY", "OPENAI_API_KEY"]
    env.setenv("QUESTION_MODEL", "anthropic:claude-haiku-5-5")
    env.setenv("ANTHROPIC_API_KEY", "x")
    assert Settings.from_env().missing_keys() == ["OPENAI_API_KEY"]


@pytest.mark.parametrize("name", ["CHECK_MODEL", "QUESTION_MODEL"])
def test_an_unknown_provider_stops(env, name):
    env.setenv(name, "ollama:llama4")
    with pytest.raises(SystemExit, match=f"Unknown provider 'ollama' in {name}. Use one of: anthropic, openai"):
        Settings.from_env().missing_keys()


@pytest.mark.parametrize("name", ["CHECK_MODEL", "QUESTION_MODEL"])
def test_a_model_with_no_provider_stops(env, name):
    """init_chat_model would guess the provider at the first AI call (issue #72)."""
    env.setenv(name, "claude-haiku-5-5")
    with pytest.raises(SystemExit, match=f"'claude-haiku-5-5' in {name} has no provider"):
        Settings.from_env().require_keys()


def test_sign_in_keys_are_required_for_the_web_server(env):
    for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "SESSION_KEY"):
        env.delenv(name, raising=False)
    env.setenv("GOOGLE_CLIENT_ID", "id")
    with pytest.raises(SystemExit, match="Not set: GOOGLE_CLIENT_SECRET, SESSION_KEY"):
        Settings.from_env().require_sign_in()


def test_sign_in_keys_set(env):
    env.setenv("GOOGLE_CLIENT_ID", "id")
    env.setenv("GOOGLE_CLIENT_SECRET", "s3cret-value")
    env.setenv("SESSION_KEY", "k3y-value")
    settings = Settings.from_env()
    settings.require_sign_in()
    assert "s3cret-value" not in repr(settings) and "k3y-value" not in repr(settings)
