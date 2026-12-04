"""Verify native dependency guards without installing Torch on the local machine."""

import copy
import hashlib
import importlib
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture
def training(monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    return importlib.import_module("training")


def test_vision_pins_torch_compatible_cuda_build_and_dataset():
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    policy = config["training"]["dependency_supplement"]
    assert policy["required_versions"]["torchvision"] == "0.28.0"
    assert policy["required_versions"]["torchaudio"] == "2.11.0"
    assert policy["import_versions"] == {
        "torchvision": "0.28.0+cu130",
        "torchaudio": "2.11.0+cu130",
    }
    assert config["training"]["vision_runtime"] == {"cuda_version": "13.0"}
    assert (
        "kentookumura/exp005-training-vision-wheels"
        in config["runtime"]["kaggle"]["train"]["dataset_sources"]
    )
    for name in ("torchvision", "torchaudio"):
        entry = policy["wheels"][name]
        assert entry["input_dirs"] == [
            "/kaggle/input/datasets/kentookumura/exp005-training-vision-wheels",
            "/kaggle/input/exp005-training-vision-wheels",
        ]
        assert "cp312-cp312-manylinux_2_28_x86_64" in entry["file"]


def test_vision_external_wheel_is_hashed_and_dependency_checked(training, monkeypatch, tmp_path):
    external = tmp_path / "input"
    external.mkdir()
    wheel = external / "vision.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(
            "torchvision-0.28.0.dist-info/METADATA",
            "Name: torchvision\nVersion: 0.28.0\nRequires-Dist: torch==2.13.0\n",
        )
    entry = dict(
        file=wheel.name,
        input_dir=str(external),
        version="0.28.0",
        sha256=hashlib.sha256(wheel.read_bytes()).hexdigest(),
    )
    config = {
        "training": {
            "dependency_supplement": dict(
                wheels={"torchvision": entry}, required_versions={"torchvision": "0.28.0"}
            )
        }
    }
    versions = {"torchvision": "0.28.0", "torch": "2.13.0"}
    monkeypatch.setattr(training.importlib.metadata, "version", versions.__getitem__)
    assert training.verify_training_dependency_supplement(config)["versions"] == {
        "torchvision": "0.28.0"
    }
    versions["torch"] = "2.10.0"
    with pytest.raises(ValueError, match="dependency_mismatch"):
        training.verify_training_dependency_supplement(config)
    versions["torch"] = "2.13.0"
    wheel.write_bytes(b"changed")
    with pytest.raises(ValueError, match="wheel_mismatch"):
        training.verify_training_dependency_supplement(config)


@pytest.mark.parametrize("fault", ["parent", "absolute", "symlink"])
def test_vision_input_cannot_escape_explicit_root(training, tmp_path, fault):
    root = tmp_path / "input"
    root.mkdir()
    outside = tmp_path / "outside.whl"
    outside.touch()
    name = {"parent": "../outside.whl", "absolute": str(outside), "symlink": "link.whl"}[fault]
    if fault == "symlink":
        (root / name).symlink_to(outside)
    with pytest.raises(ValueError, match="path_escape"):
        training.training_supplement_wheel_path(dict(file=name, input_dir=str(root)))


@pytest.mark.parametrize("layout", ["datasets/owner/slug", "slug"])
def test_vision_accepts_either_explicit_mount_layout(training, tmp_path, layout):
    roots = [tmp_path / "datasets/owner/slug", tmp_path / "slug"]
    target = tmp_path / layout / "vision.whl"
    target.parent.mkdir(parents=True)
    target.write_bytes(b"pinned-wheel")
    entry = dict(file="vision.whl", input_dirs=list(map(str, roots)))
    assert training.training_supplement_wheel_path(entry) == target.resolve()
    # A second independent copy is ambiguous; do not silently choose a version.
    other = roots[1] if roots[0] == target.parent else roots[0]
    other.mkdir(parents=True)
    (other / "vision.whl").write_bytes(b"different-wheel")
    with pytest.raises(ValueError, match="input_ambiguous"):
        training.training_supplement_wheel_path(entry)


def test_vision_missing_mount_reports_candidates(training, tmp_path):
    with pytest.raises(FileNotFoundError, match="training_supplement_input_missing.*vision.whl"):
        training.training_supplement_wheel_path(dict(file="vision.whl", input_dirs=[str(tmp_path)]))


def test_vision_import_suffix_must_match_pinned_cuda_build(training, monkeypatch):
    policy = dict(
        required_versions={"torchvision": "0.28.0"}, import_versions={"torchvision": "0.28.0+cu130"}
    )
    config = {"training": {"dependency_supplement": policy}}
    monkeypatch.setattr(
        training,
        "verify_training_dependency_supplement",
        lambda c: {"versions": policy["required_versions"]},
    )
    module = SimpleNamespace(__version__="0.28.0+cu130")
    monkeypatch.setattr(training.importlib, "import_module", lambda n: module)
    training.verify_training_supplement_imports(config)
    module.__version__ = "0.28.0+cu128"
    with pytest.raises(ValueError, match="import_version_mismatch"):
        training.verify_training_supplement_imports(config)


@pytest.mark.parametrize("fault", [None, "cuda_version", "ops", "cuda_missing", "nms", "decoder"])
def test_vision_probe_requires_real_operations_on_cpu_and_cuda(training, monkeypatch, fault):
    class Tensor:
        def __init__(self, data, device="cpu", shape=None):
            self.data, self.device, self.shape = data, device, shape

        def cpu(self):
            return self

        def tolist(self):
            return self.data

        def flatten(self):
            return self

    calls = []

    def nms(boxes, scores, threshold):
        calls.append(boxes.device)
        assert scores.device == boxes.device and threshold == 0.5
        return Tensor([0] if fault == "nms" else [0, 2])

    torch = SimpleNamespace(
        __version__="2.13.0+cu130",
        version=SimpleNamespace(cuda="12.8" if fault == "cuda_version" else "13.0"),
        cuda=SimpleNamespace(is_available=lambda: fault != "cuda_missing"),
        float32="float32",
        uint8="uint8",
        tensor=lambda data, device, **kw: Tensor(data, device),
        frombuffer=lambda data, **kw: Tensor(data),
    )
    vision = SimpleNamespace(
        __version__="0.28.0+cu130",
        extension=SimpleNamespace(_has_ops=lambda: fault != "ops"),
        ops=SimpleNamespace(nms=nms),
        io=SimpleNamespace(
            decode_image=lambda x: Tensor(
                [0] if fault == "decoder" else [11, 22, 33], shape=(3, 1, 1)
            )
        ),
    )
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "torchvision", vision)
    config = {"training": {"vision_runtime": {"cuda_version": "13.0"}}}
    if fault:
        with pytest.raises((ValueError, RuntimeError), match="training_vision_"):
            training.verify_training_vision_runtime(config)
    else:
        proof = training.verify_training_vision_runtime(config)
        assert proof["png_decoder"] and calls == ["cpu", "cuda:0"]


def test_vision_external_inputs_do_not_replace_bootstrap_wheels():
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    policy = copy.deepcopy(config["training"]["dependency_supplement"])
    assert not policy["wheels"]["boto3"].get("input_dir")
    assert not policy["wheels"]["s3transfer"].get("input_dir")
    bootstrap = config["runtime"]["kaggle"]["train"]["bootstrap_files"]
    assert {path for path in bootstrap if path.endswith(".whl")} == {
        "assets/training_dependency_supplement/boto3-1.41.5-py3-none-any.whl",
        "assets/training_dependency_supplement/s3transfer-0.15.0-py3-none-any.whl",
    }
