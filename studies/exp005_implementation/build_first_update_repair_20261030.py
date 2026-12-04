"""Regenerate the training notebook with a schedule-aware first-update audit."""

import ast

import jupytext
import run_training_20261030 as first
from build_experiment import build_train

out = first.ART / "first_update_repair_20261030"
assert first.execution.config() == first.yaml.safe_load((out / "before_config.yaml").read_text())
source = (out / "transformers/optimization.py").read_text()
node = [
    n
    for n in ast.parse(source).body
    if isinstance(n, ast.FunctionDef) and n.name == "_get_cosine_schedule_with_warmup_lr_lambda"
][-1]
fixture = first.EXP / "assets/transformers_5_18_cosine_warmup.py.txt"
fixture.write_text(ast.get_source_segment(source, node) + "\n")
build_train()
jupytext.write(jupytext.read(first.SOURCE), first.SOURCE.with_suffix(".ipynb"))
print("Training notebook regenerated; config unchanged")
