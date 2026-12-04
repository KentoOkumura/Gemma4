"""Read two small diagnostic stdout files and verify their recorded SHA values."""

# ruff: noqa: I001
import hashlib
import json

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

import run_remaining_20261026 as run
from api_deadline import read_with_deadline
from data_pipeline import file_sha


def fetch(api, name):
    request = ApiDownloadKernelOutputRequest()
    request.owner_slug, request.kernel_slug = "kentookumura", "exp005-hydrus-diagnostic"
    request.version_number, request.file_path = 1, "artifacts/hydrus_diagnostic/" + name
    with api.build_kaggle_client() as client:
        response = client.kernels.kernels_api_client.download_kernel_output(request)
        try:
            result = bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                result.extend(chunk)
                if len(result) > 250000:
                    raise ValueError("Diagnostic stdout exceeds small-file limit")
        finally:
            response.close()
    return bytes(result)


def main():
    job = json.loads((run.ART / "hydrus_diagnostic_run_20261026.json").read_text())
    proof = job["proof"]
    assert job["observation"]["matches_latest_version"]
    assert job["observation"]["version_status"]["status"] == "COMPLETE"
    result = {
        "at_jst": run.chain.now(),
        "kernel": job["kernel"],
        "version": 1,
        "proof_sha256": job["proof_sha256"],
        "tasks": {},
        "cancellation_reproduced": False,
        "cancellation_cause": "unconfirmed",
    }
    api = KaggleApi()
    api.authenticate()
    for issue, task in proof["tasks"].items():
        name = issue + "/gold/stdout.txt"
        data = read_with_deadline(lambda name=name: fetch(api, name), 90)
        assert hashlib.sha256(data).hexdigest() == proof["files"][name]
        path = run.ART / "hydrus_diagnostic_details_20261029" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        lines = data.decode(errors="replace").splitlines()
        errors = list(
            dict.fromkeys(
                line[:1200]
                for line in lines
                if any(
                    s in line
                    for s in (
                        "JsonLdError",
                        "loading document",
                        "Could not",
                        "ConnectionError",
                        "http://",
                        "https://",
                    )
                )
            )
        )[:12]
        result["tasks"][issue] = {
            "elapsed_seconds": task["elapsed_seconds"],
            "empty": {k: v for k, v in task["empty"].items() if k != "tests"},
            "gold": {k: v for k, v in task["gold"].items() if k != "tests"},
            "stdout_path": str(path),
            "stdout_sha256": file_sha(path),
            "error_excerpts": errors,
        }
    run.execution.save(run.ART / "hydrus_diagnostic_details_20261029.json", result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
