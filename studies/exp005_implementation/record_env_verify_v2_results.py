"""Record verified repair results without changing task acceptance or dispatching."""

import hashlib
import json
from pathlib import Path

import continue_environment_repair as continuation
import run_environment_repair as repair

execution = repair.execution
ART = execution.ARTIFACTS
EXP = repair.EXP


def main():
    with execution.execution_lock(ART / "execution.lock"):
        evidence_path = ART / "env_verify_v2_results_20261020.json"
        evidence = json.loads(evidence_path.read_text())
        assert evidence["version"] == 2
        assert evidence["remote"]["status"]["status"] == "COMPLETE"
        assert evidence["task_count"] == 4 and evidence["environment_verified"] == 1
        assert not evidence["continuation"]["process_exists"]
        assert not evidence["continuation"]["os_lock_rows"]
        assert evidence["continuation"]["phase"] == "finished"
        protected = {
            path: path.read_bytes()
            for path in [
                repair.STATE,
                EXP / "config.yaml",
                ART / "teacher_preparation_state.json",
                ART / "dependency_parallel_state.json",
            ]
        }
        rows = []
        for row in evidence["records"]:
            task = row["instance_id"]
            versions = {}
            for label in ("empty", "gold"):
                assert not row[label]["installation_failures"]
                name = f"{task}/{label}/installation.json"
                path = Path(row["files"][name]["path"])
                data = path.read_bytes()
                assert hashlib.sha256(data).hexdigest() == row["files"][name]["sha256"]
                found = {}
                for entry in json.loads(data):
                    for line in entry.get("stdout", "").splitlines():
                        for package in ("numpy", "pytest", "pluggy"):
                            if line.lower().startswith(package + "=="):
                                found[package] = line.split("==", 1)[1]
                versions[label] = found
            if task.startswith("databricks__"):
                assert (
                    "The config 'host' is required to connect to Databricks"
                    in row["gold"]["stdout_tail"]
                )
                assert not row["gold"]["failed_tests"] and row["gold"]["returncode"] == 1
                reason = (
                    "指定18テストは正解適用後に通過。ただし同じコマンドが実行する"
                    "外部Databricks接続を要する2テストのsetupが失敗し、現行条件では不合格。"
                )
            elif task.startswith("tox-dev__"):
                assert "PluginValidationError" in row["gold"]["stderr_tail"]
                assert "Argument(s) {'path'}" in row["gold"]["stderr_tail"]
                reason = "pytestのhook定義と課題のconftest.pyが非互換で、テスト開始前に失敗。"
            elif task.startswith("qiskit__"):
                stdout = Path(row["files"][f"{task}/gold/stdout.txt"]["path"]).read_text()
                assert "module 'numpy' has no attribute 'product'" in stdout
                reason = (
                    "コンパイル済みモジュール欠損は解消してテスト実行に到達。"
                    "正解適用後もnumpy.productの欠損で1テスト失敗し、現行条件では不合格。"
                )
            else:
                assert task == "meltano__sdk-1881" and row["environment_verified"]
                assert row["empty"]["fail_to_pass_all_failed"] and row["gold"]["resolved"]
                reason = "修正前の必要な失敗と正解適用後の全指定テスト成功を確認。"
            rows.append(
                {
                    "instance_id": task,
                    "environment_verified": row["environment_verified"],
                    "reason": reason,
                    "package_versions": versions,
                    "empty_test_counts": row["empty"]["test_counts"],
                    "gold_test_counts": row["gold"]["test_counts"],
                    "empty_returncode": row["empty"]["returncode"],
                    "gold_returncode": row["gold"]["returncode"],
                }
            )
        assessment = {
            "at": repair.now(),
            "kernel": evidence["remote"].get("kernel"),
            "version": 2,
            "remote": evidence["remote"],
            "diagnostic_evidence": str(evidence_path),
            "diagnostic_evidence_sha256": hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
            "manifest_sha256": evidence["manifest_sha256"],
            "summary_sha256": evidence["summary_sha256"],
            "task_count": 4,
            "environment_verified": 1,
            "tasks": rows,
            "installation_verified_combinations": 8,
            "additional_push_performed": False,
            "teacher_data_v3_still_blocked": True,
            "recurring_monitor": "PAUSED",
            "model_training_or_comparison": False,
            "next_action": (
                "依存バージョンの互換性と外部サービス必須テストの扱いを整理する。"
                "現行の合格条件を緩和せず、教師生成の全件再開は保留。"
            ),
        }
        job = json.loads(repair.STATE.read_text())["jobs"]["env_verify"]
        assessment["kernel"] = job["kernel"]
        output = ART / "env_verify_v2_assessment_20261020.json"
        execution.save(output, assessment)
        execution.event(
            "environment_repair_finished",
            kind="env_verify",
            kernel=job["kernel"],
            version=2,
            output=str(output),
            environment_verified=1,
            total_tasks=4,
        )
        execution.record(
            {
                "execution.stage": "environment_repair_finished",
                "execution.env_verify_v2_assessment_20261020": assessment,
            },
            status="debug_completed",
        )
        continuation.current_note(
            "検証用v2の完了と出力SHAを確認。4課題中1課題で環境検証が成立し、"
            "残る3課題は依存の互換性・外部サービス条件を整理する。教師生成は保留。"
        )
        assert all(path.read_bytes() == data for path, data in protected.items())
        print(json.dumps(assessment, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
