"""Route tests for the visitor, Google sign-in, and log out (DESIGN-M4 §7). A fake Google and a stub tutor."""

from uuid import uuid4

import pytest

from german_practice.llm import QuestionOutput
from german_practice.web.routes import LEARNER_KEY
from tests.conftest import RETENTION_DAYS, add_open_turn, counts, question, session_cookie
from tests.fake_google import CLIENT_ID, OTHER_KEY, FakeGoogle

FRAGMENTS = [
    ("GET", "/history?before_seq=5"),
    ("POST", "/next"),
    ("POST", "/turns/1/answer"),
    ("POST", "/turns/1/give-up"),
]


async def google_learners(db) -> list[tuple]:
    """(learner ID, account ID, turns) of each learner with a Google account."""
    async with db.pool.connection() as conn:
        cur = await conn.execute(
            "select l.id, l.google_sub, (select count(*) from turns t where t.learner_id = l.id)"
            " from learners l where l.google_sub is not null order by l.google_sub"
        )
        return await cur.fetchall()


async def start(c) -> str:
    """Start a sign-in. Returns the Google URL."""
    r = await c.http.get("/signin/google")
    assert r.status_code == 302, r.text
    return r.headers["location"]


async def callback(c) -> str:
    """Start a sign-in. Returns the URL where the fake Google sends the browser back."""
    return c.google.callback_url(await start(c))


async def sign_in(c):
    """Go through the sign-in with the fake Google. Returns the callback response."""
    return await c.http.get(await callback(c))


# The visitor (DESIGN-M4 §2.1)


async def test_visitor_page_goes_to_sign_in(visitor, db):
    c = visitor()
    before = await counts(db)
    r = await c.http.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/signin"
    assert c.tutor.total_calls == 0 and await counts(db) == before


@pytest.mark.parametrize(("method", "path"), FRAGMENTS)
async def test_visitor_fragment_request_says_signed_out(visitor, db, method, path):
    c = visitor()
    before = await counts(db)
    r = await c.http.request(method, path, data={"answer": "x"}, headers={"HX-Request": "true"})
    assert r.status_code == 401 and 'href="/signin"' in r.text and "<!DOCTYPE html>" not in r.text
    assert c.tutor.total_calls == 0 and await counts(db) == before


async def test_session_of_a_learner_that_does_not_exist_is_a_visitor(chat):
    c = chat(learner_id=uuid4())
    r = await c.http.get("/")
    assert r.status_code == 303 and r.headers["location"] == "/signin"
    assert "session=null" in r.headers["set-cookie"]  # the session is empty now, so the server deletes it


@pytest.mark.parametrize(
    "cookie",
    [
        session_cookie({LEARNER_KEY: "LEARNER"}, key="a-different-key"),
        session_cookie({LEARNER_KEY: "LEARNER"})[:-2] + "xx",  # a changed signature
        session_cookie({LEARNER_KEY: "not-a-uuid"}),
    ],
    ids=["other key", "changed", "not a uuid"],
)
async def test_bad_session_is_a_visitor(visitor, learner, cookie):
    c = visitor()
    c.http.cookies.set("session", cookie.replace("LEARNER", str(learner)))
    assert (await c.http.get("/")).status_code == 303


async def test_after_log_out_no_page_shows_the_learner_id(visitor, db):
    c = visitor()
    await sign_in(c)
    [(learner_id, _, _)] = await google_learners(db)
    await c.http.post("/logout")
    for path in ("/signin", "/not-a-page"):
        r = await c.http.get(path)
        assert str(learner_id) not in r.text and "Your ID" not in r.text


# The Sign in page and Google sign-in (DESIGN-M4 §2.2)


async def test_sign_in_page_has_only_the_google_button(visitor):
    r = await visitor().http.get("/signin")
    assert r.status_code == 200 and "Continue with Google" in r.text and 'href="/signin/google"' in r.text
    assert "/logout" not in r.text


def text(html: str) -> str:
    """The HTML with each run of white space as one space."""
    return " ".join(html.split())


PRIVACY_NOTE = (
    "Your answers go to an AI provider, so that the tutor can check them. A tracing service keeps them for"
    f" {RETENTION_DAYS} days, for quality checks. The app asks Google only for an account ID, not for your"
    " name or email."
)


async def test_sign_in_page_shows_the_privacy_note(visitor):
    """DESIGN-M4b §2.4: the note gives the days of the trace retention setting."""
    r = await visitor().http.get("/signin")
    assert r.status_code == 200 and PRIVACY_NOTE in text(r.text)


async def test_sign_in_page_with_an_error_shows_the_privacy_note(visitor):
    r = await visitor(google=FakeGoogle(down=True)).http.get("/signin/google")
    assert r.status_code == 502 and PRIVACY_NOTE in text(r.text)


async def test_sign_in_page_sends_a_learner_to_the_chat(chat):
    r = await chat().http.get("/signin")
    assert r.status_code == 303 and r.headers["location"] == "/"


async def test_start_asks_google_only_for_the_account_id(visitor):
    location = await start(visitor())
    assert location.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "scope=openid&" in location and "email" not in location and "profile" not in location
    assert "code_challenge_method=S256" in location and "nonce=" in location and "state=" in location
    assert "redirect_uri=http%3A%2F%2Ftest%2Fsignin%2Fgoogle%2Fcallback" in location


