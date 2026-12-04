---
title: exp004 requests_7505の生出力による呼び出し診断
date: '2026-10-20'
types:
- analysis
hypotheses: []
experiments:
- exp004_budget_control_local_edit
topics:
- agent-evaluation
- error-analysis
status: final
summary: v7の残る文字列終端・必須引数欠落はモデルの生成挙動。正常要求の制御・編集は成立しており、エラー0件を本比較の条件とした判断を訂正し追加改善を別候補へ分離。
---

# exp004 requests_7505の生出力による呼び出し診断

作成日: 2026-10-20

追記日: 2026-10-21。以下の当初調査はversion 4の結果。最新測定は[文字列終端と編集引数のversion 7](#2026-10-21追記-文字列終端と編集引数のversion-7)。残る失敗をモデルの生成挙動として整理し、「エラー0件」を本比較の再開条件にした判断を[訂正した](#2026-10-21追記-実装不備との区別)。以前の未達判定は当時の診断条件に対する履歴として保持する。

## 結論

今回再現した4件は、**変換前のモデル生成テキストですでに引数形式が崩れていた**。文字列終端の代わりにバッククォートを出す、skill名へ`「」`を含める、外側の必須キーを`args`内へ入れる、という3種類を確認した。

vLLM 0.19.1の固定parserへ保存済み入力を渡すと、35回すべてで実行時の変換結果と一致した。変換後のHTTP応答にある34件のツール呼び出しも、公式評価器のtraceの関数名・引数と全件一致した。今回の4件を、正しいモデル出力が途中の変換やログ表示で壊れた事例とは解釈しない。

## 調査目的

[v3停止後の調査](exp004-v3-skill-call-failures_20261020.md)で残った「モデル生成とvLLM変換のどちらで外側引数が壊れるか」を、`requests_7505`の1attemptで判別する。呼び出し方式の修正や129課題の比較を始める前の実装診断である。

## 対象と証拠範囲

- 対応する上位仮説: なし
- 対象実験: `exp004_budget_control_local_edit`、canonical inference kernelのversion 4、`requests_7505`のみ。
- 入力データ・生成物: 既存の公開課題、修正前snapshot、v3と同じagent/skill・モデル・生成設定。生の生成textとtoken IDs、parser入出力、HTTP応答、公式trace・パッチ・採点結果。
- 評価方法: version_number=4を指定した取得、配置source SHA照合、対象課題11ファイルと記録2ファイルのSHA照合、request IDによるengine/parser/HTTPの接続、関数名・引数と呼び出し順による公式traceとの照合。公式traceの`call_N`はHTTPのcall IDと異なるため、同じIDだと仮定して結合しない。
- このレポートからは判断できないこと: v3の全247エラーの生成原文は依然存在しない。単独診断の4件を全件へ機械的に外挿しない。未観測のparser不具合の不存在、引数エラーの頻度改善、最終的な課題解決率、129課題の性能は評価しない。seedは従来どおり未指定で、過去attemptの完全な生成再現ではない。

## 実験構成・モデル説明

モデルは固定Gemma 4 31B QATで、入力は課題文・リポジトリの観測、出力はツール呼び出しと最終パッチ。学習・損失・追加agentはない。v3のモデル、instruction、skill、sampling、28操作・8分・80turnsを維持した。対照は再生成していない。

追加した[記録コード](../../experiments/exp004_budget_control_local_edit/raw_call_capture.py)は、vLLMのplugin入口から記録専用wrapperを読み込む。元関数へ同じ引数を渡し、同じ戻り値を返す。engine出力はreasoning分離とtool parserより前で保存し、parserへの実入力と変換後の応答も保存する。固定source SHAと記録機能の読み込みを検査してから課題を開始した。

診断出力とmetricsは専用欄へ分離し、v3の初回attemptを保持した。配置・実GPU・正常終了の証拠、Notebookの実測時間は[metrics](../../experiments/exp004_budget_control_local_edit/metrics.json)の`evidence.execution_runs.inference_v4_diagnostic`を参照する。

## 分析結果

37件のモデル要求すべてに、engine出力1件とHTTP応答1件が対応し、request例外は0件だった。記録は182イベント。35回のparser処理をオフラインで再実行し、変換結果が全件一致した。各parser入力は変換前のengine生成textにそのまま存在することを検証した。

公式traceとの照合対象は34ツール呼び出し。このうち`run_skill_script`は31回で、27回が内部操作に到達し、4回がその前に拒否された。公式の操作消費と内部計数は27で一致した。課題は終了したが未解決だった。

| trace step | 生のモデル出力で確認した問題 | 実行前の拒否 |
|---|---|---|
| 8 | `file_path`の文字列を閉じる特殊区切りがバッククォートに変わり、次のキー名まで文字列に入る | `skill_name`欠落 |
| 15、24 | `file_path:「scripts/control.py」,skill_name:「budget-control」`をそのまま生成 | skill名不一致 |
| 33 | `args.request`の後に`args`を閉じる括弧がなく、`file_path`・`skill_name`が内側へ入る | 両方の必須キー欠落 |

step 8の生出力は次のとおり。`<|"|>`がこの固定parserの文字列区切りである。

```text
<|tool_call>call:run_skill_script{args:{request:{end:650,op:<|"|>read<|"|>,path:<|"|>src/requests/models.py<|"|>,start:640}},file_path:<|"|>scripts/control.py`,skill_name:<|"|>budget-control<|"|>}<tool_call|>
```

`scripts/control.py`直後に閉じ区切りがなく、次に現れる区切りまでをparserが文字列として扱う。その結果は次の形でHTTP応答と公式traceの両方に現れた。

```json
{
  "args": {"request": {"end": 650, "op": "read", "path": "src/requests/models.py", "start": 640}},
  "file_path": "scripts/control.py`,skill_name:"
}
```

固定parserはこの不正形式を厳密に拒否する実装ではなく、読めた部分を引数にする。したがってparserの寛容な読み取りが現象の形に関わるが、欠けた区切り自体はモデルが生成した時点で存在しなかった。2件の括弧付きskill名も、生の生成textに括弧が含まれている。

## 解釈

- 支持されたこと: 今回の4件ではモデル生成段階に問題がある。固定parser、HTTP応答、公式traceの接続は記録どおりである。
- 否定されたこと: 今回の引数不足やskill名不一致が、ログ表示だけの異常であるという説明。到達後の`args.request`decoderの修正で、この実行前拒否まで解消したという説明。
- 未解決: 外側の必須引数を安定して生成する方法、エラー後の復帰、修正後の性能。parserの補修を開発環境だけに追加して公式環境と異なる挙動にすることは、この診断では行っていない。

1課題の解決・未解決や4件という数を、旧v3との精度・エラー率の改善比較に使わない。診断で処理時間に記録の負荷が加わっている点も含め、129課題の性能結果へ混在させない。

## 2026-10-21追記: 呼び出し形式修正後のversion 5

ユーザーの「では呼び出し形式を修正して、実モデルの動作を再確認してください。」に従い、操作フィールドを`args.request`から`args`直下へ移した。指示例とCLIの読み取りを変更し、公式SkillToolsetの引数仕様、モデル、生成設定、探索・編集の処理、記録機能、parserは維持した。ローカルでは公式wrapper・固定parserを含む69テストが通過した。

同じcanonical kernelのversion 5で`requests_7505`の1attemptを実行した。変更版だけの診断であり、対照は再生成していない。version_number=5で取得した対象課題8ファイルと記録2ファイルのSHA、および配置sourceと診断対象を照合した。変更したagent内のファイルは指示文、skill説明、CLI入口の3つで、モデル・入力・wheel・導入package・実GPUがv4診断と一致した。

**浅い辞書に変更しても、外側の必須引数を正しく生成する問題は解消しなかった。** script要求28件のうち実行されたのは7件で、21件が`INVALID_ARGUMENTS`として実行前に拒否された。

| 件数 | 生出力で確認した誤り | 到達状況 |
|---:|---|---|
| 1 | `file_path`の文字列を閉じず、次の`skill_name`キーが値へ入る | 読解要求が引数検査で拒否 |
| 20 | `skill_name`と`file_path`を`args`の内側へ置く | 編集要求すべてが引数検査で拒否 |

後者の最初の1件は、編集対象を`path`ではなく内側の`file_path`へ指定していた。残り19件は編集対象の`path`があっても、script用の`file_path`と`skill_name`が内側にあるため拒否された。最後の要求（trace step 32）の構造は次のとおり。`blocks`の長い本文だけを`...`へ省略している。

```text
<|tool_call>call:run_skill_script{args:{blocks:<|"|>...<|"|>,file_path:<|"|>scripts/control.py<|"|>,op:<|"|>edit<|"|>,path:<|"|>src/requests/models.py<|"|>,skill_name:<|"|>budget-control<|"|>}}<tool_call|>
```

この要求は外側の必須キーを欠いている。操作フィールドの入れ子を一段減らしても、モデルが正しい階層を維持できたとはいえない。

記録は159イベント。33モデル要求のうち32件にengine出力1件とHTTP応答1件が対応した。残る1件は時間切れ時の`Client disconnected`（400）でengine出力はなく、33件すべてのモデル出力が得られたとは扱わない。30回のparser再実行が一致し、30ツール呼び出しのHTTP応答と公式traceも関数名・引数・順序が一致した。今回も、正常な生成を変換処理が壊したという証拠はない。

実行された検索2回・読解5回にCLI解析エラーはなく、公式消費と内部計数は7で一致した。読解1件は200行上限を超えたため通常の制御として拒否された。編集要求20件は処理へ届かず、編集・検証・submitは実行されていない。探索終了の回数にも達しておらず、`control_established`を制御全体の実モデル検証済みという意味に使わない。

課題は480秒で時間切れになり、空パッチ・未解決。Notebookは出力保存まで正常終了した。受け入れ条件の「実行前引数エラー0件」は未達であり、129課題の再開を支持しない。v4の4件とv5の21件を、そのままエラー率や性能の悪化幅とは解釈しない。1課題1attemptの実装診断であり、旧129課題の比較へ追加しない。

構造化された実行証拠は[metrics](../../experiments/exp004_budget_control_local_edit/metrics.json)の`evidence.diagnostics.requests_7505_flat_args_v1`と`evidence.execution_runs.inference_v5_diagnostic`、全要求・parser対応は[分析JSON](../../experiments/exp004_budget_control_local_edit/artifacts/flat_call_diagnostic_v1_analysis.json)、取得照合は[取得監査](../../experiments/exp004_budget_control_local_edit/artifacts/kaggle_inference_v5/download_audit.json)。生出力の分類は[記録コード](../../studies/exp004_execution/record_flat_call_findings.py)で再検証できる。配置済みsourceは[専用archive](../../experiments/exp004_budget_control_local_edit/assets/execution_flat_call_diagnostic_v1_source.zip)へ固定した。

## 2026-10-21追記: 配列形式のversion 6

ユーザーが`args`配列形式への変更と`requests_7505`再確認を承認したため、指示文とskillの全操作例を、外側の必須2キーと`args`文字列配列を含む完全な呼び出しへ統一した。CLI・予算制御・editor・記録機能・公式parserはversion 5の配置版と同一。固定parserと公式wrapperを通す配列形式の読解→編集→状態確認を追加し、70テスト通過後、変更版1構成・1課題・1attemptだけを同じcanonical kernelのversion 6で実行した。

**今回、必須キーを`args`内へ配置する誤りは観測されず、実ファイルの編集と`submit_patch`まで到達した。ただし文字列終端と編集オプションの生成ミスが残った。**

| 確認事項 | version 6の観測 |
|---|---|
| script要求 | 29件すべてで`args`は文字列配列 |
| 実行前の引数エラー | 2件。どちらも`file_path`の閉じ区切りをバッククォートへ置き換え、`skill_name`を値へ混入 |
| CLI解析での拒否 | 1件。編集で未対応の`--search`・`--replace`を生成 |
| 編集への到達 | 次の操作17で`--blocks`へ戻り、1件の編集に成功 |
| 公式消費と内部操作 | 27で一致。不一致0件 |
| 探索制御 | 操作12で探索終了。追加読解上限・探索の再開拒否を確認 |
| 終了 | 操作27の後に`submit_patch`を実行。時間切れなし |
| 生成中の検証 | syntax/test操作は0件 |
| 生成後の公開採点 | 337 passed、2 failed、1 skipped、1 xfailed。課題は未解決 |

trace step 6・33の実行前拒否では、生出力に次の文字列があった。`args`配列の末尾は正常に閉じているが、続く固定script名の文字列が閉じていない。

```text
],file_path:<|"|>scripts/control.py`,skill_name:<|"|>budget-control<|"|>}<tool_call|>
```

固定parserはこの部分を ``file_path = "scripts/control.py`,skill_name:"`` と読み取り、外側の`skill_name`は存在しない結果になった。配列化でこの文字列終端の誤りまで解消したとはいえない。

