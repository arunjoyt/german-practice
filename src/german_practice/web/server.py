"""Build and start the web server (DESIGN-M3 §2.1). It listens on 127.0.0.1 only (§2.8)."""

import argparse
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from german_practice.app import open_practice
from german_practice.config import Settings
from german_practice.web.routes import ERRORS, router

HOST = "127.0.0.1"
STATIC = Path(__file__).parent / "static"


def create_app(settings: Settings) -> FastAPI:
    """The app with its real Practice. At start, it makes the test learner if it does not exist (§2.2)."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with open_practice(settings) as core:
            await core.practice.create_learner(settings.test_learner_id)
            app.state.practice = core.practice
            app.state.learner_id = settings.test_learner_id
            yield

    return build_app(lifespan)


def build_app(lifespan=None) -> FastAPI:
    """The routes and the static files. The caller puts `practice` and `learner_id` in app.state."""
    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.include_router(router)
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
    uvicorn.run(create_app(settings), host=HOST, port=args.port)
