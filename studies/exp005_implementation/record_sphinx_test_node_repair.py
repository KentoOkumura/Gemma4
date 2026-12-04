"""Record the verified name correction without changing any Kaggle job state."""

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import run_environment_repair as repair

EXP, ART = repair.EXP, repair.execution.ARTIFACTS
with repair.execution.execution_lock(ART / "execution.lock"):
    evidence_path = ART / "sphinx_test_node_reassessment_20261020.json"
    evidence = json.loads(evidence_path.read_text())
    for filename, digest in evidence["protected_file_sha256"].items():
        assert hashlib.sha256(Path(filename).read_bytes()).hexdigest() == digest
    for filename, digest in evidence["updated_source_sha256"].items():
        assert hashlib.sha256((EXP / filename).read_bytes()).hexdigest() == digest
    assert evidence["environment_verified_after_name_correction"]
    check = ART / "sphinx_node_mapping_check_20261020.log"
    tests = ART / "sphinx_node_mapping_tests_20261020.log"
    validate = ART / "sphinx_node_mapping_validate_20261020.log"
    assert "All checks passed!" in check.read_text()
    assert "files already formatted" in check.read_text()
    match = re.search(r"^(\d+) passed in [\d.]+s$", tests.read_text(), re.M)
    assert match and "FAILED" not in tests.read_text()
    assert "experiment validation passed (strict)" in validate.read_text()
    at = datetime.now(ZoneInfo("Asia/Tokyo")).isoformat()
    record = {
        "at_jst": at,
        "artifact": str(evidence_path.relative_to(EXP)),
        "artifact_sha256": hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
        "operation": evidence["operation"],
        "instance_id": evidence["instance_id"],
        "kernel": evidence["test_node_mapping"]["evidence"]["kernel"],
        "version": 1,
        "manifest_sha256": evidence["test_node_mapping"]["evidence"]["manifest_sha256"],
        "source_contract_sha256": evidence["test_node_mapping"]["source_contract_sha256"],
        "corrected_source_names": 10,
        "required_exact_names_for_correction": 13,
        "fail_to_pass_count": 1,
        "pass_to_pass_count": 82,
        "environment_verified_after_name_correction": True,
        "results": {
            phase: {
                key: result[key] for key in (
                    "returncode", "resolved", "fail_to_pass_all_failed",
                    "required_test_counts", "full_command_junit_counts",
                )
            } for phase, result in evidence["results"].items()
        },
        "validation": {
            "test_exp_passed": int(match.group(1)),
            "check_exp": "passed",
            "validate_exp": "passed",
            "logs": {
                str(path.relative_to(EXP)): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in (check, tests, validate)
            },
        },
        "additional_push_performed": False,
        "teacher_data_v3_still_blocked": True,
        "recurring_monitor": "PAUSED",
    }
    repair.execution.record({"execution.sphinx_test_node_reassessment_20261020": record})
    notes = EXP / "SESSION_NOTES.md"
    event = (
        f"### {at[:16]} JST: Sphinxのテスト名照合修正\n\n"
        "- ユーザーの修正依頼に従い、元データで空白前までに切れた10個の指定名を、"
        "固定コミットの13個の完全な名前へ対応させた。2件・3件に分かれる対応も全件必須。"
        "課題ID・base commit・test patch・元コマンド・元必須一覧のSHAへ固定し、"
        "別の課題や契約へ流用しない。FAIL_TO_PASSは変更しない。\n"
        "- 保存済みv1のmanifestと診断ファイルSHAを再照合し、"
        "実行時と同じ判定関数でローカル再判定した。修正前は必須1失敗・82成功、"
        "正解適用後は必須83成功、全体154成功・終了コード0で環境検証が成立した。"
        "元の未通過記録とKaggle出力は保持し、新しいKaggle実行とは扱わない。\n"
        "- data・inference・env_compat_verifyの照合関数とNotebookを同期。"
        "次回ソースSHAだけ更新し、完了済み準備計画・manifest・旧worker・dataのstateを保持した。"
        "欠落・失敗・error・skip、部分一致、複数候補の一部欠損、契約変更の拒否を検査した。\n"
        f"- check-exp・test-exp（{match.group(1)}件）・validate-exp通過。"
        "[テスト記録](artifacts/sphinx_node_mapping_tests_20261020.log)。"
        "追加push・保留解除・教師生成・定期監視再開は行っていない。\n"
        "- 次: 修復済み入力と設定を教師生成へ接続する準備。実験の採否・完了は未判断。\n"
        "- 証拠: [Sphinx再判定](artifacts/sphinx_test_node_reassessment_20261020.json)。\n\n"
    )
    notes.write_text(notes.read_text().replace("## コマンドログ\n\n", "## コマンドログ\n\n" + event, 1))
    print(json.dumps(record, ensure_ascii=False, indent=2))
