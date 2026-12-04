# ディスカッション

Kaggleディスカッションの本文とコメントを、出典URL・取得日時とともに保存します。API取得では1ディスカッションにつきMarkdownと未整形responseのJSONを1本ずつ保存します。取得・再取得・HTML変換の手順は[kaggle-discussion-archive](../../.agents/skills/kaggle-discussion-archive/SKILL.md)を参照してください。

原文と調査上の解釈を区別し、複数資料をまとめた調査結論は[docs/surveys](../surveys/README.md)、実験候補は[バックログ](../../backlog/KAGGLE_DIRECTION.md)で管理します。

## 2026-11-28取得

活動順80件から16件の本文と取得可能な全コメントを保存。主催者による過大採点・故障 GPU の説明、参照パッチの環境別比較、思考予算を変えた150課題の得失を確認した。[11月28日の分析](../surveys/gemma4-final-week-public-evidence_20261128.md)・[Discussion 一覧](../../studies/gemma4_public_updates_20261128/discussions_recent.csv)

## 2026-10-30取得

[exp006後の再調査・10月30日更新](../surveys/gemma4-next-step-after-exp006_20261026.md)で、279 topicの一覧から18件の本文と取得可能な全コメントを保存・更新した。[取得一覧](../../studies/gemma4_public_updates_20261030/discussion_manifest.json)。LoRAの反復比較、E4Bの文字列コピー修復、スコア変動、tool callのparserと要約samplingの報告を確認。参加者の実測、仮定付きsimulation、未測定の提案、主催者の回答を分けて解釈した。

## 提出エラーの調査 — 2026-10-26取得

[exp006の提出エラー調査](../surveys/gemma4-submission-system-errors_20261026.md)で、主催者の障害回答、提出出力の欠損、待機時間超過、参加者のZIP作成方法の報告を照合した。7件の本文と全コメントページを取得。APIのコメントレコード230件のうち108件は本文を取得できず、以前の保存版による情報は調査本文で区別した。

- [Rerunning Failed Submissions](gemma-4-developer-agent/gemma-4-developer-agent-743683-rerunning-failed-submissions.md)
- [Update on "Kaggle Error" Submissions & Queue Delays](gemma-4-developer-agent/gemma-4-developer-agent-747519-update-on-kaggle-error-submissions-queue-delays.md)
- ["Notebook Threw Exception" on a non-LoRA submission that validates and compiles locally](gemma-4-developer-agent/gemma-4-developer-agent-751339-notebook-threw-exception-on-a-non-lora-submission-that-validates-and-compiles-lo.md)
- [Two consecutive "unhandled error" submissions with a prompt-only bundle](gemma-4-developer-agent/gemma-4-developer-agent-751872-two-consecutive-unhandled-error-submissions-with-a-prompt-only-bundle-that-is-by.md)
- [E4B submission returned "Submission Scoring Error: incorrect format"](gemma-4-developer-agent/gemma-4-developer-agent-752128-e4b-submission-returned-submission-scoring-error-incorrect-format.md)
- [The submission with directory entries fails](gemma-4-developer-agent/gemma-4-developer-agent-752282-the-submission-with-directory-entries-fails.md)
- [Check your agent config locally before you submit](gemma-4-developer-agent/gemma-4-developer-agent-752671-check-your-agent-config-locally-before-you-submit.md)

## 最新動向 — 2026-10-26取得

[exp006後の再調査](../surveys/gemma4-next-step-after-exp006_20261026.md)で、263 topicの一覧から23件の本文と取得可能な全コメントを保存・更新。[取得一覧](../../studies/gemma4_public_updates_20261026/discussion_manifest.json)を参照。参加者の観測・提案と主催者の回答は区別する。

- [31BへのSFT・蒸留: loss低下と解決数の不一致](gemma-4-developer-agent/gemma-4-developer-agent-751596-sft-distillation-loras-on-gemma-4-31b-loss-falls-a-lot-solve-rate-doesn-t-move-w.md)
- [31B・12B・E4Bの同一agent比較](gemma-4-developer-agent/gemma-4-developer-agent-750974-31b-vs-12b-vs-e4b-with-the-same-agent-files-a-local-comparison.md)
- [公開した全構成・局所評価・hidden結果](gemma-4-developer-agent/gemma-4-developer-agent-751973-our-whole-entry-is-public-configs-local-runs-hidden-scores-apache-2-0.md)
- [FreshSWE-Pyとscorerの外部repo互換性](gemma-4-developer-agent/gemma-4-developer-agent-751707-p-no-anyio-and-four-other-scorer-conventions-make-about-a-quarter-of-real-fixes.md)
- [OOD-45: 未見repoの評価候補](gemma-4-developer-agent/gemma-4-developer-agent-750573-ood-45-45-post-release-tasks-to-check-if-your-agent-s-local-score-carries-over.md)
- [ローカル評価でsnapshot以外をimportする問題](gemma-4-developer-agent/gemma-4-developer-agent-752672-local-notebook-evaluation-imports-the-installed-package-instead-of-the-snapshot.md)

