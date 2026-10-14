---
title: 公開v19の提出成功と再現提出の時間超過の比較
date: '2026-10-14'
types:
- analysis
hypotheses:
- HYP-20261009-02
experiments:
- exp003_v19_reference_reproduction
topics:
- submission
- reproducibility
- execution-time
status: final
summary: 公開ZIPとの完全一致を再確認したが、作者の採点済み実行との差は未特定。時間設定の短縮を必須とした推奨を撤回し、確認済み事実と未取得の実行証拠を整理した。
---

# 公開v19の提出成功と再現提出の時間超過の比較

作成日: 2026-10-14

## 結論

作者の成功と今回の時間超過を分けた原因は特定できていない。今回の提出ZIPは作者の公開再配布ZIPと完全一致する。一方、作者の実際の採点済みVersion 1は取得できず、Public LB 0.17は作者の説明を根拠とする。元の採点済み生成物・実行ログとの独立した照合は未実施である。

以前の「再提出には時間予算の見直しが必要」という推奨は撤回する。時間制限の短縮は選択肢だが、原設定の再現契約を変更するため、原因調査から必然的に導かれる修正ではない。今回の調査終了は実験の完了・採否や上位仮説の判断を意味しない。

## 調査目的

ユーザーの「参照元の公開ノートブックは正しく提出できているのはなぜですか？」に対し、提出物の違い、採点証拠、主催者の説明を照合する。公開開発課題と非公開課題の違いだけでは、作者と当方の二つの公式提出の成否差を説明できない点を明確にする。

## 対象と証拠範囲

- 対応する上位仮説: `HYP-20261009-02`
- 対象実験: [exp003_v19_reference_reproduction](../../experiments/exp003_v19_reference_reproduction/README.md)。上位仮説 `HYP-20261009-02` は継続中。
- 入力: 作者のソース公開Notebookの再取得、当方の提出出力監査、submission ref 57107835のAPI詳細、関連Discussion本文・全コメントのAPI取得。
- 方法: ZIPと全11ファイルのSHA照合、作者の記述と独立確認の区別、参加者報告と主催者回答の区別。
- 判断できないこと: 作者の元提出の実際の実行時間・環境、今回の非公開実行で停止した課題・工程、両実行の差の原因。

## 実験構成・モデル説明

今回の公式提出は、固定した元ZIPをCPU Notebookから出力するだけの構成である。公開129課題を実行した推論Notebookや、途中から再開する処理は提出ZIPへ追加していない。公開元の課題ごとの7.5分制限、解析担当のsub-agent、専用編集skill、生成設定を保持した。仕様は[実験契約](../../experiments/exp003_v19_reference_reproduction/requirements.md)と[config](../../experiments/exp003_v19_reference_reproduction/config.yaml)を正とする。

## 分析結果

### 提出物と成功証拠

