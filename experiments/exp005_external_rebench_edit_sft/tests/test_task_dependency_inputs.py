"""Per-task input checks preserve selection and reject corrupt consumed bytes."""

import ast
import copy
import importlib
import json
from contextlib import nullcontext
from pathlib import Path

import pytest

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    monkeypatch.syspath_prepend(str(EXP.parents[1] / "studies/exp005_implementation"))
    return (
        importlib.import_module("task_dependency_inputs"),
        importlib.import_module("dependency_inputs"),
        importlib.import_module("build_task_input_candidates_20261025"),
    )


def write(root, name, value):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(value if isinstance(value, bytes) else json.dumps(value).encode())
    return path


@pytest.fixture
def bundle(tmp_path, modules, monkeypatch):
    module, inputs, _ = modules
    base, old, latest = [tmp_path / "mount" / name for name in ("base", "old", "latest")]
    config = {
        "runtime": {"checkpoint_progress_interval_files": 2, "kaggle_log_retry_seconds": 30},
        "external_data": {
            "revision": "fixed",
            "dependency_preparation_source_sha256": "impl",
            "dependency_metadata_transport": {"input_root": str(tmp_path / "mount")},
            "dependency_source_cache_dir": str(tmp_path / "cache"),
            "dependency_dirs": [str(old), str(latest)],
            "dependency_part_manifests": {},
        },
    }
    task = {
        "instance_id": "one",
        "snapshot_file": "snapshots/one.tar",
        "install_config": {"base_image_name": "python_base_310"},
    }
    write(base, "tasks.jsonl", b"metadata")
    for root in (old, latest):
        write(root, "interpreters/3.10/bin/python3", root.name.encode())
        write(root, "interpreters/3.10/lib/runtime.py", root.name.encode())
        write(root, "snapshots/one.tar", root.name.encode())
        write(root, "wheels/one/pinned.whl", root.name.encode())
        write(root, "wheels/other/large.whl", b"unselected")
        write(
            root,
            "dependency_receipts/one.json",
            {
                "instance_id": "one",
                "ready": True,
                "files": {"wheels/one/pinned.whl": inputs.file_sha(root / "wheels/one/pinned.whl")},
            },
        )
        write(root, "dependency_receipts/other.json", {"instance_id": "other", "ready": False})
    manifests = {}
    for root in (base, old, latest):
        value = {
            "revision": "fixed",
            "preparation_source_sha256": "impl",
            "files": {
                str(p.relative_to(root)): inputs.file_sha(p) for p in root.rglob("*") if p.is_file()
            },
        }
        manifests[root] = value
        pin = inputs.file_sha(write(root, "input_manifest.json", value))
        if root != base:
            config["external_data"]["dependency_part_manifests"][str(root)] = pin
    task["snapshot_sha256"] = inputs.file_sha(old / "snapshots/one.tar")
    verification = inputs.InputVerification(config)
    monkeypatch.setattr(verification, "immutable", lambda p: p.is_relative_to(tmp_path / "mount"))
    return {
        "config": config,
        "base": base,
        "old": old,
        "latest": latest,
        "task": task,
        "manifests": manifests,
        "verification": verification,
        "module": module,
        "inputs": inputs,
        "tmp": tmp_path,
    }


def index(bundle):
    return bundle["module"].TaskDependencyInputs(
        bundle["config"],
        bundle["base"],
        bundle["manifests"][bundle["base"]],
        bundle["verification"],
    )


def repin(bundle, root):
    manifest = bundle["manifests"][root]
    manifest["files"] = {
        str(p.relative_to(root)): bundle["inputs"].file_sha(p)
        for p in root.rglob("*")
        if p.is_file() and p.name != "input_manifest.json"
    }
    path = write(root, "input_manifest.json", manifest)
    bundle["config"]["external_data"]["dependency_part_manifests"][str(root)] = bundle[
        "inputs"
    ].file_sha(path)


