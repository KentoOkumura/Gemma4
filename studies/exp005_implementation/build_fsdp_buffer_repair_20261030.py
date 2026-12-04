"""Pin one loader condition repair and regenerate only the training notebook."""

import importlib.util
import json

import jupytext
from build_experiment import build_train

import run_training_20261030 as first

out = first.ART / "fsdp_buffer_repair_20261030"
spec = importlib.util.spec_from_file_location("repair_training", first.EXP / "training.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
original = out / "axolotl/monkeypatch/accelerate/fsdp2.py"
review = first.load(out / "source_review.json")
assert first.sha(original) == review["sources"]["axolotl/monkeypatch/accelerate/fsdp2.py"]["sha256"]
fixture = first.EXP / "assets/axolotl_0_20_1_fsdp2.py.txt"
fixture.write_bytes(original.read_bytes())
patched = module.repair_axolotl_fsdp2_buffer_offload(original.read_text())
(out / "fsdp2_repaired.py").write_text(patched)
config = first.execution.config()
before = first.yaml.safe_load((out / "before_config.yaml").read_text())
config["training"]["dependency_repairs"].pop("axolotl_fsdp2_buffers", None)
assert config == before, "Unexpected configuration change"
rule = dict(version="0.20.1.dev0", source_sha256=first.sha(original),
            repaired_sha256=first.sha(out / "fsdp2_repaired.py"))
config["training"]["dependency_repairs"]["axolotl_fsdp2_buffers"] = rule
first.execution.write_config(config)
build_train()
jupytext.write(jupytext.read(first.SOURCE), first.SOURCE.with_suffix(".ipynb"))
print(json.dumps(rule))
