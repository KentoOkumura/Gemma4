"""Prepare one verification Notebook and retain all five prior worker contracts."""

# ruff: noqa: I001
import copy
import json
import os

import jupytext
import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_parallel_20261023 as chain
import build_experiment as build
from api_deadline import read_with_deadline
from corpus_parallel import parallel_config_digest
from data_pipeline import digest, file_sha

EXP, ART = chain.EXP, chain.ART
KIND = "corpus_saved_round2"
PLAN = ART / "corpus_continuation_plan_20261024.json"
AUTHORIZATION = (
    "2026-10-24 user: Kaggle上で保存出力の全ファイルを検証して、"
    "残り3,608課題の教師生成を5本並列で再開してください。"
)


def finalize_preservation_config():
    config = chain.repair.execution.config()
    plan = json.loads(PLAN.read_text())
    saved = copy.deepcopy(config)
    saved["external_data"]["corpus_parallel"]["continuation"] = {
        "plan": plan,
        "plan_sha256": digest(plan),
        "kind": KIND,
    }
    asset = EXP / "assets/corpus_preserve_round2_config_20261024.yaml"
    asset.write_text(yaml.safe_dump(saved, sort_keys=False, allow_unicode=True))
    config["external_data"]["corpus_parallel"].pop("continuation", None)
    runtime = config["runtime"]["kaggle"][KIND]
    runtime["bootstrap_files"] = []
    runtime["bootstrap_dependency_files"] = [
        {
            "source": str(asset.relative_to(chain.repair.execution.ROOT)),
            "destination": "config.yaml",
        }
    ]
    with chain.repair.execution.execution_lock(ART / "execution.lock"):
        chain.repair.execution.write_config(config)


