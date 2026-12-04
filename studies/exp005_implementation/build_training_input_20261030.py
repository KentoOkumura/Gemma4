"""Pin all completed teacher generations and build a CPU assembly Notebook."""

# ruff: noqa: I001
import ast
import copy
import json
from pathlib import Path

import jupytext
import yaml

import build_experiment as build
import build_hydrus_verification_20261030 as previous
from data_pipeline import digest, file_sha

EXP, ART, ROOT, execution = previous.EXP, previous.ART, previous.ROOT, previous.execution
KIND = "corpus_training_input"
PLAN = ART / "training_input_plan_20261030.json"
PREPARED = ART / "training_input_prepared_20261030.json"


def build_plan():
    final = json.loads((ART / "hydrus_final_assessment_20261030.json").read_text())
    assert final["all_teacher_outputs_verified"] and final["verified_processed_issues"] == 5219
    previous.prior.build_plan()
    base_plan = json.loads((ART / "corpus_four_plan_20261025.json").read_text())
    base_dir = ART / "corpus_four_verified_20261025/artifacts/corpus_saved"
    base_proof = json.loads((base_dir / "verification.json").read_text())
    partition = json.loads((base_dir / "partitions.json").read_text())
    assert base_proof["merge_plan_sha256"] == digest(base_plan)
    assert base_proof["partitions_sha256"] == file_sha(base_dir / "partitions.json")
    assert base_proof["all_files_verified"] and base_proof["processed_issues"] == 3107
    contracts = {
        issue: s["contract_overrides"].get(issue, s["contract"])
        for s in base_plan["sources"]
        for issue in s["task_ids"]
    }
    assert set(contracts) == set(partition["retained_tasks"])
    sources = [
        {
            "name": "preserved3107",
            "kernel": "kentookumura/exp005-corpus-round4-preserve",
            "version": 1,
            "output_path": "artifacts/corpus_saved",
            "manifest_sha256": base_proof["manifest_sha256"],
            "config_sha256": digest(base_plan),
            "revision": base_plan["revision"],
            "input_sha256": base_plan["input_sha256"],
            "expected_issues": 5219,
            "execution_finished": False,
            "task_ids": partition["retained_tasks"],
            "teacher_examples": 1301,
            "contract": base_plan["sources"][0]["contract"],
            "contract_overrides": contracts,
        }
    ]
    receipts = [
        {
            "kernel": sources[0]["kernel"],
            "version": 1,
            "receipt_sha256": file_sha(base_dir / "verification.json"),
        }
    ]
    all_ids = None
    for kind, date in (
        ("corpus_verify_round5", "20261026"),
        ("corpus_verify_round6", "20261029"),
        ("corpus_verify_round7", "20261030"),
        ("corpus_verify_hydrus", "20261030"),
    ):
        plan = json.loads((ART / f"{kind}_plan_{date}.json").read_text())
        state = json.loads((ART / f"{kind}_run_{date}.json").read_text())
        path = ART / f"{kind}_output_{date}/artifacts/output_verification/verification.json"
        proof = json.loads(path.read_text())
        assert state["phase"] == "complete" and state["proof_sha256"] == file_sha(path)
        assert proof["plan_sha256"] == digest(plan) and proof["all_files_verified"]
        assert plan["split_file_sha256"] == base_plan["split_file_sha256"]
        assert set(plan["retained_tasks"]) == {i for s in sources for i in s["task_ids"]}
        assert plan["retained_teacher_examples"] == sum(s["teacher_examples"] for s in sources)
        if all_ids is not None:
            assert all_ids == plan["all_task_ids"]
        all_ids = plan["all_task_ids"]
        for spec, receipt in zip(plan["sources"], proof["source_receipts"], strict=True):
            assert all(
                receipt[k] == spec[k]
                for k in ("kernel", "version", "manifest_sha256", "task_ids", "teacher_examples")
            )
            assert receipt["all_files_verified"] and receipt["manifest_itself_verified"]
            sources.append({**spec, "output_path": "artifacts/corpus"})
        receipts.append(
            {
                "kernel": state["kernel"],
                "version": state["version"],
                "receipt_sha256": file_sha(path),
            }
        )
    ids = [i for s in sources for i in s["task_ids"]]
    assert len(ids) == len(set(ids)) == len(all_ids) == 5219 and set(ids) == set(all_ids)
    assert sum(s["teacher_examples"] for s in sources) == 2148
    config = execution.config()
    assert config["training"]["max_tokens"] == config["teacher"]["max_tokens"] == 8192
    return {
        "authorization": (
            "2026-10-30 user approved 教師データの統合と学習入力の確認: 進めてください"
        ),
        "sources": sources,
        "verification_receipts": receipts,
        "split_file_sha256": base_plan["split_file_sha256"],
        "all_task_ids": all_ids,
        "revision": base_plan["revision"],
        "expected_issues": 5219,
        "teacher_examples": 2148,
        "max_tokens": config["training"]["max_tokens"],
        "training_config_sha256": digest(config["training"]),
    }


