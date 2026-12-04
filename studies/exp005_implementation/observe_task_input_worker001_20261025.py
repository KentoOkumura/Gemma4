"""Read worker001 v6 and its bounded log without changing any runner or job."""

import json

import inspect_teacher_results_20261024 as logs
import run_corpus_continuation_20261025 as run


def main():
    path = run.ART / "task_input_worker001_observation_20261025.json"
    assert not path.exists(), "Keep earlier observations immutable"
    job = json.loads(run.STATE.read_text())["jobs"]["data_worker_001"]
    assert job["version"] == 6
    api = run.KaggleApi()
    api.authenticate()
    before = run.observe(api, job)
    print(json.dumps({"at_jst": run.chain.now(), "before": before}), flush=True)
    logs.DEST = run.ART / "task_input_worker001_observation_20261025"
    logs.DEST.mkdir(exist_ok=True)
    _, log = logs.log_read(("data_worker_001", job))
    after = run.observe(api, job)
    events = []
    for line in (logs.DEST / "data_worker_001-v6.log").read_text().splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("stage") == "input_files_verified":
            events.append(event)
    result = {
        "at_jst": run.chain.now(),
        "kernel": job["kernel"],
        "version": 6,
        "before": before,
        "after": after,
        "log": log,
        "last_input_verification": events[-1] if events else None,
        "remote_mutations": False,
        "runner_state_changes": False,
    }
    run.chain.repair.execution.save(path, result)
    print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
