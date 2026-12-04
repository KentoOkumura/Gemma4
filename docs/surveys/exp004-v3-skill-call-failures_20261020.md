---
title: exp004 v3停止後のskill呼び出し失敗調査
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
summary: v3の完了16課題で467要求中247回が制御処理前に拒否され、公式検査で全件再現。220操作の計数・探索制限は整合した。修正済みdecoderより手前の引数欠落・混入が残り、生のモデル出力がないためモデル生成とparserの責任分界は未確定。
---

# exp004 v3停止後のskill呼び出し失敗調査

作成日: 2026-10-20

## 結論

後続の[生出力による単独診断](exp004-raw-call-diagnostic_20261020.md)で、再現した4件がモデル生成段階で崩れていることを確認した。本レポートはv3停止直後に保存できた証拠と、その時点の判断を保持する。

主な失敗箇所は、制御スクリプトを起動する前のskill呼び出しである。`skill_name`・`file_path`が外側の必須キーとして届かず、同じ壊れた引数の再試行が続いていた。今回のv3で追加した`args.request`の読み取り処理には、この失敗を修復する機会がない。

v3のsystem instructionとskill本文は実際のtraceへ反映されており、旧版が実行された問題ではない。正常な外側引数で到達した操作の記録は、公式消費回数と一致し、12回・20回での探索終了や追加読解2回の制限にも不整合は見つからなかった。この事実だけで課題全体の制御が成立したとは評価しない。

## 調査目的

2026-10-20にユーザーがv3を停止した後、呼び出しエラーの発生箇所、v3の修正が届く範囲、次に確認すべき事項を調べる。精度改善の採否や全129課題の比較は扱わない。

## 対象と証拠範囲

- 対応する上位仮説: なし
- 対象実験: `exp004_budget_control_local_edit`、候補のKaggle version 3。
- 入力データ・生成物: 停止後の[出力manifest](../../experiments/exp004_budget_control_local_edit/artifacts/kaggle_inference_v3/artifacts/budget_control_local_edit/manifest.json)、初回attemptのtrace・result・control_evidence、保存済みsource。
- 評価方法: 配置済みsourceのSHA照合、checkpointに列挙された669ファイルのSHA照合、完了16課題の全script要求の集計、固定Google ADK 1.36.1の検査処理によるオフライン再実行。取得した候補出力690ファイルの一覧とSHAは[取得監査](../../experiments/exp004_budget_control_local_edit/artifacts/kaggle_inference_v3/download_audit.json)を参照。
- このレポートからは判断できないこと: parserへ渡る前の生成テキストは保存されていない。モデルが壊れた形式を出したのか、vLLMによる変換で崩れたのかは確定できない。未終了課題、全129課題の性能、hidden評価も判断できない。

## 実験構成・モデル説明

学習は行わず、固定Gemma 4モデルが公開課題に対するパッチを生成する。対照はexp001構成を保持し、候補には単一skillを通じた固定操作、探索回数の制御、SEARCH/REPLACEによる局所編集を加えた。v3では操作オブジェクトを`args.request`へ直接渡し、公式wrapperが文字列化したデータを安全に読む処理と、完全な呼び出し例を追加した。

実際の経路は「モデル生成 → vLLMの引数変換 → 公式skill引数検査 → skill/script検索 → 制御スクリプト → 操作実行」。今回の247回の拒否は、制御スクリプトへ入る前に起きている。モデル、sampling、操作・時間制限、評価環境は[実行済みv3のsource archive](../../experiments/exp004_budget_control_local_edit/assets/execution_v3_source_manifest.json)へ固定した。

## 分析結果

停止後の出力では16課題が終了し、解決2件、時間切れ8件だった。17件目`requests_7309`は初回attemptの開始記録だけがあり、終了結果がない。この開始記録を保持し、未開始として成功するまでやり直さない。主指標の分母129は維持する。

467回の`run_skill_script`要求のうち247回が実行前に拒否され、220回が内部操作へ到達した。拒否の内訳は次のとおり。

| 公式検査で観測した失敗 | 回数 | traceで確認した例 |
|---|---:|---|
| `skill_name`欠落 | 120 | `file_path`の文字列へ次の引数名が混入 |
| `skill_name`・`file_path`の両方が欠落 | 109 | 両キーを`args`の内側へ配置 |
| `file_path`欠落 | 1 | キーが`},file_path`に変化 |
| skill名不一致 | 17 | 値が`「budget-control」`となり括弧まで含む |