step 20では必須キーと配列は正しく、編集内容を`--search`・`--replace`で渡そうとしてCLIが拒否した。制御内部の操作16として消費され、次の操作17では仕様どおりの`--blocks`が使われた。これは外側引数の検査失敗と異なり、モデルが許可されていない編集オプションを生成した事例である。残る6件の操作拒否は、読解行数上限4件、追加読解上限1件、探索終了後のfind_files 1件で、形式エラーとは分ける。

生成パッチは`src/requests/models.py`の`or hasattr(fp, "read")`を削除する1行変更。公開採点では`test_post_named_tempfile`が`_TemporaryFileWrapper`をbytesとして扱えず失敗し、`test_post_getattr_proxy_read_only`は送信bodyが空で失敗した。既存のensurepip/pip・wrapt警告も残るが、警告だけから課題未解決の原因を決めない。生成中に対象テストを実行した証拠はなく、生成後の採点とは区別する。

37要求すべてにengine出力1件とHTTP応答1件が対応し、記録は180イベント。34回の固定parser再実行、33件のHTTP・公式traceの関数名・引数・順序が一致した。version_number=6で取得した対象課題11ファイル・記録2ファイルと配置sourceをSHA照合した。前回との共通生成契約、モデル・入力・wheel・導入package・GPUが一致し、agent内の変更は指示文とskill説明の2ファイルだけだった。

