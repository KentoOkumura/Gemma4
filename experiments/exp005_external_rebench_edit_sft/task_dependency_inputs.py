"""Verify only consumed task inputs, before exposing them to the environment."""

from __future__ import annotations

import copy
import json
import re
import shutil
from pathlib import Path

from dependency_inputs import dependency_part_root
from environment_repair import repair_digest


def task_input_name(name):
    path = Path(name)
    if not name or path.is_absolute() or ".." in path.parts or str(path) != name:
        raise ValueError("Unsafe task dependency manifest path: " + str(name))
    return name


class TaskDependencyInputs:
    """Index pinned manifests, preserving existing receipt and file precedence."""

    def __init__(self, config, inputs, manifest, verification):
        self.config, self.verification = config, verification
        self.settings = config["external_data"]
        self.entries, self.receipts, self.first_files = [], {}, {}
        self.interpreters = {}
        self.output = Path(self.settings["dependency_source_cache_dir"]) / "task_input_views"
        self.add(Path(inputs), manifest, verification.sha(Path(inputs) / "input_manifest.json"))
        for value in self.settings.get("dependency_dirs", []):
            expected = self.settings["dependency_part_manifests"][str(value)]
            root = dependency_part_root(config, value, verification)
            document = json.loads((root / "input_manifest.json").read_text())
            if (
                document["revision"] != self.settings["revision"]
                or document["preparation_source_sha256"]
                != self.settings["dependency_preparation_source_sha256"]
            ):
                raise ValueError("Dependency output was produced by a different contract")
            self.add(root, document, expected)
        repaired = set()
        for selected in self.settings.get("verified_environment_repairs", []):
            plan = self.settings[selected["plan_key"]]
            if (
                repair_digest({k: v for k, v in plan.items() if k != "plan_sha256"})
                != plan["plan_sha256"]
            ):
                raise ValueError("Repair plan changed before teacher generation")
            tasks = selected["task_ids"]
            if not tasks or len(set(tasks)) != len(tasks) or repaired.intersection(tasks):
                raise ValueError("Duplicate or empty repair task selection")
            expected = selected["manifest_sha256"]
            root = verification.manifest_root(None, expected)
            document = json.loads((root / "input_manifest.json").read_text())
            proof = json.loads((root / "verification.json").read_text())
            if (
                document["plan_sha256"] != plan["plan_sha256"]
                or document["preparation_source_sha256"] != plan["next_preparation_source_sha256"]
                or document["source_manifest_sha256"] != plan["source_manifest_sha256"]
                or document["tasks"] != plan["task_ids"]
                or not set(tasks) <= set(document["ready_tasks"])
                or proof["manifest_sha256"] != expected
                or not proof["all_files_verified"]
                or proof["verified_files"] != len(document["files"])
            ):
                raise ValueError("Repair preservation verification mismatch")
            names = {f"dependency_receipts/{issue}.json" for issue in tasks}
            if not names <= document["files"].keys():
                raise ValueError("Repair task receipt missing from manifest")
            self.add(root, document, expected, names, plan)
            repaired.update(tasks)
        verification.note(
            "task_dependency_index_ready",
            force=True,
            roots=len(self.entries),
            receipts=len(self.receipts),
            payload_files_verified=0,
        )

    def add(self, root, manifest, expected, receipt_names=None, repair_plan=None):
        self.verification.check(root / "input_manifest.json", expected)
        entry = {
            "root": root,
            "manifest": manifest,
            "sha256": expected,
            "repair_plan": repair_plan,
        }
        self.entries.append(entry)
        files = manifest["files"]
        for name in files:
            task_input_name(name)
            if name.startswith("dependency_receipts/"):
                if receipt_names is None or name in receipt_names:
                    self.receipts[name] = entry
            else:
                self.first_files.setdefault(name, entry)
        for name in files:
            match = re.fullmatch(r"interpreters/([^/]+)/bin/python3", name)
            if match:
                prefix = f"interpreters/{match[1]}/"
                self.interpreters.setdefault(
                    match[1], (entry, [key for key in files if key.startswith(prefix)])
                )

    def checked(self, entry, name):
        task_input_name(name)
        root = entry["root"].resolve()
        original = (root / name).resolve(strict=True)
        if not original.is_relative_to(root):
            raise ValueError("Task dependency input escapes its verified root")
        self.verification.check(original, entry["manifest"]["files"][name])
        return original

    def stage(self, task):
        """Materialize the exact receipt/wheels and first matching Python/snapshot."""
        issue = task["instance_id"]
        if Path(issue).name != issue or issue in {".", ".."}:
            raise ValueError("Unsafe task identity")
        receipt_name = f"dependency_receipts/{issue}.json"
        if receipt_name not in self.receipts:
            raise ValueError("Task dependency receipt missing from pinned manifests")
        entry = self.receipts[receipt_name]
        verification = self.verification
        verification.note("task_input_verification_start", force=True, instance_id=issue)
        verification.check(entry["root"] / "input_manifest.json", entry["sha256"])
        receipt = json.loads(self.checked(entry, receipt_name).read_text())
        if receipt["instance_id"] != issue:
            raise ValueError("Task dependency receipt identity mismatch")
        if any(entry["manifest"]["files"].get(k) != v for k, v in receipt.get("files", {}).items()):
            raise ValueError("Task receipt file contract mismatch")
        plan = entry["repair_plan"]
        if plan and (
            not receipt["ready"]
            or not receipt.get("offline_install_verified")
            or receipt["repair_plan_sha256"] != plan["plan_sha256"]
            or receipt["preparation_source_sha256"] != plan["next_preparation_source_sha256"]
        ):
            raise ValueError("Repair receipt identity or file contract mismatch")
        selected = {receipt_name: entry}
        inventory_names = set()
        interpreter_prefix = None
        if receipt["ready"]:
            selected.update({name: entry for name in receipt.get("files", {})})
            selected.update(
                {
                    name: entry
                    for name in entry["manifest"]["files"]
                    if name.startswith(f"wheels/{issue}/")
                }
            )
            inventory = receipt.get("test_runtime", {}).get("inventory", {})
            for key in ("raw_file", "json_file"):
                if key in inventory:
                    name = inventory[key]
                    if name not in receipt.get("files", {}):
                        raise ValueError("Repair inventory missing from receipt")
                    inventory_names.add(name)
            snapshot = task.get("snapshot_file", f"snapshots/{issue}.tar")
            if snapshot not in self.first_files:
                raise ValueError("Task snapshot missing from pinned manifests")
            selected[snapshot] = self.first_files[snapshot]
            if selected[snapshot]["manifest"]["files"][snapshot] != task["snapshot_sha256"]:
                raise ValueError("Task snapshot contract mismatch")
            match = re.search(
                r"python_base_(\d)(\d+)", task["install_config"].get("base_image_name", "")
            )
            if match:
                version = match[1] + "." + match[2]
                if version in self.interpreters:
                    origin, names = self.interpreters[version]
                    selected.update({name: origin for name in names})
                    interpreter_prefix = f"interpreters/{version}"
        view = self.output / issue
        if view.exists():
            raise ValueError("Task dependency input view must be fresh")
        view.mkdir(parents=True)
        checked_roots = set()
        for number, (name, origin) in enumerate(selected.items(), 1):
            identity = str(origin["root"])
            if identity not in checked_roots:
                verification.check(origin["root"] / "input_manifest.json", origin["sha256"])
                checked_roots.add(identity)
            original = self.checked(origin, name)
            destination = view / name
            shared_python = (
                interpreter_prefix is not None
                and name.startswith(interpreter_prefix + "/")
                and verification.immutable(original)
            )
            if shared_python:
                # Reuse the verified file view as well as its read-only SHA cache.
                # Only manifest-listed files are exposed; never link the entire
                # original tree, which could include unverified extra files.
                destination = self.output.parent / "verified_task_python" / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            # The runtime requires the offline Sphinx inventory to be a real file.
            if name in inventory_names or not verification.immutable(original):
                shutil.copy2(original, destination)
                verification.check(destination, origin["manifest"]["files"][name])
            else:
                if shared_python and destination.is_symlink():
                    if destination.resolve(strict=True) != original:
                        raise ValueError("Verified Python view changed")
                else:
                    destination.symlink_to(original)
            verification.note(
                "task_input_verification_progress",
                instance_id=issue,
                verified_files=number,
                total_files=len(selected),
            )
        if interpreter_prefix:
            shared = self.output.parent / "verified_task_python" / interpreter_prefix
            if shared.exists():
                destination = view / interpreter_prefix
                # A tree mixing writable and immutable inputs is not shareable.
                if destination.exists():
                    raise ValueError("Python input tree has mixed mutability")
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.symlink_to(shared, target_is_directory=True)
        settings = copy.deepcopy(self.settings)
        settings["dependency_dirs"] = []
        verification.note(
            "task_input_verification_complete",
            force=True,
            instance_id=issue,
            verified_files=len(selected),
            receipt_ready=receipt["ready"],
            receipt_manifest_sha256=entry["sha256"],
        )
        return view, settings
