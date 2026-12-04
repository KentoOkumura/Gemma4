"""Prepare round-three preservation using the sealed prior merge and four new outputs."""

# ruff: noqa: I001
import copy
import json
import os

import jupytext
import yaml

import run_corpus_parallel_20261023 as chain
from corpus_parallel import parallel_config_digest
from data_pipeline import digest, file_sha

EXP, ART = chain.EXP, chain.ART
KIND = "corpus_saved_round3"
PLAN = ART / "corpus_continuation_plan_20261025.json"
AUTHORIZATION = (
    "2026-10-25 user: 4本の保存出力をKaggle上で全ファイル検証して、"
    "001を含む残り2,832課題の教師生成を5本並列で再開してください。"
)


def main():
    os.environ["RUFF_CACHE_DIR"] = "/tmp/ruff-cache"
    assert not PLAN.exists(), "Preparation already recorded; do not overwrite it"
    config = chain.repair.execution.config()
    original = copy.deepcopy(config)
    entry = config["external_data"]["corpus_parallel"]
    previous_plan = json.loads((ART / "corpus_continuation_plan_20261024.json").read_text())
    assessment = json.loads((ART / "teacher_workers_end_assessment_20261025.json").read_text())
    observation = json.loads((ART / "teacher_workers_end_observation_20261025.json").read_text())
    base_path = ART / "corpus_continuation_verified_20261024/artifacts/corpus_saved"
    proof = json.loads((base_path / "verification.json").read_text())
    partitions = json.loads((base_path / "partitions.json").read_text())
    assert proof["merge_plan_sha256"] == digest(previous_plan)
    assert file_sha(base_path / "verification.json") == entry["verification_sha256"]
    assert file_sha(base_path / "partitions.json") == entry["partitions_sha256"]
    assert proof["all_files_verified"] and proof["processed_issues"] == 1611
    inherited_contracts = {
        issue: spec["contract_overrides"].get(issue, spec["contract"])
        for spec in previous_plan["sources"]
        for issue in spec["task_ids"]
    }
    assert set(inherited_contracts) == set(partitions["retained_tasks"])
    base_kernel = config["runtime"]["kaggle"][entry["preservation_kind"]]["kernel_id"]
    sources = [
        {
            "name": "base1611",
            "kernel": base_kernel,
            "version": 1,
            "manifest_sha256": proof["manifest_sha256"],
            "config_sha256": digest(previous_plan),
            "revision": previous_plan["revision"],
            "input_sha256": previous_plan["input_sha256"],
            "expected_issues": 5219,
            "task_ids": partitions["retained_tasks"],
            "teacher_examples": 751,
            "contract": previous_plan["sources"][0]["contract"],
            "contract_overrides": inherited_contracts,
        }
    ]
    workers = []
    snapshots = ART / "corpus_continuation_previous_20261025"
    snapshots.mkdir(exist_ok=True)
    chain.repair.execution.save(snapshots / "config.json", original)
    for kind, result in sorted(assessment["workers"].items()):
        obs = observation["jobs"][kind]
        runtime = config["runtime"]["kaggle"][kind]
        bootstrap = next(
            x["source"]
            for x in runtime["bootstrap_dependency_files"]
            if x["destination"] == "config.yaml"
        )
        sent = chain.repair.execution.ROOT / bootstrap
        (snapshots / f"{kind}.yaml").write_bytes(sent.read_bytes())
        workers.append(
            {
                "name": kind,
                "kernel": obs["kernel"],
                "version": result["version"],
                "expected_previous_status": result["status"],
                "source_sha256": file_sha(EXP / f"{EXP.name}_{kind}.py"),
                "config_file_sha256": file_sha(sent),
                "additional_retry_authorized": False,
            }
        )
        if result["status"] == "CANCEL_ACKNOWLEDGED":
            assert kind == "data_worker_001" and result["saved_processed_issues"] == 0
            assert not obs["before"]["output_inventory"]["files"]
            assert not obs["before"]["output_inventory"]["has_more"]
            continue
        assert result["status"] == "COMPLETE"
        manifest = obs["documents"]["input_manifest.json"]["value"]
        assert file_sha(sent) == manifest["config_sha256"]
        issue = next(iter(result["selected_checkpoints"]))
        checkpoint_path = (
            ART
            / f"teacher_workers_end_20261025/{kind}-v{result['version']}"
            / f"artifacts/corpus/task_audits/{issue}/issue_checkpoint.json"
        )
        checkpoint = json.loads(checkpoint_path.read_text())["contract"]
        assert file_sha(checkpoint_path) == result["selected_checkpoints"][issue]
        assert workers[-1]["source_sha256"] == checkpoint["source"]
        sources.append(
            {
                "name": kind,
                "kernel": obs["kernel"],
                "version": result["version"],
                "manifest_sha256": result["manifest_sha256"],
                "config_sha256": manifest["config_sha256"],
                "revision": manifest["revision"],
                "input_sha256": digest(manifest["source_manifest"]),
                "expected_issues": result["assigned_issues"],
                "task_ids": obs["log"]["task_ids"],
                "teacher_examples": result["teacher_examples"],
                "contract": {k: v for k, v in checkpoint.items() if k != "task"},
                "contract_overrides": {},
                "partition": manifest["partition"],
            }
        )
    retained = [issue for spec in sources for issue in spec["task_ids"]]
    assert len(retained) == len(set(retained)) == assessment["published_processed_issues"] == 2387
    assert sum(spec["teacher_examples"] for spec in sources) == 1022
    assert [w["version"] + 1 for w in workers] == [5, 4, 6, 5, 7]
    plan = {
        "authorization": AUTHORIZATION,
        "sources": sources,
        "workers": workers,
        "revision": previous_plan["revision"],
        "input_sha256": previous_plan["input_sha256"],
        "split_file_sha256": previous_plan["split_file_sha256"],
        "expected_issues": 5219,
        "processed_issues": 2387,
        "teacher_examples": 1022,
        "worker_count": 5,
        **{k: previous_plan[k] for k in ("maximum_bytes", "reserve_bytes", "progress_every_files")},
    }
    runtime = copy.deepcopy(config["runtime"]["kaggle"][entry["preservation_kind"]])
    runtime.update(
        kernel_id="kentookumura/exp005-corpus-round3-preserve",
        enable_gpu=False,
        enable_tpu=False,
        enable_internet=False,
        machine_shape=None,
        model_sources=[],
        dataset_sources=[],
        kernel_sources=[s["kernel"] for s in sources],
        bootstrap_files=[],
        include_experiment_sources=False,
    )
    asset = EXP / "assets/corpus_preserve_round3_config_20261025.yaml"
    runtime["bootstrap_dependency_files"] = [
        {
            "source": str(asset.relative_to(chain.repair.execution.ROOT)),
            "destination": "config.yaml",
        }
    ]
    config["runtime"]["kaggle"][KIND] = runtime
    assert KIND not in config["experiment"]["notebooks"]
    config["experiment"]["notebooks"].append(KIND)
    saved = copy.deepcopy(config)
    saved["external_data"]["corpus_parallel"]["continuation"] = {
        "plan": plan,
        "plan_sha256": digest(plan),
        "kind": KIND,
    }
    asset.write_text(yaml.safe_dump(saved, sort_keys=False, allow_unicode=True))
    assert parallel_config_digest(original) == parallel_config_digest(config)
    previous_source = EXP / f"{EXP.name}_corpus_saved_round2.py"
    source = EXP / f"{EXP.name}_{KIND}.py"
    assert not source.exists() and not source.with_suffix(".ipynb").exists()
    source.write_text(
        previous_source.read_text().replace(
            "verify and preserve the first five worker outputs",
            "verify four new outputs and the previously preserved corpus",
        )
    )
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    with chain.repair.execution.execution_lock(ART / "execution.lock"):
        chain.repair.execution.write_config(config)
        chain.repair.execution.save(PLAN, plan)
    print(
        json.dumps(
            {
                "plan_sha256": digest(plan),
                "retained": len(retained),
                "remaining": 2832,
                "preservation_kind": KIND,
                "workers": workers,
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
