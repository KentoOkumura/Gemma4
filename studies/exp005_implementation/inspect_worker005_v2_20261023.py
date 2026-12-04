"""Observe the failed retry and concurrent workers; never dispatch or download bodies."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import run_corpus_parallel_20261023 as chain
from inspect_output_inventory import inspect

state = json.loads(chain.STATE.read_text())
jobs = [{"kind": kind, "kernel": job["kernel"], "version": job["version"]}
        for kind, job in state["jobs"].items() if kind.startswith("data_worker_")]
with ThreadPoolExecutor(max_workers=3) as pool:
    observations = list(pool.map(inspect, jobs))
report = {"at_jst": datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(), "observations": observations}
path = chain.ART / "teacher_worker005_v2_remote_20261023.json"
path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
