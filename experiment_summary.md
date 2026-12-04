# 実験サマリー

このファイルは`task update-summary`で生成します。数値、status、構造化された実行証拠は各実験の`metrics.json`、証拠への参照、解釈、採否判断は`result.md`、時系列の作業履歴は`SESSION_NOTES.md`を正とします。手作業の戦略メモや変更履歴はここへ追記しません。

<!-- BEGIN AUTO EXPERIMENT SUMMARY -->

## 実験比較

| 実験 | ルート | 親 | 状態 | CV | Public LB | Private LB | 更新日 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| exp001_budget_fit_baseline | budget_fit_single_agent | N/A | 完了 | 0.24031007751937986 | 0.15 | - | 2026-10-12 |
| exp002_issue_reproduction_verification | issue_reproduction_single_agent | exp001_budget_fit_baseline | 完了 | 0.24806201550387597 | - | - | 2026-10-10 |
| exp003_v19_reference_reproduction | v19_shared_session_analysis_edit | exp001_budget_fit_baseline | デバッグ完了 | 0.37209302325581395 | - | - | 2026-10-13 |
| exp004_budget_control_local_edit | budget_control_local_edit | exp001_budget_fit_baseline | デバッグ完了 | 0.35658914728682173 | - | - | 2026-11-02 |
| exp005_external_rebench_edit_sft | external_edit_sft | exp001_budget_fit_baseline | 実行中 | - | - | - | 2026-11-28 |
| exp006_budget_aware_official_tools | budget_aware_official_tools | exp001_budget_fit_baseline | 完了 | 0.3953488372093023 | - | - | 2026-10-30 |
| exp007_scored_v9_external_comparison | scored_v9_external_comparison | exp005_external_rebench_edit_sft | 完了 | - | - | - | 2026-12-02 |

<!-- END AUTO EXPERIMENT SUMMARY -->
