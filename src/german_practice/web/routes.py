"""The routes of the chat page (DESIGN-M3 §2.3). Each route calls one Practice method and returns HTML.

Only the page route returns a full page. The other routes return a fragment that htmx puts into the chat.
The templates get only QuestionCard, Feedback, WhyResult, and HistoryTurn,
so an open turn never shows its accepted answers.
NotFound, Rejected, framework errors, and unexpected errors become a short message (§2.7): see ERRORS.
"""

from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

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


def current_learner(request: Request) -> UUID:
    """The learner of a request. M3 has one test learner. M4 replaces only this function (§2.2)."""
    return request.app.state.learner_id


def current_practice(request: Request) -> Practice:
    return request.app.state.practice


LearnerDep = Annotated[UUID, Depends(current_learner)]
PracticeDep = Annotated[Practice, Depends(current_practice)]


@router.get("/", response_class=HTMLResponse)
async def chat_page(request: Request, practice: PracticeDep, learner: LearnerDep):
    card = await practice.open_app(learner)
    history = await practice.get_history(learner)
    return templates.TemplateResponse(request, "page.html", {"card": card, "history": history})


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
    card = await practice.next_question(learner)
    return templates.TemplateResponse(request, "_card.html", {"card": card})


@router.post("/turns/{turn_id}/why", response_class=HTMLResponse)
async def ask_why(request: Request, practice: PracticeDep, learner: LearnerDep, turn_id: int):
    """The reason below its feedback. The open card stays open (SPEC §6.3)."""
    try:
        why = await practice.ask_why(learner, turn_id)
    except TutorUnavailable:
        context = {"turn_id": turn_id, "error": "The tutor could not answer now. Try again."}
        return templates.TemplateResponse(request, "_why.html", context, 503)
    return templates.TemplateResponse(request, "_why.html", {"turn_id": turn_id, "why": why})


async def learner_not_found(request: Request, exc: Exception) -> HTMLResponse:
    # The server makes the test learner at start, so a reload does not help.
    return message(request, "The test learner is not in the database. Restart the server.", 404)


async def not_found(request: Request, exc: Exception) -> HTMLResponse:
    return message(request, "This question is not available. Reload the page.", 404)


async def rejected(request: Request, exc: Exception) -> HTMLResponse:
    text = str(exc)
    return message(request, f"{text[:1].upper()}{text[1:]}.", 400)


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
    if request.headers.get("HX-Request") == "true":
        return HTMLResponse(templates.get_template("_message.html").render(message=text), status)
    return templates.TemplateResponse(request, "page.html", {"card": None, "message": text}, status)


ERRORS = {
    LearnerNotFound: learner_not_found,
    NotFound: not_found,
    Rejected: rejected,
    RequestValidationError: framework_error,
    StarletteHTTPException: framework_error,
    Exception: server_error,
}
