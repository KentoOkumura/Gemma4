"""Compare saved first attempts after verifying the fixed evaluation conditions."""

from __future__ import annotations

import argparse
import copy
import json
import runpy
from collections import Counter
from pathlib import Path

import yaml

EXPERIMENT_DIR = Path(__file__).resolve().parent
SOURCE = EXPERIMENT_DIR / f"{EXPERIMENT_DIR.name}_inference.py"
HELPERS = runpy.run_path(str(SOURCE), run_name="comparison_helpers")
TERMINAL_STATES = {"finished", "error"}
SHARED_FIELDS = (
    "tasks_sha256",
    "task_ids",
    "gpus",
    "python",
    "official_versions",
    "installed_versions",
    "inputs",
    "wheelhouse",
    "model",
)


def contract_config_sha(config):
    value = copy.deepcopy(config)
    value["runtime"]["resume_dir"] = None
    value["runtime"].pop("kaggle", None)
    return HELPERS["content_sha"](value)


def read_run(directory, config, source_sha):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text())["contract"]
    ids = manifest["task_ids"]
    if len(ids) != config["validation"]["denominator"] or len(set(ids)) != len(ids):
        raise ValueError("Task IDs/denominator differ from the fixed contract")
    if manifest["tasks_sha256"] != config["validation"]["tasks_sha256"]:
        raise ValueError("Task contents differ from the fixed contract")
    if manifest["config_sha256"] != contract_config_sha(config):
        raise ValueError("Saved evaluation configuration does not match the frozen config")
    if manifest["source_sha256"] != source_sha:
        raise ValueError("Saved evaluation source does not match the frozen source")
    expected_files = config.get("agent_files", config["reference"])["file_sha256"]
    if manifest["agent_file_sha256"] != expected_files:
        raise ValueError("Saved agent files do not match the approved configuration")
    HELPERS["validate_checkpoint"](directory)
    return manifest


def read_first(directory, instance_id, mode):
    attempt = HELPERS["attempt_dir"](directory, instance_id, mode, 1)
    if (attempt / "result.json").exists():
        record = json.loads((attempt / "result.json").read_text())
        if record["instance_id"] != instance_id:
            raise ValueError("First-attempt result identity mismatch")
        if not isinstance(record["resolved"], bool):
            raise ValueError("Resolved must be a boolean")
        return record
    if (attempt / "started.json").exists():
        started = json.loads((attempt / "started.json").read_text())
        if started["instance_id"] != instance_id:
            raise ValueError("Started marker identity mismatch")
        return {
            "instance_id": instance_id,
            "repo": started["repo"],
            "state": "interrupted",
            "resolved": False,
        }
    return {"instance_id": instance_id, "repo": None, "state": "unattempted", "resolved": False}


