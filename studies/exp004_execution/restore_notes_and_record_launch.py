"""Restore the audited historical notes, then append this run's events."""

import json
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
DEST = EXP / "artifacts/notes_recovery"
report = json.loads((DEST / "reconstruction.json").read_text())
assert not report["errors"] and len(report["applied"]) == 41
notes = EXP / "SESSION_NOTES.md"
current = notes.read_text()
assert "### 2026-10-21: 残る形式エラーの修正開始" in current
assert "### 2026-10-20 23:01 JST: version 5の開始と配置照合" not in current
(DEST / "before_restore.md").write_text(current)
addition = current[current.index("### 2026-10-21: 残る形式エラーの修正開始"):]
text = (DEST / "reconstructed_before_repair.md").read_text()
historical = text[text.index("### 2026-10-14 13:54 JST:"):]
text = text.replace(
    "## 現在の作業\n\n",
    "## 現在の作業\n\n- 残る形式エラーを修正し、85テスト・strict検証後にversion 7の単独診断を起動。配置の全セル・設定の一致を確認した。実行証拠は`metrics.json.evidence.execution_runs.inference_v7_diagnostic`、契約は[残る形式エラーへの修正](requirements.md#2026-10-21承認-残る文字列終端と編集引数エラーの修正)。以下のversion 6以前は履歴。\n\n", 1,
)
start = text.index("## 次のアクション")
end = text.index("\n### ", start + 1)
text = text[:start] + """## 次のアクション

1. 起動済みの単独診断`requests_7505_call_repair_v1`の生成・終了を確認する。
2. version 7の出力を取得し、生出力から公式traceまで照合して[受け入れ条件](requirements.md#2026-10-21承認-残る文字列終端と編集引数エラーの修正)を判定する。
""" + text[end:]
assert historical in text
text += "\n" + addition
text += """\n### 2026-10-21 08:08 JST以降: version 7の配置と起動

- 追加した再現テストの初期ファイルがGitの初期commitに含まれていなかったため、本体変更判定だけが失敗した。テスト用初期状態を実課題に合わせ、全85テストと`make check-exp`、`make validate-exp`を通過した。前回の編集引数、公式wrapper、改行・Unicode・空文字、混在・曖昧な一致・構文不正・保護対象の拒否、連続計数を確認した。
- 候補inferenceだけをprepareし、validator付きpushでversion 7を開始。pullした全セル・GPU/internet・コンペ・モデル・Dockerの一致と、source archive保存を確認。L4×4、各23034 MiBで依存関係を準備中。実行時刻とSHAはmetricsを正とする。
- 次アクションを更新する補助スクリプトが後続の履歴まで置換したため、保存済み全文とこのチャット内の41件の文章更新から復元した。差分の照合失敗は0件。過去のコマンドは実行せず、過去の記録本文を保持したことを検査した。復元証拠は`artifacts/notes_recovery/reconstruction.json`。更新範囲を次の履歴見出しまでに修正した。
- 対照の追加生成・129課題の再開・公式submissionは行っていない。実行ログは`/tmp/exp004-inference-v7-live.log`に保存する。
"""
notes.write_text(text)
readme = EXP / "README.md"
readme.write_text("\n".join(
    "- 次: [残る形式エラーへの修正契約](requirements.md#2026-10-21承認-残る文字列終端と編集引数エラーの修正)に基づく単独診断の終了を確認し、結果を照合する。進行は[次のアクション](SESSION_NOTES.md#次のアクション)を参照。"
    if line.startswith("- 次:") else line for line in readme.read_text().splitlines()
) + "\n")
print(f"Restored {len(historical)} historical characters unchanged; notes now {len(text.splitlines())} lines.")
