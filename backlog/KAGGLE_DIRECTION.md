# Kaggle 方針

## 参照する前提

- 機械可読なコンペ設定、データパス、validation、submission、Kaggle runtimeは[`project.yml`](../project.yml)を正とする。
- コンペの公式情報と制約は[`docs/01_competition.md`](../docs/01_competition.md)、評価指標は[`docs/02_metric.md`](../docs/02_metric.md)、CV設計とリーク確認は[`docs/03_validation.md`](../docs/03_validation.md)、データ仕様は[`docs/04_data.md`](../docs/04_data.md)を参照する。
- 保存場所、記録責務、ユーザー判断、用語の規則は[`AGENTS.md`](../AGENTS.md)、コンペ固有の略語とリポジトリ内の管理用語は[`docs/glossary.md`](../docs/glossary.md)を正とする。
- このファイルは、現在の重点、比較基準、検証中の上位仮説、未着手候補の索引だけを管理する。

## 現在の重点

2026-10-14、資源・実行時間上の制約を受け、追加学習なしの次候補を編集予算の確保と局所編集をまとめた[`budget_control_local_edit`](budget_control_local_edit.md)に絞った。exp001対統合構成の2条件で組合せ全体の実益を測り、各処理の寄与を分離する中間条件は置かない。ユーザーの設計確定依頼を受け、固定操作・12回/20回の探索終了・未編集時の追加読解2回・本体差分の判定規則を確定した。実装成立は実行時に確認し、実験化・実行は未承認。

