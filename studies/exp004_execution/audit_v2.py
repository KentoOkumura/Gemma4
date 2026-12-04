"""Audit the stopped first attempts and derive a bounded partial comparison."""

import hashlib
import json
import runpy
import shutil
import tempfile
import zipfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
SOURCE_EXP = EXP
archive_path = EXP / "assets/execution_v2_source.zip"
if archive_path.exists():
    frozen = json.loads((EXP / "assets/execution_v2_source_manifest.json").read_text())
    assert hashlib.sha256(archive_path.read_bytes()).hexdigest() == frozen["archive_sha256"]
    archive_directory = tempfile.TemporaryDirectory()
    SOURCE_EXP = Path(archive_directory.name)
    with zipfile.ZipFile(archive_path) as archive:
        for name, digest in frozen["files_sha256"].items():
            target = SOURCE_EXP / name
            target.resolve().relative_to(SOURCE_EXP.resolve())
            raw = archive.read(name)
            assert hashlib.sha256(raw).hexdigest() == digest
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
    (SOURCE_EXP / "assets").mkdir(exist_ok=True)
    shutil.copy2(EXP / "assets/parent_config.yaml", SOURCE_EXP / "assets/parent_config.yaml")
nb = runpy.run_path(str(SOURCE_EXP / f"{EXP.name}_inference.py"), run_name="audit_helpers")
config = yaml.safe_load((SOURCE_EXP / "config.yaml").read_text())
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
names = config["comparison"]["variants"]
roots = [
    EXP / "artifacts/kaggle_control_v2/artifacts" / names[0],
    EXP / "artifacts/kaggle_inference_v2/artifacts" / names[1],
]
contracts = [json.loads((p / "manifest.json").read_text())["contract"] for p in roots]
fields = (
    "common_contract", "tasks_sha256", "task_ids", "gpus", "python",
    "official_versions", "installed_versions", "inputs", "wheelhouse", "model",
)
condition_checks = {k: bool(contracts[0].get(k)) and contracts[0][k] == contracts[1][k] for k in fields}
assert all(condition_checks.values()), condition_checks
assert contracts[0]["common_contract"] == nb["common_contract"](config)
ids = contracts[0]["task_ids"]
assert len(ids) == len(set(ids)) == config["validation"]["denominator"]
assert contracts[0]["tasks_sha256"] == config["validation"]["tasks_sha256"]
observed = datetime.now(UTC).isoformat()
all_rows = []
audits = []


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def unpack(value):
    if isinstance(value, str):
        try:
            return unpack(json.loads(value))
        except (ValueError, TypeError):
            return value
    if isinstance(value, list):
        return [unpack(v) for v in value]
    if isinstance(value, dict):
        return {k: unpack(v) for k, v in value.items()}
    return value


def error_codes(value):
    result = []
    if isinstance(value, dict):
        if value.get("error_code"):
            result.append(str(value["error_code"]))
        for item in value.values():
            result.extend(error_codes(item))
    elif isinstance(value, list):
        for item in value:
            result.extend(error_codes(item))
    return result


def corrected_control(row, directory):
    original = row["control_evidence"]
    regenerated = nb["inspect_control_trace"](directory, row.get("tool_calls"))
    assert regenerated == original, row["instance_id"]
    events = original["responses"]
    issues = []
    counts = [e["operation"] for e in events]
    if counts != list(range(1, max(counts, default=0) + 1)):
        issues.append("Missing/nonsequential operation responses")
    previous_closed = False
    for event in events:
        number = event["operation"]
        state = event["state"]
        if state["operations"] != number:
            issues.append("Response/state count differs")
        closed = state["search_closed"]
        if number >= config["control"]["search_stop"] and not closed:
            issues.append("Broad search remained open after final limit")
        if number >= config["control"]["early_search_stop"] and not state["body_changed"] and not closed:
            issues.append("Broad search remained open without source change")
        if previous_closed and not closed:
            issues.append("Closed search reopened")
        if previous_closed and event["op"] in {"find_files", "search"} and event["status"] == "ok":
            issues.append("Search accepted after closure")
        if state["extra_reads_used"] > config["control"]["extra_pre_edit_reads"]:
            issues.append("Extra local reads exceeded fixed limit")
        previous_closed = closed
    internal = max(counts, default=0)
    if row.get("tool_calls") != internal:
        issues.append("Official consumed calls differ from controller responses")
    if original["potential_control_bypass_lines"]:
        issues.append("Potential controller bypass in added patch lines")
    scripts = 0
    script_errors = Counter()
    error_examples = []
    for path in (directory / "traces").glob("trace_*.json"):
        trace = json.loads(path.read_text())
        for step in trace.get("steps", []):
            calls = step.get("tool_calls", [])
            if any(c.get("function_name") == "run_skill_script" for c in calls):
                scripts += sum(c.get("function_name") == "run_skill_script" for c in calls)
                codes = error_codes(unpack(step.get("observation", {})))
                script_errors.update(codes)
                if codes and len(error_examples) < 2:
                    error_examples.append({"calls": calls, "error_codes": codes})
    assert scripts == original["script_requests"]
    if scripts != internal + sum(script_errors.values()):
        issues.append("Script requests are not reconciled with executions and pre-execution errors")
    budget_rejected = sum(
        e.get("status") == "rejected" and e.get("op") == "edit"
        and e.get("error") == "Reserve the final official operation for submit_patch"
        for e in events
    )
    return {
        "instance_id": row["instance_id"],
        "official_budgeted_calls": row.get("tool_calls"),
        "internal_operations": internal,
        "script_requests": scripts,
        "submit_requests": original["submit_requests"],
        "submit_is_officially_budgeted": False,
        "script_error_codes": dict(script_errors),
        "pre_execution_rejected_script_requests": sum(script_errors.values()),
        "script_requests_reconciled": scripts == internal + sum(script_errors.values()),
        "script_error_examples": error_examples,
        "old_budget_rejected_edits": original["budget_rejected_edits"],
        "controller_budget_rejected_edits": budget_rejected,
        "rejected_edits": original["rejected_edits"],
        "first_body_edit_operation": original["first_body_edit_operation"],
        "body_changed_at_last_operation": original["body_changed_at_last_operation"],
        "search_closed_at": events[-1]["state"]["search_closed_at"] if events else None,
        "corrected_issues": sorted(set(issues)),
        "controller_checks_passed": bool(events) and not issues,
        "raw_evidence_preserved": True,
    }