def main():
    os.environ["RUFF_CACHE_DIR"] = "/tmp/ruff-cache"
    if PLAN.exists():
        finalize_preservation_config()
        return
    api = KaggleApi()
    api.authenticate()
    config = chain.repair.execution.config()
    original = copy.deepcopy(config)
    entry = config["external_data"]["corpus_parallel"]
    old_plan = entry["plan"]
    assessment = json.loads((ART / "teacher_workers_end_assessment_20261024.json").read_text())
    observation = json.loads((ART / "teacher_workers_end_observation_20261024.json").read_text())
    base_path = ART / "corpus_parallel_saved_v1_20261023/artifacts/corpus_saved"
    manifest = json.loads((base_path / "input_manifest.json").read_text())
    partitions = json.loads((base_path / "partitions.json").read_text())
    base_kernel = config["runtime"]["kaggle"][entry["preservation_kind"]]["kernel_id"]
    inherited, sha = read_with_deadline(
        lambda: chain.repair.fetch_json(
            api,
            base_kernel,
            1,
            "artifacts/corpus_saved/inherited_corpus.json",
            ART / "corpus_continuation_sources_20261024",
        ),
        90,
    )
    assert sha == manifest["files"]["inherited_corpus.json"]
    assert inherited["source_contract"] == old_plan["inherited_contract"]
    assert len(inherited["retained_tasks"]) == old_plan["inherited_issues"]
    sources = [
        {
            "name": "base908",
            "kernel": base_kernel,
            "version": 1,
            "manifest_sha256": file_sha(base_path / "input_manifest.json"),
            "config_sha256": manifest["config_sha256"],
            "revision": manifest["revision"],
            "input_sha256": digest(manifest["source_manifest"]),
            "expected_issues": 5219,
            "task_ids": partitions["retained_tasks"],
            "teacher_examples": 447,
            "contract": old_plan["current_contract"],
            "contract_overrides": {
                issue: old_plan["inherited_contract"] for issue in inherited["retained_tasks"]
            },
        }
    ]
    snapshots = ART / "corpus_continuation_previous_20261024"
    snapshots.mkdir(exist_ok=True)
    chain.repair.execution.save(snapshots / "config.json", original)
    for kind, result in assessment["workers"].items():
        obs = observation["jobs"][kind]
        worker_manifest = obs["documents"]["input_manifest.json"]["value"]
        checkpoint = next(iter(result["selected_checkpoints"].values()))["contract"]
        runtime = config["runtime"]["kaggle"][kind]
        bootstrap = next(
            (
                x["source"]
                for x in runtime.get("bootstrap_dependency_files", [])
                if x["destination"] == "config.yaml"
            ),
            None,
        )
        sent = (
            chain.repair.execution.ROOT / bootstrap
            if bootstrap
            else EXP / "kaggle" / kind / "config.yaml"
        )
        assert file_sha(sent) == worker_manifest["config_sha256"]
        (snapshots / f"{kind}.yaml").write_bytes(sent.read_bytes())
        assert file_sha(EXP / f"{EXP.name}_{kind}.py") == checkpoint["source"]
        sources.append(
            {
                "name": kind,
                "kernel": obs["kernel"],
                "version": result["version"],
                "manifest_sha256": result["manifest_sha256"],
                "config_sha256": worker_manifest["config_sha256"],
                "revision": worker_manifest["revision"],
                "input_sha256": digest(worker_manifest["source_manifest"]),
                "expected_issues": result["assigned_issues"],
                "task_ids": obs["log"]["task_ids"],
                "teacher_examples": result["teacher_examples"],
                "contract": {key: value for key, value in checkpoint.items() if key != "task"},
                "contract_overrides": {},
                "partition": worker_manifest["partition"],
            }
        )
    retained = [issue for spec in sources for issue in spec["task_ids"]]
    assert len(retained) == len(set(retained)) == 1611
    assert sum(spec["teacher_examples"] for spec in sources) == 751
    plan = {
        "authorization": AUTHORIZATION,
        "sources": sources,
        "revision": manifest["revision"],
        "input_sha256": digest(manifest["source_manifest"]),
        "split_file_sha256": manifest["files"]["split_manifest.json"],
        "expected_issues": 5219,
        "processed_issues": 1611,
        "teacher_examples": 751,
        "worker_count": 5,
        "maximum_bytes": old_plan["maximum_bytes"],
        "reserve_bytes": old_plan["reserve_bytes"],
        "progress_every_files": old_plan["progress_every_files"],
    }
    runtime = copy.deepcopy(config["runtime"]["kaggle"][entry["preservation_kind"]])
    runtime.update(
        kernel_id="kentookumura/exp005-corpus-round2-preserve",
        enable_gpu=False,
        enable_tpu=False,
        enable_internet=False,
        machine_shape=None,
        model_sources=[],
        dataset_sources=[],
        kernel_sources=[spec["kernel"] for spec in sources],
        bootstrap_files=["config.yaml"],
        include_experiment_sources=False,
    )
    runtime.pop("bootstrap_dependency_files", None)
    config["runtime"]["kaggle"][KIND] = runtime
    if KIND not in config["experiment"]["notebooks"]:
        config["experiment"]["notebooks"].append(KIND)
    config["external_data"]["corpus_parallel"]["continuation"] = {
        "plan": plan,
        "plan_sha256": digest(plan),
        "kind": KIND,
    }
    assert parallel_config_digest(original) == parallel_config_digest(config)
    sections = [
        build.markdown("# exp005: verify and preserve the first five worker outputs"),
        build.markdown("## 1. Imports and configuration"),
        build.code("from __future__ import annotations\nimport yaml\nfrom pathlib import Path"),
        build.markdown("## 2. File hashes and sealed task contracts"),
        build.code(
            build.extract(
                EXP / "data_pipeline.py",
                ["digest", "file_sha", "safe_path", "save_json", "resume_issue"],
            )
        ),
        build.code(build.extract(EXP / "corpus_recovery.py", ["checked_corpus_issue"])),
        build.markdown("## 3. Verify every generation and preserve its evidence"),
        build.code(
            build.extract(
                EXP / "corpus_parallel.py", ["partition_corpus_tasks", "locate_corpus_manifest"]
            )
        ),
        build.code(
            build.extract(EXP / "corpus_merge.py", ["merge_corpora"]).replace(
                "from corpus_parallel import partition_corpus_tasks", ""
            )
        ),
        build.markdown("## 4. Locate pinned input manifests and run full verification"),
        build.code("""
if __name__ == "__main__":
    if not Path('/kaggle/working').is_dir():
        raise RuntimeError('Full corpus verification must run on Kaggle')
    CONFIG = yaml.safe_load(Path('config.yaml').read_text())
    ENTRY = CONFIG['external_data']['corpus_parallel']['continuation']
    PLAN = ENTRY['plan']
    if digest(PLAN) != ENTRY['plan_sha256']:
        raise ValueError('Merge plan changed')
    print(json.dumps({'stage': 'merge_inputs_start', 'plan_sha256': digest(PLAN)}), flush=True)
    SOURCES = [locate_corpus_manifest('/kaggle/input', spec['manifest_sha256'])
               for spec in PLAN['sources']]
    PROOF = merge_corpora(SOURCES, Path('artifacts/corpus_saved'), PLAN)
"""),
        build.markdown("## 5. Verification receipt and five remaining task ranges"),
        build.code('if __name__ == "__main__":\n    print(json.dumps(PROOF), flush=True)'),
    ]
    build.write_notebook(KIND, sections)
    source = EXP / f"{EXP.name}_{KIND}.py"
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    with chain.repair.execution.execution_lock(ART / "execution.lock"):
        chain.repair.execution.write_config(config)
        chain.repair.execution.save(PLAN, plan)
    print(
        json.dumps(
            {
                "plan_sha256": digest(plan),
                "retained": len(retained),
                "remaining": 3608,
                "preservation_kind": KIND,
            }
        ),
        flush=True,
    )
    finalize_preservation_config()


if __name__ == "__main__":
    main()
