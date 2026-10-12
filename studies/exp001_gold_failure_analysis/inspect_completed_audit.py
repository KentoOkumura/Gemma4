"""Verify a completed CPU audit and retain the failed-task evidence by version."""

import argparse
import hashlib
import json
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
parser = argparse.ArgumentParser()
parser.add_argument("--version", type=int, required=True)
parser.add_argument("--previous-version", type=int)
parser.add_argument("--fetch", action="store_true")
args = parser.parse_args()
AUDIT = EXP / f"artifacts/kaggle_audit_v{args.version}/artifacts"
OUT = EXP / f"artifacts/remaining_failure_analysis_v{args.version}"
OUT.mkdir(parents=True, exist_ok=True)


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


checksums = load(AUDIT / "audit_checkpoint_sha256.json")
for name in ("audit_manifest.json", "environment_results.json", "environment_summary.json"):
    if sha(AUDIT / name) != checksums[name]:
        raise ValueError(f"Audit evidence changed: {name}")
manifest = load(AUDIT / "audit_manifest.json")
rows = load(AUDIT / "environment_results.json")
summary = load(AUDIT / "environment_summary.json")
tasks_path = ROOT / "data/raw/tasks.jsonl"
tasks = [json.loads(line) for line in tasks_path.read_text().splitlines()]
if sha(tasks_path) != manifest["tasks_sha256"]:
    raise ValueError("Task input changed")
ids = [task["instance_id"] for task in tasks]
if [row["instance_id"] for row in rows] != ids or manifest["task_ids"] != ids:
    raise ValueError("Task order or identity changed")
if len(set(ids)) != len(ids) or summary["denominator"] != len(ids):
    raise ValueError("Task denominator changed")
source = EXP / f"artifacts/kaggle_audit_v{args.version}/exp001_budget_fit_baseline_audit.py"
if not source.exists():
    source = OUT / f"audit_source_v{args.version}.py"
if not source.exists():
    source = EXP / "exp001_budget_fit_baseline_audit.py"
runtime = runpy.run_path(str(source), run_name="audit_integrity")
if runtime["evaluation_source_sha"]() != manifest["repair_source_sha256"]:
    raise ValueError("Audit repair source differs")
for row, task in zip(rows, tasks, strict=True):
    for mode in ("gold", "empty"):
        result = row[mode]
        if result["state"] != "finished":
            raise ValueError("Unfinished audit task")
        if result["agent_patch"] != (task["patch"] if mode == "gold" else ""):
            raise ValueError("Audit patch differs from the specified mode")
for mode in ("gold", "empty"):
    if sum(row[mode]["resolved"] for row in rows) != summary[f"{mode}_pass"]:
        raise ValueError("Audit summary differs from task outcomes")

failed = [row for row in rows if not row["gold"]["resolved"]]
required = {}
for row in failed:
    key = hashlib.sha256(row["instance_id"].encode()).hexdigest()[:24]
    prefix = f"tasks/{key}/gold/attempt_001/"
    required.update(
        {
            name: digest
            for name, digest in checksums.items()
            if name.startswith(prefix)
            and ("/junit/" in name or name.endswith("sandbox_imports.json"))
        }
    )
if args.fetch:
    import requests
    from kaggle.api.kaggle_api_extended import KaggleApi
    from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        for name, digest in required.items():
            path = AUDIT / name
            if path.exists() and sha(path) == digest:
                continue
            request = ApiDownloadKernelOutputRequest()
            request.owner_slug = "kentookumura"
            request.kernel_slug = "exp001-budget-fit-baseline-audit"
            request.version_number = args.version
            request.file_path = "artifacts/" + name
            try:
                response = client.kernels.kernels_api_client.download_kernel_output(request)
            except requests.RequestException as error:
                code = error.response.status_code if error.response is not None else "network"
                print(json.dumps({"fetch_failed": name, "status": code}), flush=True)
                break
            if hashlib.sha256(response.content).hexdigest() != digest:
                raise ValueError("Downloaded evidence checksum differs")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(response.content)
            print(json.dumps({"fetched": name}), flush=True)

