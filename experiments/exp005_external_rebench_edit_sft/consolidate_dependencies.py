"""Plan byte-preserving Kaggle copies without recomputing task dependencies."""

from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path

from worker_inputs import check_input_limit, checkpoint_kernel


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def build_plan(value, metadata_dir, state):
    external = value["external_data"]
    if not state["workers"] or any(w["phase"] != "finished" for w in state["workers"].values()):
        raise ValueError("Dependency workers have not all finished preservation")
    expected_count = state.get("inherited_processed_issues", 0) + sum(
        w["processed_issues"] for w in state["workers"].values()
    )
    if expected_count != state["total_issues"]:
        raise ValueError("Saved global dependency count is incomplete")
    saved = {}
    for path in Path(metadata_dir).glob("*-preserved.json"):
        receipt = json.loads(path.read_text())
        manifest_path = path.with_name(path.name.replace("-preserved", "-manifest"))
        if receipt["kernel"] in saved:
            raise ValueError("Duplicate preservation receipt")
        saved[receipt["kernel"]] = receipt, manifest_path
    parts, receipts, source_shas = [], {}, set()
    for root in external["dependency_dirs"]:
        kernel = checkpoint_kernel(root)
        receipt, path = saved[kernel]
        content = path.read_bytes()
        sha = hashlib.sha256(content).hexdigest()
        if sha != receipt["manifest_sha256"] or sha != external["dependency_part_manifests"][root]:
            raise ValueError("Saved checkpoint manifest changed")
        manifest = json.loads(content)
        if (
            manifest["revision"] != external["revision"]
            or manifest["preparation_source_sha256"]
            != external["dependency_preparation_source_sha256"]
        ):
            raise ValueError("Dependency preparation contract changed")
        source_shas.add(manifest["source_manifest_sha256"])
        for name, file_sha in manifest["files"].items():
            if name.startswith("dependency_receipts/"):
                if name in receipts:
                    raise ValueError("Duplicate task receipt across saved parts")
                receipts[name] = file_sha
        parts.append(
            {
                "root": root,
                "kernel": kernel,
                "manifest_sha256": sha,
                "manifest_path": str(path),
                "output_bytes": manifest["output_bytes"],
                "file_count": len(manifest["files"]),
            }
        )
    if (
        len({p["root"] for p in parts}) != len(parts)
        or len(source_shas) != 1
        or len(receipts) != expected_count
    ):
        raise ValueError("Missing dependency parts or inconsistent source identity")
    maximum = value["runtime"]["dependency_consolidation_max_bytes"]
    groups = []
    for part in sorted(parts, key=lambda p: (-p["output_bytes"], p["root"])):
        # Include each unchanged manifest itself in the capacity estimate.
        size = part["output_bytes"] + Path(part["manifest_path"]).stat().st_size
        if size > maximum:
            raise ValueError("One checkpoint exceeds consolidation capacity")
        group = next(
            (
                g
                for g in groups
                if g["estimated_bytes"] + size <= maximum
                and len(g["parts"]) < value["runtime"]["kaggle_max_data_sources"] - 1
            ),
            None,
        )
        if group is None:
            group = {"kind": f"deps_merge_{len(groups) + 1:03d}", "estimated_bytes": 0, "parts": []}
            groups.append(group)
        group["parts"].append(part)
        group["estimated_bytes"] += size
    plan = {
        "source_parts": parts,
        "groups": groups,
        "processed_issues": expected_count,
        "receipt_set_sha256": digest(receipts),
        "revision": external["revision"],
        "preparation_source_sha256": external["dependency_preparation_source_sha256"],
        "source_manifest_sha256": source_shas.pop(),
    }
    plan["plan_sha256"] = digest(plan)
    return plan


def configure_notebooks(experiment, value, plan):
    import jupytext

    experiment = Path(experiment)
    template = (experiment / "consolidation_notebook.py").read_text()
    value["external_data"]["dependency_consolidation"] = plan
    runtime = value["runtime"]["kaggle"]
    for group in plan["groups"]:
        kind = group["kind"]
        runtime[kind] = {
            "enable_gpu": False,
            "enable_internet": False,
            "machine_shape": None,
            "dataset_sources": [],
            "model_sources": [],
            "kernel_sources": [p["kernel"] for p in group["parts"]],
            "docker_image": runtime["dependencies"]["docker_image"],
            "docker_image_pinning_type": "original",
            "include_experiment_sources": False,
            "bootstrap_files": ["config.yaml"],
        }
        if kind not in value["experiment"]["notebooks"]:
            value["experiment"]["notebooks"].append(kind)
        source = experiment / f"{experiment.name}_{kind}.py"
        code = template.replace('GROUP_ID = "__GROUP__"', f'GROUP_ID = "{kind}"')
        if source.exists() and source.read_text() != code:
            raise ValueError("Existing consolidation notebook changed; inspect before retrying")
        if not source.exists():
            source.write_text(code)
            notebook = jupytext.read(source)
            executable = "\n\n".join(
                cell.source for cell in notebook.cells if cell.cell_type == "code"
            )
            if ast.dump(ast.parse(code), include_attributes=False) != ast.dump(
                ast.parse(executable), include_attributes=False
            ):
                raise ValueError("Notebook conversion removed or changed executable code")
            jupytext.write(notebook, source.with_suffix(".ipynb"))
    return value


def verify_group(plan, group, directory):
    directory = Path(directory)
    manifest = json.loads((directory / "input_manifest.json").read_text())
    proof = json.loads((directory / "verification.json").read_text())
    manifest_sha = hashlib.sha256((directory / "input_manifest.json").read_bytes()).hexdigest()
    expected_files = {}
    for part in group["parts"]:
        sha = part["manifest_sha256"]
        original = Path(part["manifest_path"]).read_bytes()
        if hashlib.sha256(original).hexdigest() != sha:
            raise ValueError("Local original manifest changed")
        expected_files[f"parts/{sha}/input_manifest.json"] = sha
        expected_files.update(
            {f"parts/{sha}/{name}": item for name, item in json.loads(original)["files"].items()}
        )
    if (
        manifest.get("plan_sha256") != plan["plan_sha256"]
        or manifest.get("files") != expected_files
    ):
        raise ValueError("Consolidated file inventory differs from original parts")
    if (
        proof.get("manifest_sha256") != manifest_sha
        or proof.get("all_files_verified") is not True
        or proof.get("verified_files") != len(expected_files)
    ):
        raise ValueError("Consolidated file verification is incomplete")
    return manifest_sha


def attach_consolidated(value, plan, jobs):
    updated = copy.deepcopy(value)
    old = {p["kernel"] for p in plan["source_parts"]}
    kernels = []
    for group in plan["groups"]:
        job = jobs[group["kind"]]
        if job["phase"] != "verified":
            raise ValueError("Not all consolidated outputs are verified")
        kernels.append(job["metadata"]["id"])
    if len(set(kernels)) != len(kernels):
        raise ValueError("Consolidation outputs are not distinct")
    # Keep the original manifest catalog and precedence. dependency_part_root
    # resolves each byte-identical nested manifest by SHA in the attached outputs.
    for kind in ("data", "inference"):
        settings = updated["runtime"]["kaggle"][kind]
        settings["kernel_sources"] = [
            s for s in settings["kernel_sources"] if s not in old and s not in kernels
        ] + kernels
        check_input_limit(
            {**settings, "competition_sources": ["gemma-4-developer-agent"]},
            updated["runtime"]["kaggle_max_data_sources"],
        )
    return updated
