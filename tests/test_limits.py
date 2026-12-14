"""The daily question limit and the daily cost limit (DESIGN-M4b §2.3, §6). A stub tutor, so no AI calls."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from german_practice.config import CallConfig, Settings
from german_practice.domain import AICallRecord
from german_practice.limits import WHY_ATTEMPTS, LimitReached, Limits, WhyLimitReached
from german_practice.prices import MILLION, Prices
from german_practice.schemas import WhyResult
from tests.conftest import add_answers, add_open_turn, add_turn
from tests.fakes import StubTutor, check, stub_practice

PRICES = Prices("2026-12-14", {"cheap": {"input": 1.0, "output": 2.0}, "dear": {"input": 3.0, "output": 10.0}})


def today() -> datetime:
    return datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


@pytest.fixture
def limits(db):
    def make(questions: int = 3, cost_usd: float = 100.0, clock=None) -> Limits:
        return Limits(db, questions, cost_usd, PRICES, clock or (lambda: datetime.now(UTC)))

    return make


@pytest.fixture
def stub(db, starters, limits):
    """Practice with the daily limits and a stub tutor."""

    def make(questions: int = 3, cost_usd: float = 100.0, **queued):
        tutor = StubTutor(**queued)
        return stub_practice(db, starters, tutor, limits(questions, cost_usd)), tutor

    return make


async def add_call(db, learner, *, model="cheap", kind="check", tokens=(0, 0), complete=True, turn_id=None, **fields):
    record = AICallRecord(
        call_id=uuid4(),
        learner_id=learner,
        kind=kind,
        model=model,
        prompt_version="v1",
        input_tokens=tokens[0],
        output_tokens=tokens[1],
        tool_calls=0,
        latency_ms=100,
        usage_complete=complete,
        outcome=fields.pop("outcome", "ok"),
        turn_id=turn_id,
    )
    await db.insert_ai_call(record)
    return record


MOVE = {
    "turns": "update turns set answered_at = %s where answered_at is not null",
    "ai_calls": "update ai_calls set created_at = %s",
}


async def move(db, table: str, when: datetime) -> None:
    """Set the time of all answers or AI calls, for rows of an earlier day."""
    async with db.pool.connection() as conn:
        await conn.execute(MOVE[table], (when,))


# The question count


async def test_answers_and_i_dont_know_count_as_questions(db, learner, limits):
    await add_answers(db, learner, ["correct", "wrong"])
    await add_turn(db, learner, result="wrong", checked_by="gave_up", answer=None)
    with pytest.raises(LimitReached) as reached:
        await limits(questions=3).check(learner)
    assert reached.value.kind == "questions" and reached.value.questions == 3
    assert reached.value.until == today() + timedelta(days=1)


async def test_open_turn_and_other_learners_do_not_count(db, learner, limits):
    other = await db.create_learner()
    await add_answers(db, other, ["correct", "correct", "correct"])
    await add_open_turn(db, learner)  # one answered turn and one open turn
    await limits(questions=2).check(learner)


async def test_a_day_starts_at_midnight_utc(db, learner, limits):
    await add_answers(db, learner, ["correct", "correct"])
    await move(db, "turns", datetime(2026, 12, 14, 23, 59, tzinfo=UTC))
    with pytest.raises(LimitReached):
        await limits(questions=2, clock=lambda: datetime(2026, 12, 14, 23, 59, 30, tzinfo=UTC)).check(learner)
    await limits(questions=2, clock=lambda: datetime(2026, 12, 15, 0, 0, 1, tzinfo=UTC)).check(learner)


# The daily cost


async def test_cost_adds_the_calls_of_all_learners_today(db, learner, limits):
    other = await db.create_learner()
    await add_call(db, learner, tokens=(MILLION, MILLION))  # 1 + 2
    await add_call(db, other, model="dear", tokens=(MILLION, 0))  # 3
    assert await limits().cost_since(today()) == pytest.approx(6.0)


async def test_cost_counts_no_call_of_an_earlier_day(db, learner, limits):
    await add_call(db, learner, tokens=(MILLION, MILLION))
    await move(db, "ai_calls", today() - timedelta(seconds=1))
    assert await limits().cost_since(today()) == 0


async def test_cost_counts_the_calls_of_a_deleted_learner(db, learner, limits):
    await add_call(db, learner, tokens=(MILLION, 0))
    async with db.pool.connection() as conn:
        await conn.execute("delete from learners where id = %s", (learner,))
    assert await limits().cost_since(today()) == pytest.approx(1.0)


async def test_incomplete_call_uses_the_median_of_complete_calls(db, learner, limits):
    for tokens in ((100, 10), (200, 20), (300, 30)):
        await add_call(db, learner, kind="why", tokens=tokens)
    await add_call(db, learner, kind="check", tokens=(10_000, 10_000))  # a different kind: not in the median
    await add_call(db, learner, kind="why", tokens=(50, 0), complete=False, outcome="timeout")
    complete = (100 + 200 + 300 + 10_000) * 1.0 + (10 + 20 + 30 + 10_000) * 2.0
    estimate = 200 * 1.0 + 20 * 2.0
    assert await limits().cost_since(today()) == pytest.approx((complete + estimate) / MILLION)


async def test_incomplete_call_keeps_its_own_counts_when_they_are_larger(db, learner, limits):
    await add_call(db, learner, tokens=(100, 10))
    await add_call(db, learner, tokens=(500, 0), complete=False, outcome="error")
    assert await limits().cost_since(today()) == pytest.approx((600 * 1.0 + 20 * 2.0) / MILLION)


async def test_model_with_no_price_costs_the_highest_price(db, learner, limits):
    await add_call(db, learner, model="unknown", tokens=(MILLION, MILLION))
    assert await limits().cost_since(today()) == pytest.approx(3.0 + 10.0)


async def test_cost_limit_is_reached_at_the_limit(db, learner, limits):
    await add_call(db, learner, tokens=(MILLION, 0))
    await limits(cost_usd=1.01).check_cost()
    with pytest.raises(LimitReached) as reached:
        await limits(cost_usd=1.0).check_cost()
    assert reached.value.kind == "cost" and reached.value.until == today() + timedelta(days=1)


# Practice at the question limit


async def test_at_the_question_limit_practice_makes_no_new_question(stub, db, learner):
    practice, tutor = stub(questions=2)
    await add_answers(db, learner, ["correct", "correct"])
    with pytest.raises(LimitReached):
        await practice.next_question(learner)
    with pytest.raises(LimitReached):
        await practice.open_app(learner)
    assert tutor.total_calls == 0


async def test_the_answer_that_reaches_the_limit_is_saved(stub, db, learner):
    practice, _ = stub(questions=2)
    turn = await add_open_turn(db, learner)  # one answered turn
    feedback = await practice.submit_answer(learner, turn.id, "bin")
    assert feedback.result == "correct"
    with pytest.raises(LimitReached):
        await practice.next_question(learner)


@pytest.mark.parametrize("action", ["answer", "give_up", "next"])
async def test_an_open_turn_is_not_answered_at_a_limit(stub, db, learner, action):
    practice, tutor = stub(questions=1)
    turn = await add_open_turn(db, learner)
    with pytest.raises(LimitReached):
        if action == "answer":
            await practice.submit_answer(learner, turn.id, "bin")
        elif action == "give_up":
            await practice.give_up(learner, turn.id)
        else:
            await practice.next_question(learner)
    assert (await db.get_turn(learner, turn.id)).is_open and tutor.total_calls == 0


async def test_a_repeated_send_at_the_limit_gets_the_saved_feedback(stub, db, learner):
    practice, _ = stub(questions=2)
    turn = await add_open_turn(db, learner)
    await practice.submit_answer(learner, turn.id, "bin")
    assert (await practice.submit_answer(learner, turn.id, "bin")).result == "correct"


async def test_why_does_not_count_as_a_question(stub, db, learner, limits):
    why = WhyResult(reason="Ich takes bin.", example="Ich bin müde.")
    practice, tutor = stub(questions=3, check=[check(False, "bin", "Use 'bin'.")], why=[why])
    turn = await add_open_turn(db, learner)
    await practice.submit_answer(learner, turn.id, "habe")
    assert await practice.ask_why(learner, turn.id) == why
    await limits(questions=3).check(learner)  # two questions answered: no LimitReached
    assert tutor.calls["why"] == 1


async def test_why_works_at_the_question_limit(stub, db, learner):
    why = WhyResult(reason="Ich takes bin.", example="Ich bin müde.")
    practice, tutor = stub(questions=2, check=[check(False, "bin", "Use 'bin'.")], why=[why])
    turn = await add_open_turn(db, learner)
    await practice.submit_answer(learner, turn.id, "habe")  # the last question of the day
    assert await practice.ask_why(learner, turn.id) == why
    assert tutor.calls["why"] == 1


# Practice at the cost limit and the "why?" attempts


async def test_at_the_cost_limit_practice_makes_no_tutor_call(stub, db, learner):
    practice, tutor = stub(cost_usd=0.5, check=[check(False, "bin", "Use 'bin'.")])
    turn = await add_open_turn(db, learner)
    await practice.submit_answer(learner, turn.id, "habe")
    await add_call(db, learner, tokens=(MILLION, 0))
    with pytest.raises(LimitReached):
        await practice.ask_why(learner, turn.id)
    with pytest.raises(LimitReached):
        await practice.next_question(learner)
    assert tutor.calls["why"] == 0 and tutor.calls["question"] == 0


async def test_why_stops_after_the_last_attempt(stub, db, learner):
    practice, tutor = stub(check=[check(False, "bin", "Use 'bin'.")])
    turn = await add_open_turn(db, learner)
    await practice.submit_answer(learner, turn.id, "habe")
    for _ in range(WHY_ATTEMPTS):
        await add_call(db, learner, kind="why", turn_id=turn.id, outcome="timeout", complete=False)
    with pytest.raises(WhyLimitReached):
        await practice.ask_why(learner, turn.id)
    assert tutor.calls["why"] == 0


# The chat page


async def test_page_at_the_limit_shows_the_history_and_when_to_continue(chat, db, learner, limits):
    await add_turn(db, learner, result="wrong", checked_by="tutor", correct_answer="bin")
    await add_answers(db, learner, ["correct"])
    r = await chat(limits=limits(questions=2)).http.get("/")
    assert r.status_code == 200
    assert "Antwort 1" in r.text and 'class="answer-form"' not in r.text
    assert "You answered 2 questions today. You can continue at" in r.text
    until = (today() + timedelta(days=1)).isoformat()
    assert f'<time class="local" datetime="{until}">00:00 UTC</time>' in r.text
    assert r.text.count("You can continue at") == 1 and "why?</button>" in r.text  # "why?" works at the limit


async def test_next_at_the_limit_gives_the_stop_message(chat, db, learner, limits):
    await add_answers(db, learner, ["correct"])
    r = await chat(limits=limits(questions=1)).http.post("/next", headers={"HX-Request": "true"})
    assert r.status_code == 200 and "You answered 1 question today." in r.text and "<html" not in r.text


async def test_answer_at_the_cost_limit_is_429_with_the_message(chat, db, learner, limits):
    turn = await add_open_turn(db, learner)
    await add_call(db, learner, tokens=(MILLION, 0))
    c = chat(limits=limits(cost_usd=0.5))
    r = await c.http.post(f"/turns/{turn.id}/answer", data={"answer": "bin"}, headers={"HX-Request": "true"})
    assert r.status_code == 429 and "Practice is paused for today." in r.text and "<html" not in r.text
    assert c.tutor.total_calls == 0


async def test_why_after_the_last_attempt_has_no_button(chat, db, learner, limits):
    turn = await add_open_turn(db, learner)
    c = chat(limits=limits(), check=[check(False, "bin", "Use 'bin'.")])
    await c.http.post(f"/turns/{turn.id}/answer", data={"answer": "habe"})
    for _ in range(WHY_ATTEMPTS):
        await add_call(db, learner, kind="why", turn_id=turn.id, outcome="error", complete=False)
    r = await c.http.post(f"/turns/{turn.id}/why")
    assert r.status_code == 429 and "The tutor cannot explain this now." in r.text and "why?</button>" not in r.text


async def test_why_at_the_cost_limit_has_no_button(chat, db, learner, limits):
    turn = await add_open_turn(db, learner)
    c = chat(limits=limits(cost_usd=0.5), check=[check(False, "bin", "Use 'bin'.")])
    await c.http.post(f"/turns/{turn.id}/answer", data={"answer": "habe"})
    await add_call(db, learner, tokens=(MILLION, 0))
    r = await c.http.post(f"/turns/{turn.id}/why")
    assert r.status_code == 429 and "Practice is paused for today." in r.text and "why?</button>" not in r.text


# Settings


@pytest.mark.parametrize(("questions", "cost"), [("50", "2.5"), (" 1 ", "0.01")])
def test_limit_settings_from_env(monkeypatch, questions, cost):
    monkeypatch.setenv("DAILY_QUESTION_LIMIT", questions)
    monkeypatch.setenv("DAILY_COST_LIMIT_USD", cost)
    settings = Settings.from_env()
    assert settings.daily_question_limit == int(questions) and settings.daily_cost_limit_usd == float(cost)


@pytest.mark.parametrize(
    ("name", "value"),
    [("DAILY_QUESTION_LIMIT", "0"), ("DAILY_QUESTION_LIMIT", "2.5"), ("DAILY_QUESTION_LIMIT", "many")]
    + [("DAILY_COST_LIMIT_USD", "-1"), ("DAILY_COST_LIMIT_USD", "nan"), ("DAILY_COST_LIMIT_USD", "inf")],
)
def test_a_bad_limit_value_stops_the_app(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(SystemExit, match=name):
        Settings.from_env()


def settings(model: str = "anthropic:claude-haiku-5-5", **limits) -> Settings:
    call = CallConfig(model=model)
    return Settings(database_url="", check=call, question=call, why=call, **limits)


def test_the_web_server_needs_both_limits():
    with pytest.raises(SystemExit, match="Not set: DAILY_QUESTION_LIMIT, DAILY_COST_LIMIT_USD"):
        settings().require_limits()
    with pytest.raises(SystemExit, match="Not set: DAILY_COST_LIMIT_USD"):
        settings(daily_question_limit=50).require_limits()
    settings(daily_question_limit=50, daily_cost_limit_usd=1.0).require_limits()


def test_the_web_server_needs_a_price_for_each_model():
    with pytest.raises(SystemExit, match="No price in prices.toml: openai:gpt-x"):
        settings("openai:gpt-x", daily_question_limit=50, daily_cost_limit_usd=1.0).require_limits()
