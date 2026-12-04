"""Inspect exact v2 completion and hash-checked, bounded task diagnostics."""

import hashlib
import json
from collections import Counter
from pathlib import Path

import run_environment_repair as repair
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

ART = repair.execution.ARTIFACTS
OUTPUT = ART / "kaggle_outputs/env_verify-v2"
PREFIX = "artifacts/environment_verification/"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    state = json.loads(repair.STATE.read_text())
    job = state["jobs"]["env_verify"]
    assert job["version"] == 2 and job["phase"] == "verified"
    api = KaggleApi()
    api.authenticate()
    remote = repair.remote_state(api, job["kernel"], 2)
    assert remote["latest_version"] == 2 and remote["status"]["status"] == "COMPLETE"
    manifest, manifest_sha = repair.fetch_json(
        api, job["kernel"], 2, PREFIX + "input_manifest.json", OUTPUT
    )
    summary, summary_sha = repair.fetch_json(api, job["kernel"], 2, PREFIX + "summary.json", OUTPUT)
    assert manifest_sha == job["manifest_sha256"]
    assert summary_sha == manifest["files"]["summary.json"]
    assert summary["plan_sha256"] == manifest["plan_sha256"] == state["plan_sha256"]
    assert summary["prepared_manifest_sha256"] == state["jobs"]["env_prepare"]["manifest_sha256"]
    assert summary["internet_enabled"] is False
    assert summary["model_training_or_comparison"] is False
    received = 0
    records = []
    with api.build_kaggle_client() as client:
        for row in summary["tasks"]:
            issue = row["instance_id"]
            names = [f"{issue}/audit.json"]
            for label in ("empty", "gold"):
                names.append(f"{issue}/{label}/installation.json")
                if not row["environment_verified"]:
                    names.extend(f"{issue}/{label}/{name}" for name in ("stdout.txt", "stderr.txt"))
            files = {}
            for name in names:
                expected = manifest["files"][name]
                path = OUTPUT / PREFIX / name
                assert path.resolve().is_relative_to(OUTPUT.resolve())
                if path.exists() and digest(path.read_bytes()) == expected:
                    data = path.read_bytes()
                else:
                    request = ApiDownloadKernelOutputRequest()
                    request.owner_slug, request.kernel_slug = job["kernel"].split("/")
                    request.version_number = 2
                    request.file_path = PREFIX + name
                    response = client.kernels.kernels_api_client.download_kernel_output(request)
                    try:
                        data = bytearray()
                        for chunk in response.iter_content(chunk_size=65536):
                            data.extend(chunk)
                            received += len(chunk)
                            if len(data) > 1_000_000 or received > 5_000_000:
                                raise ValueError("Bounded diagnostic download limit exceeded")
                    finally:
                        response.close()
                    assert digest(data) == expected, name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                files[name] = {"sha256": expected, "bytes": len(data), "path": str(path)}
            audit = json.loads((OUTPUT / PREFIX / issue / "audit.json").read_text())
            assert audit == row
            record = {
                "instance_id": issue,
                "environment_verified": row["environment_verified"],
                "reason": row.get("reason"),
                "files": files,
            }
            for label in ("empty", "gold"):
                tests = row[label]["tests"]
                install = json.loads(
                    (OUTPUT / PREFIX / issue / label / "installation.json").read_text()
                )
                record[label] = {
                    "returncode": row[label]["returncode"],
                    "resolved": row[label]["resolved"],
                    "fail_to_pass_all_failed": row[label]["fail_to_pass_all_failed"],
                    "test_counts": dict(Counter(tests.values())),
                    "failed_tests": {key: val for key, val in tests.items() if val != "passed"},
                    "collection_errors": row[label]["collection_errors"],
                    "installation_commands": len(install),
                    "installation_failures": [
                        entry for entry in install if entry["returncode"] != 0
                    ],
                }
                if not row["environment_verified"]:
                    record[label]["stdout_tail"] = (
                        OUTPUT / PREFIX / issue / label / "stdout.txt"
                    ).read_text()[-6500:]
                    record[label]["stderr_tail"] = (
                        OUTPUT / PREFIX / issue / label / "stderr.txt"
                    ).read_text()[-6500:]
            records.append(record)
            print(json.dumps({k: v for k, v in record.items() if k != "files"}), flush=True)
    control = json.loads((ART / "environment_repair_continuation.json").read_text())
    process = Path("/proc") / str(control["pid"])
    lock_path = Path(control["lock_path"])
    inode = lock_path.stat().st_ino
    locks = [
        line
        for line in Path("/proc/locks").read_text().splitlines()
        if line.split()[5].endswith(":" + str(inode))
    ]
    result = {
        "at": repair.now(),
        "version": 2,
        "remote": remote,
        "manifest_sha256": manifest_sha,
        "summary_sha256": summary_sha,
        "plan_sha256": state["plan_sha256"],
        "prepared_manifest_sha256": summary["prepared_manifest_sha256"],
        "task_count": len(records),
        "environment_verified": summary["environment_verified"],
        "received_bytes": received,
        "records": records,
        "continuation": {
            **control,
            "process_exists": process.exists(),
            "os_lock_rows": locks,
        },
        "model_training_or_comparison": False,
    }
    repair.execution.save(ART / "env_verify_v2_results_20261020.json", result)
    print(
        json.dumps(
            {
                "remote": remote,
                "manifest_sha256": manifest_sha,
                "environment_verified": summary["environment_verified"],
                "received_bytes": received,
                "continuation_finished": control["phase"] == "finished",
                "continuation_process_exists": process.exists(),
                "os_lock_rows": locks,
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
