"""Freeze the reviewed Sphinx names and regrade immutable saved Kaggle evidence."""

import ast
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import jupytext

import build_experiment as build
import run_environment_repair as repair

from environment import test_node_contract_sha256, test_nodes, verify_junit_report

EXP, ART = repair.EXP, repair.execution.ARTIFACTS
INSTANCE = "tox-dev__sphinx-autodoc-typehints-474"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sync_grading(kind):
    """Replace only grading helpers; retain each notebook's other runtime code."""
    path = EXP / f"{EXP.name}_{kind}.py"
    source = path.read_text()
    canonical = (EXP / "environment.py").read_text()
    helpers = {
        node.name: ast.get_source_segment(canonical, node)
        for node in ast.parse(canonical).body
        if isinstance(node, ast.FunctionDef)
        and node.name in {"test_node_contract_sha256", "test_nodes", "verify_junit_report"}
    }
    lines = source.splitlines(keepends=True)
    edits = []
    present = set()
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and node.name in helpers:
            present.add(node.name)
            edits.append((node.lineno - 1, node.end_lineno, helpers[node.name] + "\n"))
        if isinstance(node, ast.ClassDef) and node.name == "ExternalEnvironment":
            method = next(n for n in node.body if getattr(n, "name", "") == "_verify_in_environment")
            assignments = {
                n.targets[0].id: n
                for n in method.body
                if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
            }
            # The legacy block is inline; an already synchronized method is unchanged.
            if "states" in assignments:
                start, end = assignments["states"], assignments["verification"]
                edits.append((
                    start.lineno - 1, end.end_lineno,
                    "        verification = verify_junit_report(\n"
                    "            self.task, self.settings, report, result.returncode\n"
                    "        )\n",
                ))
    for start, end, replacement in sorted(edits, reverse=True):
        lines[start:end] = [replacement]
    source = "".join(lines).replace(
        "        fail, passed = test_nodes(self.task)",
        "        test_nodes(self.task, self.settings)",
    )
    missing = [helpers[name] for name in helpers if name not in present]
    source = source.replace("def test_nodes(", "\n\n".join(missing) + "\n\n\ndef test_nodes(", 1)
    build.write_notebook(kind, [source])
    notebook = jupytext.read(path)
    jupytext.write(notebook, path.with_suffix(".ipynb"))
    code = "\n\n".join(cell.source for cell in notebook.cells if cell.cell_type == "code")
    assert ast.dump(ast.parse(code)) == ast.dump(ast.parse(path.read_text()))