def test_only_consumed_payload_is_read_and_selection_matches_existing_environment(
    bundle, monkeypatch
):
    before = copy.deepcopy(bundle["config"])
    original = bundle["verification"].sha
    reads = []

    def tracked(path):
        reads.append(str(path))
        assert "wheels/other" not in str(path)
        return original(path)

    monkeypatch.setattr(bundle["verification"], "sha", tracked)
    # Unused history may have changed: no execution path consumes these files.
    write(bundle["old"], "wheels/one/pinned.whl", b"unused old wheel")
    write(bundle["latest"], "interpreters/3.10/lib/runtime.py", b"unused later python")
    manager = index(bundle)
    assert all(Path(p).name == "input_manifest.json" for p in reads)
    view, settings = manager.stage(bundle["task"])
    assert (view / "wheels/one/pinned.whl").read_bytes() == b"latest"
    assert (view / "interpreters/3.10/bin/python3").read_bytes() == b"old"
    assert (view / "interpreters/3.10/lib/runtime.py").read_bytes() == b"old"
    assert (view / "snapshots/one.tar").read_bytes() == b"old"
    assert settings["dependency_dirs"] == []
    assert not (view / "dependency_receipts/other.json").exists()
    assert bundle["config"] == before


@pytest.mark.parametrize(
    "root_name,name",
    [
        ("latest", "dependency_receipts/one.json"),
        ("latest", "wheels/one/pinned.whl"),
        ("old", "snapshots/one.tar"),
        ("old", "interpreters/3.10/bin/python3"),
        ("old", "interpreters/3.10/lib/runtime.py"),
        ("latest", "input_manifest.json"),
    ],
)
@pytest.mark.parametrize("damage", ["change", "delete"])
def test_every_consumed_input_fails_closed(bundle, root_name, name, damage):
    manager = index(bundle)
    path = bundle[root_name] / name
    path.write_bytes(b"corrupted") if damage == "change" else path.unlink()
    with pytest.raises((ValueError, FileNotFoundError)):
        manager.stage(bundle["task"])


def test_latest_failure_never_falls_back_or_reads_interpreter(bundle, monkeypatch):
    write(
        bundle["latest"],
        "dependency_receipts/one.json",
        {
            "instance_id": "one",
            "ready": False,
            "reason": "saved failure",
        },
    )
    repin(bundle, bundle["latest"])
    manager = index(bundle)
    original = bundle["verification"].sha

    def receipt_only(path):
        assert Path(path).name in {"input_manifest.json", "one.json"}
        return original(path)

    monkeypatch.setattr(bundle["verification"], "sha", receipt_only)
    view, _ = manager.stage(bundle["task"])
    assert not json.loads((view / "dependency_receipts/one.json").read_text())["ready"]
    assert not (view / "interpreters").exists()


@pytest.mark.parametrize("name", ["../escape", "/escape", "wheels/../escape", "./alias"])
def test_unsafe_manifest_paths_are_rejected(bundle, name):
    manifest = bundle["manifests"][bundle["latest"]]
    manifest["files"][name] = "0" * 64
    path = write(bundle["latest"], "input_manifest.json", manifest)
    bundle["config"]["external_data"]["dependency_part_manifests"][str(bundle["latest"])] = bundle[
        "inputs"
    ].file_sha(path)
    with pytest.raises(ValueError, match="Unsafe"):
        index(bundle)


def test_selected_symlink_cannot_escape_its_manifest_root(bundle):
    manager = index(bundle)
    path = bundle["latest"] / "wheels/one/pinned.whl"
    path.unlink()
    path.symlink_to(write(bundle["tmp"], "outside", b"latest"))
    with pytest.raises(ValueError, match="escapes"):
        manager.stage(bundle["task"])


