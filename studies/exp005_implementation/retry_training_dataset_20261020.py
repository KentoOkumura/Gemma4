"""Try the user-requested private Dataset registration once with safe diagnostics."""

import fcntl
import hashlib
import json
import traceback
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests
from kaggle.api.kaggle_api_extended import KaggleApi

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "experiments/exp005_external_rebench_edit_sft"
ARTIFACTS = EXPERIMENT / "artifacts"
DIRECTORY = ARTIFACTS / "kaggle_outputs/build-v4/artifacts/training_wheels"
IDENTIFIER = "kentookumura/exp005-training-wheels"
REPORT = ARTIFACTS / "training_dataset_retry_diagnostic_20261020.json"


def main():
    report = {"started_at_utc": datetime.now(UTC).isoformat(), "dataset": IDENTIFIER,
              "authorization": "User asked datasetは登録しないんですか？ after the repeated failure report; one diagnostic registration attempt.",
              "registration_calls": 0, "http": [], "private": True}

    def save():
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")

    original_send = requests.Session.send

    def observed_send(session, prepared, **kwargs):
        response = original_send(session, prepared, **kwargs)
        parsed = urlsplit(prepared.url)
        if parsed.hostname in {"api.kaggle.com", "www.kaggle.com"}:
            content = response.content
            row = {
                "at": datetime.now(UTC).isoformat(),
                "endpoint": parsed.path,
                "http_status": response.status_code,
                "content_type": response.headers.get("Content-Type"),
                "response_bytes": len(content),
                "response_sha256": hashlib.sha256(content).hexdigest(),
                "looks_like_html": b"<html" in content[:4096].lower() or b"<!doctype html" in content[:4096].lower(),
                "recaptcha_marker": b"recaptcha" in content.lower(),
            }
            try:
                response.json()
                row["valid_json"] = True
            except ValueError:
                row["valid_json"] = False
            report["http"].append(row)
            save()
        return response

    requests.Session.send = observed_send
    with (ARTIFACTS / "execution.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        metadata = json.loads((DIRECTORY / "dataset-metadata.json").read_text())
        assert metadata["id"] == IDENTIFIER
        report["manifest_sha256"] = hashlib.sha256((DIRECTORY / "input_manifest.json").read_bytes()).hexdigest()
        api = KaggleApi()
        api.authenticate()
        # Do not let the SDK turn one diagnostic request into repeated requests.
        api.with_retry = lambda method: method
        try:
            rows = api.dataset_list(mine=True, search="exp005-training-wheels")
            report["existing_dataset_found"] = any(row and row.ref == IDENTIFIER for row in rows)
            if report["existing_dataset_found"]:
                report["outcome"] = "already_exists_requires_content_verification"
            else:
                report["registration_calls"] = 1
                save()
                result = api.dataset_create_new(str(DIRECTORY), public=False, quiet=True, convert_to_csv=False, dir_mode="tar")
                report["result_status"] = result.status
                report["result_error"] = result.error
                report["result_url"] = result.url
                if str(result.status).lower() != "ok":
                    raise RuntimeError("Dataset creation did not return ok")
                report["outcome"] = "accepted"
                receipt = {"dataset": IDENTIFIER, "manifest_sha256": report["manifest_sha256"], "state": "accepted"}
                (ARTIFACTS / "kaggle_metadata/dataset-exp005-training-wheels.json").write_text(json.dumps(receipt, indent=2) + "\n")
        except Exception as error:
            report["outcome"] = "failed"
            report["exception_type"] = type(error).__name__
            report["traceback_frames"] = [{"file": frame.filename, "line": frame.lineno, "function": frame.name} for frame in traceback.extract_tb(error.__traceback__)]
        finally:
            report["finished_at_utc"] = datetime.now(UTC).isoformat()
            save()
    print(json.dumps({key: value for key, value in report.items() if key != "http"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
