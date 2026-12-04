"""Reload local monitoring only; keep the running Kaggle kernel untouched."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from run_execution import ENV  # noqa: E402

pid, group = 13491, 13484
command = Path(f"/proc/{pid}/cmdline")
assert str(experiment / "run_execution.py").encode() in command.read_bytes()
assert os.getpgid(pid) == group
os.killpg(group, signal.SIGTERM)
for attempt in range(20):
    if not command.exists():
        break
    time.sleep(1)
assert not command.exists(), "Previous local monitor has not stopped"
checker = Path("/proc/17411/cmdline")
if checker.exists() and b"confirm_dependency_seed.py" in checker.read_bytes():
    os.kill(17411, signal.SIGTERM)
subprocess.run(["uv", "run", "python", str(experiment / "run_execution.py"), "--detach"],
               cwd=root, env=ENV, check=True)