for notebook, name, root, contract in zip(("control", "inference"), names, roots, contracts, strict=True):
    assert contract["variant"] == name
    assert contract["source_sha256"] == sha(SOURCE_EXP / f"{EXP.name}_{notebook}.py")
    variant_config = yaml.safe_load((SOURCE_EXP / "config.yaml").read_text())
    variant_config["comparison"]["active_variant"] = name
    expected_files = nb["render_variant_files"](variant_config, base_dir=SOURCE_EXP)
    assert contract["agent_file_sha256"] == {
        k: hashlib.sha256(v.encode()).hexdigest() for k, v in expected_files.items()
    }
    inventory = nb["validate_checkpoint"](root)
    downloaded = json.loads((root.parents[1] / "download_audit.json").read_text())
    assert len(inventory) == downloaded["checkpoint_files_verified"]
    rows = json.loads((root / "task_results.json").read_text())
    assert [r["instance_id"] for r in rows] == ids
    for row in rows:
        task = SimpleNamespace(instance_id=row["instance_id"], repo=row["repo"])
        directory = nb["attempt_dir"](root, task.instance_id)
        assert nb["primary_record"](root, task) == row
        if row["state"] == "finished":
            marker = json.loads((directory / "started.json").read_text())
            assert marker["attempt"] == 1 and marker["instance_id"] == task.instance_id
            assert sha(directory / "agent.patch") == row["agent_patch_sha256"]
        for mode in ("gold", "empty"):
            check = nb["primary_record"](root, task, mode)
            assert check["state"] == "finished"
            assert check["reused_cpu_audit_sha256"] == config["runtime"]["evaluation_environment"]["audit_sha256"]
            if mode == "gold":
                assert check["resolved"] is True
    summary = json.loads((root / "summary.json").read_text())
    assert summary["resolved"] == sum(r["resolved"] is True and r["state"] == "finished" for r in rows)
    assert summary["states"] == dict(Counter(r["state"] for r in rows))
    compile_evidence = json.loads((root / "official_compile.json").read_text())
    assert compile_evidence["passed"] is True and compile_evidence["compiled"]["variant"] == name
    assert compile_evidence["compiled"]["sampling"] == config["agent"]["sampling"]
    runtime_metrics = json.loads((root / "metrics.json").read_text())
    run_metrics = runtime_metrics["evidence"]["development_evaluation"]["variants"][name]
    assert run_metrics["execution_finished"] is True
    assert run_metrics["all_first_attempts_finished"] is False
    sessions = list((root / "sessions").glob("*/finished.json"))
    assert len(sessions) == 1
    stop = json.loads((sessions[0].parent / "session_bound_stop.json").read_text())
    audit = {
        "variant": name, "kernel_version": 2, "worker_status": "COMPLETE",
        "observed_at": observed, "summary": summary,
        "notebook_runtime_seconds": run_metrics["notebook_runtime_seconds"],
        "session_finished_at": json.loads(sessions[0].read_text())["finished_at"],
        "session_bound_stop": stop, "all_first_attempts_finished": False,
        "official_compile_passed": True, "official_compile_observed": True,
        "task_generation_observed": True, "model_generation_started": True,
        "tasks_generated": summary["states"]["finished"],
        "counts_as_full_comparison": False,
        "checkpoint_files_verified": len(inventory),
        "download_audit_sha256": sha(root.parents[1] / "download_audit.json"),
        "manifest_sha256": sha(root / "manifest.json"),
        "source_sha256": contract["source_sha256"], "agent_zip_sha256": sha(root / "submission.zip"),
        "root": str(root.relative_to(EXP)),
    }
    executed = metrics["evidence"].get("implementation_history", {}).get("v2", metrics["evidence"]["implementation"])
    assert audit["agent_zip_sha256"] == executed["agent_packages"][name]["submission_sha256"]
    metrics["evidence"]["execution_runs"][f"{notebook}_v2"].update(audit)
    metrics["evidence"]["execution_runs"][f"{notebook}_v2"].pop("performance_result", None)
    audits.append(audit)
    all_rows.append(rows)