例えば`requests_7505`のstep 6では、外側引数が次の形になっていた。`skill_name`という独立したキーは存在しない。

```json
{
  "args": {"request": {"op": "read", "path": "src/requests/models.py", "start": 150, "end": 170}},
  "file_path": "scripts/control.py`,skill_name:"
}
```

直前のscript要求と同じ引数で失敗を繰り返した回数は163回。固定版の公式`RunSkillScriptTool.run_async`へ記録済み引数を渡すと、247件すべてで同じエラー応答を再現した。これはログの単なる表示異常ではない。[再実行の証拠](../../experiments/exp004_budget_control_local_edit/artifacts/validation_replay_v3.json)を参照。

到達した220操作は公式の予算消費と一致した。操作応答から、探索終了後の再開禁止、12回・20回の切り替え、追加読解の上限も照合した。`control_established: true`は、こうした操作記録の整合性に関する限定的な診断であり、すべての呼び出しが成功したことや、課題の解決を保証する表示ではない。

別の問題として、到達した220操作の応答すべてに`sitecustomize`の`wrapt`欠損警告が付いていた。操作結果自体は返っており、上記の必須引数欠落とは別の段階で起きている。旧v2でも579操作で同じ警告が観測されており、v3だけの新しい現象ではない。この警告がモデルの判断や採点へ与えた影響は切り分けていない。

## 解釈

- 支持されたこと: v3が実行され、公式引数検査の段階で壊れた外側引数が拒否されること。操作まで届いた記録の計数と探索制限が整合すること。
- 否定されたこと: `args.request`のdecoderと呼び出し例を直すだけで、実モデルの呼び出し不成立が解消されたという見方。
- 未解決: モデルの生成段階とvLLMの引数変換段階のどちらで文字列終端・括弧・キーが崩れたか。今あるtraceは変換後の引数であり、どちらか一方のバグと断定しない。

ローカル54テストは、正しい入力の変換、状態維持、危険な式の拒否などを確認していた。実モデルが外側の必須引数を正しく生成することまでは検証しておらず、今回の失敗を防ぐ受け入れ確認として十分ではなかった。探索制限や局所編集そのものの性能仮説を、この途中結果だけで棄却しない。

## 関連ファイル

- 実験記録: [result.md](../../experiments/exp004_budget_control_local_edit/result.md)、[metrics.json](../../experiments/exp004_budget_control_local_edit/metrics.json)、[SESSION_NOTES.md](../../experiments/exp004_budget_control_local_edit/SESSION_NOTES.md)。
- 調査コード: [全要求の集計と制御照合](../../studies/exp004_execution/investigate_v3.py)、[公式検査の再実行](../../studies/exp004_execution/replay_v3_validation.py)、[呼び出し例の抽出](../../studies/exp004_execution/inspect_v3_examples.py)。
- 構造化した結果: [investigation_v3.json](../../experiments/exp004_budget_control_local_edit/artifacts/investigation_v3.json)、[環境警告](../../experiments/exp004_budget_control_local_edit/artifacts/environment_warning_v3.json)。
- 拒否処理の一次資料: [固定Google ADK source](../../experiments/exp004_budget_control_local_edit/assets/google_adk_skill_toolset_v1.36.1.py.txt)。

## 次のアクション

現在の次アクションは[単独診断後の判断](exp004-raw-call-diagnostic_20261020.md#次のアクション)を参照する。以下はv3停止直後の提案で、記録機能の追加と1課題診断は後続で実施済み。

当時の提案: 同じ構成でのGPU再実行は推奨しない。次の修正を決める前に、解析前のモデル出力と解析後の引数を対応づけて保存する診断を用意し、外側の呼び出し形式とエラー後の復帰を確認する必要がある。単に制御スクリプト内部のdecoderや指示文だけを変更して、今回の拒否まで直ったと扱わない。

`wrapt`警告の修復は評価環境へ影響する可能性があるため、呼び出し形式の変更と分けて条件を整理する。採用する変更が決まったら実験契約と生成revisionを更新し、旧v2・v3の結果を混ぜずに検証する。本調査（v3停止直後）では実験source・configの変更、追加GPU実行、対照の再生成、公式submissionは行っていない。
