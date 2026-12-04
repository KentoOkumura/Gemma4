"""Pin the snapshot archive producer to the version used for saved input SHA."""

import ast
import hashlib
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
config_path = experiment / "config.yaml"
config = yaml.safe_load(config_path.read_text())
settings = config["external_data"]
settings.update(
    dependency_archive_git_version="2.50.1",
    dependency_archive_git_revision="d82adb61ba2fd11d8f2587fca1b6bd7925ce4044",
    dependency_archive_git_dir="/tmp/exp005-archive-git",
    dependency_archive_git_build_workers=4,
    dependency_archive_git_make_options=[
        "NO_GETTEXT=YesPlease", "NO_TCLTK=YesPlease", "NO_PERL=YesPlease",
        "NO_PYTHON=YesPlease", "NO_OPENSSL=YesPlease", "NO_CURL=YesPlease", "NO_EXPAT=YesPlease",
    ],
)
functions = []
for filename, name in [
    ("prepare_external_dependencies.py", "prepare_one"),
    ("prepare_external_dependencies.py", "ensure_task_snapshot"),
    ("environment.py", "restore_snapshot"),
]:
    text = (experiment / filename).read_text()
    node = next(node for node in ast.parse(text).body if getattr(node, "name", None) == name)
    functions.append(ast.get_source_segment(text, node))
settings["dependency_preparation_source_sha256"] = hashlib.sha256("\n".join(functions).encode()).hexdigest()
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
