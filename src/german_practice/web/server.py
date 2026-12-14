"""Build and start the web server (DESIGN-M3 §2.1).

On a developer computer, it listens on 127.0.0.1 only (DESIGN-M3 §2.8). In the container, it listens on all
addresses of the container, and a reverse proxy of the host gives HTTPS in front of it (DESIGN-M4b §2.1).
"""

import argparse
import ipaddress
import sys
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
        async with open_practice(settings, limits=True) as core:
            app.state.practice = core.practice
            app.state.google = GoogleSignIn(settings.google_client_id, settings.google_client_secret)
            yield

    return build_app(
        settings.session_key,
        lifespan,
        secure_cookie=settings.secure_cookie,
        trace_retention_days=settings.require_retention(),
    )


def build_app(session_key: str, lifespan=None, *, trace_retention_days: int, secure_cookie: bool = False) -> FastAPI:
    """The routes, the session cookie, and the static files. The caller puts `practice` and `google` in app.state.

    The Sign in page shows trace_retention_days in the privacy note (DESIGN-M4b §2.4).

    The session is a signed cookie with no server record (ADR 0013). It holds the learner ID and, during a
    sign-in, the Authlib state. "Lax" sends it when Google sends the browser back, but not with a POST from
    another site. With secure_cookie, the browser sends the cookie over HTTPS only (DESIGN-M4b §2.2). On
    http://127.0.0.1 the cookie has no "secure" flag (DESIGN-M4 §1).
    """
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.trace_retention_days = trace_retention_days
    app.add_middleware(
        SessionMiddleware,
        secret_key=session_key,
        session_cookie="session",
        max_age=SESSION_DAYS * 86400,
        same_site="lax",
        https_only=secure_cookie,
    )
    app.include_router(router)
    app.include_router(signin.router)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    for error, handler in ERRORS.items():
        app.add_exception_handler(error, handler)
    return app


def run() -> None:
    parser = argparse.ArgumentParser(description="Start the chat page.")
    parser.add_argument("--host", default=HOST, help="the address to listen on (the container uses 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    settings = Settings.from_env()
    settings.require_keys()
    settings.require_sign_in()
    settings.require_limits()
    settings.require_retention()
    if warning := cookie_warning(args.host, settings.secure_cookie):
        print(warning, file=sys.stderr)
    # uvicorn reads FORWARDED_ALLOW_IPS: the proxies whose X-Forwarded-Proto and X-Forwarded-For it trusts.
    uvicorn.run(create_app(settings), host=args.host, port=args.port)


def cookie_warning(host: str, secure_cookie: bool) -> str | None:
    """A warning when the server listens on more than this computer and the cookie can go over plain HTTP."""
    if secure_cookie or host == "localhost":
        return None
    try:
        if ipaddress.ip_address(host).is_loopback:
            return None
    except ValueError:
        pass  # a host name: it can be reached from other computers
    return (
        f"Warning: the server listens on {host}, but SECURE_COOKIE is not true. The browser can send the "
        'sign-in cookie over plain HTTP. Behind HTTPS, set SECURE_COOKIE=true. See docs/RUNBOOK.md, "Deploy".'
    )
