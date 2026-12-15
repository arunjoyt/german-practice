"""The container image starts with settings from the environment only (DESIGN-M4b §6, §7 item 1).

The test builds the image and runs it with the test database. The build takes minutes, so the tests run only
when CONTAINER_TESTS=1 is set. They skip if Docker or the test database is not available. If CONTAINER_IMAGE
names an image, the tests use that image and do not build one: the release workflow tests the image that it
publishes (ADR 0015). With CONTAINER_IMAGE set, the tests fail instead of skip, so the release cannot pass
without a check.
"""

import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Iterator

import psycopg
import pytest

from german_practice.config import ROOT
from german_practice.web.server import HOST
from tests.conftest import SESSION_KEY, TEST_DB, skip_unless_release

pytestmark = pytest.mark.skipif(os.environ.get("CONTAINER_TESTS") != "1", reason="needs CONTAINER_TESTS=1")

IMAGE = "german-practice:test"
START_SECONDS = 60
SETTINGS = {
    "ANTHROPIC_API_KEY": "not-a-real-key",
    "GOOGLE_CLIENT_ID": "test-client",
    "GOOGLE_CLIENT_SECRET": "not-a-real-secret",
    "SESSION_KEY": SESSION_KEY,
    "SECURE_COOKIE": "true",
    "LANGSMITH_TRACING": "false",
    "DAILY_QUESTION_LIMIT": "50",
    "DAILY_COST_LIMIT_USD": "1",
    "TRACE_RETENTION_DAYS": "14",
}


def docker(*args: str, timeout: float = 60) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, check=False)


@pytest.fixture(scope="module")
def image() -> str:
    if shutil.which("docker") is None or docker("info").returncode != 0:
        skip_unless_release("docker not available")
    if given := os.environ.get("CONTAINER_IMAGE"):
        return given
    build = docker("build", "-t", IMAGE, str(ROOT), timeout=900)
    assert build.returncode == 0, build.stderr[-3000:]
    return IMAGE


def container_db_url() -> str:
    """The test database as the container sees it: the host of the test run is host.docker.internal."""
    info = psycopg.conninfo.conninfo_to_dict(TEST_DB)
    if info.get("host") in (None, "", "127.0.0.1", "localhost"):
        info["host"] = "host.docker.internal"
    return psycopg.conninfo.make_conninfo(**info)


def run(image: str, settings: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    """docker run with the settings and the test database."""
    command = ["run", "--add-host=host.docker.internal:host-gateway"]
    for name, value in (settings | {"DATABASE_URL": container_db_url()}).items():
        command += ["-e", f"{name}={value}"]
    return docker(*command, *args, image)


@pytest.fixture
def container(image, _schema) -> Iterator[str]:
    """A running container on a free port of 127.0.0.1. Yields the base URL."""
    started = run(image, SETTINGS, "-d", "-p", f"{HOST}::8000")
    assert started.returncode == 0, started.stderr
    container_id = started.stdout.strip()
    try:
        port = docker("port", container_id, "8000/tcp").stdout.split(":")[-1].strip()
        yield f"http://{HOST}:{port}"
    finally:
        print(docker("logs", container_id).stderr[-3000:])  # pytest shows it when the test fails
        docker("rm", "-f", container_id)


def wait_for_health(base_url: str) -> tuple[int, str]:
    deadline = time.monotonic() + START_SECONDS
    while True:
        try:
            with urllib.request.urlopen(f"{base_url}/health", timeout=2) as r:  # noqa: S310 - a fixed local URL
                return r.status, r.read().decode()
        except (urllib.error.URLError, ConnectionError):
            if time.monotonic() > deadline:
                raise
            time.sleep(0.2)


def test_container_starts_and_health_answers(container):
    assert wait_for_health(container) == (200, "ok")


def test_container_stops_when_a_setting_is_not_set(image):
    settings = {name: value for name, value in SETTINGS.items() if name != "SESSION_KEY"}
    stopped = run(image, settings, "--rm")
    assert stopped.returncode != 0 and "Not set: SESSION_KEY" in stopped.stderr