配列形式で実モデルが編集を実行できることは確認できた。一方、「形式由来の実行前エラーとCLI解析拒否0件」は未達である。1課題1attemptの観測からエラー率や性能の改善を一般化せず、129課題は再開しない。対照生成・追加反復・公式submissionは行っていない。

実行証拠は[metrics](../../experiments/exp004_budget_control_local_edit/metrics.json)の`evidence.diagnostics.requests_7505_array_args_v1`と`evidence.execution_runs.inference_v6_diagnostic`。全要求とparser対応は[分析JSON](../../experiments/exp004_budget_control_local_edit/artifacts/array_call_diagnostic_v1_analysis.json)、取得照合は[取得監査](../../experiments/exp004_budget_control_local_edit/artifacts/kaggle_inference_v6/download_audit.json)、残るエラーとJUnitの確認は[解析コード](../../studies/exp004_execution/read_array_call_findings.py)、配置sourceは[専用archive](../../experiments/exp004_budget_control_local_edit/assets/execution_array_call_diagnostic_v1_source.zip)を参照。

## 関連ファイル

- 実験の記録: [result.md](../../experiments/exp004_budget_control_local_edit/result.md)、[metrics.json](../../experiments/exp004_budget_control_local_edit/metrics.json)、[SESSION_NOTES.md](../../experiments/exp004_budget_control_local_edit/SESSION_NOTES.md)。
- 構造化した対応と全4例: [raw_diagnostic_v1_analysis.json](../../experiments/exp004_budget_control_local_edit/artifacts/raw_diagnostic_v1_analysis.json)。
- 取得とSHA照合: [download_audit.json](../../experiments/exp004_budget_control_local_edit/artifacts/kaggle_inference_v4/download_audit.json)。
- 調査コード: [取得](../../studies/exp004_execution/fetch_raw_diagnostic.py)、[再実行とtrace照合](../../studies/exp004_execution/analyze_raw_diagnostic.py)。
- 固定source: [診断source archive](../../experiments/exp004_budget_control_local_edit/assets/execution_raw_diagnostic_v1_source.zip)、[vLLM 0.19.1のGemma4 parser](../../experiments/exp004_budget_control_local_edit/assets/vllm_gemma4_tool_parser_v0.19.1.py.txt)。