common = []
for baseline, candidate in zip(*all_rows, strict=True):
    assert baseline["repo"] == candidate["repo"]
    if baseline["state"] == candidate["state"] == "finished":
        common.append({
            "instance_id": baseline["instance_id"], "repo": baseline["repo"],
            "baseline_resolved": baseline["resolved"], "candidate_resolved": candidate["resolved"],
            "baseline_timing": baseline.get("timing"), "candidate_timing": candidate.get("timing"),
        })
controls = [corrected_control(row, nb["attempt_dir"](roots[1], row["instance_id"]))
            for row in all_rows[1] if row["state"] == "finished"]
gained = [r["instance_id"] for r in common if r["candidate_resolved"] and not r["baseline_resolved"]]
lost = [r["instance_id"] for r in common if r["baseline_resolved"] and not r["candidate_resolved"]]
codes = Counter()
for row in controls:
    codes.update(row["script_error_codes"])
partial = {
    "evaluation_kind": "partial_first_attempt_fresh_generation_common_300s_verification",
    "primary_denominator": len(ids), "comparison_conditions_verified": condition_checks,
    "common_finished_tasks": len(common),
    "baseline_resolved_on_common_tasks": sum(r["baseline_resolved"] for r in common),
    "candidate_resolved_on_common_tasks": sum(r["candidate_resolved"] for r in common),
    "gained_ids": gained, "lost_ids": lost, "resolved_delta_on_common_tasks": len(gained) - len(lost),
    "all_first_attempts_finished": False, "full_performance_interpretation_allowed": False,
    "controller_trace_checks_passed": sum(r["controller_checks_passed"] for r in controls),
    "controller_trace_checks_total": len(controls), "script_error_codes": dict(codes),
    "script_requests_reconciled_tasks": sum(r["script_requests_reconciled"] for r in controls),
    "pre_execution_rejected_script_requests": sum(r["pre_execution_rejected_script_requests"] for r in controls),
    "old_controller_evidence_checks_superseded": True,
    "pairs": common, "corrected_control_readout": controls,
}
out = EXP / "artifacts/partial_comparison_v2.json"
out.write_text(json.dumps(partial, ensure_ascii=False, indent=2) + "\n")
report = {"verified_at": observed, "runs": audits, "condition_checks": condition_checks,
          "comparison_artifact": str(out.relative_to(EXP)), "comparison_sha256": sha(out),
          "raw_outputs_modified": False}
audit_path = EXP / "artifacts/result_audit_v2.json"
audit_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
metrics["evidence"]["partial_fresh_generation_comparison"] = {
    k: v for k, v in partial.items() if k not in {"pairs", "corrected_control_readout"}
} | {"artifact": str(out.relative_to(EXP)), "sha256": sha(out),
     "result_audit": str(audit_path.relative_to(EXP)), "result_audit_sha256": sha(audit_path)}
if metrics["evidence"]["implementation"].get("revision", "v2") == "v2":
    metrics["evidence"]["implementation"]["official_compile_checked"] = True
    metrics["evidence"]["implementation"]["official_skill_sandbox_checked"] = True
    metrics["evidence"]["implementation"]["official_skill_wrapper_reference"]["official_budget_executor_exercised"] = True
quota_path = EXP / "artifacts/quota_after_v2.json"
if quota_path.exists():
    quota = json.loads(quota_path.read_text())
    metrics["evidence"]["execution_resource_after_v2"] = {
        "observed_at": datetime.fromtimestamp(quota_path.stat().st_mtime, UTC).isoformat(),
        "resources": quota, "artifact": str(quota_path.relative_to(EXP)),
        "sha256": sha(quota_path), "refresh_timezone_verified": False,
    }
diagnostic_path = EXP / "artifacts/diagnostic_readout_v2.json"
if diagnostic_path.exists():
    metrics["evidence"]["control_diagnostic_correction"] = {
        "artifact": str(diagnostic_path.relative_to(EXP)), "sha256": sha(diagnostic_path),
        "submit_is_officially_budgeted": False,
        "invalid_argument_requests": codes["INVALID_ARGUMENTS"],
        "pre_execution_rejected_script_requests": sum(codes.values()),
        "script_requests_reconciled_tasks": sum(r["script_requests_reconciled"] for r in controls),
        "old_budget_rejected_edit_count_is_not_valid": True,
        "original_results_preserved": True,
        "fixed_official_source": {
            "adk_eval_core_wheel_sha256": config["runtime"]["original_wheel_sha256"]["adk_eval_core-0.1.0-py3-none-any.whl"],
            "submit_source": "artifacts/official_source_inspection/swegemma_tools_execution.py",
            "executor_source": "artifacts/official_source_inspection/adk_eval_core_sandbox_base.py",
        },
    }
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({k: v for k, v in partial.items() if k not in {"pairs", "corrected_control_readout"}}, indent=2))
