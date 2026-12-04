"""Reproduce CPU scalar failure for CUDA-only groups without local GPU training."""

import ast
import hashlib
import importlib
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
ORIGINAL = (EXP / "assets/axolotl_0_20_1_gradient_clipping.py.txt").read_text()


@pytest.fixture
def repair(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    module = importlib.import_module("training")
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    rule = config["training"]["dependency_repairs"]["axolotl_gradient_scalar"]
    config["training"]["dependency_repairs"] = {"axolotl_gradient_scalar": rule}
    installed = tmp_path / "axolotl/utils/gradient_clipping.py"
    installed.parent.mkdir(parents=True)
    installed.write_text(ORIGINAL)
    distribution = SimpleNamespace(version="0.20.1.dev0", locate_file=lambda name: tmp_path / name)
    monkeypatch.setattr(module.importlib.metadata, "distribution", lambda name: distribution)
    return module, config, installed, distribution


class Device:
    def __init__(self, kind, index=None):
        self.type, self.index = kind, index

    def __eq__(self, other):
        return (self.type, self.index) == (other.type, other.index)


class Tensor:
    def __init__(self, value, device="cpu", dtype="float32"):
        self.value = value
        self.device = Device(device) if isinstance(device, str) else device
        self.dtype = dtype

    def to(self, device):
        return Tensor(self.value, device, self.dtype)

    def item(self):
        return self.value


def load_collective(source, backend="undefined", config="cuda:nccl", initialized=True):
    calls = []
    group = object()

    def reduce(value, op, group):
        calls.append((value.device.type, value.device.index, value.dtype, op, group))
        if value.device.type not in dict(pair.split(":") for pair in config.split(",")):
            raise RuntimeError("No backend type associated with device type cpu")
        value.value = {"sum": 10.0, "max": 4.0}[op]

    dist = SimpleNamespace(
        is_available=lambda: True,
        is_initialized=lambda: initialized,
        get_backend=lambda g: backend,
        get_backend_config=lambda g: config,
        all_reduce=reduce,
        ReduceOp=SimpleNamespace(SUM="sum", MAX="max"),
        get_rank=lambda g: 2,
        get_world_size=lambda g: 4,
    )
    torch = SimpleNamespace(
        device=Device,
        Tensor=Tensor,
        tensor=Tensor,
        float32="float32",
        cuda=SimpleNamespace(current_device=lambda: 2),
        distributed=dist,
    )
    tree = ast.parse(source)
    fn = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_all_reduce_scalar"
    )
    # Postponed annotations preserve the pinned source, including dist.ReduceOp.
    future = ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)
    code = ast.fix_missing_locations(ast.Module(body=[future, fn], type_ignores=[]))
    ns = dict(torch=torch, dist=dist)
    exec(compile(code, "pinned_gradient_collective", "exec"), ns)
    return ns["_all_reduce_scalar"], torch, dist, calls, group


@pytest.mark.parametrize("backend", ["undefined", "cuda:nccl", "nccl"])
@pytest.mark.parametrize("op", ["sum", "max"])
def test_gradient_scalar_cpu_transport_uses_device_backend(repair, backend, op):
    module, _, _, _ = repair
    fn, _, _, calls, group = load_collective(
        module.repair_axolotl_gradient_scalar(ORIGINAL), backend
    )
    value = Tensor(3.0, dtype="float64")
    result = fn(value, op, group)
    assert calls == [("cuda", 2, "float64", op, group)]
    assert result.device == value.device and result.dtype == value.dtype
    assert result.item() == {"sum": 10.0, "max": 4.0}[op]
    assert value.item() == 3.0


def test_gradient_scalar_original_reproduces_observed_failure():
    fn, _, _, _, group = load_collective(ORIGINAL)
    with pytest.raises(RuntimeError, match="No backend type associated"):
        fn(Tensor(3.0), "sum", group)


@pytest.mark.parametrize(
    "device,config", [("cpu", "cpu:gloo,cuda:nccl"), ("cuda", "cuda:nccl"), ("cpu", "cpu:gloo")]
)
def test_gradient_scalar_existing_native_backend_is_preserved(repair, device, config):
    module, _, _, _ = repair
    fn, _, _, calls, group = load_collective(
        module.repair_axolotl_gradient_scalar(ORIGINAL), config=config
    )
    value = Tensor(3.0, device=device)
    assert fn(value, "sum", group) is value
    assert calls == [(device, None, "float32", "sum", group)]


