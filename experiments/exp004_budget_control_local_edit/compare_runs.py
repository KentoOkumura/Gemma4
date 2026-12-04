"""Compare complete manifest-bound first attempts of the two new generations."""

from __future__ import annotations

import argparse
import hashlib
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import yaml


def control_integrity_verified(evidence):
    if evidence.get("counting_differences") or evidence.get("potential_control_bypass_lines"):
        return False
    errors = evidence.get("pre_execution_script_errors", {})
    if not set(errors) <= {"INVALID_ARGUMENTS", "SKILL_NOT_FOUND", "SCRIPT_NOT_FOUND"}:
        return False
    if evidence.get("control_established") is True:
        return True
    # A model can fail every call, or issue none. Zero operations are an outcome
    # when a trace accounts for every request and the official budget also stays zero.
    return (
        bool(evidence.get("trace_sha256"))
        and evidence.get("internal_operations") == 0
        and evidence.get("official_budgeted_calls") == 0
        and evidence.get("counting_differences") == []
        and evidence.get("script_requests") == sum(errors.values())
    )


def verify_parser_conditions(manifests):
    """Reject equal-condition claims across a parser change, including resumed tasks."""
    expected = manifests[0]["contract"].get("parser_progress_guard")
    pending = list(manifests)
    while pending:
        manifest = pending.pop()
        if manifest["contract"].get("parser_progress_guard") != expected:
            raise ValueError("Comparison parser conditions differ, including resume history")
        pending.extend(row["previous_manifest"] for row in manifest.get("resume_history", []))


