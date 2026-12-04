"""Record observed environment failures without judging the unrun model comparison."""

import json
import re
import sys
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution

with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    report_path = execution.ARTIFACTS / "data_v3_task_result_review_20261020.json"
    report = json.loads(report_path.read_text())
    observation = json.loads(
        (execution.ARTIFACTS / "data_v3_retry_observation_20261020.json").read_text()
    )
    assert observation["observation"]["latest_version"] == 3
    counts = report["outcome_counts"]
    assert report["completed_task_checks"] == 55
    assert counts["verified"] == 8
    report.update({
        "remote_observation": observation["observation"],
        "remote_checked_at": observation["at"],
        "limitations": [
            "Partial ordered sample; not the final environment acceptance rate",
            "verified omits teacher_error and is not a teacher-example success count",
            "Running session has no published audit or installation files yet",
            "ensurepip warning precedes an explicit offline pip bootstrap; not sufficient to explain failures",
            "5219 dependency receipts include ready=false results; saved count is not successful environment count",
        ],
        "recommended_next": (
            "Inspect task installation.json, empty/gold stdout and stderr, audit.json, "
            "and dependency receipt ready/reason before changing dependency pins or eligibility criteria"
        ),
        "kaggle_jobs_changed": False,
        "recurring_monitor": "PAUSED",
    })
    execution.save(report_path, report)
    execution.record({
        "execution.data_preparation_progress": {
            "version": 3,
            "checked_at": report["checked_at"],
            "remote_status": observation["observation"]["version_status"]["status"],
            "processed_issues_observed": 55,
            "environment_verified_observed": 8,
            "environment_failures_observed": 47,
            "outcome_counts": counts,
            "teacher_examples_observed": None,
            "compute_progress_confirmed": True,
            "evidence": str(report_path),
        },
        "execution.jobs.data.3.processed_issues_observed": 55,
    })
    current = (
        "- data v3は課題検証へ進んだ。取得ログの最初55件は環境検証通過8件、"
        "インストール失敗24件、空・正解パッチ検証失敗15件、その他8件。"
        "verifiedは教師生成成功を保証せず、教師件数は未確認。"
        "RUNNINGで公開出力はまだないため、保存後に課題別のinstallation・テスト・auditを確認する。"
        "定期監視はPAUSED。[課題別結果の確認](artifacts/data_v3_task_result_review_20261020.json)を参照。"
    )
    notes_path = EXP / "SESSION_NOTES.md"
    notes = re.sub(
        r"(## 現在の作業\n\n).*?(?=\n## )",
        lambda match: match.group(1) + current + "\n",
        notes_path.read_text(), count=1, flags=re.S,
    )
    entry = (
        "### 2026-10-20 data v3の課題別検証結果の確認\n\n"
        "- 17:49〜17:51 JST、ユーザーの結果への懸念を受けて最新v3を照会。RUNNINGで、"
        "前回の無出力区間を越え、課題別の処理件数を確認した。55課題のうち環境検証通過8件、"
        "依存インストール失敗24件、空・正解パッチ検証失敗15件、snapshot欠損2件、"
        "snapshot復元拒否4件、license欠損1件、JUnitの識別子重複1件。\n"
        "- ensurepip/pipの警告は通過課題にも出ている。コードはこの後に保存済みpip wheelから"
        "導入するため、警告を全失敗の原因とは断定しない。詳細なinstall stderr・empty/goldの"
        "結果は課題別出力で確認する必要があり、現在は公開出力なし。\n"
        "- verifiedは環境検証通過を意味するが、teacher_errorや空の教師も同じ表示になり得る。"
        "8件を教師生成成功数やモデル解決数として扱わない。依存準備5,219件も失敗receiptを含む"
        "処理・保存件数であり、全課題の環境構築成功を意味しない。\n"
        "- 実験の採否・モデル性能は未評価。既存ジョブのcancel・追加push・定期監視再開は行っていない。"
        "正本: [課題別結果の確認](artifacts/data_v3_task_result_review_20261020.json)。\n\n"
    )
    assert "### 2026-10-20 data v3の課題別検証結果の確認" not in notes
    notes = notes.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1)
    notes = notes.replace(
        "- data v3の課題別検証と教師生成件数・保存出力を確認する。"
        "[再実行証拠](artifacts/data_v3_retry_20261020.json)を参照する。",
        "- data v3の出力公開後、課題別のinstallation・空/正解パッチ検証・teacher_errorを照合する。"
        "[課題別結果の確認](artifacts/data_v3_task_result_review_20261020.json)を参照する。",
        1,
    )
    notes_path.write_text(notes)
    readme = EXP / "README.md"
    readme.write_text(re.sub(
        r"^- 次:.*$",
        "- 次: data v3の保存出力から環境失敗の原因と実際の教師件数を確認する。"
        "定期監視はPAUSED。[実行記録](SESSION_NOTES.md)を参照する。",
        readme.read_text(), count=1, flags=re.M,
    ))
    result = EXP / "result.md"
    result.write_text(result.read_text().replace(
        "## 実行証拠\n\n",
        "## 実行証拠\n\n- 17:51 JST時点のdata v3ログでは課題検証が進み、最初55件のうち"
        "環境検証通過8件、失敗47件を確認した。verified表示には教師生成失敗が隠れ得るため、"
        "教師件数は未確定。環境復元の成立率の問題であり、未実施の追加学習効果は評価できない。"
        "[課題別結果の確認](artifacts/data_v3_task_result_review_20261020.json)を参照する。\n\n",
        1,
    ))
    print(json.dumps({"evidence": str(report_path), "processed": 55, "verified": 8}, indent=2))
