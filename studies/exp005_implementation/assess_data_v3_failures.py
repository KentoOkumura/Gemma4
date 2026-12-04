"""Read existing logs, receipts and archive metadata; never execute task code."""

import hashlib
import json
import re
import tarfile
import tomllib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name, parse_wheel_filename

EXP = Path("experiments/exp005_external_rebench_edit_sft")
ART = EXP / "artifacts"
INPUT = ART / "external_inputs"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


log = ART / "kaggle_data_v3_stop_assessment_20261020.log"
rows = {}
for match in re.finditer(r"^\[(\d+)/(\d+)\] ([^:\n]+): (.+)$", log.read_text(), re.M):
    index, total, issue, outcome = match.groups()
    row = {"index": int(index), "total": int(total), "instance_id": issue, "outcome": outcome}
    if issue in rows and rows[issue] != row:
        raise ValueError("Conflicting issue result")
    rows[issue] = row

plan = json.loads((ART / "dependency_consolidation_plan.json").read_text())
files = {}
for part in plan["source_parts"]:
    manifest_path = Path(part["manifest_path"])
    assert sha(manifest_path) == part["manifest_sha256"]
    manifest = json.loads(manifest_path.read_text())
    for name, expected in manifest["files"].items():
        if name.startswith(("dependency_receipts/", "snapshots/", "wheels/")):
            if name in files:
                assert files[name]["sha256"] == expected
            files[name] = {"sha256": expected, "kernel": part["kernel"]}

tasks = {}
with (INPUT / "tasks.jsonl").open() as stream:
    for line in stream:
        task = json.loads(line)
        if task["instance_id"] in rows:
            tasks[task["instance_id"]] = task

for issue, row in rows.items():
    name = f"dependency_receipts/{issue}.json"
    expected = files.get(name)
    receipt = INPUT / name
    row["saved_receipt"] = expected
    row["local_receipt_matches_saved"] = bool(
        expected and receipt.is_file() and sha(receipt) == expected["sha256"]
    )
    if row["local_receipt_matches_saved"]:
        value = json.loads(receipt.read_text())
        row["dependency_ready"] = value.get("ready")
        row["dependency_reason"] = value.get("reason")
        row["dependency_stderr_tail"] = (value.get("stderr") or "")[-1600:]
    task = tasks.get(issue, {})
    snapshot_name = task.get("snapshot_file", f"snapshots/{issue}.tar")
    row["snapshot_in_saved_manifest"] = snapshot_name in files
    snapshot = INPUT / snapshot_name
    row["local_snapshot_matches_saved"] = bool(
        snapshot.is_file() and snapshot_name in files
        and sha(snapshot) == files[snapshot_name]["sha256"]
    )
    if not row["local_snapshot_matches_saved"]:
        continue
    available = {}
    for name in files:
        if name.startswith(f"wheels/{issue}/") and name.endswith(".whl"):
            package, version, _, _ = parse_wheel_filename(Path(name).name)
            available.setdefault(package, []).append(str(version))
    with tarfile.open(snapshot) as archive:
        row["snapshot_links"] = [
            {"name": member.name, "target": member.linkname}
            for member in archive.getmembers() if member.issym() or member.islnk()
        ][:10]
        project = next((m for m in archive.getmembers() if m.name == "pyproject.toml"), None)
        if project and project.isfile() and project.size <= 1_000_000:
            metadata = tomllib.loads(archive.extractfile(project).read().decode())
            requirements = metadata.get("build-system", {}).get("requires", [])
            row["build_requirements"] = requirements
            row["build_requirements_missing_from_saved_wheels"] = [
                requirement for requirement in requirements
                if canonicalize_name(Requirement(requirement).name) not in available
            ]
            row["build_requirement_versions_in_saved_wheels"] = {
                requirement: available.get(canonicalize_name(Requirement(requirement).name), [])
                for requirement in requirements
            }
    row["install_commands_from_local_metadata"] = task.get("install_config", {}).get("install")

counts = dict(Counter(row["outcome"] for row in rows.values()))
report = {
    "at": datetime.now(UTC).isoformat(),
    "version": 3,
    "remote_observation": json.loads((ART / "data_v3_retry_observation_20261020.json").read_text()),
    "log": str(log.resolve()),
    "log_sha256": sha(log),
    "processed": len(rows),
    "outcome_counts": counts,
    "matched_local_receipts": sum(row["local_receipt_matches_saved"] for row in rows.values()),
    "matched_local_snapshots": sum(row["local_snapshot_matches_saved"] for row in rows.values()),
    "receipt_ready_counts": dict(Counter(
        str(row.get("dependency_ready", "not_obtained")) for row in rows.values()
    )),
    "rows": list(rows.values()),
    "limitations": [
        "Only exact saved-manifest SHA matches support receipt and source archive conclusions.",
        "Build dependencies absent from saved wheels are structural evidence, not current stderr.",
        "Marker conditions and dynamic build dependencies are not evaluated.",
        "Current task installation and test stderr are not published.",
    ],
    "kaggle_jobs_changed": False,
}
output = ART / "data_v3_failure_assessment_20261020.json"
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({key: value for key, value in report.items()
                  if key not in {"rows", "remote_observation"}}, indent=2))
for row in rows.values():
    if row.get("build_requirements_missing_from_saved_wheels") or (
        row.get("dependency_ready") is False
    ):
        print(json.dumps({key: value for key, value in row.items()
                          if key != "build_requirement_versions_in_saved_wheels"},
                         ensure_ascii=False))
