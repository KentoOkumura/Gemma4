from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_repository_supports_initialized_experiments_without_legacy_submissions() -> None:
    project = yaml.safe_load((ROOT / "project.yml").read_text())
    experiments = ROOT / project["paths"]["experiments_dir"]

    assert (experiments / "README.md").is_file()
    for path in experiments.iterdir():
        if path.name == "README.md":
            continue
        assert path.is_dir()
        config = yaml.safe_load((path / "config.yaml").read_text())
        assert config["experiment"]["name"] == path.name
    assert not (ROOT / "submissions").exists()
    assert (ROOT / "SUBMISSIONS.md").is_file()


def test_retired_layout_is_absent() -> None:
    retired_paths = [
        ".steering",
        "KAGGLE_DIRECTION.md",
        "scripts/new_steering.py",
        "templates/steering",
        "docs/analysis",
        "docs/legacy",
    ]

    assert all(not (ROOT / path).exists() for path in retired_paths)


def test_expected_repository_skills_exist() -> None:
    expected = {
        "colab-notebook-runner",
        "kaggle-discussion-archive",
        "kaggle-idea-forge",
        "kaggle-notebook-fetch",
        "kaggle-oof-readout",
        "kaggle-platform",
        "kaggle-review",
        "kaggle-review-exp",
        "kaggle-strategy",
        "kaggle-submit-check",
        "kaggle-submit-monitor",
        "kaggle-survey-papers",
    }
    skills_dir = ROOT / ".agents" / "skills"
    actual = {path.name for path in skills_dir.iterdir() if (path / "SKILL.md").is_file()}

    assert actual == expected


def test_project_targets_gemma4_agent_competition() -> None:
    project = yaml.safe_load((ROOT / "project.yml").read_text())

    slug = "gemma-4-developer-agent"
    assert project["competition"]["slug"] == slug
    assert project["competition"]["url"] == f"https://www.kaggle.com/competitions/{slug}"
    assert project["competition"]["is_code_competition"] is True
    assert project["submission"]["output_file"] == "submission.zip"
    assert project["evaluation"]["generated_file"] == "submission.parquet"
    assert project["submission"]["output_file"] != project["evaluation"]["generated_file"]


def test_colab_generator_is_generic() -> None:
    scripts_dir = ROOT / ".agents" / "skills" / "colab-notebook-runner" / "scripts"

    assert (scripts_dir / "create_colab_notebook.py").is_file()
    assert not (scripts_dir / "create_colab_train_notebook.py").exists()
