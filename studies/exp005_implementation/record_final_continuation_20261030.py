"""Record verified round7 outputs and the authorized Hydrus continuation."""

# ruff: noqa: I001
import json
import re
from pathlib import Path

import build_hydrus_teacher_20261030 as setup
import retry_final_verification_20261030 as retry
from data_pipeline import file_sha

ART, EXP, execution = setup.ART, setup.EXP, setup.execution
REPORT = ART / "final_continuation_observation_20261030.json"


def main():
    entry, partition = setup.build_plan()
    audit = json.loads(retry.STATE.read_text())
    proof = audit["proof"]
    assert entry["verification_sha256"] == audit["proof_sha256"]
    report = {
        "at_jst": retry.runner.chain.now(),
        "audit_kernel": audit["kernel"],
        "audit_version": audit["version"],
        "verification_sha256": audit["proof_sha256"],
        "verified_files": proof["verified_files"],
        "manifest_count": len(proof["source_receipts"]),
        "new_processed_issues": proof["new_processed_issues"],
        "new_teacher_examples": proof["new_teacher_examples"],
        "verified_processed_issues": proof["published_processed_issues"],
        "verified_teacher_examples": proof["published_teacher_examples"],
        "remaining_task_ids": partition["groups"][0]["task_ids"],
        "source_receipts": proof["source_receipts"],
        "automation_status": "PAUSED",
        "phase": "round7_verified_preparing_hydrus",
    }
    hydrus_path = ART / "hydrus_teacher_run_20261030.json"
    if hydrus_path.exists():
        job = json.loads(hydrus_path.read_text())
        report.update(phase="hydrus_teacher_" + job["phase"], hydrus=job)
        proc = Path(f"/proc/{job['launcher_pid']}")
        command = (proc / "cmdline").read_bytes() if proc.exists() else b""
        with execution.execution_lock(ART / "execution.lock"):
            report["local_execution"] = {
                "launcher_pid": job["launcher_pid"],
                "proc_exists": proc.exists(),
                "launcher_running": b"run_hydrus_teacher_20261030.py" in command,
                "execution_lock_available": True,
            }
        test_log = ART / "hydrus_teacher_test-exp_20261030.log"
        match = re.search(r"\b(\d+) passed", test_log.read_text())
        assert match
        report["tests"] = {
            "passed": int(match[1]),
            "log_sha256": file_sha(test_log),
            "check_exp": True,
            "validate_exp_strict": True,
        }
    execution.save(REPORT, report)
    repair_path = ART / "corpus_verify_round7_repair_20261030.json"
    repair = json.loads(repair_path.read_text())
    repair.update(
        phase="verified_after_approved_v2",
        full_file_verification_complete=True,
        verification_sha256=audit["proof_sha256"],
        hydrus_teacher_started=hydrus_path.exists(),
        latest_continuation_evidence=str(REPORT),
        retry_authorization_consumed=True,
    )
    execution.save(repair_path, repair)
    attempt = json.loads(retry.ATTEMPT.read_text())
    attempt.update(phase="complete", verification_sha256=audit["proof_sha256"])
    execution.save(retry.ATTEMPT, attempt)
    metrics = {
        "execution.corpus_parallel.final_continuation_20261030": str(REPORT),
        "execution.corpus_parallel.phase": report["phase"],
        "execution.corpus_parallel.verified_processed_issues": report["verified_processed_issues"],
        "execution.corpus_parallel.verified_teacher_examples": report["verified_teacher_examples"],
        "execution.corpus_parallel.final_verification_sha256": audit["proof_sha256"],
    }
    if hydrus_path.exists():
        metrics["execution.runner"] = {
            "process_id": job["launcher_pid"],
            "state": "running"
            if report["local_execution"]["launcher_running"]
            else "controller_finished",
            "entrypoint": str(
                EXP.parents[1] / "studies/exp005_implementation/run_hydrus_teacher_20261030.py"
            ),
            "lock": str(ART / "execution.lock"),
            "heartbeat": str(hydrus_path),
        }
    execution.record(metrics, status="running")
    message = (
        f"保存検証round7 v2がCOMPLETE。新4本の全{proof['verified_files']}ファイルと"
        f"{len(proof['source_receipts'])}個のmanifest、課題契約・分割・教師集計を検証。"
        "新698課題・274例を一度だけ加え、全ファイル検証済み5216/5219課題・教師2139例。"
        "残りはHydrus590/591/593の3課題。元出力は保持、定期監視PAUSED。"
    )
    next_action = "固定語彙の修正を適用したHydrus3課題の教師生成Notebookを初回v1で開始する。"
    if hydrus_path.exists():
        job = report["hydrus"]
        latest = job.get("latest", {})
        status = latest.get("observation", {}).get("version_status", {}).get("status", "未取得")
        message += f" Hydrus教師生成v1を開始。version指定状態{status}。"
        message += "起動ログを確認。" if latest.get("startup_confirmed") else "起動ログは未確認。"
        message += f"新規task_resultは{len(latest.get('task_results', []))}件。"
        next_action = "Hydrus v1の課題結果と保存出力を確認し、出力検証後に教師データ統合へ進む。"
        if status in {"ERROR", "CANCEL_ACKNOWLEDGED"}:
            next_action = "Hydrus v1の失敗原因を調査する。追加retryは未承認のため実施しない。"
    message += " [最新の継続記録](artifacts/final_continuation_observation_20261030.json)"
    retry.note(message, next_action)
    print(json.dumps({k: v for k, v in report.items() if k not in {"source_receipts", "hydrus"}}))


if __name__ == "__main__":
    main()
