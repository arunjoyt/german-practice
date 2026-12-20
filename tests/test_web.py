"""Route tests for the chat page (DESIGN-M3 §7, item 1). A stub tutor, so no AI calls.

Each client has the session cookie of its learner. tests/test_web_signin.py tests the visitor and sign-in.
"""

import re
from uuid import uuid4

import pytest

from german_practice.config import CallConfig, Settings
from german_practice.llm import AICallFailed, QuestionOutput
from german_practice.web.google import GoogleSignIn
from german_practice.web.server import create_app
from tests.conftest import TEST_DB, add_answers, add_open_turn, add_turn, counts, question
from tests.fakes import check

SECRET = "Geheimwort"  # an accepted answer that must never show while its turn is open


async def open_turn(db, learner, **fields):
    """An open turn whose accepted answer is SECRET, unless the fields give one."""
    return await add_open_turn(db, learner, **({"accepted_answers": [SECRET]} | fields))


def turn_id(html: str) -> int:
    match = re.search(r'id="turn-(\d+)"', html)
    assert match, html
    return int(match.group(1))


# The page and the next card


async def test_page_shows_greeting_and_open_card_without_answers(chat, db, learner):
    turn = await open_turn(db, learner, prompt="Das ist mein ___.", meaning_en="That is my secret.")
    c = chat()
    r = await c.http.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "Hallo!" in r.text and "Das ist mein ___." in r.text and "(That is my secret.)" in r.text
    assert f'id="turn-{turn.id}"' in r.text and "Fill the gap" not in r.text
    assert SECRET not in r.text
    assert c.tutor.total_calls == 0


async def test_page_shows_the_learner_id_in_a_closed_box(chat, learner):
    """DESIGN-M4b §1, item 7: the learner sends the ID with a problem report or a deletion request."""
    html = (await chat().http.get("/")).text
    box = re.search(r'<details class="learner-id">(.*?)</details>', html, re.S)
    assert box and "<summary>Your ID</summary>" in box.group(1) and f"<code>{learner}</code>" in box.group(1)


async def test_message_page_shows_the_learner_id(chat, learner):
    r = await chat().http.get("/not-a-page")
    assert r.status_code == 404 and str(learner) in r.text


def new_question(**fields) -> QuestionOutput:
    return QuestionOutput(question=question(**fields), call_id=uuid4())


async def test_page_of_a_new_learner_shows_a_question_from_the_tutor(chat):
    """SPEC §6.1: the tutor writes the first question."""
    c = chat(question=[new_question(prompt="Wir ___ nach Köln.")])
    r = await c.http.get("/")
    assert r.status_code == 200 and turn_id(r.text) and "Wir ___ nach Köln." in r.text
    assert c.tutor.calls["question"] == 1


async def test_reload_shows_the_same_open_card(chat):
    c = chat(question=[new_question()])
    first = turn_id((await c.http.get("/")).text)
    assert turn_id((await c.http.get("/")).text) == first
    assert c.tutor.calls["question"] == 1


async def test_card_has_one_text_input_the_letter_keys_and_i_dont_know(chat, db, learner):
    turn = await open_turn(db, learner)
    r = await chat().http.get("/")
    assert r.text.count('<input name="answer" type="text"') == 1 and "<textarea" not in r.text
    assert all(f">{letter}</button>" in r.text for letter in "äöüß")
    assert f'hx-post="/turns/{turn.id}/give-up"' in r.text and ">I don't know</button>" in r.text


async def test_next_gives_the_card_fragment_without_answers(chat, db, learner):
    await add_turn(db, learner)
    out = QuestionOutput(question=question(prompt="Wir ___ nach Köln.", accepted_answers=[SECRET]), call_id=uuid4())
    c = chat(question=[out])
    r = await c.http.post("/next")
    assert r.status_code == 200 and "Wir ___ nach Köln." in r.text
    assert "<html" not in r.text and SECRET not in r.text


async def test_next_returns_the_open_card_when_there_is_one(chat, db, learner):
    turn = await open_turn(db, learner)
    c = chat()
    assert turn_id((await c.http.post("/next")).text) == turn.id
    assert c.tutor.total_calls == 0


# Answers and feedback


async def test_exact_answer_is_correct_with_no_ai_call(chat, db, learner):
    turn = await open_turn(db, learner)
    c = chat()
    r = await c.http.post(f"/turns/{turn.id}/answer", data={"answer": SECRET})
    assert r.status_code == 200
    assert "✅ Correct!" in r.text and "Spelling" not in r.text
    assert f'<p class="bubble learner">{SECRET}</p>' in r.text
    assert 'hx-post="/next"' in r.text and 'hx-trigger="load"' in r.text  # the feedback asks for the next card
    assert c.tutor.total_calls == 0


