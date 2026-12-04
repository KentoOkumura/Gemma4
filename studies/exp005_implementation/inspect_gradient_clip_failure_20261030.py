"""Extract the pinned scalar collective used by the v7 gradient clipping failure."""

import zipfile

import run_training_20261030 as first

out = first.ART / "gradient_clip_repair_20261030"
out.mkdir(exist_ok=True)
wheel = first.ART / "kaggle_outputs/build-v4/artifacts/training_wheels/axolotl-0.20.1.dev0-py3-none-any.whl"
members = ["axolotl/utils/gradient_clipping.py", "axolotl/core/trainers/mixins/distributed_parallel.py"]
with zipfile.ZipFile(wheel) as archive:
    for name in members:
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(archive.read(name))
torch_wheel = wheel.parent / "torch-2.13.0-cp312-cp312-manylinux_2_28_x86_64.whl"
with zipfile.ZipFile(torch_wheel) as archive:
    for name in ("torch/distributed/distributed_c10d.py", "torch/distributed/device_mesh.py"):
        target = out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(archive.read(name))
for name in ("training.py", "training_plugin.py", "exp005_external_rebench_edit_sft_train.py", "config.yaml"):
    target = out / ("before_" + name)
    if not target.exists():
        target.write_bytes((first.EXP / name).read_bytes())
first.execution.save(out / "source_review.json", dict(at_jst=first.now(), version=7,
    wheel_sha256=first.sha(wheel), sources={name: first.sha(out / name) for name in members},
    failure_log=dict(path=str(first.ART / "training_v7_20261030.log"),
                     sha256=first.sha(first.ART / "training_v7_20261030.log"))))
