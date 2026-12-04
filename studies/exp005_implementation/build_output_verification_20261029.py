"""Freeze a new three-source full-file verification; preserve every worker version."""

# ruff: noqa: I001
import copy
import json
from pathlib import Path

import jupytext
import yaml

import build_output_verification_20261026 as old
from data_pipeline import digest, file_sha

EXP, ART, ROOT, execution = old.EXP, old.ART, old.ROOT, old.execution
KIND = "corpus_verify_round6"
PLAN = ART / "corpus_verify_round6_plan_20261029.json"


def main():
    assert not PLAN.exists(), "Preparation exists; inspect instead of replacing"
    observed = json.loads((ART / "teacher_round5_observation_20261029.json").read_text())
    previous = json.loads((ART / "teacher_remaining_plan_20261026.json").read_text())
    prior_audit = json.loads((ART / "corpus_verify_round5_plan_20261026.json").read_text())
    config = execution.config()
    sources = []
    for kind, row in observed["jobs"].items():
        if row["status"]["status"] != "COMPLETE":
            continue
        document = row["documents"]["input_manifest.json"]
        assert file_sha(Path(document["path"])) == document["sha256"]
        manifest = json.loads(Path(document["path"]).read_text())
        issue, sha = next(iter(row["selected_checkpoints"].items()))
        checkpoint = Path(document["path"]).parent / f"task_audits/{issue}/issue_checkpoint.json"
        assert file_sha(checkpoint) == sha
        contract = {k: v for k, v in json.loads(checkpoint.read_text())["contract"].items()
                    if k != "task"}
        ids = manifest["partition"]["task_ids"][:row["published_processed_issues"]]
        sources.append({
            "name": kind, "kernel": row["kernel"], "version": row["version"],
            "manifest_sha256": document["sha256"], "config_sha256": manifest["config_sha256"],
            "revision": manifest["revision"], "input_sha256": digest(manifest["source_manifest"]),
            "expected_issues": row["assigned_issues"], "task_ids": ids,
            "teacher_examples": row["published_teacher_examples"], "contract": contract,
            "contract_overrides": {}, "partition": manifest["partition"],
        })
    plan = {
        "authorization": "2026-10-29 user approved full-file verification and Hydrus repair: 進めてください",
        "sources": sources, "split_file_sha256": prior_audit["split_file_sha256"],
        "retained_tasks": previous["partition"]["retained_tasks"],
        "retained_teacher_examples": 1549, "all_task_ids": prior_audit["all_task_ids"],
    }
    assert len(sources) == 3 and sum(len(s["task_ids"]) for s in sources) == 791
    assert len(plan["retained_tasks"]) == 3727
    assert sum(s["teacher_examples"] for s in sources) == 316
    runtime = copy.deepcopy(config["runtime"]["kaggle"]["corpus_verify_round5"])
    asset = EXP / "assets/corpus_verify_round6_config_20261029.yaml"
    runtime.update(kernel_id="kentookumura/exp005-corpus-round6-verify",
                   kernel_sources=[s["kernel"] for s in sources],
                   bootstrap_dependency_files=[{"source": str(asset.relative_to(ROOT)),
                                                "destination": "config.yaml"}])
    config["runtime"]["kaggle"][KIND] = runtime
    config["experiment"]["notebooks"].append(KIND)
    frozen = copy.deepcopy(config)
    frozen["output_verification"] = {"plan": plan, "plan_sha256": digest(plan)}
    asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
    source = (EXP / f"{EXP.name}_corpus_verify_round5.py").read_text()
    old.build.write_notebook(KIND, [source])
    path = EXP / f"{EXP.name}_{KIND}.py"
    jupytext.write(jupytext.read(path), path.with_suffix(".ipynb"))
    execution.write_config(config)
    execution.save(PLAN, plan)
    print(json.dumps({"kind": KIND, "plan_sha256": digest(plan), "new_issues": 791,
                      "new_teachers": 316}))


if __name__ == "__main__":
    main()
