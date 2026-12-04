"""Resume exactly the three Hydrus tasks after the four new outputs are verified."""

# ruff: noqa: I001
import ast
import copy
import json
from pathlib import Path

import jupytext
import yaml

import build_experiment as build
import build_final_verification_20261030 as audit
import build_remaining_20261029 as previous
from corpus_parallel import parallel_config_digest, partition_corpus_tasks
from data_pipeline import digest, file_sha

EXP, ART, ROOT, execution = audit.EXP, audit.ART, audit.ROOT, audit.execution
KIND = "data_hydrus"
PLAN_PATH = ART / "hydrus_teacher_plan_20261030.json"


def build_plan():
    job = json.loads((ART / "corpus_verify_round7_run_20261030.json").read_text())
    verified_plan = json.loads(audit.PLAN.read_text())
    proof_path = (
        ART / "corpus_verify_round7_output_20261030/artifacts/output_verification/verification.json"
    )
    proof = json.loads(proof_path.read_text())
    prior = json.loads(previous.PLAN_PATH.read_text())
    prior_entry, prior_partition = previous.build_plan()
    assert prior_entry["plan_sha256"] == prior["entry"]["plan_sha256"]
    assert prior_partition == prior["partition"]
    assert job["phase"] == "complete" and job["version"] == 2
    assert job["observation"]["version_status"]["status"] == "COMPLETE"
    assert job["observation"]["matches_latest_version"]
    assert file_sha(proof_path) == job["proof_sha256"]
    assert proof["all_files_verified"] and proof["plan_sha256"] == digest(verified_plan)
    assert verified_plan["retained_tasks"] == prior_partition["retained_tasks"]
    assert proof["retained_processed_issues"] == len(verified_plan["retained_tasks"]) == 4518
    assert (proof["published_processed_issues"], proof["published_teacher_examples"]) == (
        5216,
        2139,
    )
    for spec, receipt in zip(verified_plan["sources"], proof["source_receipts"], strict=True):
        assert all(
            receipt[k] == spec[k]
            for k in ("kernel", "version", "manifest_sha256", "task_ids", "teacher_examples")
        )
        assert receipt["all_files_verified"] and receipt["manifest_itself_verified"]
    retained = verified_plan["retained_tasks"] + [
        issue for receipt in proof["source_receipts"] for issue in receipt["task_ids"]
    ]
    partition = partition_corpus_tasks(
        [{"instance_id": issue} for issue in verified_plan["all_task_ids"]], retained, 1, []
    )
    assert partition["remaining_issues"] == 3
    assert set(partition["groups"][0]["task_ids"]) == {
        f"http-apis__hydrus-{i}" for i in (590, 591, 593)
    }
    plan = {
        "authorization": verified_plan["authorization"],
        "source_outputs_kept_intact": True,
        "verification_kernel": job["kernel"],
        "verification_version": job["version"],
        "verification_plan_sha256": proof["plan_sha256"],
        "base_preservation": prior_entry["plan"]["base_preservation"],
        "prior_verification": {
            "plan": prior_entry["plan"],
            "plan_sha256": prior_entry["plan_sha256"],
            "verification_sha256": prior_entry["verification_sha256"],
        },
        "base_retained_tasks": verified_plan["retained_tasks"],
        "base_retained_task_ids_sha256": digest(verified_plan["retained_tasks"]),
        "verified_sources": [
            {
                k: r[k]
                for k in (
                    "kernel",
                    "version",
                    "manifest_sha256",
                    "processed_issues",
                    "teacher_examples",
                )
            }
            for r in proof["source_receipts"]
        ],
        "processed_issues": 5216,
        "teacher_examples": 2139,
        "expected_issues": 5219,
        "worker_count": 1,
        "reserved_tasks": [],
        "task_order_sha256": partition["task_order_sha256"],
    }
    return {
        "plan": plan,
        "plan_sha256": digest(plan),
        "input_root": "/kaggle/input",
        "verification_sha256": file_sha(proof_path),
        "partitions_sha256": digest(partition),
    }, partition


