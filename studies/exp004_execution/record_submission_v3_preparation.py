"""Record the approved seven-minute packaging and pre-push resource choice."""

import json
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/submission_v3"
path = EXP / "metrics.json"
before = ROOT / "metrics_before_submission.json"
if not before.exists():
    before.write_bytes(path.read_bytes())
metrics = json.loads(path.read_text())
metrics["evidence"]["submission_v3_preparation"] = {
    "observed_at": datetime.now(UTC).isoformat(),
    "evaluated_zip_audit": "artifacts/submission_v3/evaluated_zip_audit.json",
    "evaluation_revision": "v8",
    "public_resolved": 43,
    "public_total": 129,
    "user_authorization": "7分設定で評価済みのZIPを使って公式提出してください。",
    "resource": "CPU", "enable_gpu": False, "enable_internet": False,
    "gpu_quota": "not applicable to CPU packaging",
    "submission_attempted": False,
    "periodic_monitoring_enabled": False,
}
path.write_text(json.dumps(metrics, indent=2, ensure_ascii=False) + "\n")
path = EXP / "README.md"
lines = path.read_text().splitlines()
for i, line in enumerate(lines):
    if line.startswith("- 次: "):
        lines[i] = (
            "- 次: 承認済みの[7分ZIPの公式提出]"
            "(requirements.md#2026-10-31承認-評価済み7分zipの公式提出)をCPU実行・出力照合後に進める。"
            "進捗は[現在の作業](SESSION_NOTES.md#現在の作業)を参照。採否・実験完了は未判断。"
        )
    if line.startswith("- 公式提出用ZIPの保存:"):
        lines[i] = (
            "- 公式提出用ZIPの保存: [submission.ipynb]"
            "(exp004_budget_control_local_edit_submission.ipynb)。"
            "現在のconfigに固定した[7分の評価済みZIP]"
            "(artifacts/submission_v3/evaluated_zip_audit.json)をCPUでそのまま出力する。"
        )
path.write_text("\n".join(lines) + "\n")
path = EXP / "SESSION_NOTES.md"
text = path.read_text()
current = (
    "- 2026-10-31、ユーザーの『7分設定で評価済みのZIPを使って公式提出してください。』に従い、"
    "[提出契約](requirements.md#2026-10-31承認-評価済み7分zipの公式提出)を追加。"
    "評価済みZIPを固定し、CPU・offline提出Notebookを検証する。生成条件・推論sourceは保持。"
    "次はKaggle実行後の完全一致照合と1回の公式提出。定期監視は追加しない。以下は当時の履歴。\n\n"
)
if current not in text:
    text = text.replace("## 現在の作業\n\n", "## 現在の作業\n\n" + current, 1)
    text += (
        f"\n### {datetime.now(UTC).isoformat()}: 7分ZIPの公式提出・実行前確認\n\n"
        "- CPU・GPU無効・TPU無効・internet無効、コンペ接続ありで提出Notebookだけを起動する。"
        "GPU quota取得はCPU処理のため不要。同時実行数はpush前gateとせず、上限拒否時に待機する。"
        "他の実行は停止しない。\n"
        "- 評価済みZIPは全8ファイル・公式compile成功・7分上限を照合。"
        "設定差分は提出ZIP参照とbootstrapだけで、推論sourceのSHAは維持した。"
        "提出Notebookの説明文だけ、固定version番号からconfig参照へ更新した。\n"
    )
path.write_text(text)
print("Recorded CPU submission preparation; experimental status and old submissions retained")