async def test_spelling_shows_the_correct_spelling(chat, db, learner):
    turn = await open_turn(db, learner, accepted_answers=["fährt"])
    r = await chat().http.post(f"/turns/{turn.id}/answer", data={"answer": "faehrt"})
    assert "✅ Correct! Spelling: <strong>fährt</strong>" in r.text


async def test_wrong_answer_shows_the_correct_answer_and_the_reason(chat, db, learner):
    turn = await open_turn(db, learner, accepted_answers=["bin"])
    c = chat(check=[check(False, "bin", "Use 'bin' with 'ich'.")])
    r = await c.http.post(f"/turns/{turn.id}/answer", data={"answer": "habe"})
    assert "❌ Correct answer: <strong>bin</strong>" in r.text
    assert "Use &#39;bin&#39; with &#39;ich&#39;." in r.text
    assert "why?" not in r.text


async def test_wrong_answer_without_a_correct_answer_shows_no_empty_answer(chat, db, learner):
    turn = await open_turn(db, learner)
    c = chat(check=[check(False, "", "Not German.")])
    r = await c.http.post(f"/turns/{turn.id}/answer", data={"answer": "xyz"})
    assert "❌ Not correct." in r.text and "<strong></strong>" not in r.text


@pytest.mark.parametrize("second", ["answer", "give-up"])
async def test_repeated_send_shows_the_saved_answer(chat, db, learner, second):
    """Two tabs with the same card: the second send gets the first answer and its feedback."""
    turn = await open_turn(db, learner, accepted_answers=["bin"])
    c = chat()
    await c.http.post(f"/turns/{turn.id}/answer", data={"answer": "bin"})
    r = await c.http.post(f"/turns/{turn.id}/{second}", data={"answer": "habe"})
    assert '<p class="bubble learner">bin</p>' in r.text and "✅ Correct!" in r.text
    assert "habe" not in r.text and "I don't know" not in r.text


async def test_unchecked_answer_says_so(chat, db, learner):
    """Issue #81: "Correct answer:" in all feedback, and the answer counts as neither correct nor wrong."""
    turn = await open_turn(db, learner, accepted_answers=["bin"])
    c = chat(check=[AICallFailed("timeout")])
    r = await c.http.post(f"/turns/{turn.id}/answer", data={"answer": "habe"})
    text = "The tutor could not check your answer. It does not count as correct or wrong. Correct answer: <strong>bin"
    assert text in r.text and "One correct answer" not in r.text and " now" not in r.text


async def test_give_up_shows_the_correct_answer(chat, db, learner):
    turn = await open_turn(db, learner, accepted_answers=["bin", "war"])
    r = await chat().http.post(f"/turns/{turn.id}/give-up")
    assert r.status_code == 200
    assert "<em>I don't know</em>" in r.text and "<p>Correct answer: <strong>bin</strong></p>" in r.text
    assert "One correct answer" not in r.text and "❌" not in r.text
    assert 'hx-post="/next"' in r.text


async def test_learner_html_shows_as_text(chat, db, learner):
    turn = await open_turn(db, learner)
    c = chat(check=[check(False, SECRET, "<b>bold</b> is not German.")])
    r = await c.http.post(f"/turns/{turn.id}/answer", data={"answer": "<script>alert(1)</script>"})
    assert "<script>alert(1)</script>" not in r.text and "&lt;script&gt;alert(1)&lt;/script&gt;" in r.text
    assert "<b>bold</b>" not in r.text and "&lt;b&gt;bold&lt;/b&gt;" in r.text


# Chat history (DESIGN-M3 §2.6)


async def test_page_shows_the_history_above_the_open_card(chat, db, learner):
    await add_answers(db, learner, ["correct"] * 2)
    turn = await open_turn(db, learner, prompt="Offene Frage")
    r = await chat().http.get("/")
    order = [r.text.index(text) for text in ("Frage 1", "Antwort 1", "Frage 2", "Hallo!", "Offene Frage")]
    assert order == sorted(order)
    assert turn_id(r.text) == turn.id  # the history turns are not cards with a form
    assert SECRET not in r.text and "/history" not in r.text  # less than one full page: no older turns


async def test_page_with_a_full_history_page_asks_for_older_turns(chat, db, learner):
    await add_answers(db, learner, ["correct"] * 24)
    await open_turn(db, learner)
    r = await chat().http.get("/")
    assert 'hx-get="/history?before_seq=6"' in r.text and 'hx-trigger="intersect once"' in r.text
    assert "Frage 5<" not in r.text and "Frage 6<" in r.text


async def test_older_turns_are_a_fragment(chat, db, learner):
    await add_answers(db, learner, ["correct"] * 3)
    await open_turn(db, learner)
    r = await chat().http.get("/history", params={"before_seq": 3})
    assert r.status_code == 200 and "<html" not in r.text and "/history" not in r.text
    assert "Frage 1<" in r.text and "Frage 2<" in r.text and "Frage 3<" not in r.text


