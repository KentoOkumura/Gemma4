"""Adapter-only changes to the parent agent, plus external-task generation."""

from __future__ import annotations

import hashlib
import inspect
import json
import shutil
import time
from pathlib import Path
from unittest.mock import patch


class EvaluationWindowExpired(RuntimeError):
    pass


def check_evaluation_window(config, started, external=False):
    limit = min(
        config["runtime"]["notebook_time_limit_hours"] * 3600,
        config["runtime"].get("gpu_session_limit_seconds", float("inf")),
    )
    reserve = (
        config["agent"]["evaluation"]["max_time_minutes"] * 60
        + config["agent"]["evaluation"]["timeout_seconds"]
        + config["training"]["deadline_margin_minutes"] * 60
    )
    if external:
        reserve += config["external_data"]["install_timeout_seconds"]
        reserve += config["external_data"]["test_timeout_seconds"]
    if time.monotonic() - started >= limit - reserve:
        raise EvaluationWindowExpired("Save partial evaluation before the session deadline")


def comparison_files(root):
    root = Path(root)
    files = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if not path.is_file() or path.name in {"comparison_sha256.json", "vllm.log"}:
            continue
        if (
            "workspace" in relative.parts
            or "agent_base" in relative.parts
            or "agent_adapter" in relative.parts
        ):
            continue
        with path.open("rb") as stream:
            files[str(relative)] = hashlib.file_digest(stream, "sha256").hexdigest()
    return files


def seal_comparison(root):
    target = Path(root) / "comparison_sha256.json"
    target.write_text(json.dumps(comparison_files(root), sort_keys=True))


def initialize_comparison(root, contract, resume_dir):
    root = Path(root)
    previous = Path(resume_dir) if resume_dir else root
    manifest = previous / "comparison_manifest.json"
    if manifest.exists():
        if json.loads(manifest.read_text()) != contract:
            raise ValueError("comparison_resume_contract_mismatch")
        receipt = previous / "comparison_sha256.json"
        if not receipt.exists() or json.loads(receipt.read_text()) != comparison_files(previous):
            raise ValueError("comparison_resume_content_mismatch")
        if previous.resolve() != root.resolve():
            if any(root.iterdir()):
                raise ValueError("comparison_resume_destination_not_empty")
            shutil.copytree(previous, root, dirs_exist_ok=True)
    elif resume_dir:
        raise ValueError("comparison_resume_manifest_missing")
    else:
        (root / "comparison_manifest.json").write_text(json.dumps(contract, sort_keys=True))


def package_variant(config, output, variant, base_packager):
    agent_dir, archive = base_packager(config, output)
    if variant == "base":
        return agent_dir, archive
    if variant != "adapter":
        raise ValueError("unknown_variant")
    source = Path(config["comparison"]["adapter_dir"])
    manifest = json.loads((source / "adapter_manifest.json").read_text())
    if not manifest["epoch_complete"] or not manifest["reload_verified"]:
        raise ValueError("incomplete_or_unverified_adapter")
    for name, expected in manifest["files"].items():
        if name not in {"adapter_config.json", "adapter_model.safetensors"}:
            raise ValueError("unexpected_adapter_file")
        path = source / name
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError("adapter_content_mismatch")
    adapter_config = json.loads((source / "adapter_config.json").read_text())
    if adapter_config["r"] != config["training"]["rank"]:
        raise ValueError("adapter_rank_mismatch")
    destination = agent_dir / "adapters" / config["comparison"]["adapter_name"]
    destination.mkdir(parents=True)
    for name in ("adapter_config.json", "adapter_model.safetensors"):
        shutil.copy2(source / name, destination / name)
    path = agent_dir / "agent.yaml"
    with path.open("a") as stream:
        stream.write("adapter: " + config["comparison"]["adapter_name"] + "\n")
    # The inference notebook evaluates this directory, not the base-only ZIP.
    archive.unlink()
    return agent_dir, None


def external_runner(environment):
    """Use the official agent runner unchanged, replacing environment setup only."""
    import swegemma.harness.agent_runner as official

    async def existing_start(manager):
        if manager is not environment.manager:
            raise ValueError("external_sandbox_manager_mismatch")
        return environment.sandbox_id

    async def keep_alive(*args, **kwargs):
        return None

    def already_prepared(*args, **kwargs):
        return None

    replacements = {"sandbox_start": existing_start, "sandbox_stop": keep_alive}
    for name in (
        "setup_container_wheels",
        "extract_snapshot",
        "install_editable_package",
        "install_test_dependencies",
        "setup_workspace_test_config",
        "setup_baseline_commit",
    ):
        replacements[name] = already_prepared
    code = inspect.getsource(official.run_agent_sandbox)

    async def run_prepared(*args, **kwargs):
        # Evaluation is sequential; only environment hooks are temporarily replaced.
        with patch.multiple(official, **replacements):
            return await official.run_agent_sandbox(*args, **kwargs)

    return run_prepared, hashlib.sha256(code.encode()).hexdigest()


def probability_check(base_url, base_name, adapter_name, tolerance):
    """Serving diagnostic only; generation in the actual comparison stays unchanged."""
    import urllib.request

    results = []
    for name in (base_name, adapter_name):
        payload = {
            "model": name,
            "messages": [
                {
                    "role": "user",
                    "content": "Fix this expression: value = items[0] if len(items) else None",
                }
            ],
            "max_tokens": 1,
            "temperature": 0,
            "logprobs": True,
            "top_logprobs": 20,
        }
        request = urllib.request.Request(
            base_url.rstrip("/") + "/chat/completions",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=120) as response:
            result = json.load(response)
        probabilities = result["choices"][0]["logprobs"]["content"][0]["top_logprobs"]
        results.append({item["token"]: item["logprob"] for item in probabilities})
    shared = set(results[0]) & set(results[1])
    if not shared or max(abs(results[0][key] - results[1][key]) for key in shared) <= tolerance:
        raise RuntimeError("Adapter did not change the fixed-input output probabilities")
    return {"base": results[0], "adapter": results[1], "verified": True}


def comparison_decision(public, external, repeat_index, config):
    if not public["execution_complete"] or not external["execution_complete"]:
        return {"action": "finish_missing_evaluations", "supported": None}
    first = public["improved"] - public["regressed"]
    second = external["improved"] - external["regressed"]
    ambiguous = abs(first) <= config["comparison"]["repeat_max_public_delta"] or (
        (first > 0) != (second > 0) or (first < 0) != (second < 0)
    )
    if ambiguous and repeat_index < config["comparison"]["maximum_repeats"]:
        return {"action": "repeat_both_conditions_all_tasks", "supported": None}
    return {
        "action": "present_evidence_for_user_judgment",
        "supported": first > 0 and second > 0,
        "repeat_variation_requires_review": ambiguous,
    }
