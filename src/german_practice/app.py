"""Build the app from its settings. Each client (the CLI, the evals, the smoke tests) starts here."""

from contextlib import asynccontextmanager

from german_practice.config import Settings
from german_practice.db import Database
from german_practice.llm import LLM
from german_practice.practice import Practice
from german_practice.prompts import Prompts
from german_practice.starter import StarterBank
from german_practice.tutor import Tutor


@asynccontextmanager
async def open_practice(settings: Settings):
    """Load and check everything at start. A bad starter file or prompt stops the app."""
    starters = StarterBank.load(settings.starter_path)
    prompts = Prompts.load(settings.prompts_dir)
    db = Database(settings.database_url)
    await db.open()
    try:
        await db.migrate(settings.migrations_dir)
        llm = LLM.from_settings(settings, prompts, db.insert_ai_call)
        yield Practice(db, starters, Tutor(db, llm)), db
    finally:
        await db.close()
