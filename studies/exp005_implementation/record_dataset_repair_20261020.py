"""Record the verified Dataset transport repair without resuming the controller."""

import json
import re
import shlex
import subprocess
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"


def main():
    verification = json.loads((ART / "dataset_registration_verification_20261020.json").read_text())
    assert verification["verified"] and verification["status"] == "ready" and verification["private"]
    assert verification["all_file_names_and_sizes_match"]
    assert verification["local_manifest_sha256"] == verification["remote_manifest_sha256"]
    first_path = ART / "dataset_registration_rest_repair_20261020.json"
    first = json.loads(first_path.read_text())
    assert first["exception_type"] == "AttributeError" and "http_status" not in first
    first.update(create_calls=0, request_sent=False,
                 correction="The initial counter was set before accessing the SDK session. That access raised AttributeError, before any REST create request was sent.")
    first_path.write_text(json.dumps(first, ensure_ascii=False, indent=2) + "\n")
    repair = {
        "recorded_at": datetime.now(UTC).isoformat(),
        "authorization": "登録方法の修復を行ってください。監視は止めていいです。",
        "outcome": "registration_repaired_and_verified",
        "transport": "Kaggle REST v1 datasets/create/new",
        "failure_scope": "SDK CreateDataset endpoint returned HTTP 200 with an empty body; the REST route accepted the same private Dataset and files. Server-side cause remains unknown.",
        "rest_create_requests": 1,
        "verification": verification,
        "artifacts": ["artifacts/dataset_registration_rest_repair2_20261020.json", "artifacts/dataset_registration_verification_20261020.json"],
        "validation": {"check_exp": "passed", "test_exp": "passed", "tests_passed": 13,
                       "tests_deselected": 113, "selection": "dataset or controller or large_cli_progress"},
        "automation": {"id": "gemma4-exp005", "status": "PAUSED"},
        "controller_resumed": False,
        "next_action": "Use the verified Dataset receipt when continuing teacher generation; periodic monitoring remains paused.",
        "source_reference": "https://github.com/Kaggle/kaggle-cli/blob/1.6.3/kaggle/api/kaggle_api.py",
    }
    (ART / "dataset_registration_repaired_20261020.json").write_text(json.dumps(repair, ensure_ascii=False, indent=2) + "\n")
    evidence = "execution.dataset_registration_repair_20261020=" + json.dumps(repair, ensure_ascii=False)
    subprocess.run(["make", "record-exp", "EXP=exp005_external_rebench_edit_sft", "STATUS=debug_completed",
                    "EXTRA_ARGS=" + shlex.join(["--evidence", evidence])], cwd=ROOT, check=True)
    current = "Dataset登録を修復し、private Dataset v1のreadyと保存内容の一致を確認した。定期監視はユーザー依頼によりPAUSED。継続処理は未再開。次は保存済みDatasetを使用して教師データ生成へ接続する。"
    notes = EXP / "SESSION_NOTES.md"
    text = re.sub(r"## 現在の作業\n.*?(?=\n## )", "## 現在の作業\n\n- " + current + "\n", notes.read_text(), count=1, flags=re.S)
    entry = (
        "### 2026-10-20 Dataset登録の修復\n\n"
        "- ユーザーの登録修復依頼により、定期監視`gemma4-exp005`をPAUSEDに更新し、設定ファイルでも確認した。\n"
        "- SDKの`CreateDataset`がHTTP 200・空応答となる経路を、公式旧CLIが使用するREST v1の`datasets/create/new`へ変更した。固定版CLIの認証・再開可能アップロードを再利用し、private・変換なし・既存のライセンス設定を維持した。\n"
        "- 最初の診断はSDK sessionの呼び出し形式を誤り、REST登録要求を送る前に終了した。形式を修正した試行では登録要求を1回送り、07:58:51 JSTにstatus Okと既定slugのURLを受領した。\n"
        "- 08:01 JSTの独立照会でv1のready・private、全262ファイルの名前とサイズ、remote/localのinput_manifest.json SHA一致を確認し、再開用receiptを保存した。各wheel本体の再ダウンロードは行っていない。\n"
        "- HTTP 200だけ、空応答、不正JSON、エラー応答を成功扱いしない実装にし、明示的な受付応答前にはreceiptを保存しない。check-expと、登録・停止記録・controller再開に絞ったtest-expの13件が通過した（113件は今回の変更対象外）。\n"
        "- 継続処理・教師生成・学習はこの修復では再開していない。終了済みworkerは再pushせず、5,219課題の保存済み出力を保持した。実験採否・完了の判断は未実施。\n"
        "- 実行コマンド: `uv run python studies/exp005_implementation/repair_dataset_registration_20261020.py`、`uv run python studies/exp005_implementation/verify_dataset_registration_20261020.py`（いずれもrepo指定の環境変数を使用）、`make check-exp EXP=exp005_external_rebench_edit_sft`、`PYTEST_ADDOPTS='-k \"dataset or controller or large_cli_progress\"' make test-exp EXP=exp005_external_rebench_edit_sft`。\n"
        "- 正本: metricsの`evidence.execution.dataset_registration_repair_20261020`と[修復証拠](artifacts/dataset_registration_repaired_20261020.json)。サーバー内部で空応答になった原因は未確定だが、登録経路の変更による復旧は実測済み。\n\n"
    )
    text = text.replace("## コマンドログ\n\n", "## コマンドログ\n\n" + entry, 1)
    text = text.replace("## 次のアクション\n", "## 次のアクション\n\n" + current + " [修復証拠](artifacts/dataset_registration_repaired_20261020.json)を参照する。以下は日付時点の履歴。\n", 1)
    notes.write_text(text)
    readme = EXP / "README.md"
    readme.write_text(re.sub(r"^- 次: .*", "- 次: " + current + " [実行記録](SESSION_NOTES.md#次のアクション)を参照する。", readme.read_text(), count=1, flags=re.M))
    result = EXP / "result.md"
    text = result.read_text().replace("## 実行証拠\n", "## 実行証拠\n\n- 2026-10-20に学習用Datasetの登録経路を修復し、private/readyとmanifestの一致を確認した。登録成功の実行証拠はmetricsの`evidence.execution.dataset_registration_repair_20261020`、実行履歴は[SESSION_NOTES.md](SESSION_NOTES.md)。教師生成・学習・比較の成立を意味するものではない。\n", 1)
    text = re.sub(r"## 次\n.*", "## 次\n\n[次のアクション](SESSION_NOTES.md#次のアクション)に従い、保存済みDatasetを教師生成へ接続する。定期監視は停止済みで、継続処理は未再開。\n", text, flags=re.S)
    result.write_text(text)
    print(json.dumps({"recorded": True, "dataset": verification["dataset"], "status": verification["status"], "automation": "PAUSED"}))


if __name__ == "__main__":
    main()
