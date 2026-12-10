"""Append one line to test-runs.jsonl after each pytest run.

The line tells a later reader (a person or an AI agent) which commit was tested,
if the working tree had changes, which tests were selected, the result,
and which tests were skipped, for example the smoke tests without an API key.
"""

import json
import subprocess
from datetime import UTC, datetime

import pytest

from german_practice.config import ROOT

LOG = ROOT / "test-runs.jsonl"
COUNTED = ("passed", "failed", "error", "skipped", "xfailed", "xpassed", "deselected")


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    reporter = session.config.pluginmanager.get_plugin("terminalreporter")
    stats = reporter.stats if reporter else {}
    status = _git("status", "--porcelain")
    entry = {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "commit": _git("rev-parse", "HEAD"),
        "dirty": None if status is None else bool(status),
        "args": session.config.invocation_params.args,
        "exit_status": int(exitstatus),
        "counts": {name: len(stats.get(name, [])) for name in COUNTED},
        "failed": [report.nodeid for report in stats.get("failed", []) + stats.get("error", [])],
        "skipped": [{"test": report.nodeid, "reason": _skip_reason(report)} for report in stats.get("skipped", [])],
    }
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def _skip_reason(report: pytest.TestReport) -> str:
    # A skip report keeps (path, line, "Skipped: <reason>") in longrepr.
    longrepr = report.longrepr
    reason = longrepr[2] if isinstance(longrepr, tuple) else str(longrepr)
    return reason.removeprefix("Skipped: ")


def _git(*args: str) -> str | None:
    try:
        result = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()
