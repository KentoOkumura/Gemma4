"""Extract evidence for the 12 remaining failures in CPU audit version 5."""

import argparse
import ast
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
AUDIT = EXP / "artifacts/kaggle_audit_v5/artifacts"
OUT = EXP / "artifacts/remaining_failure_analysis_v5"
OUT.mkdir(parents=True, exist_ok=True)
parser = argparse.ArgumentParser()
parser.add_argument("--fetch", action="store_true")
parser.add_argument("--record-metrics", action="store_true")
args = parser.parse_args()
rows = json.loads((AUDIT / "environment_results.json").read_text())
tasks = {
    t["instance_id"]: t
    for t in map(json.loads, (ROOT / "data/raw/tasks.jsonl").read_text().splitlines())
}
checksums = json.loads((AUDIT / "audit_checkpoint_sha256.json").read_text())
for name in ("environment_results.json", "environment_summary.json", "audit_manifest.json"):
    if hashlib.sha256((AUDIT / name).read_bytes()).hexdigest() != checksums[name]:
        raise ValueError(f"Saved audit input changed: {name}")
verification_source = (EXP / "artifacts/repair_inputs/verification.py").read_text()
tree = ast.parse(verification_source)
definitions = [
    n
    for n in tree.body
    if isinstance(n, ast.FunctionDef)
    and n.name
    in {"_extract_test_functions_from_patch", "_node_matches_requirement", "_validate_junit_xml"}
]
ns = {"re": re}
exec(compile(ast.Module(body=definitions, type_ignores=[]), "<official_verifier>", "exec"), ns)

failed = [row for row in rows if not row["gold"]["resolved"]]
missing = []
for row in failed:
    key = hashlib.sha256(row["instance_id"].encode()).hexdigest()[:24]
    prefix = f"tasks/{key}/gold/attempt_001/"
    for name, expected in checksums.items():
        if name.startswith(prefix) and ("/junit/" in name or name.endswith("sandbox_imports.json")):
            path = AUDIT / name
            if not path.exists():
                missing.append((name, expected))
            elif hashlib.sha256(path.read_bytes()).hexdigest() != expected:
                raise ValueError(f"Saved evidence changed: {name}")
if args.fetch and missing:
    import requests
    from kaggle.api.kaggle_api_extended import KaggleApi
    from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        for name, expected in missing:
            request = ApiDownloadKernelOutputRequest()
            request.owner_slug = "kentookumura"
            request.kernel_slug = "exp001-budget-fit-baseline-audit"
            request.version_number = 5
            request.file_path = "artifacts/" + name
            try:
                response = client.kernels.kernels_api_client.download_kernel_output(request)
                content = response.content
            except requests.RequestException as error:
                code = error.response.status_code if error.response is not None else "network"
                print(json.dumps({"fetch_failed": name, "status": code}), flush=True)
                # Avoid printing signed URLs from RequestException messages.
                break
            if hashlib.sha256(content).hexdigest() != expected:
                raise ValueError(f"Downloaded evidence checksum mismatch: {name}")
            path = AUDIT / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            print(json.dumps({"fetched": name}), flush=True)

report = []
for row in failed:
    id = row["instance_id"]
    key = hashlib.sha256(id.encode()).hexdigest()[:24]
    directory = AUDIT / f"tasks/{key}/gold/attempt_001"
    target = OUT / id
    target.mkdir(exist_ok=True)
    (target / "test_output.txt").write_text(row["gold"]["test_output"])
    (target / "gold.patch").write_text(tasks[id]["patch"])
    (target / "test.patch").write_text(tasks[id]["test_patch"])
    junit = []
    for file in directory.glob("junit/*.xml"):
        cases = []
        for case in ET.parse(file).getroot().iter("testcase"):
            status = next(
                (kind for kind in ("failure", "error", "skipped") if case.find(kind) is not None),
                "passed",
            )
            node = case.find(status) if status != "passed" else None
            cases.append(
                {
                    "name": case.get("name"),
                    "classname": case.get("classname"),
                    "status": status,
                    "message": node.get("message", "") if node is not None else "",
                    "text": node.text or "" if node is not None else "",
                }
            )
        junit.append(
            {
                "file": str(file.relative_to(EXP)),
                "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                "validation": ns["_validate_junit_xml"](
                    file.read_text(),
                    tuple(tasks[id].get("FAIL_TO_PASS", [])),
                    tuple(tasks[id].get("PASS_TO_PASS", [])),
                    tasks[id]["test_patch"],
                ),
                "cases": cases,
            }
        )
    imports_file = directory / "sandbox_imports.json"
    imports = json.loads(imports_file.read_text()) if imports_file.exists() else None
    observed_imports = (
        json.loads(imports["stdout"]) if imports is not None and imports["exit_code"] == 0 else None
    )
    entry = {
        "instance_id": id,
        "error_message": row["gold"].get("error_message"),
        "test_exit_code": row["gold"]["test_exit_code"],
        "required_nodes": ns["_extract_test_functions_from_patch"](tasks[id]["test_patch"]),
        "junit": junit,
        "sandbox_imports": imports,
        "observed_imports": observed_imports,
        "error_lines": sorted(
            set(re.findall(r"^E\s+(.+)", row["gold"]["test_output"], re.MULTILINE))
        ),
        "evidence_sha256": row["gold"]["evidence_sha256"],
    }
    report.append(entry)
    summary = {
        k: entry[k] for k in ("instance_id", "error_message", "test_exit_code", "required_nodes")
    }
    summary["error_lines"] = [
        line[:200]
        for line in entry["error_lines"]
        if line.startswith(("AssertionError:", "ModuleNotFoundError:", "ImportError:"))
    ][:5]
    print(json.dumps(summary, ensure_ascii=False))
