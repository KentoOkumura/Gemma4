"""Teacher generation must consume fixed repaired inputs without stale fallback."""

import ast
import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture(params=["module", "progress", "data", "inference"])
def repair(monkeypatch, request):
    monkeypatch.syspath_prepend(str(EXP))
    spec = importlib.util.spec_from_file_location(
        "teacher_input_repair", EXP / "environment_repair.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if request.param == "progress":
        from dependency_inputs import InputVerification

        original = module.attach_verified_repair_inputs
        module.attach_verified_repair_inputs = lambda config: original(
            config, InputVerification(config)
        )
    elif request.param in {"data", "inference"}:
        # Historical data v5 and inference sources remain pinned. Test their
        # actual embedded validation against the same acceptance/rejection cases.
        path = EXP / f"{EXP.name}_{request.param}.py"
        names = {
            "repair_digest",
            "find_repair_manifest",
            "checked_repair_file",
            "verify_repair_input",
            "attach_verified_repair_inputs",
        }
        nodes = [
            n
            for n in ast.parse(path.read_text()).body
            if isinstance(n, ast.FunctionDef) and n.name in names
        ]
        assert {n.name for n in nodes} == names
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), module.__dict__)
    return module


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


def fixture_inputs(tmp_path, repair):
    root = tmp_path / "input" / "repaired"
    plan = {
        "task_ids": ["one", "unselected"],
        "next_preparation_source_sha256": "new-source",
        "source_manifest_sha256": "old-input",
    }
    plan["plan_sha256"] = repair.repair_digest(plan)
    for issue in plan["task_ids"]:
        name = "wheels/" + issue + "/build.whl"
        save(root / name, {"payload": issue})
        receipt = {
            "instance_id": issue,
            "ready": True,
            "offline_install_verified": True,
            "repair_plan_sha256": plan["plan_sha256"],
            "preparation_source_sha256": "new-source",
            "files": {name: repair.file_sha(root / name)},
        }
        save(root / "dependency_receipts" / (issue + ".json"), receipt)
    binary = root / "interpreters/3.10/bin/python3"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"fixture interpreter, never executed")
    manifest = {
        "plan_sha256": plan["plan_sha256"],
        "source_manifest_sha256": "old-input",
        "preparation_source_sha256": "new-source",
        "tasks": plan["task_ids"],
        "ready_tasks": plan["task_ids"],
        "files": {
            str(p.relative_to(root)): repair.file_sha(p) for p in root.rglob("*") if p.is_file()
        },
    }
    save(root / "input_manifest.json", manifest)
    digest = repair.file_sha(root / "input_manifest.json")
    save(
        root / "verification.json",
        {
            "manifest_sha256": digest,
            "all_files_verified": True,
            "verified_files": len(manifest["files"]),
        },
    )
    config = {
        "external_data": {
            "plan": plan,
            "dependency_metadata_transport": {"input_root": str(tmp_path / "input")},
            "dependency_source_cache_dir": str(tmp_path / "cache"),
            "dependency_dirs": ["old-verified-input"],
            "verified_environment_repairs": [
                {
                    "plan_key": "plan",
                    "manifest_sha256": digest,
                    "task_ids": ["one"],
                }
            ],
        }
    }
    return root, config


def test_selects_only_verified_receipts_after_original_inputs(tmp_path, repair):
    root, config = fixture_inputs(tmp_path, repair)
    before = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
    roots = repair.attach_verified_repair_inputs(config)
    view = Path(roots[0])
    assert config["external_data"]["dependency_dirs"] == ["old-verified-input", str(view)]
    assert (view / "dependency_receipts/one.json").is_file()
    assert not (view / "dependency_receipts/unselected.json").exists()
    assert (view / "wheels/one/build.whl").is_file()
    binary = view / "interpreters/3.10/bin/python3"
    assert binary.is_file() and not binary.is_symlink() and binary.stat().st_mode & 0o111
    assert all(p.read_bytes() == content for p, content in before.items())
    with pytest.raises(ValueError, match="must be fresh"):
        repair.attach_verified_repair_inputs(config)


@pytest.mark.parametrize(
    "damage",
    [
        "file",
        "manifest",
        "proof",
        "plan",
        "missing_input",
        "unready_selection",
        "duplicate_selection",
    ],
)
def test_unverified_repairs_cannot_fall_back_to_old_receipts(tmp_path, repair, damage):
    root, config = fixture_inputs(tmp_path, repair)
    settings = config["external_data"]
    if damage == "file":
        (root / "wheels/one/build.whl").write_bytes(b"changed")
    elif damage == "manifest":
        (root / "input_manifest.json").write_text("{}")
    elif damage == "proof":
        value = json.loads((root / "verification.json").read_text())
        value["all_files_verified"] = False
        save(root / "verification.json", value)
    elif damage == "plan":
        settings["plan"]["task_ids"] = ["changed"]
    elif damage == "missing_input":
        settings["dependency_metadata_transport"]["input_root"] = str(tmp_path / "missing")
    elif damage == "unready_selection":
        settings["verified_environment_repairs"][0]["task_ids"] = ["not-prepared"]
    else:
        settings["verified_environment_repairs"].append(
            copy.deepcopy(settings["verified_environment_repairs"][0])
        )
    with pytest.raises(ValueError):
        repair.attach_verified_repair_inputs(config)
    assert settings["dependency_dirs"] == ["old-verified-input"]


