# 調査レポート

完了した調査結果を探すときは、最初にこのファイルを参照します。対象は、実験構成・モデル説明、OOF／結果EDA、特徴量・failure mode、複数実験比較、論文・公開Notebook調査です。

## 保存ルール

- 人間が読む完了レポートは`docs/surveys/*.md`を正とします。
- 上位仮説を直接扱うレポートはfront matterの`hypotheses`に`HYP-YYYYMMDD-NN`を記録し、本文にも判断対象と結論を記載します。
- front matterの`experiments`は既存の短いID（例: `exp001`）と実験ディレクトリ名の両方を使えます。同じ番号のディレクトリが複数ある場合は、本文で参照する実験の完全な名前を記録します。例えば`exp007_baseline`と`exp007_feature_variant`は別項目として索引化し、両方を扱うレポートには両方を指定します。曖昧な`exp007`だけの指定は検証で拒否します。
- 調査コードと生の表・図は`studies/`、実験実装・実行記録・公式結果は`experiments/`に残し、レポートからリンクします。
- 同じテーマの追調査は原則として既存レポートを更新し、新しい問い・証拠範囲・結論になる場合だけ新しいレポートを作ります。
- 調査後に実験化・評価が進んだ場合は、[AGENTS.mdの運用ルール](../../AGENTS.md#運用ルール)に従って現行案内を更新します。調査時点の結論を残し、冒頭と一行要約から後続の契約・結果へ辿れるようにします。

## レポートの状態

- `draft`: 調査中。placeholderを許可する。
- `final`: 現在参照する完了レポート。
- `superseded`: 後継レポートへ置き換えられた履歴。`superseded_by`に後継ファイル名を記録する。

## 作成・完了手順

1. 同じ問いの既存レポートをこの索引で確認し、新規作成が必要ならdraftを生成します。対象がある場合は`EXTRA_ARGS`に`--hypothesis HYP-YYYYMMDD-NN`、`--experiment expXXX_name`を追加します。複数件は各オプションを繰り返します。

```bash
task new-survey-report SURVEY_TITLE="調査タイトル" SURVEY_SLUG="report-slug" EXTRA_ARGS="--type survey --topic topic"
```

2. 生成されたレポートの本文を完成させ、front matterの`summary`を実際の結論へ置き換えます。本文・summaryのplaceholderをなくし、証拠へのリンクと判断できない範囲を確認します。`hypotheses`と本文の「対応する上位仮説」を一致させ、対象なしの場合は本文に`なし`を記録します。`experiments`も本文が参照する実験と一致させます。
3. 調査内容が完成してからfront matterを`status: final`へ変更します。これは調査レポートの完成を表し、実験や上位仮説の採否判断の代わりにはしません。途中で作業を止める場合は`draft`を維持します。
4. 索引を再生成し、完了検証を実行します。`validate-surveys`は未完了のdraftが残っている場合も失敗します。draftを含む作業途中の構造・索引確認には`validate-template`を使い、完了検証と区別します。

```bash
task update-survey-index
task validate-surveys
```

<!-- BEGIN AUTO SURVEY INDEX -->
## レポート一覧

| 日付 | レポート | 種類 | 上位仮説 | 実験 | トピック | 状態 | 後継 | 一行要約 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-10-26 | [Gemma 4 提出直後のシステムエラーに関するDiscussion調査](gemma4-submission-system-errors_20261026.md) | `survey` | - | `exp006_budget_aware_official_tools` | `submission`, `discussions`, `error-analysis` | `final` | - | 手動提出でinference version 1のZIP未検出が判明。同一ZIPをCPU提出用Notebookから提出し、2026-10-27にref 57663950の採点正常終了・Public LB 0.15を確認。元Notebookの内部原因は未特定。 |
| 2026-10-17 | [採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md) | `analysis`, `survey` | `HYP-20261009-01`, `HYP-20261014-01` | `exp001_budget_fit_baseline`, `exp002_issue_reproduction_verification`, `exp004_budget_control_local_edit`, `exp005_external_rebench_edit_sft` | `public-notebooks`, `agent-evaluation` | `final` | - | 公式toolsとBudget-Aware V10全文の設計をexp006へ移行。公開51/129、同一ZIPの公式LB 0.15と0.12を確認し、10月30日にユーザーが実験完了を承認。採否・主対照との性能差・上位仮説の結論は未確定。 |
| 2026-10-14 | [公開v19の提出成功と再現提出の時間超過の比較](v19-submission-timeout-comparison_20261014.md) | `analysis` | `HYP-20261009-02` | `exp003_v19_reference_reproduction` | `submission`, `reproducibility`, `execution-time` | `final` | - | 公開ZIPとの完全一致を再確認したが、作者の採点済み実行との差は未特定。時間設定の短縮を必須とした推奨を撤回し、確認済み事実と未取得の実行証拠を整理した。 |
| 2026-10-14 | [Gemma 4 外部データ編集SFTの学習構成とGPU選定](gemma4-external-edit-sft-training-design_20261014.md) | `survey` | `HYP-20261014-01` | `exp001_budget_fit_baseline` | `fine-tuning`, `external-data`, `gpu` | `final` | - | 利用環境をKaggleとColab Proに限定し、KaggleはL4×4、Colab ProはA100×1を選定。既定はKaggle。BF16・8,192 tokenを維持するColab案は80GB版の割当が条件。H100×2案とPro+の機能を前提から外した。 |
| 2026-10-10 | [exp001 参照解不合格課題の原因調査](budget-fit-gold-failures_20261010.md) | `analysis` | - | `exp001_budget_fit_baseline` | `validation`, `harness` | `final` | - | CPU監査version 7の全129参照解合格と保存パッチの再採点version 1を照合。解答を変えず31件から54件が合格、退行0件。既存解答の評価にGPU再生成は不要。 |
| 2026-10-10 | [Gemma 4 公開データEDAとexp001・exp002・exp003の分析](gemma4-public-eda-exp001-errors_20261010.md) | `analysis` | `HYP-20261009-01`, `HYP-20261009-02` | `exp001_budget_fit_baseline`, `exp002_issue_reproduction_verification`, `exp003_v19_reference_reproduction` | `public-data`, `error-analysis`, `execution-time` | `final` | - | exp001・exp002の失敗分析とv19の得失を統合。編集予算の確保と局所編集を2条件で比較する候補、および経路整理と検証の後続候補の設計を確定。固定操作・本体差分・親の選択・確認方法をバックログへ記録し、実験化は未承認。 |
| 2026-10-10 | [Gemma 4 ホスト提供データの内容と用途](gemma4-host-data-guide_20261010.md) | `survey` | - | - | `official-data`, `data-structure` | `final` | - | 公開129課題と修正前コード、グラフ、埋め込み、実行環境、提出例の用途を実測図3点で解説。推論入力と参照解・検証テストを区別し、公式説明とAPI一覧のファイル数差も記録。 |
| 2026-10-09 | [Gemma 4 公開課題の検証方針と提出仕様](gemma4-validation-submission_20261009.md) | `survey` | - | - | `validation`, `submission` | `final` | - | 公開129課題を開発評価に使い、環境確認を別記録する。公式規約を取得し、agent ZIPの静的検証・履歴記録に対応した。 |
| 2026-10-09 | [Gemma 4 公開NotebookとDiscussionの評価方法](gemma4-public-evaluation-guide_20261009.md) | `survey` | - | - | `validation`, `public-notebooks`, `agent-evaluation` | `final` | - | 公式の2課題確認、Budget-Fitの設定、129課題の比較、環境修復後の124課題、v19の31課題内訳を解説し、現行の検証方針との関係を示す。 |

## 上位仮説別

| キー | レポート |
| --- | --- |
| `HYP-20261009-01` | [採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md)<br>[Gemma 4 公開データEDAとexp001・exp002・exp003の分析](gemma4-public-eda-exp001-errors_20261010.md) |
| `HYP-20261009-02` | [公開v19の提出成功と再現提出の時間超過の比較](v19-submission-timeout-comparison_20261014.md)<br>[Gemma 4 公開データEDAとexp001・exp002・exp003の分析](gemma4-public-eda-exp001-errors_20261010.md) |
| `HYP-20261014-01` | [採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md)<br>[Gemma 4 外部データ編集SFTの学習構成とGPU選定](gemma4-external-edit-sft-training-design_20261014.md) |

## 実験番号別

| キー | レポート |
| --- | --- |
| `exp001_budget_fit_baseline` | [採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md)<br>[Gemma 4 外部データ編集SFTの学習構成とGPU選定](gemma4-external-edit-sft-training-design_20261014.md)<br>[exp001 参照解不合格課題の原因調査](budget-fit-gold-failures_20261010.md)<br>[Gemma 4 公開データEDAとexp001・exp002・exp003の分析](gemma4-public-eda-exp001-errors_20261010.md) |
| `exp002_issue_reproduction_verification` | [採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md)<br>[Gemma 4 公開データEDAとexp001・exp002・exp003の分析](gemma4-public-eda-exp001-errors_20261010.md) |
| `exp003_v19_reference_reproduction` | [公開v19の提出成功と再現提出の時間超過の比較](v19-submission-timeout-comparison_20261014.md)<br>[Gemma 4 公開データEDAとexp001・exp002・exp003の分析](gemma4-public-eda-exp001-errors_20261010.md) |
| `exp004_budget_control_local_edit` | [採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md) |
| `exp005_external_rebench_edit_sft` | [採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md) |
| `exp006_budget_aware_official_tools` | [Gemma 4 提出直後のシステムエラーに関するDiscussion調査](gemma4-submission-system-errors_20261026.md) |

## 種類別

| キー | レポート |
| --- | --- |
| `analysis` | [採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md)<br>[公開v19の提出成功と再現提出の時間超過の比較](v19-submission-timeout-comparison_20261014.md)<br>[exp001 参照解不合格課題の原因調査](budget-fit-gold-failures_20261010.md)<br>[Gemma 4 公開データEDAとexp001・exp002・exp003の分析](gemma4-public-eda-exp001-errors_20261010.md) |
| `survey` | [Gemma 4 提出直後のシステムエラーに関するDiscussion調査](gemma4-submission-system-errors_20261026.md)<br>[採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md)<br>[Gemma 4 外部データ編集SFTの学習構成とGPU選定](gemma4-external-edit-sft-training-design_20261014.md)<br>[Gemma 4 ホスト提供データの内容と用途](gemma4-host-data-guide_20261010.md)<br>[Gemma 4 公開課題の検証方針と提出仕様](gemma4-validation-submission_20261009.md)<br>[Gemma 4 公開NotebookとDiscussionの評価方法](gemma4-public-evaluation-guide_20261009.md) |

## トピック別

| キー | レポート |
| --- | --- |
| `agent-evaluation` | [採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md)<br>[Gemma 4 公開NotebookとDiscussionの評価方法](gemma4-public-evaluation-guide_20261009.md) |
| `data-structure` | [Gemma 4 ホスト提供データの内容と用途](gemma4-host-data-guide_20261010.md) |
| `discussions` | [Gemma 4 提出直後のシステムエラーに関するDiscussion調査](gemma4-submission-system-errors_20261026.md) |
| `error-analysis` | [Gemma 4 提出直後のシステムエラーに関するDiscussion調査](gemma4-submission-system-errors_20261026.md)<br>[Gemma 4 公開データEDAとexp001・exp002・exp003の分析](gemma4-public-eda-exp001-errors_20261010.md) |
| `execution-time` | [公開v19の提出成功と再現提出の時間超過の比較](v19-submission-timeout-comparison_20261014.md)<br>[Gemma 4 公開データEDAとexp001・exp002・exp003の分析](gemma4-public-eda-exp001-errors_20261010.md) |
| `external-data` | [Gemma 4 外部データ編集SFTの学習構成とGPU選定](gemma4-external-edit-sft-training-design_20261014.md) |
| `fine-tuning` | [Gemma 4 外部データ編集SFTの学習構成とGPU選定](gemma4-external-edit-sft-training-design_20261014.md) |
| `gpu` | [Gemma 4 外部データ編集SFTの学習構成とGPU選定](gemma4-external-edit-sft-training-design_20261014.md) |
| `harness` | [exp001 参照解不合格課題の原因調査](budget-fit-gold-failures_20261010.md) |
| `official-data` | [Gemma 4 ホスト提供データの内容と用途](gemma4-host-data-guide_20261010.md) |
| `public-data` | [Gemma 4 公開データEDAとexp001・exp002・exp003の分析](gemma4-public-eda-exp001-errors_20261010.md) |
| `public-notebooks` | [採点済みBudget-Aware・SuperAgentと現行実装の比較](gemma4-scored-public-agents-comparison_20261017.md)<br>[Gemma 4 公開NotebookとDiscussionの評価方法](gemma4-public-evaluation-guide_20261009.md) |
| `reproducibility` | [公開v19の提出成功と再現提出の時間超過の比較](v19-submission-timeout-comparison_20261014.md) |
| `submission` | [Gemma 4 提出直後のシステムエラーに関するDiscussion調査](gemma4-submission-system-errors_20261026.md)<br>[公開v19の提出成功と再現提出の時間超過の比較](v19-submission-timeout-comparison_20261014.md)<br>[Gemma 4 公開課題の検証方針と提出仕様](gemma4-validation-submission_20261009.md) |
| `validation` | [exp001 参照解不合格課題の原因調査](budget-fit-gold-failures_20261010.md)<br>[Gemma 4 公開課題の検証方針と提出仕様](gemma4-validation-submission_20261009.md)<br>[Gemma 4 公開NotebookとDiscussionの評価方法](gemma4-public-evaluation-guide_20261009.md) |
<!-- END AUTO SURVEY INDEX -->
