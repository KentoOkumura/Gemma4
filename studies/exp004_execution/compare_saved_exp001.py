"""Compare saved exp001 and exp004 first attempts, explicitly allowing environment differences.

No model generation, grading, source results, or adoption decisions are changed.
The strict same-condition comparator remains separate and unchanged.
"""

from __future__ import annotations

import copy
import csv
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
E1 = ROOT / "experiments/exp001_budget_fit_baseline"
E4 = ROOT / "experiments/exp004_budget_control_local_edit"
ORIGINAL = E1 / "artifacts/kaggle_v2/artifacts"
RESCORE = E1 / "artifacts/kaggle_rescore_v1/artifacts"
COMMON = (
    ROOT
    / "experiments/exp003_v19_reference_reproduction"
    / "artifacts/rescore_v1/output/artifacts/common_rescore"
)
BASELINE = COMMON / "budget_fit"
CANDIDATE = (
    E4 / "artifacts/kaggle_inference_v10/artifacts/full_generation_v6/budget_control_local_edit"
)
OUTPUT = E4 / "artifacts/comparison_exp001_full129"


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def relative(path):
    return str(path.relative_to(ROOT))


def verify_seal(directory):
    seal = read(directory / "checkpoint_sha256.json")
    for name, digest in seal.items():
        path = directory / name
        assert path.resolve().is_relative_to(directory.resolve()), name
        assert path.is_file() and sha(path) == digest, str(path)
    return len(seal)


def directory_for(root, instance_id):
    key = hashlib.sha256(instance_id.encode()).hexdigest()[:24]
    return root / "tasks" / key / "agent/attempt_001"


def row_map(root, filename, ids):
    rows = read(root / filename)
    indexed = {row["instance_id"]: row for row in rows}
    assert len(indexed) == len(rows) == len(ids) == 129
    assert list(indexed) == ids
    for instance_id, row in indexed.items():
        assert row["state"] == "finished" and isinstance(row["resolved"], bool)
        directory = directory_for(root, instance_id)
        assert row == read(directory / "result.json")
        assert sha(directory / "agent.patch") == row["agent_patch_sha256"]
        started = read(directory / "started.json")
        assert started["attempt"] == 1 and started["instance_id"] == instance_id
    return indexed


def summarize(pairs):
    baseline = sum(p["exp001_resolved"] for p in pairs)
    candidate = sum(p["exp004_resolved"] for p in pairs)
    gained = [p["instance_id"] for p in pairs if p["transition"] == "exp004_only"]
    lost = [p["instance_id"] for p in pairs if p["transition"] == "exp001_only"]
    return {
        "denominator": len(pairs),
        "exp001_resolved": baseline,
        "exp004_resolved": candidate,
        "exp001_resolution_rate": baseline / len(pairs),
        "exp004_resolution_rate": candidate / len(pairs),
        "resolved_delta": candidate - baseline,
        "resolution_rate_delta_percentage_points": 100 * (candidate - baseline) / len(pairs),
        "both_resolved": sum(p["transition"] == "both_resolved" for p in pairs),
        "neither_resolved": sum(p["transition"] == "neither_resolved" for p in pairs),
        "gained_ids": gained,
        "lost_ids": lost,
    }


