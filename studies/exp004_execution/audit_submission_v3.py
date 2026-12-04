"""Audit the CPU submission output and identify the single authorized submission."""

import argparse
import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/submission_v3"
KERNEL = "kentookumura/exp004-budget-control-local-edit-submission"
MESSAGE = "exp004 seven-minute-v8 evaluated-v15 cpu-v3"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("stage", choices=["output", "before", "after"])
parser.add_argument("--kernel-version", type=int, required=True)
args = parser.parse_args()
config = yaml.safe_load((EXP / "config.yaml").read_text())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


if args.stage == "output":
    output = ROOT / "output"
    output.mkdir(exist_ok=True)
    with api.build_kaggle_client() as client:
        for name in ["submission.zip", "artifacts/submission_manifest.json"]:
            request = ApiDownloadKernelOutputRequest()
            request.owner_slug, request.kernel_slug = KERNEL.split("/")
            request.version_number = args.kernel_version
            request.file_path = name
            raw = client.kernels.kernels_api_client.download_kernel_output(request).content
            path = output / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(raw)
    raw = (output / "submission.zip").read_bytes()
    reference = config["runtime"]["submission_packaging"]
    assert raw == (EXP / reference["archive"]).read_bytes()
    assert sha(raw) == reference["archive_sha256"]
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        assert archive.testzip() is None
        members = {name: sha(archive.read(name)) for name in archive.namelist()}
    assert members == reference["file_sha256"]
    manifest = json.loads((output / "artifacts/submission_manifest.json").read_text())
    assert manifest["submission_sha256"] == sha(raw)
    assert manifest["file_sha256"] == members
    assert manifest["source_sha256"] == sha((EXP / f"{EXP.name}_submission.py").read_bytes())
    assert manifest["config_sha256"] == sha((EXP / "config.yaml").read_bytes())
    assert manifest["execution_finished"] is True
    assert manifest["model_generation_run"] is False
    assert manifest["task_evaluation_run"] is False
    package = EXP / "kaggle/submission"
    pulled = ROOT / "pulled"
    metadata = json.loads((pulled / "kernel-metadata.json").read_text())
    remote = json.loads((pulled / metadata["code_file"]).read_text())
    local = json.loads((package / f"{EXP.name}_submission.ipynb").read_text())

    def cell_content(nb):
        return [(c["cell_type"], "".join(c["source"])) for c in nb["cells"]]

    assert cell_content(remote) == cell_content(local)
    wanted = json.loads((package / "kernel-metadata.json").read_text())
    for key in ["id", "enable_gpu", "enable_tpu", "enable_internet", "is_private",
                "competition_sources", "model_sources", "dataset_sources", "kernel_sources",
                "docker_image"]:
        assert metadata[key] == wanted[key], key
    report = {
        "observed_at": datetime.now(UTC).isoformat(),
        "kernel": KERNEL, "kernel_version": args.kernel_version, "id_no": metadata.get("id_no"),
        "source_and_config_match": True, "all_notebook_cells_match": True,
        "output_matches_evaluated_zip": True, "manifest": manifest,
        "output_file": str((output / "submission.zip").relative_to(EXP)),
        "parser_guard_in_submission": False,
        "validation_scope": (
            "exact ZIP and members, CPU execution, recorded official compile; "
            "hidden scoring not yet checked"
        ),
    }
    save(ROOT / "result_audit.json", report)
    path = EXP / "metrics.json"
    metrics = json.loads(path.read_text())
    metrics.setdefault("evidence", {})["submission_package_v3"] = report
    save(path, metrics)
else:
    rows = [{
        "ref": str(row.ref), "date": row.date.isoformat() if row.date else None,
        "description": row.description, "file_name": row.file_name,
        "status": str(row.status), "public_score": row.public_score,
        "private_score": row.private_score, "error_description": row.error_description,
    } for row in api.competition_submissions("gemma-4-developer-agent")]
    report = {"observed_at": datetime.now(UTC).isoformat(), "submissions": rows}
    if args.stage == "before":
        path = ROOT / "submissions_before.json"
        assert not path.exists(), "Preserve the original before-submission snapshot"
        assert not any(row["description"] == MESSAGE for row in rows)
        save(path, report)
    else:
        before = json.loads((ROOT / "submissions_before.json").read_text())
        old = {row["ref"] for row in before["submissions"]}
        matches = [row for row in rows if row["ref"] not in old and row["description"] == MESSAGE]
        save(ROOT / "submissions_after.json", report)
        assert len(matches) == 1, "New submission ref is not uniquely identified"
        selected = matches[0]
        assert selected["file_name"] == "submission.zip"
        assert selected["date"] >= before["observed_at"]
        report = {"observed_at": report["observed_at"], "submission": selected,
                  "kernel": KERNEL, "kernel_version": args.kernel_version, "message": MESSAGE,
                  "submission_sha256": config["runtime"]["submission_packaging"]["archive_sha256"]}
        fixed = ROOT / "submission_identity.json"
        if fixed.exists():
            assert json.loads(fixed.read_text())["submission"]["ref"] == selected["ref"]
        else:
            save(fixed, report)
print(json.dumps(report, ensure_ascii=False, indent=2))