def test_readonly_python_bytes_and_file_view_are_reused_across_tasks(bundle, monkeypatch):
    root = bundle["latest"]
    write(root, "snapshots/two.tar", b"second task")
    write(root, "dependency_receipts/two.json", {"instance_id": "two", "ready": True})
    repin(bundle, root)
    manager = index(bundle)
    view1, _ = manager.stage(bundle["task"])
    python1 = view1 / "interpreters/3.10"
    assert python1.is_symlink()
    interpreter_link_inode = (python1 / "bin/python3").lstat().st_ino
    original_open = Path.open

    def no_reread(path, *args, **kwargs):
        assert "interpreters" not in path.parts, "Do not reread immutable Python payload"
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", no_reread)
    task2 = {
        **bundle["task"],
        "instance_id": "two",
        "snapshot_file": "snapshots/two.tar",
        "snapshot_sha256": bundle["manifests"][root]["files"]["snapshots/two.tar"],
    }
    view2, _ = manager.stage(task2)
    assert (view2 / "interpreters/3.10").resolve() == python1.resolve()
    assert (view2 / "interpreters/3.10/bin/python3").lstat().st_ino == interpreter_link_inode


def test_writable_inputs_are_copied_and_verified_again(bundle, monkeypatch):
    monkeypatch.setattr(bundle["verification"], "immutable", lambda p: False)
    manager = index(bundle)
    view, _ = manager.stage(bundle["task"])
    path = view / "wheels/one/pinned.whl"
    assert path.is_file() and not path.is_symlink()
    write(bundle["latest"], "wheels/one/pinned.whl", b"changed after staging")
    assert path.read_bytes() == b"latest"
    manager.output = bundle["tmp"] / "another_attempt"
    with pytest.raises(ValueError, match="hash mismatch"):
        manager.stage(bundle["task"])


def add_repair(bundle, monkeypatch):
    root = bundle["tmp"] / "mount/repair"
    plan = {
        "next_preparation_source_sha256": "fixed repair implementation",
        "source_manifest_sha256": "historical input",
        "task_ids": ["one", "other"],
    }
    plan["plan_sha256"] = bundle["module"].repair_digest(plan)
    inventory = {
        "raw_file": "inventory/objects.inv",
        "json_file": "inventory/objects.json",
        "project": "Python",
        "cache_key": "python_inventory",
    }
    write(root, inventory["raw_file"], b"fixed inventory")
    write(root, inventory["json_file"], {"project": "Python", "count": 1})
    write(root, "wheels/one/pinned.whl", b"repaired")
    files = {
        name: bundle["inputs"].file_sha(root / name)
        for name in (inventory["raw_file"], inventory["json_file"], "wheels/one/pinned.whl")
    }
    receipt = {
        "instance_id": "one",
        "ready": True,
        "offline_install_verified": True,
        "repair_plan_sha256": plan["plan_sha256"],
        "preparation_source_sha256": plan["next_preparation_source_sha256"],
        "test_runtime": {"inventory": inventory},
        "files": files,
    }
    write(root, "dependency_receipts/one.json", receipt)
    write(root, "dependency_receipts/other.json", {"instance_id": "other", "ready": True})
    document = {
        "plan_sha256": plan["plan_sha256"],
        "preparation_source_sha256": plan["next_preparation_source_sha256"],
        "source_manifest_sha256": plan["source_manifest_sha256"],
        "tasks": plan["task_ids"],
        "ready_tasks": ["one", "other"],
        "files": {
            str(p.relative_to(root)): bundle["inputs"].file_sha(p)
            for p in root.rglob("*")
            if p.is_file()
        },
    }
    expected = bundle["inputs"].file_sha(write(root, "input_manifest.json", document))
    write(
        root,
        "verification.json",
        {
            "manifest_sha256": expected,
            "all_files_verified": True,
            "verified_files": len(document["files"]),
        },
    )
    settings = bundle["config"]["external_data"]
    settings["repair_plan"] = plan
    settings["verified_environment_repairs"] = [
        {"plan_key": "repair_plan", "manifest_sha256": expected, "task_ids": ["one"]}
    ]
    original = bundle["verification"].manifest_root
    monkeypatch.setattr(
        bundle["verification"],
        "manifest_root",
        lambda value, pin: root if pin == expected else original(value, pin),
    )
    return root, receipt