original_manifest = read(ORIGINAL / "manifest.json")
candidate_manifest = read(CANDIDATE / "manifest.json")
rescore_manifest = read(RESCORE / "rescoring_manifest.json")
common_manifest = read(COMMON / "comparison_manifest.json")
original_contract = original_manifest["contract"]
candidate_contract = candidate_manifest["contract"]
ids = original_contract["task_ids"]
assert len(ids) == len(set(ids)) == 129
assert (
    candidate_contract["task_ids"]
    == rescore_manifest["task_ids"]
    == common_manifest["task_ids"]
    == ids
)
tasks_path = ROOT / "data/raw/tasks.jsonl"
assert (
    sha(tasks_path)
    == original_contract["tasks_sha256"]
    == candidate_contract["tasks_sha256"]
    == common_manifest["tasks_sha256"]
    == rescore_manifest["tasks_sha256"]
)
tasks = {r["instance_id"]: r for r in map(json.loads, tasks_path.read_text().splitlines())}
assert list(tasks) == ids
seals = {relative(root): verify_seal(root) for root in [ORIGINAL, RESCORE, BASELINE, CANDIDATE]}
original = row_map(ORIGINAL, "task_results.json", ids)
rescored = row_map(RESCORE, "rescoring_task_results.json", ids)
baseline = row_map(BASELINE, "rescoring_task_results.json", ids)
candidate = row_map(CANDIDATE, "task_results.json", ids)
provenance = common_manifest["provenance"]["budget_fit"]
assert provenance["manifest_sha256"] == sha(ORIGINAL / "manifest.json")
assert provenance["checkpoint_sha256"] == sha(ORIGINAL / "checkpoint_sha256.json")
assert rescore_manifest["original_generation"]["original_results_sha256"] == sha(
    ORIGINAL / "task_results.json"
)
assert rescore_manifest["original_generation"]["original_manifest_sha256"] == sha(
    ORIGINAL / "manifest.json"
)
for instance_id in ids:
    rows = [
        original[instance_id],
        rescored[instance_id],
        baseline[instance_id],
        candidate[instance_id],
    ]
    assert all(r["repo"] == tasks[instance_id]["repo"] for r in rows)
    assert len({r["agent_patch_sha256"] for r in rows[:3]}) == 1
    assert len({r["agent_patch"] for r in rows[:3]}) == 1
assert all(baseline[i]["resolved"] == rescored[i]["resolved"] for i in ids)

old_config_path = E1 / "artifacts/kaggle_v2/config.yaml"
rescore_config_path = E1 / "artifacts/kaggle_rescore_v1/config.yaml"
new_config_path = E4 / "artifacts/submission_v1/evaluation_config_before_submission.yaml"
old_config = yaml.safe_load(old_config_path.read_text())
rescore_config = yaml.safe_load(rescore_config_path.read_text())
new_config = yaml.safe_load(new_config_path.read_text())
normalized_old_config = copy.deepcopy(old_config)
normalized_old_config["runtime"]["resume_dir"] = None
normalized_old_config["runtime"].pop("kaggle", None)
assert (
    hashlib.sha256(json.dumps(normalized_old_config, sort_keys=True).encode()).hexdigest()
    == original_contract["config_sha256"]
)
assert sha(rescore_config_path) == rescore_manifest["config_sha256"]
candidate_run = read(E4 / "metrics.json")["evidence"]["execution_runs"][
    "inference_v10_full_generation_v6_parser_guard"
]
assert sha(new_config_path) == candidate_run["config_sha256"]
assert (
    rescore_config["runtime"]["evaluation_environment"]
    == new_config["runtime"]["evaluation_environment"]
)
policy = new_config["runtime"]["evaluation_environment"]
assert common_manifest["environment"] == {
    k: v for k, v in policy.items() if k not in {"audit_dir", "audit_sha256"}
}
assert (
    common_manifest["repair_source_sha256"]
    == rescore_manifest["repair_source_sha256"]
    == candidate_contract["common_contract"]["repair_source_sha256"]
)
assert (
    common_manifest["timeout_seconds"]
    == new_config["comparison"]["verification_timeout_seconds"]
    == 300
)
assert read(COMMON / "evaluation_environment.json") == read(
    CANDIDATE / "evaluation_environment.json"
)
assert read(RESCORE / "evaluation_environment.json") == read(
    CANDIDATE / "evaluation_environment.json"
)
same_generation_fields = [
    "tasks_sha256",
    "task_ids",
    "gpus",
    "python",
    "official_versions",
    "installed_versions",
    "inputs",
    "wheelhouse",
    "model",
]
assert all(original_contract[k] == candidate_contract[k] for k in same_generation_fields)
assert old_config["agent"]["sampling"] == new_config["agent"]["sampling"]
assert old_config["agent"]["evaluation"] == new_config["agent"]["evaluation"]
assert old_config["runtime"]["vllm"] == new_config["runtime"]["vllm"]
assert "evaluation_environment" not in old_config["runtime"]

