# 提出履歴

この表はsubmission ref単位の横断履歴であり、各提出の最終スナップショットを保持します。採点状態と所要時間の詳細な時系列の正は対応実験の`SESSION_NOTES.md`、CV/LBとNotebook実行時間の正は`metrics.json`です。CV/LBは`record-submission`が`metrics.json`の`submissions[submission ref]`から取得します。複数の提出を実験全体のスコアで上書きしません。メモ欄に横断比較用の最終値を置く場合は、Kaggle submissionの採点状態を`submission_status`、Notebook全体の実行時間を`notebook_runtime_seconds`、採点所要時間を`scoring_elapsed_minutes`で記録します。時間の起点は`AGENTS.md`の規約に従い、起点が異なる過去の記録は`scoring_elapsed_basis`を保持します。Notebook内の部分処理時間は処理名を付けた`*_elapsed_seconds`とし、意味が曖昧な`status`、`runtime`は使いません。

| バージョン | 日付 | 実験 | ファイル | 行数 | 列 | SHA256 | CV | Public LB | Private LB | submission ref | メモ |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| v001 | 2026-10-10 | exp001_budget_fit_baseline | experiments/exp001_budget_fit_baseline/artifacts/kaggle_submission_v1/submission.zip | - | - | d17138dea5d12bc3d650bbe4e1eba4f9c36d6e83229bdb72c04ba8d47f53c9c1 | 0.4186046511627907 | 0.15 | - | 57041439 | submission_status=complete; cv_evaluation=saved_patches_in_repaired_public_environment; scoring_elapsed_minutes=2496.55; scoring_elapsed_basis=first_status_check_to_terminal_observation_upper_bound |
| v002 | 2026-10-12 | exp003_v19_reference_reproduction | experiments/exp003_v19_reference_reproduction/artifacts/submission_v1/output/submission.zip | - | - | 7515f0d89f26218f0f88caf336fbb5ecaf9db967b3e78ec74870cadd11c54040 | 0.3798449612403101 | - | - | 57107835 | submission_status=error; failure_reason=runtime_limit_exceeded; cv_evaluation=saved_first_attempt_patches_common_verification; kernel_version=1 |