def comparison(baseline_dir, candidate_dir, exp):
    exp = Path(exp)
    nb = runpy.run_path(str(exp / f"{exp.name}_inference.py"), run_name="comparison_helpers")
    config = yaml.safe_load((exp / "config.yaml").read_text())
    roots = [Path(baseline_dir), Path(candidate_dir)]
    manifests = [json.loads((p / "manifest.json").read_text()) for p in roots]
    verify_parser_conditions(manifests)
    contracts = [manifest["contract"] for manifest in manifests]
    names = config["comparison"]["variants"]
    if [c["variant"] for c in contracts] != names:
        raise ValueError("Expected newly generated control and candidate, in that order")
    # Agent/source hashes may differ by construction; all material inputs must match.
    for field in (
        "common_contract",
        "tasks_sha256",
        "task_ids",
        "gpus",
        "python",
        "official_versions",
        "inputs",
        "wheelhouse",
        "model",
        "installed_versions",
    ):
        if not contracts[0].get(field) or contracts[0][field] != contracts[1][field]:
            raise ValueError(f"Comparison condition differs or is absent: {field}")
    if contracts[0]["common_contract"] != nb["common_contract"](config):
        raise ValueError("Runs do not match current fixed comparison contract")
    ids = contracts[0]["task_ids"]
    if len(ids) != config["validation"]["denominator"] or len(set(ids)) != len(ids):
        raise ValueError("Fixed task denominator/order changed")
    if contracts[0]["tasks_sha256"] != config["validation"]["tasks_sha256"]:
        raise ValueError("Task content changed")
    records = []
    for name, root, contract, suffix in zip(
        names, roots, contracts, ("control", "inference"), strict=True
    ):
        variant_config = yaml.safe_load((exp / "config.yaml").read_text())
        variant_config["comparison"]["active_variant"] = name
        files = nb["render_variant_files"](variant_config, base_dir=exp)
        if contract["agent_file_sha256"] != {
            n: hashlib.sha256(t.encode()).hexdigest() for n, t in files.items()
        }:
            raise ValueError("Agent package differs from pinned variant")
        if contract["source_sha256"] != nb["sha256_file"](exp / f"{exp.name}_{suffix}.py"):
            raise ValueError("Generation source changed")
        nb["validate_checkpoint"](root)
        rows = []
        for instance_id in ids:
            directory = nb["attempt_dir"](root, instance_id)
            started_path = directory / "started.json"
            result_path = directory / "result.json"
            if not started_path.exists():
                raise ValueError("Missing anchored first attempt; later attempts cannot replace it")
            started = json.loads(started_path.read_text())
            row = (
                json.loads(result_path.read_text())
                if result_path.exists()
                else nb["primary_record"](
                    root, SimpleNamespace(instance_id=instance_id, repo=started["repo"])
                )
            )
            if (
                started["instance_id"] != instance_id
                or started["attempt"] != 1
                or row["instance_id"] != instance_id
                or row["repo"] != started["repo"]
            ):
                raise ValueError("First-attempt identity mismatch")
            if row["state"] not in {"finished", "error", "interrupted"}:
                raise ValueError("Unexpected first-attempt state")
            patch = directory / "agent.patch"
            if row["state"] == "finished" and (
                not patch.exists() or nb["sha256_file"](patch) != row["agent_patch_sha256"]
            ):
                raise ValueError("First-attempt patch missing or changed")
            rows.append(row)
        records.append(rows)
    if [r["repo"] for r in records[0]] != [r["repo"] for r in records[1]]:
        raise ValueError("Task repository identity changed")
    tasks = [SimpleNamespace(instance_id=r["instance_id"], repo=r["repo"]) for r in records[0]]
    audit_sha = config["runtime"]["evaluation_environment"]["audit_sha256"]
    for root in roots:
        for task in tasks:
            for mode in ("gold", "empty"):
                row = nb["primary_record"](root, task, mode)
                if row["state"] != "finished" or row.get("reused_cpu_audit_sha256") != audit_sha:
                    raise ValueError("Missing or changed generation environment audit evidence")
                if mode == "gold" and row.get("resolved") is not True:
                    raise ValueError("Generation environment audit has a failing reference answer")
    summaries = {
        name: nb["aggregate_results"](tasks, root) for name, root in zip(names, roots, strict=True)
    }
    passed = [
        {r["instance_id"] for r in rows if r["state"] == "finished" and r["resolved"] is True}
        for rows in records
    ]
    pairs = [
        {
            "instance_id": a["instance_id"],
            "repo": a["repo"],
            "baseline_resolved": a["instance_id"] in passed[0],
            "candidate_resolved": b["instance_id"] in passed[1],
            "baseline_state": a["state"],
            "candidate_state": b["state"],
            "candidate_control_evidence": b.get("control_evidence", {}),
            "baseline_timing": a.get("timing"),
            "candidate_timing": b.get("timing"),
        }
        for a, b in zip(*records, strict=True)
    ]
    candidate_complete_control = all(
        row.get("control_evidence", {}).get("control_established") is True for row in records[1]
    )
    candidate_verified_control = all(
        control_integrity_verified(row.get("control_evidence", {})) for row in records[1]
    )
    terminal = all(row["state"] in {"finished", "error"} for rows in records for row in rows)
    return {
        "evaluation_kind": "public_development_fresh_generation_common_300s_verification",
        "denominator": len(ids),
        "primary_attempt": 1,
        "generation_conditions_equal": True,
        "variants": summaries,
        "gained_ids": sorted(passed[1] - passed[0]),
        "lost_ids": sorted(passed[0] - passed[1]),
        "resolved_delta": len(passed[1]) - len(passed[0]),
        "control_evidence_complete": candidate_complete_control,
        "control_integrity_verified": candidate_verified_control,
        "all_first_attempts_terminal": terminal,
        "performance_interpretation_allowed": candidate_verified_control and terminal,
        "pairs": pairs,
        "manifest_sha256": {
            name: nb["sha256_file"](root / "manifest.json")
            for name, root in zip(names, roots, strict=True)
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    exp = Path(__file__).resolve().parent
    result = comparison(args.baseline, args.candidate, exp)
    output = args.output or exp / "artifacts/comparison.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    metrics_path = exp / "metrics.json"
    metrics = json.loads(metrics_path.read_text())
    metrics.setdefault("evidence", {})["fresh_generation_comparison"] = {
        key: value for key, value in result.items() if key != "pairs"
    } | {
        "comparison_artifact": str(output),
        "comparison_sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }
    metrics_path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n")
    print(
        json.dumps(
            {key: value for key, value in result.items() if key not in {"pairs", "variants"}},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