async def test_first_sign_in_makes_a_learner_with_a_question_from_the_tutor(visitor, db):
    c = visitor(question=[QuestionOutput(question=question(), call_id=uuid4())])
    r = await sign_in(c)
    assert r.status_code == 303 and r.headers["location"] == "/"
    [request] = c.google.token_requests
    assert request["code_verifier"] and request["redirect_uri"] == "http://test/signin/google/callback"
    page = await c.http.get("/")
    assert page.status_code == 200 and "Hallo!" in page.text and "Log out" in page.text
    assert c.tutor.calls["question"] == 1  # SPEC §6.1: the tutor writes the first question
    [(_, account, turns)] = await google_learners(db)
    assert account == "stub-account" and turns == 1


async def test_issuer_without_https_is_accepted(visitor, db):
    c = visitor(google=FakeGoogle(claims={"iss": "accounts.google.com"}))
    assert (await sign_in(c)).status_code == 303
    assert len(await google_learners(db)) == 1


async def test_second_sign_in_opens_the_same_learner(visitor, db):
    first, second = visitor(), visitor()
    await sign_in(first)
    card = (await first.http.get("/")).text
    await sign_in(second)
    assert (await second.http.get("/")).text == card  # the same open card
    assert len(await google_learners(db)) == 1


async def test_two_accounts_see_only_their_own_turns(visitor, db):
    anna, ben = visitor(google=FakeGoogle("anna")), visitor(google=FakeGoogle("ben"))
    await sign_in(anna)
    await sign_in(ben)
    ids = {account: learner_id for learner_id, account, _ in await google_learners(db)}
    turn = await add_open_turn(db, ids["anna"], prompt="Annas Frage ___.")
    assert "Annas Frage" in (await anna.http.get("/")).text
    assert "Annas Frage" not in (await ben.http.get("/")).text
    r = await ben.http.post(f"/turns/{turn.id}/answer", data={"answer": "bin"})
    assert r.status_code == 404 and (await db.get_turn(ids["anna"], turn.id)).is_open


async def test_each_learner_sees_only_their_own_id(visitor, db):
    """DESIGN-M4b §1, item 7: the page shows the learner ID of the session."""
    anna, ben = visitor(google=FakeGoogle("anna")), visitor(google=FakeGoogle("ben"))
    await sign_in(anna)
    await sign_in(ben)
    ids = {account: str(learner_id) for learner_id, account, _ in await google_learners(db)}
    anna_page, ben_page = (await anna.http.get("/")).text, (await ben.http.get("/")).text
    assert ids["anna"] in anna_page and ids["ben"] not in anna_page
    assert ids["ben"] in ben_page and ids["anna"] not in ben_page


# Sign-in that fails (DESIGN-M4 §6)


async def test_google_not_reachable_at_start_shows_try_again(visitor):
    r = await visitor(google=FakeGoogle(down=True)).http.get("/signin/google")
    assert r.status_code == 502 and "Sign-in did not work. Try again." in r.text


async def failed(c, callback: str, db) -> None:
    r = await c.http.get(callback)
    assert r.status_code == 400 and "Sign-in did not work. Try again." in r.text
    assert await google_learners(db) == []
    assert (await c.http.get("/")).status_code == 303  # still a visitor


@pytest.mark.parametrize(
    "change",
    [lambda url: url.replace("state=", "state=x"), lambda url: url.split("&state=")[0]],
    ids=["wrong", "missing"],
)
async def test_callback_with_a_wrong_state_fails(visitor, db, change):
    c = visitor()
    await failed(c, change(await callback(c)), db)
    assert c.google.token_requests == []


async def test_callback_in_a_different_browser_fails(visitor, db):
    """The state is in the session of the browser that started the sign-in."""
    starter, other = visitor(), visitor()
    await failed(other, starter.google.callback_url(await start(starter)), db)


async def test_cancel_at_google_fails(visitor, db):
    c = visitor()
    await start(c)
    await failed(c, "/signin/google/callback?error=access_denied", db)


async def test_token_error_fails(visitor, db):
    c = visitor(google=FakeGoogle(token_status=400))
    await failed(c, await callback(c), db)


@pytest.mark.parametrize(
    "google",
    [
        FakeGoogle(claims={"aud": "a-different-client"}),
        FakeGoogle(claims={"aud": "a-different-client", "azp": CLIENT_ID}),
        FakeGoogle(claims={"iss": "https://evil.example"}),
        FakeGoogle(claims={"exp": 1_000_000}),
        FakeGoogle(claims={"nonce": "a-different-nonce"}),
        FakeGoogle(signing_key=OTHER_KEY),
    ],
    ids=["audience", "audience with azp", "issuer", "expired", "nonce", "signature"],
)
async def test_bad_id_token_fails(visitor, db, google):
    c = visitor(google=google)
    await failed(c, await callback(c), db)


# Log out (DESIGN-M4 §2.3)


async def test_log_out_makes_the_browser_a_visitor(visitor):
    c = visitor()
    await sign_in(c)
    r = await c.http.post("/logout")
    assert r.status_code == 303 and r.headers["location"] == "/signin"
    assert (await c.http.get("/")).status_code == 303
