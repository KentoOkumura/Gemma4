"""Extract the exact installed loader sources behind the v6 buffer placement failure."""

import json
import zipfile

import run_training_20261030 as first

directory = first.ART / "fsdp_buffer_repair_20261030"
directory.mkdir(exist_ok=True)
sources = {}
for wheel, members in (
    (first.ART / "accelerate_import_review_20261030/accelerate-1.15.0-py3-none-any.whl",
     ["accelerate/utils/fsdp_utils.py"]),
    (first.ART / "kaggle_outputs/build-v4/artifacts/training_wheels/axolotl-0.20.1.dev0-py3-none-any.whl",
     ["axolotl/monkeypatch/accelerate/fsdp2.py", "axolotl/monkeypatch/models/gemma4/fused_attn.py"]),
):
    with zipfile.ZipFile(wheel) as archive:
        for member in members:
            target = directory / member
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(archive.read(member))
            sources[member] = dict(path=str(target), sha256=first.sha(target), wheel_sha256=first.sha(wheel))
for name in ("training_plugin.py", "exp005_external_rebench_edit_sft_train.py", "config.yaml"):
    target = directory / ("before_" + name)
    if not target.exists():
        target.write_bytes((first.EXP / name).read_bytes())
report = dict(at_jst=first.now(), version=6,
              failure_log=dict(path=str(first.ART / "training_v6_20261030.log"),
                               sha256=first.sha(first.ART / "training_v6_20261030.log")),
              sources=sources)
first.execution.save(directory / "source_review.json", report)
print(json.dumps(report))