session_counts = Counter()
pairs = []
for instance_id in ids:
    a, b = baseline[instance_id], candidate[instance_id]
    transition = (
        ("both_resolved" if a["resolved"] else "exp004_only")
        if b["resolved"]
        else ("exp001_only" if a["resolved"] else "neither_resolved")
    )
    session = read(directory_for(CANDIDATE, instance_id) / "started.json")["session"]
    session_counts[session] += 1
    pairs.append(
        {
            "instance_id": instance_id,
            "repo": a["repo"],
            "exp001_resolved": a["resolved"],
            "exp004_resolved": b["resolved"],
            "transition": transition,
            "exp001_outcome": a["outcome"],
            "exp004_outcome": b["outcome"],
            "exp001_patch_sha256": a["agent_patch_sha256"],
            "exp004_patch_sha256": b["agent_patch_sha256"],
            "exp004_session": session,
        }
    )
summary = summarize(pairs)
assert summary["exp001_resolved"] == 54 and summary["exp004_resolved"] == 46
assert summary["resolved_delta"] == len(summary["gained_ids"]) - len(summary["lost_ids"])
environment_summary = read(COMMON / "environment/environment_summary.json")
empty_ids = []
for instance_id in ids:
    key = hashlib.sha256(instance_id.encode()).hexdigest()[:24]
    base = COMMON / "environment/tasks" / key
    assert read(base / "gold/attempt_001/result.json")["resolved"]
    if read(base / "empty/attempt_001/result.json")["resolved"]:
        empty_ids.append(instance_id)
assert set(empty_ids) == {"fastapi_14851", "fastapi_14077"}
readout = read(E4 / "artifacts/v10_final_readout.json")
assert readout["full_checkpoint_audited"]
assert readout["retained_tasks"] == 17 and readout["new_tasks_finished"] == 112

sources = [
    ORIGINAL / "manifest.json",
    ORIGINAL / "task_results.json",
    ORIGINAL / "checkpoint_sha256.json",
    RESCORE / "rescoring_manifest.json",
    RESCORE / "rescoring_task_results.json",
    RESCORE / "checkpoint_sha256.json",
    COMMON / "comparison_manifest.json",
    BASELINE / "rescoring_task_results.json",
    BASELINE / "checkpoint_sha256.json",
    COMMON / "evaluation_environment.json",
    COMMON / "environment/environment_summary.json",
    CANDIDATE / "manifest.json",
    CANDIDATE / "task_results.json",
    CANDIDATE / "checkpoint_sha256.json",
    CANDIDATE / "evaluation_environment.json",
    old_config_path,
    rescore_config_path,
    new_config_path,
]
report = {
    "observed_at": datetime.now(UTC).isoformat(),
    "comparison_kind": "saved_exp001_vs_exp004_public_129_reference_comparison",
    "summary": summary,
    "by_repo": {
        repo: summarize([p for p in pairs if p["repo"] == repo])
        for repo in sorted({p["repo"] for p in pairs})
    },
    "baseline": {
        "experiment": E1.name,
        "generation_kernel_version": 2,
        "scoring_source": relative(BASELINE),
        "scoring_timeout_seconds": 300,
        "original_exp001_rescore_timeout_seconds": rescore_config["agent"]["evaluation"][
            "timeout_seconds"
        ],
        "same_patch_bytes_in_both_rescorings": True,
        "same_resolved_outcome_in_both_rescorings": True,
        "note": (
            "The exp003 directory stores a 300-second regrade of exp001 patches; "
            "no exp003/v19 agent results are used."
        ),
    },
    "candidate": {
        "experiment": E4.name,
        "final_kernel_version": 10,
        "session_task_counts": dict(session_counts),
        "unmodified_parser_tasks": 17,
        "parser_guard_tasks": 112,
        "scoring_timeout_seconds": 300,
    },
    "conditions": {
        "matching_generation_manifest_fields": same_generation_fields,
        "matching_generation_parameters": {
            "model": old_config["model"],
            "sampling": old_config["agent"]["sampling"],
            "limits": old_config["agent"]["evaluation"],
        },
        "grading_policy_equal": True,
        "grading_installed_versions_equal": True,
        "grading_repair_source_equal": True,
        "grading_timeout_equal": True,
        "grading_environment_revision": policy["revision"],
        "grading_repair_source_sha256": common_manifest["repair_source_sha256"],
        "same_generation_environment": False,
        "same_parser_conditions": False,
        "differences": [
            {
                "item": "generation_test_environment",
                "exp001": "original environment before dependency/profile/certificate repair",
                "exp004": "repaired_v3 environment during generation and grading",
                "effect": (
                    "Regrading saved exp001 patches does not replace the test feedback "
                    "observed during original generation."
                ),
            },
            {
                "item": "parser",
                "exp001": "official vLLM 0.19.1 without progress guard",
                "exp004": "17 first attempts without guard and 112 with guard",
                "effect": (
                    "Malformed output can return instead of hanging; "
                    "effect on aggregate resolution is not isolated."
                ),
            },
            {
                "item": "recording_and_sessions",
                "exp001": "original execution recording",
                "exp004": "additional raw-call/server recording; three generation sessions",
                "effect": (
                    "Timing overhead and stochastic run-to-run variability "
                    "are not measured separately."
                ),
            },
            {
                "item": "grading_execution",
                "exp001": "saved patches graded in a CPU Notebook",
                "exp004": "graded after generation in GPU Notebooks",
                "effect": (
                    "Policy, dependency versions and timeout match; "
                    "worker resources and execution dates differ."
                ),
            },
        ],
    },
    "reference_comparison_complete": True,
    "same_condition_generation_comparison_complete": False,
    "descriptive_performance_comparison_allowed": True,
    "causal_improvement_claim_allowed": False,
    "interpretation": (
        "On the saved full public set exp004 resolves eight fewer tasks, "
        "with five gains and thirteen losses. Generation environment and parser differences "
        "prevent attributing this delta solely to the agent changes; "
        "hidden performance and adoption remain undecided."
    ),
    "empty_patch_audit": {
        "resolved_ids": empty_ids,
        "excluded_only_in_auxiliary_summary": True,
        "auxiliary_summary": summarize([p for p in pairs if p["instance_id"] not in empty_ids]),
    },
    "evidence": {
        "sealed_files_verified": seals,
        "all_four_result_sets_have_129_unique_finished_first_attempts": True,
        "exp001_original_patches_unchanged": True,
        "files_sha256": {relative(p): sha(p) for p in sources},
    },
    "pairs": pairs,
}
OUTPUT.mkdir(parents=True, exist_ok=True)
json_path = OUTPUT / "comparison.json"
json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
with (OUTPUT / "paired_results.csv").open("w", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=list(pairs[0]))
    writer.writeheader()
    writer.writerows(pairs)
