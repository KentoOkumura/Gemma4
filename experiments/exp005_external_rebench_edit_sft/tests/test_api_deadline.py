"""A hung read cannot stall all workers or consume retry authorization."""

import copy
import importlib
import signal
import time
from pathlib import Path

import pytest


@pytest.fixture
def api_deadline(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return importlib.import_module("api_deadline")


def test_hung_sdk_read_is_bounded_even_with_exception_retry(api_deadline):
    previous = signal.getsignal(signal.SIGALRM)

    def hung():
        try:
            time.sleep(10)
        except Exception:
            pytest.fail("SDK retry swallowed the deadline")

    started = time.monotonic()
    with pytest.raises(TimeoutError):
        api_deadline.read_with_deadline(hung, 0.05)
    assert time.monotonic() - started < 2
    assert signal.getsignal(signal.SIGALRM) == previous
    assert signal.getitimer(signal.ITIMER_REAL) == (0, 0)
    assert api_deadline.read_with_deadline(lambda: 123, 1) == 123


def test_exception_restores_alarm(api_deadline):
    previous = signal.getsignal(signal.SIGALRM)
    with pytest.raises(ValueError):
        api_deadline.read_with_deadline(lambda: int("invalid"), 1)
    assert signal.getsignal(signal.SIGALRM) == previous
    assert signal.getitimer(signal.ITIMER_REAL) == (0, 0)


@pytest.mark.parametrize("seconds", [0, -1, float("inf"), float("nan")])
def test_invalid_deadline_refused(api_deadline, seconds):
    with pytest.raises(ValueError):
        api_deadline.read_with_deadline(lambda: pytest.fail("called"), seconds)


def test_existing_timer_preserved(api_deadline):
    signal.setitimer(signal.ITIMER_REAL, 10)
    try:
        with pytest.raises(RuntimeError, match="existing timer"):
            api_deadline.read_with_deadline(lambda: None, 1)
        assert signal.getitimer(signal.ITIMER_REAL)[0] > 9
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def test_failed_read_retains_authorization_and_next_worker_can_be_checked(monkeypatch):
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "studies/exp005_implementation"))
    retries = importlib.import_module("run_partition_retries_20261023")
    records = []
    monkeypatch.setattr(
        retries.repair.execution, "save", lambda p, state: records.append(copy.deepcopy(state))
    )
    state = {
        "read_timeout_seconds": 0.05,
        "jobs": {
            kind: {"kernel": kind, "push_attempted": False, "phase": "waiting_for_source_end"}
            for kind in ("one", "two")
        },
    }
    jobs = copy.deepcopy(state["jobs"])
    with pytest.raises(TimeoutError):
        retries.observe(state, "one", "source_status", lambda: time.sleep(10))
    assert records[0]["active_read"]["kind"] == "one"
    assert state["last_read"]["outcome"] == "TimeoutError" and state["active_read"] is None
    assert retries.observe(state, "two", "source_status", lambda: "RUNNING") == "RUNNING"
    assert state["jobs"] == jobs