## 2026-10-17取得

[最新動向の分析](../surveys/gemma4-public-updates_20261017.md)で22件の本文と全ページのコメントを取得・更新。モデル対応、LoRAへの主催者回答、Python環境、編集の失敗分析、評価条件を確認。削除済みコメントは未取得として保持した。

- [New Gemma 4 Models Available: 12B, E4B, and E2B](gemma-4-developer-agent/gemma-4-developer-agent-748287-new-gemma-4-models-available-12b-e4b-and-e2b.md)
- [LoRA adapter loads and is served, but has no effect on outputs (current wheelhouse, 4×L4) – repro inside](gemma-4-developer-agent/gemma-4-developer-agent-749528-lora-adapter-loads-and-is-served-but-has-no-effect-on-outputs-current-wheelhouse.md)
- [Question about LoRA](gemma-4-developer-agent/gemma-4-developer-agent-749191-question-about-lora.md)
- [Clarification on Using Claude/GPT-Generated Trajectories for Training](gemma-4-developer-agent/gemma-4-developer-agent-749585-clarification-on-using-claude-gpt-generated-trajectories-for-training.md)
- [Could the 12 h be one budget for the whole run, instead of a per-task cap?](gemma-4-developer-agent/gemma-4-developer-agent-749597-could-the-12-h-be-one-budget-for-the-whole-run-instead-of-a-per-task-cap.md)
- [Found, not fixed: 38% of default-prompt tasks never edit a source file; an edit deadline turns most into wrong edits](gemma-4-developer-agent/gemma-4-developer-agent-749198-found-not-fixed-38-of-default-prompt-tasks-never-edit-a-source-file-an-edit-dead.md)
- [Getting Started notebook fails: wheelhouse is cp312 but environment is Python 3.13 / torch 2.11](gemma-4-developer-agent/gemma-4-developer-agent-749505-getting-started-notebook-fails-wheelhouse-is-cp312-but-environment-is-python-3-1.md)
- [Supported isolation backend for Kaggle notebook development](gemma-4-developer-agent/gemma-4-developer-agent-749743-supported-isolation-backend-for-kaggle-notebook-development.md)
- [Update on "Kaggle Error" Submissions & Queue Delays](gemma-4-developer-agent/gemma-4-developer-agent-747519-update-on-kaggle-error-submissions-queue-delays.md)
- [Notebook threw Exception with 12B model varient?](gemma-4-developer-agent/gemma-4-developer-agent-749259-notebook-threw-exception-with-12b-model-varient.md)
- [Notebook threw exception error - LoRa](gemma-4-developer-agent/gemma-4-developer-agent-749501-notebook-threw-exception-error-lora.md)
- [Reference patches failing in the starter notebook — is this expected?](gemma-4-developer-agent/gemma-4-developer-agent-749439-reference-patches-failing-in-the-starter-notebook-is-this-expected.md)
- [How are you generating high-quality training data](gemma-4-developer-agent/gemma-4-developer-agent-748756-how-are-you-generating-high-quality-training-data.md)
- [Kaggle Gemma vs Openrouter Gemma](gemma-4-developer-agent/gemma-4-developer-agent-749801-kaggle-gemma-vs-openrouter-gemma.md)
- [How are the embeddings in embeddings/ generated?](gemma-4-developer-agent/gemma-4-developer-agent-748801-how-are-the-embeddings-in-embeddings-generated.md)
- [Question on the public Docker grading path: wheel selection for older base commits](gemma-4-developer-agent/gemma-4-developer-agent-749114-question-on-the-public-docker-grading-path-wheel-selection-for-older-base-commit.md)
- [Problem statements with PR descriptions without issue detail](gemma-4-developer-agent/gemma-4-developer-agent-748919-problem-statements-with-pr-descriptions-without-issue-detail.md)
- [Request: publish top-agent episode/replay datasets (as in Orbit Wars / Pokémon TCG)](gemma-4-developer-agent/gemma-4-developer-agent-749953-request-publish-top-agent-episode-replay-datasets-as-in-orbit-wars-pok-mon-tcg.md)
- [Does patch verification include existing regression tests outside test_patch?](gemma-4-developer-agent/gemma-4-developer-agent-750175-does-patch-verification-include-existing-regression-tests-outside-test-patch.md)
- [Gemma 4 Developer Agent: Early Baseline Notes](gemma-4-developer-agent/gemma-4-developer-agent-749438-gemma-4-developer-agent-early-baseline-notes.md)
- [Does hosted ZIP scoring use our weekly GPU quota?](gemma-4-developer-agent/gemma-4-developer-agent-749224-does-hosted-zip-scoring-use-our-weekly-gpu-quota.md)
- [Time, Budget, and Thinking: Gemma 4 Coding-Agent Experiments](gemma-4-developer-agent/gemma-4-developer-agent-747696-time-budget-and-thinking-gemma-4-coding-agent-experiments.md)

