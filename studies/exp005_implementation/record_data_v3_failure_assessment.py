"""Record investigation findings and a stop recommendation without cancelling."""

import json
import re
import sys
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution

with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    path = execution.ARTIFACTS / "data_v3_failure_assessment_20261020.json"
    report = json.loads(path.read_text())
    receipts_path = execution.ARTIFACTS / "data_v3_failure_receipt_review_20261020.json"
    receipts = json.loads(receipts_path.read_text())
    assert report["processed"] == 132 and report["outcome_counts"]["verified"] == 18
    assert len(receipts["records"]) == 9
    report["receipt_review"] = str(receipts_path)
    report["recommendation"] = "Pause full processing and investigate environment restoration failures"
    report["remote_cancel_performed"] = False
    report["stop_confirmed"] = False
    report["recurring_monitor"] = "PAUSED"
    report["findings"] = [
        {
            "type": "confirmed_saved_preparation_failure",
            "instance_id": "keras-team__keras-19955",
            "cause": "Wheel collection could not find torch==2.2.2+cpu",
        },
        {
            "type": "confirmed_saved_preparation_failure",
            "instance_id": "pandas-dev__pandas-59608",
            "cause": "Install command references missing requirements-dev.txt",
        },
        {
            "type": "confirmed_saved_preparation_failure",
            "instance_ids": ["azure__walinuxagent-970", "python-babel__babel-488"],
            "cause": "uv python install 3.7 failed before source archive preparation",
        },
        {
            "type": "confirmed_control_flow",
            "cause": "ready=false receipts are not checked before constructing the task environment; original preparation failures are not propagated",
        },
        {
            "type": "unresolved_current_install_failure",
            "instance_ids": [
                "databricks__dbt-databricks-935",
                "tox-dev__sphinx-autodoc-typehints-474",
                "meltano__sdk-1881",
            ],
            "cause": "Saved preparation ready=true; current installation stderr unavailable",
        },
    ]
    execution.save(path, report)
    execution.record({
        "execution.data_failure_assessment_20261020": {
            "evidence": str(path),
            "receipt_evidence": str(receipts_path),
            "verified_receipt_count": 9,
            "recommendation": report["recommendation"],
            "remote_cancel_performed": False,
            "stop_confirmed": False,
        },
        "execution.data_preparation_progress": {
            "version": 3,
            "checked_at": report["remote_observation"]["at"],
            "remote_status": "RUNNING",
            "processed_issues_observed": 132,
            "environment_verified_observed": 18,
            "environment_failures_observed": 114,
            "teacher_examples_observed": None,
            "compute_progress_confirmed": True,
            "evidence": str(path),
        },
        "execution.jobs.data.3.processed_issues_observed": 132,
    })
    current = (
        "- data v3の全件続行より環境失敗調査を優先し、ユーザー側での停止を推奨。"
        "18:25 JSTのAPIはRUNNINGで停止は未確認。132課題中18件が環境検証通過、教師件数は不明。"
        "保存済み準備記録9件をversion固定・manifest SHA照合で取得し、準備段階の失敗と"
        "準備成功後の今回の失敗が混在することを確認。定期監視はPAUSED。"
        "[調査証拠](artifacts/data_v3_failure_assessment_20261020.json)を参照。\n"
    )
    notes_path = EXP / "SESSION_NOTES.md"
    notes = re.sub(
        r"(## 現在の作業\n\n).*?(?=\n## )",
        lambda match: match.group(1) + current,
        notes_path.read_text(), count=1, flags=re.S,
    )
    entry = (
        "### 2026-10-20 data v3の停止判断と失敗原因調査\n\n"
        "- ユーザーから続行の意味を問われ、必要ならユーザー側で停止して調査する意向を受けた。"
        "18:25 JSTのversion指定APIはv3/RUNNING、公開出力0件。最新取得ログは132課題中"
        "環境通過18件、インストール失敗51件、空/正解パッチ検証失敗34件、その他29件。"
        "全件続行より原因調査を優先するよう推奨した。モデル性能・実験採否は未評価。\n"
        "- 保存済み004・005のv1から代表9課題のreceiptだけを取得し、現在の入力manifestの"
        "SHAと全件一致。Kerasはtorch==2.2.2+cpuのwheel取得失敗、pandasはrequirements-dev.txt"
        "欠損、azureとbabelはuvによるPython 3.7導入失敗、xknxはsnapshot復元拒否が既に記録されていた。"
        "ローカルの古いreceiptとsnapshotは現在のmanifestと一致せず、根拠に使わなかった。\n"
        "- ExternalEnvironmentはready=trueの保存場所だけを探し、見つからなければ入力先へ"
        "fallbackする。ready=falseの元理由を引き継がず環境構築を始めるため、準備失敗が"
        "今回のインストール失敗やsnapshot欠損として再発する。保存件数は構築成功数ではない。\n"
        "- databricks、sphinx-autodoc-typehints、meltanoの準備receiptはready=trueだが今回の"
        "インストールは失敗。今回のinstallation.jsonとstderrが未公開のため原因未確定。"
        "詳細出力を確保する前のキャンセルでは証拠が残らない可能性を説明した。"
        "取得可能なログと準備記録は保存済み。こちらからcancel・追加pushはしていない。\n"
        "- 正本: [失敗調査](artifacts/data_v3_failure_assessment_20261020.json)、"
        "[準備記録の照合](artifacts/data_v3_failure_receipt_review_20261020.json)。\n\n"
    )
    assert "### 2026-10-20 data v3の停止判断と失敗原因調査" not in notes
    notes = notes.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1)
    notes = re.sub(
        r"(## 次のアクション\n\n).*",
        lambda match: match.group(1)
        + "- data v3の停止・出力公開を確認し、取得可能な課題別installation・空/正解パッチの"
        "テスト・teacher_errorを照合する。準備失敗の引き継ぎと準備成功後のオフライン実行失敗を"
        "切り分ける。追加pushは新しい承認後に行う。\n"
        + "- 失敗原因を修復して教師の実生成数・分布・保存manifestを検証してから学習へ進む。"
        "定期監視はPAUSEDを維持する。\n",
        notes, count=1, flags=re.S,
    )
    notes_path.write_text(notes)
    readme = EXP / "README.md"
    readme.write_text(re.sub(
        r"^- 次:.*$",
        "- 次: data v3の停止状況と取得可能な出力を確認し、環境失敗の原因を調査する。"
        "定期監視はPAUSED。[実行記録](SESSION_NOTES.md)を参照する。",
        readme.read_text(), count=1, flags=re.M,
    ))
    result = EXP / "result.md"
    result.write_text(result.read_text().replace(
        "## 実行証拠\n\n",
        "## 実行証拠\n\n"
        "- 2026-10-20 18:25 JSTのdata v3は132課題中18件が環境検証通過。"
        "保存済み準備失敗が現在の処理へ理由付きで引き継がれていないことを確認し、"
        "全件続行より失敗調査を優先するよう推奨した。停止は未確認。"
        "準備成功後の失敗も混在し、現在の詳細stderrが必要。"
        "[失敗調査](artifacts/data_v3_failure_assessment_20261020.json)を参照する。\n\n",
        1,
    ))
    print(json.dumps({"evidence": str(path), "receipt_evidence": str(receipts_path)}))
