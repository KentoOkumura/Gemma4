# Kaggle 方針

## 参照する前提

- 機械可読なコンペ設定、データパス、validation、submission、Kaggle runtimeは[`project.yml`](../project.yml)を正とする。
- コンペの公式情報と制約は[`docs/01_competition.md`](../docs/01_competition.md)、評価指標は[`docs/02_metric.md`](../docs/02_metric.md)、CV設計とリーク確認は[`docs/03_validation.md`](../docs/03_validation.md)、データ仕様は[`docs/04_data.md`](../docs/04_data.md)を参照する。
- 保存場所、記録責務、ユーザー判断、用語の規則は[`AGENTS.md`](../AGENTS.md)、コンペ固有の略語とリポジトリ内の管理用語は[`docs/glossary.md`](../docs/glossary.md)を正とする。
- このファイルは、現在の重点、比較基準、検証中の上位仮説、未着手候補の索引だけを管理する。

## 現在の重点

2026-11-28、ユーザーは採点済み公開 V9 を次の評価候補に残し、exp007 を完了とした。[非重複課題での比較結果と判断](../experiments/exp007_scored_v9_external_comparison/result.md#ユーザー判断)

同日、exp005 の全167課題の比較を受け、ユーザーは現行 v13 重みを不採用とした。[根拠と判断](../experiments/exp005_external_rebench_edit_sft/result.md#ユーザー判断)。既存の保留3候補は引き続き P4。以下の10月の方針は当時の判断として残す。

2026-10-30、ユーザー判断により[`exp006_budget_aware_official_tools`](../experiments/exp006_budget_aware_official_tools/result.md#ユーザー判断)は完了した。同一ZIPの公式Public LBは0.15と0.12。採否・主対照との性能差・上位仮説の結論は確定していない。

2026-10-30、[`exp006_budget_aware_official_tools`](../experiments/exp006_budget_aware_official_tools/result.md)の公開51/129・公式LB 0.15と、最新の公開Notebook・Discussionを照合した。[再調査レポートの10月30日追記](../docs/surveys/gemma4-next-step-after-exp006_20261026.md)では、exp001の推論構成を固定したexp005の編集操作だけの学習有無比較を引き続き最優先と推奨する。公開例で編集SFTの改善が確立しているという理由ではなく、正しい公式編集呼び出しと修正内容を学習する効果を同条件の初回比較で判別するためである。高LB promptの追加再現、新しい教師データの拡張を先行させない。exp006の単回比較から採否を確定せず、再提出の結果待ちもこの推奨の前提にしない。失敗状態からの修正学習はレポート内の後続提案で、実験化・既存契約の変更・バックログ追加は未承認。

2026-10-25の候補移行とBudget-Aware V10の忠実比較は実施履歴として保持する。契約・判断履歴はexp006のrequirements.md、実測値はmetrics.json、解釈はresult.mdを正とする。

exp004は文字列形式への改訂を経て[全129課題の結果](../experiments/exp004_budget_control_local_edit/result.md#2026-10-24-文字列形式の実行終了と全129課題比較)を確認し、[公式提出の時間超過](../experiments/exp004_budget_control_local_edit/result.md#2026-10-25-公式採点のタイムアウト)も判明した。現行構成を次の基準へ引き継ぐ推奨はしないが、実験の採否・完了と上位仮説の判断は未確定である。2026-10-21時点の「修正済み構成で評価し、個々の寄与を分ける条件を置かない」という方針は実行履歴として保持し、未実施の現在予定とは扱わない。

[`skill_call_reliability`](skill_call_reliability.md)はP4を維持する。今回の公式toolsの比較には独自skillがないため、その呼び出し改善は先行条件ではない。単一skillを使う必要性を再び検討する場合に、追加方法と評価範囲を決めて再開する。

[`change_path_verification`](change_path_verification.md)はP4を維持する。Budget-Awareに含まれる要求・呼び出し元・最終diffの確認と重ねて、初回から独自の検証工程を追加しない。新候補の結果で変更の伝播漏れや検証不足が残る場合、またはユーザーの指定で再開する。確定済みの詳細設計と親の選択規則は保持する。

[`public_fix_retrieval`](public_fix_retrieval.md)もP4を維持する。新候補の結果を踏まえ、別の情報を加える仮説を優先する判断、またはユーザーの指定で再開する。先行候補の成功・実験完了は技術的な依存ではなく、検索方式・参照集合など確定済み設計は保持する。

10月の候補追加時は exp005 の教師データを生成中だった。その後の学習・比較と v13 の採否は[exp005 の記録](../experiments/exp005_external_rebench_edit_sft/result.md#ユーザー判断)を参照する。

### 現行の比較基準

公開129課題の実行結果はexp001・exp002へ保存されている。exp001は初回公式提出の採点結果まで取得し、ユーザーが実験の完了を判断した。[exp001の完了判断と評価条件](../experiments/exp001_budget_fit_baseline/result.md#ユーザー判断)と[exp002の比較と限界](../experiments/exp002_issue_reproduction_verification/result.md)を参照する。exp002は比較実験として完了し、指示変更の採用は保留した。数値は各実験の`metrics.json`、証拠への参照と解釈は`result.md`を正とする。

exp003は公開129課題の生成・共通再採点を終えたが、公式提出は時間超過でLB未取得。[exp003の結果](../experiments/exp003_v19_reference_reproduction/result.md)を参照し、実験完了・採否のユーザー判断とは区別する。新候補の親はexp001とする。今回の[`exp006_budget_aware_official_tools`](../experiments/exp006_budget_aware_official_tools/)は候補だけを新規生成する契約で、保存済みexp001との共通採点・履歴比較を行う。生成環境差は残り、prompt変更の因果効果を分離した比較とはしない。過去の保存パッチ再採点と新しい生成性能は混同しない。

## アイデアバックログ

この節と`backlog/`の作成・更新・削除は`kaggle-strategy`の手順で行う。上位仮説は複数の未着手候補・実験を束ね、各`backlog/<candidate>.md`は1回の実験として実施できる具体的な設計を保持する。

### 検証中の仮説

| 仮説ID | 仮説 | 対応する未着手候補 | 対応する実験 | 残っている問い |
| --- | --- | --- | --- | --- |
| `HYP-20261009-01` | 追加学習なしのGemma 4で、探索・編集・検証の手順を変更すると、同じ課題集合・評価環境・実行制限でBudget-Fit基準より解決数を増やせるか。 | [`change_path_verification`](change_path_verification.md)<br>[`skill_call_reliability`](skill_call_reliability.md) | [`exp001_budget_fit_baseline`](../experiments/exp001_budget_fit_baseline/)<br>[`exp002_issue_reproduction_verification`](../experiments/exp002_issue_reproduction_verification/)<br>[`exp004_budget_control_local_edit`](../experiments/exp004_budget_control_local_edit/)<br>[`exp006_budget_aware_official_tools`](../experiments/exp006_budget_aware_official_tools/) | exp004の全課題比較・時間超過、exp006の公開生成完走と基準を上回らなかった結果を確認。生成環境を揃えた対照、反復変動、個別処理の寄与、公式hidden転用、仮説の支持・棄却は未確定。 |
| `HYP-20261009-02` | 追加学習なしのGemma 4で、解析担当・実行経路の追跡・専用編集処理を組み合わせた構成は、各構成の生成設定と実行制限を含めて比較したとき、同じ公開課題と採点条件でBudget-Fitより解決数を増やせるか。 | - | [`exp003_v19_reference_reproduction`](../experiments/exp003_v19_reference_reproduction/) | 公開生成と共通採点条件での構成全体の比較は実施済み。公式提出は時間超過でLB未取得。反復変動、公式評価の完走、個々の処理の寄与、仮説の支持・棄却は未確定。 |
| `HYP-20261010-01` | 公開データのコード・修正事例を推論時に検索して参照すると、同じモデル・評価課題・実行制限で、参照しない構成より別リポジトリの課題の解決数を増やせるか。 | [`public_fix_retrieval`](public_fix_retrieval.md) | - | 他リポジトリの事例をBM25で取得・利用する効果、追加情報による得失、別方式・グラフ利用の寄与、反復変動、公式hidden評価への転用は未検証。 |
| `HYP-20261014-01` | 外部リポジトリのコード修正課題による追加学習は、同じGemma 4推論モデル・agent手順・実行制限で、追加学習なしより学習に使わないリポジトリの課題の解決数を増やせるか。 | - | [`exp005_external_rebench_edit_sft`](../experiments/exp005_external_rebench_edit_sft/) | 自前 v13 の学習有無比較が終了し、現行重みは不採用。他のデータ・学習法で得られる効果と非公開課題への転用は未検証。 |
| `HYP-20261128-01` | 公開順位表で採点された31Bの構成をそのまま使うと、学習課題との重複を除いた外部課題で、現在の学習なし対照より多くの課題が解けるか。 | - | [`exp007_scored_v9_external_comparison`](../experiments/exp007_scored_v9_external_comparison/) | V9 を次の評価候補に残す。チームの提出は[公式採点を完走](../experiments/exp007_scored_v9_external_comparison/result.md#公式提出の結果)。Private スコア、反復時の変動幅、他の公開構成への一般化は未確定。 |

### 未着手バックログ

| 優先度 | 対応仮説 | アイデア | 短い要約 | 主な先行条件 / 依存 | 状態 |
| --- | --- | --- | --- | --- | --- |
| P4 | `HYP-20261009-01` | [`change_path_verification`](change_path_verification.md) | 変更経路の整理と、その実装を呼ぶ修正前後・境界条件の確認を一緒に追加する。 | 新候補でも伝播漏れ・検証不足が残る場合などに再開判断。既存の親選択規則と共通環境を保持。 | `設計可能・実験化未承認` |
| P4 | `HYP-20261010-01` | [`public_fix_retrieval`](public_fix_retrieval.md) | 対象コード読解後に他リポジトリの修正事例をBM25で1回検索し、全129課題で参照なしと比較する。 | 新候補後に別情報を加える仮説を優先する判断、またはユーザーの指定。先行候補の成功は必須でない。 | `設計可能・実験化未承認` |
| P4 | `HYP-20261009-01` | [`skill_call_reliability`](skill_call_reliability.md) | exp004の構成から、さらに呼び出し形式違反を減らす変更を比較する。 | 単一skillを使う必要性を再検討する場合に、追加方法・評価範囲を決定。新候補の前提にしない。 | `検討メモ・設計不可` |
