"""Regenerate only train after the v1 import failure; never submit a retry."""

import json
import shutil
from pathlib import Path

import jupytext
from build_experiment import build_train

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"

if __name__ == "__main__":
    before = ART / "training_v1_source_before_process_repair.py"
    source = EXP / f"{EXP.name}_train.py"
    if not before.exists():
        shutil.copyfile(source, before)
    state = ART / "training_v1_failure_20261030.json"
    if not state.exists():
        job = json.loads((ART / "training_run_20261030.json").read_text())
        assert job["phase"] == "failed_retry_not_authorized"
        state.write_text(json.dumps(job, indent=2) + "\n")
    build_train()
    jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
    print("Regenerated train only; config, wheel bundle and corpus remain unchanged; no push")
