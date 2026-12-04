"""Read small exact-version task diagnostics and verify checkpoint file hashes."""

import hashlib
import json
import re
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

ART = Path("experiments/exp005_external_rebench_edit_sft/artifacts")
DEST = ART / "data_v3_stopped_diagnostics_20261020"
log = ART / "kaggle_data_v3_user_stop_20261020.log"
outcomes = {
    issue: {"index": int(index), "total": int(total), "outcome": outcome}
    for index, total, issue, outcome in re.findall(
        r"^\[(\d+)/(\d+)\] ([^:\n]+): (.+)$", log.read_text(), re.M
    )
}
issues = [
    "databricks__dbt-databricks-935",
    "tox-dev__sphinx-autodoc-typehints-474",
    "meltano__sdk-1881",
    "tomwhite__cubed-211",
    "pallets__werkzeug-2583",
]
issues.extend([
    issue for issue, row in outcomes.items()
    if row["outcome"] == "empty_or_gold_environment_check_failed"
][:2])
api = KaggleApi()
api.authenticate()
received_bytes = 0
records = []


class DiagnosticSizeLimit(ValueError):
    pass


with api.build_kaggle_client() as client:
    service = client.kernels.kernels_api_client

    def fetch(issue, name, expected=None):
        global received_bytes
        path = DEST / issue / name
        if path.is_file():
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if expected is not None:
                assert digest == expected, f"Cached checkpoint mismatch: {issue}/{name}"
            return data, digest
        request = ApiDownloadKernelOutputRequest()
        request.owner_slug = "kentookumura"
        request.kernel_slug = "exp005-external-rebench-edit-sft-data"
        request.version_number = 3
        request.file_path = f"artifacts/corpus/task_audits/{issue}/{name}"
        response = service.download_kernel_output(request)
        try:
            chunks, size = [], 0
            for chunk in response.iter_content(chunk_size=65536):
                size += len(chunk)
                received_bytes += len(chunk)
                if size > 2_000_000 or received_bytes > 15_000_000:
                    raise DiagnosticSizeLimit("Diagnostic download exceeds metadata size limit")
                chunks.append(chunk)
            data = b"".join(chunks)
        finally:
            response.close()
        digest = hashlib.sha256(data).hexdigest()
        if expected is not None:
            assert digest == expected, f"Checkpoint mismatch: {issue}/{name}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        time.sleep(0.4)
        return data, digest

    for issue in issues:
        raw, checkpoint_sha = fetch(issue, "issue_checkpoint.json")
        checkpoint = json.loads(raw)
        record = {
            "instance_id": issue,
            "log_outcome": outcomes[issue]["outcome"],
            "checkpoint_sha256": checkpoint_sha,
            "files": {},
        }
        selected = ["audit.json", "examples.json", "installation.json"]
        if record["log_outcome"] == "empty_or_gold_environment_check_failed":
            selected.extend([
                f"{label}/{file}" for label in ("empty", "gold")
                for file in ("stdout.txt", "stderr.txt", "junit.xml")
            ])
        for name in selected:
            if name not in checkpoint["files"]:
                continue
            try:
                raw, digest = fetch(issue, name, checkpoint["files"][name])
            except DiagnosticSizeLimit:
                record.setdefault("skipped_files", []).append(
                    {"name": name, "reason": "bounded metadata size limit"}
                )
                continue
            record["files"][name] = {"sha256": digest, "bytes": len(raw)}
            if name == "audit.json":
                record["audit"] = json.loads(raw)
            elif name == "examples.json":
                record["example_count"] = len(json.loads(raw))
            elif name == "installation.json":
                record["failed_install_commands"] = [
                    {"command": row["command"], "returncode": row["returncode"],
                     "stderr_tail": row["stderr"][-5000:], "stdout_tail": row["stdout"][-1600:]}
                    for row in json.loads(raw) if row["returncode"]
                ]
            elif name.endswith(("stdout.txt", "stderr.txt")):
                record.setdefault("test_output_tails", {})[name] = raw.decode(errors="replace")[-5000:]
        records.append(record)
        print(json.dumps({
            "instance_id": issue, "files_verified": len(record["files"]),
            "environment_verified": record["audit"].get("environment_verified"),
            "teacher_error": record["audit"].get("teacher_error"),
            "example_count": record.get("example_count"),
            "failed_install_commands": record.get("failed_install_commands"),
        }), flush=True)

result = {
    "at": datetime.now(UTC).isoformat(), "version": 3,
    "log": str(log.resolve()), "log_sha256": hashlib.sha256(log.read_bytes()).hexdigest(),
    "processed_observed": len(outcomes),
    "outcome_counts": dict(Counter(row["outcome"] for row in outcomes.values())),
    "received_bytes": received_bytes, "diagnostic_issues": len(records), "records": records,
}
(ART / "data_v3_stopped_diagnostic_review_20261020.json").write_text(
    json.dumps(result, indent=2, ensure_ascii=False) + "\n"
)
print(json.dumps({"processed": len(outcomes), "received_bytes": received_bytes,
                  "outcome_counts": result["outcome_counts"]}), flush=True)