## 次のアクション

現在の案内は[exp004の次アクション](../../experiments/exp004_budget_control_local_edit/SESSION_NOTES.md#次のアクション)を参照する。ユーザーの指定で、実装済みの呼び出し修正を含む現行構成をexp004の本比較へ固定した。モデルの形式違反をさらに減らす追加変更だけを[別候補](../../backlog/skill_call_reliability.md)に分ける。本比較の前にゼロになるまで調整せず、後続候補の方法・評価範囲は未決定として保持する。

version 6終了時には残る文字列終端と編集オプションへの対策を次の作業とした。その後のversion 7の測定は以下、当時の判断の訂正は末尾を参照する。実験・上位仮説の採否や完了はユーザー未判断である。

## 2026-10-21追記: 文字列終端と編集引数のversion 7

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

CLI互換処理は実モデルで成立したが、当時設定した形式エラー0件という条件は未達だった。固定外側引数の欠落はscript到達前のため、CLI内の補正では対処できない。固定[提出schema](../../scripts/schemas/gemma4-agent.json)には生成文法やtool schemaを強制する設定がなく、[提出検証器](../../scripts/validate_agent_submission.py)もhost登録のないcallbackを拒否する。ローカルのparserだけを直して提出可能な修正とすることはできない。単独attemptからエラー率の改善、全課題の安定性、探索制御・局所編集の仮説の採否を断定しない。追加反復・129課題・対照生成・公式submissionは行っていない。

## 2026-10-21追記: 実装不備との区別

ユーザーから、残る失敗はGemmaの挙動を改善する課題であり、exp004の実装修正ではなく別実験に分けるべきではないかと指摘された。保存済み生出力と実行結果に照らすと、現在の文字列終端の破損と必須引数欠落は、その区別ではモデルの生成挙動に該当する。正常入力を途中で壊す実装不備の証拠はなく、有効な要求の制御・編集・計数は成立している。

正式なwrapperが渡す値の受け取りや計数の修正と、モデルが生成しやすい指示・引数形式への設計変更は異なる。version 6の未対応オプションの拒否も、当時の説明にない入力への拒否であり、それだけで実装不備とはいえない。version 7で受け付ける形式を追加したことはインターフェースの拡張として解釈する。

エラー0件を本比較の再開条件にした判断は訂正し、[契約の訂正節](../../experiments/exp004_budget_control_local_edit/requirements.md#2026-10-21訂正-実装不備とモデルの生成挙動の区別)へ反映した。呼び出し失敗も実験結果に含め、同一条件で課題解決数を評価する。残る挙動改善は[別候補](../../backlog/skill_call_reliability.md)に記録した。この訂正時点では本比較の版の選択が残っていたが、その後、ユーザーが[修正済みの現行構成を使う設計](../../experiments/exp004_budget_control_local_edit/requirements.md#2026-10-21改訂-修正済みの現行構成を本比較へ固定)を指定した。過去の測定値や当時の受け入れ判定は保持し、1課題の観測を全課題での実装保証や効果の証明にはしない。
