"""The routes of the chat page (DESIGN-M3 §2.3). Each route calls one Practice method and returns HTML.

Only the page route returns a full page. The other routes return a fragment that htmx puts into the chat.
The templates get only QuestionCard, Feedback, WhyResult, and HistoryTurn,
so an open turn never shows its accepted answers.
NotFound, Rejected, framework errors, and unexpected errors become a short message (§2.7): see ERRORS.
At a daily limit, the chat shows when the learner can continue (DESIGN-M4b §2.3).
A request with no valid sign-in session is from a visitor and goes to the Sign in page (DESIGN-M4 §2.1).
"""

from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from markupsafe import Markup
from starlette.exceptions import HTTPException as StarletteHTTPException

from german_practice.limits import LimitReached, WhyLimitReached
from german_practice.practice import (
    HISTORY_PAGE,
    MAX_ANSWER,
    MAX_FREE_WRITE,
    LearnerNotFound,
    NotFound,
    Practice,
    Rejected,
    TutorUnavailable,
)

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")  # escapes all text (§2.8)
templates.env.trim_blocks = True
templates.env.lstrip_blocks = True
templates.env.globals.update(MAX_ANSWER=MAX_ANSWER, MAX_FREE_WRITE=MAX_FREE_WRITE, HISTORY_PAGE=HISTORY_PAGE)
router = APIRouter()
LEARNER_KEY = "learner"  # the learner ID in the session
SIGNED_OUT = Markup('You are signed out. <a href="/signin">Sign in</a>')


class Visitor(Exception):
    """The request has no valid sign-in session. It never reaches Practice (SPEC §9)."""


def current_practice(request: Request) -> Practice:
    return request.app.state.practice


PracticeDep = Annotated[Practice, Depends(current_practice)]


async def current_learner(request: Request, practice: PracticeDep) -> UUID:
    """The learner of the sign-in session (DESIGN-M4 §2.1). A cookie whose learner does not exist is a visitor."""
    learner = session_learner(request)
    if learner is None or not await practice.learner_exists(learner):
        raise Visitor
    return learner


def session_learner(request: Request) -> UUID | None:
    """The learner ID in the session cookie (ADR 0013). SessionMiddleware checks the signature and the age."""
    try:
        return UUID(request.session.get(LEARNER_KEY, ""))
    except (TypeError, ValueError):
        return None


LearnerDep = Annotated[UUID, Depends(current_learner)]
# The header shows the learner ID of the session only, never an ID from the URL (DESIGN-M4b §1, item 7).
templates.env.globals["session_learner"] = session_learner


@router.get("/", response_class=HTMLResponse)
async def chat_page(request: Request, practice: PracticeDep, learner: LearnerDep):
    history = await practice.get_history(learner)
    try:
        card = await practice.open_app(learner)
    except LimitReached as limit:
        return templates.TemplateResponse(request, "page.html", {"stop": limit, "history": history})
    return templates.TemplateResponse(request, "page.html", {"card": card, "history": history})


@router.get("/health", response_class=PlainTextResponse)
async def health(practice: PracticeDep):
    """The health check route of the host (DESIGN-M4b §2.1). No sign-in. It never calls the tutor."""
    if await practice.database_ok():
        return PlainTextResponse("ok")
    return PlainTextResponse("database not available", 503)


@router.get("/history", response_class=HTMLResponse)
async def older_turns(
    request: Request, practice: PracticeDep, learner: LearnerDep, before_seq: Annotated[int, Query(ge=1)]
):
    """The answered turns before the oldest turn on the page (SPEC §8)."""
    history = await practice.get_history(learner, before_seq)
    return templates.TemplateResponse(request, "_history.html", {"history": history})


@router.post("/turns/{turn_id}/answer", response_class=HTMLResponse)
async def send_answer(
    request: Request, practice: PracticeDep, learner: LearnerDep, turn_id: int, answer: Annotated[str, Form()] = ""
):
    feedback = await practice.submit_answer(learner, turn_id, answer)
    return templates.TemplateResponse(request, "_answered.html", {"fb": feedback})


