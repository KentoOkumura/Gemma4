"""Prepare full preservation and four continuations while worker001 keeps its range."""

# chain initializes experiment imports.
# ruff: noqa: I001
import ast
import copy
import json
import os
from pathlib import Path

import jupytext
import yaml

import build_experiment as build
import run_corpus_continuation_20261025 as old
from corpus_parallel import parallel_config_digest, partition_corpus_tasks
from data_pipeline import digest, file_sha

EXP, ART, ROOT = old.EXP, old.ART, old.chain.repair.execution.ROOT
KIND = "corpus_saved_round4"
PLAN = ART / "corpus_four_plan_20261025.json"
PREVIOUS = ART / "corpus_four_previous_20261025"
PROTECTION = ART / "corpus_four_worker001_protection_20261025.json"
AUTHORIZATION = (
    "2026-10-25 user: 001はそのまま進めて、他4本の保存出力をKaggle上で全ファイル検証し、"
    "修正版で未処理課題の教師生成を4本並列で再開してください。"
)


def replace_functions(source, module, names):
    source_lines = source.splitlines(keepends=True)
    tree = ast.parse(source)
    replacements = {
        node.name: ast.get_source_segment(module, node)
        for node in ast.parse(module).body
        if isinstance(node, ast.FunctionDef) and node.name in names
    }
    assert set(replacements) == set(names)
    found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(found) == len(names)
    for node in reversed(found):
        source_lines[node.lineno - 1 : node.end_lineno] = [replacements[node.name] + "\n"]
    return "".join(source_lines)


def assert_worker001_unchanged():
    protected = json.loads(PROTECTION.read_text())
    assert all(file_sha(Path(p)) == sha for p, sha in protected["files"].items())
    config = old.chain.repair.execution.config()
    assert config["runtime"]["kaggle"]["data_worker_001"] == protected["runtime"]
    parallel = json.loads(old.chain.STATE.read_text())
    assert parallel["jobs"]["data_worker_001"] == protected["job"]
    assert file_sha(old.STATE) == protected["previous_controller_state_sha256"]


