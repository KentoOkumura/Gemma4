"""Record the final teacher generation and its pinned output verification evidence."""

# ruff: noqa: I001
import fcntl
import json
import re
from pathlib import Path

import build_hydrus_verification_20261030 as setup
import run_audits_20261026 as runner
from data_pipeline import digest, file_sha

EXP, ART, execution = setup.EXP, setup.ART, setup.execution
REPORT = ART / "hydrus_final_assessment_20261030.json"


def documents(report, message, next_action):
    link = "[Hydrus教師生成と保存検証](artifacts/hydrus_final_assessment_20261030.json)"
    item = report["at_jst"] + " " + message + " " + link
    for name, current, heading, history in (
        ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
        ("result.md", None, "次", "実行証拠"),
    ):
        path = EXP / name
        text = path.read_text()
        if current:
            text = re.sub(
                rf"(## {current}\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + item + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + next_action + " " + link + "\n",
            text,
            count=1,
            flags=re.S,
        )
        marker = f"## {history}\n\n"
        path.write_text(text.replace(marker, marker + "- " + item + "\n\n", 1))
    path = EXP / "README.md"
    text = re.sub(
        r"^- 次:.*$", "- 次: " + next_action + " " + link, path.read_text(), count=1, flags=re.M
    )
    entry = (
        "- 2026-10-30のHydrus教師生成v1は終了済み。全ファイル検証の現在状態は"
        "[Hydrus教師生成と保存検証](artifacts/hydrus_final_assessment_20261030.json)を参照する。"
        "状態確認は[検証の状態確認](../../studies/exp005_implementation/run_audits_20261026.py)"
        "へ`corpus_verify_hydrus`を渡し、`--launch`は再実行しない。\n"
    )
    text = re.sub(r"^- 2026-10-30のHydrus3課題は.*\n", lambda _: entry, text, count=1, flags=re.M)
    path.write_text(text)


