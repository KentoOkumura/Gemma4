"""Exercise the real fixed bnb source with lightweight unrelated dependencies."""

import ast
import hashlib
import importlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
ORIGINAL = (EXP / "assets/accelerate_1_15_0_bnb.py.txt").read_text()


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    module = importlib.import_module("training")
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    config["training"].pop("dependency_supplement", None)
    config["training"]["dependency_repairs"] = {
        "accelerate_bnb_import": config["training"]["dependency_repairs"]["accelerate_bnb_import"]
    }
    package = tmp_path / "accelerate/utils"
    package.mkdir(parents=True)
    installed = package / "bnb.py"
    installed.write_text(ORIGINAL)
    distribution = SimpleNamespace(version="1.15.0", locate_file=lambda name: tmp_path / name)
    monkeypatch.setattr(module.importlib.metadata, "distribution", lambda name: distribution)
    return module, config, installed, distribution


def test_accelerate_repair_pins_real_source_and_preserves_function_calculations(runtime):
    module, config, _, _ = runtime
    rule = config["training"]["dependency_repairs"]["accelerate_bnb_import"]
    assert hashlib.sha256(ORIGINAL.encode()).hexdigest() == rule["source_sha256"]
    repaired = module.repair_accelerate_bnb_imports(ORIGINAL)
    assert hashlib.sha256(repaired.encode()).hexdigest() == rule["repaired_sha256"]
    before, after = ast.parse(ORIGINAL), ast.parse(repaired)
    before.body = [
        n for n in before.body if not (isinstance(n, ast.ImportFrom) and n.module == "big_modeling")
    ]
    imports = {}
    for node in after.body:
        if isinstance(node, ast.FunctionDef):
            inner = [
                n for n in node.body if isinstance(n, ast.ImportFrom) and n.module == "big_modeling"
            ]
            if inner:
                imports[node.name] = [alias.name for n in inner for alias in n.names]
                node.body = [n for n in node.body if n not in inner]
    assert imports == {
        "load_and_quantize_model": ["dispatch_model", "init_empty_weights"],
        "get_keys_to_not_convert": ["init_empty_weights"],
    }
    assert ast.dump(before) == ast.dump(after)


def write_import_fixture(root, bnb):
    # Preserve all real bnb code. Stub only unrelated torch/quantization APIs and
    # reproduce the observed big_modeling -> hooks -> utils -> bnb import chain.
    files = {
        "accelerate/__init__.py": "",
        "accelerate/big_modeling.py": (
            "from contextlib import contextmanager\nfrom .hooks import marker\n"
            "calls = []\n"
            "@contextmanager\ndef init_empty_weights():\n"
            "    calls.append('init_empty_weights')\n    yield\n"
            "def dispatch_model(*a, **k): return 'dispatched'\n"
        ),
        "accelerate/hooks.py": "from .utils import load_and_quantize_model\nmarker = True\n",
        "accelerate/utils/__init__.py": (
            "from .bnb import load_and_quantize_model, has_4bit_bnb_layers\n"
        ),
        "accelerate/utils/bnb.py": "from __future__ import annotations\n" + bnb,
        "accelerate/utils/imports.py": (
            "def is_4bit_bnb_available(): return False\ndef is_8bit_bnb_available(): return False\n"
        ),
        "accelerate/utils/dataclasses.py": "class BnbQuantizationConfig: pass\n",
        "accelerate/utils/modeling.py": (
            "def find_tied_parameters(model): return []\n"
            "def unused(*a, **k): raise AssertionError('unexpected model computation')\n"
            "get_balanced_memory = infer_auto_device_map = load_checkpoint_in_model = unused\n"
            "offload_weight = set_module_tensor_to_device = unused\n"
        ),
        "torch/__init__.py": "from . import nn\n",
        "torch/nn/__init__.py": "class Module: pass\n",
        "check.py": (
            "from types import SimpleNamespace\n"
            "from accelerate import big_modeling\n"
            "from accelerate.utils.bnb import get_keys_to_not_convert, load_and_quantize_model\n"
            "class Model:\n    def named_children(self): return [('head', object())]\n"
            "assert get_keys_to_not_convert(Model()) == ['head']\n"
            "assert big_modeling.calls == ['init_empty_weights']\n"
            "try:\n    load_and_quantize_model(object(),\n"
            "        SimpleNamespace(load_in_4bit=False, load_in_8bit=True))\n"
            "except ImportError as error:\n    assert 'bitsandbytes' in str(error)\n"
            "else:\n    raise AssertionError('expected original availability check')\n"
            "print('cycle removed; function imports and original checks preserved')\n"
        ),
    }
    for name, source in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)


