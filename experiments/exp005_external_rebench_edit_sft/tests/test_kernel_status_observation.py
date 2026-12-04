"""Kaggle's enum-zero status is a queued job, not an unknown or finished job."""

import importlib
from pathlib import Path

import pytest
from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelSessionStatusResponse
from kagglesdk.kernels.types.kernels_enums import KernelWorkerStatus


@pytest.fixture
def observation(monkeypatch):
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "studies/exp005_implementation"))
    return importlib.import_module("inspect_output_inventory")


def test_kernel_status_observation_preserves_sdk_default_queued(observation):
    response = ApiGetKernelSessionStatusResponse()
    assert response.to_dict() == {}
    assert observation.session_status(response) == {"status": "QUEUED"}


@pytest.mark.parametrize("status", list(KernelWorkerStatus))
def test_kernel_status_observation_preserves_explicit_status(observation, status):
    response = ApiGetKernelSessionStatusResponse()
    response.status = status
    assert observation.session_status(response)["status"] == status.name


def test_kernel_status_observation_does_not_guess_missing_status(observation):
    class Missing:
        def to_dict(self):
            return {"failureMessage": "Unavailable"}

    assert observation.session_status(Missing()) == {"failureMessage": "Unavailable"}
