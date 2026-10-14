from __future__ import annotations

import hashlib
import json
import runpy
import shutil
from pathlib import Path

import jupytext
import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
SOURCE = EXP / f"{EXP.name}_submission.py"


@pytest.mark.parametrize("replacement_tasks", [None, [{"id": "unseen_b"}, {"id": "unseen_a"}]])
def test_submission_entry_ignores_replaced_or_missing_public_input(
    tmp_path, monkeypatch, replacement_tasks
):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    public = tmp_path / "input/competition"
    config["runtime"]["data_dir"] = str(public)
    if replacement_tasks is not None:
        public.mkdir(parents=True)
        (public / "tasks.jsonl").write_text(
            "\n".join(json.dumps(task) for task in replacement_tasks)
        )
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config))
    (tmp_path / "assets").mkdir()
    original = EXP / config["reference"]["archive"]
    shutil.copyfile(original, tmp_path / config["reference"]["archive"])
    shutil.copyfile(SOURCE, tmp_path / SOURCE.name)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EXPERIMENT_ALLOW_LOCAL", "1")
    # Execute all real code cells in order, without a model or packaging stub.
    notebook = json.loads(SOURCE.with_suffix(".ipynb").read_text())
    namespace = {"__name__": "__main__"}
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            exec(compile("".join(cell["source"]), "<submission-notebook>", "exec"), namespace)
    output = tmp_path / "artifacts/submission_smoke"
    assert (output / "submission.zip").read_bytes() == original.read_bytes()
    manifest = json.loads((output / "submission_manifest.json").read_text())
    assert manifest["submission_sha256"] == config["reference"]["archive_sha256"]
    assert manifest["file_sha256"] == config["reference"]["file_sha256"]
    assert manifest["execution_finished"] is True
    assert not manifest["model_generation_run"] and not manifest["task_evaluation_run"]


def test_submission_rejects_corrupt_archive_and_wrong_member_contract(tmp_path, monkeypatch):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    archive = tmp_path / "archive.zip"
    config["reference"]["archive"] = str(archive)
    verify = runpy.run_path(str(SOURCE), run_name="submission_test")["verified_archive"]
    archive.write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="ZIP changed"):
        verify(config)
    archive.write_bytes((EXP / "assets/v19_reference.zip").read_bytes())
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == config["reference"]["archive_sha256"]
    config["reference"]["file_sha256"].pop("agent.yaml")
    with pytest.raises(ValueError, match="members changed"):
        verify(config)


def test_submission_notebook_source_is_synchronized():
    source = jupytext.reads(SOURCE.read_text(), fmt="py:percent")
    notebook = json.loads(SOURCE.with_suffix(".ipynb").read_text())
    assert [(cell.cell_type, cell.source) for cell in source.cells] == [
        (cell["cell_type"], "".join(cell["source"])) for cell in notebook["cells"]
    ]
