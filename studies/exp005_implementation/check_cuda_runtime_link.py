"""Verify the repaired link against the pinned, locally staged CUDA runtime."""

from pathlib import Path
import json
import sys

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from prepare_training_wheels import check_cuda_linker, link_cuda_runtime  # noqa: E402

toolkit = experiment / "artifacts/cuda-toolchain/nvidia/cu13"
receipt = link_cuda_runtime(toolkit)
check_cuda_linker(toolkit, experiment / "artifacts/cuda-link-check")
print(json.dumps({"actual_cuda_runtime_link_verified": receipt}))
