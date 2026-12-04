"""Record published verification and the actual state of the Hydrus diagnosis."""

# ruff: noqa: I001
import json
import re
from datetime import datetime
from pathlib import Path

import run_corpus_four_20261025 as run
from data_pipeline import digest, file_sha

ART, EXP = run.ART, run.EXP
execution = run.old.chain.repair.execution


def log_events(path):
    result = []
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("stage"):
            result.append(row)
    return result


def main():
    verification = json.loads((ART / "corpus_verify_round5_run_20261026.json").read_text())
    diagnostic = json.loads((ART / "hydrus_diagnostic_run_20261026.json").read_text())
    plan = json.loads((ART / "corpus_verify_round5_plan_20261026.json").read_text())
    assert verification["phase"] == "complete"
    proof = verification["proof"]
    saved = (
        ART / "corpus_verify_round5_output_20261026/artifacts/output_verification/verification.json"
    )
    assert file_sha(saved) == verification["proof_sha256"]
    assert proof["plan_sha256"] == digest(plan) and proof["all_files_verified"]
    assert (
        proof["verified_files"],
        proof["published_processed_issues"],
        proof["published_teacher_examples"],
        proof["remaining_issues"],
    ) == (7062, 3727, 1549, 1492)
    for spec, receipt in zip(plan["sources"], proof["source_receipts"], strict=True):
        assert all(
            receipt[k] == spec[k]
            for k in ("kernel", "version", "manifest_sha256", "task_ids", "teacher_examples")
        )
        assert receipt["all_files_verified"]
    prior = json.loads((ART / "worker005_v9_retry_20261025.json").read_text())
    protected = {
        p: sha for p, sha in prior["protected_files"].items() if Path(p) != EXP / "config.yaml"
    }
    assert all(file_sha(Path(p)) == sha for p, sha in protected.items())
    parallel = json.loads(run.old.chain.STATE.read_text())
    worker005 = parallel["jobs"]["data_worker_005"]
    assert worker005["version"] == 9
    assert file_sha(EXP / f"{EXP.name}_data_worker_005.py") == worker005["source_sha256"]
    events = log_events(ART / "hydrus_diagnostic_v1_20261026.log")
    resources = [r for r in events if r["stage"] == "diagnostic_resources"]
    timing_path = ART / "worker005_v9_raw_log_events_20261026.json"
    timing = json.loads(timing_path.read_text())
    last_event = timing["events"][-1]
    assert json.loads(last_event["data"])["label"] == "gold"
    warning_seconds = execution.config()["runtime"]["kaggle_progress_warning_seconds"]
    startup_wait = (
        datetime.fromisoformat(diagnostic["observed_at_jst"])
        - datetime.fromisoformat(diagnostic["pushed_at_jst"])
    ).total_seconds()
    current = {
        "at_jst": run.old.chain.now(),
        "verification": {
            "kernel": verification["kernel"],
            "version": 1,
            "proof_sha256": verification["proof_sha256"],
            **{k: v for k, v in proof.items() if k != "source_receipts"},
            "source_receipts": [
                {k: v for k, v in r.items() if k != "task_ids"} for r in proof["source_receipts"]
            ],
        },
        "diagnostic": {
            "kernel": diagnostic["kernel"],
            "version": 1,
            "status": diagnostic["observation"]["version_status"],
            "observed_at_jst": diagnostic["observed_at_jst"],
            "phase": diagnostic["phase"],
            "startup_confirmed": bool(events),
            "progress_attention_required": not events and startup_wait > warning_seconds,
            "startup_wait_seconds": startup_wait if not events else None,
            "calculation_stop_confirmed": False,
            "last_stage": events[-1]["stage"] if events else None,
            "resource_observations": len(resources),
            "peak_process_rss_sum_kib": max(
                (r["process_rss_sum_kib"] for r in resources), default=None
            ),
            "last_resource_observation": resources[-1] if resources else None,
            "proof": diagnostic.get("proof"),
            "proof_sha256": diagnostic.get("proof_sha256"),
        },
        "prior_worker005": {
            "version": 9,
            "status": "CANCEL_ACKNOWLEDGED",
            "failure_message": "Canceled by backend.",
            "direct_cancellation_cause": "unconfirmed",
            "last_logged_elapsed_seconds": last_event["time"],
            "raw_log_evidence": str(timing_path),
            "raw_log_sha256": file_sha(timing_path),
            "last_task": "http-apis__hydrus-590",
            "last_stage": "test_started:gold",
            "published_files": 0,
            "unsaved_counts_included": False,
        },
        "protected_teacher_files_unchanged": len(protected),
        "worker005_source_unchanged": True,
        "teacher_retries_performed": 0,
        "recurring_automation": "PAUSED",
        "validation": {
            "check_exp": "passed",
            "test_exp": {"passed": 478},
            "validate_exp": "passed",
        },
    }
    path = ART / "output_verification_and_hydrus_20261026.json"
    execution.save(path, current)
    execution.record(
        {
            "execution.corpus_parallel.new_output_files_all_reverified": True,
            "execution.corpus_parallel.output_verification_20261026": current["verification"],
            "execution.corpus_parallel.latest_observation": str(path),
            "execution.hydrus_diagnostic_20261026": current["diagnostic"],
        },
        status="running",
    )
    link = "[全ファイル検証と005の診断](artifacts/output_verification_and_hydrus_20261026.json)"
    message = (
        "新出力4本の全7062ファイルと各manifest、課題契約・集計をKaggleで検証済み。"
        "既存分を一度だけ含め3727/5219課題・教師1549例、残り1492課題。"
        "005 v9の未保存185課題・51例は除外。"
    )
    if diagnostic["phase"] == "complete":
        message += "Hydrus診断v1が終了。テスト結果と資源記録は実行証拠を参照。"
        action = "Hydrus診断の結果を評価し、必要な修復と残り1492課題の再開方法を決める。"
    else:
        message += f"Hydrus診断v1は{diagnostic['observation']['version_status']['status']}。"
        message += "起動ログあり。" if events else "起動ログ未確認で、再現実行の開始は未確定。"
        action = "実行中のHydrus診断v1の起動・空パッチと正解パッチの結果・資源記録を照合する。"
    message += "教師workerは再実行していない。定期監視PAUSED。"
    next_action = action + "005追加retryは未承認。 " + link
    path = EXP / "README.md"
    path.write_text(
        re.sub(r"^- 次:.*$", "- 次: " + next_action, path.read_text(), count=1, flags=re.M)
    )
    path = EXP / "SESSION_NOTES.md"
    text = re.sub(
        r"(## 現在の作業\n).*?(?=\n## )",
        r"\1\n- " + message + " " + link + "\n",
        path.read_text(),
        count=1,
        flags=re.S,
    )
    text = re.sub(
        r"(## 次のアクション\n).*?(?=\n## |\Z)",
        r"\1\n" + next_action + "\n",
        text,
        count=1,
        flags=re.S,
    )
    text = text.replace(
        "## コマンドログ\n\n",
        "## コマンドログ\n\n- " + current["at_jst"] + " " + message + " " + link + "\n\n",
        1,
    )
    path.write_text(text)
    path = EXP / "result.md"
    text = re.sub(
        r"(## 次\n).*?(?=\n## |\Z)",
        r"\1\n" + next_action + "\n",
        path.read_text(),
        count=1,
        flags=re.S,
    )
    text = text.replace(
        "## 実行証拠\n",
        "## 実行証拠\n\n- " + current["at_jst"] + " " + message + " " + link + "\n",
        1,
    )
    path.write_text(text)
    print(
        json.dumps(
            {
                "recorded": str(ART / "output_verification_and_hydrus_20261026.json"),
                "diagnostic_phase": diagnostic["phase"],
            }
        )
    )


if __name__ == "__main__":
    main()
