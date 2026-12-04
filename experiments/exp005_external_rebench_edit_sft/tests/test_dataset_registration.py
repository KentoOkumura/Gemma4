import importlib
import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests


@pytest.fixture
def registration(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return importlib.import_module("dataset_registration")


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"<html>upstream failure</html>",
        b"{}",
        b'{"status":"error"}',
        b'{"status":"ok","error":"rejected"}',
    ],
)
def test_http_200_without_explicit_acceptance_is_rejected(registration, body):
    response = requests.Response()
    response.status_code = 200
    response._content = body
    with pytest.raises(RuntimeError, match="not acknowledged|returned an error"):
        registration.acknowledged_response(response)


def test_explicit_acceptance_returns_receipt_fields(registration):
    response = requests.Response()
    response.status_code = 200
    response._content = b'{"status":"ok","url":"https://www.kaggle.com/datasets/owner/name"}'
    assert registration.acknowledged_response(response)["status"] == "ok"


def test_error_status_is_never_accepted(registration):
    response = requests.Response()
    response.status_code = 403
    response._content = b'{"status":"ok"}'
    with pytest.raises(requests.HTTPError):
        registration.acknowledged_response(response)


def test_private_registration_reuses_uploads_and_sends_one_bounded_request(registration, tmp_path):
    (tmp_path / "dataset-metadata.json").write_text(
        json.dumps({"id": "owner/dataset", "title": "Dataset", "licenses": [{"name": "other"}]})
    )
    calls = []

    def upload(request, resources, folder, blob_type, context, **kwargs):
        assert folder == str(tmp_path)
        assert kwargs == {"quiet": True, "dir_mode": "tar"}
        from kagglesdk.datasets.types.dataset_api_service import ApiDatasetNewFile

        file = ApiDatasetNewFile()
        file.token = "test-upload-token"
        request.files = [file]

    def post(url, **kwargs):
        calls.append((url, kwargs))
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"status":"Ok","error":"","hasError":false}'
        return response

    api = SimpleNamespace(
        upload_files=upload,
        build_kaggle_client=lambda: nullcontext(
            SimpleNamespace(
                http_client=lambda: SimpleNamespace(_session=SimpleNamespace(post=post))
            )
        ),
    )
    assert registration.create_private_dataset(api, tmp_path)["status"] == "Ok"
    assert len(calls) == 1
    url, request = calls[0]
    assert url == "https://www.kaggle.com/api/v1/datasets/create/new"
    assert request["allow_redirects"] is False
    assert request["timeout"] == (30, 120)
    assert request["json"]["isPrivate"] is True
    assert request["json"]["convertToCsv"] is False
    assert request["json"]["files"][0]["token"] == "test-upload-token"


def test_failed_registration_never_writes_an_accepted_receipt(registration, tmp_path, monkeypatch):
    execution = importlib.import_module("run_execution")
    kaggle_api = importlib.import_module("kaggle.api.kaggle_api_extended")
    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path / "artifacts")
    directory = tmp_path / "input"
    directory.mkdir()
    (directory / "input_manifest.json").write_text('{"files": {}}')
    monkeypatch.setattr(
        kaggle_api,
        "KaggleApi",
        lambda: SimpleNamespace(authenticate=lambda: None, dataset_list=lambda **kwargs: []),
    )

    def rejected(*args):
        raise RuntimeError("Dataset creation was not acknowledged")

    monkeypatch.setattr(registration, "create_private_dataset", rejected)
    with pytest.raises(RuntimeError, match="not acknowledged"):
        execution.dataset(directory, "test")
    assert not (execution.ARTIFACTS / "kaggle_metadata/dataset-test.json").exists()
