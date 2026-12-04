from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml

import scripts.validate_kaggle_metadata as metadata_validator
from scripts.prepare_kaggle_notebooks import ensure_notebook_kernel_metadata, make_support_cell
from scripts.validate_kaggle_metadata import validate_package

PROJECT_RUNTIME = "runtime:\n  kaggle:\n    enable_gpu: false\n    enable_internet: false\n"


def _write_metadata(
    package: Path,
    *,
    notebook_name: str = "notebook.ipynb",
    **overrides: object,
) -> None:
    metadata: dict[str, object] = {
        "id": "owner/canonical-notebook",
        "title": "canonical notebook",
        "code_file": notebook_name,
        "competition_sources": ["competition"],
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": False,
    }
    metadata.update(overrides)
    (package / "kernel-metadata.json").write_text(json.dumps(metadata))


def _write_generated_notebook(package: Path, *, notebook_name: str = "notebook.ipynb") -> None:
    project_path = package / "project.yml"
    if not project_path.is_file():
        project_path.write_text(PROJECT_RUNTIME)
    support_files = {"project.yml": project_path.read_bytes()}
    config_path = package / "config.yaml"
    if config_path.is_file():
        support_files["config.yaml"] = config_path.read_bytes()
    notebook = {
        "cells": [make_support_cell(support_files)],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    (package / notebook_name).write_text(json.dumps(notebook))


def test_validate_package_accepts_push_ready_metadata(tmp_path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    _write_generated_notebook(package)
    _write_metadata(package)

    metadata = validate_package(package)

    assert metadata["id"] == "owner/canonical-notebook"


@pytest.mark.parametrize("mutation", ["image", "pinning"])
def test_validate_package_rejects_changed_runtime_image_pin(tmp_path, mutation) -> None:
    package = tmp_path / "inference"
    package.mkdir()
    image = "gcr.io/kaggle-private-byod/python@sha256:official-image"
    (package / "config.yaml").write_text(
        yaml.safe_dump(
            {
                "runtime": {
                    "kaggle": {
                        "inference": {
                            "docker_image": image,
                            "docker_image_pinning_type": "original",
                        }
                    }
                }
            }
        )
    )
    _write_generated_notebook(package)
    _write_metadata(package, docker_image=image, docker_image_pinning_type="original")
    assert validate_package(package)["docker_image"] == image
    metadata_path = package / "kernel-metadata.json"
    metadata = json.loads(metadata_path.read_text())
    if mutation == "image":
        metadata["docker_image"] = "different-image"
    else:
        del metadata["docker_image_pinning_type"]
    metadata_path.write_text(json.dumps(metadata))
    with pytest.raises(ValueError, match="docker_image"):
        validate_package(package)


def test_validate_package_rejects_missing_notebook(tmp_path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    (package / "project.yml").write_text(PROJECT_RUNTIME)
    _write_metadata(package, notebook_name="missing.ipynb")

    with pytest.raises(ValueError, match="code_file does not exist"):
        validate_package(package)


def test_validate_package_rejects_missing_bootstrap(tmp_path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    (package / "project.yml").write_text(PROJECT_RUNTIME)
    (package / "notebook.ipynb").write_text(
        json.dumps({"cells": [], "metadata": {}, "nbformat": 4, "nbformat_minor": 5})
    )
    _write_metadata(package)

    with pytest.raises(ValueError, match="generated notebook bootstrap is missing"):
        validate_package(package)


def test_validate_package_rejects_internet_setting_that_differs_from_project(
    tmp_path,
) -> None:
    package = tmp_path / "package"
    package.mkdir()
    _write_generated_notebook(package)
    _write_metadata(package, enable_internet=True)

    with pytest.raises(ValueError, match="enable_internet does not match effective runtime"):
        validate_package(package)


def test_validate_package_uses_packaged_notebook_runtime_override(tmp_path) -> None:
    package = tmp_path / "audit"
    package.mkdir()
    (package / "project.yml").write_text(
        "runtime:\n  kaggle:\n    enable_gpu: false\n    enable_internet: false\n"
    )
    (package / "config.yaml").write_text(
        "runtime:\n"
        "  kaggle:\n"
        "    audit:\n"
        "      enable_gpu: true\n"
        "      machine_shape: NvidiaTeslaT4\n"
    )
    _write_generated_notebook(package)
    _write_metadata(
        package,
        id="owner/canonical-audit",
        title="canonical audit",
        enable_gpu=True,
        machine_shape="NvidiaTeslaT4",
    )

    metadata = validate_package(package)

    assert metadata["machine_shape"] == "NvidiaTeslaT4"


@pytest.mark.parametrize(
    ("override", "competition", "expected_error"),
    [
        ({}, "gemma-4-developer-agent", None),
        ({"enable_internet": True}, "gemma-4-developer-agent", "requires enable_internet=false"),
        ({"enable_gpu": False}, "gemma-4-developer-agent", "requires enable_gpu=true"),
        ({}, "other-competition", "requires gemma-4-developer-agent in competition_sources"),
    ],
)
def test_validate_package_enforces_l4_conditions_even_when_metadata_matches_config(
    tmp_path, override, competition, expected_error
) -> None:
    package = tmp_path / "inference"
    package.mkdir()
    runtime = {"enable_gpu": True, "enable_internet": False, "machine_shape": "NvidiaL4"}
    runtime.update(override)
    (package / "project.yml").write_text(
        yaml.safe_dump({"competition": {"slug": competition}, "runtime": {"kaggle": runtime}})
    )
    _write_generated_notebook(package)
    _write_metadata(package, competition_sources=[competition], **runtime)

    if expected_error is not None:
        with pytest.raises(ValueError, match=expected_error):
            validate_package(package)
    else:
        assert validate_package(package)["machine_shape"] == "NvidiaL4"


def test_validate_package_rejects_l4_competition_override(tmp_path) -> None:
    package = tmp_path / "inference"
    package.mkdir()
    runtime = {"enable_gpu": True, "enable_internet": False, "machine_shape": "NvidiaL4"}
    (package / "project.yml").write_text(
        yaml.safe_dump(
            {"competition": {"slug": "gemma-4-developer-agent"}, "runtime": {"kaggle": runtime}}
        )
    )
    (package / "prepare-options.json").write_text(
        json.dumps({"competition_slug_override": "other-competition"})
    )
    _write_generated_notebook(package)
    _write_metadata(package, competition_sources=["other-competition"], **runtime)

    with pytest.raises(ValueError, match="requires gemma-4-developer-agent in competition_sources"):
        validate_package(package)


@pytest.mark.parametrize(
    ("metadata_override", "expected_error"),
    [
        ({"enable_gpu": False}, "enable_gpu does not match effective runtime"),
        ({"machine_shape": "NvidiaTeslaP100"}, "machine_shape does not match effective runtime"),
    ],
)
def test_validate_package_rejects_metadata_that_differs_from_notebook_runtime(
    tmp_path,
    metadata_override: dict[str, object],
    expected_error: str,
) -> None:
    package = tmp_path / "audit"
    package.mkdir()
    (package / "project.yml").write_text(
        "runtime:\n  kaggle:\n    enable_gpu: false\n    enable_internet: false\n"
    )
    (package / "config.yaml").write_text(
        "runtime:\n"
        "  kaggle:\n"
        "    audit:\n"
        "      enable_gpu: true\n"
        "      machine_shape: NvidiaTeslaT4\n"
    )
    _write_generated_notebook(package)
    metadata = {
        "id": "owner/canonical-audit",
        "title": "canonical audit",
        "code_file": "notebook.ipynb",
        "competition_sources": ["competition"],
        "enable_gpu": True,
        "enable_internet": False,
        "enable_tpu": False,
        "machine_shape": "NvidiaTeslaT4",
    }
    metadata.update(metadata_override)
    (package / "kernel-metadata.json").write_text(json.dumps(metadata))

    with pytest.raises(ValueError, match=expected_error):
        validate_package(package)


def test_validate_repository_package_allows_configured_bootstrap_exclusions(
    tmp_path,
    monkeypatch,
) -> None:
    root = tmp_path / "repo"
    experiment_dir = root / "experiments" / "exp123_test"
    package = experiment_dir / "kaggle" / "audit"
    package.mkdir(parents=True)
    (root / "project.yml").write_text(PROJECT_RUNTIME)
    config = (
        "experiment:\n"
        "  id: exp123_test\n"
        "runtime:\n"
        "  kaggle:\n"
        "    audit:\n"
        "      include_experiment_sources: false\n"
    )
    (experiment_dir / "config.yaml").write_text(config)
    source_notebook = {
        "cells": [{"cell_type": "markdown", "metadata": {}, "source": ["# Audit\n"]}],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    source_notebook_path = experiment_dir / "exp123_test_audit.ipynb"
    source_notebook_path.write_text(json.dumps(source_notebook))
    (package / "project.yml").write_bytes((root / "project.yml").read_bytes())
    (package / "config.yaml").write_text(config)
    generated_notebook = copy.deepcopy(source_notebook)
    ensure_notebook_kernel_metadata(generated_notebook)
    generated_notebook["cells"].insert(
        0,
        make_support_cell({"project.yml": (root / "project.yml").read_bytes()}),
    )
    (package / "exp123_test_audit.ipynb").write_text(json.dumps(generated_notebook))
    _write_metadata(package, notebook_name="exp123_test_audit.ipynb")
    monkeypatch.setattr(metadata_validator, "ROOT", root)

    validate_package(package)


def test_validate_package_rejects_support_file_that_differs_from_bootstrap(tmp_path) -> None:
    package = tmp_path / "package"
    package.mkdir()
    _write_generated_notebook(package)
    _write_metadata(package)
    (package / "project.yml").write_text(PROJECT_RUNTIME + "metadata:\n  notes: changed\n")

    with pytest.raises(ValueError, match="bootstrap support file does not match"):
        validate_package(package)


@pytest.mark.parametrize(
    "fault", [None, "changed_snapshot", "missing_snapshot", "changed_config", "unmapped"]
)
def test_explicit_config_snapshot_preserves_runtime_bytes_and_checks_provenance(
    tmp_path, monkeypatch, fault
):
    root = tmp_path / "repo"
    experiment = root / "experiments/exp123_test"
    package = experiment / "kaggle/audit"
    package.mkdir(parents=True)
    (root / "project.yml").write_text(PROJECT_RUNTIME)
    snapshot = experiment / "frozen.yaml"
    snapshot.write_text("experiment:\n  id: exp123_test\n")
    config = {
        "runtime": {
            "kaggle": {
                "audit": {
                    "bootstrap_dependency_files": [
                        {
                            "source": "experiments/exp123_test/frozen.yaml",
                            "destination": "config.yaml",
                        }
                    ]
                }
            }
        }
    }
    if fault == "unmapped":
        config["runtime"]["kaggle"]["audit"]["bootstrap_dependency_files"] = []
    (experiment / "config.yaml").write_text(yaml.safe_dump(config))
    source = {"cells": [], "metadata": {}, "nbformat": 4, "nbformat_minor": 5}
    (experiment / "exp123_test_audit.ipynb").write_text(json.dumps(source))
    generated = copy.deepcopy(source)
    ensure_notebook_kernel_metadata(generated)
    generated["cells"] = [
        make_support_cell(
            {
                "project.yml": (root / "project.yml").read_bytes(),
                "config.yaml": snapshot.read_bytes(),
                "frozen.yaml": snapshot.read_bytes(),
            }
        )
    ]
    for original in (root / "project.yml", experiment / "config.yaml", snapshot):
        (package / original.name).write_bytes(original.read_bytes())
    (package / "exp123_test_audit.ipynb").write_text(json.dumps(generated))
    _write_metadata(package, notebook_name="exp123_test_audit.ipynb")
    monkeypatch.setattr(metadata_validator, "ROOT", root)
    if fault == "changed_snapshot":
        snapshot.write_text("changed snapshot")
    elif fault == "missing_snapshot":
        snapshot.unlink()
    elif fault == "changed_config":
        (package / "config.yaml").write_text(yaml.safe_dump({**config, "tampered": True}))
    if fault is None:
        assert validate_package(package)["id"] == "owner/canonical-notebook"
    else:
        with pytest.raises(ValueError):
            validate_package(package)


@pytest.mark.parametrize(
    "stale_source",
    ["config", "notebook", "notebook_metadata", "removed_support", "src"],
)
def test_validate_repository_package_rejects_current_source_changes(
    tmp_path,
    monkeypatch,
    stale_source: str,
) -> None:
    root = tmp_path / "repo"
    experiment_dir = root / "experiments" / "exp123_test"
    package = experiment_dir / "kaggle" / "audit"
    package.mkdir(parents=True)
    (root / "project.yml").write_text(PROJECT_RUNTIME)
    (root / "src").mkdir()
    (root / "src" / "feature.py").write_text("VALUE = 1\n")
    (experiment_dir / "config.yaml").write_text("experiment:\n  id: exp123_test\n")
    (experiment_dir / "helper.py").write_text("VALUE = 2\n")
    source_notebook = {
        "cells": [
            {
                "cell_type": "markdown",
                "metadata": {},
                "source": ["# Audit\n"],
            }
        ],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    source_notebook_path = experiment_dir / "exp123_test_audit.ipynb"
    source_notebook_path.write_text(json.dumps(source_notebook))
    (package / "project.yml").write_bytes((root / "project.yml").read_bytes())
    (package / "config.yaml").write_bytes((experiment_dir / "config.yaml").read_bytes())
    (package / "helper.py").write_bytes((experiment_dir / "helper.py").read_bytes())
    (package / "src").mkdir()
    (package / "src" / "feature.py").write_bytes((root / "src" / "feature.py").read_bytes())
    support_files = {
        "project.yml": (root / "project.yml").read_bytes(),
        "config.yaml": (experiment_dir / "config.yaml").read_bytes(),
        "helper.py": (experiment_dir / "helper.py").read_bytes(),
        "src/feature.py": (root / "src" / "feature.py").read_bytes(),
    }
    generated_notebook = copy.deepcopy(source_notebook)
    ensure_notebook_kernel_metadata(generated_notebook)
    generated_notebook["cells"].insert(0, make_support_cell(support_files))
    (package / "exp123_test_audit.ipynb").write_text(json.dumps(generated_notebook))
    _write_metadata(package, notebook_name="exp123_test_audit.ipynb")
    monkeypatch.setattr(metadata_validator, "ROOT", root)

    validate_package(package)
    if stale_source == "config":
        (experiment_dir / "config.yaml").write_text(
            "experiment:\n  id: exp123_test\nmetadata:\n  notes: changed\n"
        )
        expected_error = "config.yaml differs"
    elif stale_source == "notebook":
        source_notebook["cells"][0]["source"] = ["# Changed audit\n"]
        source_notebook_path.write_text(json.dumps(source_notebook))
        expected_error = "generated notebook differs from source notebook"
    elif stale_source == "notebook_metadata":
        source_notebook["metadata"]["custom"] = {"changed": True}
        source_notebook_path.write_text(json.dumps(source_notebook))
        expected_error = "generated notebook differs from source notebook"
    elif stale_source == "removed_support":
        (experiment_dir / "helper.py").unlink()
        expected_error = "removed experiment source remains: helper.py"
    else:
        (root / "src" / "new_feature.py").write_text("VALUE = 3\n")
        expected_error = "missing src/new_feature.py"

    with pytest.raises(ValueError, match=expected_error):
        validate_package(package)


@pytest.mark.parametrize("source_key", ["kernel_sources", "dataset_sources", "model_sources"])
def test_validate_package_requires_configured_input_sources(tmp_path, source_key):
    package = tmp_path / "inference"
    package.mkdir()
    (package / "config.yaml").write_text(
        f"runtime:\n  kaggle:\n    inference:\n      {source_key}: [owner/required-input]\n"
    )
    _write_generated_notebook(package)
    _write_metadata(package, **{source_key: []})
    with pytest.raises(ValueError, match=f"{source_key} does not match"):
        validate_package(package)


@pytest.mark.parametrize("location", ["absolute", "parent", "symlink"])
def test_validate_package_rejects_notebooks_outside_package(tmp_path, location):
    package = tmp_path / "package"
    package.mkdir()
    _write_generated_notebook(package)
    outside = tmp_path / "outside.ipynb"
    outside.write_bytes((package / "notebook.ipynb").read_bytes())
    if location == "absolute":
        code_file = str(outside)
    elif location == "parent":
        code_file = "../outside.ipynb"
    else:
        (package / "link.ipynb").symlink_to(outside)
        code_file = "link.ipynb"
    _write_metadata(package, notebook_name=code_file)
    with pytest.raises(ValueError, match="code_file must stay inside"):
        validate_package(package)


@pytest.mark.parametrize("override", [None, "alternate-competition"])
def test_prepare_then_validate_records_competition_override_and_sources(tmp_path, override):
    import shutil
    import subprocess
    import sys

    repository = Path(__file__).resolve().parents[1]
    root = tmp_path / "repo"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    for filename in (
        "config_utils.py",
        "prepare_kaggle_notebooks.py",
        "validate_kaggle_metadata.py",
    ):
        shutil.copy2(repository / "scripts" / filename, scripts / filename)
    (root / "project.yml").write_text(
        "competition:\n  slug: project-competition\n  name: Test competition\n"
        "metadata:\n  owner: owner\npaths:\n  experiments_dir: runs\n" + PROJECT_RUNTIME
    )
    experiment = root / "runs" / "exp123_test"
    experiment.mkdir(parents=True)
    (experiment / "config.yaml").write_text(
        "runtime:\n  kaggle:\n"
        "    kernel_sources: [owner/default-weights]\n"
        "    inference_kernel_sources: [owner/legacy-weights]\n"
        "    inference:\n"
        "      kernel_sources: [owner/selected-weights]\n"
        "      dataset_sources: [owner/required-dataset]\n"
        "      model_sources: [owner/model/framework/variation/1]\n"
    )
    (experiment / "exp123_test_inference.ipynb").write_text(
        json.dumps({"cells": [], "metadata": {}, "nbformat": 4, "nbformat_minor": 5})
    )
    command = [
        sys.executable,
        str(scripts / "prepare_kaggle_notebooks.py"),
        "--experiment",
        experiment.name,
        "--notebook",
        "inference",
        "--strict",
    ]
    if override:
        command.extend(["--competition-slug", override])
    prepared = subprocess.run(command, cwd=root, text=True, capture_output=True)
    assert prepared.returncode == 0, prepared.stderr
    package = experiment / "kaggle" / "inference"
    metadata_path = package / "kernel-metadata.json"
    metadata = json.loads(metadata_path.read_text())
    assert metadata["competition_sources"] == [override or "project-competition"]
    assert metadata["kernel_sources"] == ["owner/selected-weights"]
    assert metadata["dataset_sources"] == ["owner/required-dataset"]
    assert metadata["model_sources"] == ["owner/model/framework/variation/1"]
    options_path = package / "prepare-options.json"
    if override:
        assert json.loads(options_path.read_text()) == {"competition_slug_override": override}
    else:
        assert not options_path.exists()
    validate_command = [
        sys.executable,
        str(scripts / "validate_kaggle_metadata.py"),
        "--package-dir",
        str(package),
    ]
    validated = subprocess.run(validate_command, cwd=root, text=True, capture_output=True)
    assert validated.returncode == 0, validated.stderr
    metadata["competition_sources"] = ["unrecorded-competition"]
    metadata_path.write_text(json.dumps(metadata))
    rejected = subprocess.run(validate_command, cwd=root, text=True, capture_output=True)
    assert rejected.returncode != 0
    assert "competition_sources does not match" in rejected.stderr


@pytest.mark.parametrize(
    ("runtime", "expected"),
    [
        ({"kernel_sources": ["owner/default"]}, ["owner/default"]),
        (
            {"kernel_sources": ["owner/default"], "inference_kernel_sources": ["owner/legacy"]},
            ["owner/legacy"],
        ),
        (
            {
                "kernel_sources": ["owner/default"],
                "inference_kernel_sources": ["owner/legacy"],
                "inference": {"kernel_sources": []},
            },
            [],
        ),
    ],
)
def test_source_resolution_preserves_legacy_and_empty_override(runtime, expected):
    from scripts.config_utils import effective_kaggle_sources

    assert (
        effective_kaggle_sources({"runtime": {"kaggle": runtime}}, "inference")["kernel_sources"]
        == expected
    )
