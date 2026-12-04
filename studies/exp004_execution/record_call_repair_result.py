"""Record the completed v7 diagnostic without treating it as acceptance."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
metrics = json.loads((EXP / "metrics.json").read_text())
proof = metrics["evidence"]["diagnostics"]["requests_7505_call_repair_v1"]
assert not proof["acceptance_passed"]
assert proof["pre_execution_errors"] == {"INVALID_ARGUMENTS": 1}
assert proof["cli_parse_errors"] == [] and len(proof["operation_argument_errors"]) == 2
assert proof["successful_edit_operations"] == 1 and proof["array_script_requests"] == 28
assert proof["raw_failure_findings"]["patch_identical_to_version6"]

result_path = EXP / "result.md"
text = result_path.read_text()
heading = "## version 7の文字列終端と編集引数の再確認"
assert heading not in text
text = text.replace(
    "最新結果は[version 6の配列形式の再確認](#version-6の配列形式の再確認)を参照。",
    "最新結果は[version 7の文字列終端と編集引数の再確認](#version-7の文字列終端と編集引数の再確認)を参照。",
)
section = """## version 7の文字列終端と編集引数の再確認

**CLI解析エラーは0件となり、追加した編集形式で実際の変更が成功した。一方、実行前エラー1件と読解引数の不足2件が残り、再開条件は未達。** 短い`control.py`指定、固定の外側項目を先に閉じるGemma形式の例、`--search`/`--replace`から既存blockへの変換を実装し、85テストとstrict検証後に変更版の`requests_7505`を1attempt実行した。

全28件のscript要求は文字列配列だった。trace step 19の読解要求で、Gemmaが`control.py`の文字列終端を再びバッククォートにして次の`skill_name`を値へ混入させた。生出力にも同じ破損があり、公式parserによる変換やログ表示の問題ではない。27件は例示した外側項目先行の順序に従わず`args`から生成された。script名の短縮と呼び出し例だけでは、この1attemptでも形式エラーをなくせなかった。

CLIへ届いた27操作では解析拒否が0件で、操作17の`--search`/`--replace`による編集が成功した。操作21・25は読解の`--end`がなく、CLIで解析された後の操作引数検査で拒否された。この2件をCLIエラー0件に隠さず、`operation_argument_errors`へ別に記録した。残りの拒否は行数上限3件、終了後の探索1件、追加読解上限1件。公式消費と内部計数は27で一致し、12操作後の探索終了、追加読解2回、最後のsubmitを確認した。生成中のsyntax/test操作はなかった。

生成は372.61秒で時間切れなし。パッチはversion 6と同一で、公開採点は337 passed、2 failed、1 skipped、1 xfailedとなり課題は未解決。失敗テストも前回と同じ。呼び出し経路の修正成功と課題解決を区別する。