変更の伝播確認と実装を呼ぶ検証をまとめた[`change_path_verification`](change_path_verification.md)は、最初の候補の結果から必要性を判断する後続案として保留する。親は実験化時点で先行構成が比較基準として採用済みならそれを使い、それ以外はexp001とする。主症状1件・境界条件最大2件の修正前後確認と呼び出し記録、対照の再利用条件を確定した。設計確定だけでは自動着手しない。統合前の案と改訂理由は[調査レポート](../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md#実験数を減らす改訂とバックログへの引き継ぎ)を参照する。

公開データの修正事例を参照する[`public_fix_retrieval`](public_fix_retrieval.md)は確定した設計を保持して保留する。最初の候補の結果を受けて別の情報を加える仮説を優先すると判断した場合、またはユーザーが本候補を指定した場合に再開する。先行候補の成功は技術的な依存ではない。保存済みパッチから選ぶ案は調査レポートに残し、今回の必須候補には追加しない。

外部データによる追加学習は[`external_rebench_edit_sft`](external_rebench_edit_sft.md)に記録した。SWE-rebench V2のPython課題から編集操作を作り、exp001へLoRAを追加する案をP1とする。学習GPUはKaggleでL4×4、Colab ProでA100×1を選定し、現在のBF16案のColab実行には80GB版の割当を条件とした。実行先の指定がなければKaggleを使い、両環境での比較実験は追加しない。推論はKaggle L4×4、repo groupの分割は80％／10％／10％、学習は1 epoch。教師・設定・公開資料の根拠は候補詳細を参照する。未決事項はなく、資源確保とメモリの実測は先行条件・実行時確認、実験化は未承認。

### 現行の比較基準

公開129課題の実行結果はexp001・exp002へ保存されている。exp001は初回公式提出の採点結果まで取得し、ユーザーが実験の完了を判断した。[exp001の完了判断と評価条件](../experiments/exp001_budget_fit_baseline/result.md#ユーザー判断)と[exp002の比較と限界](../experiments/exp002_issue_reproduction_verification/result.md)を参照する。exp002は比較実験として完了し、指示変更の採用は保留した。数値は各実験の`metrics.json`、証拠への参照と解釈は`result.md`を正とする。

exp003は公開129課題の生成・共通再採点を終えたが、公式提出は時間超過でLB未取得。[exp003の結果](../experiments/exp003_v19_reference_reproduction/result.md)を参照し、実験完了・採否のユーザー判断とは区別する。新候補の対照はexp001とし、生成環境を揃えた比較を行う。過去の保存パッチ再採点と新しい生成性能は混同しない。

## アイデアバックログ

この節と`backlog/`の作成・更新・削除は`kaggle-strategy`の手順で行う。上位仮説は複数の未着手候補・実験を束ね、各`backlog/<candidate>.md`は1回の実験として実施できる具体的な設計を保持する。

### 検証中の仮説

| 仮説ID | 仮説 | 対応する未着手候補 | 対応する実験 | 残っている問い |
| --- | --- | --- | --- | --- |
| `HYP-20261009-01` | 追加学習なしのGemma 4で、探索・編集・検証の手順を変更すると、同じ課題集合・評価環境・実行制限でBudget-Fit基準より解決数を増やせるか。 | [`budget_control_local_edit`](budget_control_local_edit.md)<br>[`change_path_verification`](change_path_verification.md) | [`exp001_budget_fit_baseline`](../experiments/exp001_budget_fit_baseline/)<br>[`exp002_issue_reproduction_verification`](../experiments/exp002_issue_reproduction_verification/) | exp002の確認指示の採用は保留。編集予算の確保と局所編集をまとめた効果、必要に応じた経路整理と検証の追加、反復変動、公式hidden評価への転用は未検証。 |
| `HYP-20261009-02` | 追加学習なしのGemma 4で、解析担当・実行経路の追跡・専用編集処理を組み合わせた構成は、各構成の生成設定と実行制限を含めて比較したとき、同じ公開課題と採点条件でBudget-Fitより解決数を増やせるか。 | - | [`exp003_v19_reference_reproduction`](../experiments/exp003_v19_reference_reproduction/) | 公開生成と共通採点条件での構成全体の比較は実施済み。公式提出は時間超過でLB未取得。反復変動、公式評価の完走、個々の処理の寄与、仮説の支持・棄却は未確定。 |
| `HYP-20261010-01` | 公開データのコード・修正事例を推論時に検索して参照すると、同じモデル・評価課題・実行制限で、参照しない構成より別リポジトリの課題の解決数を増やせるか。 | [`public_fix_retrieval`](public_fix_retrieval.md) | - | 他リポジトリの事例をBM25で取得・利用する効果、追加情報による得失、別方式・グラフ利用の寄与、反復変動、公式hidden評価への転用は未検証。 |
| `HYP-20261014-01` | 外部リポジトリのコード修正課題による追加学習は、同じGemma 4推論モデル・agent手順・実行制限で、追加学習なしより学習に使わないリポジトリの課題の解決数を増やせるか。 | [`external_rebench_edit_sft`](external_rebench_edit_sft.md) | - | 編集操作だけを学習する効果、探索・検証を含む操作履歴の学習との差、他の外部データ、反復変動、公式hidden評価への転用は未検証。 |

### 未着手バックログ

| 優先度 | 対応仮説 | アイデア | 短い要約 | 主な先行条件 / 依存 | 状態 |
| --- | --- | --- | --- | --- | --- |
| P1 | `HYP-20261014-01` | [`external_rebench_edit_sft`](external_rebench_edit_sft.md) | SWE-rebench V2のPython課題から編集操作を1 epoch学習し、公開129課題と外部の確認用課題でexp001のadapterなし／ありを比較する。 | 固定した外部データと実行環境、QAT未量子化checkpoint、Kaggle L4×4（Colab Proを指定する場合はA100 80GB×1）、指定推論モデルと共通採点環境。 | `設計可能・実験化未承認` |
| P1 | `HYP-20261009-01` | [`budget_control_local_edit`](budget_control_local_edit.md) | 編集予算の確保と局所編集をまとめ、exp001対統合構成の2条件で解決数・未編集・時間を比較する。 | snapshot・指定モデル・共通評価環境。固定操作と本体差分の判定は確定し、公式compile・制御成立を実行時に確認する。 | `設計可能・実験化未承認` |
| P4 | `HYP-20261009-01` | [`change_path_verification`](change_path_verification.md) | 変更経路の整理と、その実装を呼ぶ修正前後・境界条件の確認を一緒に追加する。 | 先行結果から再開を判断。採用済みなら先行構成、それ以外はexp001を親とし、固定した生成物・共通環境を取得する。 | `設計可能・実験化未承認` |
| P4 | `HYP-20261010-01` | [`public_fix_retrieval`](public_fix_retrieval.md) | 対象コード読解後に他リポジトリの修正事例をBM25で1回検索し、全129課題で参照なしと比較する。 | 別の情報を加える仮説を優先する判断、またはユーザーの指定で再開。公開事例・snapshot・指定モデル・共通評価環境。 | `設計可能・実験化未承認` |
