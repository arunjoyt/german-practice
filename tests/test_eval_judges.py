"""The judge key (DESIGN-M2a §14, test 10). No AI call."""

from dataclasses import replace

import pytest

from evals.judges import JudgeConfig, judge_key
from german_practice.prompts import Prompt

CONFIG = JudgeConfig("anthropic:claude-sonnet-5-5", {"effort": "low", "max_tokens": 4000})
PROMPT = Prompt("lesson-v1", "You check one text.")
LABELS = """\
- split: dev
  text: Ich ___ müde.
  lesson: false
"""


@pytest.fixture
def labels(tmp_path):
    path = tmp_path / "lesson.yaml"
    path.write_text(LABELS)
    return path


def test_same_inputs_give_the_same_key(labels):
    assert judge_key(CONFIG, PROMPT, labels) == judge_key(CONFIG, PROMPT, labels)


@pytest.mark.parametrize(
    "config, prompt",
    [
        (replace(CONFIG, model="anthropic:claude-opus-5-5"), PROMPT),
        (replace(CONFIG, params={"effort": "medium", "max_tokens": 4000}), PROMPT),
        (replace(CONFIG, params={"effort": "low"}), PROMPT),
        (CONFIG, replace(PROMPT, text="You check one text from an app.")),
        (CONFIG, replace(PROMPT, version="lesson-v2")),
    ],
    ids=["model", "setting", "removed setting", "prompt text", "prompt version"],
)
def test_a_change_in_the_model_settings_or_prompt_changes_the_key(labels, config, prompt):
    assert judge_key(config, prompt, labels) != judge_key(CONFIG, PROMPT, labels)


def test_a_changed_label_changes_the_key(labels):
    before = judge_key(CONFIG, PROMPT, labels)
    labels.write_text(LABELS.replace("lesson: false", "lesson: true"))
    assert judge_key(CONFIG, PROMPT, labels) != before


def test_a_new_label_changes_the_key(labels):
    before = judge_key(CONFIG, PROMPT, labels)
    labels.write_text(LABELS + "- split: test\n  text: Ich ___ Tee.\n  lesson: false\n")
    assert judge_key(CONFIG, PROMPT, labels) != before


def test_a_comment_or_layout_change_keeps_the_key(labels):
    before = judge_key(CONFIG, PROMPT, labels)
    # A comment, a blank line, other key order, and quotes.
    labels.write_text("# By the developer.\n\n- lesson: false\n  split: dev  # random\n  text: 'Ich ___ müde.'\n")
    assert judge_key(CONFIG, PROMPT, labels) == before


def test_no_labels_file_has_its_own_key(labels, tmp_path):
    assert judge_key(CONFIG, PROMPT, tmp_path / "missing.yaml") != judge_key(CONFIG, PROMPT, labels)


def test_judge_model_overrides_the_model_of_judge_toml(tmp_path, monkeypatch):
    path = tmp_path / "judge.toml"
    path.write_text('model = "anthropic:claude-sonnet-5-5"\n[params]\neffort = "low"\n')
    monkeypatch.setenv("JUDGE_MODEL", "openai:gpt-6")
    assert JudgeConfig.load(path) == JudgeConfig("openai:gpt-6", {"effort": "low"})
    monkeypatch.delenv("JUDGE_MODEL")
    assert JudgeConfig.load(path).model == "anthropic:claude-sonnet-5-5"
