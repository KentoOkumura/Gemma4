"""Record a rejected CPU packaging run without inventing a submission ref."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
OUT = EXP / "artifacts/submission_v2"
capacity = json.loads((OUT / "cpu_capacity.json").read_text())
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
metrics["evidence"]["submission_v2_preparation"] = {
    "observed_at": capacity["observed_at"],
    "user_authorization": "提出してください",
    "evaluated_kernel_version": 13,
    "zip_audit": "artifacts/submission_v2/evaluated_zip_audit.json",
    "local_tests_passed": 165,
    "static_validation_passed": True,
    "local_notebook_smoke_passed": True,
    "package_validation_passed": True,
    "cpu_push_rejected": True,
    "cpu_push_error": "Maximum batch CPU session count of 5 reached.",
    "push_evidence": "artifacts/submission_v2/push.log",
    "capacity_evidence": "artifacts/submission_v2/cpu_capacity.json",
    "submission_attempted": False,
    "submission_ref": None,
}
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")

anchor = "2026-10-24-提出準備とcpu同時実行上限"
path = EXP / "README.md"
lines = path.read_text().splitlines()
for i, line in enumerate(lines):
    if line.startswith("- 次: "):
        lines[i] = (
            f"- 次: [提出準備とCPU同時実行上限](result.md#{anchor})を参照し、"
            "提出用Notebookの実行資源を決めて公式提出へ進む。"
            "進捗は[現在の作業](SESSION_NOTES.md#現在の作業)。採否・実験完了は別途ユーザーが判断する。"
        )
    if line.startswith("- 過去の公式提出用ZIPの保存:"):
        lines[i] = (
            "- 公式提出用ZIPの保存: [submission.ipynb]"
            "(exp004_budget_control_local_edit_submission.ipynb)。"
            "現在のconfigに固定した評価済み文字列形式のZIPをそのまま出力する。"
        )
path.write_text("\n".join(lines) + "\n")

path = EXP / "result.md"
text = path.read_text()
text = text.replace(
    "最新の提出結果は旧構成の[公式採点の失敗](#2026-10-22-公式採点の失敗)",
    f"現行構成は[提出準備中](#{anchor})。旧構成の提出結果は"
    "[公式採点の失敗](#2026-10-22-公式採点の失敗)",
)
section = """## 2026-10-24: 提出準備とCPU同時実行上限

「提出してください」の承認に従い、version 13の評価済みZIPを取得して全8ファイルと公式compile成功を照合した。165テスト、静的検証、ローカルNotebook実行は通過し、提出用packageも検証済み。推論sourceとagentは変更していない。

CPU提出Notebookのpushは`Maximum batch CPU session count of 5 reached.`で拒否された。exp005のteacher worker 001〜005はすべてRUNNING。公式submissionコマンドは未実行で、新しい提出refはない。既存セッションを停止せず、GPU枠を使うかCPUの空きを待つかをユーザーへ確認した。正の証拠は`metrics.json.evidence.submission_v2_preparation`、[APIの状態](artifacts/submission_v2/cpu_capacity.json)、[push応答](artifacts/submission_v2/push.log)。

"""
marker = "## 2026-10-24: 文字列形式の実行終了と全129課題比較"
assert "## 2026-10-24: 提出準備とCPU同時実行上限" not in text
path.write_text(text.replace(marker, section + marker, 1))

path = EXP / "SESSION_NOTES.md"
text = path.read_text()
current = (
    f"- 2026-10-24、提出の明示承認後、[提出準備とCPU同時実行上限](result.md#{anchor})を記録。"
    "ローカル検証は通過したが、CPU枠5件の使用中により提出Notebookの起動を拒否された。"
    "公式提出は未実行。GPU利用かCPU空き待ちかの回答待ち。以下は当時の履歴。\n\n"
)
text = text.replace("## 現在の作業\n\n", "## 現在の作業\n\n" + current, 1)
start = text.index("## 次のアクション\n\n")
end = text.index("\n### ", start)
text = text[:start] + (
    "## 次のアクション\n\n"
    f"1. [提出用Notebookの実行資源](result.md#{anchor})を決め、Kaggle出力の照合後に公式提出する。\n"
    "2. [現行構成と既存exp001の比較](result.md#2026-10-24-文字列形式の実行終了と全129課題比較)"
    "と公式結果をもとに、採否・実験完了をユーザーが判断する。\n"
) + text[end:]
text += f"""
### 2026-10-24: 公式提出準備とCPU枠の不足

- ユーザーの明示依頼「提出してください」を受領。version 13のZIPと評価manifest・公式compile証拠を照合し、旧評価configを`artifacts/submission_v2/evaluation_config_before_submission.yaml`へ保持した。
- `make check-exp test-exp validate-exp EXP={EXP.name}`が通過（165 passed）。`make execute-notebook-local EXP={EXP.name} NOTEBOOK=submission EXTRA_ARGS='--allow-local'`、`make submit-check EXP={EXP.name} SUBMISSION=experiments/{EXP.name}/assets/submission_v13.zip`も通過した。
- CPU・internet無効で`make prepare-kaggle-notebooks EXP={EXP.name} EXTRA_ARGS='--notebook submission --no-src --run-on-push'`を実施。`make push-kaggle-notebook EXP={EXP.name} NOTEBOOK=submission`のAPI応答は`Maximum batch CPU session count of 5 reached.`。CLI自体のexit codeは0だったが、本文から起動失敗と判断した。
- `{capacity['observed_at']}`、exp005のteacher worker 001〜005が全てRUNNINGとAPIで確認。既存提出kernelは旧実行のCOMPLETEであり、今回の成功とは扱わない。GPU quotaは42.32h。既存実行を停止せず、CPU待ちかGPUでの提出準備かをユーザーへ確認した。公式submissionは未実行で、新規refは発行されていない。
"""
path.write_text(text)
print("Recorded rejected CPU push; no submission attempted")
