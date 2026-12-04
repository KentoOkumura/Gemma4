"""Audit v15 continuation and compare v8 with the saved exp001 full public set."""

import copy
import csv
import json
import runpy
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import UTC, datetime
from types import SimpleNamespace

import yaml
from prepare_v14_resume import DEST, EXP, OLD, save, sha

ROOT = EXP.parents[1]
BASE = EXP / "artifacts/kaggle_inference_v15"
OUT = BASE / "artifacts/full_generation_v8/budget_control_local_edit"
COMMON = (
    ROOT
    / "experiments/exp003_v19_reference_reproduction/artifacts/rescore_v1/output"
    / "artifacts/common_rescore"
)
ORIGINAL = ROOT / "experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts"


def read(path):
    return json.loads(path.read_text())


def summarize(pairs):
    a = sum(p["exp001_resolved"] for p in pairs)
    b = sum(p["exp004_resolved"] for p in pairs)
    return {
        "denominator": len(pairs),
        "exp001_resolved": a,
        "exp004_resolved": b,
        "exp001_resolution_rate": a / len(pairs),
        "exp004_resolution_rate": b / len(pairs),
        "resolved_delta": b - a,
        "delta_percentage_points": 100 * (b - a) / len(pairs),
        "both_resolved": sum(p["exp001_resolved"] and p["exp004_resolved"] for p in pairs),
        "neither_resolved": sum(
            not p["exp001_resolved"] and not p["exp004_resolved"] for p in pairs
        ),
        "gained_ids": [
            p["instance_id"] for p in pairs if p["exp004_resolved"] and not p["exp001_resolved"]
        ],
        "lost_ids": [
            p["instance_id"] for p in pairs if p["exp001_resolved"] and not p["exp004_resolved"]
        ],
    }


