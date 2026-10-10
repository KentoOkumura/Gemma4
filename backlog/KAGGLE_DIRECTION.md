# Kaggle 方針

## 参照する前提

- 機械可読なコンペ設定、データパス、validation、submission、Kaggle runtimeは[`project.yml`](../project.yml)を正とする。
- コンペの公式情報と制約は[`docs/01_competition.md`](../docs/01_competition.md)、評価指標は[`docs/02_metric.md`](../docs/02_metric.md)、CV設計とリーク確認は[`docs/03_validation.md`](../docs/03_validation.md)、データ仕様は[`docs/04_data.md`](../docs/04_data.md)を参照する。
- 保存場所、記録責務、ユーザー判断、用語の規則は[`AGENTS.md`](../AGENTS.md)、コンペ固有の略語とリポジトリ内の管理用語は[`docs/glossary.md`](../docs/glossary.md)を正とする。
- このファイルは、現在の重点、比較基準、検証中の上位仮説、未着手候補の索引だけを管理する。

## 現在の重点

公開129課題を使う[検証方針](../docs/03_validation.md)に従い、Budget-Fit Single Agentを固定して最初の比較基準を作る。[候補詳細](budget_fit_baseline.md)に参照版、評価範囲、受け入れ条件を記録した。exp001への移行・実装はローカル作業ツリーで進行中であり、今回の並行候補の追加とは別変更として保存する。この索引の保存版には、移行前の候補を残す。

問題文に基づく修正前後の確認は、実装承認を受けて[`exp002_issue_reproduction_verification`](../experiments/exp002_issue_reproduction_verification/)へ移行した。公開v19の構成再現は未着手表を参照する。どちらもexp001の完了・スコア・生成パッチを着手条件にせず、固定した設定と評価コードから独立に実装・評価できる。exp001との優劣は双方の証拠が揃ってから判断する。

公開データの修正事例を参照する[`public_fix_retrieval`](public_fix_retrieval.md)は、評価対象と同じリポジトリを全件除外し、対象コードを読んだ後にBM25で1回検索する設計に確定した。公開129課題で参照なし／ありを比較する。実験化は未承認。

### 現行の比較基準

exp002は公開129課題の保存済みパッチを修復済み環境で比較し、ユーザーが比較実験の完了と指示変更の採用保留を判断した。[比較と限界](../experiments/exp002_issue_reproduction_verification/result.md)を参照する。exp001の比較証拠はローカルの `experiments/exp001_budget_fit_baseline/` で別作業として管理する。数値は各実験の`metrics.json`、証拠への参照と解釈は`result.md`を正とする。

## アイデアバックログ

この節と`backlog/`の作成・更新・削除は`kaggle-strategy`の手順で行う。上位仮説は複数の未着手候補・実験を束ね、各`backlog/<candidate>.md`は1回の実験として実施できる具体的な設計を保持する。

### 検証中の仮説

| 仮説ID | 仮説 | 対応する未着手候補 | 対応する実験 | 残っている問い |
| --- | --- | --- | --- | --- |
| `HYP-20261009-01` | 追加学習なしのGemma 4で、探索・編集・検証の手順を変更すると、同じ課題集合・評価環境・実行制限でBudget-Fit基準より解決数を増やせるか。 | [`budget_fit_baseline`](budget_fit_baseline.md) | [`exp002_issue_reproduction_verification`](../experiments/exp002_issue_reproduction_verification/) | 修復済み環境で保存パッチの比較を終了し、指示変更の採用は保留。反復時の変動、他の手順変更、公式hidden評価への転用は未検証。 |
| `HYP-20261009-02` | 追加学習なしのGemma 4で、解析担当・実行経路の追跡・専用編集処理を組み合わせた構成は、各構成の生成設定と実行制限を含めて比較したとき、同じ公開課題と採点条件でBudget-Fitより解決数を増やせるか。 | [`v19_reference_reproduction`](v19_reference_reproduction.md) | - | 公開v19の再現、共通採点条件での構成全体の比較、反復変動、合計生成予算への適合、個々の処理の寄与は未検証。 |
| `HYP-20261010-01` | 公開データのコード・修正事例を推論時に検索して参照すると、同じモデル・評価課題・実行制限で、参照しない構成より別リポジトリの課題の解決数を増やせるか。 | [`public_fix_retrieval`](public_fix_retrieval.md) | - | 他リポジトリの事例をBM25で取得・利用する効果、追加情報による得失、別方式・グラフ利用の寄与、反復変動、公式hidden評価への転用は未検証。 |

### 未着手バックログ

| 優先度 | 対応仮説 | アイデア | 短い要約 | 主な先行条件 / 依存 | 状態 |
| --- | --- | --- | --- | --- | --- |
| P1 | `HYP-20261009-01` | [`budget_fit_baseline`](budget_fit_baseline.md) | Budget-Fitの保存済み構成を固定し、公開129課題の解決数・失敗理由・実測時間を後続比較の基準として記録する。 | Kaggleの公式データ・指定モデル・wheelhouse、L4×4実行環境 | `設計可能・実験化未承認` |
| P2 | `HYP-20261009-02` | [`v19_reference_reproduction`](v19_reference_reproduction.md) | 公開v19の11ファイルと元の7.5分設定を保持して全129課題を評価する。 | 保存済み公開ソース・共通評価環境。P1とexp001の完了待ちは不要。 | `設計可能・実験化未承認` |
| P2 | `HYP-20261010-01` | [`public_fix_retrieval`](public_fix_retrieval.md) | 対象コード読解後に他リポジトリの修正事例をBM25で1回検索し、全129課題で参照なしと比較する。 | 公開事例・評価対象snapshot・指定モデル・共通評価環境。既存実験の完了・採否は条件にしない。 | `設計可能・実験化未承認` |