@pytest.mark.parametrize("params", [{}, {"before_seq": "abc"}, {"before_seq": 0}])
async def test_older_turns_need_a_valid_before_seq(chat, params):
    r = await chat().http.get("/history", params=params)
    assert r.status_code == 422 and "This request is not valid." in r.text


# "Try again" (SPEC §7.1)


async def test_next_when_the_tutor_gives_no_question_shows_try_again(chat, db, learner):
    await add_turn(db, learner)
    c = chat(question=[AICallFailed("invalid_question"), new_question(prompt="Wir ___ nach Köln.")])
    r = await c.http.post("/next", headers={"HX-Request": "true"})
    assert r.status_code == 200 and "<html" not in r.text
    assert "The tutor could not write a question now." in r.text
    assert 'hx-post="/next"' in r.text and ">Try again</button>" in r.text
    assert c.tutor.calls["question"] == 1  # the app does not ask again by itself
    r = await c.http.post("/next", headers={"HX-Request": "true"})  # the learner taps "Try again"
    assert "Wir ___ nach Köln." in r.text and c.tutor.calls["question"] == 2


async def test_page_when_the_tutor_gives_no_question_shows_the_history_and_try_again(chat, db, learner):
    await add_answers(db, learner, ["correct"])
    c = chat(question=[AICallFailed("timeout")])
    r = await c.http.get("/")
    assert r.status_code == 200 and "Antwort 1" in r.text
    assert ">Try again</button>" in r.text and 'class="answer-form"' not in r.text


# Errors (DESIGN-M3 §2.7)


@pytest.mark.parametrize(("answer", "text"), [("  ", "The answer is empty."), ("x" * 301, "longer than 300")])
async def test_rejected_answer_is_400_with_a_message(chat, db, learner, answer, text):
    turn = await open_turn(db, learner)
    r = await chat().http.post(f"/turns/{turn.id}/answer", data={"answer": answer})
    assert r.status_code == 400 and text in r.text
    assert (await db.get_turn(learner, turn.id)).is_open


async def test_missing_answer_field_is_rejected(chat, db, learner):
    turn = await open_turn(db, learner)
    r = await chat().http.post(f"/turns/{turn.id}/answer")
    assert r.status_code == 400 and "The answer is empty." in r.text


@pytest.mark.parametrize("route", ["answer", "give-up"])
async def test_unknown_turn_is_404(chat, route):
    r = await chat().http.post(f"/turns/999999/{route}", data={"answer": "x"})
    assert r.status_code == 404 and "not available" in r.text


async def test_turn_of_a_different_learner_is_404(chat, db):
    other = await db.create_learner()
    turn = await open_turn(db, other)
    r = await chat().http.post(f"/turns/{turn.id}/answer", data={"answer": SECRET})
    assert r.status_code == 404
    assert (await db.get_turn(other, turn.id)).is_open


async def test_error_for_htmx_is_a_fragment(chat):
    r = await chat().http.post("/turns/999999/give-up", headers={"HX-Request": "true"})
    assert r.status_code == 404 and r.text.startswith('<span class="message">')


@pytest.mark.parametrize(("method", "path", "status"), [("POST", "/turns/abc/answer", 422), ("GET", "/nothing", 404)])
async def test_framework_error_is_html(chat, method, path, status):
    r = await chat().http.request(method, path, headers={"HX-Request": "true"})
    assert r.status_code == status and r.headers["content-type"].startswith("text/html")
    assert "This request is not valid." in r.text and "detail" not in r.text


async def test_unexpected_error_is_500_and_does_not_swap(chat, db, learner):
    turn = await open_turn(db, learner)
    c = chat(check=[RuntimeError("bug")])
    r = await c.http.post(f"/turns/{turn.id}/answer", data={"answer": "habe"})
    assert r.status_code == 500 and r.headers["HX-Reswap"] == "none"
    assert "Traceback" not in r.text and "bug" not in r.text


async def test_static_files_are_served(chat):
    c = chat()
    assert (await c.http.get("/static/htmx-4.0.2.min.js")).status_code == 200
    assert (await c.http.get("/static/chat.css")).status_code == 200


# Start (DESIGN-M4 §2)


async def test_start_sets_up_sign_in_and_makes_no_learner(db):
    model = CallConfig(model="anthropic:claude-haiku-5-5")
    settings = Settings(
        database_url=TEST_DB,
        check=model,
        question=model,
        google_client_id="id",
        session_key="key",
        daily_question_limit=50,
        daily_cost_limit_usd=1.0,
        trace_retention_days=14,
    )
    app = create_app(settings)
    async with app.router.lifespan_context(app):
        assert isinstance(app.state.google, GoogleSignIn) and app.state.google.client_id == "id"
    assert (await counts(db))[0] == 0