34要求すべてのengine出力・HTTP応答を保存し、31回の固定parser再実行と30ツール呼び出しの公式trace照合が一致した。対象課題11ファイルと記録2ファイルのSHAを照合。モデル・入力・sampling・予算・評価条件・wheel・導入package・GPUを維持し、agent内の変更は指示文・skill説明・CLI入口の3ファイル。証拠は`metrics.json.evidence.execution_runs.inference_v7_diagnostic`と`evidence.diagnostics.requests_7505_call_repair_v1`、詳しくは[診断レポート](../../docs/surveys/exp004-raw-call-diagnostic_20261020.md#2026-10-21追記-文字列終端と編集引数のversion-7)を参照する。

固定外側引数の破損はscript実行前に発生する。現行の固定提出schemaには生成形式の強制設定がなく、host callbackの登録もないため、ローカルだけのparser補修を提出可能な修正とはしない。今回の単独診断で全課題のエラー率の改善や仮説の採否を判断しない。129課題・追加反復・対照生成・公式submissionは実行せず、実験の採否・完了は未判断。

"""
text = text.replace("## version 6の配列形式の再確認\n", section + "## version 6の配列形式の再確認\n", 1)
result_path.write_text(text)

survey_path = ROOT / "docs/surveys/exp004-raw-call-diagnostic_20261020.md"
survey = survey_path.read_text()
survey = survey.replace(
    "summary: v6のargs配列形式では必須キーの入れ子誤りは観測されず編集・submitへ到達。一方で文字列終端エラー2件と未対応編集オプション1件が残り、再開条件は未達。",
    "summary: v7の編集引数修正は実モデルで成立しCLI解析エラー0件。ただし文字列終端エラー1件と読解のend欠落2件が残り、再開条件は未達。",
)
survey = survey.replace(
    "最新の[配列形式のversion 6](#2026-10-21追記-配列形式のversion-6)では編集・submitへ到達したが、形式エラーが残り129課題の再開条件は満たさなかった。",
    "最新の[文字列終端と編集引数のversion 7](#2026-10-21追記-文字列終端と編集引数のversion-7)ではCLI解析エラーが0件となったが、実行前エラーと読解引数欠落が残り、129課題の再開条件は満たさなかった。",
)
survey += """\n## 2026-10-21追記: 文字列終端と編集引数のversion 7

ユーザーが再開条件「実行前の引数エラー・CLI解析エラーが0件」への対応を依頼した。公式ADKが許容する短い`control.py`指定とGemma形式の完全な呼び出し例へ変更し、`--search`/`--replace`を既存のSEARCH/REPLACE blockへ変換するCLI処理を追加した。editor、操作検査、予算、モデル、sampling、公式parser、記録処理は保持した。入力は同じ公開課題、出力は呼び出しとソースパッチ、処理単位は同じ1課題1attemptで、追加学習はない。

保存済み失敗の再現、公式wrapper経由の実行、空文字・改行・引用符・Unicode、混在・曖昧な一致・構文不正・保護対象の拒否と計数を含む85テストを通過した。Kaggle version 7は変更版1構成で正常終了し、[配置source](../../experiments/exp004_budget_control_local_edit/assets/execution_call_repair_diagnostic_v1_source.zip)を固定した。

| 確認項目 | version 7の観測 |
|---|---|
| script要求 | 28件すべて文字列配列 |
| 実行前エラー | 1件（文字列終端） |
| CLI解析拒否 | 0件 |
| CLI解析後の操作引数拒否 | 2件（読解のend欠落） |
| 公式消費／内部計数 | 27／27、差分なし |
| 編集とsubmit | search/replaceの組による編集1回成功、submit1回 |
| 記録照合 | 34要求、165イベント、parser再実行31回、HTTP・trace照合30呼び出し、欠落なし |

trace step 19では、読解要求の生出力が次の終端を含んでいた。

```text
],file_path:<|"|>control.py`,skill_name:<|"|>budget-control<|"|>}<tool_call|>
```

固定parserも`file_path`を ``control.py`,skill_name:`` という次のキー名が混入した値として読み、`skill_name`が欠落したまま公式ADKの引数検査へ渡していた。変換前から壊れており、script名の短縮と例示だけで0件にはできなかった。28要求中27件は`args`から生成され、固定外側項目を先に閉じる例の順序に従っていなかった。

trace step 21の編集は`--replace`と`--search`の順で渡されたが、CLIで正しく受け取り、内部操作17で編集が成立した。step 25・29はそれぞれstart=401・801の読解で`--end`がなく、操作引数検査で拒否された。これらはCLI解析拒否とは別の失敗として残す。行数上限3件、探索終了後の検索1件、追加読解上限1件の拒否もあり、探索終了と計数は成立していた。

パッチはversion 6と同じ1行削除で、337 passed、2 failed、1 skipped、1 xfailed。`test_post_named_tempfile`と`test_post_getattr_proxy_read_only`が失敗し、課題は未解決だった。生成中にsyntax/test操作はなく、生成は372.61秒で時間切れなし。Notebook実測時間と詳細な段階別時間は[metrics](../../experiments/exp004_budget_control_local_edit/metrics.json)の当該診断と実行記録を正とする。

モデル・入力・生成契約・wheel・導入package・Python・GPUの一致と、agent内の変更が指示文・skill説明・CLI入口だけであることを確認した。対象課題11ファイルと記録2ファイルをSHA照合した。[分析結果](../../experiments/exp004_budget_control_local_edit/artifacts/call_repair_diagnostic_v1_analysis.json)、[取得監査](../../experiments/exp004_budget_control_local_edit/artifacts/kaggle_inference_v7/download_audit.json)、[要点](../../experiments/exp004_budget_control_local_edit/artifacts/call_repair_review.json)を参照。