def main():
    assert not PLAN_PATH.exists(), "Prepared already; do not replace"
    entry, partition = build_plan()
    config = execution.config()
    before = copy.deepcopy(config)
    template_path = EXP / f"{EXP.name}_data_round6_001.py"
    template = yaml.safe_load((EXP / "assets/data_round6_001_20261029.yaml").read_text())
    diagnostic = yaml.safe_load((EXP / "assets/hydrus_diagnostic_config_20261029.yaml").read_text())
    policy = diagnostic["external_data"]["hydrus_offline_vocabulary"]
    assert set(policy["tasks"]) == set(partition["groups"][0]["task_ids"])
    frozen = copy.deepcopy(template)
    frozen["external_data"]["hydrus_offline_vocabulary"] = copy.deepcopy(policy)
    entry["consumer_config_sha256"] = parallel_config_digest(frozen)
    frozen["external_data"]["corpus_parallel"] = copy.deepcopy(entry)
    runtime = copy.deepcopy(config["runtime"]["kaggle"]["data_round6_001"])
    runtime["kernel_id"] = "kentookumura/exp005-hydrus-teacher"
    runtime["kernel_sources"] = [
        k for k in runtime["kernel_sources"] if k != "kentookumura/exp005-corpus-round6-verify"
    ] + [entry["plan"]["verification_kernel"]]
    runtime["bootstrap_files"] = [f"{EXP.name}_{KIND}.py"]
    asset = EXP / "assets/data_hydrus_config_20261030.yaml"
    files = [
        EXP / policy["directory"] / "manifest.json",
        EXP / policy["directory"] / "hydra-core.jsonld",
        EXP / policy["plugin"],
    ]
    runtime["bootstrap_dependency_files"] = [
        {"source": str(asset.relative_to(ROOT)), "destination": "config.yaml"},
        *[
            {"source": str(p.relative_to(ROOT)), "destination": str(p.relative_to(EXP))}
            for p in files
        ],
    ]
    assert KIND not in config["experiment"]["notebooks"]
    config["runtime"]["kaggle"][KIND] = runtime
    config["experiment"]["notebooks"].append(KIND)
    frozen["runtime"]["kaggle"][KIND] = copy.deepcopy(runtime)
    assert parallel_config_digest(frozen) == entry["consumer_config_sha256"]
    asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
    source = template_path.read_text().replace(template_path.name, f"{EXP.name}_{KIND}.py")
    needle = '        print(\n            json.dumps(\n                {"stage": "test_started"'
    assert source.count(needle) == 1
    source = source.replace(
        needle,
        "        env = hydrus_test_environment(self.task, self.settings, env, output)\n" + needle,
    )
    marker = "# %% [markdown]\n# ## Verified saved corpus and assigned task range"
    assert source.count(marker) == 1
    source = source.replace(
        marker,
        "# %% [markdown]\n# ## Fixed offline Hydrus vocabulary\n\n# %%\n"
        + build.extract(EXP / "hydrus_offline.py")
        + "\n"
        + marker,
    )
    build.write_notebook(KIND, [source])
    path = EXP / f"{EXP.name}_{KIND}.py"
    jupytext.write(jupytext.read(path), path.with_suffix(".ipynb"))
    original_defs = {
        n.name: ast.dump(n, include_attributes=False)
        for n in ast.parse(template_path.read_text()).body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    }
    current_defs = {
        n.name: ast.dump(n, include_attributes=False)
        for n in ast.parse(path.read_text().replace(path.name, template_path.name)).body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    }
    assert set(current_defs) == set(original_defs) | {"hydrus_test_environment"}
    assert all(current_defs[k] == v for k, v in original_defs.items() if k != "ExternalEnvironment")
    protected = json.loads((ART / "final_preparation_20261030.json").read_text())["protected_files"]
    assert all(file_sha(Path(p)) == sha for p, sha in protected.items())
    assert all(config["runtime"]["kaggle"][k] == v for k, v in before["runtime"]["kaggle"].items())
    execution.write_config(config)
    execution.save(
        PLAN_PATH,
        {
            "entry": entry,
            "partition": partition,
            "kind": KIND,
            "protected_source_files": protected,
            "template": str(template_path),
            "source_sha256": file_sha(path),
            "config_sha256": file_sha(asset),
            "vocabulary_policy": policy,
            "additional_retry_authorized": False,
        },
    )
    print(
        json.dumps(
            {
                "kind": KIND,
                "tasks": partition["groups"][0]["task_ids"],
                "source_sha256": file_sha(path),
                "pushed": False,
            }
        )
    )


if __name__ == "__main__":
    main()
