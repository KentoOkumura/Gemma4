"""Read the exact failed submission; preserve original submission evidence."""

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

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
OUT = EXP / "artifacts/submission_v1"
IDENTITY = json.loads((OUT / "submission_identity.json").read_text())
REF = int(IDENTITY["submission"]["ref"])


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
    matches = [r for r in api.competition_submissions("gemma-4-developer-agent") if r.ref == REF]
    assert len(matches) == 1
    report["list_submissions"] = fields(matches[0])
    for key in ("get_submission", "list_submissions"):
        assert report[key]["description"] == IDENTITY["message"]
        assert report[key]["file_name"] == "submission.zip"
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
        if report["download_submission"]["matches_evaluated_zip"]:
            (OUT / "submitted_file_verified.zip").write_bytes(payload)
    except HTTPError as error:
        report["download_submission"] = {"http_status": error.response.status_code}

report["packaging_log"] = "artifacts/submission_v1/packaging_logs_after_scoring_failure.txt"
report["packaging_log_sha256"] = hashlib.sha256(
    (EXP / report["packaging_log"]).read_bytes()
).hexdigest()
report["ui_report_from_user"] = {
    "title": "Notebook Threw Exception",
    "body": report["get_submission"]["error_description"],
    "additional_traceback": False,
}
report["hidden_traceback_available"] = False
report["root_cause"] = "unidentified"
report["browser_tool_error"] = (
    "sandboxCwd is not a local file URI: file:///home/kento/work/kaggle/Gemma4"
)
path = OUT / "scoring_failure_57503648.json"
path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
