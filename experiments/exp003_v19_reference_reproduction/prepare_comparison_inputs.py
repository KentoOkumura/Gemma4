"""Export verified first-attempt patches, never gold, scoring tests, or traces."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import yaml


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def extract_first_attempts(directory, tasks, expected_agent_files, expected_source=None):
    directory = Path(directory)
    manifest = read_json(directory / "manifest.json")
    contract = manifest["contract"]
    if contract["task_ids"] != [task["instance_id"] for task in tasks]:
        raise ValueError("Generation task order/count changed")
    if contract["agent_file_sha256"] != expected_agent_files:
        raise ValueError("Generation used a different agent package")
    if expected_source and contract["source_sha256"] != expected_source:
        raise ValueError("Generation source differs from the pinned implementation")
    sealed = read_json(directory / "checkpoint_sha256.json")
    for name, digest in sealed.items():
        path = directory / name
        if not path.resolve().is_relative_to(directory.resolve()) or sha256(path) != digest:
            raise ValueError(f"Checkpoint changed or unsafe: {name}")
    rows = []
    for task in tasks:
        key = hashlib.sha256(task["instance_id"].encode()).hexdigest()[:24]
        first = directory / "tasks" / key / "agent/attempt_001"
        result_path = first / "result.json"
        patch_path = first / "agent.patch"
        state, patch, digest = "unattempted", "", None
        if (first / "started.json").exists():
            started = read_json(first / "started.json")
            if (
                started["instance_id"] != task["instance_id"]
                or started["repo"] != task["repo"]
                or started["attempt"] != 1
            ):
                raise ValueError("First-attempt identity mismatch")
            if str((first / "started.json").relative_to(directory)) not in sealed:
                raise ValueError("First attempt is not anchored by a checkpoint")
            state = "interrupted"
        if result_path.exists():
            result = read_json(result_path)
            if (
                state == "unattempted"
                or result["instance_id"] != task["instance_id"]
                or result["repo"] != task["repo"]
            ):
                raise ValueError("Result identity or first-attempt marker mismatch")
            state = result["state"]
            patch = result.get("agent_patch", "")
            if patch_path.exists() and patch_path.read_bytes() != patch.encode():
                raise ValueError("Saved first-attempt patch differs from result")
            if state == "finished" and not patch_path.exists():
                raise ValueError("Finished attempt is missing its patch file")
            if (
                "agent_patch_sha256" in result
                and hashlib.sha256(patch.encode()).hexdigest() != result["agent_patch_sha256"]
            ):
                raise ValueError("Saved patch SHA mismatch")
            for name, expected in result.get("evidence_sha256", {}).items():
                path = first / name
                if not path.resolve().is_relative_to(first.resolve()) or sha256(path) != expected:
                    raise ValueError("First-attempt evidence changed")
            digest = sha256(result_path)
        elif patch_path.exists():
            if state == "unattempted":
                raise ValueError("Partial patch has no anchored first attempt")
            # A process may die after generation but before verifier result saving.
            patch = patch_path.read_text(encoding="utf-8")
        if state not in {"finished", "error", "interrupted", "unattempted"}:
            raise ValueError("Unexpected generation state")
        rows.append(
            {
                "instance_id": task["instance_id"],
                "repo": task["repo"],
                "agent_patch": patch,
                "agent_patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
                "original_state": state,
                "original_result_sha256": digest,
            }
        )
    return {
        "provenance": {
            "manifest_sha256": sha256(directory / "manifest.json"),
            "checkpoint_sha256": sha256(directory / "checkpoint_sha256.json"),
            "source_sha256": contract["source_sha256"],
            "config_sha256": contract["config_sha256"],
            "tasks_sha256": contract["tasks_sha256"],
            "primary_attempt": 1,
            "model": contract.get("model"),
            "official_versions": contract.get("official_versions"),
            "generation_inputs": contract.get("inputs"),
        },
        "records": rows,
    }


def prepare(config, tasks_path, baseline_dir, candidate_dir, source_path):
    if sha256(tasks_path) != config["validation"]["tasks_sha256"]:
        raise ValueError("Public tasks changed")
    tasks = [json.loads(line) for line in Path(tasks_path).read_text().splitlines() if line.strip()]
    if len(tasks) != config["validation"]["denominator"] or len(
        {t["instance_id"] for t in tasks}
    ) != len(tasks):
        raise ValueError("Public task denominator/uniqueness changed")
    exp = Path(source_path).parent
    parent_config = exp / config["comparison"]["parent_config"]
    if sha256(parent_config) != config["comparison"]["parent_config_sha256"]:
        raise ValueError("Pinned parent configuration changed")
    parent = yaml.safe_load(parent_config.read_text())
    variants = {
        "budget_fit": extract_first_attempts(
            baseline_dir, tasks, parent["reference"]["file_sha256"]
        ),
        "v19": extract_first_attempts(
            candidate_dir, tasks, config["reference"]["file_sha256"], sha256(source_path)
        ),
    }
    baseline_proof = variants["budget_fit"]["provenance"]
    candidate_proof = variants["v19"]["provenance"]
    for field in ("model", "generation_inputs", "official_versions"):
        if not baseline_proof[field] or baseline_proof[field] != candidate_proof[field]:
            raise ValueError(f"Generation model/input/official version differs: {field}")
    for variant in variants.values():
        if variant["provenance"]["tasks_sha256"] != config["validation"]["tasks_sha256"]:
            raise ValueError("Original generation task SHA changed")
    return {
        "schema_version": config["comparison"]["schema_version"],
        "tasks_sha256": config["validation"]["tasks_sha256"],
        "variants": variants,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget-fit-output", type=Path, required=True)
    parser.add_argument("--v19-output", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--kaggle-input-dir", help="When set, pin the prepared input path and SHA in config.yaml."
    )
    args = parser.parse_args()
    exp = Path(__file__).resolve().parent
    config_path = exp / "config.yaml"
    config = yaml.safe_load(config_path.read_text())
    payload = prepare(
        config,
        exp.parents[1] / "data/raw/tasks.jsonl",
        args.budget_fit_output,
        args.v19_output,
        exp / f"{exp.name}_inference.py",
    )
    output = args.output or exp / "artifacts/comparison_input"
    output.mkdir(parents=True, exist_ok=True)
    path = output / "comparison_patches.json"
    raw = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if path.exists() and path.read_text() != raw:
        raise ValueError("Refusing to overwrite different comparison input")
    path.write_text(raw, encoding="utf-8")
    if args.kaggle_input_dir:
        config["comparison"].update(input_dir=args.kaggle_input_dir, input_sha256=sha256(path))
        config_path.write_text(
            yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000)
        )
    print(
        json.dumps(
            {
                "path": str(path),
                "sha256": sha256(path),
                "variants": {name: len(v["records"]) for name, v in payload["variants"].items()},
            }
        )
    )


if __name__ == "__main__":
    main()