def test_repair_selection_and_real_sphinx_inventory_are_preserved(bundle, monkeypatch):
    root, receipt = add_repair(bundle, monkeypatch)
    manager = index(bundle)
    assert manager.receipts["dependency_receipts/other.json"]["root"] == bundle["latest"]
    view, _ = manager.stage(bundle["task"])
    assert (view / "wheels/one/pinned.whl").read_bytes() == b"repaired"
    assert (view / "interpreters/3.10/bin/python3").read_bytes() == b"old"
    for key in ("raw_file", "json_file"):
        name = receipt["test_runtime"]["inventory"][key]
        assert (view / name).resolve().is_relative_to(view)
        assert not (view / name).is_symlink()
        assert (view / name).read_bytes() == (root / name).read_bytes()


@pytest.mark.parametrize(
    "name", ["inventory/objects.inv", "inventory/objects.json", "verification.json"]
)
def test_repair_inventory_and_proof_corruption_are_rejected(bundle, monkeypatch, name):
    root, _ = add_repair(bundle, monkeypatch)
    write(root, name, b"corrupted")
    with pytest.raises(ValueError):
        index(bundle).stage(bundle["task"])


@pytest.mark.parametrize("number", range(1, 6))
def test_candidates_keep_worker_contracts_and_only_change_input_use(modules, number):
    builder = modules[2]
    source = (EXP / f"{EXP.name}_data_worker_{number:03d}.py").read_text()
    candidate = builder.candidate(source)
    before, after = ast.parse(source), ast.parse(candidate)
    definitions = {
        n.name: ast.dump(n) for n in after.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))
    }
    for node in before.body:
        if isinstance(node, (ast.ClassDef, ast.FunctionDef)):
            assert definitions[node.name] == ast.dump(node)
    assert (
        source.split("# ## 7. Save corpus and diagnostics")[1]
        == candidate.split("# ## 7. Save corpus and diagnostics")[1]
    )
    assert builder.candidate(candidate) == candidate


@pytest.mark.parametrize("failure", [ValueError("corrupt input"), "deadline"])
def test_input_failure_is_not_sealed_and_deadline_saves_only_previous_tasks(
    modules, tmp_path, failure
):
    builder = modules[2]
    deadline = importlib.import_module("data_deadline").CorpusDeadline
    source = (EXP / f"{EXP.name}_data_worker_002.py").read_text()
    tree = ast.parse(builder.candidate(source))
    replay = next(
        n for n in tree.body if isinstance(n, ast.If) and "TASK_INPUTS.stage" in ast.unparse(n)
    )
    task = {"instance_id": "one"}

    class Staging:
        def stage(self, task):
            raise deadline() if failure == "deadline" else failure

    scope = {
        "__name__": "__main__",
        "PARTITION_TASKS": [task],
        "OUTPUT": tmp_path,
        "INPUT_MANIFEST": {},
        "DATA_CONFIG_CONTRACT": {},
        "PACKAGE_DIR": tmp_path,
        "INHERITED_CONTRACTS": {},
        "digest": lambda x: "sha",
        "file_sha": lambda p: "sha",
        "resume_issue": lambda *a: None,
        "time": type("Clock", (), {"monotonic": lambda: 0}),
        "DATA_STARTED": 0,
        "DATA_SESSION_SECONDS": 100,
        "DATA_ISSUE_LIMIT": 10,
        "DATA_DEADLINE": 100,
        "CorpusTimeBudget": lambda d: nullcontext(),
        "CorpusDeadline": deadline,
        "TASK_INPUTS": Staging(),
        "json": json,
        "seal_issue": lambda *a: pytest.fail("Unverified task must never be sealed"),
    }
    code = compile(ast.Module(body=[replay], type_ignores=[]), "replay", "exec")
    if failure == "deadline":
        exec(code, scope)
        assert scope["AUDITS"] == scope["EXAMPLES"] == []
    else:
        with pytest.raises(ValueError, match="corrupt input"):
            exec(code, scope)
