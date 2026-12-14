"""Tests of what a host needs from the app (DESIGN-M4b §2.1, §2.2): the health check route and the HTTPS cookie."""

from contextlib import AsyncExitStack

import pytest

from german_practice.config import Settings
from german_practice.db import Database
from german_practice.web.server import cookie_warning
from tests.conftest import settings


async def test_health_says_ok(visitor, db):
    c = visitor()
    r = await c.http.get("/health")
    assert r.status_code == 200 and r.text == "ok"
    assert c.tutor.total_calls == 0


async def test_health_fails_when_the_database_does_not_answer(visitor, monkeypatch):
    async def no_answer(self) -> bool:
        return False

    monkeypatch.setattr(Database, "ping", no_answer)
    r = await visitor().http.get("/health")
    assert r.status_code == 503 and r.text == "database not available"


async def test_ping_is_false_when_the_database_is_not_there():
    missing = Database("postgresql://german:german@127.0.0.1:1/german_practice_test?connect_timeout=1")
    await missing.pool.open(wait=False)
    try:
        assert await missing.ping(timeout=0.5) is False
    finally:
        await missing.close()


async def test_ping_is_false_when_no_pool_connection_is_free(db):
    async with AsyncExitStack() as stack:
        for _ in range(db.pool.max_size):
            await stack.enter_async_context(db.pool.connection())
        assert await db.ping(timeout=0.5) is False


@pytest.mark.parametrize("secure", [True, False])
async def test_secure_cookie_setting(visitor, secure):
    r = await visitor(secure_cookie=secure).http.get("/signin/google")
    assert r.status_code == 302
    assert ("; secure" in r.headers["set-cookie"].lower()) is secure


@pytest.mark.parametrize(("value", "expected"), [(None, False), ("true", True), ("TRUE", True), ("false", False)])
def test_secure_cookie_from_env(monkeypatch, value, expected):
    if value is None:
        monkeypatch.delenv("SECURE_COOKIE", raising=False)
    else:
        monkeypatch.setenv("SECURE_COOKIE", value)
    assert Settings.from_env().secure_cookie is expected


def test_secure_cookie_with_a_bad_value_stops_the_app(monkeypatch):
    monkeypatch.setenv("SECURE_COOKIE", "yes")
    with pytest.raises(SystemExit, match="SECURE_COOKIE must be true or false"):
        Settings.from_env()


@pytest.mark.parametrize("value", ["14", " 30 "])
def test_trace_retention_days_from_env(monkeypatch, value):
    monkeypatch.setenv("TRACE_RETENTION_DAYS", value)
    assert Settings.from_env().trace_retention_days == int(value)


@pytest.mark.parametrize("value", ["0", "14.5", "two weeks"])
def test_a_bad_trace_retention_value_stops_the_app(monkeypatch, value):
    monkeypatch.setenv("TRACE_RETENTION_DAYS", value)
    with pytest.raises(SystemExit, match="TRACE_RETENTION_DAYS"):
        Settings.from_env()


def test_the_web_server_needs_the_trace_retention_days():
    """DESIGN-M4b §2.4: the privacy note needs the days. The repository holds no value."""
    with pytest.raises(SystemExit, match="Not set: TRACE_RETENTION_DAYS"):
        settings().require_retention()
    assert settings(trace_retention_days=14).require_retention() == 14


ALL_ADDRESSES = "0.0.0.0"  # noqa: S104 - a test value, the test binds to nothing


@pytest.mark.parametrize(
    ("host", "secure", "warns"),
    [
        ("127.0.0.1", False, False),
        ("::1", False, False),
        ("localhost", False, False),
        (ALL_ADDRESSES, True, False),
        (ALL_ADDRESSES, False, True),
        ("example.org", False, True),
    ],
)
def test_cookie_warning(host, secure, warns):
    assert (cookie_warning(host, secure) is not None) is warns