def main():
    plan = json.loads(setup.PLAN.read_text())
    entry, partition = setup.prior.build_plan()
    assert plan["retained_tasks"] == partition["retained_tasks"]
    assert plan["prior_verification"]["receipt_sha256"] == entry["verification_sha256"]
    completion = json.loads((ART / "hydrus_teacher_completion_20261030.json").read_text())
    job_path = ART / "corpus_verify_hydrus_run_20261030.json"
    job = json.loads(job_path.read_text())
    assert job["version"] == 1
    prepared = json.loads((ART / "hydrus_verification_prepared_20261030.json").read_text())
    assert all(file_sha(Path(p)) == h for p, h in prepared["protected_files"].items())
    report = {
        "at_jst": runner.chain.now(),
        "teacher_kernel": completion["kernel"],
        "teacher_version": 1,
        "teacher_status": "COMPLETE",
        "teacher_manifest_sha256": completion["manifest_sha256"],
        "teacher_results": completion["task_results"],
        "published_processed_issues": 5219,
        "published_teacher_examples": 2148,
        "remaining_generation_tasks": [],
        "verification_job": job,
        "verified_processed_issues": 5216,
        "verified_teacher_examples": 2139,
        "phase": "hydrus_output_verification_pending",
        "all_teacher_outputs_verified": False,
        "source_files_unchanged": True,
        "training_started": False,
        "inference_started": False,
        "automation_status": "PAUSED",
        "experiment_decision": "pending",
        "tests": json.loads(
            (ART / "hydrus_verification_package_checked_20261030.json").read_text()
        )["tests"],
    }
    proc = Path(f"/proc/{job['launcher_pid']}")
    command = (proc / "cmdline").read_bytes() if proc.exists() else b""
    local = {
        "launcher_pid": job["launcher_pid"],
        "pid_exists": proc.exists(),
        "controller_running": b"run_audits_20261026.py" in command,
    }
    with (ART / "execution.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            local["execution_lock"] = "held"
        else:
            local["execution_lock"] = "free"
            fcntl.flock(lock, fcntl.LOCK_UN)
    report["local_process"] = local
    if job["phase"] == "complete":
        proof_path = (
            ART
            / "corpus_verify_hydrus_output_20261030/artifacts/output_verification/verification.json"
        )
        proof = json.loads(proof_path.read_text())
        assert file_sha(proof_path) == job["proof_sha256"]
        assert proof == job["proof"] and proof["plan_sha256"] == digest(plan)
        assert job["observation"]["matches_latest_version"]
        assert job["observation"]["version_status"]["status"] == "COMPLETE"
        assert proof["all_files_verified"] and proof["remaining_issues"] == 0
        assert proof["published_processed_issues"] == 5219
        assert proof["published_teacher_examples"] == 2148
        assert proof["new_processed_issues"] == 3 and proof["new_teacher_examples"] == 9
        assert proof["verified_files"] == completion["declared_files"] == 125
        assert len(proof["source_receipts"]) == 1
        receipt = proof["source_receipts"][0]
        spec = plan["sources"][0]
        assert all(
            receipt[k] == spec[k]
            for k in ("kernel", "version", "manifest_sha256", "task_ids", "teacher_examples")
        )
        assert receipt["all_files_verified"] and receipt["manifest_itself_verified"]
        report.update(
            phase="teacher_generation_outputs_verified",
            all_teacher_outputs_verified=True,
            verified_processed_issues=5219,
            verified_teacher_examples=2148,
            verification_receipt_sha256=file_sha(proof_path),
            verification_receipt=str(proof_path),
        )
        message = (
            "Hydrus教師生成v1はCOMPLETE。3課題すべてで環境・教師テストを通過し、教師9例を保存。"
            "検証用v1もCOMPLETEとなり、全125ファイルとmanifest、課題契約・集計・分割をKaggleで検証。"
            "既存5216課題・2139例を一度だけ含め、全5219/5219課題の処理結果・教師2148例が保存検証済み。"
            "全課題が学習例になった意味ではない。教師データの統合と学習・比較は未実施。定期監視PAUSED。"
        )
        next_action = (
            "検証済み各出力の教師データを統合し、"
            "元のtrain/dev分割・重複・学習入力の契約を照合する。"
        )
    else:
        message = (
            "Hydrus教師生成v1はCOMPLETE。3課題・教師9例のmanifestと集計を照合。"
            "全125ファイルのKaggle検証v1は結果待ち。累計公開5219課題・2148例、"
            "全ファイル検証済みは5216課題・2139例。定期監視PAUSED。"
        )
        next_action = "Hydrus保存検証v1の公開receiptを確認し、検証後に教師データ統合へ進む。"
    execution.save(REPORT, report)
    evidence = {
        "execution.corpus_parallel.hydrus_final_assessment_20261030": str(REPORT),
        "execution.corpus_parallel.phase": report["phase"],
        "execution.corpus_parallel.verified_processed_issues": report["verified_processed_issues"],
        "execution.corpus_parallel.verified_teacher_examples": report["verified_teacher_examples"],
        "execution.corpus_parallel.remaining_generation_issues": 0,
        "execution.runner": {
            "process_id": job["launcher_pid"],
            "state": "running" if local["controller_running"] else "controller_finished",
            "entrypoint": str(
                EXP.parents[1] / "studies/exp005_implementation/run_audits_20261026.py"
            ),
            "lock": str(ART / "execution.lock"),
            "heartbeat": str(job_path),
        },
    }
    if report["all_teacher_outputs_verified"]:
        evidence["execution.corpus_parallel.final_verification_sha256"] = report[
            "verification_receipt_sha256"
        ]
    execution.record(evidence, status="running")
    documents(report, message, next_action)
    print(
        json.dumps(
            {
                k: v
                for k, v in report.items()
                if k not in {"verification_job", "tests", "teacher_results"}
            }
        )
    )


if __name__ == "__main__":
    main()
