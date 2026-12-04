"""Verify exact versions and fetch only small hash-checked result diagnostics."""

import fcntl
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

import run_environment_repair as repair

repair.configure_compatibility()
ART = repair.execution.ARTIFACTS
state = json.loads(repair.STATE.read_text())
plan = repair.execution.config()["external_data"]["environment_compatibility_repair"]
task_rows = {
    row["instance_id"]: row
    for row in json.loads((repair.EXP / plan["tasks_path"]).read_text())
}
api = KaggleApi()
api.authenticate()
remotes = {
    kind: repair.remote_state(api, job["kernel"], job["version"])
    for kind, job in state["jobs"].items()
}
assert all(r["latest_version"] == r["version"] == 1 for r in remotes.values())
assert all(r["status"]["status"] == "COMPLETE" for r in remotes.values())
job = state["jobs"]["env_compat_verify"]
output = ART / "kaggle_outputs/env_compat_verify-v1"
prefix = "artifacts/environment_verification/"
manifest, manifest_sha = repair.fetch_json(
    api, job["kernel"], 1, prefix + "input_manifest.json", output
)
summary, summary_sha = repair.fetch_json(api, job["kernel"], 1, prefix + "summary.json", output)
assert manifest_sha == job["manifest_sha256"]
assert summary_sha == manifest["files"]["summary.json"]
assert summary["plan_sha256"] == manifest["plan_sha256"] == state["plan_sha256"]
assert summary["prepared_manifest_sha256"] == state["jobs"]["env_compat_prepare"]["manifest_sha256"]
assert summary["internet_enabled"] is False
received = 0
records = []
with api.build_kaggle_client() as client:
    for row in summary["tasks"]:
        issue = row["instance_id"]
        names = [f"{issue}/audit.json"]
        for phase in ("empty", "gold"):
            names.extend(
                f"{issue}/{phase}/{name}"
                for name in ("installation.json", "stdout.txt", "stderr.txt", "junit.xml", "test_runtime.json")
                if f"{issue}/{phase}/{name}" in manifest["files"]
            )
        files = {}
        for name in names:
            expected = manifest["files"][name]
            target = output / prefix / name
            assert target.resolve().is_relative_to(output.resolve())
            if target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
                data = target.read_bytes()
            else:
                request = ApiDownloadKernelOutputRequest()
                request.owner_slug, request.kernel_slug = job["kernel"].split("/")
                request.version_number, request.file_path = 1, prefix + name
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
                assert hashlib.sha256(data).hexdigest() == expected
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            files[name] = {"path": str(target), "sha256": expected, "bytes": len(data)}
        assert json.loads((output / prefix / issue / "audit.json").read_text()) == row
        record = {"instance_id": issue, "environment_verified": row["environment_verified"], "files": files}
        for phase in ("empty", "gold"):
            directory = output / prefix / issue / phase
            installations = json.loads((directory / "installation.json").read_text())
            cases = list(ET.parse(directory / "junit.xml").iter("testcase"))
            counts = Counter()
            failures = []
            for case in cases:
                outcome = next((tag for tag in ("error", "failure", "skipped") if case.find(tag) is not None), "passed")
                counts[outcome] += 1
                if outcome in {"failure", "error"}:
                    failures.append({
                        "name": case.attrib, "outcome": outcome,
                        "message": case.find(outcome).get("message"),
                    })
            versions = {}
            for entry in installations:
                for line in entry.get("stdout", "").splitlines():
                    if "==" in line and line.split("==")[0].lower() in {"pytest", "numpy", "sphinx", "sphobjinv", "docutils"}:
                        name, version = line.split("==", 1)
                        versions[name] = version
            task = task_rows[issue]
            groups = {}
            for key in ("FAIL_TO_PASS", "PASS_TO_PASS"):
                nodes = json.loads(task[key]) if isinstance(task[key], str) else task[key]
                groups[key] = {
                    "count": len(nodes),
                    "outcomes": dict(Counter(row[phase]["tests"].get(node, "missing") for node in nodes)),
                    "passed": [node for node in nodes if row[phase]["tests"].get(node) == "passed"],
                }
            record[phase] = {
                "returncode": row[phase]["returncode"],
                "resolved": row[phase]["resolved"],
                "fail_to_pass_all_failed": row[phase]["fail_to_pass_all_failed"],
                "required_test_counts": dict(Counter(row[phase]["tests"].values())),
                "missing_required_tests": [name for name, value in row[phase]["tests"].items() if value == "missing"],
                "full_command_junit_counts": dict(counts),
                "failures": failures,
                "installation_failures": [entry for entry in installations if entry["returncode"]],
                "package_versions": versions,
                "dataset_test_groups": groups,
                "stdout_tail": (directory / "stdout.txt").read_text()[-4000:],
                "stderr_tail": (directory / "stderr.txt").read_text()[-1000:],
            }
        records.append(record)
control = json.loads((ART / "environment_compatibility_continuation.json").read_text())
process_exists = (Path("/proc") / str(control["pid"])).exists()
with Path(control["lock_path"]).open() as lock:
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        held = True
    else:
        held = False
        fcntl.flock(lock, fcntl.LOCK_UN)
result = {
    "at_jst": datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
    "remote": remotes, "manifest_sha256": manifest_sha, "summary_sha256": summary_sha,
    "prepared_manifest_sha256": summary["prepared_manifest_sha256"], "plan_sha256": state["plan_sha256"],
    "records": records, "received_bytes": received,
    "continuation": {**control, "process_exists": process_exists, "os_lock_held": held},
    "environment_verified": summary["environment_verified"],
}
target = ART / "env_compat_verify_v1_results_20261020.json"
repair.execution.save(target, result)
print(json.dumps({
    "evidence": str(target), "at_jst": result["at_jst"], "remote": remotes,
    "received_bytes": received, "process_exists": process_exists, "os_lock_held": held,
    "records": [{
        "instance_id": row["instance_id"],
        "environment_verified": row["environment_verified"],
        **{phase: {
            key: row[phase][key]
            for key in ("returncode", "required_test_counts", "full_command_junit_counts", "package_versions")
        } | {"dataset_test_groups": {
            name: {key: value for key, value in group.items() if key != "passed"}
            for name, group in row[phase]["dataset_test_groups"].items()
        }} for phase in ("empty", "gold")},
    } for row in records],
}, ensure_ascii=False, indent=2))
