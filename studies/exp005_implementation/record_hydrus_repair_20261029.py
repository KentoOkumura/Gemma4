"""Record the exact audit and approved diagnostic versions without retrying them."""

# ruff: noqa: I001
import json
import re
import shutil
from pathlib import Path

import run_remaining_20261026 as run
from data_pipeline import digest, file_sha
from record_audits_20261026 import log_events

ART, EXP, execution = run.ART, run.EXP, run.execution


def load(name):
    return json.loads((ART / name).read_text())


def main():
    audit = load("corpus_verify_round6_run_20261029.json")
    diagnostic = load("hydrus_repair_v2_run_20261029.json")
    plan = load("corpus_verify_round6_plan_20261029.json")
    preparation = load("hydrus_repair_preparation_20261029.json")
    assert audit["version"] == 1 and diagnostic["version"] == 2
    assert audit["remote_metadata_verified"] and diagnostic["remote_metadata_verified"]
    for job in (audit, diagnostic):
        assert job["observation"]["matches_latest_version"]
        assert file_sha(EXP / f"{EXP.name}_{job['kind']}.py") == job["source_sha256"]
    prior = load("teacher_remaining_run_20261026.json")
    for kind, job in prior["jobs"].items():
        assert file_sha(EXP / f"{EXP.name}_{kind}.py") == job["source_sha256"]
        assert (
            file_sha(EXP / "kaggle" / kind / job["metadata"]["code_file"]) == job["package_sha256"]
        )
    validation = {}
    saved_logs = ART / "hydrus_repair_validation_20261029"
    saved_logs.mkdir(exist_ok=True)
    for name in ("check", "test", "validate"):
        original = Path(f"/tmp/exp005_{name}_hydrus_repair_20261029.log")
        target = saved_logs / f"{name}-exp.log"
        if original.exists():
            shutil.copyfile(original, target)
        text = target.read_text()
        assert "FAILED" not in text and "Traceback" not in text
        if name == "test":
            assert "495 passed" in text
        validation[name] = {"path": str(target), "sha256": file_sha(target)}
    audit_events = log_events(Path(audit["log"]["path"]))
    diagnostic_events = log_events(Path(diagnostic["log"]["path"]))
    verification = {
        "kernel": audit["kernel"],
        "version": 1,
        "status": audit["observation"]["version_status"],
        "observed_at_jst": audit["observed_at_jst"],
        "evidence": str(ART / "corpus_verify_round6_run_20261029.json"),
        "all_files_verified": False,
        "last_file_progress": next(
            (r for r in reversed(audit_events) if r["stage"] == "merge_verify_files"), None
        ),
        "finished_sources": [
            {k: v for k, v in r.items() if k != "task_ids"}
            for r in audit_events
            if r["stage"] == "generation_fully_verified"
        ],
    }
    if audit["phase"] == "complete":
        proof = audit["proof"]
        proof_path = (
            ART
            / "corpus_verify_round6_output_20261029/artifacts/output_verification/verification.json"
        )
        assert file_sha(proof_path) == audit["proof_sha256"]
        assert proof["all_files_verified"] and proof["plan_sha256"] == digest(plan)
        assert (
            proof["published_processed_issues"],
            proof["published_teacher_examples"],
            proof["remaining_issues"],
        ) == (4518, 1865, 701)
        assert (proof["new_processed_issues"], proof["new_teacher_examples"]) == (791, 316)
        assert proof["retained_processed_issues"] == 3727 and proof["unsaved_counts_excluded"]
        for spec, receipt in zip(plan["sources"], proof["source_receipts"], strict=True):
            assert all(
                receipt[k] == spec[k]
                for k in ("kernel", "version", "manifest_sha256", "task_ids", "teacher_examples")
            )
            assert receipt["all_files_verified"] and receipt["manifest_itself_verified"]
        verification.update(
            all_files_verified=True,
            proof_path=str(proof_path),
            proof_sha256=audit["proof_sha256"],
            **{
                k: v for k, v in proof.items() if k not in {"source_receipts", "all_files_verified"}
            },
        )
    timing_path = ART / "round5_004_cancellation_timing_20261029.json"
    timing = json.loads(timing_path.read_text())
    last = timing["events"][-1]
    assert json.loads(last["data"])["instance_id"] == "http-apis__hydrus-593"
    diag = {
        "kernel": diagnostic["kernel"],
        "version": 2,
        "status": diagnostic["observation"]["version_status"],
        "pushed_at_jst": diagnostic["pushed_at_jst"],
        "observed_at_jst": diagnostic["observed_at_jst"],
        "evidence": str(ART / "hydrus_repair_v2_run_20261029.json"),
        "startup_confirmed": bool(diagnostic_events),
        "last_stage": diagnostic_events[-1]["stage"] if diagnostic_events else None,
        "verified_task_inputs": [
            r for r in diagnostic_events if r["stage"] == "task_input_verification_complete"
        ],
        "test_results": [
            r for r in diagnostic_events if r["stage"] == "diagnostic_test_complete"
        ],
        "completed_tasks": [
            r["instance_id"] for r in diagnostic_events if r["stage"] == "diagnostic_task_complete"
        ],
        "proof_sha256": diagnostic.get("proof_sha256"),
        "results": diagnostic.get("proof", {}).get("tasks"),
        "further_retry_authorized": False,
    }
    current = {
        "at_jst": run.chain.now(),
        "verification": verification,
        "diagnostic": diag,
        "repair": {
            "policy": preparation["policy"],
            "all_original_definitions_unchanged": preparation["all_original_definitions_unchanged"],
            "preparation": str(ART / "hydrus_repair_preparation_20261029.json"),
            "test_exp_passed": 495,
            "validation": validation,
        },
        "cancelled_worker": {
            "kind": "data_round5_004",
            "version": 1,
            "status": timing["after"]["version_status"],
            "evidence": str(timing_path),
            "sha256": file_sha(timing_path),
            "last_event_elapsed_seconds": last["time"],
            "last_stage": "test_started:empty",
            "task": "http-apis__hydrus-593",
            "direct_cause": "unconfirmed",
            "published_files": 0,
            "unsaved_processed_issues_excluded": 146,
            "unsaved_teacher_examples_excluded": 47,
        },
        "teacher_sources_and_packages_unchanged": True,
        "teacher_retries_performed": 0,
        "automation_status": "PAUSED",
        "remaining_issues": 701,
    }
    destination = ART / "verification_and_hydrus_repair_20261029.json"
    execution.save(destination, current)
    execution.record(
        {
            "execution.corpus_parallel.latest_observation": str(destination),
            "execution.corpus_parallel.phase": (
                "round5_outputs_verified_hydrus_diagnostic_in_progress"
                if verification["all_files_verified"] and diagnostic["phase"] != "complete"
                else "round5_verification_and_hydrus_diagnostic"
            ),
            "execution.corpus_parallel.new_output_files_all_reverified": verification[
                "all_files_verified"
            ],
            "execution.corpus_parallel.output_verification_20261029": verification,
            "execution.hydrus_repair_20261029": {
                k: v for k, v in current.items() if k not in {"verification", "cancelled_worker"}
            },
        },
        status="running",
    )
    message = (
        f"新3本の全{verification['verified_files']}ファイルとmanifestをKaggle上で検証。"
        "累計4518/5219課題・教師1865例、残り701課題。"
        if verification["all_files_verified"]
        else "新3本の全ファイル検証v1をKaggleで実行中。公開保存分4518/5219課題・教師1865例、"
        "残り701課題。全ファイル検証済みの累計への反映は検証結果待ち。"
    )
    message += (
        "HydrusのW3C語彙ファイルをSHA固定してオフラインで供給する修正を実装。"
        "元テストと合格条件を維持し、check-exp・495件のtest-exp・validate-expが通過。"
        "明示承認された診断v2を1回開始し、送信metadataを照合。"
        f"最新状態は{diag['status']['status']}。"
        + (
            f"最新工程は{diag['last_stage']}。"
            if diag["startup_confirmed"]
            else "起動ログ未確認で、課題処理の開始は未確定。"
        )
        + "004 v1は取消・公開出力なし。最終ログは経過27176秒のHydrus593 empty test_started。"
        "取消の直接原因は未確定で、未保存146課題・47例は加算しない。"
        "教師workerの再実行・cancelなし、定期監視PAUSED。"
    )
    link = "[保存検証とHydrus修復](artifacts/verification_and_hydrus_repair_20261029.json)"
    next_action = (
        "診断v2の3課題の空パッチ・正解パッチの結果と資源記録を照合し、"
        "004の取消原因と未処理701課題の再開条件を整理する。"
        + ("" if verification["all_files_verified"] else "新3本の全ファイル検証結果も確認する。")
        + "追加retryはユーザー承認に従う。定期監視PAUSED。 "
        + link
    )
    for name, header, history in (
        ("SESSION_NOTES.md", "次のアクション", "コマンドログ"),
        ("result.md", "次", "実行証拠"),
    ):
        target = EXP / name
        text = target.read_text()
        if name == "SESSION_NOTES.md":
            text = re.sub(
                r"(## 現在の作業\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + current["at_jst"] + " " + message + " " + link + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {header}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + next_action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        text = text.replace(
            f"## {history}\n", f"## {history}\n\n- {current['at_jst']} {message} {link}\n", 1
        )
        target.write_text(text)
    readme = EXP / "README.md"
    readme.write_text(
        re.sub(r"^- 次:.*$", "- 次: " + next_action, readme.read_text(), count=1, flags=re.M)
    )
    print(
        json.dumps(
            {
                "record": str(destination),
                "verification_complete": verification["all_files_verified"],
                "diagnostic": diag["status"],
                "last_stage": diag["last_stage"],
            }
        )
    )


if __name__ == "__main__":
    main()
