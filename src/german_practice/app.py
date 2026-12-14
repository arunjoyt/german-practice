"""Build the app from its settings. Each client (the CLI, the evals, the smoke tests) starts here."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from german_practice.config import Settings
from german_practice.db import Database
from german_practice.limits import Limits, NoLimits
from german_practice.llm import LLM
from german_practice.practice import Practice
from german_practice.prompts import Prompts
from german_practice.records import Records
from german_practice.safe import SafePicker
from german_practice.starter import StarterBank
from german_practice.tutor import Tutor


@dataclass(frozen=True)
class App:
    """What a client gets: the learner interface, and read access to the saved records."""

    practice: Practice
    records: Records


@asynccontextmanager
async def open_practice(settings: Settings, *, limits: bool = False) -> AsyncIterator[App]:
    """Load and check everything at start. A bad starter file or prompt stops the app.

    With limits, Practice checks the daily limits (DESIGN-M4b §2.3). Only the web server uses them.
    """
    starters = StarterBank.load(settings.starter_path)
    prompts = Prompts.load(settings.prompts_dir)
    db = Database(settings.database_url)
    daily = Limits.from_settings(settings, db) if limits else NoLimits()
    await db.open()
    try:
        await db.migrate(settings.migrations_dir)
        llm = LLM.from_settings(settings, prompts, db.insert_ai_call)
        practice = Practice(db, starters, Tutor(db, llm), SafePicker(db, starters), daily)
        yield App(practice, Records(db))
    finally:
        await db.close()
