"""Summarize saved initialization timings and freeze the running worker packages."""

import json

import run_corpus_continuation_20261025 as run
from data_pipeline import file_sha

ART, EXP = run.ART, run.EXP
OUT = ART / "task_input_validation_repair_20261025.json"
assert not OUT.exists()
jobs = json.loads(run.STATE.read_text())["jobs"]
paths = [EXP / "config.yaml", run.STATE, run.chain.STATE]
for kind in jobs:
    if not kind.startswith("data_worker_"):
        continue
    paths.extend([EXP / f"{EXP.name}_{kind}.py", EXP / f"{EXP.name}_{kind}.ipynb"])
    paths.extend(p for p in (EXP / "kaggle" / kind).rglob("*") if p.is_file())
paths.extend(EXP.glob("assets/corpus_data_worker_*_continuation_20261025.yaml"))
report = {
    "authorization": "入力検証に時間がかかりすぎる原因を調査して修正。001はそのまま進める。",
    "at_jst": run.chain.now(),
    "protected_files": {str(p): file_sha(p) for p in paths},
    "current_jobs": {kind: job["version"] for kind, job in jobs.items()},
    "profiles": {},
    "remote_mutations": False,
}
for kind in [k for k in jobs if k.startswith("data_worker_")]:
    log = ART / f"teacher_round3_outputs_20261025/{kind}-v{jobs[kind]['version']}.log"
    events = []
    for line in log.read_text().splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("stage"):
            events.append(event)
    root_events = [e for e in events if e["stage"] == "dependency_root_verified"]
    hash_events = [e for e in events if e["stage"] == "input_files_verified"]
    starts = {e["root_index"]: e for e in events if e["stage"] == "dependency_root_start"}
    durations = [
        {
            "root_index": e["root_index"],
            "root": e["root"],
            "files": e["manifest_files"],
            "seconds": e["elapsed_seconds"] - starts[e["root_index"]]["elapsed_seconds"],
        }
        for e in root_events
    ]
    report["profiles"][kind] = {
        "version": jobs[kind]["version"],
        "log": str(log),
        "sha256": file_sha(log),
        "roots_verified": len(root_events),
        "last_hash": hash_events[-1] if hash_events else None,
        "setup_complete": next((e for e in events if e["stage"] == "input_setup_verified"), None),
        "slowest_roots": sorted(durations, key=lambda r: r["seconds"], reverse=True)[:5],
    }
run.chain.repair.execution.save(OUT, report)
print(
    json.dumps(
        {
            k: {f: v[f] for f in ("version", "roots_verified", "last_hash")}
            for k, v in report["profiles"].items()
        },
        ensure_ascii=False,
    )
)
