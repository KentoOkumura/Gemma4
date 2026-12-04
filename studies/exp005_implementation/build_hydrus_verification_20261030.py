"""Freeze the final Hydrus output verification, keeping every producer unchanged."""

# ruff: noqa: I001
import ast
import copy
import json
from pathlib import Path

import jupytext
import yaml

import build_hydrus_teacher_20261030 as prior
from data_pipeline import digest, file_sha

EXP, ART, ROOT, execution = prior.EXP, prior.ART, prior.ROOT, prior.execution
KIND = "corpus_verify_hydrus"
PLAN = ART / "corpus_verify_hydrus_plan_20261030.json"


def main():
    assert not PLAN.exists(), "Already prepared; do not replace"
    entry, partition = prior.build_plan()
    observed = json.loads((ART / "hydrus_teacher_completion_20261030.json").read_text())
    assert observed["status"]["status"] == "COMPLETE" and observed["execution_finished"]
    document = observed["documents"]["input_manifest.json"]
    path = Path(document["path"])
    assert file_sha(path) == document["sha256"]
    manifest = json.loads(path.read_text())
    assert manifest["partition"]["task_ids"] == partition["groups"][0]["task_ids"]
    teacher_plan = json.loads(prior.PLAN_PATH.read_text())
    assert manifest["config_sha256"] == teacher_plan["config_sha256"]
    spec = {
        "name": prior.KIND,
        "kernel": observed["kernel"],
        "version": observed["version"],
        "manifest_sha256": document["sha256"],
        "config_sha256": manifest["config_sha256"],
        "revision": manifest["revision"],
        "input_sha256": digest(manifest["source_manifest"]),
        "expected_issues": 3,
        "execution_finished": True,
        "task_ids": manifest["partition"]["task_ids"],
        "teacher_examples": observed["published_teacher_examples"],
        "contract": observed["contract"],
        "contract_overrides": {},
        "partition": manifest["partition"],
    }
    prior_audit = json.loads(prior.audit.PLAN.read_text())
    plan = {
        "authorization": (
            "2026-10-30 approved Hydrus3課題の教師生成と通常の保存出力検証; "
            "完了連絡後の出力照合"
        ),
        "sources": [spec],
        "split_file_sha256": prior_audit["split_file_sha256"],
        "retained_tasks": partition["retained_tasks"],
        "retained_teacher_examples": entry["plan"]["teacher_examples"],
        "all_task_ids": prior_audit["all_task_ids"],
        "prior_verification": {
            "kernel": entry["plan"]["verification_kernel"],
            "version": entry["plan"]["verification_version"],
            "receipt_sha256": entry["verification_sha256"],
            "plan_sha256": entry["plan"]["verification_plan_sha256"],
        },
    }
    assert len(set(plan["retained_tasks"])) == len(plan["retained_tasks"]) == 5216
    assert not set(spec["task_ids"]) & set(plan["retained_tasks"])
    assert set(plan["retained_tasks"] + spec["task_ids"]) == set(plan["all_task_ids"])
    assert len(plan["all_task_ids"]) == 5219
    assert manifest["files"]["split_manifest.json"] == plan["split_file_sha256"]
    config = execution.config()
    before_runtime = copy.deepcopy(config["runtime"]["kaggle"])
    protected = copy.deepcopy(teacher_plan["protected_source_files"])
    for name in (
        f"{EXP.name}_data_hydrus.py",
        f"{EXP.name}_data_hydrus.ipynb",
        "assets/data_hydrus_config_20261030.yaml",
    ):
        protected[str(EXP / name)] = file_sha(EXP / name)
    runtime = copy.deepcopy(config["runtime"]["kaggle"][prior.audit.KIND])
    asset = EXP / "assets/corpus_verify_hydrus_config_20261030.yaml"
    runtime.update(
        kernel_id="kentookumura/exp005-hydrus-output-verify",
        kernel_sources=[spec["kernel"]],
        bootstrap_dependency_files=[
            {"source": str(asset.relative_to(ROOT)), "destination": "config.yaml"}
        ],
    )
    assert KIND not in config["experiment"]["notebooks"]
    config["runtime"]["kaggle"][KIND] = runtime
    config["experiment"]["notebooks"].append(KIND)
    frozen = copy.deepcopy(config)
    frozen["output_verification"] = {"plan": plan, "plan_sha256": digest(plan)}
    asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
    source = (EXP / f"{EXP.name}_{prior.audit.KIND}.py").read_text()
    updated = source.replace(
        "verify four new outputs and the previously preserved corpus",
        "verify the final Hydrus teacher output",
    )
    assert ast.dump(ast.parse(updated)) == ast.dump(ast.parse(source))
    destination = EXP / f"{EXP.name}_{KIND}.py"
    destination.write_text(updated)
    jupytext.write(jupytext.read(destination), destination.with_suffix(".ipynb"))
    assert all(file_sha(Path(p)) == sha for p, sha in protected.items())
    assert all(config["runtime"]["kaggle"][k] == v for k, v in before_runtime.items())
    execution.write_config(config)
    execution.save(PLAN, plan)
    execution.save(
        ART / "hydrus_verification_prepared_20261030.json",
        {
            "plan_sha256": digest(plan),
            "source_sha256": file_sha(destination),
            "config_sha256": file_sha(asset),
            "protected_files": protected,
            "verification_code_unchanged": True,
            "expected_files": observed["declared_files"],
        },
    )
    print(
        json.dumps(
            {
                "kind": KIND,
                "new_issues": 3,
                "new_teachers": spec["teacher_examples"],
                "files": observed["declared_files"],
                "plan_sha256": digest(plan),
            }
        )
    )


if __name__ == "__main__":
    main()
