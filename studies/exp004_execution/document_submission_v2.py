"""Record the authorized text-request submission after its identity is fixed."""

import json
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/submission_v2"
identity = json.loads((ROOT / "submission_identity.json").read_text())
ref = identity["submission"]["ref"]
metrics = json.loads((EXP / "metrics.json").read_text())
record = metrics["submissions"][ref]
state = record["submission_status"]
heading = "2026-10-25: 文字列形式agentの公式提出"
anchor = "2026-10-25-文字列形式agentの公式提出"
result_link = f"[文字列形式agentの公式提出](result.md#{anchor})"

path = EXP / "README.md"
text = path.read_text()
lines = text.splitlines()
for i, line in enumerate(lines):
    if line.startswith("- 次: "):
        lines[i] = (
            f"- 次: {result_link}の同じrefで採点結果を確認する。"
            "公開課題の比較と公式結果をもとに、採否・実験完了はユーザーが判断する。"
            "進捗は[現在の作業](SESSION_NOTES.md#現在の作業)を参照。"
        )
    if line.startswith("- 過去の公式提出用ZIPの保存:"):
        lines[i] = (
            "- 公式提出用ZIPの保存: [submission.ipynb]"
            "(exp004_budget_control_local_edit_submission.ipynb)。"
            "CPUで現在のconfigに固定した評価済み文字列形式のZIPをそのまま出力する。"
        )
path.write_text("\n".join(lines) + "\n")

path = EXP / "result.md"
text = path.read_text()
text = text.replace(
    "現行構成は[提出準備中](#2026-10-24-提出準備とcpu同時実行上限)。旧構成の提出結果は"
    "[公式採点の失敗](#2026-10-22-公式採点の失敗)",
    f"最新の提出は[文字列形式agentの公式提出](#{anchor})、旧構成の提出結果は"
    "[公式採点の失敗](#2026-10-22-公式採点の失敗)",
)
section = f"""## {heading}

ユーザーの「提出してください」と、CPU枠回復後の「枠が空きました」に基づき、inference version 13で評価済みのagent ZIPを、CPU提出Notebook version {identity['kernel_version']}から1回提出した。提出refは`{ref}`、観測した採点状態は`{state}`。スコアは未取得で、公式hidden評価の結果は未確定である。定期監視はユーザーの指示に従い停止したままとする。

全8ファイルが評価manifestと一致し、保存済みの公式compile成功を確認した。公開入力なし・未知IDの入力差し替えを含む165テスト、Notebookのローカル実行、ZIP静的検証が通過。KaggleのCPU・offline実行も終了し、pullした全セルとmetadata、出力ZIPの完全一致、source/configのSHAを照合した。モデル生成・公開課題の再評価は行っていない。

この提出に対応する公開検証値は42/129。代表CVの旧値と前回の失敗提出refは保持し、今回の値は`metrics.json.submissions["{ref}"]`へ記録した。ZIP、kernel version、実行証拠は`metrics.json.evidence.submission_package_v2`、提出の特定は[提出前後の照合記録](artifacts/submission_v2/submission_identity.json)を参照。採否・実験完了は未判断である。

"""
marker = "## 2026-10-24: 文字列形式の実行終了と全129課題比較"
assert f"## {heading}" not in text
path.write_text(text.replace(marker, section + marker, 1))

path = EXP / "SESSION_NOTES.md"
text = path.read_text()
current = (
    f"- 2026-10-25、CPU枠の回復後に{result_link}を1回実行した。"
    f"ref `{ref}`の採点状態は`{state}`。次は同じrefで公式結果を確認する。"
    "定期監視は停止したまま。実験の採否・完了は未判断。以下は当時の履歴。\n\n"
)
text = text.replace("## 現在の作業\n\n", "## 現在の作業\n\n" + current, 1)
start = text.index("## 次のアクション\n\n")
end = text.index("\n### ", start)
text = text[:start] + (
    "## 次のアクション\n\n"
    f"1. {result_link}のrefを固定して公式採点結果を確認し、同じ提出別記録を更新する。\n"
    "2. [現行構成と既存exp001の比較](result.md#2026-10-24-文字列形式の実行終了と全129課題比較)"
    "と公式結果をもとに、採否・実験完了をユーザーが判断する。\n"
) + text[end:]
text += f"""
### 2026-10-25: 文字列形式agentの公式提出

- ユーザーの依頼原文: 「提出してください」。CPU空き待ち後に「枠が空きました」を受領。採否・実験完了とは区別する。
- `prepare_submission_v2.py`でinference version 13のZIPを取得し、全8ファイルのSHAと公式compile成功を照合した。評価時configは`artifacts/submission_v2/evaluation_config_before_submission.yaml`へ保存した。
- `make check-exp test-exp validate-exp EXP={EXP.name}`、`make execute-notebook-local EXP={EXP.name} NOTEBOOK=submission EXTRA_ARGS='--allow-local'`、`make submit-check EXP={EXP.name} SUBMISSION=experiments/{EXP.name}/assets/submission_v13.zip`が通過した。165テスト、静的検査、ローカル実行は公式採点成功の保証とは扱わない。
- `make prepare-kaggle-notebooks EXP={EXP.name} EXTRA_ARGS='--notebook submission --no-src --run-on-push'`と`make push-kaggle-notebook EXP={EXP.name} NOTEBOOK=submission`でCPU・offline提出Notebook version {identity['kernel_version']}を配置した。全セル・metadata、Kaggle実行終了後のZIP・manifestを`audit_submission_v2.py output`で照合した。
- `make submit-code EXP={EXP.name} KERNEL={identity['kernel']} KERNEL_VERSION={identity['kernel_version']} OUTPUT_FILE=submission.zip MESSAGE='{identity['message']}'`を1回実行した。提出前後の一覧から新規ref `{ref}`を一意に特定。提出日時は`{identity['submission']['date']}`、最初のref固定観測は`{identity['observed_at']}`、状態は`{state}`、Public/Private LBは未取得。
- `record-exp`に同じrefと42/129を渡してから、`record-submission`で横断履歴へ記録。代表CV・旧提出・実験statusは保持した。Notebook全体の実行時間とscoring所要時間は未確定。固定したrefを一度確認し、ユーザーの指示に従い定期監視は再設定しない。
"""
path.write_text(text)
print(f"Documented {ref}: {state}")
