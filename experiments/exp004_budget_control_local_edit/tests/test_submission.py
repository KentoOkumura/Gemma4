from __future__ import annotations

import copy
import json
import runpy
import shutil
from pathlib import Path

import jupytext
import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
SOURCE = EXP / f"{EXP.name}_submission.py"


@pytest.mark.parametrize("tasks", [None, [{"id": "unseen_b"}, {"id": "unseen_a"}]])
def test_submission_entry_without_public_inputs(tmp_path, monkeypatch, tasks):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    config["runtime"]["data_dir"] = str(tmp_path / "input/competition")
    if tasks is not None:
        public = Path(config["runtime"]["data_dir"])
        public.mkdir(parents=True)
        (public / "tasks.jsonl").write_text("\n".join(map(json.dumps, tasks)))
    reference = config["runtime"]["submission_packaging"]
    original = EXP / reference["archive"]
    (tmp_path / "assets").mkdir()
    shutil.copyfile(original, tmp_path / reference["archive"])
    shutil.copyfile(SOURCE, tmp_path / SOURCE.name)
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("EXPERIMENT_ALLOW_LOCAL", "1")
    notebook = json.loads(SOURCE.with_suffix(".ipynb").read_text())
    namespace = {"__name__": "__main__"}
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            exec(compile("".join(cell["source"]), "<submission-notebook>", "exec"), namespace)
    output = tmp_path / "artifacts/submission_smoke"
    assert (output / "submission.zip").read_bytes() == original.read_bytes()
    manifest = json.loads((output / "submission_manifest.json").read_text())
    assert manifest["submission_sha256"] == reference["archive_sha256"]
    assert manifest["file_sha256"] == reference["file_sha256"]
    assert manifest["execution_finished"]
    assert not manifest["model_generation_run"] and not manifest["task_evaluation_run"]
    assert not manifest["parser_guard_in_submission"]


def test_submission_rejects_changed_archive_and_contract(tmp_path):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    reference = config["runtime"]["submission_packaging"]
    payload = (EXP / reference["archive"]).read_bytes()
    verify = runpy.run_path(str(SOURCE), run_name="submission_test")["verified_archive"]
    archive = tmp_path / "archive.zip"
    reference["archive"] = str(archive)
    archive.write_bytes(b"corrupted")
    with pytest.raises(ValueError, match="ZIP changed"):
        verify(config)
    archive.write_bytes(payload)
    altered = copy.deepcopy(config)
    altered["runtime"]["submission_packaging"]["file_sha256"].pop("agent.yaml")
    with pytest.raises(ValueError, match="members changed"):
        verify(altered)


def test_submission_notebook_source_is_synchronized():
    source = jupytext.reads(SOURCE.read_text(), fmt="py:percent")
    notebook = json.loads(SOURCE.with_suffix(".ipynb").read_text())
    assert [(cell.cell_type, cell.source) for cell in source.cells] == [
        (cell["cell_type"], "".join(cell["source"])) for cell in notebook["cells"]
    ]
