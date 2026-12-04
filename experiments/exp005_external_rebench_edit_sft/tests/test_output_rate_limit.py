from __future__ import annotations

import importlib
from contextlib import nullcontext
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
import yaml

EXPERIMENT = Path(__file__).resolve().parents[1]


def setup(monkeypatch):
    monkeypatch.syspath_prepend(str(EXPERIMENT))
    module = importlib.import_module("kaggle_outputs")
    policy = yaml.safe_load((EXPERIMENT / "config.yaml").read_text())["runtime"][
        "kaggle_output_listing"
    ]
    sleeps = []
    monkeypatch.setattr(module.time, "sleep", sleeps.append)
    return module, policy, sleeps


def http_error(status, retry_after=None):
    response = requests.Response()
    response.status_code = status
    if retry_after is not None:
        response.headers["Retry-After"] = retry_after
    return requests.HTTPError("API response", response=response)


def test_output_listing_retries_same_page_and_downloads_only_selected(tmp_path, monkeypatch):
    module, policy, sleeps = setup(monkeypatch)
    kaggle_api = importlib.import_module("kaggle.api.kaggle_api_extended")
    names = ["artifacts/checkpoint/input_manifest.json", "artifacts/checkpoint/verification.json"]
    pages, urls = [], []

    def listing(request):
        pages.append((request.page_token, request.version_label))
        if len(pages) == 2:
            raise http_error(429, "120")
        index = 0 if not request.page_token else 1
        return SimpleNamespace(
            files=[
                SimpleNamespace(file_name="artifacts/large.whl", url="large"),
                SimpleNamespace(file_name=names[index], url=names[index]),
            ],
            next_page_token="page2" if index == 0 else None,
        )

    def paging(request, size, token):
        request.page_token = token

    service = SimpleNamespace(list_kernel_session_output=listing)
    client = SimpleNamespace(kernels=SimpleNamespace(kernels_api_client=service))
    api = SimpleNamespace(
        authenticate=lambda: None,
        _set_paging=paging,
        build_kaggle_client=lambda: nullcontext(client),
    )
    monkeypatch.setattr(kaggle_api, "KaggleApi", lambda: api)

    def get(url, **kwargs):
        urls.append(url)
        assert url in names
        return nullcontext(
            SimpleNamespace(raise_for_status=lambda: None, iter_content=lambda **kw: [b"{}"])
        )

    monkeypatch.setattr(
        requests, "Session", lambda: SimpleNamespace(mount=lambda *args: None, get=get)
    )
    module.download_artifacts(
        "owner/kernel",
        tmp_path,
        required_files=names,
        selected_files=names,
        listing_policy=policy,
        version=2,
    )
    assert pages == [("", "v2"), ("page2", "v2"), ("page2", "v2")]
    assert sleeps == [2, 2, 120, 2]
    assert urls == names
    assert (tmp_path / "selected_artifacts_complete").exists()
    assert not (tmp_path / "artifacts/large.whl").exists()


@pytest.mark.parametrize(("status", "expected_calls"), [(401, 1), (429, 5)])
def test_output_listing_retries_are_bounded_and_auth_errors_propagate(
    monkeypatch, status, expected_calls
):
    module, policy, sleeps = setup(monkeypatch)
    calls = []

    def listing(request):
        calls.append(request)
        raise http_error(status)

    request = object()
    service = SimpleNamespace(list_kernel_session_output=listing)
    with pytest.raises(requests.HTTPError):
        module.list_output_page(service, request, policy)
    assert calls == [request] * expected_calls
    if status == 429:
        assert sleeps == [2, 60, 2, 120, 2, 240, 2, 300, 2]
    else:
        assert sleeps == [2]


def test_output_listing_honors_http_date_retry_after(monkeypatch):
    module, policy, sleeps = setup(monkeypatch)
    monkeypatch.setattr(
        module, "datetime", SimpleNamespace(now=lambda tz: datetime(2026, 10, 20, 3, tzinfo=UTC))
    )
    calls = []

    def listing(request):
        calls.append(request)
        if len(calls) == 1:
            raise http_error(503, "Tue, 20 Oct 2026 03:02:00 GMT")
        return "ready"

    assert (
        module.list_output_page(
            SimpleNamespace(list_kernel_session_output=listing), object(), policy
        )
        == "ready"
    )
    assert sleeps == [2, 120, 2]
