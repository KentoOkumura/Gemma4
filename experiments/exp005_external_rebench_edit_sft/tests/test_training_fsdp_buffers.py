"""Exercise the fixed loader's real persistent-buffer path without local GPU training."""

import ast
import copy
import hashlib
import importlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
ORIGINAL = (EXP / "assets/axolotl_0_20_1_fsdp2.py.txt").read_text()


@pytest.fixture
def repair(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    module = importlib.import_module("training")
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    rule = config["training"]["dependency_repairs"]["axolotl_fsdp2_buffers"]
    config["training"]["dependency_repairs"] = {"axolotl_fsdp2_buffers": rule}
    installed = tmp_path / "axolotl/monkeypatch/accelerate/fsdp2.py"
    installed.parent.mkdir(parents=True)
    installed.write_text(ORIGINAL)
    distribution = SimpleNamespace(version="0.20.1.dev0", locate_file=lambda name: tmp_path / name)
    monkeypatch.setattr(module.importlib.metadata, "distribution", lambda name: distribution)
    return module, config, installed, distribution


def test_training_fsdp_repair_changes_only_persistent_buffer_offload(repair):
    module, config, _, _ = repair
    rule = config["training"]["dependency_repairs"]["axolotl_fsdp2_buffers"]
    assert hashlib.sha256(ORIGINAL.encode()).hexdigest() == rule["source_sha256"]
    patched = module.repair_axolotl_fsdp2_buffer_offload(ORIGINAL)
    assert hashlib.sha256(patched.encode()).hexdigest() == rule["repaired_sha256"]
    tree = ast.parse(patched)
    conditions = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.If)
        and ast.unparse(node.test) == "offload_to_cpu and param_name not in buffer_names"
    ]
    assert len(conditions) == 1
    conditions[0].test = ast.Name(id="offload_to_cpu", ctx=ast.Load())
    assert ast.dump(tree) == ast.dump(ast.parse(ORIGINAL))


class Tensor:
    def __init__(self, value, device="cpu", dtype="bf16"):
        self.value, self.device, self.dtype = value, device, dtype
        self.requires_grad = False

    def to(self, device=None, dtype=None):
        # The original loader uses tensor.to(dtype) and tensor.to(device).
        if device == "bf16":
            device, dtype = None, "bf16"
        return Tensor(self.value, device or self.device, dtype or self.dtype)

    def cpu(self):
        return self.to("cpu")


@pytest.mark.parametrize("patched", [False, True])
@pytest.mark.parametrize("offload", [False, True])
def test_training_fsdp_real_loader_preserves_buffer_value_and_parameter_offload(
    repair, patched, offload
):
    module, _, _, _ = repair
    source = module.repair_axolotl_fsdp2_buffer_offload(ORIGINAL) if patched else ORIGINAL
    function = next(
        n
        for n in ast.parse(source).body
        if isinstance(n, ast.FunctionDef) and n.name == "fsdp2_load_full_state_dict"
    )
    tensors = {"weight": Tensor(7.0), "layer_scalar": Tensor(0.375)}
    model = SimpleNamespace(
        state_dict=lambda: dict(tensors),
        named_parameters=lambda **kw: [("weight", tensors["weight"])],
        named_buffers=lambda **kw: [("layer_scalar", tensors["layer_scalar"])],
    )
    loaded = {}

    def load_state(state, assign, strict):
        assert assign and strict
        loaded.update(state)

    model.load_state_dict = load_state
    broadcast = []
    namespace = dict(
        torch=SimpleNamespace(nn=SimpleNamespace(Module=object), device=lambda name: name),
        dist=SimpleNamespace(broadcast=lambda tensor, src: broadcast.append((tensor.value, src))),
        _nvfp4_local_tensor_cls=lambda tensor: None,
        _state_dict_entry=lambda tensor, *args: tensor,
        LOG=SimpleNamespace(info=lambda *a: None, debug=lambda *a: None),
        log_gpu_memory_usage=lambda *a: None,
    )
    exec(compile(ast.Module(body=[function], type_ignores=[]), "real_loader", "exec"), namespace)
    namespace["fsdp2_load_full_state_dict"](
        SimpleNamespace(is_main_process=True), model, copy.deepcopy(tensors), offload
    )
    assert broadcast == [(7.0, 0), (0.375, 0)]
    assert loaded["weight"].value == 7.0 and loaded["layer_scalar"].value == 0.375
    assert loaded["weight"].device == ("cpu" if offload else "cuda")
    expected_buffer_device = "cpu" if offload and not patched else "cuda"
    assert loaded["layer_scalar"].device == expected_buffer_device
    assert loaded["layer_scalar"].dtype == "bf16"


def test_training_fsdp_repair_is_idempotent_and_child_verifies_hash(repair):
    module, config, installed, _ = repair
    cache = Path(importlib.util.cache_from_source(str(installed)))
    cache.parent.mkdir()
    cache.write_bytes(b"old")
    proof = module.apply_training_dependency_repairs(config)
    assert not cache.exists()
    stamp = installed.stat().st_mtime_ns
    assert module.apply_training_dependency_repairs(config, verify_only=True) == proof
    assert module.apply_training_dependency_repairs(config) == proof
    assert installed.stat().st_mtime_ns == stamp
    installed.write_text(ORIGINAL)
    with pytest.raises(ValueError, match="content_mismatch"):
        module.apply_training_dependency_repairs(config, verify_only=True)


@pytest.mark.parametrize("fault", ["source", "version", "result", "missing_anchor"])
def test_training_fsdp_repair_rejects_unexpected_source(repair, fault):
    module, config, installed, distribution = repair
    if fault == "source":
        installed.write_text(ORIGINAL + "# unexpected")
    elif fault == "version":
        distribution.version = "different"
    elif fault == "result":
        config["training"]["dependency_repairs"]["axolotl_fsdp2_buffers"]["repaired_sha256"] = (
            "0" * 64
        )
    else:
        with pytest.raises(ValueError, match="source_mismatch"):
            module.repair_axolotl_fsdp2_buffer_offload("# unrelated source")
        return
    before = installed.read_bytes()
    with pytest.raises(ValueError):
        module.apply_training_dependency_repairs(config)
    assert installed.read_bytes() == before


def test_training_fsdp_runtime_verification_is_embedded_in_notebook():
    names = {
        "apply_training_dependency_repairs",
        "apply_axolotl_fsdp2_buffer_repair",
        "repair_axolotl_fsdp2_buffer_offload",
    }
    definitions = []
    for name in ("training.py", f"{EXP.name}_train.py"):
        definitions.append(
            {
                n.name: ast.dump(n)
                for n in ast.parse((EXP / name).read_text()).body
                if isinstance(n, ast.FunctionDef) and n.name in names
            }
        )
    assert definitions[0] == definitions[1] and definitions[0].keys() == names
    notebook = ast.parse((EXP / f"{EXP.name}_train.py").read_text())
    embedded = next(
        ast.literal_eval(n.value)
        for n in notebook.body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id == "TRAINING_PLUGIN_SOURCE"
    )
    assert embedded == (EXP / "training_plugin.py").read_text()
    assert "training_decoder_buffers_verified" in embedded
