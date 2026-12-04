"""Record the confirmed user cancellation and bounded diagnostic investigation."""

import hashlib
import json
import re
import sys
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution


def read(path):
    return json.loads(path.read_text())


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    artifacts = execution.ARTIFACTS
    report_path = artifacts / "data_v3_stop_investigation_20261020.json"
    assert not report_path.exists(), "Stop evidence already recorded"
    remote = read(artifacts / "data_v3_retry_observation_20261020.json")
    assert remote["observation"]["version"] == 3
    assert remote["observation"]["latest_version"] == 3
    assert remote["observation"]["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
    diagnostics = read(artifacts / "data_v3_stopped_diagnostic_review_20261020.json")
    build = read(artifacts / "data_v3_build_requirement_review_20261020.json")
    assert diagnostics["processed_observed"] == 204
    assert diagnostics["outcome_counts"]["verified"] == 24
    assert len(build["records"]) == 3
    assert all(
        not requirement["compatible_version_available"]
        for row in build["records"] for requirement in row["requirements"]
    )
    for row in diagnostics["records"]:
        directory = artifacts / "data_v3_stopped_diagnostics_20261020" / row["instance_id"]
        for name, expected in row["files"].items():
            assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == expected["sha256"]
    state_path = artifacts / "teacher_preparation_state.json"
    state = read(state_path)
    before = deepcopy(state)
    assert state["data"]["version"] == 3
    assert all(job["phase"] == "verified" for job in state["jobs"].values())
    local = read(artifacts / "data_v3_user_stop_local_20261020.json")
    assert not local["process_alive"] and not local["locks"]
    assert not Path(f"/proc/{local['runner']['process_id']}").exists()
    at = datetime.now(UTC).isoformat()
    report = {
        "at": at,
        "stop_confirmed_at": remote["at"],
        "reason": "User stopped data v3 to investigate environment failures and runtime concerns",
        "version": 3,
        "stop_confirmed": True,
        "remote_status": "CANCEL_ACKNOWLEDGED",
        "remote_observation": remote,
        "local_observation": local,
        "teacher_state_before": before,
        "execution_state_before": read(artifacts / "execution_state.json"),
        "diagnostic_evidence": str(artifacts / "data_v3_stopped_diagnostic_review_20261020.json"),
        "build_requirement_evidence": str(artifacts / "data_v3_build_requirement_review_20261020.json"),
        "processed_issues_observed": 204,
        "environment_verified_observed": 24,
        "environment_failures_observed": 180,
        "teacher_example_total": None,
        "verified_teacher_example_sample": {"instance_id": "tomwhite__cubed-211", "examples": 6},
        "findings": [
            "Three ready=true tasks lack their required build backends in saved offline wheels",
            "WTForms gold passes 262 tests, but empty patch fails collection and current selection rejects it",
            "Qiskit empty and gold both fail collection because a compiled stochastic_swap module is missing",
            "ready=false preparation reasons are not propagated before environment construction",
        ],
        "survey": "docs/surveys/exp005-data-v3-failures_20261020.md",
        "remote_cancel_performed_by_agent": False,
        "additional_push_performed": False,
        "recurring_monitor": "PAUSED",
        "model_training_or_comparison_performed": False,
    }
    execution.save(report_path, report)
    reason = "User stopped data v3; repair and explicit retry authorization required"
    state["phase"] = "user_stopped_pending_repair"
    state["at"] = at
    state["data"].update(
        phase="blocked",
        remote_status="CANCEL_ACKNOWLEDGED",
        stopped_at=remote["at"],
        block_reason=reason,
        stop_evidence=str(report_path),
    )
    assert state["jobs"] == before["jobs"]
    execution.save(state_path, state)
    observed = dict(report["execution_state_before"])
    observed.update(
        at=remote["at"],
        stage="user_stopped",
        process_alive=False,
        remote_status="CANCEL_ACKNOWLEDGED",
        stop_evidence=str(report_path),
    )
    execution.save(artifacts / "execution_state.json", observed)
    execution.record({
        "execution.data_stop_investigation_20261020": {
            key: report[key] for key in (
                "stop_confirmed_at", "version", "stop_confirmed", "remote_status",
                "diagnostic_evidence", "build_requirement_evidence", "survey",
                "additional_push_performed", "recurring_monitor",
            )
        } | {"evidence": str(report_path)},
        "execution.jobs.data.3.outcome": "cancelled",
        "execution.jobs.data.3.remote_status": "CANCEL_ACKNOWLEDGED",
        "execution.jobs.data.3.stop_evidence": str(report_path),
        "execution.jobs.data.3.processed_issues_observed": 204,
        "execution.teacher_preparation.data": state["data"],
        "execution.teacher_preparation.phase": state["phase"],
        "execution.runner.state": "user_stopped_pending_repair",
        "execution.runner.stop_reason": reason,
        "execution.stop_reason": reason,
        "execution.data_preparation_progress": {
            "version": 3,
            "checked_at": remote["at"],
            "remote_status": "CANCEL_ACKNOWLEDGED",
            "processed_issues_observed": 204,
            "environment_verified_observed": 24,
            "environment_failures_observed": 180,
            "teacher_examples_observed": None,
            "compute_progress_confirmed": False,
            "evidence": str(report_path),
        },
    }, status="failed")

    survey = "../../docs/surveys/exp005-data-v3-failures_20261020.md"
    notes_path = EXP / "SESSION_NOTES.md"
    notes = notes_path.read_text()
    current = (
        "- 2026-10-20 19:13 JST、data v3のユーザー停止をversion指定APIで確認。"
        "環境構築・検証の原因調査を実施し、再実行を保留した。定期監視はPAUSED。"
        f"[調査結果]({survey})と[停止証拠](artifacts/data_v3_stop_investigation_20261020.json)を参照。\n"
    )
    notes = re.sub(
        r"(## 現在の作業\n\n).*?(?=\n## )",
        lambda m: m.group(1) + current, notes, count=1, flags=re.S,
    )
    entry = (
        "### 2026-10-20 data v3のユーザー停止確認と診断出力の調査\n\n"
        "- ユーザーが時間上限への懸念から停止。19:09 JSTはCANCEL_REQUESTED、"
        "19:13 JSTはCANCEL_ACKNOWLEDGED。こちらからcancel・再pushは行っていない。\n"
        "- ログ上204件の結果を確認。環境通過24、install失敗78、空/正解検証失敗54、"
        "復元拒否21、snapshot欠損22、license欠損2、JUnit重複1、timeout2。"
        "全教師数は不明。代表7課題の診断を課題checkpointのSHAと照合した。\n"
        "- 準備成功だった3課題はhatchling・hatch-vcs・poetry-coreの保存漏れでビルド依存導入失敗。"
        "入力snapshotのSHAとpyproject.toml・保存wheelを照合。WTFormsは正解適用後262テスト通過、"
        "修正前の収集エラーで現行条件から除外。Qiskitは両方でコンパイル済みモジュールが欠損。\n"
        "- cubedでは教師6例と再生後テスト通過を確認。大きなWerkzeug教師出力は"
        "取得上限によりスキップし、全教師例数を推測しなかった。\n"
        "- controller PID14978は終了済みでOSロックなし。31件の統合済みjobを維持し、"
        "dataをblockedにして停止記録を保存。metrics.statusは実行中断としてfailed、"
        "採否判断は未変更。古いheartbeatは履歴として維持した。\n"
        f"- 確認済み結論: [調査レポート]({survey})。"
        "証拠: [停止と調査](artifacts/data_v3_stop_investigation_20261020.json)。\n\n"
    )
    assert entry.split("\n")[0] not in notes
    notes = notes.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1)
    notes = re.sub(
        r"(## 次のアクション\n\n).*",
        lambda m: m.group(1)
        + f"- [調査結果]({survey})に基づき、ビルド用依存の保存、準備失敗理由の引き継ぎ、"
        "コンパイル済みモジュールを含むテスト環境の再現を修復・検証する。\n"
        "- 修正前の収集エラーの扱いは契約への影響を整理して判断する。"
        "追加pushは新しい承認後。定期監視はPAUSEDを維持し、Gemmaの学習・比較は未実施。\n",
        notes, count=1, flags=re.S,
    )
    notes_path.write_text(notes)
    readme = EXP / "README.md"
    readme.write_text(re.sub(
        r"^- 次:.*$",
        f"- 次: [停止後の調査結果]({survey})に基づいて環境構築と検証を修復する。"
        "再実行は保留、定期監視はPAUSED。[実行記録](SESSION_NOTES.md)を参照する。",
        readme.read_text(), count=1, flags=re.M,
    ))
    result = EXP / "result.md"
    text = result.read_text().replace(
        "## 実行証拠\n\n",
        "## 実行証拠\n\n"
        "- 2026-10-20 19:13 JSTにdata v3のユーザー停止を確認。代表課題の診断から"
        "ビルド用依存の保存漏れ、テスト収集エラーでの除外、コンパイル済みモジュール欠損を確認。"
        f"[停止後の調査結果]({survey})を現時点の結論とする。"
        "以下のRUNNING・未取得の記述は各観測時点の履歴。Gemmaの学習・比較は未実施。\n\n",
        1,
    )
    text = re.sub(
        r"(## 次\n\n).*",
        lambda m: m.group(1)
        + f"[調査結果]({survey})と[次のアクション](SESSION_NOTES.md#次のアクション)"
        "に従って修復を検討する。再実行は保留、定期監視はPAUSED。\n",
        text, count=1, flags=re.S,
    )
    result.write_text(text)
    after = read(state_path)
    assert after["jobs"] == before["jobs"] and after["data"]["phase"] == "blocked"
    metrics = read(EXP / "metrics.json")
    assert metrics["evidence"]["execution"]["jobs"]["data"]["3"]["outcome"] == "cancelled"
    print(json.dumps({"evidence": str(report_path), "status": metrics["status"]}))
