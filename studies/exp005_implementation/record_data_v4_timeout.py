"""Record confirmed runtime timeout; preserve outputs and prohibit automatic retry."""

import hashlib
import json
import re
from copy import deepcopy
from pathlib import Path

import run_environment_repair as repair

EXP, ART = repair.EXP, repair.execution.ARTIFACTS


def read(path):
    return json.loads(path.read_text())


with repair.execution.execution_lock(ART / "execution.lock"):
    target = ART / "data_v4_timeout_record_20261022.json"
    assert not target.exists(), "Timeout already recorded"
    assessment_path = ART / "data_v4_timeout_assessment_20261022.json"
    assessment = read(assessment_path)
    remote = assessment["remote"]
    assert remote["latest_version"] == remote["version"] == 4
    assert remote["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
    assert "exceeded the max allowed execution duration" in remote["version_status"]["failureMessage"]
    local = read(ART / "data_v4_end_local_20261022.json")
    assert not local["process_alive"] and not local["locks"]
    assert not Path(f"/proc/{local['runner']['process_id']}").exists()
    state_path = ART / "teacher_preparation_state.json"
    before = read(state_path)
    assert before["data"]["version"] == 4 and before["data"]["phase"] == "running"
    assert all(j["phase"] == "verified" for j in before["jobs"].values())
    times = read(ART / "data_v4_event_times_20261022.json")
    split = next(e for e in times["markers"] if "split_counts" in e["data"])
    verified = [e for e in times["markers"] if "teacher_repair_input_verified" in e["data"]]
    config = repair.execution.config()
    reserved = (4 * config["external_data"]["install_timeout_seconds"]
                + 3 * config["external_data"]["test_timeout_seconds"]
                + 60 * config["training"]["deadline_margin_minutes"])
    session = config["runtime"]["notebook_time_limit_hours"] * 3600
    assert max(e["time"] for e in verified) + session - reserved > session
    report = {
        "observed_at_jst": assessment["at_jst"], "version": 4,
        "outcome": "timed_out", "failure_message": remote["version_status"]["failureMessage"],
        "assessment": str(assessment_path),
        "assessment_sha256": hashlib.sha256(assessment_path.read_bytes()).hexdigest(),
        "event_times": str(ART / "data_v4_event_times_20261022.json"),
        "local_controller": local, "teacher_state_before": before,
        "processed_issues_observed": assessment["processed_issues_observed"],
        "expected_issues": assessment["expected_issues"],
        "environment_verified_observed": assessment["environment_verified_observed"],
        "teacher_issues_observed": assessment["teacher_issues_observed"],
        "teacher_examples_observed": assessment["teacher_examples_observed"],
        "timeout_diagnosis": {
            "notebook_limit_seconds": session, "reserved_issue_and_save_seconds": reserved,
            "latest_repair_input_verified_at_seconds": max(e["time"] for e in verified),
            "split_logged_at_seconds": split["time"],
            "last_event_at_seconds": times["last_event"]["time"],
            "cause": "DATA_STARTED is assigned after input preparation, excluding over two hours from the deadline guard",
        },
        "sphinx_diagnosis": "Verified inventory is symlinked into a temporary view; configure_test_command resolves it outside that view and rejects test_runtime_input_path_escapes",
        "resume_limitations": [
            "Top-level corpus input_manifest.json and diagnostics.json return 404",
            "Five sample checkpoint/audit pairs are SHA-verified; all partial outputs are not yet verified",
            "Source/config contract checks must be preserved when recovering outputs under corrected code",
        ],
        "additional_push_performed": False, "recurring_monitor": "PAUSED",
    }
    repair.execution.save(target, report)
    reason = "data v4 exceeded Kaggle execution duration; deadline/input-link repair and verified partial-output recovery required"
    state = deepcopy(before)
    state.update(phase="timed_out_pending_repair", at=assessment["at_jst"])
    state["data"].update(phase="blocked", remote_status="CANCEL_ACKNOWLEDGED", outcome="timed_out",
                         block_reason=reason, stop_evidence=str(target))
    assert state["jobs"] == before["jobs"]
    repair.execution.save(state_path, state)
    observed = read(ART / "execution_state.json")
    observed.update(at=assessment["at_jst"], kind="data", kernel=remote["kernel"], version=4,
                    stage="timed_out_pending_repair", remote_status="CANCEL_ACKNOWLEDGED",
                    process_alive=False, stop_evidence=str(target))
    repair.execution.save(ART / "execution_state.json", observed)
    repair.execution.record({
        "execution.data_v4_timeout_20261022": {k: v for k, v in report.items()
                                              if k not in {"teacher_state_before", "local_controller"}},
        "execution.jobs.data.4.outcome": "timed_out",
        "execution.jobs.data.4.remote_status": "CANCEL_ACKNOWLEDGED",
        "execution.jobs.data.4.failure_message": report["failure_message"],
        "execution.jobs.data.4.stop_evidence": str(target),
        "execution.teacher_preparation.data": state["data"],
        "execution.teacher_preparation.phase": state["phase"],
        "execution.stop_reason": reason,
        "execution.data_preparation_progress": {
            "version": 4, "checked_at": assessment["at_jst"], "remote_status": "CANCEL_ACKNOWLEDGED",
            "processed_issues_observed": report["processed_issues_observed"],
            "environment_verified_observed": report["environment_verified_observed"],
            "teacher_examples_observed": report["teacher_examples_observed"],
            "compute_progress_confirmed": False, "evidence": str(target),
        },
    }, status="failed")
    evidence_link = "[タイムアウト調査](artifacts/data_v4_timeout_record_20261022.json)"
    notes_path = EXP / "SESSION_NOTES.md"
    notes = notes_path.read_text()
    notes = re.sub(r"(## 現在の作業\n\n).*?(?=\n## )", lambda m: m[1] +
                   "- data v4はKaggleの最大実行時間超過で停止した。途中出力を保持し、再実行を保留。"
                   + evidence_link + "を参照。定期監視はPAUSED。\n", notes, count=1, flags=re.S)
    entry = (
        "### 2026-10-22 09:30 JST: data v4の時間上限到達と途中出力の確認\n\n"
        "- version指定APIでlatest v4・CANCEL_ACKNOWLEDGEDと最大実行時間超過のfailureMessageを確認。"
        "575/5,219課題の連続した結果ログがあり、環境検証通過69課題、教師例あり59課題・267例。"
        "267はログ上の合計で、教師ファイル全件の照合済み件数ではない。576件目のgoldテスト中のログが末尾。\n"
        "- 入力検証後の分割ログは開始から8,916秒、最後のログは43,158秒。"
        "時間計測が入力準備後に始まるため、準備に使った約2時間28分が途中保存の期限判定に含まれない。"
        "12時間上限より後に期限判定が成立する配置となっていた。\n"
        "- 全体のinput_manifest.jsonとdiagnostics.jsonは404。代表5課題のcheckpointとauditのSHA一致を確認。"
        "全途中出力の検証・集計復元は未実施。元出力を保持し、コード修正後の契約と安全な引き継ぎを確認する必要がある。\n"
        "- 修復入力2本の全ファイル検証ログは成立。Meltanoは教師3例、Qiskitは環境通過後に編集回数上限で教師0例。"
        "Sphinxはテスト前にtest_runtime_input_path_escapes。文書索引を一時viewへsymlinkした接続と、"
        "resolve後の範囲検査が衝突している。テスト名照合の失敗とは別問題。\n"
        "- 単発起動処理のPID不在・OSロック解放を再確認。31統合jobを維持しdata v4をblockedへ記録。"
        "再push・cancel・定期監視再開・学習開始は行っていない。\n"
        "- 証拠: " + evidence_link + "、[件数と保存出力](artifacts/data_v4_timeout_assessment_20261022.json)。\n\n"
    )
    notes = notes.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1)
    notes = re.sub(r"(## 次のアクション\n\n).*", lambda m: m[1] +
                   "- " + evidence_link + "に基づき、入力準備を含む期限管理とSphinx文書索引の接続を修正する。"
                   "途中checkpointをKaggle側で全ファイル検証し、元契約を保持して集計manifestと再開入力を復元する。\n"
                   "- 追加pushは別途承認後。定期監視はPAUSEDを維持する。実験の採否・完了は未判断。\n",
                   notes, count=1, flags=re.S)
    notes_path.write_text(notes)
    readme = EXP / "README.md"
    readme.write_text(re.sub(r"^- 次:.*$", "- 次: 教師生成が時間上限で停止した。" + evidence_link +
                            "に基づき、期限管理・Sphinx入力接続・途中成果の再開方法を修正する。追加実行は保留。",
                            readme.read_text(), count=1, flags=re.M))
    result = EXP / "result.md"
    result.write_text(result.read_text().replace("## 実行証拠\n\n", "## 実行証拠\n\n"
        "- 2026-10-22にdata v4の最大実行時間超過を確認。ログ上575課題を処理し、59課題から267教師例を生成したが、"
        "全体manifest作成前に停止した。入力準備を期限計測に含めない不備とSphinxの入力リンク不備が残る。"
        + evidence_link + "と[課題別件数](artifacts/data_v4_timeout_assessment_20261022.json)を参照。"
        "部分成果の完全性・全件教師生成・学習効果は未確認。\n\n", 1))
    print(json.dumps({"evidence": str(target), "phase": state["phase"], "retry_performed": False}))
