"""The one-shot continuation must never turn a failed/uncertain push into a retry."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def continuation(monkeypatch):
    directory = ROOT / "studies/exp005_implementation"
    monkeypatch.syspath_prepend(str(directory))
    spec = importlib.util.spec_from_file_location(
        "repair_continuation_test", directory / "continue_environment_repair.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "jobs",
    [
        {},
        {"env_prepare": {"phase": "failed"}},
        {"env_prepare": {"phase": "dispatching"}},
        {"env_prepare": {"phase": "verified"}, "env_verify": {"phase": "failed"}},
        {"env_prepare": {"phase": "verified"}, "env_verify": {"phase": "dispatching"}},
    ],
)
def test_failed_or_uncertain_state_never_dispatches(continuation, jobs):
    with pytest.raises(RuntimeError):
        continuation.next_action({"jobs": jobs})


def test_saved_preparation_is_required_and_verification_launches_only_once(continuation):
    state = {"jobs": {"env_prepare": {"phase": "running"}}}
    assert continuation.next_action(state) == ("observe", "env_prepare")
    state["jobs"]["env_prepare"]["phase"] = "verified"
    assert continuation.next_action(state) == ("launch", "env_verify")
    state["jobs"]["env_verify"] = {"phase": "running"}
    assert continuation.next_action(state) == ("observe", "env_verify")
    state["jobs"]["env_verify"]["phase"] = "verified"
    assert continuation.next_action(state) is None


def test_compatibility_run_never_reuses_original_jobs_or_retries_failure(continuation, monkeypatch):
    repair = continuation.repair
    original_state = repair.STATE
    for name in ("KINDS", "STATE", "PLAN_KEY", "VALIDATION_KEY", "EVIDENCE_KEY", "AUTHORIZATION"):
        monkeypatch.setattr(repair, name, getattr(repair, name))
    continuation.configure_compatibility()
    assert repair.STATE != original_state
    assert "compatibility" in continuation.LOCK.name
    old = {"jobs": {"env_prepare": {"phase": "verified"}, "env_verify": {"phase": "verified"}}}
    with pytest.raises(RuntimeError, match="absent"):
        continuation.next_action(old)
    state = {"jobs": {"env_compat_prepare": {"phase": "verified"}}}
    assert continuation.next_action(state) == ("launch", "env_compat_verify")
    for phase in ("dispatching", "failed"):
        state["jobs"]["env_compat_verify"] = {"phase": phase}
        with pytest.raises(RuntimeError, match="no automatic retry"):
            continuation.next_action(state)
    state["jobs"]["env_compat_verify"] = {"phase": "verified"}
    assert continuation.next_action(state) is None
