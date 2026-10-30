# ディスカッション

Kaggleディスカッションの本文とコメントを、出典URL・取得日時とともに保存します。API取得では1ディスカッションにつきMarkdownと未整形responseのJSONを1本ずつ保存します。取得・再取得・HTML変換の手順は[kaggle-discussion-archive](../../.agents/skills/kaggle-discussion-archive/SKILL.md)を参照してください。

原文と調査上の解釈を区別し、複数資料をまとめた調査結論は[docs/surveys](../surveys/README.md)、実験候補は[バックログ](../../backlog/KAGGLE_DIRECTION.md)で管理します。

## 提出エラーの調査 — 2026-10-26取得

[exp006の提出エラー調査](../surveys/gemma4-submission-system-errors_20261026.md)で、主催者の障害回答、提出出力の欠損、待機時間超過、参加者のZIP作成方法の報告を照合した。7件の本文と全コメントページを取得。APIのコメントレコード230件のうち108件は本文を取得できず、以前の保存版による情報は調査本文で区別した。

- [Rerunning Failed Submissions](gemma-4-developer-agent/gemma-4-developer-agent-743683-rerunning-failed-submissions.md)
- [Update on "Kaggle Error" Submissions & Queue Delays](gemma-4-developer-agent/gemma-4-developer-agent-747519-update-on-kaggle-error-submissions-queue-delays.md)
- ["Notebook Threw Exception" on a non-LoRA submission that validates and compiles locally](gemma-4-developer-agent/gemma-4-developer-agent-751339-notebook-threw-exception-on-a-non-lora-submission-that-validates-and-compiles-lo.md)
- [Two consecutive "unhandled error" submissions with a prompt-only bundle](gemma-4-developer-agent/gemma-4-developer-agent-751872-two-consecutive-unhandled-error-submissions-with-a-prompt-only-bundle-that-is-by.md)
- [E4B submission returned "Submission Scoring Error: incorrect format"](gemma-4-developer-agent/gemma-4-developer-agent-752128-e4b-submission-returned-submission-scoring-error-incorrect-format.md)
- [The submission with directory entries fails](gemma-4-developer-agent/gemma-4-developer-agent-752282-the-submission-with-directory-entries-fails.md)
- [Check your agent config locally before you submit](gemma-4-developer-agent/gemma-4-developer-agent-752671-check-your-agent-config-locally-before-you-submit.md)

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