details = []
for row in failed:
    id = row["instance_id"]
    key = hashlib.sha256(id.encode()).hexdigest()[:24]
    directory = AUDIT / f"tasks/{key}/gold/attempt_001"
    task = next(task for task in tasks if task["instance_id"] == id)
    target = OUT / id
    target.mkdir(exist_ok=True)
    for name, text in (
        ("test_output.txt", row["gold"]["test_output"]),
        ("gold.patch", task["patch"]),
        ("test.patch", task["test_patch"]),
    ):
        (target / name).write_text(text)
    issues = []
    junit_files = []
    for xml in directory.glob("junit/*.xml"):
        name = str(xml.relative_to(AUDIT))
        if sha(xml) != checksums[name]:
            raise ValueError(f"JUnit evidence changed: {name}")
        junit_files.append({"file": str(xml.relative_to(EXP)), "sha256": sha(xml)})
        for case in ET.parse(xml).getroot().iter("testcase"):
            for child in case:
                if child.tag in {"failure", "error", "skipped"}:
                    issues.append(
                        {
                            "node": case.get("classname", "") + "::" + case.get("name", ""),
                            "kind": child.tag,
                            "message": child.get("message", ""),
                            "text": child.text or "",
                        }
                    )
    imports_path = directory / "sandbox_imports.json"
    imports = load(imports_path) if imports_path.exists() else None
    if imports is not None and sha(imports_path) != checksums[str(imports_path.relative_to(AUDIT))]:
        raise ValueError("Import evidence changed")
    observed = json.loads(imports["stdout"]) if imports and imports["exit_code"] == 0 else None
    details.append(
        {
            "instance_id": id,
            "test_exit_code": row["gold"]["test_exit_code"],
            "error_message": row["gold"].get("error_message"),
            "junit_files": junit_files,
            "issues": issues,
            "dependency_profile": imports.get("dependency_profile") if imports else None,
            "observed_imports": observed,
        }
    )
transitions = None
if args.previous_version:
    previous = {
        row["instance_id"]: row["gold"]["resolved"]
        for row in load(
            EXP
            / f"artifacts/kaggle_audit_v{args.previous_version}/artifacts/environment_results.json"
        )
    }
    if set(previous) != set(ids):
        raise ValueError("Previous audit has different tasks")
    transitions = {
        "fail_to_pass": [
            r["instance_id"]
            for r in rows
            if not previous[r["instance_id"]] and r["gold"]["resolved"]
        ],
        "pass_to_fail": [
            r["instance_id"]
            for r in rows
            if previous[r["instance_id"]] and not r["gold"]["resolved"]
        ],
        "still_fail": [
            r["instance_id"]
            for r in rows
            if not previous[r["instance_id"]] and not r["gold"]["resolved"]
        ],
    }
report = {
    "kernel_version": args.version,
    "summary": summary,
    "task_identity_and_mode_patches_verified": True,
    "repair_source_verified": True,
    "verified_checkpoint_files": sum(
        (AUDIT / name).exists() and sha(AUDIT / name) == digest
        for name, digest in checksums.items()
    ),
    "changed_checkpoint_files": [
        name
        for name, digest in checksums.items()
        if (AUDIT / name).exists() and sha(AUDIT / name) != digest
    ],
    "missing_checkpoint_files": [name for name in checksums if not (AUDIT / name).exists()],
    "previous_version": args.previous_version,
    "gold_transitions": transitions,
    "missing_failed_task_evidence": [name for name in required if not (AUDIT / name).exists()],
    "details": details,
}
(OUT / "analysis.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(
    json.dumps(
        {
            "summary": {
                k: summary[k] for k in ("gold_pass", "empty_pass", "notebook_runtime_seconds")
            },
            "gold_transitions": transitions,
            "missing_failed_task_evidence": report["missing_failed_task_evidence"],
            "details": [
                {
                    **{k: r[k] for k in ("instance_id", "dependency_profile", "test_exit_code")},
                    "dependencies": {
                        k: v
                        for k, v in (r["observed_imports"] or {}).get("dependencies", {}).items()
                        if k.lower() in {"pydantic", "pygments"}
                    },
                    "issues": [
                        {"node": i["node"], "kind": i["kind"], "message": i["message"][:250]}
                        for i in r["issues"]
                    ],
                }
                for r in details
            ],
        },
        ensure_ascii=False,
    )
)
