"""Prepare a pinned vocabulary loader for the original Hydrus pytest command."""

import hashlib
import json
import os
import shutil
from pathlib import Path


def hydrus_test_environment(task, settings, env, output):
    policy = settings.get("hydrus_offline_vocabulary")
    if not policy or task["instance_id"] not in policy["tasks"]:
        return dict(env)
    if task["base_commit"] != policy["tasks"][task["instance_id"]]["base_commit"]:
        raise ValueError("hydrus_vocabulary_base_commit_mismatch")
    if task["install_config"]["test_cmd"] != policy["tasks"][task["instance_id"]]["test_command"]:
        raise ValueError("hydrus_vocabulary_test_command_mismatch")
    root = Path(policy["directory"]).resolve()
    manifest_path = root / "manifest.json"
    if hashlib.sha256(manifest_path.read_bytes()).hexdigest() != policy["manifest_sha256"]:
        raise ValueError("hydrus_vocabulary_manifest_mismatch")
    manifest = json.loads(manifest_path.read_text())
    for spec in manifest["sources"].values():
        path = (root / spec["file"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError("hydrus_vocabulary_unsafe_path")
        if hashlib.sha256(path.read_bytes()).hexdigest() != spec["sha256"]:
            raise ValueError("hydrus_vocabulary_file_mismatch")
    plugin = Path(policy["plugin"]).resolve()
    if hashlib.sha256(plugin.read_bytes()).hexdigest() != policy["plugin_sha256"]:
        raise ValueError("hydrus_vocabulary_plugin_mismatch")
    destination = Path(output).resolve() / "offline_vocabulary"
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(plugin, destination / "_exp005_hydrus_vocabulary.py")
    # The command, original source, tests, JUnit parser and acceptance stay unchanged.
    result = dict(env)
    result["PYTHONPATH"] = str(destination) + os.pathsep + env.get("PYTHONPATH", "")
    result["PYTEST_PLUGINS"] = ",".join(
        dict.fromkeys(
            [p for p in env.get("PYTEST_PLUGINS", "").split(",") if p]
            + ["_exp005_hydrus_vocabulary"]
        )
    )
    result["EXP005_HYDRUS_VOCABULARY"] = str(manifest_path)
    result["EXP005_HYDRUS_VOCABULARY_SHA256"] = policy["manifest_sha256"]
    receipt = {
        "instance_id": task["instance_id"],
        "base_commit": task["base_commit"],
        "manifest_sha256": policy["manifest_sha256"],
        "plugin_sha256": policy["plugin_sha256"],
        "urls": sorted(manifest["sources"]),
        "test_command_changed": False,
        "test_nodes_or_acceptance_changed": False,
    }
    (destination / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps({"stage": "hydrus_vocabulary_ready", **receipt}), flush=True)
    return result