metrics_path = E4 / "metrics.json"
metrics = read(metrics_path)
metrics["evidence"]["saved_exp001_full129_comparison"] = {
    k: v for k, v in report.items() if k != "pairs"
} | {
    "artifact": str(json_path.relative_to(E4)),
    "artifact_sha256": sha(json_path),
    "pairs_csv": str((OUTPUT / "paired_results.csv").relative_to(E4)),
    "pairs_csv_sha256": sha(OUTPUT / "paired_results.csv"),
}
current = metrics["evidence"]["full_generation_v6"]
current.update(
    reference_comparison_complete=True,
    reference_comparison="evidence.saved_exp001_full129_comparison",
    descriptive_performance_comparison_allowed=True,
    causal_improvement_claim_allowed=False,
    performance_interpretation_allowed=False,
    performance_interpretation_scope=(
        "legacy flag means same-condition causal interpretation; "
        "descriptive full-129 reference comparison is allowed"
    ),
    reason=(
        "Saved exp001 and exp004 results cover all 129 tasks. "
        "Exp004 resolves 46 versus 54, with 5 gains and 13 losses. "
        "Generation environment and parser differ; "
        "same-condition causal comparison remains incomplete."
    ),
)
metrics["notes"] = (
    "既存exp001との全129課題参考比較は54対46件、exp004のみ5件・exp001のみ13件。採点設定は一致するが生成環境とparser条件が異なる。公式提出済み・採否と実験完了は判断待ち。"
)
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(
    json.dumps(
        {
            "summary": summary,
            "by_repo": report["by_repo"],
            "auxiliary": report["empty_patch_audit"],
            "evidence": {k: v for k, v in report["evidence"].items() if k != "files_sha256"},
        },
        ensure_ascii=False,
        indent=2,
    )
)
