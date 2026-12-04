"""Record the approved local compatibility repair before dispatch."""

import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import run_environment_repair as repair

EXP, ART, execution = repair.EXP, repair.execution.ARTIFACTS, repair.execution

with execution.execution_lock(ART / "execution.lock"):
    config = execution.config()
    plan = config["external_data"]["environment_compatibility_repair"]
    tasks = json.loads((EXP / plan["tasks_path"]).read_text())
    sphinx = next(t for t in tasks if t["instance_id"].startswith("tox-dev__"))
    assert "-p no:cacheprovider" in sphinx["install_config"]["test_cmd"]
    assert "tests/conftest.py" not in sphinx["test_patch"]
    source_dir = EXP.parents[1] / "studies/exp005_implementation/compatibility_sources"
    fixture = (source_dir / "sphinx_conftest.py").read_text()
    assert "pytestconfig.cache" in fixture and "Inventory(url=url)" in fixture
    assert "test_format_annotation(inv: Inventory" in (source_dir / "sphinx_test.py").read_text()
    local = json.loads((ART / "compatibility_preparation_local_20261020.json").read_text())
    at = datetime.now(ZoneInfo("Asia/Tokyo")).isoformat()
    evidence = {
        **local,
        "at_jst": at,
        "task_constraints": config["external_data"]["dependency_compatibility"],
        "exclusions": config["external_data"]["environment_exclusions"],
        "source_evidence": json.loads((source_dir / "sources.json").read_text()),
        "sphinx_observation": {
            "kind": "fixed_revision_source_inspection_not_new_kaggle_failure",
            "original_test_command": sphinx["install_config"]["test_cmd"],
            "test_patch_changes_conftest": False,
            "fixture_requires_pytest_cache": True,
            "fixture_requests_python_documentation_inventory_if_uncached": True,
        },
        "unresolved_decisions": plan["unresolved_decisions"],
        "sphinx_repair_authorization": "2026-10-20 user: Sphinxも修復する",
        "validation": {
            "check_exp": "passed",
            "test_exp": {"passed": 223},
            "validate_exp": "passed",
            "real_task_kaggle_verification": "not_run",
        },
        "teacher_data_v3_still_blocked": True,
        "recurring_monitor": "PAUSED",
    }
    output = ART / "compatibility_repair_20261020.json"
    execution.save(output, evidence)
    execution.record({"execution.compatibility_repair_20261020": evidence})
    current = (
        "課題別の依存バージョン制約とDatabricksの理由付き除外を実装した。"
        "承認されたSphinxのキャッシュ有効化・公式文書索引の事前保存も修復した。"
        "修正版2課題の準備・オフライン検証を各1回進める。教師生成はまだ保留。"
    )
    notes = EXP / "SESSION_NOTES.md"
    text = re.sub(
        r"(## 現在の作業\n\n).*?(?=\n## )",
        lambda match: (
            match.group(1)
            + "- "
            + current
            + " [修正証拠](artifacts/compatibility_repair_20261020.json)を参照する。\n"
        ),
        notes.read_text(),
        count=1,
        flags=re.S,
    )
    event = (
        f"### {at[:16]} JST: 互換性修正と外部接続条件の整理\n\n"
        "- pytest 8.4.2とNumPy 1.26.4を各対象のID・base commitに限定し、"
        "準備・wheel収集・オフライン導入の制約と実際の導入版を照合する実装を追加した。"
        "古いreceiptの流用を拒否する。\n"
        "- Databricksは元コマンドの接続要求により環境再現不可として除外。"
        "Meltanoの検証済み結果と元の4課題計画・stateを保持した。\n"
        "- Sphinxの固定コミットを読むと、テストfixtureがpytest cacheと外部の"
        "Python文書索引を必要とする一方、元コマンドはcacheproviderを無効化する。"
        "これは今回新しく実行して得たエラーではなく、ソースからの追加確認。"
        "ユーザーの「Sphinxも修復する」を受け、キャッシュ有効化と索引保存を実装した。"
        "元ソース・全テスト・合格条件を維持する。\n"
        "- check-exp・test-exp（223件）・validate-exp通過。この記録時点で"
        "Kaggleへの追加push、停止したdataの再開、定期監視の再開は行っていない。\n"
        "- 次: 今回の修復計画による2課題の準備とオフライン検証を各1回進める。"
        "実課題のKaggle検証成功後に教師生成への入力接続を進める。\n"
        "- 証拠: [互換性修正](artifacts/compatibility_repair_20261020.json)。\n\n"
    )
    text = text.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + event, 1)
    notes.write_text(text)
    readme = EXP / "README.md"
    readme.write_text(
        re.sub(
            r"^- 次:.*$",
            "- 次: " + current + " [実行記録](SESSION_NOTES.md)を参照する。",
            readme.read_text(),
            count=1,
            flags=re.M,
        )
    )
    result = EXP / "result.md"
    result_text = result.read_text()
    position = result_text.index("\n- ")
    result.write_text(
        result_text[:position] + "\n- 2026-10-20、互換性修正をローカル検査まで完了。"
        "Databricksの外部サービス条件は現契約での除外理由とし、成功済みMeltanoは保持する。"
        "Sphinxでは固定ソースからcacheprovider無効化とfixtureの要求の矛盾を確認し、"
        "ユーザー承認後にキャッシュ有効化と公式文書索引の保存を実装した。"
        "Kaggleでの改善成立は未検証。[修正証拠](artifacts/compatibility_repair_20261020.json)。\n"
        + result_text[position:]
    )
    print(json.dumps({"evidence": str(output), "at_jst": at, "kaggle_push_performed": False}))
