import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import prepare_kaggle_notebooks as notebook_prep  # noqa: E402
from config_utils import (  # noqa: E402
    effective_kaggle_runtime,
    kaggle_runtime_errors,
    load_project_config,
)
from prepare_kaggle_notebooks import (  # noqa: E402
    build_metadata,
    build_support_bundle,
    make_support_cell,
    metadata_validation_errors,
    selected_kinds,
    suffixed_kernel_id,
)


def test_build_notebook_metadata_uses_kaggle_notebook_fields() -> None:
    metadata = build_metadata(
        experiment="exp123_test",
        kind="inference",
        notebook_name="exp123_test_inference.ipynb",
        kernel_id="user/exp123-test-inference",
        title_prefix="Sample",
        title="exp123 test inference",
        competition_slug="sample-competition",
        competition_name="Sample Competition",
        enable_gpu=True,
        enable_internet=False,
        run_on_push=True,
        machine_shape=None,
        kernel_sources=["owner/kernel-output"],
        dataset_sources=["owner/external-dataset"],
        model_sources=["owner/model/variant/1"],
    )

    assert metadata["id"] == "user/exp123-test-inference"
    assert metadata["code_file"] == "exp123_test_inference.ipynb"
    assert metadata["kernel_type"] == "notebook"
    assert metadata["enable_gpu"] is True
    assert metadata["enable_tpu"] is False
    assert metadata["enable_internet"] is False
    assert metadata["run_on_push"] is True
    assert metadata["competition_sources"] == ["sample-competition"]
    assert metadata["kernel_sources"] == ["owner/kernel-output"]
    assert metadata["dataset_sources"] == ["owner/external-dataset"]
    assert metadata["model_sources"] == ["owner/model/variant/1"]
    assert metadata_validation_errors(metadata) == []


def test_notebook_image_pin_overrides_project_and_reaches_metadata() -> None:
    image = "gcr.io/kaggle-private-byod/python@sha256:official-image"
    project = {"runtime": {"kaggle": {"enable_gpu": True, "enable_internet": False}}}
    experiment = {
        "runtime": {
            "kaggle": {
                "inference": {"docker_image": image, "docker_image_pinning_type": "original"}
            }
        }
    }
    settings = effective_kaggle_runtime(project, experiment, "inference")
    metadata = build_metadata(
        experiment="exp123_test",
        kind="inference",
        notebook_name="notebook.ipynb",
        kernel_id="owner/exp123-test-inference",
        title_prefix=None,
        title=None,
        competition_slug="competition",
        competition_name=None,
        enable_gpu=True,
        enable_internet=False,
        machine_shape=None,
        docker_image=settings["docker_image"],
        docker_image_pinning_type=settings["docker_image_pinning_type"],
    )
    assert metadata["docker_image"] == image
    assert metadata["docker_image_pinning_type"] == "original"
    assert (
        metadata_validation_errors(
            metadata, expected_docker_image=image, expected_docker_image_pinning_type="original"
        )
        == []
    )
    assert "docker_image" not in effective_kaggle_runtime(project, experiment, "train")


def test_explicit_image_cannot_silently_follow_latest() -> None:
    assert any(
        "requires" in error
        for error in kaggle_runtime_errors(
            {
                "enable_gpu": True,
                "enable_internet": False,
                "docker_image": "fixed-image",
                "docker_image_pinning_type": "latest",
            }
        )
    )


def test_build_notebook_metadata_can_default_matching_id_and_title(monkeypatch) -> None:
    monkeypatch.delenv("KAGGLE_USERNAME", raising=False)

    metadata = build_metadata(
        experiment="exp123_test",
        kind="train",
        notebook_name="exp123_test_train.ipynb",
        kernel_id=None,
        title_prefix="Sample",
        title=None,
        competition_slug="sample-competition",
        competition_name="Sample Competition",
        enable_gpu=False,
        enable_internet=False,
        run_on_push=False,
        machine_shape=None,
        owner="projectowner",
    )

    assert metadata["id"] == "projectowner/sample-exp123-test-train"
    assert metadata["title"] == "Sample exp123_test train"
    assert metadata_validation_errors(metadata) == []


