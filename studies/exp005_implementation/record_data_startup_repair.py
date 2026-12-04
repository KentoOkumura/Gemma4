"""Record a concrete, validated data retry package; do not authorize or start it."""

import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution

with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    value = execution.config()
    fixed = json.loads(
        (execution.ARTIFACTS / "official_wheel_preservation_verified_20261020.json").read_text()
    )
    metadata = json.loads((EXP / "kaggle/data/kernel-metadata.json").read_text())
    assert fixed["verification"]["verified_files"] == 41
    assert fixed["verification"]["all_files_verified"] is True
    assert value["runtime"]["wheelhouse_dir"] == fixed["wheelhouse_dir"]
    assert fixed["kernel"] in metadata["kernel_sources"]
    assert len(metadata["kernel_sources"]) == len(set(metadata["kernel_sources"])) == 32
    assert not metadata["enable_gpu"] and not metadata["enable_internet"]
    inputs = sum(len(metadata[key]) for key in (
        "kernel_sources", "dataset_sources", "model_sources", "competition_sources"
    ))
    assert inputs == 38
    logs = {
        "check_exp": Path("/tmp/exp005-data-startup-check.log").read_text(),
        "targeted_tests": Path("/tmp/exp005-data-startup-tests.log").read_text(),
        "failed_teacher_guard_tests": Path("/tmp/exp005-data-failure-guard-tests.log").read_text(),
        "reattach_regression": Path("/tmp/exp005-data-reattach-tests.log").read_text(),
        "package_validation": Path("/tmp/exp005-data-v2-metadata-check.log").read_text(),
    }
    for key, marker in (
        ("check_exp", "All checks passed"),
        ("targeted_tests", "21 passed"),
        ("failed_teacher_guard_tests", "2 passed"),
        ("reattach_regression", "1 passed"),
        ("package_validation", "Kaggle metadata is push-ready"),
    ):
        assert marker in logs[key], key
    for key, text in logs.items():
        (execution.ARTIFACTS / f"data_startup_repair_{key}.log").write_text(text)
    sources = [
        "run_execution.py", "run_teacher_preparation.py", "consolidate_dependencies.py",
        "exp005_external_rebench_edit_sft_official_wheels.py",
    ]
    evidence = {
        "at": datetime.now(UTC).isoformat(),
        "failure_evidence": "artifacts/data_v1_failure_20261020.json",
        "preservation_evidence": "artifacts/official_wheel_preservation_verified_20261020.json",
        "preserved_manifest_sha256": fixed["manifest_sha256"],
        "source_sha256": {name: hashlib.sha256((EXP / name).read_bytes()).hexdigest()
                          for name in sources},
        "validation": {"check_exp": "passed", "targeted_tests": 21,
                       "failed_teacher_guard_tests": 2, "reattach_regression_rechecked": 1,
                       "package_validation": "passed"},
        "planned_data": {"kernel": metadata["id"], "next_version": 2, "input_count": inputs,
                         "enable_gpu": False, "enable_internet": False},
        "retry_authorized": False,
        "data_repush_performed": False,
        "recurring_monitor": "PAUSED",
    }
    destination = execution.ARTIFACTS / "data_startup_repair_20261020.json"
    execution.save(destination, evidence)
    execution.record({"execution.recovery_events.data_startup_20261020": evidence})
    notes = EXP / "SESSION_NOTES.md"
    text = notes.read_text()
    text = re.sub(
        r"(## 現在の作業\n\n).*?(?=\n## )",
        r"\g<1>- 入力統合31本と固定版公式wheelの保存検証が成立。data v1の環境不備を修復し、"
        "data v2の再実行packageを検査済み。追加pushはユーザー承認待ち。"
        "[修復証拠](artifacts/data_startup_repair_20261020.json)とmetricsを参照。"
        "定期監視はPAUSED。\n",
        text, count=1, flags=re.S,
    )
    addition = (
        "- 14:34:17 JST、固定版保存用official_wheels v1を初回push。存在確認のGetKernelは"
        "未作成slugにも403を返すため、既存dataへの認証成功と所有Notebook検索を照合してから"
        "初回pushを行った。最初の確認試行はpush前に終了し、Kaggleへのpushは1回だけ。\n"
        "- 14:35:53 JST、v1のCOMPLETEと公開manifestを照合。41ファイル・880,845,508 bytesの"
        "SHAが元の固定値に一致し、vLLMだけ公式v29から復元した。他40ファイルも照合して保存。"
        "wheel本体はKaggle上に保持し、ローカル取得はmanifest・verificationだけ。\n"
        "- data・inferenceのwheel参照先を保存済み出力へ接続し、dataは計38入力となる。"
        "31本の統合入力を再接続しても重複しないよう修正した。check-exp・関連21件・"
        "失敗済みdataの継続拒否2件が通過し、再接続の検査1件も修正後に再確認した。"
        "dataの実行package検査は通過。data v2のpushは新しい承認待ち。\n"
        "- 修復の正本: [修復証拠](artifacts/data_startup_repair_20261020.json)、"
        "[固定wheel保存検証](artifacts/official_wheel_preservation_verified_20261020.json)。\n"
    )
    marker = "### 2026-10-20 教師生成v1の失敗と固定wheelの復元\n\n"
    text = text.replace(marker, marker + addition + "\n", 1)
    notes.write_text(text)
    readme = EXP / "README.md"
    readme.write_text(re.sub(
        r"^- 次:.*$", "- 次: 検査済みの教師生成data v2を一度再実行する承認を確認する。"
        "[実行記録](SESSION_NOTES.md)を参照する。", readme.read_text(), count=1, flags=re.M
    ))
    print(json.dumps({"evidence": str(destination), "retry_authorized": False,
                      "inputs": inputs, "verified_wheels": 41}))
