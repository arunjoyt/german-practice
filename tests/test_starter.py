from pathlib import Path

import pytest
import yaml

from german_practice.starter import StarterBank, StarterError

ROOT = Path(__file__).parent.parent


def item(id: str, **overrides) -> dict:
    base = dict(
        id=id,
        type="fill_gap",
        difficulty="A1",
        topic="sein present",
        theme="daily life",
        prompt="Ich ___ müde.",
        meaning_en="I am tired.",
        accepted_answers=["bin"],
        reason="With 'ich', the verb 'sein' is 'bin'.",
        preview=False,
    )
    return base | overrides


def load(tmp_path, items) -> StarterBank:
    path = tmp_path / "starter.yaml"
    path.write_text(yaml.safe_dump(items, allow_unicode=True), encoding="utf-8")
    return StarterBank.load(path)


def test_real_file_loads():
    bank = StarterBank.load(ROOT / "data" / "starter_questions.yaml")
    assert len(bank.active) >= 10


def test_free_write_stops_start(tmp_path):
    bad = item("s2", type="free_write", prompt="Write about work.", accepted_answers=[], meaning_en=None)
    with pytest.raises(StarterError, match="free_write"):
        load(tmp_path, [item("s1"), bad])


def test_no_non_preview_question_stops_start(tmp_path):
    with pytest.raises(StarterError, match="preview"):
        load(tmp_path, [item("s1", preview=True)])


def test_retired_non_preview_does_not_count(tmp_path):
    with pytest.raises(StarterError, match="preview"):
        load(tmp_path, [item("s1", preview=True), item("s2", retired=True)])


def test_repeated_id_stops_start(tmp_path):
    with pytest.raises(StarterError, match="repeated"):
        load(tmp_path, [item("s1"), item("s1")])


def test_invalid_question_stops_start(tmp_path):
    with pytest.raises(StarterError):
        load(tmp_path, [item("s1", prompt="Ich bin müde.")])


def test_retired_never_selected_but_found_by_id(tmp_path):
    bank = load(tmp_path, [item("s1"), item("s2", retired=True, reason="old reason")])
    assert {bank.random_first().id for _ in range(50)} == {"s1"}
    assert bank.get("s2").reason == "old reason"
    assert bank.get("missing") is None


def test_first_question_is_not_preview(tmp_path):
    bank = load(tmp_path, [item("s1", preview=True), item("s2")])
    assert {bank.random_first().id for _ in range(50)} == {"s2"}
