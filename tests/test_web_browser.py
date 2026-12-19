"""Browser tests for the chat page (DESIGN-M3 §7, item 4): Playwright, the test database, and a stub tutor.

The server runs in a thread with its own event loop and its own database pool.
"""

import re
import socket
import threading
import time
from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
import uvicorn
from playwright.async_api import Browser, Page, async_playwright, expect
from playwright.async_api import Error as PlaywrightError

from german_practice.limits import Limits, NoLimits
from german_practice.llm import AICallFailed, QuestionOutput
from german_practice.prices import Prices
from german_practice.schemas import CheckResult
from german_practice.web.routes import LEARNER_KEY
from german_practice.web.server import HOST
from tests.conftest import add_answers, add_open_turn, question, session_cookie
from tests.fakes import StubTutor
from tests.stub_server import stub_app

LEARNER = UUID("00000000-0000-4000-8000-0000000000b7")
NEXT = "Wir ___ nach Köln geflogen."


class Server:
    """The web app on a free local port, with a Practice that the tests can give a new tutor."""

    def __init__(self):
        self.port = _free_port()
        self.app = stub_app(StubTutor(), self.url, "browser-account")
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
async def visitor(server, browser) -> AsyncIterator[Page]:
    """A page with no session cookie."""
    context = await browser.new_context()
    p = await context.new_page()
    yield p
    await context.close()


@pytest.fixture
async def page(db, server, visitor) -> AsyncIterator[Page]:
    """A page with the session cookie of LEARNER."""
    await db.create_learner(LEARNER)
    cookie = session_cookie({LEARNER_KEY: str(LEARNER)})
    await visitor.context.add_cookies([{"name": "session", "value": cookie, "url": server.url}])
    return visitor


@pytest.fixture
def tutor(server):
    def use(**queued) -> StubTutor:
        t = StubTutor(**queued)
        server.use_tutor(t)
        return t

    return use


async def open_card(db, **fields):
    return await add_open_turn(db, LEARNER, **fields)


def next_question() -> QuestionOutput:
    return QuestionOutput(question=question(prompt=NEXT, accepted_answers=["sind"]), call_id=uuid4())


async def test_answer_shows_feedback_then_next_card(page, server, tutor, db):
    turn = await open_card(db)
    tutor(question=[next_question()])
    await page.goto(server.url)
    await expect(page.get_by_text("Ich ___ müde.")).to_be_visible()
    await page.get_by_label("Your answer").fill("bin")
    await page.get_by_role("button", name="send").click()
    await expect(page.locator(f"#turn-{turn.id}").get_by_text("✅ Correct!")).to_be_visible()
    await expect(page.get_by_text(NEXT)).to_be_visible()
    await expect(page.get_by_label("Your answer")).to_have_count(1)  # only the new card has an input


async def test_umlaut_buttons_type_into_the_answer(page, server, tutor, db):
    turn = await open_card(db, prompt="Er ___ nach Hause.", accepted_answers=["fährt"])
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
    await expect(page.locator(f"#turn-{turn.id}").get_by_text("✅ Correct!")).to_be_visible()
    await expect(page.get_by_text("Spelling")).to_have_count(0)


async def test_touch_targets_on_a_phone_screen(page, server, tutor, db):
    """Each button of the card is at least 44px tall, and the page does not scroll sideways."""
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


async def test_try_again_after_the_tutor_gives_no_question(page, server, tutor, db):
    """SPEC §7.1: a message and a "Try again" button. The app does not ask the tutor again by itself."""
    await open_card(db)
    t = tutor(question=[AICallFailed("invalid_question"), next_question()])
    await page.set_viewport_size({"width": 320, "height": 568})
    await page.goto(server.url)
    await page.get_by_label("Your answer").fill("bin")
    await page.get_by_role("button", name="send").click()
    await expect(page.get_by_text("The tutor could not write a question now.")).to_be_visible()
    retry = page.get_by_role("button", name="Try again")
    assert (await retry.bounding_box() or {}).get("height", 0) >= 44
    assert t.calls["question"] == 1
    await retry.click()
    await expect(page.get_by_text(NEXT)).to_be_visible()
    await expect(page.get_by_role("button", name="Try again")).to_have_count(0)
    await expect(page.get_by_label("Your answer")).to_be_editable()
    assert t.calls["question"] == 2


async def test_i_dont_know_shows_the_correct_answer(page, server, tutor, db):
    await open_card(db)
    tutor(question=[next_question()])
    await page.goto(server.url)
    await page.get_by_role("button", name="I don't know").click()
    await expect(page.get_by_text("Correct answer: bin", exact=True)).to_be_visible()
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
    turn = await open_card(db)
    tutor(question=[next_question()])
    await page.route("**/next", lambda route: route.abort())
    await page.goto(server.url)
    await page.get_by_label("Your answer").fill("bin")
    await page.get_by_role("button", name="send").click()
    await expect(page.locator(f"#turn-{turn.id}").get_by_text("✅ Correct!")).to_be_visible()
    await expect(page.get_by_text("Could not reach the server.")).to_be_visible()
    await page.unroute("**/next")
    await page.get_by_role("button", name="try again").click()
    await expect(page.get_by_text(NEXT)).to_be_visible()
    assert (await db.open_turn(LEARNER)) is not None


