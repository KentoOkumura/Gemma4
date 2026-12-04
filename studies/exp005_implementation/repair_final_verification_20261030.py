"""Preserve failed v1 evidence and prepare the same audit for an approved retry."""

# ruff: noqa: I001
import copy
import json
import shutil
from pathlib import Path

import jupytext
import yaml

import build_final_verification_20261030 as build
import run_audits_20261026 as runner
from data_pipeline import digest, file_sha

EXP, ART, execution = build.EXP, build.ART, build.execution
KIND = build.KIND
REPAIR = ART / "corpus_verify_round7_repair_20261030.json"


def main():
    assert not REPAIR.exists(), "Repair already prepared; inspect instead of replacing"
    state_path = ART / "corpus_verify_round7_run_20261030.json"
    state = json.loads(state_path.read_text())
    assert state["version"] == 1
    assert state["observation"]["version_status"]["status"] == "ERROR"
    log = Path(state["log"]["path"])
    assert file_sha(log) == state["log"]["sha256"]
    assert "merge_generation_identity_mismatch" in log.read_text()
    source = EXP / f"{EXP.name}_{KIND}.py"
    asset = EXP / "assets/corpus_verify_round7_config_20261030.yaml"
    package = EXP / "kaggle" / KIND
    backup = ART / "corpus_verify_round7_failed_v1_20261030"
    assert not backup.exists()
    backup.mkdir()
    snapshots = {}
    for path in (state_path, build.PLAN, source, source.with_suffix(".ipynb"), asset, log):
        shutil.copy2(path, backup / path.name)
        snapshots[str(path)] = file_sha(path)
    shutil.copytree(package, backup / "package")
    assert file_sha(source) == state["source_sha256"]
    assert file_sha(package / state["metadata"]["code_file"]) == state["package_sha256"]
    plan = json.loads(build.PLAN.read_text())
    original_plan = copy.deepcopy(plan)
    observed = json.loads((ART / "teacher_round6_observation_20261030.json").read_text())
    for spec in plan["sources"]:
        row = observed["jobs"][spec["name"]]
        manifest_path = Path(row["documents"]["input_manifest.json"]["path"])
        assert file_sha(manifest_path) == spec["manifest_sha256"]
        manifest = json.loads(manifest_path.read_text())
        assert manifest["execution_finished"] is True
        assert manifest["processed_issues"] == manifest["expected_issues"] == len(spec["task_ids"])
        spec["execution_finished"] = True
    stripped = copy.deepcopy(plan)
    for spec in stripped["sources"]:
        del spec["execution_finished"]
    assert stripped == original_plan
    source.write_text(build.corrected_source(source.read_text()))
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    frozen = yaml.safe_load(asset.read_text())
    frozen["output_verification"] = {"plan": plan, "plan_sha256": digest(plan)}
    asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
    execution.save(build.PLAN, plan)
    preparation_path = ART / "final_preparation_20261030.json"
    preparation = json.loads(preparation_path.read_text())
    assert all(file_sha(Path(p)) == sha for p, sha in preparation["protected_files"].items())
    preparation["audit_plan_sha256"] = digest(plan)
    preparation["v1_audit_plan_sha256"] = digest(original_plan)
    preparation["repair_evidence"] = str(REPAIR)
    execution.save(preparation_path, preparation)
    state["phase"] = "failed_validation_code_retry_not_authorized"
    state["repair_evidence"] = str(REPAIR)
    execution.save(state_path, state)
    repair = {
        "at_jst": runner.chain.now(),
        "kernel": state["kernel"],
        "failed_version": 1,
        "proposed_version": 2,
        "phase": "fixed_pending_checks_and_retry_approval",
        "retry_authorized": False,
        "failure": (
            "Complete source manifests were incorrectly rejected by a partial-only validator"
        ),
        "failed_observation": state["observation"],
        "failed_at_jst": state["observed_at_jst"],
        "v1_snapshot_directory": str(backup),
        "v1_snapshot_sha256": snapshots,
        "v1_plan_sha256": digest(original_plan),
        "corrected_plan_sha256": digest(plan),
        "source_manifests_unchanged": True,
        "protected_files_unchanged": True,
        "full_file_verification_complete": False,
        "hydrus_teacher_started": False,
        "tests": {},
    }
    execution.save(REPAIR, repair)
    print(json.dumps({k: v for k, v in repair.items() if not isinstance(v, dict)}))


if __name__ == "__main__":
    main()