(OUT / "details.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
causes = {
    "fastapi_14962": (
        "missing_json_dependencies",
        "ujson is absent from the isolated test environment.",
    ),
    "fastapi_14964": (
        "missing_json_dependencies",
        "orjson and ujson are absent from the isolated test environment.",
    ),
    "fastapi_14356": (
        "brotli_changes_accept_encoding",
        "HTTPX emits gzip, deflate, br when brotlicffi is installed; "
        "the test expects gzip, deflate.",
    ),
    "fastapi_14186": (
        "pydantic_v1_test_skipped",
        "Two required parametrized tests require Pydantic v1 "
        "and are skipped with the installed Pydantic v2.",
    ),
    "rich_3486": (
        "conditional_skip_prefix_collision",
        "The skipped test_traceback_finely_grained_missing still matches "
        "the passed required test_traceback_finely_grained by prefix.",
    ),
    "requests_6757": (
        "expired_client_certificate",
        "tests/certs/mtls/client/client.pem expired on 2026-03-13; "
        "the expired server certificate is intentional and used with verify=False.",
    ),
}
for id in ("rich_4070", "rich_4079", "rich_3942", "rich_3782", "rich_3296", "rich_3469"):
    causes[id] = (
        "pygments_version_and_tokenization",
        "Pinned Pygments 2.13.0 produces colors/tokenization "
        "different from the recorded test expectations.",
    )
if set(causes) != {entry["instance_id"] for entry in report}:
    raise ValueError("Remaining failure classification does not cover the exact 12 tasks")
analysis = {
    "scope": (
        "Saved audit v5 JUnit/imports, public patches/certificates, "
        "and local dependency probes; repaired full-task evaluation has not run."
    ),
    "kernel_version": 5,
    "denominator": 129,
    "remaining_failure_count": len(report),
    "all_remaining_gold_junit_available": all(entry["junit"] for entry in report),
    "snapshot_imports_verified": all(
        entry["observed_imports"] is not None
        and all("/workspace/" in origin for origin in entry["observed_imports"]["imports"].values())
        for entry in report
    ),
    "cause_counts": {
        name: sum(value[0] == name for value in causes.values())
        for name in sorted({value[0] for value in causes.values()})
    },
    "tasks": [
        {
            "instance_id": entry["instance_id"],
            "cause": causes[entry["instance_id"]][0],
            "finding": causes[entry["instance_id"]][1],
            "junit_files": [{k: j[k] for k in ("file", "sha256")} for j in entry["junit"]],
            "test_exit_code": entry["test_exit_code"],
            "error_message": entry["error_message"],
        }
        for entry in report
    ],
    "input_evidence_sha256": {
        "artifacts/kaggle_audit_v5/artifacts/environment_results.json": hashlib.sha256(
            (AUDIT / "environment_results.json").read_bytes()
        ).hexdigest(),
        "artifacts/remaining_failure_analysis_v5/details.json": hashlib.sha256(
            (OUT / "details.json").read_bytes()
        ).hexdigest(),
    },
}
for name in ("local_probes.json", "dependency_version_probes.json"):
    path = OUT / name
    if path.exists():
        analysis["input_evidence_sha256"][str(path.relative_to(EXP))] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
analysis_path = OUT / "analysis.json"
analysis_path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n")
if args.record_metrics:
    metrics_path = EXP / "metrics.json"
    metrics = json.loads(metrics_path.read_text())
    repair = metrics["evidence"]["evaluation_environment_repair"]
    repair["remaining_failure_analysis"] = {
        "path": str(analysis_path.relative_to(EXP)),
        "sha256": hashlib.sha256(analysis_path.read_bytes()).hexdigest(),
        "kernel_version": 5,
        "cause_counts": analysis["cause_counts"],
        "all_remaining_gold_junit_available": analysis["all_remaining_gold_junit_available"],
        "repaired_task_evaluation_performed": False,
    }
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(
    json.dumps(
        {
            "failed_tasks": len(report),
            "missing_junit_files": [n for n, _ in missing if not (AUDIT / n).exists()],
        }
    )
)