CLI互換処理は実モデルで成立したが、形式エラー0件という再開条件は未達。固定外側引数の欠落はscript到達前のため、CLI内の補正では対処できない。固定[提出schema](../../scripts/schemas/gemma4-agent.json)には生成文法やtool schemaを強制する設定がなく、[提出検証器](../../scripts/validate_agent_submission.py)もhost登録のないcallbackを拒否する。ローカルのparserだけを直して提出可能な修正とすることはできない。単独attemptからエラー率の改善、全課題の安定性、探索制御・局所編集の仮説の採否を断定せず、残る文字列終端と読解必須引数への対応を次の判断とする。追加反復・129課題・対照生成・公式submissionは行っていない。
"""
survey_path.write_text(survey)

notes_path = EXP / "SESSION_NOTES.md"
notes = notes_path.read_text()
old = "- 残る形式エラーを修正し、85テスト・strict検証後にversion 7の単独診断を起動。配置の全セル・設定の一致を確認した。実行証拠は`metrics.json.evidence.execution_runs.inference_v7_diagnostic`、契約は[残る形式エラーへの修正](requirements.md#2026-10-21承認-残る文字列終端と編集引数エラーの修正)。以下のversion 6以前は履歴。"
assert notes.count(old) == 1
notes = notes.replace(old, "- version 7の単独診断は終了し、出力取得・SHA・生出力と公式traceの照合を完了。[結果](result.md#version-7の文字列終端と編集引数の再確認)ではCLI解析拒否が0件となったが、実行前エラーと読解引数欠落が残って再開条件は未達。実行証拠は`metrics.json.evidence.execution_runs.inference_v7_diagnostic`と`evidence.diagnostics.requests_7505_call_repair_v1`。以下のversion 6以前は履歴。")
notes = notes.replace(
    "1. 起動済みの単独診断`requests_7505_call_repair_v1`の生成・終了を確認する。\n2. version 7の出力を取得し、生出力から公式traceまで照合して[受け入れ条件](requirements.md#2026-10-21承認-残る文字列終端と編集引数エラーの修正)を判定する。",
    "1. [version 7の結果](result.md#version-7の文字列終端と編集引数の再確認)を基に、残る文字列終端と読解のend欠落への対処を検討する。CLI互換処理だけでは実行前の欠落を補正できない。\n2. 呼び出し形式を安定させる次の方法を決めるまで追加反復や129課題へ進まない。実験の採否・完了はユーザーの判断を待つ。",
)
notes += """\n### 2026-10-21: version 7の終了と結果照合

- live SSEは新規出力のない区間で5回再接続して取得CLIだけが終了した。workerのRUNNINGを確認し、同じkernelのログ取得だけを再開した。再pushは行わず、08:30の観測で記録plugin・公式compile後の`[1/1] ... requests_7505`を確認した。
- 終了ログで編集・submit・27操作の計数一致と実行前エラー1件を確認。output保存後にCOMPLETEを確認し、`fetch_raw_diagnostic.py --kernel-version 7 --diagnostic-id requests_7505_call_repair_v1`で版を固定して取得。対象課題11ファイル、記録2ファイル、配置sourceをSHA照合した。
- `analyze_raw_diagnostic.py`、`call_repair_run.py finish`、`read_call_repair_findings.py`、`summarize_call_repair.py`で生出力・parser・HTTP・traceを照合。CLI解析拒否0件、配列28件、pair形式の編集成功を確認したが、step 19の文字列終端破損1件とstep 25・29のend欠落2件が残った。数値・SHA・時間はmetrics、解釈はresultと診断レポートへ保存した。
- 生成372.61秒、時間切れなし。パッチと失敗テストはversion 6と同じで未解決。記録34要求に欠落はなく、parser再実行31回、HTTP・trace30件が一致。操作制御・editor・記録機能の変更範囲と、モデル・入力・環境・生成契約の維持を照合した。
- 再開条件未達として`debug_completed`を記録する。追加の反復生成、対照生成、129課題、公式submissionは実行していない。実験の採否・完了は未判断。
"""
notes_path.write_text(notes)
readme_path = EXP / "README.md"
readme_path.write_text("\n".join(
    "- 次: [version 7の再確認結果](result.md#version-7の文字列終端と編集引数の再確認)を基に、残る文字列終端と読解必須引数の生成ミスへの対処を検討する。編集形式の修正は成立したが、本生成の再開条件は未達。現在の案内は[次のアクション](SESSION_NOTES.md#次のアクション)を参照。"
    if line.startswith("- 次:") else line for line in readme_path.read_text().splitlines()
) + "\n")
print("Recorded v7: CLI parse errors zero; one outer string error and two missing end arguments remain.")
