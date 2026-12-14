"""The Sign in page, Google sign-in, and log out (DESIGN-M4 §2.2, §2.3).

These routes are for visitors. They never call the tutor. Only a sign-in that Google confirms writes to the
database: it makes the learner of a new Google account.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.responses import Response

from german_practice.web.google import GoogleSignIn, SignInFailed
from german_practice.web.routes import LEARNER_KEY, PracticeDep, session_learner, templates

log = logging.getLogger(__name__)
FAILED = "Sign-in did not work. Try again."
router = APIRouter()


def current_google(request: Request) -> GoogleSignIn:
    return request.app.state.google


GoogleDep = Annotated[GoogleSignIn, Depends(current_google)]


@router.get("/signin", response_class=HTMLResponse)
async def signin_page(request: Request):
    if session_learner(request):
        return RedirectResponse("/", 303)
    return signin(request)


@router.get("/signin/google")
async def start_google(request: Request, google: GoogleDep) -> Response:
    """Send the browser to Google. Authlib keeps the state of this sign-in in the session."""
    try:
        return await google.redirect(request, callback_url(request))
    except SignInFailed as e:
        log.warning("Google sign-in did not start: %s", e)
        return signin(request, FAILED, 502)


@router.get("/signin/google/callback", name="google_callback")
async def google_callback(request: Request, practice: PracticeDep, google: GoogleDep) -> Response:
    """Google sends the browser back here with a code, or with an error when the visitor cancels."""
    try:
        account = await google.account_id(request)
    except SignInFailed as e:
        log.warning("Google sign-in failed: %s", e)
        return signin(request, FAILED, 400)
    request.session.clear()  # also the sign-in state of other tabs
    request.session[LEARNER_KEY] = str(await practice.google_learner(account))
    return RedirectResponse("/", 303)


@router.post("/logout")
async def log_out(request: Request) -> Response:
    request.session.clear()
    return RedirectResponse("/signin", 303)


def callback_url(request: Request) -> str:
    """The redirect URI. It must match the one in the Google client exactly (docs/RUNBOOK.md)."""
    return str(request.url_for("google_callback"))


def signin(request: Request, error: str | None = None, status: int = 200) -> HTMLResponse:
    """The Sign in page with the privacy note (DESIGN-M4b §2.4), and an error if a sign-in failed."""
    days = request.app.state.trace_retention_days
    return templates.TemplateResponse(request, "signin.html", {"error": error, "retention_days": days}, status)
