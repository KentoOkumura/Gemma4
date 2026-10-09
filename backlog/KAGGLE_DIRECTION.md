# Kaggle 方針

## 参照する前提

- 機械可読なコンペ設定、データパス、validation、submission、Kaggle runtimeは[`project.yml`](../project.yml)を正とする。
- コンペの公式情報と制約は[`docs/01_competition.md`](../docs/01_competition.md)、評価指標は[`docs/02_metric.md`](../docs/02_metric.md)、CV設計とリーク確認は[`docs/03_validation.md`](../docs/03_validation.md)、データ仕様は[`docs/04_data.md`](../docs/04_data.md)を参照する。
- 保存場所、記録責務、ユーザー判断、用語の規則は[`AGENTS.md`](../AGENTS.md)、コンペ固有の略語とリポジトリ内の管理用語は[`docs/glossary.md`](../docs/glossary.md)を正とする。
- このファイルは、現在の重点、比較基準、検証中の上位仮説、未着手候補の索引だけを管理する。

## 現在の重点

公開129課題を使う[検証方針](../docs/03_validation.md)に従い、Budget-Fit Single Agentを固定して最初の比較基準を作る。[候補詳細](budget_fit_baseline.md)に参照版、評価範囲、受け入れ条件を記録した。現在はバックログ化までで、実験化・実行は未承認。

### 現行の比較基準

実験開始前のため、比較基準はまだない。数値は各実験の`metrics.json`、証拠への参照と解釈は`result.md`を正とする。

## アイデアバックログ

この節と`backlog/`の作成・更新・削除は`kaggle-strategy`の手順で行う。上位仮説は複数の未着手候補・実験を束ね、各`backlog/<candidate>.md`は1回の実験として実施できる具体的な設計を保持する。

### 検証中の仮説

| 仮説ID | 仮説 | 対応する未着手候補 | 対応する実験 | 残っている問い |
| --- | --- | --- | --- | --- |
| `HYP-20261009-01` | 追加学習なしのGemma 4で、探索・編集・検証の手順を変更すると、同じ課題集合・評価環境・実行制限でBudget-Fit基準より解決数を増やせるか。 | [`budget_fit_baseline`](budget_fit_baseline.md) | - | まず基準構成の解決数と失敗理由を測る。変更案との比較、反復時の変動、公式hidden評価への転用は未検証。 |

### 未着手バックログ

| 優先度 | 対応仮説 | アイデア | 短い要約 | 主な先行条件 / 依存 | 状態 |
| --- | --- | --- | --- | --- | --- |
| P1 | `HYP-20261009-01` | [`budget_fit_baseline`](budget_fit_baseline.md) | Budget-Fitの保存済み構成を固定し、公開129課題の解決数・失敗理由・実測時間を後続比較の基準として記録する。 | Kaggleの公式データ・指定モデル・wheelhouse、L4×4実行環境 | `設計可能・実験化未承認` |