def compare(parent_dir, current_dir):
    config = yaml.safe_load((EXPERIMENT_DIR / "config.yaml").read_text())
    generation_snapshot = config["comparison"].get("generation_config_snapshot")
    if generation_snapshot:
        frozen = EXPERIMENT_DIR / generation_snapshot
        if HELPERS["sha256_file"](frozen) != config["comparison"]["generation_config_sha256"]:
            raise ValueError("Frozen generation configuration changed")
        config = yaml.safe_load(frozen.read_text())
    snapshot = EXPERIMENT_DIR / config["comparison"]["parent_config_snapshot"]
    if HELPERS["sha256_file"](snapshot) != config["comparison"]["parent_config_sha256"]:
        raise ValueError("Frozen parent config content changed")
    parent_config = yaml.safe_load(snapshot.read_text())
    parent = read_run(parent_dir, parent_config, config["comparison"]["parent_source_sha256"])
    current = read_run(current_dir, config, HELPERS["sha256_file"](SOURCE))
    for field in SHARED_FIELDS:
        if field not in parent or field not in current or parent[field] != current[field]:
            raise ValueError(f"Evaluation conditions differ or are missing: {field}")
    parent_files = {
        k: v for k, v in parent["agent_file_sha256"].items() if k != "prompts/system.md"
    }
    current_files = {
        k: v for k, v in current["agent_file_sha256"].items() if k != "prompts/system.md"
    }
    if parent_files != current_files:
        raise ValueError("Non-prompt agent files differ")
    rows = []
    for instance_id in parent["task_ids"]:
        before = read_first(parent_dir, instance_id, "agent")
        after = read_first(current_dir, instance_id, "agent")
        if before["repo"] and after["repo"] and before["repo"] != after["repo"]:
            raise ValueError(f"Repository mismatch: {instance_id}")
        before_resolved = before["state"] == "finished" and before["resolved"] is True
        after_resolved = after["state"] == "finished" and after["resolved"] is True
        comparable = before["state"] in TERMINAL_STATES and after["state"] in TERMINAL_STATES
        category = (
            "incomplete"
            if not comparable
            else "gained"
            if after_resolved and not before_resolved
            else "lost"
            if before_resolved and not after_resolved
            else "both_resolved"
            if before_resolved
            else "neither_resolved"
        )
        environment = {}
        for mode in ("gold", "empty"):
            environment[mode] = {
                "parent": read_first(parent_dir, instance_id, mode),
                "current": read_first(current_dir, instance_id, mode),
            }
        rows.append(
            {
                "instance_id": instance_id,
                "repo": before["repo"] or after["repo"] or "unknown",
                "parent_state": before["state"],
                "current_state": after["state"],
                "parent_resolved": before_resolved,
                "current_resolved": after_resolved,
                "category": category,
                "parent_tool_calls": before.get("tool_calls"),
                "current_tool_calls": after.get("tool_calls"),
                "parent_timing": before.get("timing"),
                "current_timing": after.get("timing"),
                "environment_checks": environment,
                "parent_trace_dir": str(HELPERS["attempt_dir"](parent_dir, instance_id)),
                "current_trace_dir": str(HELPERS["attempt_dir"](current_dir, instance_id)),
            }
        )
    counts = dict(Counter(row["category"] for row in rows))
    denominator = len(rows)
    return {
        "evaluation_kind": "public_development_tasks",
        "denominator": denominator,
        "primary_attempt": 1,
        "comparison_complete": counts.get("incomplete", 0) == 0,
        "parent_resolved": sum(row["parent_resolved"] for row in rows),
        "current_resolved": sum(row["current_resolved"] for row in rows),
        "paired_counts": counts,
        "by_repo": {
            repo: dict(Counter(row["category"] for row in rows if row["repo"] == repo))
            for repo in sorted({row["repo"] or "unknown" for row in rows})
        },
        "requirement_verification": (
            "Review commands/outputs and expectation sources in official traces; "
            "not inferred from prompt or grading."
        ),
        "environment_review_required": True,
        "tasks": rows,
        "evidence_sha256": {
            "parent_manifest": HELPERS["sha256_file"](Path(parent_dir) / "manifest.json"),
            "current_manifest": HELPERS["sha256_file"](Path(current_dir) / "manifest.json"),
            "parent_checkpoint": HELPERS["sha256_file"](
                Path(parent_dir) / "checkpoint_sha256.json"
            ),
            "current_checkpoint": HELPERS["sha256_file"](
                Path(current_dir) / "checkpoint_sha256.json"
            ),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent-dir", required=True, type=Path)
    parser.add_argument("--current-dir", required=True, type=Path)
    args = parser.parse_args()
    report = compare(args.parent_dir, args.current_dir)
    output = args.current_dir / "parent_comparison.json"
    HELPERS["atomic_json"](output, report)
    print(json.dumps({key: value for key, value in report.items() if key != "tasks"}, indent=2))
    print(f"Saved paired first-attempt evidence: {output}")


if __name__ == "__main__":
    main()
