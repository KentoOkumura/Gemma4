"""Freeze full-file verification of the four completed round6 outputs."""

# ruff: noqa: I001
import ast
import copy
import json
from pathlib import Path

import jupytext
import yaml

import build_output_verification_20261029 as old
import build_remaining_20261029 as previous
from data_pipeline import digest, file_sha

EXP, ART, ROOT, execution = old.EXP, old.ART, old.ROOT, old.execution
KIND = "corpus_verify_round7"
PLAN = ART / "corpus_verify_round7_plan_20261030.json"


def corrected_source(source):
    helper = (EXP / "corpus_merge.py").read_text()
    tree = ast.parse(source)
    old = next(n for n in tree.body if getattr(n, "name", "") == "checked_generation")
    new = next(n for n in ast.parse(helper).body if getattr(n, "name", "") == "checked_generation")
    lines = source.splitlines(keepends=True)
    lines[old.lineno - 1 : old.end_lineno] = [ast.get_source_segment(helper, new) + "\n"]
    updated = "".join(lines)
    updated_tree = ast.parse(updated)
    tree.body = [n for n in tree.body if n is not old]
    updated_tree.body = [
        n for n in updated_tree.body if getattr(n, "name", "") != "checked_generation"
    ]
    assert ast.dump(tree) == ast.dump(updated_tree)
    return updated


def main():
    assert not PLAN.exists(), "Already prepared; do not replace"
    observation_path = ART / "teacher_round6_observation_20261030.json"
    observed = json.loads(observation_path.read_text())
    prior = json.loads(previous.PLAN_PATH.read_text())
    prior_audit = json.loads(old.PLAN.read_text())
    entry, partition = previous.build_plan()
    assert entry["plan_sha256"] == prior["entry"]["plan_sha256"]
    assert partition == prior["partition"]
    config = execution.config()
    sources = []
    protected = copy.deepcopy(prior["protected_source_files"])
    for kind, row in sorted(observed["jobs"].items()):
        assert row["status"]["status"] == "COMPLETE" and row["execution_finished"]
        document = row["documents"]["input_manifest.json"]
        path = Path(document["path"])
        assert file_sha(path) == document["sha256"]
        manifest = json.loads(path.read_text())
        issue, sha = next(iter(row["selected_checkpoints"].items()))
        checkpoint = path.parent / f"task_audits/{issue}/issue_checkpoint.json"
        assert file_sha(checkpoint) == sha
        contract = {
            k: v for k, v in json.loads(checkpoint.read_text())["contract"].items() if k != "task"
        }
        sources.append(
            {
                "name": kind,
                "kernel": row["kernel"],
                "version": row["version"],
                "manifest_sha256": document["sha256"],
                "config_sha256": manifest["config_sha256"],
                "revision": manifest["revision"],
                "input_sha256": digest(manifest["source_manifest"]),
                "expected_issues": row["assigned_issues"],
                "execution_finished": manifest["execution_finished"],
                "task_ids": manifest["partition"]["task_ids"],
                "teacher_examples": row["published_teacher_examples"],
                "contract": contract,
                "contract_overrides": {},
                "partition": manifest["partition"],
            }
        )
        for suffix in ("py", "ipynb"):
            source = EXP / f"{EXP.name}_{kind}.{suffix}"
            protected[str(source)] = file_sha(source)
        asset = EXP / "assets" / f"{kind}_20261029.yaml"
        protected[str(asset)] = file_sha(asset)
    plan = {
        "authorization": (
            "2026-10-30 user approved 新4本の全ファイル検証とHydrus3課題の再開: 進めてください"
        ),
        "sources": sources,
        "split_file_sha256": prior_audit["split_file_sha256"],
        "retained_tasks": partition["retained_tasks"],
        "retained_teacher_examples": 1865,
        "all_task_ids": prior_audit["all_task_ids"],
    }
    assert len(sources) == 4 and sum(len(s["task_ids"]) for s in sources) == 698
    assert len(plan["retained_tasks"]) == 4518
    assert sum(s["teacher_examples"] for s in sources) == 274
    assert len(set(plan["retained_tasks"] + [t for s in sources for t in s["task_ids"]])) == 5216
    runtime = copy.deepcopy(config["runtime"]["kaggle"]["corpus_verify_round6"])
    asset = EXP / "assets/corpus_verify_round7_config_20261030.yaml"
    runtime.update(
        kernel_id="kentookumura/exp005-corpus-round7-verify",
        kernel_sources=[s["kernel"] for s in sources],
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
    source = (EXP / f"{EXP.name}_corpus_verify_round6.py").read_text()
    old.old.build.write_notebook(KIND, [corrected_source(source)])
    path = EXP / f"{EXP.name}_{KIND}.py"
    jupytext.write(jupytext.read(path), path.with_suffix(".ipynb"))
    assert all(file_sha(Path(p)) == sha for p, sha in protected.items())
    execution.write_config(config)
    execution.save(PLAN, plan)
    execution.save(
        ART / "final_preparation_20261030.json",
        {
            "authorization": plan["authorization"],
            "protected_files": protected,
            "audit_plan_sha256": digest(plan),
            "observation_sha256": file_sha(observation_path),
        },
    )
    print(
        json.dumps(
            {"kind": KIND, "new_issues": 698, "new_teachers": 274, "plan_sha256": digest(plan)}
        )
    )


if __name__ == "__main__":
    main()
