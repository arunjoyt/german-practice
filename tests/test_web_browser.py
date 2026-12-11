"""Browser tests for the chat page (DESIGN-M3 §7, item 4): Playwright, the test database, and a stub tutor.

The server runs in a thread with its own event loop and its own database pool.
"""

import socket
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import pytest
import uvicorn
from fastapi import FastAPI
from playwright.async_api import Browser, Page, async_playwright, expect
from playwright.async_api import Error as PlaywrightError

from german_practice.config import ROOT
from german_practice.db import Database
from german_practice.llm import QuestionOutput
from german_practice.practice import Practice
from german_practice.safe import SafePicker
from german_practice.schemas import CheckResult, WhyResult
from german_practice.starter import StarterBank
from german_practice.web.server import HOST, build_app
from tests.conftest import TEST_DB, add_turn, question
from tests.fakes import StubTutor

LEARNER = UUID("00000000-0000-4000-8000-0000000000b7")
NEXT = "Wir ___ nach Köln geflogen."


class Server:
    """The web app on a free local port, with a Practice that the tests can give a new tutor."""

    def __init__(self):
        self.app = build_app(self._lifespan)
        self.port = _free_port()
        self.uvicorn = uvicorn.Server(uvicorn.Config(self.app, host=HOST, port=self.port, log_level="warning"))
        self.thread = threading.Thread(target=self.uvicorn.run, daemon=True)

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.port}"

    def start(self) -> None:
        self.thread.start()
        deadline = time.monotonic() + 10
        while not self.uvicorn.started:
            if time.monotonic() > deadline or not self.thread.is_alive():
                raise RuntimeError("the test server did not start")
            time.sleep(0.02)

    def stop(self) -> None:
        self.uvicorn.should_exit = True
        self.thread.join(10)

    def use_tutor(self, tutor: StubTutor) -> None:
        self.app.state.practice.tutor = tutor

    @asynccontextmanager
    async def _lifespan(self, app: FastAPI) -> AsyncIterator[None]:
        db = Database(TEST_DB)
        await db.open()
        starters = StarterBank.load(ROOT / "data" / "starter_questions.yaml")
        app.state.practice = Practice(db, starters, StubTutor(), SafePicker(db, starters))
        app.state.learner_id = LEARNER
        try:
            yield
        finally:
            await db.close()


@pytest.fixture(scope="module")
def server(_schema):
    s = Server()
    s.start()
    yield s
    s.stop()


@pytest.fixture(scope="module")
async def browser() -> AsyncIterator[Browser]:
    async with async_playwright() as p:
        try:
            b = await p.chromium.launch()
        except PlaywrightError as e:
            if "Executable doesn't exist" not in e.message:
                raise
            pytest.skip("playwright browser not installed (see docs/RUNBOOK.md)")
        yield b
        await b.close()


@pytest.fixture
async def page(db, server, browser) -> AsyncIterator[Page]:
    await db.create_learner(LEARNER)
    context = await browser.new_context()
    p = await context.new_page()
    yield p
    await context.close()


@pytest.fixture
def tutor(server):
    def use(**queued) -> StubTutor:
        t = StubTutor(**queued)
        server.use_tutor(t)
        return t

    return use


async def open_card(db, **fields):
    """One answered turn and one open card, so the page makes no question call."""
    await add_turn(db, LEARNER, prompt="Er ___ hier.", accepted_answers=["ist"])
    return await add_turn(
        db, LEARNER, open_turn=True, **({"prompt": "Ich ___ müde.", "accepted_answers": ["bin"]} | fields)
    )


def next_question() -> QuestionOutput:
    return QuestionOutput(question=question(prompt=NEXT, accepted_answers=["sind"]), call_id=uuid4())


async def test_answer_shows_feedback_then_next_card(page, server, tutor, db):
    await open_card(db)
    tutor(question=[next_question()])
    await page.goto(server.url)
    await expect(page.get_by_text("Ich ___ müde.")).to_be_visible()
    await page.get_by_label("Your answer").fill("bin")
    await page.get_by_role("button", name="send").click()
    await expect(page.get_by_text("✅ Correct!")).to_be_visible()
    await expect(page.get_by_text(NEXT)).to_be_visible()
    await expect(page.get_by_label("Your answer")).to_have_count(1)  # only the new card has an input


