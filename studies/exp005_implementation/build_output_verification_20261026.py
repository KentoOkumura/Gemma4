"""Prepare one CPU full-file audit of new published outputs, without teacher retries."""

# Imports initialize the experiment path.
# ruff: noqa: I001
import ast
import copy
import json

import jupytext
import yaml

import build_experiment as build
import run_corpus_four_20261025 as run
from data_pipeline import digest, file_sha

EXP, ART, ROOT = run.EXP, run.ART, run.old.chain.repair.execution.ROOT
KIND = "corpus_verify_round5"
PLAN = ART / "corpus_verify_round5_plan_20261026.json"
execution = run.old.chain.repair.execution


def definitions(path, names):
    source = path.read_text()
    selected = [
        ast.get_source_segment(source, node)
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    assert len(selected) == len(names)
    return "\n\n".join(selected)


def main():
    assert not PLAN.exists()
    config = execution.config()
    before = copy.deepcopy(config)
    obs = json.loads((ART / "teacher_round4_observation_20261026.json").read_text())
    assessment = json.loads((ART / "teacher_round4_assessment_20261026.json").read_text())
    previous = json.loads((ART / "corpus_four_plan_20261025.json").read_text())
    first = json.loads(
        (
            ART / "corpus_parallel_saved_v1_20261023/artifacts/corpus_saved/partitions.json"
        ).read_text()
    )
    sources = []
    for index in range(1, 5):
        kind = f"data_worker_{index:03d}"
        row, observation = assessment["workers"][kind], obs["jobs"][kind]
        manifest = observation["documents"]["input_manifest.json"]["value"]
        assert row["status"] == "COMPLETE"
        contract = {}
        if row["saved_processed_issues"]:
            issue = next(iter(row["selected_checkpoints"]))
            path = (
                ART
                / f"teacher_round4_outputs_20261026/{kind}-v{row['version']}"
                / f"artifacts/corpus/task_audits/{issue}/issue_checkpoint.json"
            )
            assert file_sha(path) == row["selected_checkpoints"][issue]
            contract = {
                k: v for k, v in json.loads(path.read_text())["contract"].items() if k != "task"
            }
            assert contract["source"] == file_sha(EXP / f"{EXP.name}_{kind}.py")
        sources.append(
            {
                "name": kind,
                "kernel": observation["kernel"],
                "version": row["version"],
                "manifest_sha256": row["manifest_sha256"],
                "config_sha256": manifest["config_sha256"],
                "revision": manifest["revision"],
                "input_sha256": digest(manifest["source_manifest"]),
                "expected_issues": row["assigned_issues"],
                "task_ids": observation["log"]["task_ids"],
                "teacher_examples": row["teacher_examples"],
                "contract": contract,
                "contract_overrides": {},
                "partition": manifest["partition"],
            }
        )
    plan = {
        "authorization": "2026-10-26 user: 新出力の全ファイル検証と005の原因調査を進めてください",
        "sources": sources,
        "split_file_sha256": previous["split_file_sha256"],
        "retained_tasks": [i for s in previous["sources"] for i in s["task_ids"]],
        "retained_teacher_examples": 1301,
        "all_task_ids": first["retained_tasks"]
        + [i for g in first["groups"] for i in g["task_ids"]],
    }
    assert len(plan["retained_tasks"]) == 3107
    assert sum(len(s["task_ids"]) for s in sources) == 620
    runtime = copy.deepcopy(config["runtime"]["kaggle"]["corpus_saved_round4"])
    runtime.update(
        kernel_id="kentookumura/exp005-corpus-round5-verify",
        kernel_sources=[s["kernel"] for s in sources],
    )
    asset = EXP / "assets/corpus_verify_round5_config_20261026.yaml"
    runtime["bootstrap_dependency_files"] = [
        {"source": str(asset.relative_to(ROOT)), "destination": "config.yaml"}
    ]
    config["runtime"]["kaggle"][KIND] = runtime
    config["experiment"]["notebooks"].append(KIND)
    frozen = copy.deepcopy(config)
    frozen["output_verification"] = {"plan": plan, "plan_sha256": digest(plan)}
    asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
    source = (EXP / f"{EXP.name}_corpus_saved_round4.py").read_text()
    source = source[: source.index("def merge_corpora(")]
    source = source.replace("import shutil\n", "")
    # Keep only functions needed by this audit; no copying or partition changes.
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    for node in reversed(tree.body):
        if isinstance(node, ast.FunctionDef) and node.name == "partition_corpus_tasks":
            del lines[node.lineno - 1 : node.end_lineno]
    source = "".join(lines)
    source += definitions(EXP / "corpus_verify.py", ["verify_generations"])
    source += """

# %% [markdown]
# ## Full-file verification of pinned published outputs

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full verification must run on Kaggle")
    ENTRY = yaml.safe_load(Path("config.yaml").read_text())["output_verification"]
    PLAN = ENTRY["plan"]
    if digest(PLAN) != ENTRY["plan_sha256"]:
        raise ValueError("verification_plan_mismatch")
    print(json.dumps({"stage": "verification_inputs_start",
                      "plan_sha256": digest(PLAN)}), flush=True)
    SOURCES = [locate_corpus_manifest("/kaggle/input", spec["manifest_sha256"])
               for spec in PLAN["sources"]]
    PROOF = verify_generations(SOURCES, PLAN)
    save_json(Path("artifacts/output_verification/verification.json"), PROOF)

# %% [markdown]
# ## Receipt

# %%
if __name__ == "__main__":
    print(json.dumps(PROOF), flush=True)
"""
    build.write_notebook(KIND, [source])
    path = EXP / f"{EXP.name}_{KIND}.py"
    jupytext.write(jupytext.read(path), path.with_suffix(".ipynb"))
    assert all(
        config["runtime"]["kaggle"][f"data_worker_{i:03d}"]
        == before["runtime"]["kaggle"][f"data_worker_{i:03d}"]
        for i in range(1, 6)
    )
    execution.write_config(config)
    execution.save(PLAN, plan)
    print(
        json.dumps(
            {"kind": KIND, "plan_sha256": digest(plan), "new_issues": 620, "new_teachers": 248}
        )
    )


if __name__ == "__main__":
    main()