def main():
    audit = read(BASE / "download_full_audit.json")
    assert audit["full_checkpoint_verified"]
    for name, digest in audit["files_sha256"].items():
        assert sha(OUT / name) == digest, name
    nb = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"))
    manifest = read(OUT / "manifest.json")
    previous = read(OLD / "manifest.json")
    contract = manifest["contract"]
    assert any(
        h["previous_manifest"] == previous
        and h["previous_manifest_sha256"] == sha(OLD / "manifest.json")
        for h in manifest["resume_history"]
    )
    assert {k: v for k, v in contract.items() if k != "config_sha256"} == {
        k: v for k, v in previous["contract"].items() if k != "config_sha256"
    }
    rows = read(OUT / "task_results.json")
    summary = read(OUT / "summary.json")
    assert [r["instance_id"] for r in rows] == contract["task_ids"]
    assert summary["states"] == {"finished": 128, "interrupted": 1}
    restore = read(DEST / "restore_preflight.json")
    new = [r for r in rows if r["instance_id"] in restore["pending_task_ids"]]
    assert len(new) == 4 and all(r["state"] == "finished" for r in new)
    errors = Counter()
    junit_files = 0
    finished = [r for r in rows if r["state"] == "finished"]
    for row in rows:
        task = SimpleNamespace(instance_id=row["instance_id"], repo=row["repo"])
        directory = nb["attempt_dir"](OUT, row["instance_id"])
        assert nb["primary_record"](OUT, task) == row
        assert read(directory / "started.json")["attempt"] == 1
        if row["state"] == "finished":
            assert sha(directory / "agent.patch") == row["agent_patch_sha256"]
            assert (
                nb["inspect_control_trace"](directory, row["tool_calls"]) == row["control_evidence"]
            )
            errors.update(row["control_evidence"]["pre_execution_script_errors"])
            for name, digest in row["junit_files"].items():
                path = directory / "junit" / name
                assert sha(path) == digest
                ET.fromstring(path.read_bytes())
                junit_files += 1
        assert nb["primary_record"](OUT, task, "gold")["resolved"]
    session = OUT / "sessions" / audit["session"]
    runtime, ended = read(session / "runtime.json"), read(session / "finished.json")
    assert runtime["session_budget_seconds"] is None
    assert runtime["new_task_start_deadline_seconds"] is None
    assert ended["summary"] == summary
    events = Counter()
    per_request = defaultdict(Counter)
    times = defaultdict(list)
    for path in sorted((session / "raw_calls").glob("capture-*.jsonl")):
        with path.open() as handle:
            for line in handle:
                event = json.loads(line)
                kind, rid = event["event"], event.get("request_id")
                events[kind] += 1
                if rid:
                    per_request[rid][kind] += 1
                    if kind in ("parser_input", "parser_output"):
                        times[rid].append((kind, event["recorded_at"]))
    unmatched = {
        rid: dict(c) for rid, c in per_request.items() if c["parser_input"] != c["parser_output"]
    }
    incomplete = {rid: dict(c) for rid, c in per_request.items() if c["request"] != c["response"]}
    assert not unmatched
    assert events["parser_progress_guard_installed"] == events["parser_nonprogress"] == 0
    health = [
        json.loads(line) for line in (session / "server_health.jsonl").read_text().splitlines()
    ]
    assert not [r for r in health if r.get("healthy") is False]
    durations = []
    for samples in times.values():
        inputs = [stamp for kind, stamp in samples if kind == "parser_input"]
        outputs = [stamp for kind, stamp in samples if kind == "parser_output"]
        durations.extend(
            (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()
            for a, b in zip(inputs, outputs, strict=True)
        )
    report = {
        "observed_at": datetime.now(UTC).isoformat(),
        "kernel_version": 15,
        "summary": summary,
        "new_tasks_finished": len(new),
        "new_tasks_resolved": sum(r["resolved"] for r in new),
        "new_task_results": [
            {k: r[k] for k in ("instance_id", "state", "resolved", "outcome")} for r in new
        ],
        "retained_finished_tasks": 124,
        "retained_rows_identical": True,
        "interrupted_task_ids": [r["instance_id"] for r in rows if r["state"] == "interrupted"],
        "previous_manifest_identical": True,
        "only_contract_config_sha_changed": True,
        "all_first_attempts_verified": True,
        "task_trace_recalculations_matched": len(finished),
        "junit_xml_files_verified": junit_files,
        "checkpoint_files_verified": audit["checkpoint_files_verified"],
        "raw_files_verified": audit["raw_files_verified"],
        "raw_events": dict(events),
        "unmatched_parser_requests": unmatched,
        "requests_without_response": incomplete,
        "max_parser_seconds": max(durations, default=None),
        "parser_hang_observed_in_v15": False,
        "parser_progress_guard_enabled": False,
        "server_health_records": len(health),
        "pre_execution_argument_errors": dict(errors),
        "tasks_with_source_edit": sum(
            r["control_evidence"]["first_body_edit_operation"] is not None for r in finished
        ),
        "new_tasks_with_source_edit": sum(
            r["control_evidence"]["first_body_edit_operation"] is not None for r in new
        ),
        "new_pre_execution_argument_errors": sum(
            sum(r["control_evidence"]["pre_execution_script_errors"].values()) for r in new
        ),
        "official_compile_passed": read(OUT / "official_compile.json")["passed"],
        "gpus": runtime["gpus"],
        "runtime": runtime,
        "finished_at": ended["finished_at"],
        "notebook_runtime_seconds": None,
        "session_main_pipeline_elapsed_seconds": (
            datetime.fromisoformat(ended["finished_at"])
            - datetime.strptime(audit["session"], "%Y-%m-%dT%H-%M-%S.%f+00-00").replace(tzinfo=UTC)
        ).total_seconds(),
        "source_log_sha256": sha(BASE / "final.log"),
    }

    # Reuse the already-audited exp001 patch provenance; do not rerun that experiment.
    old_comparison = read(EXP / "artifacts/comparison_exp001_full129/comparison.json")
    for name, digest in old_comparison["evidence"]["files_sha256"].items():
        assert sha(ROOT / name) == digest, name
    baseline_root = COMMON / "budget_fit"
    baseline = {r["instance_id"]: r for r in read(baseline_root / "rescoring_task_results.json")}
    assert list(baseline) == contract["task_ids"] and len(baseline) == 129
    for name, digest in read(baseline_root / "checkpoint_sha256.json").items():
        assert sha(baseline_root / name) == digest, name
    common = read(COMMON / "comparison_manifest.json")
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    assert common["environment"] == {
        k: v
        for k, v in config["runtime"]["evaluation_environment"].items()
        if k not in {"audit_dir", "audit_sha256"}
    }
    assert read(COMMON / "evaluation_environment.json") == read(OUT / "evaluation_environment.json")
    assert common["repair_source_sha256"] == contract["common_contract"]["repair_source_sha256"]
    assert common["timeout_seconds"] == config["comparison"]["verification_timeout_seconds"] == 300
    original = read(ORIGINAL / "manifest.json")["contract"]
    fields = [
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
    assert all(original[k] == contract[k] for k in fields)
    original_config = yaml.safe_load((ORIGINAL.parent / "config.yaml").read_text())
    assert original_config["agent"]["sampling"] == config["agent"]["sampling"]
    assert original_config["agent"]["evaluation"] == config["agent"]["evaluation"]
    assert original_config["agent"]["evaluation"]["max_time_minutes"] == 8
    assert contract["common_contract"]["generation_limits"] == nb["effective_evaluation"](config)
    assert contract["common_contract"]["generation_limits"]["max_time_minutes"] == 7
    assert original_config["runtime"]["vllm"] == config["runtime"]["vllm"]
    pairs = [
        {
            "instance_id": r["instance_id"],
            "repo": r["repo"],
            "exp001_resolved": baseline[r["instance_id"]]["resolved"],
            "exp004_resolved": r["resolved"],
            "exp004_state": r["state"],
        }
        for r in rows
    ]
    differences = copy.deepcopy(old_comparison["conditions"]["differences"])
    differences = [d for d in differences if d["item"] != "parser"]
    differences.append(
        {
            "item": "per_task_time_budget",
            "exp001": "8 minutes",
            "exp004": "7 minutes; thinking/output limits unchanged",
            "interpretation": (
                "Different time budgets; not an isolated comparison of control/editing"
            ),
        }
    )
    for d in differences:
        if d["item"] == "recording_and_sessions":
            d["exp004"] = "raw-call/server recording; v14 and v15 generation sessions"
    comparison = {
        "observed_at": report["observed_at"],
        "summary": summarize(pairs),
        "by_repo": {
            repo: summarize([p for p in pairs if p["repo"] == repo])
            for repo in sorted({p["repo"] for p in pairs})
        },
        "baseline": old_comparison["baseline"],
        "candidate": {
            "kernel_versions": [14, 15],
            "generation_revision": "v8",
            "states": summary["states"],
            "interrupted_in_denominator": ["rich_3067"],
        },
        "conditions": {
            "matching_generation_manifest_fields": fields,
            "grading_policy_equal": True,
            "grading_installed_versions_equal": True,
            "grading_timeout_seconds": 300,
            "same_generation_environment": False,
            "same_per_task_time_budget": False,
            "same_parser_code": True,
            "parser_progress_guard_enabled": False,
            "differences": differences,
        },
        "reference_comparison_complete": True,
        "causal_improvement_claim_allowed": False,
        "baseline_provenance_source": "artifacts/comparison_exp001_full129/comparison.json",
        "baseline_provenance_source_sha256": sha(
            EXP / "artifacts/comparison_exp001_full129/comparison.json"
        ),
        "candidate_manifest_sha256": sha(OUT / "manifest.json"),
        "candidate_results_sha256": sha(OUT / "task_results.json"),
        "pairs": pairs,
    }
    assert comparison["summary"]["exp001_resolved"] == 54
    comparison_dir = EXP / "artifacts/comparison_exp001_full129_v8"
    save(comparison_dir / "comparison.json", comparison)
    with (comparison_dir / "paired_results.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(pairs[0]))
        writer.writeheader()
        writer.writerows(pairs)
    report["saved_exp001_comparison"] = {k: v for k, v in comparison.items() if k != "pairs"}
    report["comparison_artifact"] = str((comparison_dir / "comparison.json").relative_to(EXP))
    timing_keys = (
        "task_total_seconds",
        "sandbox_setup_seconds",
        "agent_seconds",
        "generation_pipeline_seconds",
        "verification_seconds",
    )
    report["finished_task_timing_sum_seconds"] = {
        key: sum(row["timing"][key] for row in finished) for key in timing_keys
    }
    report["new_task_timing_sum_seconds"] = {
        key: sum(row["timing"][key] for row in new) for key in timing_keys
    }
    report["time_budget_assessment"] = {
        "measured_finished_tasks": len(finished),
        "interrupted_task_time_included": False,
        "shared_session_setup_included": False,
        "task_sandbox_setup_included": True,
        "patch_verification_included_in_generation": False,
        "hidden_runtime_confirmed": False,
        "generation_all_129_runtime_confirmed": False,
    }
    prior_root = (
        EXP
        / "artifacts/kaggle_inference_v13/artifacts/full_generation_v7/budget_control_local_edit"
    )
    prior_path = prior_root / "task_results.json"
    prior_audit = read(EXP / "artifacts/kaggle_inference_v13/download_full_audit.json")
    assert sha(prior_path) == prior_audit["files_sha256"]["task_results.json"]
    prior_rows = read(prior_path)
    prior = {row["instance_id"]: row for row in prior_rows}
    assert list(prior) == contract["task_ids"]
    both_finished = [
        r["instance_id"] for r in finished if prior[r["instance_id"]]["state"] == "finished"
    ]
    current = {row["instance_id"]: row for row in rows}
    previous_finished = [row for row in prior_rows if row["state"] == "finished"]
    report["saved_exp004_eight_minute_comparison"] = {
        "denominator": 129,
        "previous_resolved": sum(r["resolved"] for r in prior_rows),
        "current_resolved": summary["resolved"],
        "previous_interrupted_ids": [
            r["instance_id"] for r in prior_rows if r["state"] == "interrupted"
        ],
        "current_interrupted_ids": report["interrupted_task_ids"],
        "gained_ids": [
            r["instance_id"]
            for r in rows
            if r["resolved"] and not prior[r["instance_id"]]["resolved"]
        ],
        "lost_ids": [
            r["instance_id"]
            for r in rows
            if not r["resolved"] and prior[r["instance_id"]]["resolved"]
        ],
        "previous_finished_task_timing_sum_seconds": {
            key: sum(row["timing"][key] for row in previous_finished) for key in timing_keys
        },
        "shared_finished_task_count": len(both_finished),
        "shared_finished_generation_seconds": {
            "previous": sum(
                prior[k]["timing"]["generation_pipeline_seconds"] for k in both_finished
            ),
            "current": sum(
                current[k]["timing"]["generation_pipeline_seconds"] for k in both_finished
            ),
        },
        "source": str(prior_path.relative_to(EXP)),
        "source_sha256": sha(prior_path),
        "causal_improvement_claim_allowed": False,
        "limitations": (
            "One stochastic generation per setting; different interrupted task; 8 vs 7 minutes"
        ),
    }
    save(EXP / "artifacts/v15_final_readout.json", report)
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