def test_build_notebook_metadata_defaults_title_from_explicit_kernel_id() -> None:
    metadata = build_metadata(
        experiment="exp123_test",
        kind="train",
        notebook_name="exp123_test_train.ipynb",
        kernel_id="projectowner/short-canonical-train",
        title_prefix=None,
        title=None,
        competition_slug="competition",
        competition_name="Competition Name",
        enable_gpu=False,
        enable_internet=False,
        run_on_push=False,
        machine_shape=None,
    )

    assert metadata["title"] == "short canonical train"
    assert metadata_validation_errors(metadata) == []


def test_metadata_validation_rejects_long_kernel_slug() -> None:
    slug = "x" * 51
    metadata = {
        "id": f"owner/{slug}",
        "title": slug,
        "competition_sources": ["competition"],
    }

    assert any("exceeds 50 characters" in error for error in metadata_validation_errors(metadata))


def test_metadata_validation_rejects_tpu() -> None:
    metadata = {
        "id": "owner/exp123-test-train",
        "title": "exp123 test train",
        "competition_sources": ["competition"],
        "enable_tpu": True,
    }

    assert any(
        "enable_tpu is unsupported" in error for error in metadata_validation_errors(metadata)
    )


def test_arbitrary_safe_notebook_kind_is_supported() -> None:
    assert selected_kinds("feature_audit2") == ("feature_audit2",)
    assert suffixed_kernel_id("owner/exp123", "feature_audit2") == ("owner/exp123-feature-audit2")


@pytest.mark.parametrize("kind", ["../audit", "Audit", "audit-name", "_audit", ""])
def test_unsafe_notebook_kind_is_rejected(kind: str) -> None:
    with pytest.raises(ValueError, match="notebook kind"):
        selected_kinds(kind)


def test_effective_runtime_prefers_notebook_specific_experiment_config() -> None:
    project = {
        "runtime": {
            "kaggle": {
                "enable_gpu": False,
                "enable_internet": False,
            }
        }
    }
    experiment = {
        "runtime": {
            "kaggle": {
                "enable_gpu": True,
                "audit": {
                    "enable_gpu": False,
                    "enable_internet": True,
                    "machine_shape": "NvidiaTeslaT4",
                },
            }
        }
    }

    settings = effective_kaggle_runtime(project, experiment, "audit")

    assert settings == {
        "enable_gpu": False,
        "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4",
    }
    assert kaggle_runtime_errors(settings) == []


def test_effective_runtime_rejects_string_boolean() -> None:
    settings = {
        "enable_gpu": "false",
        "enable_internet": False,
    }

    assert "runtime.kaggle.enable_gpu must be true or false" in kaggle_runtime_errors(settings)


def test_project_gpu_defaults_generate_l4_metadata_with_competition_attached() -> None:
    project = load_project_config()
    settings = effective_kaggle_runtime(project)
    metadata = build_metadata(
        experiment="exp123_test",
        kind="inference",
        notebook_name="exp123_test_inference.ipynb",
        kernel_id="owner/exp123-test-inference",
        title_prefix=None,
        title=None,
        competition_slug=project["competition"]["slug"],
        competition_name=project["competition"]["name"],
        enable_gpu=settings["enable_gpu"],
        enable_internet=settings["enable_internet"],
        machine_shape=settings["machine_shape"],
    )

    assert metadata["machine_shape"] == "NvidiaL4"
    assert metadata["enable_gpu"] is True
    assert metadata["enable_internet"] is False
    assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
    assert metadata_validation_errors(metadata) == []


def test_cpu_notebook_can_clear_inherited_l4_without_changing_gpu_defaults() -> None:
    project = load_project_config()
    experiment = {"runtime": {"kaggle": {"package": {"enable_gpu": False, "machine_shape": None}}}}
    settings = effective_kaggle_runtime(project, experiment, "package")

    assert settings["enable_gpu"] is False
    assert settings["machine_shape"] is None
    assert kaggle_runtime_errors(settings) == []
    assert effective_kaggle_runtime(project, experiment, "inference")["machine_shape"] == "NvidiaL4"