## 強化学習の公開情報 — 2026-10-14取得

[強化学習調査](../surveys/gemma4-public-reinforcement-learning_20261014.md)で参照。成功履歴による教師あり学習の後にRLを行うチームの計画がコメントにある。学習完了やスコア改善の報告とは区別した。

- [How are you generating high-quality training data](gemma-4-developer-agent/gemma-4-developer-agent-748756-how-are-you-generating-high-quality-training-data.md)（同名JSONに本文・全コメント）

## 学習GPU比較 — 2026-10-14取得

本文と全コメントをMarkdown・同名JSONへ保存。[GPU選定の調査](../surveys/gemma4-external-edit-sft-training-design_20261014.md)で、提案・推測と実行実績を区別して参照した。

- [Suggestions on infra for post training, SFT, and RL?](gemma-4-developer-agent/gemma-4-developer-agent-743186-suggestions-on-infra-for-post-training-sft-and-rl.md)
- [Request to Organizers to provide GPU access to fine-tune model](gemma-4-developer-agent/gemma-4-developer-agent-744256-request-to-organizers-to-provide-gpu-access-to-fine-tune-model.md)
- [The top of the leaderboard is dominated by those who trained LoRA's.](gemma-4-developer-agent/gemma-4-developer-agent-748051-the-top-of-the-leaderboard-is-dominated-by-those-who-trained-lora-s.md)

## Gemma 4 — 2026-10-09取得

[調査結果](../surveys/gemma4-validation-submission_20261009.md)に用途と解釈を記録。原文は下記に保存。

Ayush Thakur、Ruijie Zhu、yiyu0716の比較方法と結果の読み方は[公開NotebookとDiscussionの解説](../surveys/gemma4-public-evaluation-guide_20261009.md)を参照。

- [gemma-4-developer-agent-743663-how-much-of-the-submission-runtime-is-excluded-as-patch-validation](gemma-4-developer-agent/gemma-4-developer-agent-743663-how-much-of-the-submission-runtime-is-excluded-as-patch-validation.md)（同名JSONに未整形本文・コメント）
- [gemma-4-developer-agent-744370-fastapi-tasks-fail-even-with-the-gold-patch-typing-inspection-seems-to-be-missin](gemma-4-developer-agent/gemma-4-developer-agent-744370-fastapi-tasks-fail-even-with-the-gold-patch-typing-inspection-seems-to-be-missin.md)（同名JSONに未整形本文・コメント）
- [gemma-4-developer-agent-746008-60-tasks-or-120-tasks](gemma-4-developer-agent/gemma-4-developer-agent-746008-60-tasks-or-120-tasks.md)（同名JSONに未整形本文・コメント）
- [gemma-4-developer-agent-746250-gemma-4-agent-experiments-sampling-thinking-time-limits-and-tool-ablations](gemma-4-developer-agent/gemma-4-developer-agent-746250-gemma-4-agent-experiments-sampling-thinking-time-limits-and-tool-ablations.md)（同名JSONに未整形本文・コメント）
- [gemma-4-developer-agent-747168-stronger-models-barely-beat-gemma-4-31b-in-this-harness-teacher-comparison-on-12](gemma-4-developer-agent/gemma-4-developer-agent-747168-stronger-models-barely-beat-gemma-4-31b-in-this-harness-teacher-comparison-on-12.md)（同名JSONに未整形本文・コメント）
- [gemma-4-developer-agent-747248-fastapi-tasks-can-t-pass-even-with-the-gold-patch](gemma-4-developer-agent/gemma-4-developer-agent-747248-fastapi-tasks-can-t-pass-even-with-the-gold-patch.md)（同名JSONに未整形本文・コメント）
- [gemma-4-developer-agent-747696-time-budget-and-thinking-gemma-4-coding-agent-experiments](gemma-4-developer-agent/gemma-4-developer-agent-747696-time-budget-and-thinking-gemma-4-coding-agent-experiments.md)（同名JSONに未整形本文・コメント）