def main():
    os.environ["RUFF_CACHE_DIR"] = "/tmp/ruff-cache"
    assert not PLAN.exists() and not PROTECTION.exists()
    config = old.chain.repair.execution.config()
    original = copy.deepcopy(config)
    PREVIOUS.mkdir(exist_ok=True)
    old.chain.repair.execution.save(PREVIOUS / "config.json", config)
    parallel = json.loads(old.chain.STATE.read_text())
    fix = json.loads((ART / "task_input_validation_repair_20261025.json").read_text())
    protected_files = {
        p: sha for p, sha in fix["protected_files"].items() if "data_worker_001" in p
    }
    assert protected_files and all(file_sha(Path(p)) == sha for p, sha in protected_files.items())
    old.chain.repair.execution.save(
        PROTECTION,
        {
            "files": protected_files,
            "runtime": config["runtime"]["kaggle"]["data_worker_001"],
            "job": parallel["jobs"]["data_worker_001"],
            "previous_controller_state_sha256": file_sha(old.STATE),
        },
    )
    entry = config["external_data"]["corpus_parallel"]
    previous_plan = json.loads(old.PLAN.read_text())
    base = ART / "corpus_continuation_verified_20261025/artifacts/corpus_saved"
    proof = json.loads((base / "verification.json").read_text())
    partitions = json.loads((base / "partitions.json").read_text())
    assert file_sha(base / "verification.json") == entry["verification_sha256"]
    assert file_sha(base / "partitions.json") == entry["partitions_sha256"]
    assert proof["all_files_verified"] and proof["merge_plan_sha256"] == digest(previous_plan)
    assert proof["processed_issues"] == 2387
    contracts = {
        issue: spec["contract_overrides"].get(issue, spec["contract"])
        for spec in previous_plan["sources"]
        for issue in spec["task_ids"]
    }
    assert set(contracts) == set(partitions["retained_tasks"])
    sources = [
        {
            "name": "base2387",
            "kernel": config["runtime"]["kaggle"][entry["preservation_kind"]]["kernel_id"],
            "version": 1,
            "manifest_sha256": proof["manifest_sha256"],
            "config_sha256": digest(previous_plan),
            "revision": previous_plan["revision"],
            "input_sha256": previous_plan["input_sha256"],
            "expected_issues": 5219,
            "task_ids": partitions["retained_tasks"],
            "teacher_examples": 1022,
            "contract": previous_plan["sources"][0]["contract"],
            "contract_overrides": contracts,
        }
    ]
    assessment = json.loads((ART / "teacher_round3_assessment_20261025.json").read_text())
    observed = json.loads((ART / "teacher_round3_observation_20261025.json").read_text())
    workers = []
    for index in range(2, 6):
        kind = f"data_worker_{index:03d}"
        row, obs = assessment["workers"][kind], observed["jobs"][kind]
        manifest = obs["documents"]["input_manifest.json"]["value"]
        assert row["status"] == "COMPLETE"
        assert parallel["jobs"][kind]["version"] == row["version"]
        runtime = config["runtime"]["kaggle"][kind]
        asset = ROOT / next(
            v["source"]
            for v in runtime["bootstrap_dependency_files"]
            if v["destination"] == "config.yaml"
        )
        assert file_sha(asset) == manifest["config_sha256"]
        (PREVIOUS / f"{kind}.yaml").write_bytes(asset.read_bytes())
        for suffix in ("py", "ipynb"):
            name = f"{EXP.name}_{kind}.{suffix}"
            (PREVIOUS / name).write_bytes((EXP / name).read_bytes())
        source_sha = file_sha(EXP / f"{EXP.name}_{kind}.py")
        contract = {}
        if row["saved_processed_issues"]:
            issue = next(iter(row["selected_checkpoints"]))
            checkpoint = ART / (
                f"teacher_round3_outputs_20261025/{kind}-v{row['version']}/"
                f"artifacts/corpus/task_audits/{issue}/issue_checkpoint.json"
            )
            assert file_sha(checkpoint) == row["selected_checkpoints"][issue]
            contract = {
                k: v
                for k, v in json.loads(checkpoint.read_text())["contract"].items()
                if k != "task"
            }
            assert contract["source"] == source_sha
        sources.append(
            {
                "name": kind,
                "kernel": obs["kernel"],
                "version": row["version"],
                "manifest_sha256": row["manifest_sha256"],
                "config_sha256": manifest["config_sha256"],
                "revision": manifest["revision"],
                "input_sha256": digest(manifest["source_manifest"]),
                "expected_issues": row["assigned_issues"],
                "task_ids": obs["log"]["task_ids"],
                "teacher_examples": row["teacher_examples"],
                "contract": contract,
                "contract_overrides": {},
                "partition": manifest["partition"],
            }
        )
        workers.append(
            {
                "name": kind,
                "kernel": obs["kernel"],
                "version": row["version"],
                "expected_previous_status": "COMPLETE",
                "source_sha256": source_sha,
                "additional_retry_authorized": False,
            }
        )
    reserved = partitions["groups"][0]["task_ids"]
    ordered = partitions["retained_tasks"] + [
        issue for group in partitions["groups"] for issue in group["task_ids"]
    ]
    # The original full order is retained in the first preservation's partition metadata.
    first = json.loads(
        (
            ART / "corpus_parallel_saved_v1_20261023/artifacts/corpus_saved/partitions.json"
        ).read_text()
    )
    ordered = first["retained_tasks"] + [issue for g in first["groups"] for issue in g["task_ids"]]
    assert digest(ordered) == first["task_order_sha256"] == partitions["task_order_sha256"]
    retained = {issue for spec in sources for issue in spec["task_ids"]}
    assert len(retained) == sum(len(s["task_ids"]) for s in sources) == 3107
    assert sum(s["teacher_examples"] for s in sources) == 1301
    expected = partition_corpus_tasks(
        [{"instance_id": issue} for issue in ordered],
        [issue for issue in ordered if issue in retained],
        4,
        reserved,
    )
    assert len(reserved) == 567 and expected["remaining_issues"] == 1545
    assert [len(g["task_ids"]) for g in expected["groups"]] == [387, 386, 386, 386]
    plan = {
        "authorization": AUTHORIZATION,
        "sources": sources,
        "workers": workers,
        "revision": previous_plan["revision"],
        "input_sha256": previous_plan["input_sha256"],
        "split_file_sha256": previous_plan["split_file_sha256"],
        "expected_issues": 5219,
        "processed_issues": 3107,
        "teacher_examples": 1301,
        "worker_count": 4,
        "reserved_tasks": reserved,
        "active_worker": {
            "kernel": protected_files and parallel["jobs"]["data_worker_001"]["kernel"],
            "version": 6,
        },
        **{k: previous_plan[k] for k in ("maximum_bytes", "reserve_bytes", "progress_every_files")},
    }
    runtime = copy.deepcopy(config["runtime"]["kaggle"][entry["preservation_kind"]])
    runtime.update(
        kernel_id="kentookumura/exp005-corpus-round4-preserve",
        kernel_sources=[s["kernel"] for s in sources],
        bootstrap_files=[],
        include_experiment_sources=False,
    )
    asset = EXP / "assets/corpus_preserve_round4_config_20261025.yaml"
    runtime["bootstrap_dependency_files"] = [
        {"source": str(asset.relative_to(ROOT)), "destination": "config.yaml"}
    ]
    config["runtime"]["kaggle"][KIND] = runtime
    config["experiment"]["notebooks"].append(KIND)
    frozen = copy.deepcopy(config)
    frozen["external_data"]["corpus_parallel"]["continuation"] = {
        "plan": plan,
        "plan_sha256": digest(plan),
        "kind": KIND,
    }
    asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
    source = (EXP / f"{EXP.name}_corpus_saved_round3.py").read_text()
    source = replace_functions(
        source, (EXP / "corpus_parallel.py").read_text(), ["partition_corpus_tasks"]
    )
    source = replace_functions(source, (EXP / "corpus_merge.py").read_text(), ["merge_corpora"])
    source = source.replace(
        "five remaining task ranges", "four remaining task ranges; worker001 reserved"
    )
    assert not (EXP / f"{EXP.name}_{KIND}.py").exists()
    build.write_notebook(KIND, [source])
    path = EXP / f"{EXP.name}_{KIND}.py"
    jupytext.write(jupytext.read(path), path.with_suffix(".ipynb"))
    assert parallel_config_digest(original) == parallel_config_digest(config)
    old.chain.repair.execution.write_config(config)
    old.chain.repair.execution.save(PLAN, plan)
    old.chain.repair.execution.save(ART / "corpus_four_expected_partitions_20261025.json", expected)
    assert_worker001_unchanged()
    print(
        json.dumps(
            {
                "plan_sha256": digest(plan),
                "processed": 3107,
                "reserved": 567,
                "remaining": 1545,
                "counts": [387, 386, 386, 386],
            }
        )
    )


if __name__ == "__main__":
    main()