@pytest.mark.parametrize(
    ("override", "sources", "expected_error"),
    [
        ({"enable_gpu": False}, ["gemma-4-developer-agent"], "requires enable_gpu=true"),
        ({"enable_internet": True}, ["gemma-4-developer-agent"], "requires enable_internet=false"),
        ({}, ["other-competition"], "requires gemma-4-developer-agent in competition_sources"),
        ({}, [], "requires gemma-4-developer-agent in competition_sources"),
    ],
)
def test_l4_rejects_invalid_runtime_conditions(override, sources, expected_error) -> None:
    settings = {"enable_gpu": True, "enable_internet": False, "machine_shape": "NvidiaL4"}
    settings.update(override)

    assert any(
        expected_error in error
        for error in kaggle_runtime_errors(settings, competition_sources=sources)
    )


def test_support_cell_uses_zip_bootstrap_not_inline_file_json() -> None:
    encoded_zip, manifest = build_support_bundle({"baseline.py": b"VALUE = 1\n"})
    cell = make_support_cell({"baseline.py": b"VALUE = 1\n"})
    source = "".join(cell["source"])

    assert encoded_zip
    assert manifest["baseline.py"]["bytes"] == 10
    assert "VALUE = 1" not in source
    assert "_KAGGLE_SUPPORT_ZIP_B64" in source
    assert "_KAGGLE_BOOTSTRAP_STARTED" in source
    assert "_zip.extractall" in source


def test_support_bundle_excludes_repository_bytecode(tmp_path, monkeypatch) -> None:
    experiment_dir = tmp_path / "experiments" / "exp123_test"
    src_dir = tmp_path / "src"
    cache_dir = src_dir / "__pycache__"
    experiment_dir.mkdir(parents=True)
    cache_dir.mkdir(parents=True)
    (experiment_dir / "config.yaml").write_text("experiment: {}\n")
    (tmp_path / "project.yml").write_text("competition: {}\n")
    (src_dir / "feature.py").write_text("VALUE = 1\n")
    (cache_dir / "feature.cpython-311.pyc").write_bytes(b"bytecode")

    monkeypatch.setattr(notebook_prep, "ROOT", tmp_path)
    support = notebook_prep.collect_support_files(
        experiment_dir,
        copy_repository_src=True,
    )

    assert "src/feature.py" in support
    assert not any("__pycache__" in path or path.endswith(".pyc") for path in support)


def test_support_bundle_includes_experiment_metrics_schema(tmp_path, monkeypatch) -> None:
    experiment_dir = tmp_path / "experiments" / "exp123_test"
    experiment_dir.mkdir(parents=True)
    (experiment_dir / "metrics.json").write_text('{"evidence": {"reruns": []}}\n')
    (tmp_path / "project.yml").write_text("competition: {}\n")

    monkeypatch.setattr(notebook_prep, "ROOT", tmp_path)
    support = notebook_prep.collect_support_files(
        experiment_dir,
        copy_repository_src=False,
    )

    assert support["metrics.json"] == b'{"evidence": {"reruns": []}}\n'


def test_support_bundle_can_exclude_experiment_sources(tmp_path, monkeypatch) -> None:
    experiment_dir = tmp_path / "experiments" / "exp123_test"
    experiment_dir.mkdir(parents=True)
    (experiment_dir / "large_candidate.py").write_text("VALUE = 1\n")
    (experiment_dir / "config.yaml").write_text("experiment: {}\n")
    (tmp_path / "project.yml").write_text("competition: {}\n")

    monkeypatch.setattr(notebook_prep, "ROOT", tmp_path)
    support = notebook_prep.collect_support_files(
        experiment_dir,
        copy_repository_src=False,
        include_experiment_sources=False,
    )

    assert set(support) == {"project.yml"}
