"""Build and start the web server (DESIGN-M3 §2.1). It listens on 127.0.0.1 only (§2.8)."""

import argparse
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from german_practice.app import open_practice
from german_practice.config import Settings
from german_practice.web import signin
from german_practice.web.google import GoogleSignIn
from german_practice.web.routes import ERRORS, router

HOST = "127.0.0.1"
STATIC = Path(__file__).parent / "static"
SESSION_DAYS = 30


def create_app(settings: Settings) -> FastAPI:
    """The app with its real Practice and real Google sign-in (DESIGN-M4 §2)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with open_practice(settings) as core:
            app.state.practice = core.practice
            app.state.google = GoogleSignIn(settings.google_client_id, settings.google_client_secret)
            yield

    return build_app(settings.session_key, lifespan)


def build_app(session_key: str, lifespan=None) -> FastAPI:
    """The routes, the session cookie, and the static files. The caller puts `practice` and `google` in app.state.

    The session is a signed cookie with no server record (ADR 0013). It holds the learner ID and, during a
    sign-in, the Authlib state. "Lax" sends it when Google sends the browser back, but not with a POST from
    another site. No "secure" flag: the app runs on http://127.0.0.1 only (DESIGN-M4 §1).
    """
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(
        SessionMiddleware,
        secret_key=session_key,
        session_cookie="session",
        max_age=SESSION_DAYS * 86400,
        same_site="lax",
        https_only=False,
    )
    app.include_router(router)
    app.include_router(signin.router)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    for error, handler in ERRORS.items():
        app.add_exception_handler(error, handler)
    return app


def run() -> None:
    parser = argparse.ArgumentParser(description="Start the chat page on this computer.")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    settings = Settings.from_env()
    settings.require_keys()
    settings.require_sign_in()
    uvicorn.run(create_app(settings), host=HOST, port=args.port)
