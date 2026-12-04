"""Record verified consolidation and the current teacher failure without restarting it."""

import json
import re
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution
from consolidate_dependencies import verify_group

with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    path = execution.ARTIFACTS / "data_v1_failure_20261020.json"
    assert not path.exists(), "Failure already recorded"
    metrics = json.loads((EXP / "metrics.json").read_text())
    current = metrics["evidence"]["execution"]
    assert not Path(f"/proc/{current['runner']['process_id']}").exists()
    state_path = execution.ARTIFACTS / "teacher_preparation_state.json"
    state = json.loads(state_path.read_text())
    remote_path = execution.ARTIFACTS / "data_v1_failure_remote_20261020.json"
    remote = json.loads(remote_path.read_text())["observations"][0]
    assert remote["version_status"]["status"] == "ERROR"
    assert remote["matches_latest_version"] and remote["version"] == 1
    value = execution.config()
    plan = value["external_data"]["dependency_consolidation"]
    groups = []
    for group in plan["groups"]:
        job = state["jobs"][group["kind"]]
        assert job["phase"] == "verified"
        sha = verify_group(plan, group, Path(job["output"]) / "artifacts/checkpoint")
        assert sha == job["manifest_sha256"]
        groups.append({"kind": group["kind"], "version": job["version"], "manifest_sha256": sha})
    job = current["jobs"]["data"]["1"]
    observed = json.loads(
        (execution.ARTIFACTS / "kaggle_metadata/data-v1/kernel-metadata.json").read_text()
    )
    assert execution.metadata_mismatches(job["metadata"], observed) == []
    log = execution.ARTIFACTS / "kaggle_data_v1.log"
    shutil.copyfile("/tmp/exp005-data-current.log", log)
    assert "Original official wheel content changed or missing: vllm-" in log.read_text()
    report = {
        "at": datetime.now(UTC).isoformat(),
        "data": {"kernel": job["kernel"], "version": 1, "remote_status": "ERROR",
                 "failed_before": "external_input_view; task replay and teacher generation"},
        "failure": "Pinned original vLLM wheel failed SHA verification",
        "controller_failure": current["stop_reason"],
        "metadata_difference": "Framework segment transformers versus Transformers only",
        "consolidation": {"groups": groups, "parts": len(plan["source_parts"]),
                          "processed_issues": plan["processed_issues"],
                          "plan_sha256": plan["plan_sha256"], "all_files_verified": True},
        "remote_evidence": str(remote_path), "log": str(log),
        "retry": "Additional data push requires new user approval; no retry performed",
        "recurring_monitor": "PAUSED",
    }
    execution.save(path, report)
    state["data"] = {**job, "phase": "failed", "remote_status": "ERROR", "failure_evidence": str(path)}
    state["phase"] = "awaiting_data_retry_approval"
    execution.save(state_path, state)
    execution.record({
        "execution.jobs.data.1.outcome": "failed",
        "execution.jobs.data.1.failure_evidence": str(path),
        "execution.data_v1_failure_20261020": report,
        "execution.stop_reason": report["failure"],
        "execution.runner.state": "awaiting_data_retry_approval",
    }, status="failed")
    notes_path = EXP / "SESSION_NOTES.md"
    text = notes_path.read_text()
    current_text = (
        "- 入力統合31本は全件保存検証済み。教師生成data v1は固定vLLM wheelのSHA不一致で"
        "課題処理前に失敗した。固定版をKaggle上で復元し、dataの追加pushは新しい承認を待つ。"
        "[失敗証拠](artifacts/data_v1_failure_20261020.json)とmetricsを参照。定期監視はPAUSED。\n"
    )
    text = re.sub(r"(## 現在の作業\n\n).*?(?=\n## )", r"\g<1>" + current_text,
                  text, count=1, flags=re.S)
    entry = (
        "### 2026-10-20 教師生成v1の失敗と固定wheelの復元\n\n"
        "- 全31本・元128partのmanifestと保存検証を再照合し、5,219課題の入力統合成立を確認した。"
        "引き継ぎ805件は一度だけ含む。教師生成data v1が起動された後、13:56:19 JSTに"
        "model_sourcesのframework表記差でローカル継続処理が停止した。モデル名・版は一致し、"
        "framework部分だけ大文字小文字を正規化する修正を加えた。\n"
        "- 14:15:53 JSTのversion指定APIでdata v1のERRORを確認。ログではinstall_offline_wheelsが"
        "vLLMのSHA不一致を検知し、教師の生成前に停止していた。現在の公式Datasetとv29では"
        "同名wheelのサイズも異なる。固定SHA・版は変更せず、Kaggle内で元の41wheelを復元する。\n"
        "- 既存の31本を再実行せず、data v1の失敗を明示的に保存した。再開時に失敗済みdataを"
        "起動成功として扱わない停止条件を追加。dataの追加pushは未承認として保留する。\n"
        "- 正本: [失敗証拠](artifacts/data_v1_failure_20261020.json)、"
        "[version指定API](artifacts/data_v1_failure_remote_20261020.json)、"
        "[data v1ログ](artifacts/kaggle_data_v1.log)。\n\n"
    )
    notes_path.write_text(text.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1))
    readme = EXP / "README.md"
    readme.write_text(re.sub(
        r"^- 次:.*$", "- 次: 固定wheelの復元・検証後、教師生成data v2の再実行承認を確認する。"
        "[実行記録](SESSION_NOTES.md)を参照する。", readme.read_text(), count=1, flags=re.M
    ))
    print({"evidence": str(path), "verified_groups": len(groups)})
