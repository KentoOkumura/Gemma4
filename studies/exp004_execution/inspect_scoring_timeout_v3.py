"""Inspect the exact timed-out submission without changing or resubmitting it."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from kaggle import api
from kagglesdk.competitions.types.competition_api_service import (
    ApiDownloadSubmissionRequest,
    ApiGetSubmissionRequest,
)
from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelSessionStatusRequest
from requests import HTTPError

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
OUT = EXP / "artifacts/submission_v3"
IDENTITY = json.loads((OUT / "submission_identity.json").read_text())
REF = 57825080
assert IDENTITY["submission"]["ref"] == str(REF)


def fields(row):
    return {
        "ref": str(row.ref),
        "file_name": row.file_name,
        "description": row.description,
        "submitted_at": row.date.replace(tzinfo=UTC).isoformat(),
        "api_status": str(row.status),
        "error_description": row.error_description,
        "public_score": row.public_score,
        "private_score": row.private_score,
    }


report = {"observed_at": datetime.now(UTC).isoformat(), "submission_ref": str(REF)}
with api.build_kaggle_client() as client:
    request = ApiGetSubmissionRequest()
    request.ref = REF
    report["get_submission"] = fields(
        client.competitions.competition_api_client.get_submission(request)
    )
    matches = [
        row for row in api.competition_submissions("gemma-4-developer-agent") if row.ref == REF
    ]
    assert len(matches) == 1
    report["list_submissions"] = fields(matches[0])
    for key in ("get_submission", "list_submissions"):
        assert report[key]["description"] == IDENTITY["message"]
        assert report[key]["file_name"] == "submission.zip"
        assert "exceeded the allowed runtime" in report[key]["error_description"]
    request = ApiGetKernelSessionStatusRequest()
    request.user_name, request.kernel_slug = IDENTITY["kernel"].split("/")
    request.version_label = str(IDENTITY["kernel_version"])
    try:
        status = client.kernels.kernels_api_client.get_kernel_session_status(request)
        report["packaging_notebook_status"] = str(status.status)
    except HTTPError as error:
        report["packaging_status_api_error"] = error.response.status_code
    request = ApiDownloadSubmissionRequest()
    request.submission_id = REF
    try:
        payload = client.competitions.competition_api_client.download_submission(request).content
        report["download_submission"] = {
            "bytes": len(payload),
            "sha256": hashlib.sha256(payload).hexdigest(),
            "matches_evaluated_zip": payload == (OUT / "output/submission.zip").read_bytes(),
        }
        assert report["download_submission"]["sha256"] == IDENTITY["submission_sha256"]
        assert report["download_submission"]["matches_evaluated_zip"]
        (OUT / "submitted_file_verified.zip").write_bytes(payload)
    except HTTPError as error:
        report["download_submission"] = {"http_status": error.response.status_code}

report["packaging_manifest"] = json.loads(
    (OUT / "output/artifacts/submission_manifest.json").read_text()
)
report["packaging_log"] = "artifacts/submission_v3/kaggle_execution.log"
report["packaging_log_sha256"] = hashlib.sha256(
    (EXP / report["packaging_log"]).read_bytes()
).hexdigest()
report["user_report"] = "タイムアウトしました"
report["failure_reason"] = "runtime_limit_exceeded"
report["root_cause"] = (
    "unidentified: aggregate runtime versus stalled operation cannot be distinguished"
)
report["hidden_traceback_returned_by_submission_api"] = False
report["hidden_task_count"] = None
report["hidden_elapsed_seconds"] = None
report["resubmitted"] = False
path = OUT / f"scoring_timeout_{REF}.json"
assert not path.exists(), "Preserve the first failure observation"
path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