@router.post("/turns/{turn_id}/give-up", response_class=HTMLResponse)
async def give_up(request: Request, practice: PracticeDep, learner: LearnerDep, turn_id: int):
    feedback = await practice.give_up(learner, turn_id)
    return templates.TemplateResponse(request, "_answered.html", {"fb": feedback})


@router.post("/next", response_class=HTMLResponse)
async def next_card(request: Request, practice: PracticeDep, learner: LearnerDep):
    try:
        card = await practice.next_question(learner)
    except LimitReached as limit:
        return templates.TemplateResponse(request, "_stop.html", {"limit": limit})
    return templates.TemplateResponse(request, "_card.html", {"card": card})


@router.post("/turns/{turn_id}/why", response_class=HTMLResponse)
async def ask_why(request: Request, practice: PracticeDep, learner: LearnerDep, turn_id: int):
    """The reason below its feedback. The open card stays open (SPEC §6.3)."""
    try:
        why = await practice.ask_why(learner, turn_id)
    except TutorUnavailable:
        context = {"turn_id": turn_id, "error": "The tutor could not answer now. Try again."}
        return templates.TemplateResponse(request, "_why.html", context, 503)
    except WhyLimitReached:
        context = {"turn_id": turn_id, "error": "The tutor cannot explain this now.", "stopped": True}
        return templates.TemplateResponse(request, "_why.html", context, 429)
    except LimitReached as limit:
        return templates.TemplateResponse(request, "_why.html", {"turn_id": turn_id, "limit": limit}, 429)
    return templates.TemplateResponse(request, "_why.html", {"turn_id": turn_id, "why": why})


async def visitor(request: Request, exc: Exception) -> Response:
    """Send a visitor to the Sign in page, and take a learner that does not exist out of the session.

    LearnerNotFound comes here too: the learner of the session no longer exists.
    htmx 4 has no redirect header, so an htmx request gets a message with a link.
    """
    if is_htmx(request):
        response: Response = HTMLResponse(render_message(SIGNED_OUT), 401)
    else:
        response = RedirectResponse("/signin", 303)
    request.session.pop(LEARNER_KEY, None)
    return response


async def not_found(request: Request, exc: Exception) -> HTMLResponse:
    return message(request, "This question is not available. Reload the page.", 404)


async def rejected(request: Request, exc: Exception) -> HTMLResponse:
    text = str(exc)
    return message(request, f"{text[:1].upper()}{text[1:]}.", 400)


async def limit_reached(request: Request, exc: Exception) -> HTMLResponse:
    """An answer or "I don't know" at a daily limit. The message goes below the answer form."""
    if is_htmx(request):
        return templates.TemplateResponse(request, "_limit.html", {"limit": exc}, 429)
    return templates.TemplateResponse(request, "page.html", {"stop": exc}, 429)


async def framework_error(request: Request, exc: Exception) -> HTMLResponse:
    """A framework error, for example a turn id that is not a number, or an unknown path."""
    status = exc.status_code if isinstance(exc, StarletteHTTPException) else 422
    return message(request, "This request is not valid. Reload the page.", status)


async def server_error(request: Request, exc: Exception) -> HTMLResponse:
    """An error that the code does not expect. The page keeps its content and shows the "try again" message.

    No log here: Starlette raises the error again after this handler, and uvicorn logs it.
    """
    response = message(request, "Something went wrong.", 500)
    response.headers["HX-Reswap"] = "none"
    return response


def message(request: Request, text: str, status: int) -> HTMLResponse:
    """A short message: a fragment for htmx, or the full page when the browser loads the URL itself."""
    if is_htmx(request):
        return HTMLResponse(render_message(text), status)
    return templates.TemplateResponse(request, "page.html", {"card": None, "message": text}, status)


def render_message(text: str) -> str:
    return templates.get_template("_message.html").render(message=text)


def is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


ERRORS = {
    Visitor: visitor,
    LearnerNotFound: visitor,
    NotFound: not_found,
    Rejected: rejected,
    LimitReached: limit_reached,
    RequestValidationError: framework_error,
    StarletteHTTPException: framework_error,
    Exception: server_error,
}
