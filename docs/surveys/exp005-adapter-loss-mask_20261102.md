---
title: exp005 adapter比較v2の反復生成と学習対象の不具合調査
date: '2026-11-02'
types:
- analysis
hypotheses:
- HYP-20261014-01
experiments:
- exp005_external_rebench_edit_sft
topics:
- fine-tuning
- error-analysis
status: final
summary: 実際のGemma会話形式とloss対象の切り出しが不整合で、教師に読み取り・応答・過去の編集が混入していた。修復した2,148例で再学習したv13も全167課題の比較で新規成功がなく、11月28日に現行重みを不採用とした。
---

# exp005 adapter比較v2の反復生成と学習対象の不具合調査

作成日: 2026-11-02

2026-11-28追記。修復後の v13 の学習と対照比較は終了し、ユーザーは現行重みを不採用とした。以下の原因調査は修復前の v11 を対象とする。[修復後の全件比較とユーザー判断](../../experiments/exp005_external_rebench_edit_sft/result.md#ユーザー判断)

## 結論

教師のうち損失計算に使うトークンを選ぶ処理に、実験契約を満たさない不具合を確認した。最後の編集操作だけを対象にするはずが、それ以前のファイル読み取り、ツール応答、過去の編集まで対象になる。実際に使った会話テンプレートで再現し、保存済みの学習入力でも確認した。

adapterありの推論では同じ操作の反復とコードの重複生成が増えている。不適切な教師範囲はその原因候補として強いが、悪化のどこまでを説明するかは、修正した入力から学習し直して比較するまで確定できない。現在のv11による残り121件の評価より、この不具合の修復を優先することを推奨する。

この報告は原因調査の完了を表す。実験や上位仮説の採否判断ではない。原因調査後のユーザー承認によりコードを修正し、2026-11-02にKaggleの再構築用v2で全2,148例の再構築・全件検証を終えた。再学習・修正後の比較は未実施。[全件検証証拠](../../experiments/exp005_external_rebench_edit_sft/artifacts/corpus_repair_20261102/assessment.json)を参照する。

## 調査目的

同じ課題を解いたときのadapter有無の挙動を比較し、時間・ターン上限への到達が増えた原因を調べる。対応する上位仮説は `HYP-20261014-01` で、[実験契約](../../experiments/exp005_external_rebench_edit_sft/requirements.md)を維持する。

## 対象と証拠範囲

- 対応する上位仮説: `HYP-20261014-01`
- 対象実験: train v11のadapterを用いたexp005 inference v2。
- 比較ログ: 保存済み213結果のうち、両条件が揃う公開46課題の92 traceを取得。各SHA-256を保存checksumと照合し、同じ課題の初期system/userメッセージの一致を確認した。取得量は9,323,359 bytes。
- 学習入力: `kentookumura/exp005-corpus-training-input` v1のmanifestと、train.jsonl先頭512 KiB以内の完全な5行、499,469 bytes。全5行は同一課題 `tomwhite__cubed-211` の編集例で、無作為抽出でも全件検査でもない。
- 評価方法: 保存済みの採点結果、操作ログ、ラベル、固定会話テンプレートを照合。重みのローカル取得やローカル学習・生成・採点は行っていない。
- 調査後の追加検証: 全2,047学習例・101開発例をKaggleで再構築し、全行の現在の編集だけが損失対象であること、保存後の全行再読込、元23ファイル・修復後26ファイルのSHAを検証した。課題・分割・順序・問題文・履歴・編集を保持し、除外は0例。
- 限界: 修正後の比較とinference v2の全出力内容の検証は未実施。今回の92 traceの照合を比較出力の全ファイル検証と混同しない。

## 実験構成・モデル説明

Gemma 4 31Bに外部課題の編集操作を予測するLoRA（低ランクの重み更新による追加学習）を適用する。問題文、読み取ったコード、過去の編集を入力し、現在の編集ツール呼び出しと引数だけを予測対象とする契約である。v11は2,047学習例、101開発例、1 epoch・128更新を終えている。adapter有無で問題文、生成設定、採点条件を維持して比較する。生成は最大8,192トークン、thinking budget 4,096、temperature 0.2、top_p 0.95。

## 分析結果

### 同じ46課題での挙動

未着手課題を失敗へ加算していない。

| 観測項目 | adapterなし | adapterあり |
| --- | ---: | ---: |
| 解決課題数 | 19 | 2 |
| 最終patchが空の課題数 | 5 | 30 |
| 所要時間の中央値、秒 | 223.9 | 481.5 |
| read_file呼び出し数 | 343 | 751 |
| edit_file呼び出し数 | 145 | 407 |
| write_file呼び出し数 | 57 | 1 |
| run_command呼び出し数 | 466 | 1 |
| edit/writeに対するエラー応答数 | 22 | 346 |
| old_stringとnew_stringが同一の編集数 | 1 | 278 |
| 同一内容への編集があった課題数 | 1 | 23 |
| 同一課題内の完全一致するツール名・引数の再呼び出し数、初回を除く | 108 | 1,016 |
| 同じ操作を5回以上行った課題数 | 3 | 29 |
| 1回の出力が8,192トークン上限へ到達した呼び出し数 | 0 | 20 |

adapterありの28課題は時間上限、7課題はターン上限等へ達した。共通46課題では改善0、退行17。

- `requests_7505`: adapterなしは解決。adapterありはread 14回、edit 29回、submit 15回となり、置換対象の不一致などのエラー後も操作を繰り返した。
- `fastapi_12942`: adapterなしは解決。adapterありはツールを呼ぶ前に1回の生成が8,192トークンへ達し、`<|"|>`の反復を含む長い出力となった後、時間上限へ達した。
- `fastapi_14372`: adapterなしは解決。adapterありではコードブロックを重複して挿入する挙動が見られ、時間上限へ達した。
- `fastapi_14099`: adapterありは80ターンでread 40回、edit 39回、submit 1回。adapterなしも失敗しているため、この例自体を退行とは数えない。

ツール予算に達した後にエラーを返し、ターンまたは時間上限まで継続する挙動は、両条件に共通する既存実行系の動作である。その存在だけをadapter固有の不具合とは扱わない。

### 学習対象が広がる原因

[tokenize_edit](../../experiments/exp005_external_rebench_edit_sft/data_pipeline.py)は、最後の`<|turn>model`の後に現れる最初の`<|tool_call>`から、最後の`<tool_call|>`までを損失対象にする。

一方、固定したGemmaの[chat_template.jinja](../../experiments/exp005_external_rebench_edit_sft/artifacts/tokenizer_input_20261023/serving/chat_template.jinja)は、assistantによるツール呼び出しとツール応答が継続する場合、毎回新しいmodel turnのヘッダーを出さない。そのため、処理が期待する「最後のmodel turn」と「最後の編集操作」は一致しない。

最小の再現入力は、system、user、read_file、読み取り応答、最後のedit_fileの5メッセージである。実際のテンプレートではmodel turnヘッダーは1個になり、現在のコードはread_fileと読み取り応答も損失対象に含めた。空のthought区間を差し込む位置も最後の編集直前ではなく、最初の読み取り直前になる。

従来の[テスト](../../experiments/exp005_external_rebench_edit_sft/tests/test_edit_sft.py)の`CharacterTokenizer`は、assistantメッセージごとに新しいmodel turnヘッダーを作っていた。この簡略化によって本物のテンプレートとの差を検出できなかった。既存の保存入力検査も、長さ、token ID、件数、分割、ハッシュ等を検査するが、ラベルが現在の編集だけを覆うかまでは確認していない。

### 実際の保存済み教師での確認

同一課題の先頭5編集例を、固定tokenizerのtoken ID対応表で確認した。最後のtool callの境界をトークン単位で数え、その前に損失対象となっている読み取りとツール応答を確認した。

| edit_index | 現在の損失対象トークン数 | 最後の編集のトークン数 | 余分な対象数 | 対象のread呼び出し数 | 対象のツール応答数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 2,148 | 867 | 1,281 | 1 | 1 |
| 1 | 3,995 | 143 | 3,852 | 2 | 3 |
| 2 | 2,939 | 551 | 2,388 | 2 | 3 |
| 3 | 4,897 | 397 | 4,500 | 3 | 5 |
| 4 | 5,096 | 148 | 4,948 | 3 | 5 |

表は原因調査時点の5例の事実である。その後の全件再構築では、損失対象は全2,148例の合計で6,664,447トークンから584,096トークンになった。入力文脈と編集内容を保持し、現在の編集だけを対象にした結果であり、例の削除による減少ではない。

- training input v1のmanifest SHA-256: `1de2872ed703b946d9385af775e31a597a43ff59141acfbfc085f043e9c26d78`。v11の契約で固定した値と一致し、比較manifest内のcorpus情報とも一致した。
- manifestが宣言するtrain.jsonl全体のSHA-256: `3f37cb06e2df10704e217821d8168c10a6f9ff36aef68e2bdb9bb3da530a65c4`。原因調査で取得したのは先頭だけだった。その後のKaggle再構築で元入力全体のハッシュを再検証した。本文全体はローカル取得していない。
- 会話テンプレートSHA-256: `94899c0f917d93f6fe81c95744d1e8ddab2d21d39228d2e4aec1fb2a25bff413`。
- tokenizer.json SHA-256: `cc8d3a0ce36466ccc1278bf987df5f71db1719b9ca6b4118264f45cb627bfe0f`。テンプレートとともに実際の比較で固定したモデルファイル一覧と一致した。

## 解釈

実装が実験契約を満たさず、余分な入力を予測する学習になっていたことは確認できた。読み取り操作、ソースコードを含むツール応答、過去の編集を学習したことは、反復やコピーの増加と整合する。ただし、これが唯一の原因であることや、修正後に解決数が改善することまでは証明していない。

比較時のadapter適用確認、ファイルのハッシュ照合、v11の有限な損失・勾配・パラメータ更新の証拠は残る。しかし、更新や保存が成立したことは、学習対象が正しかったことを保証しない。現状の結果だけで「編集操作だけを学習する方法」に効果がないとは判断できない。

現在のv11や95ステップのcheckpointは、同じ不適切なラベルによる学習を含む。修正版の検証には固定ベースモデルからの再学習が必要で、checkpointの続きを回すだけでは条件を修復できない。

## 関連ファイル

- [実験結果](../../experiments/exp005_external_rebench_edit_sft/result.md)、[metrics](../../experiments/exp005_external_rebench_edit_sft/metrics.json)、[時系列記録](../../experiments/exp005_external_rebench_edit_sft/SESSION_NOTES.md)
- [調査コード](../../studies/exp005_implementation/investigate_adapter_20261102.py)
- [92 traceの取得・ハッシュ照合](../../experiments/exp005_external_rebench_edit_sft/artifacts/adapter_investigation_20261102/trace_receipt.json)、[挙動集計](../../experiments/exp005_external_rebench_edit_sft/artifacts/adapter_investigation_20261102/trace_analysis.json)
- [実テンプレートでの最小再現](../../experiments/exp005_external_rebench_edit_sft/artifacts/adapter_investigation_20261102/mask_reproduction.json)
- [保存教師の取得証拠](../../experiments/exp005_external_rebench_edit_sft/artifacts/adapter_investigation_20261102/training_sample_receipt.json)、[保存教師のラベル照合](../../experiments/exp005_external_rebench_edit_sft/artifacts/adapter_investigation_20261102/training_sample_analysis.json)

## 次のアクション

2026-11-02追記（Kaggle全件検証後）: 下記3も完了し、保存済み全2,148例を内容・課題・分割を保持して再構築した。元入力と修復後出力の全ファイルSHA、全行の保存後再読込、現在の編集だけのlabelsを検証し、除外は0件。再学習と比較は未実施。[全件検証証拠](../../experiments/exp005_external_rebench_edit_sft/artifacts/corpus_repair_20261102/assessment.json)を参照する。

2026-11-02追記: ユーザーの修正指示により、下記1・2のコード修復と検査を実施した。最後のassistantを空にして得たprefixとの照合に切り替え、学習前の編集内容・ラベル範囲・template SHAの検証も追加した。実験テスト802件と固定tokenizerによる12ケースが通過し、旧形式の保存教師5例は読込時に拒否した。このコード修正時点では保存済み全教師の再構築と再学習は未実施だった。現在の次アクションは[実験記録](../../experiments/exp005_external_rebench_edit_sft/README.md)、修復証拠は[実行記録](../../experiments/exp005_external_rebench_edit_sft/artifacts/edit_supervision_repair_20261102/assessment.json)を参照する。以下は調査時に定めた手順を保持する。

1. 最後のassistantの編集メッセージを、実際のテンプレート上の構造に基づいて特定する。会話全体の単純な最終マーカー検索だけに依存しない。空のthoughtを置く位置も併せて直す。
2. 実際の固定テンプレートを用い、過去の編集が0・1・複数ある場合、ツール応答、本文中の特殊マーカーを含む場合を検査する。現在の編集以外にラベルが付かないことを検証する。
3. Kaggle上で保存済み教師の全2,047学習例・101開発例を再構築・検査する。問題文、編集内容、分割、採用した課題を維持できるか照合する。文脈の変更で長さや採用例に変化が出る場合は別途記録し、黙って比較条件を変更しない。
4. 修復・全件検査の証拠とGPU枠を確認し、再学習の承認後に固定ベースから学習する。v11と213結果は不具合の証拠として保持し、新adapterの比較結果へ混ぜない。対照側を再利用する場合も条件と入力の一致を改めて確認する。