async def test_page_opens_at_the_bottom_and_loads_older_turns_at_the_top(page, server, tutor, db):
    """The newest turn is at the bottom. Older turns load when the learner scrolls up (SPEC §8)."""
    await add_answers(db, LEARNER, ["correct"] * 30)
    await open_card(db)
    tutor()
    await page.set_viewport_size({"width": 390, "height": 700})
    await page.goto(server.url)
    await expect(page.get_by_label("Your answer")).to_be_in_viewport()
    await expect(page.get_by_text("Frage 1", exact=True)).to_have_count(0)
    await page.evaluate("window.scrollTo(0, 0)")
    await expect(page.get_by_text("Frage 1", exact=True)).to_have_count(1)
    assert await page.evaluate("window.scrollY") > 0  # the view stays on the turn that was at the top
    await expect(page.locator(".older")).to_have_count(0)  # no more older turns


# Sign-in and log out (DESIGN-M4 §7)


async def test_visitor_signs_in_and_logs_out(visitor, server, tutor):
    t = tutor(question=[next_question()])
    await visitor.goto(server.url)
    await expect(visitor).to_have_url(f"{server.url}/signin")
    await expect(visitor.get_by_role("region", name="Privacy")).to_contain_text("keeps them for 14 days")
    await visitor.get_by_role("link", name="Continue with Google").click()
    await expect(visitor).to_have_url(f"{server.url}/")
    await expect(visitor.get_by_label("Your answer")).to_be_editable()  # the first question, from the tutor
    learner_id = visitor.locator(".learner-id code")
    await expect(learner_id).to_be_hidden()
    await visitor.get_by_text("Your ID").click()
    await expect(learner_id).to_have_text(re.compile(r"^[0-9a-f-]{36}$"))
    await visitor.context.grant_permissions(["clipboard-read", "clipboard-write"])
    await visitor.get_by_role("button", name="Copy").click()
    await expect(visitor.get_by_role("button", name="Copied")).to_be_visible()
    assert await visitor.evaluate("navigator.clipboard.readText()") == await learner_id.text_content()
    await visitor.get_by_role("button", name="Log out").click()
    await expect(visitor).to_have_url(f"{server.url}/signin")
    await visitor.goto(server.url)
    await expect(visitor.get_by_role("link", name="Continue with Google")).to_be_visible()
    assert t.total_calls == 1


async def test_signed_out_during_practice_shows_a_sign_in_link(page, server, tutor, db):
    await open_card(db)
    t = tutor()
    await page.goto(server.url)
    await page.context.clear_cookies()
    await page.get_by_label("Your answer").fill("bin")
    await page.get_by_role("button", name="send").click()
    await page.get_by_role("link", name="Sign in").click()
    await expect(page).to_have_url(f"{server.url}/signin")
    assert t.total_calls == 0


def _free_port() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


# Daily limits (DESIGN-M4b §2.3)


@pytest.fixture
async def berlin_page(db, server, browser) -> AsyncIterator[Page]:
    """A page of LEARNER in a browser in Berlin, with a daily limit of 2 questions."""
    await db.create_learner(LEARNER)
    context = await browser.new_context(timezone_id="Europe/Berlin", locale="en-GB")
    cookie = session_cookie({LEARNER_KEY: str(LEARNER)})
    await context.add_cookies([{"name": "session", "value": cookie, "url": server.url}])
    server.app.state.practice.limits = Limits(server.app.state.practice.db, 2, 100.0, Prices("", {}))
    yield await context.new_page()
    server.app.state.practice.limits = NoLimits()
    await context.close()


async def test_the_answer_at_the_limit_shows_when_to_continue_in_local_time(berlin_page, server, tutor, db):
    turn = await open_card(db)  # one answered turn and one open turn
    tutor()
    await berlin_page.goto(server.url)
    await berlin_page.get_by_label("Your answer").fill("bin")
    await berlin_page.get_by_role("button", name="send").click()
    await expect(berlin_page.locator(f"#turn-{turn.id}").get_by_text("✅ Correct!")).to_be_visible()
    stop = berlin_page.get_by_text("You answered 2 questions today.")
    await expect(stop).to_contain_text("You can continue at 01:00.")
    await expect(berlin_page.get_by_label("Your answer")).to_have_count(0)


async def test_an_open_card_at_the_limit_shows_the_message_below_the_form(berlin_page, server, tutor, db):
    await add_answers(db, LEARNER, ["correct"])
    turn = await add_open_turn(db, LEARNER)  # the limit is 2, and 2 answered turns
    tutor()
    server.app.state.practice.limits.questions = 3
    await berlin_page.goto(server.url)
    server.app.state.practice.limits.questions = 2  # the limit changed after the page showed the card
    await berlin_page.get_by_label("Your answer").fill("bin")
    await berlin_page.get_by_role("button", name="send").click()
    await expect(berlin_page.locator(f"#error-{turn.id}")).to_have_text(
        "You answered 2 questions today. You can continue at 01:00."
    )
    await expect(berlin_page.get_by_label("Your answer")).to_be_editable()