def definitions(path, names):
    source = path.read_text()
    nodes = [
        n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name in names
    ]
    assert len(nodes) == len(names)
    return "\n\n".join(ast.get_source_segment(source, n) for n in nodes)


def main():
    assert not PLAN.exists(), "Already built; do not replace"
    plan = build_plan()
    config = execution.config()
    protected = {str(p): file_sha(p) for p in EXP.glob(f"{EXP.name}_*.py")}
    protected.update({str(p): file_sha(p) for p in EXP.glob(f"{EXP.name}_*.ipynb")})
    old_runtime = copy.deepcopy(config["runtime"]["kaggle"])
    runtime = copy.deepcopy(old_runtime["corpus_verify_hydrus"])
    asset = EXP / "assets/corpus_training_input_config_20261030.yaml"
    runtime.update(
        kernel_id="kentookumura/exp005-corpus-training-input",
        kernel_sources=[s["kernel"] for s in plan["sources"]],
        bootstrap_dependency_files=[
            {"source": str(asset.relative_to(ROOT)), "destination": "config.yaml"}
        ],
    )
    assert KIND not in config["experiment"]["notebooks"]
    config["experiment"]["notebooks"].append(KIND)
    config["runtime"]["kaggle"][KIND] = runtime
    frozen = copy.deepcopy(config)
    frozen["corpus_training_input"] = {"plan": plan, "plan_sha256": digest(plan)}
    asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
    template = (EXP / f"{EXP.name}_corpus_verify_hydrus.py").read_text()
    template = template[: template.index("def verify_generations(")]
    template = template.replace(
        "verify the final Hydrus teacher output",
        "assemble the verified teacher corpus for training",
    )
    sections = [
        template,
        definitions(EXP / "training.py", {"validate_rows", "verify_input_manifest"}),
        definitions(
            EXP / "corpus_training_input.py",
            {"locate_training_sources", "validate_training_examples", "assemble_training_corpus"},
        ),
        """
# %% [markdown]
# ## Assemble fixed outputs and validate the training input

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Corpus assembly must run on Kaggle")
    ENTRY = yaml.safe_load(Path("config.yaml").read_text())["corpus_training_input"]
    PLAN = ENTRY["plan"]
    if digest(PLAN) != ENTRY["plan_sha256"]:
        raise ValueError("training_assembly_plan_mismatch")
    print(json.dumps({"stage": "training_input_sources",
                      "sources": len(PLAN["sources"])}), flush=True)
    SOURCES = locate_training_sources("/kaggle/input", PLAN["sources"])
    OUTPUT = Path("artifacts/training_corpus")
    PROOF = assemble_training_corpus(SOURCES, OUTPUT, PLAN)
    save_json(Path("artifacts/training_input_verification.json"), PROOF)

# %% [markdown]
# ## Verified input receipt; training has not started

# %%
if __name__ == "__main__":
    print(json.dumps({"stage": "training_input_verified", **PROOF}), flush=True)
""",
    ]
    build.write_notebook(KIND, sections)
    source = EXP / f"{EXP.name}_{KIND}.py"
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    assert all(file_sha(Path(p)) == h for p, h in protected.items())
    assert all(config["runtime"]["kaggle"][k] == v for k, v in old_runtime.items())
    execution.write_config(config)
    execution.save(PLAN, plan)
    execution.save(
        PREPARED,
        {
            "protected_files": protected,
            "source_sha256": file_sha(source),
            "config_sha256": file_sha(asset),
            "plan_sha256": digest(plan),
        },
    )
    print(
        json.dumps(
            {
                "sources": len(plan["sources"]),
                "issues": 5219,
                "teachers": 2148,
                "input_identities": len({s["input_sha256"] for s in plan["sources"]}),
                "plan_sha256": digest(plan),
            }
        )
    )


if __name__ == "__main__":
    main()
