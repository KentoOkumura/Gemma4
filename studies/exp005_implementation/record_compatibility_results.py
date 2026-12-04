"""Record the completed run while preserving the original acceptance contract."""

import hashlib
import json
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import continue_environment_repair as continuation
import run_environment_repair as repair

continuation.configure_compatibility()
EXP, ART = repair.EXP, repair.execution.ARTIFACTS
with repair.execution.execution_lock(ART / "execution.lock"):
    evidence_path = ART / "env_compat_verify_v1_results_20261020.json"
    evidence = json.loads(evidence_path.read_text())
    assert all(row["status"]["status"] == "COMPLETE" for row in evidence["remote"].values())
    assert evidence["continuation"]["phase"] == "finished"
    assert not evidence["continuation"]["process_exists"]
    assert not evidence["continuation"]["os_lock_held"]
    protected = {
        path: path.read_bytes() for path in (
            repair.STATE, EXP / "config.yaml", ART / "teacher_preparation_state.json",
            ART / "dependency_parallel_state.json", ART / "environment_repair_run_20261020.json",
        )
    }
    state = json.loads(repair.STATE.read_text())
    prepared = state["jobs"]["env_compat_prepare"]
    prepare_root = Path(prepared["output"]) / "artifacts/environment_repair"
    proof = json.loads((prepare_root / "verification.json").read_text())
    manifest = json.loads((prepare_root / "input_manifest.json").read_text())
    assert proof["manifest_sha256"] == evidence["prepared_manifest_sha256"]
    assert proof["all_files_verified"] and proof["verified_files"] == len(manifest["files"])
    tasks = []
    mappings = []
    for row in evidence["records"]:
        for item in row["files"].values():
            assert hashlib.sha256(Path(item["path"]).read_bytes()).hexdigest() == item["sha256"]
        task = {
            "instance_id": row["instance_id"],
            "environment_verified": row["environment_verified"],
            **{phase: {
                key: row[phase][key] for key in (
                    "returncode", "required_test_counts", "full_command_junit_counts",
                    "package_versions", "missing_required_tests",
                )
            } | {"dataset_groups": {
                key: {"count": group["count"], "outcomes": group["outcomes"]}
                for key, group in row[phase]["dataset_test_groups"].items()
            }} for phase in ("empty", "gold")},
        }
        if row["instance_id"].startswith("tox-dev__"):
            assert row["empty"]["full_command_junit_counts"] == {"passed": 153, "failure": 1}
            assert row["gold"]["full_command_junit_counts"] == {"passed": 154}
            assert row["gold"]["returncode"] == 0
            assert len(row["gold"]["missing_required_tests"]) == 10
            assert row["empty"]["dataset_test_groups"]["FAIL_TO_PASS"]["outcomes"] == {"failure": 1}
            names_by_phase = {}
            for phase in ("empty", "gold"):
                xml = Path(row["files"][f"{row['instance_id']}/{phase}/junit.xml"]["path"])
                names_by_phase[phase] = [
                    case.get("file") + "::" + case.get("name")
                    for case in ET.parse(xml).iter("testcase")
                ]
            for short in row["gold"]["missing_required_tests"]:
                candidates = {
                    phase: [name for name in names if name.split(maxsplit=1)[0] == short]
                    for phase, names in names_by_phase.items()
                }
                mappings.append({"dataset_node": short, "candidates": candidates})
            task["interpretation"] = (
                "Dependency and offline fixture repairs reached full gold success. "
                "Ten truncated PASS_TO_PASS node IDs do not match exact JUnit IDs; "
                "acceptance remains false. Candidate mappings are diagnostic only."
            )
        else:
            assert row["environment_verified"]
            assert row["empty"]["dataset_test_groups"]["FAIL_TO_PASS"]["outcomes"] == {"failure": 3}
            assert row["gold"]["returncode"] == 0
            task["interpretation"] = "Qiskit required failures and full gold success verified offline."
        tasks.append(task)
    local = json.loads((ART / "compatibility_preparation_local_20261020.json").read_text())
    assert all(
        hashlib.sha256((ART / name).read_bytes()).hexdigest() == sha
        for name, sha in local["protected_state_sha256"].items()
    )
    at = datetime.now(ZoneInfo("Asia/Tokyo")).isoformat()
    assessment = {
        "at_jst": at,
        "source_evidence": str(evidence_path),
        "source_evidence_sha256": hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
        "remote": evidence["remote"],
        "manifest_sha256": evidence["manifest_sha256"],
        "prepared_manifest_sha256": evidence["prepared_manifest_sha256"],
        "prepared_files_verified": proof["verified_files"],
        "preparation_ready_tasks": manifest["ready_tasks"],
        "environment_verified_this_run": evidence["environment_verified"],
        "tasks": tasks,
        "sphinx_node_mapping_candidates": mappings,
        "sphinx_mapping_applied": False,
        "diagnostic_file_count": sum(len(row["files"]) for row in evidence["records"]),
        "diagnostic_file_bytes": sum(item["bytes"] for row in evidence["records"] for item in row["files"].values()),
        "continuation_finished": True,
        "teacher_data_v3_still_blocked": True,
        "additional_push_performed": False,
        "recurring_monitor": "PAUSED",
        "model_training_or_comparison": False,
        "next_action": "Resolve Sphinx source dataset test IDs against saved exact test results; retain acceptance until decided.",
    }
    target = ART / "env_compat_verify_v1_assessment_20261020.json"
    repair.execution.save(target, assessment)
    repair.execution.record({
        "execution.stage": "environment_compatibility_finished",
        "execution.env_compat_verify_v1_assessment_20261020": {
            key: value for key, value in assessment.items() if key != "sphinx_node_mapping_candidates"
        },
    }, status="debug_completed")
    message = (
        "修正版2工程の終了を確認。Qiskitは環境検証通過。Sphinxは正解適用後154テスト成功だが、"
        "元データの指定テスト名10件が途中で切れており照合が未成立。"
        "保存済み結果との対応を整理してから教師生成再開を判断する。"
    )
    continuation.current_note(message)
    notes = EXP / "SESSION_NOTES.md"
    event = (
        f"### {at[:16]} JST: 互換性修正版v1の完了確認\n\n"
        "- 準備用・検証用のlatest v1をversion指定APIでCOMPLETEと確認し、"
        "準備manifest・公開summaryのSHAを照合した。Kaggle側で全5,431ファイル検証済み。"
        "継続処理は22:36 JSTに結果保存後終了し、PID不在・OSロック解放を確認。\n"
        "- Qiskitは修正前に必要な3テストが失敗し、正解適用後は165成功・2 skip・終了コード0。"
        "指定164テストもすべて成功し、環境検証を通過した。\n"
        "- Sphinxは修正前153成功・1失敗、正解適用後154成功・終了コード0。"
        "pytestとキャッシュ・文書索引の修復は実テストで成立したが、元データの"
        "PASS_TO_PASSにある10個のテスト名が空白前で切れていてJUnitと完全一致しない。"
        "元の判定は未通過のまま保持し、対応候補を診断証拠へ保存した。\n"
        "- 小さな診断20ファイルをmanifest SHAと照合。"
        "教師生成再開・追加push・定期監視再開は行っていない。"
        "以前のMeltano通過、Databricksの理由付き除外を保持する。\n"
        "- 次: 元データのテスト名と保存済みJUnitの対応を確定する。"
        "学習・モデル比較の成果とは扱わず、実験の採否・完了も確定しない。\n"
        "- 証拠: [修正版v1の結果](artifacts/env_compat_verify_v1_assessment_20261020.json)。\n\n"
    )
    notes.write_text(notes.read_text().replace("## コマンドログ\n\n", "## コマンドログ\n\n" + event, 1))
    result = EXP / "result.md"
    result.write_text(result.read_text().replace(
        "## 実行証拠\n\n",
        "## 実行証拠\n\n- 2026-10-20 22:54 JST、互換性修正版の準備・検証v1の完了を確認。"
        "Qiskitは環境検証を通過し、Sphinxも正解適用後の全154テストが成功した。"
        "Sphinxの残件は元データの途中で切れた指定テスト名10件の照合であり、"
        "依存導入・テスト実行の失敗とは区別する。指定テスト欠損の扱いは緩めず、"
        "元の環境判定を未通過として保持。"
        "[修正版v1の結果](artifacts/env_compat_verify_v1_assessment_20261020.json)を参照する。\n\n",
        1,
    ))
    assert all(path.read_bytes() == data for path, data in protected.items())
    print(json.dumps({
        "assessment": str(target), "at_jst": at,
        "prepared_files_verified": proof["verified_files"],
        "sphinx_mapping_candidate_counts": [
            {key: len(value) for key, value in item["candidates"].items()} for item in mappings
        ],
        "diagnostic_file_count": assessment["diagnostic_file_count"],
        "diagnostic_file_bytes": assessment["diagnostic_file_bytes"],
    }))
