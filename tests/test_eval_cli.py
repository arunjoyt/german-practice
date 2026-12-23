"""The key checks of the evals commands, before any AI call or LangSmith call."""

import sys

import pytest

import evals.__main__ as cli
from evals.__main__ import _check_model_keys
from evals.judges import SPECS
from evals.results import write_results
from tests.test_eval_runner import INFO, ROWS
from tests.test_eval_sheet import label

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


async def test_judge_check_with_no_judges_does_nothing(capsys):
    """M4c has no judges. M2b adds the question judges (DESIGN-M4c §2.7)."""
    assert SPECS == {}
    assert await cli.check_judges([], "dev") == 0
    assert "No judges." in capsys.readouterr().out


def test_a_judge_named_twice_is_checked_once(monkeypatch):
    names: list[list[str]] = []

    async def check(found: list[str], split: str, baseline: bool) -> int:
        names.append(found)
        return 0

    monkeypatch.setattr(cli, "check_judges", check)
    monkeypatch.setattr(sys, "argv", ["evals", "judge-check", "lesson", "pair", "lesson"])
    monkeypatch.setitem(SPECS, "lesson", None)
    monkeypatch.setitem(SPECS, "pair", None)
    with pytest.raises(SystemExit):
        cli.main()
    assert names == [["lesson", "pair"]]


async def test_a_judge_baseline_needs_the_test_split():
    with pytest.raises(SystemExit, match="needs --split test"):
        await cli.check_judges(["lesson"], "dev", baseline=True)


@pytest.mark.parametrize("text", ["0", "100", "-1", "x", "1.5"])
def test_a_wrong_run_size_stops(monkeypatch, text):
    monkeypatch.setattr(sys, "argv", ["evals", "run", "--questions", text])
    monkeypatch.setattr(cli, "run_questions", lambda size: pytest.fail("started a run"))
    with pytest.raises(SystemExit) as e:
        cli.main()
    assert e.value.code == 2


def test_a_run_with_no_labels_cannot_be_a_baseline(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "_langsmith", lambda: pytest.fail("called LangSmith"))
    write_results(tmp_path, INFO, ROWS[:2])
    with pytest.raises(SystemExit, match="label the questions in .*labels.csv first"):
        cli.mark_baseline(tmp_path)


def test_a_run_with_a_failed_row_cannot_be_a_baseline(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "_langsmith", lambda: pytest.fail("called LangSmith"))
    write_results(tmp_path, INFO, ROWS)
    with pytest.raises(SystemExit, match="a row failed"):
        cli.mark_baseline(tmp_path)


def test_post_makes_the_report_again_with_the_labels(monkeypatch, tmp_path):
    posted: list[str] = []

    class FakePost:
        def __init__(self, folder):
            self.folder = folder

        def post(self):
            posted.append((self.folder / "report.md").read_text())

    monkeypatch.setattr(cli, "Post", FakePost)
    monkeypatch.setattr(sys, "argv", ["evals", "post", str(tmp_path)])
    write_results(tmp_path, INFO, ROWS[:2])
    (tmp_path / "report.md").write_text("old")
    label(tmp_path, "question-01", "pass;pass;fail;no")
    cli.main()
    assert "| Questions whose English meaning matches | 95% or more | 0 of 1 (0%) |" in posted[0]

    label(tmp_path, "question-02", "maybe;;;")
    with pytest.raises(SystemExit) as e:
        cli.main()
    assert e.value.code == 1 and len(posted) == 1
