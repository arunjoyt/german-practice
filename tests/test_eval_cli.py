"""The key checks of the evals commands, before any AI call or LangSmith call."""

import sys
from pathlib import Path

import pytest

import evals.__main__ as cli
from evals.__main__ import _check_model_keys, add_labels
from evals.candidates import LabelFileError

KEYS = ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY", "LANGSMITH_API_KEY")


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for key in KEYS:
        monkeypatch.delenv(key, raising=False)


@pytest.mark.parametrize(
    "model, key",
    [
        ("anthropic:claude-sonnet-5-5", "ANTHROPIC_API_KEY"),
        ("google_genai:gemini-x", "GOOGLE_API_KEY"),
        ("openai:gpt-6", "OPENAI_API_KEY"),
    ],
)
def test_the_judge_needs_the_key_of_its_provider(monkeypatch, model, key):
    monkeypatch.setenv("LANGSMITH_API_KEY", "x")
    with pytest.raises(SystemExit, match=f"Not set: {key}\\."):
        _check_model_keys("judge", model)
    monkeypatch.setenv(key, "x")
    _check_model_keys("judge", model)


@pytest.mark.parametrize("model", ["claude-sonnet-5-5", "gemini-2.5-pro", "Claude-sonnet-5-5"])
def test_a_judge_model_with_no_provider_stops(monkeypatch, model):
    for key in KEYS:
        monkeypatch.setenv(key, "x")
    with pytest.raises(SystemExit, match="has no provider"):
        _check_model_keys("judge", model)


def test_a_judge_model_with_an_unknown_provider_stops(monkeypatch):
    for key in KEYS:
        monkeypatch.setenv(key, "x")
    with pytest.raises(SystemExit, match="Unknown provider 'ollama'"):
        _check_model_keys("judge", "ollama:llama4")


async def test_judge_check_stops_on_the_model_before_it_reads_the_labels(monkeypatch):
    monkeypatch.setenv("JUDGE_MODEL", "claude-sonnet-5-5")
    monkeypatch.setattr(cli, "LabeledSet", None)  # a call to it would raise TypeError
    with pytest.raises(SystemExit, match="has no provider"):
        await cli.check_judges(["lesson"], "dev")


async def test_tool_call_candidates_need_the_langsmith_key(tmp_path: Path, capsys):
    assert await add_labels("tool_call", [tmp_path]) == 1
    assert "Not set: LANGSMITH_API_KEY" in capsys.readouterr().out


async def test_candidates_stop_on_a_bad_label_file(tmp_path: Path, monkeypatch, capsys):
    async def bad(*args) -> None:
        raise LabelFileError(["entry 1: not a mapping: 'todo'"])

    monkeypatch.setattr(cli, "add_candidates", bad)
    assert await add_labels("lesson", [tmp_path]) == 1
    assert "Fix these labels first:\nentry 1: not a mapping: 'todo'" in capsys.readouterr().out


def test_a_judge_named_twice_is_checked_once(monkeypatch):
    names: list[list[str]] = []

    async def check(found: list[str], split: str, baseline: bool) -> int:
        names.append(found)
        return 0

    monkeypatch.setattr(cli, "check_judges", check)
    monkeypatch.setattr(sys, "argv", ["evals", "judge-check", "lesson", "tool_call", "lesson"])
    with pytest.raises(SystemExit):
        cli.main()
    assert names == [["lesson", "tool_call"]]


async def test_a_judge_baseline_needs_the_test_split():
    with pytest.raises(SystemExit, match="needs --split test"):
        await cli.check_judges(["lesson"], "dev", baseline=True)


async def test_a_baseline_run_stops_off_main_before_any_ai_call(monkeypatch):
    monkeypatch.setattr(cli, "check_main", lambda: "A baseline needs the branch main.")
    monkeypatch.setattr(cli, "_check_keys", lambda settings: pytest.fail("checked the keys"))
    with pytest.raises(SystemExit, match="needs the branch main"):
        await cli.run_suite("scripted", baseline=True)
