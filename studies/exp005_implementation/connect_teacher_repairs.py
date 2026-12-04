"""Connect only SHA-verified repair outputs; retain all completed job states."""

import ast
import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import jupytext

import build_experiment as build
import run_environment_repair as repair

EXP, ART = repair.EXP, repair.execution.ARTIFACTS


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with repair.execution.execution_lock(ART / "execution.lock"):
    protected = {
        name: sha(ART / name) for name in (
            "teacher_preparation_state.json", "dependency_parallel_state.json",
            "environment_repair_run_20261020.json", "environment_compatibility_run_20261020.json",
            "environment_compatibility_continuation.json",
        )
    }
    state = json.loads((ART / "teacher_preparation_state.json").read_text())
    assert state["data"]["phase"] == "blocked" and state["data"]["version"] == 3
    sphinx = json.loads((ART / "sphinx_test_node_reassessment_20261020.json").read_text())
    assert sphinx["environment_verified_after_name_correction"]
    compatibility = json.loads((ART / "env_compat_verify_v1_results_20261020.json").read_text())
    assert next(r for r in compatibility["records"] if r["instance_id"] == "qiskit__qiskit-terra-5662")[
        "environment_verified"
    ]
    old = json.loads((ART / "env_verify_v2_assessment_20261020.json").read_text())
    # Original v2 summary is the signed-by-content source for Meltano's verdict.
    verify_root = ART / "kaggle_outputs/env_verify-v2/artifacts/environment_verification"
    summary_path = verify_root / "summary.json"
    verify_manifest = json.loads((verify_root / "input_manifest.json").read_text())
    assert sha(summary_path) == verify_manifest["files"]["summary.json"]
    summary = json.loads(summary_path.read_text())
    assert next(t for t in summary["tasks"] if t["instance_id"] == "meltano__sdk-1881")[
        "environment_verified"
    ]
    config = repair.execution.config()
    entries = []
    proof_paths = [summary_path, verify_root / "input_manifest.json"]
    for state_name, kind, key, issues in (
        ("environment_repair_run_20261020.json", "env_prepare", "environment_repair", ["meltano__sdk-1881"]),
        ("environment_compatibility_run_20261020.json", "env_compat_prepare", "environment_compatibility_repair",
         ["tox-dev__sphinx-autodoc-typehints-474", "qiskit__qiskit-terra-5662"]),
    ):
        job = json.loads((ART / state_name).read_text())["jobs"][kind]
        assert job["version"] == 1 and job["phase"] == "verified"
        root = Path(job["output"]) / "artifacts/environment_repair"
        manifest_path, proof_path = root / "input_manifest.json", root / "verification.json"
        manifest = json.loads(manifest_path.read_text())
        proof = json.loads(proof_path.read_text())
        plan = config["external_data"][key]
        assert sha(manifest_path) == proof["manifest_sha256"] == job["manifest_sha256"]
        assert proof["all_files_verified"] and proof["verified_files"] == len(manifest["files"])
        assert manifest["plan_sha256"] == plan["plan_sha256"]
        assert manifest["preparation_source_sha256"] == plan["next_preparation_source_sha256"]
        assert set(issues) <= set(manifest["ready_tasks"])
        for issue in issues:
            receipt_path = root / "dependency_receipts" / (issue + ".json")
            assert sha(receipt_path) == manifest["files"]["dependency_receipts/" + issue + ".json"]
            receipt = json.loads(receipt_path.read_text())
            assert receipt["ready"] and receipt["offline_install_verified"]
            assert receipt["repair_plan_sha256"] == plan["plan_sha256"]
            proof_paths.append(receipt_path)
        entries.append({
            "plan_key": key, "manifest_sha256": sha(manifest_path), "task_ids": issues,
            "kernel": job["metadata"]["id"], "version": 1,
        })
        proof_paths.extend([manifest_path, proof_path])
    config["external_data"]["verified_environment_repairs"] = entries
    # The old corpus was produced under different input/code contracts.
    assert not config["external_data"].get("resume_dir")
    for kind in ("data", "inference"):
        sources = config["runtime"]["kaggle"][kind]["kernel_sources"]
        for entry in entries:
            if entry["kernel"] not in sources:
                sources.append(entry["kernel"])
    repair.execution.write_config(config)
    build.build_data()
    build.build_inference()
    for kind in ("data", "inference"):
        path = EXP / f"{EXP.name}_{kind}.py"
        notebook = jupytext.read(path)
        jupytext.write(notebook, path.with_suffix(".ipynb"))
        code = "\n\n".join(cell.source for cell in notebook.cells if cell.cell_type == "code")
        assert ast.dump(ast.parse(code)) == ast.dump(ast.parse(path.read_text()))
    assert all(sha(ART / name) == digest for name, digest in protected.items())
    output = {
        "at_jst": datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
        "authorization": "2026-10-20 user: 次に進んでください after Sphinx repair",
        "verified_environment_repairs": entries,
        "preserved_state_sha256": protected,
        "local_proof_sha256": {str(p): sha(p) for p in proof_paths},
        "source_sha256": {
            name: sha(EXP / name) for name in (
                "environment.py", "environment_repair.py", "dependency_inputs.py",
                f"{EXP.name}_data.py", f"{EXP.name}_data.ipynb",
                f"{EXP.name}_inference.py", f"{EXP.name}_inference.ipynb",
            )
        },
        "data_retry_pushed": False,
        "recurring_monitor": "PAUSED",
        "scope": "Full original task split with three verified repair inputs; other task environments remain unproven.",
    }
    repair.execution.save(ART / "teacher_repair_connection_20261020.json", output)
    print(json.dumps({"repair_inputs": entries, "preserved_job_states": True}, indent=2))