@pytest.mark.parametrize("repaired", [False, True])
def test_real_bnb_import_cycle_before_and_after(runtime, tmp_path, repaired):
    module, _, _, _ = runtime
    root = tmp_path / "import-test"
    write_import_fixture(
        root, module.repair_accelerate_bnb_imports(ORIGINAL) if repaired else ORIGINAL
    )
    result = subprocess.run(
        [sys.executable, str(root / "check.py")],
        cwd=root,
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        timeout=20,
    )
    if repaired:
        assert result.returncode == 0, result.stderr
        assert "function imports and original checks preserved" in result.stdout
    else:
        assert result.returncode != 0
        assert (
            "cannot import name 'dispatch_model' from partially initialized module" in result.stderr
        )


def test_patch_is_idempotent_and_verified_without_rewriting(runtime):
    module, config, installed, _ = runtime
    cache = Path(importlib.util.cache_from_source(str(installed)))
    cache.parent.mkdir()
    cache.write_bytes(b"old compiled cache")
    receipt = module.apply_training_dependency_repairs(config)
    assert not cache.exists()
    modified = installed.stat().st_mtime_ns
    assert module.apply_training_dependency_repairs(config) == receipt
    assert module.apply_training_dependency_repairs(config, verify_only=True) == receipt
    assert installed.stat().st_mtime_ns == modified


@pytest.mark.parametrize(
    "fault", ["source", "version", "expected_version", "result", "policy", "unpatched_child"]
)
def test_repair_fails_closed_without_modifying_unexpected_files(runtime, fault):
    module, config, installed, distribution = runtime
    rule = config["training"]["dependency_repairs"]["accelerate_bnb_import"]
    if fault == "source":
        installed.write_text(ORIGINAL + "# changed\n")
    elif fault == "version":
        distribution.version = "1.14.0"
    elif fault == "expected_version":
        config["training"]["versions"]["accelerate"] = "1.16.0"
    elif fault == "result":
        rule["repaired_sha256"] = "0" * 64
    elif fault == "policy":
        config["training"]["dependency_repairs"]["unknown"] = {}
    before = installed.read_bytes()
    with pytest.raises(ValueError):
        module.apply_training_dependency_repairs(config, verify_only=fault == "unpatched_child")
    assert installed.read_bytes() == before


@pytest.mark.parametrize("fault", ["original_source", "changed_source", "receipt"])
def test_fresh_child_rechecks_installed_repair_and_receipt(runtime, monkeypatch, tmp_path, fault):
    module, config, installed, _ = runtime
    module.apply_training_dependency_repairs(config)
    wheelhouse = tmp_path / "wheels"
    wheelhouse.mkdir()
    manifest = {"git_revisions": config["training"]["git_revisions"]}
    raw = json.dumps(manifest).encode()
    (wheelhouse / "input_manifest.json").write_bytes(raw)
    config["training"].update(
        wheelhouse_dir=str(wheelhouse),
        wheel_manifest_sha256=hashlib.sha256(raw).hexdigest(),
        job_deadline_unix=2000000000.0,
    )
    source = tmp_path / "train.py"
    source.write_text("# source\n")
    monkeypatch.setattr(module.subprocess, "run", lambda *a, **kw: None)
    module.launch_fresh_training(config, source, manifest)
    path = tmp_path / "artifacts/training_process_receipt.json"
    receipt = json.loads(path.read_text())
    receipt["installer_pid"] = -1
    if fault == "receipt":
        receipt["dependency_repairs"] = {}
    else:
        installed.write_text(ORIGINAL if fault == "original_source" else "# changed\n")
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        module.load_training_process_receipt(config, source, path)


def test_training_runtime_receipt_and_notebook_include_repair(runtime):
    helpers = {
        "repair_accelerate_bnb_imports",
        "apply_training_dependency_repairs",
        "verify_accelerate_imports",
    }
    definitions = []
    for name in ("training.py", f"{EXP.name}_train.py"):
        tree = ast.parse((EXP / name).read_text())
        definitions.append(
            {
                n.name: ast.dump(n)
                for n in tree.body
                if isinstance(n, ast.FunctionDef) and n.name in helpers
            }
        )
    assert definitions[0].keys() == helpers
    assert definitions[0] == definitions[1]
    source = (EXP / f"{EXP.name}_train.py").read_text()
    assert 'CONTRACT["dependency_repairs"] = REPAIRS' in source
    assert '"dependency_repairs": REPAIRS' in source


def test_distributed_launch_rejects_a_changed_dependency_before_spawning(
    runtime, monkeypatch, tmp_path
):
    module, config, installed, _ = runtime
    module.apply_training_dependency_repairs(config)
    installed.write_text(ORIGINAL)
    monkeypatch.setattr(module.subprocess, "Popen", lambda *a, **kw: pytest.fail("worker launched"))
    with pytest.raises(ValueError, match="accelerate_bnb_repair_content_mismatch"):
        module.launch_training(config, {}, "# plugin", {}, tmp_path / "output")
