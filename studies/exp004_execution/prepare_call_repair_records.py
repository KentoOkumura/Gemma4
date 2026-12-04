"""Create a separate evidence recorder and current pointers for the repair run."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
here = Path(__file__).parent
source = (here / "array_call_run.py").read_text()
source = source.replace("single array-argument check", "fixed-string and edit-option check")
source = source.replace("inference_v6", "inference_v7").replace("inference-v6", "inference-v7")
source = source.replace('"kernel_version": 6', '"kernel_version": 7')
source = source.replace('"v5"', '"v6"')
source = source.replace("requests_7505_array_args_v1", "requests_7505_call_repair_v1")
source = source.replace("array_call_diagnostic_v1", "call_repair_diagnostic_v1")
source = source.replace("quota_before_array_call_diagnostic", "quota_before_call_repair")
source = source.replace('"local_test_count": 70', '"local_test_count": 85')
source = source.replace(
    "artifacts/kaggle_inference_v5/artifacts/diagnostics/requests_7505_flat_args_v1",
    "artifacts/kaggle_inference_v6/artifacts/diagnostics/requests_7505_array_args_v1",
)
source = source.replace(
    '{"prompts/system.md", "skills/budget-control/SKILL.md"}',
    '{"prompts/system.md", "skills/budget-control/SKILL.md", "skills/budget-control/scripts/control.py"}',
)
source = source.replace(
    'and not any(r["error_events"] for r in analysis["requests"])',
    'and not incomplete_requests',
)
destination = here / "call_repair_run.py"
assert not destination.exists()
destination.write_text(source)

notes = EXP / "SESSION_NOTES.md"
text = notes.read_text().replace(
    "## 現在の作業\n\n",
    "## 現在の作業\n\n- 残る形式エラーへの対応を承認され、[修正契約](requirements.md#2026-10-21承認-残る文字列終端と編集引数エラーの修正)に従って実装と検証を進める。次の診断は変更版1構成・1課題1attempt。以下のversion 6以前は履歴。\n\n",
    1,
)
start = text.index("## 次のアクション")
end = text.find("\n### ", start + 1)
if end < 0:
    end = len(text)
text = text[:start] + """## 次のアクション

1. 修正後の対象実験テストとpackage検証を行い、`requests_7505_call_repair_v1`をKaggleで1回実行する。
2. 生出力から公式traceまで照合し、[契約の受け入れ条件](requirements.md#2026-10-21承認-残る文字列終端と編集引数エラーの修正)を判定する。

""" + text[end:]
text += """\n### 2026-10-21: 残る形式エラーの修正開始

- ユーザーが「実行前の引数エラー・CLI解析エラーが0件」を指定して対応を依頼。固定文字列の終端と未対応編集オプションへの修正を契約へ追加した。
- 公式ADKの短いscript名指定を確認し、完全なGemma呼び出し例へ統一。`--search`/`--replace`を既存blockへ変換し、処理本体とeditorは維持する。
- 実行予定: 変更版1構成、`requests_7505`の1課題1attempt、学習・fold・boosterなし。対照の追加生成なし。過去結果と分離する。
- 初回ローカル検査で追加テストのimport方法と書式の不備を確認し、修正。実モデルはまだ起動していない。
"""
notes.write_text(text)
readme = EXP / "README.md"
lines = readme.read_text().splitlines()
lines = [
    "- 次: [残る形式エラーへの修正契約](requirements.md#2026-10-21承認-残る文字列終端と編集引数エラーの修正)に従い、引数修正を検証して単独診断を実行する。進行は[次のアクション](SESSION_NOTES.md#次のアクション)を参照。"
    if line.startswith("- 次:") else line for line in lines
]
readme.write_text("\n".join(lines) + "\n")
print("Prepared separate v7 recorder; current documentation points to the authorized repair.")
