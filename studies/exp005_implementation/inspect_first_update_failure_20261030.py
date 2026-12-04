"""Extract fixed scheduler/callback ordering for v8's zero-update audit failure."""

import zipfile

import run_training_20261030 as first

out = first.ART / "first_update_repair_20261030"
out.mkdir(exist_ok=True)
wheel_root = first.ART / "kaggle_outputs/build-v4/artifacts/training_wheels"
sources = {}
for wheel_name, members in (
    (
        "transformers-5.18.0-py3-none-any.whl",
        [
            "transformers/trainer.py",
            "transformers/optimization.py",
            "transformers/training_args.py",
        ],
    ),
    (
        "axolotl-0.20.1.dev0-py3-none-any.whl",
        [
            "axolotl/core/trainers/base.py",
            "axolotl/core/trainers/mixins/scheduler.py",
            "axolotl/utils/schedulers.py",
        ],
    ),
    ("torch-2.13.0-cp312-cp312-manylinux_2_28_x86_64.whl", ["torch/optim/lr_scheduler.py"]),
):
    wheel = wheel_root / wheel_name
    with zipfile.ZipFile(wheel) as archive:
        for name in members:
            if name not in archive.namelist():
                continue
            path = out / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(name))
            sources[name] = first.sha(path)
for name in (
    "training.py",
    "training_plugin.py",
    "exp005_external_rebench_edit_sft_train.py",
    "config.yaml",
):
    target = out / ("before_" + name)
    if not target.exists():
        target.write_bytes((first.EXP / name).read_bytes())
first.execution.save(
    out / "source_review.json",
    dict(
        at_jst=first.now(),
        version=8,
        sources=sources,
        failure=first.load(first.ART / "training_v8_failure_20261030/inspection.json"),
    ),
)
