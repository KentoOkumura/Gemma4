---
title: Gemma 4 公開課題の検証方針と提出仕様
date: '2026-10-09'
types: [survey]
hypotheses: []
experiments: []
topics: [validation, submission]
status: final
summary: 公開129課題を開発評価に使い、環境確認を別記録する。公式規約を取得し、agent ZIPの静的検証・履歴記録に対応した。
---

# Gemma 4 公開課題の検証方針と提出仕様

## 結論

ユーザーは公開129課題すべてを開発評価に使う方針を選択した。失敗・未完了を分母から外さず、gold patchによる環境確認を分離する。追加学習を始める前に学習・評価分割を決める。[現行の検証方針](../03_validation.md)

規約は認証済みKaggle API経由で取得できた。提出はエージェント設定を含むZIPであり、CSVの固定行数・ID列は不要。公式wheelのschemaと上限を確認して、リポジトリの静的検証と履歴記録を対応させた。[規約](../official/rules.md)・[ZIP検証](../official/submission.md)

## 調査目的

初期セットアップで残った、規約本文、開発評価の課題集合、CSV向け自動化とZIP提出の不一致を解消する。実験候補やモデル構成の採否を決める調査ではない。

## 対象と証拠範囲

- 対応する上位仮説: なし
- 対象実験: なし
- 入力: 公式ページ10件、公開Notebook 6件、Discussion 7件、公式wheel 2件。公開課題の件数・項目・SHAは[データ仕様](../04_data.md)と[セットアップ記録](../official/setup.md)を参照。
- 評価方法: 公開原文・Notebookのコードと保存出力・公式パッケージ実装の静的調査。取得したNotebookは実行していない。
- 判断できないこと: 自分のエージェントの解決率、実行時間、hidden評価での動作、追加学習の効果。モデル推論・学習・Kaggle提出は行っていない。

## 公開Notebook

高vote順の6件をKaggle CLIで取得した。Notebookとmetadataは[保存一覧](../notebooks/README.md)から辿れる。取得時点の順位であり、性能順位ではない。

| Notebook | 今回確認した範囲 |
| --- | --- |
| [Getting Started / Ryan Holbrook](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent) | 公式wheelを使う構成、ZIP生成、Evaluatorによる課題別結果。評価例は `tasks[:2]` の動作確認で、独立したCV分割の提案ではない |
| [Gemma EDA Baseline / Roman Rozen](https://www.kaggle.com/code/romanrozen/gemma-eda-baseline-for-a-start-lb-top-1) | 公開課題の構造・件数確認とagentパッケージ作成 |
| [Budget Fit Single Agent](https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent) | agent設定、samplingや指示の調整、ZIP構成 |
| [Black Cat SWE Agent](https://www.kaggle.com/code/lucifer19/black-cat-swe-agent-pack-instinct) | agent用指示・設定・パッケージ作成の例 |
| [Walkthrough First Submission](https://www.kaggle.com/code/zhukovoleksiy/gemma-4-walkthrough-first-submission) | 公式compile/validation API、環境不備とLoRA関連の過去報告。過去版の不具合を現在版の確定事実としない |
| [Gemma 4 Superagent](https://www.kaggle.com/code/matterhorn3838/gemma-4-superagent) | agent構成とZIP生成の例 |

今回の6件から、未使用のholdout（調整に使わない評価集合）やk-fold CVを共通標準とする根拠は得られなかった。Notebookのタイトルにある順位や推奨値を、自分の環境で検証した結果としては扱わない。

## Discussionからの証拠

[保存一覧](../discussions/README.md)に本文・取得時点の全コメントをMarkdownと未整形JSONで保存した。

| 出典 | 発言者・内容 | 今回の扱い |
| --- | --- | --- |
| [746250: agent experiments](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/746250) | Ayush Thakur。129課題を共通分母とし、error・incompleteも含めて比較。同一baselineの反復で解決数が変動 | 全129件の分母と反復変動を記録する。参加者の局所的な時間設定を公式上限にしない |
| [747168: teacher comparison](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747168) | Ruijie Zhu。環境修復後の124課題などで比較。再実行時に解決した課題が入れ替わると報告 | 任意の除外集合を無条件に継承せず、自分の環境で監査する。外部teacherの比較結果は提出モデルの許可を意味しない |
| [744370: gold patch / FastAPI](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/744370) | 公開FastAPI環境での失敗報告。staff Ryan Holbrookはhidden課題でgold patch成功率100%を確認したと回答 | 公開環境の不具合とhidden評価器を区別する |
| [747248: gold patch failures](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747248) | 参加者が公開課題のgold patch失敗を報告。hiddenでも同じとする推測は公式確認ではない | 失敗理由を記録する。参加者の推測を仕様にしない |
| [746008: 60 or 120 tasks](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/746008) | staff Ryan Holbrook。各提出でpublic/privateの両方のhidden課題を評価すると回答 | Public LBだけを採点時の計算対象と考えない |
| [743663: patch validation time](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743663) | staff回答。パッチ検証は12時間枠の外。パッチ未生成の課題は0点で検証を省略 | 生成時間と検証時間を別に扱う |
| [747696: time budget and thinking](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747696) | 参加者が129課題で設定比較と反復結果を報告。ローカルハードウェア上の時間を測定 | 同一環境・同一課題で比較し、ローカル実測と公式LBを混同しない |

## 解釈と実装への反映

全129課題による開発評価は公開比較例と整合する。一方、それを繰り返し最適化した結果は未使用課題への汎化性能ではない。gold patch確認、全課題の分母、課題別の失敗分類を固定し、少数の解決数差から即座に採否を決めない。

ZIP向けに `submission.format` を導入した。CSV専用の `id_column`、`n_folds` などは用途に応じて明示的なnullを認める。Notebookセッション時間の未確認値を、公式の合計12時間予算で埋めてはいない。実験の実行環境を決める際に確定する。

## 関連ファイル

- [公式規約と取得原文](../official/rules.md)
- [検証方針](../03_validation.md)
- [ZIP検証の仕様・公式wheelのSHA](../official/submission.md)
- [ZIP検証・履歴の回帰テスト](../../tests/test_agent_submission.py)
- [公開Notebook保存先](../notebooks/gemma-4-developer-agent/)
- [Discussion保存先](../discussions/gemma-4-developer-agent/)

## 次のアクション

最初の実験を承認した段階で、選んだagent構成と比較条件を実験契約へ記録し、公式compile・環境確認・129課題の開発評価をKaggleで行う。本調査では実験番号の採番や実行を行っていない。