def test_unmapped_experiments_keep_their_inputs(repair):
    config = {"external_data": {"dependency_dirs": ["original"]}}
    assert repair.attach_verified_repair_inputs(config) == []
    assert config["external_data"]["dependency_dirs"] == ["original"]


def test_final_configuration_and_embedded_runtime_are_consistent():
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    entries = config["external_data"]["verified_environment_repairs"]
    assert [issue for entry in entries for issue in entry["task_ids"]] == [
        "meltano__sdk-1881",
        "tox-dev__sphinx-autodoc-typehints-474",
        "qiskit__qiskit-terra-5662",
    ]
    assert not config["external_data"].get("resume_dir")

    def definitions(path):
        return {
            n.name: ast.dump(n)
            for n in ast.parse(path.read_text()).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))
        }

    environment = definitions(EXP / "environment.py")
    historical_repair = definitions(EXP / f"{EXP.name}_data.py")["attach_verified_repair_inputs"]
    for kind in ("data", "inference"):
        path = EXP / f"{EXP.name}_{kind}.py"
        source = path.read_text()
        embedded = definitions(path)
        for name in (
            "ExternalEnvironment",
            "task_dependency_constraints",
            "configure_test_command",
            "verify_junit_report",
        ):
            assert embedded[name] == environment[name]
        assert embedded["attach_verified_repair_inputs"] == historical_repair
        if kind == "data":
            assert "    attach_verified_repair_inputs(CONFIG)\n" in source
        else:
            # Use the verified per-task repair receipts, as in the completed
            # teacher workers, without copying every dependency payload.
            task_inputs = definitions(EXP / "task_dependency_inputs.py")
            assert embedded["TaskDependencyInputs"] == task_inputs["TaskDependencyInputs"]
            assert "TASK_INPUTS.stage(ROW)" in source
        settings = config["runtime"]["kaggle"][kind]
        assert all(entry["kernel"] in settings["kernel_sources"] for entry in entries)
        assert (
            len(settings["kernel_sources"])
            + len(settings["dataset_sources"])
            + len(settings["model_sources"])
            + 1
            <= config["runtime"]["kaggle_max_data_sources"]
        )
    fingerprint = hashlib.sha256(
        b"\n".join(
            (EXP / name).read_bytes()
            for name in ("prepare_external_dependencies.py", "environment.py")
        )
    ).hexdigest()
    assert config["external_data"]["dependency_preparation_next_source_sha256"] == fingerprint


def test_sphinx_inventory_survives_repair_view_then_strict_runtime_check(
    tmp_path, repair, monkeypatch
):
    import importlib

    monkeypatch.syspath_prepend(str(EXP))
    environment = importlib.import_module("environment")
    root, config = fixture_inputs(tmp_path, repair)
    policy = {
        "base_commit": "base",
        "inventory": {
            "raw_file": "inventories/python.inv",
            "json_file": "inventories/python.json",
            "project": "Python",
            "cache_key": "inventory/python",
        },
    }
    save(root / policy["inventory"]["json_file"], {"project": "Python", "count": 1})
    (root / policy["inventory"]["raw_file"]).write_bytes(b"raw inventory")
    receipt_path = root / "dependency_receipts/one.json"
    receipt = json.loads(receipt_path.read_text())
    receipt["test_runtime"] = policy
    receipt["files"].update(
        {
            policy["inventory"][key]: repair.file_sha(root / policy["inventory"][key])
            for key in ("raw_file", "json_file")
        }
    )
    save(receipt_path, receipt)
    manifest_path = root / "input_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["files"].update(receipt["files"])
    manifest["files"]["dependency_receipts/one.json"] = repair.file_sha(receipt_path)
    save(manifest_path, manifest)
    sha = repair.file_sha(manifest_path)
    save(
        root / "verification.json",
        {
            "manifest_sha256": sha,
            "all_files_verified": True,
            "verified_files": len(manifest["files"]),
        },
    )
    config["external_data"]["verified_environment_repairs"][0]["manifest_sha256"] = sha
    config["external_data"]["task_test_runtime"] = {"one": policy}
    view = Path(repair.attach_verified_repair_inputs(config)[0])
    for key in ("raw_file", "json_file"):
        assert not (view / policy["inventory"][key]).is_symlink()
    task = {
        "instance_id": "one",
        "base_commit": "base",
        "install_config": {"test_cmd": "pytest -p no:cacheprovider tests"},
    }
    command = environment.configure_test_command(
        task, config["external_data"], view, receipt, tmp_path / "tests"
    )
    assert "-p cacheprovider" in command
    f = view / policy["inventory"]["raw_file"]
    f.unlink()
    f.symlink_to(root / policy["inventory"]["raw_file"])
    with pytest.raises(ValueError, match="input_path_escapes"):
        environment.configure_test_command(
            task, config["external_data"], view, receipt, tmp_path / "tests2"
        )
