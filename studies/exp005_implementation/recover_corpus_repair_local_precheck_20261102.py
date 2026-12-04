"""Recover only a proven local validation failure before any Kaggle push."""

import run_corpus_repair_20261102 as run

job = run.load(run.STATE)
assert job["version"] == 2 and job["phase"] == "dispatching"
assert "pushed_at_jst" not in job
log = (run.ART / "v2-launch.log").read_text()
assert "prepared package is stale; metrics.json differs" in log
assert "Kernel version" not in log and "kernels push" not in log
previous = run.load(run.ART / "v1/run.json")
assert previous["version"] == 1 and previous["phase"] == "stopped_retry_not_authorized"
observation = run.read_with_deadline(lambda: run.inspect(previous), 90)
assert observation["matches_latest_version"]
assert observation["version_status"]["status"] == "ERROR"
run.save_json(
    run.ART / "v2-local-precheck-failure.json",
    {"at_jst": run.now(), "attempt": job, "observation": observation, "push_reached": False},
)
run.save_json(run.STATE, previous)
run.note(
    f"{run.now()} v2の送信前validatorがmetrics更新によるpackage不一致を検出し、"
    "Kaggle CLI pushには未到達。version指定APIで最新v1 ERRORを再確認した。"
    "承認されたv2の実行回数は未消費。packageを再生成して送信を継続する。"
    " [ローカル送信前検査](artifacts/corpus_repair_20261102/v2-local-precheck-failure.json)"
)
print("Confirmed no push reached; restored v1 state for the authorized v2 dispatch")