- [作者のソース公開Notebook](https://www.kaggle.com/code/yiyu0716/g4-v19-complete-harness-source)を再取得し、公開ZIPと当方の提出ZIPが一致することを再確認した。SHA等は実験metricsと照合証拠を正とする。
- 同Notebookは、[元の採点済みVersion 1](https://www.kaggle.com/code/yiyu0716/g4-pack-yiyu-v19-fixed-trace-t7p5?scriptVersionId=356344238)が7.5分条件でPublic LB 0.17だったと説明している。ソース公開Notebook自体のスコアではない。作者は再実行で同じLBになる保証もしていない。
- 元Version 1のAPI取得は404で失敗した。これは取得できなかったという事実であり、削除・非公開化などの理由を特定したものではない。公開ZIPと採点済みZIPの同一性については作者の説明に依存する。
- 当方のCPU Notebookは正常終了し、固定ZIPの出力監査にも通過した。公式submissionのAPI詳細には許容実行時間超過のエラーがあり、スコアは空である。停止工程・実行時間の内訳は返されていない。

### 同時期の一次情報

| 出典 | 確認できたこと | 限界 |
|---|---|---|
| [12時間制限についての質問](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748618)（2026-10-12、Marco Pereira） | 同じ申告上限の50 tool calls・15分で10月5日は0.13、10月8日と10日は時間超過だったとの報告 | 参加者報告。ZIP全体の一致や今回と同じ原因は未確認。取得時点で原因を説明する主催者回答なし |
| [採点設定への質問](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748428)（Ryan Holbrook、comment 3537307 / 3537362） | eval_configはagent実行中に適用され、パッチ検証の設定とは別。公開側と非公開側は同じsandboxでもwheelが異なるとの回答 | 作者の提出から当方の提出までに環境が変更された証拠ではない |
| [Kaggle Errorと待ち行列の更新](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519)（Ryan Holbrook、comment 3536449） | 待ち行列の時間は12時間制限に含まれず、agentは非公開課題全体を実行するとの回答 | 待機を含む提出から終了までの時間を、agent実行時間として扱えない。待ち行列由来のKaggle Error修復告知は今回のエラー原因の証明ではない |

### 公開課題の実測時間の扱い

当方の公開129課題の生成pipeline合計は約11時間55分だった。ただし公開・非公開の課題や依存関係は異なり、この値は今回の非公開実行時間ではない。「時間の余裕が小さそう」という懸念には使えても、作者の公式提出が成功し当方が失敗した理由を示す証拠にはならない。

### 公開129課題の実行時間分布（2026-10-14追加）

全体の分布、課題内容別・既存EDA分類別の分析、図と課題別CSVは、[既存EDAのexp003実行時間節](gemma4-public-eda-exp001-errors_20261010.md#exp003の公開課題の実行時間)へ統合した。時間の定義・数値・分析上の限界は同節を正とする。

## 解釈

- 確認できたこと: 公開再配布ZIPの改変や、再開用Notebookの混入は見つからない。CPUのZIP作成工程の失敗でもない。
- 修正した判断: 7.5分設定が今回の原因で、短縮が必須とする断定は証拠不足。別参加者の報告も、申告された時間・呼出し上限だけでは成否を説明できないことを示す。
- 未解決: 確率的生成による処理経路・所要時間の変動、採点環境・処理速度などは候補だが、いずれも今回の原因として未確認。非公開課題が作者の実行時から変更されたとする証拠もない。

## 関連ファイル

- [結果の解釈](../../experiments/exp003_v19_reference_reproduction/result.md)、[metrics](../../experiments/exp003_v19_reference_reproduction/metrics.json)、[時系列](../../experiments/exp003_v19_reference_reproduction/SESSION_NOTES.md)
- [再取得とZIP照合](../../experiments/exp003_v19_reference_reproduction/artifacts/reference_timeout_check/access_and_source_comparison.json)、[当方の提出監査](../../experiments/exp003_v19_reference_reproduction/artifacts/submission_v1/result_audit.json)、[エラー本文](../../experiments/exp003_v19_reference_reproduction/artifacts/submission_v1/terminal_api_20261014.json)
- 調査用スクリプト: [元Version・公開ソースの取得](../../experiments/exp003_v19_reference_reproduction/artifacts/check_original_version_access.py)、[Discussion取得](../../experiments/exp003_v19_reference_reproduction/artifacts/read_timeout_topics.py)
- Discussionの未整形API入力は実験の `artifacts/reference_timeout_check/topic_748618.json`、`topic_748428.json`、`topic_747519.json` に保存（Git対象外）。

## 次のアクション

原因特定に必要なのは、作者の採点済みVersion 1の実行証拠と、当方のsubmission refに対応する非公開実行の開始時刻・停止工程・適用された環境の情報である。取得できない限り原因は未特定として扱う。主催者・作者への連絡、時間設定の変更、新しい提出は本調査では行っていない。設定短縮や同一ZIPの再提出は原因が判明した修正とは区別し、追試の方針としてユーザーの判断を仰ぐ。