def main():
    with repair.execution.execution_lock(ART / "execution.lock"):
        assessment_path = ART / "env_compat_verify_v1_assessment_20261020.json"
        evidence_path = ART / "env_compat_verify_v1_results_20261020.json"
        assessment = json.loads(assessment_path.read_text())
        evidence = json.loads(evidence_path.read_text())
        assert sha(evidence_path) == assessment["source_evidence_sha256"]
        task_path = EXP / "assets/environment_compatibility_tasks.json"
        task = next(t for t in json.loads(task_path.read_text()) if t["instance_id"] == INSTANCE)
        assert task["base_commit"] == "c8be42f9036fd87219fbd56d00689cd372f2465a"
        root = ART / "kaggle_outputs/env_compat_verify-v1/artifacts/environment_verification"
        manifest_path = root / "input_manifest.json"
        assert sha(manifest_path) == evidence["manifest_sha256"]
        manifest = json.loads(manifest_path.read_text())
        assert sha(root / "summary.json") == manifest["files"]["summary.json"]
        row = next(r for r in evidence["records"] if r["instance_id"] == INSTANCE)
        paths = [task_path, assessment_path, evidence_path, manifest_path, root / "summary.json"]
        for name in (
            "execution_state.json", "teacher_preparation_state.json",
            "dependency_parallel_state.json", "environment_repair_run_20261020.json",
            "environment_compatibility_run_20261020.json",
            "environment_compatibility_continuation.json",
        ):
            paths.append(ART / name)
        for record in evidence["records"]:
            for name, item in record["files"].items():
                path = Path(item["path"])
                assert sha(path) == item["sha256"] == manifest["files"][name]
                paths.append(path)
        protected = {path: sha(path) for path in paths}
        aliases = {}
        all_names = {
            phase: [
                case.get("file") + "::" + case.get("name")
                for case in ET.parse(root / INSTANCE / phase / "junit.xml").iter("testcase")
            ] for phase in ("empty", "gold")
        }
        for candidate in assessment["sphinx_node_mapping_candidates"]:
            short = candidate["dataset_node"]
            names = candidate["candidates"]["empty"]
            assert names == candidate["candidates"]["gold"]
            assert short in task["PASS_TO_PASS"]
            for phase in all_names:
                assert names == [name for name in all_names[phase] if name.split(maxsplit=1)[0] == short]
            aliases[short] = names
        assert len(aliases) == 10 and sum(map(len, aliases.values())) == 13
        assert sorted(map(len, aliases.values())) == [1] * 8 + [2, 3]
        value = repair.execution.config()
        settings = value["external_data"]
        original_settings = json.loads(json.dumps(settings))
        policy = {
            "base_commit": task["base_commit"],
            "source_contract_sha256": test_node_contract_sha256(task),
            "pass_to_pass": aliases,
            "evidence": {
                "kernel": "kentookumura/exp005-env-compat-verify",
                "version": 1,
                "manifest_sha256": evidence["manifest_sha256"],
                "junit_sha256": {
                    phase: manifest["files"][f"{INSTANCE}/{phase}/junit.xml"]
                    for phase in ("empty", "gold")
                },
            },
            "authorization": "2026-10-20 user: Sphinxのテスト名の照合を修正してください",
        }
        settings.setdefault("test_node_mappings", {})[INSTANCE] = policy
        # This field describes current source for a FUTURE preparation. The two
        # completed plans and all saved input/source SHA contracts remain fixed.
        settings["dependency_preparation_next_source_sha256"] = hashlib.sha256(
            b"\n".join(
                (EXP / name).read_bytes()
                for name in ("prepare_external_dependencies.py", "environment.py")
            )
        ).hexdigest()
        fail, passed = test_nodes(task, settings)
        assert len(fail) == 1 and len(passed) == 82 and len(set([*fail, *passed])) == 83
        results = {}
        for phase in ("empty", "gold"):
            report = root / INSTANCE / phase / "junit.xml"
            results[phase] = verify_junit_report(task, settings, report, row[phase]["returncode"])
            results[phase]["full_command_junit_counts"] = row[phase]["full_command_junit_counts"]
            results[phase]["required_test_counts"] = dict(Counter(results[phase]["tests"].values()))
        assert results["empty"]["fail_to_pass_all_failed"] and not results["empty"]["resolved"]
        assert results["gold"]["resolved"]
        assert not results["empty"]["collection_errors"] and not results["gold"]["collection_errors"]
        repair.execution.write_config(value)
        for kind in ("data", "inference", "env_compat_verify"):
            sync_grading(kind)
        assert all(sha(path) == digest for path, digest in protected.items())
        current = repair.execution.config()["external_data"]
        changed_keys = {"test_node_mappings", "dependency_preparation_next_source_sha256"}
        assert {k: v for k, v in current.items() if k not in changed_keys} == {
            k: v for k, v in original_settings.items() if k not in changed_keys
        }
        output = {
            "at_jst": datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
            "instance_id": INSTANCE,
            "operation": "local regrading of SHA-verified saved Kaggle v1 JUnit, no task execution",
            "source_evidence": str(evidence_path),
            "source_evidence_sha256": sha(evidence_path),
            "original_environment_verified": row["environment_verified"],
            "environment_verified_after_name_correction": True,
            "test_node_mapping": policy,
            "current_preparation_source_sha256": settings["dependency_preparation_next_source_sha256"],
            "original_pass_to_pass_count": len(task["PASS_TO_PASS"]),
            "expanded_pass_to_pass_count": len(passed),
            "fail_to_pass_count": len(fail),
            "corrected_source_names": len(aliases),
            "required_exact_names_for_correction": sum(map(len, aliases.values())),
            "results": results,
            "protected_file_sha256": {str(p): digest for p, digest in protected.items()},
            "updated_source_sha256": {
                str(p.relative_to(EXP)): sha(p) for p in (
                    EXP / "environment.py",
                    *(EXP / f"{EXP.name}_{kind}{ext}" for kind in ("data", "inference", "env_compat_verify")
                      for ext in (".py", ".ipynb")),
                )
            },
            "additional_push_performed": False,
            "teacher_data_v3_still_blocked": True,
            "recurring_monitor": "PAUSED",
        }
        target = ART / "sphinx_test_node_reassessment_20261020.json"
        repair.execution.save(target, output)
        print(json.dumps({
            "artifact": str(target),
            "required_tests": len(fail) + len(passed),
            "empty": results["empty"]["required_test_counts"],
            "gold": results["gold"]["required_test_counts"],
            "environment_verified": True,
        }, indent=2))


if __name__ == "__main__":
    main()