def test_gradient_scalar_uninitialized_and_unsupported_group(repair):
    module, _, _, _ = repair
    source = module.repair_axolotl_gradient_scalar(ORIGINAL)
    fn, _, _, calls, group = load_collective(source, initialized=False)
    value = Tensor(3.0)
    assert fn(value, "sum", group) is value and not calls
    fn, _, _, calls, group = load_collective(source, config="xpu:xccl")
    with pytest.raises(RuntimeError, match="No CPU or CUDA backend"):
        fn(value, "sum", group)
    assert not calls


def test_gradient_scalar_repair_preserves_norm_and_clipping_arithmetic(repair):
    module, config, _, _ = repair
    rule = config["training"]["dependency_repairs"]["axolotl_gradient_scalar"]
    assert hashlib.sha256(ORIGINAL.encode()).hexdigest() == rule["source_sha256"]
    patched = module.repair_axolotl_gradient_scalar(ORIGINAL)
    assert hashlib.sha256(patched.encode()).hexdigest() == rule["repaired_sha256"]
    trees = [ast.parse(source) for source in (ORIGINAL, patched)]
    for tree in trees:
        tree.body = [
            n
            for n in tree.body
            if not (isinstance(n, ast.FunctionDef) and n.name == "_all_reduce_scalar")
        ]
    assert ast.dump(trees[0]) == ast.dump(trees[1])


def test_gradient_scalar_repair_is_idempotent_and_child_verifies_hash(repair):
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
def test_gradient_scalar_repair_rejects_unexpected_source(repair, fault):
    module, config, installed, distribution = repair
    if fault == "source":
        installed.write_text(ORIGINAL + "# unexpected")
    elif fault == "version":
        distribution.version = "different"
    elif fault == "result":
        config["training"]["dependency_repairs"]["axolotl_gradient_scalar"]["repaired_sha256"] = (
            "0" * 64
        )
    else:
        with pytest.raises(ValueError, match="source_mismatch"):
            module.repair_axolotl_gradient_scalar("# unrelated source")
        return
    before = installed.read_bytes()
    with pytest.raises(ValueError):
        module.apply_training_dependency_repairs(config)
    assert installed.read_bytes() == before


def test_gradient_scalar_probe_checks_real_model_groups_once(repair, monkeypatch):
    module, _, _, _ = repair
    fn, torch, _, calls, group = load_collective(module.repair_axolotl_gradient_scalar(ORIGINAL))

    class Shard:
        pass

    class DTensor:
        requires_grad = True
        placements = [Shard()]
        device_mesh = SimpleNamespace(get_group=lambda axis: group)

    monkeypatch.setitem(
        sys.modules, "axolotl.utils.gradient_clipping", SimpleNamespace(_all_reduce_scalar=fn)
    )
    monkeypatch.setitem(
        sys.modules, "torch.distributed.tensor", SimpleNamespace(DTensor=DTensor, Shard=Shard)
    )
    function = next(
        n
        for n in ast.parse((EXP / "training_plugin.py").read_text()).body
        if isinstance(n, ast.FunctionDef) and n.name == "verify_gradient_scalar_collectives"
    )
    namespace = dict(torch=torch, json=importlib.import_module("json"))
    exec(compile(ast.Module(body=[function], type_ignores=[]), "runtime_probe", "exec"), namespace)
    probe = namespace["verify_gradient_scalar_collectives"]
    proof = probe(SimpleNamespace(parameters=lambda: [DTensor(), DTensor()]))
    assert len(calls) == 2 and len(proof) == 1
    assert proof[0]["sum"] == 10 and proof[0]["max"] == 4
    assert all(call[-1] is group for call in calls)
    with pytest.raises(RuntimeError, match="No trainable DTensor"):
        probe(SimpleNamespace(parameters=lambda: []))


def test_gradient_scalar_runtime_is_embedded_in_notebook():
    names = {
        "apply_training_dependency_repairs",
        "apply_axolotl_gradient_scalar_repair",
        "repair_axolotl_gradient_scalar",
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
    tree = ast.parse((EXP / f"{EXP.name}_train.py").read_text())
    plugin = next(
        ast.literal_eval(n.value)
        for n in tree.body
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "TRAINING_PLUGIN_SOURCE" for t in n.targets)
    )
    assert ast.dump(ast.parse(plugin)) == ast.dump(
        ast.parse((EXP / "training_plugin.py").read_text())
    )