async def test_umlaut_buttons_type_into_the_answer(page, server, tutor, db):
    await open_card(db, prompt="Er ___ nach Hause.", accepted_answers=["fährt"])
    tutor(question=[next_question()])
    await page.goto(server.url)
    answer = page.get_by_label("Your answer")
    await answer.fill("f")
    await answer.evaluate("i => { window.blurs = 0; i.addEventListener('blur', () => window.blurs++) }")
    await page.get_by_role("button", name="ä", exact=True).click()
    assert await page.evaluate("window.blurs") == 0  # the answer keeps the focus, so a phone keeps its keyboard
    await answer.press_sequentially("hrt")
    await expect(answer).to_have_value("fährt")
    await answer.press("Enter")
    await expect(page.get_by_text("✅ Correct!")).to_be_visible()
    await expect(page.get_by_text("Spelling")).to_have_count(0)


async def test_touch_targets_on_a_phone_screen(page, server, tutor, db):
    """Each button of the card and "why?" is at least 44px tall, and the page does not scroll sideways."""
    await open_card(db, prompt="Ich ___ gestern ins Krankenhaus gefahren.", meaning_en="I went to the hospital.")
    tutor(check=[CheckResult(correct=False, correct_answer="bin", reason="Use 'bin'.")], question=[next_question()])
    await page.set_viewport_size({"width": 320, "height": 568})
    await page.goto(server.url)
    await page.get_by_label("Your answer").fill("habe")
    await page.get_by_role("button", name="send").click()
    await expect(page.get_by_text(NEXT)).to_be_visible()
    heights = await page.eval_on_selector_all("button:not([hidden] *)", "bs => bs.map(b => b.offsetHeight)")
    assert heights and min(heights) >= 44, heights
    assert await page.evaluate("document.documentElement.scrollWidth") == 320


async def test_why_shows_the_reason_and_the_card_stays(page, server, tutor, db):
    await open_card(db)
    tutor(
        check=[CheckResult(correct=False, correct_answer="bin", reason="Use 'bin' with 'ich'.")],
        why=[WhyResult(reason="'sein' goes with 'ich bin'.", example="Ich bin müde.")],
        question=[next_question()],
    )
    await page.goto(server.url)
    await page.get_by_label("Your answer").fill("habe")
    await page.get_by_role("button", name="send").click()
    await expect(page.get_by_text("❌ Correct answer: bin")).to_be_visible()
    await expect(page.get_by_text(NEXT)).to_be_visible()
    await page.get_by_role("button", name="why?").click()
    await expect(page.get_by_text("'sein' goes with 'ich bin'.")).to_be_visible()
    await expect(page.get_by_role("button", name="why?")).to_have_count(0)
    await expect(page.get_by_label("Your answer")).to_be_editable()  # the open card stays open


async def test_i_dont_know_shows_one_correct_answer(page, server, tutor, db):
    await open_card(db)
    tutor(question=[next_question()])
    await page.goto(server.url)
    await page.get_by_role("button", name="I don't know").click()
    await expect(page.get_by_text("One correct answer: bin")).to_be_visible()
    await expect(page.get_by_text(NEXT)).to_be_visible()


async def test_empty_answer_shows_a_message_at_the_card(page, server, tutor, db):
    await open_card(db)
    tutor()
    await page.goto(server.url)
    await page.get_by_role("button", name="send").click()
    await expect(page.get_by_text("The answer is empty.")).to_be_visible()
    await expect(page.get_by_label("Your answer")).to_be_editable()


async def test_reload_between_feedback_and_next_card(page, server, tutor, db):
    """The request for the next card does not reach the server. A reload gets the card (DESIGN-M3 §2.4, §2.7)."""
    await open_card(db)
    tutor(question=[next_question()])
    await page.route("**/next", lambda route: route.abort())
    await page.goto(server.url)
    await page.get_by_label("Your answer").fill("bin")
    await page.get_by_role("button", name="send").click()
    await expect(page.get_by_text("✅ Correct!")).to_be_visible()
    await expect(page.get_by_text("Could not reach the server.")).to_be_visible()
    await page.unroute("**/next")
    await page.get_by_role("button", name="try again").click()
    await expect(page.get_by_text(NEXT)).to_be_visible()
    assert (await db.open_turn(LEARNER)) is not None


def _free_port() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]
