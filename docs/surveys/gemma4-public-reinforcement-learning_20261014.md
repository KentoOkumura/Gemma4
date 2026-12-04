---
title: Gemma 4 公開Notebook・Discussionの強化学習調査
date: '2026-10-14'
types:
- survey
hypotheses: []
experiments: []
topics:
- reinforcement-learning
- public-notebooks
- discussions
status: final
summary: SFT後にRLを行う参加者の計画とSWE-RL・GRPOの解説を確認。RL関連検索のNotebook7件をコード確認したが、Gemma 4のRL学習実装・完了実績は確認できなかった。Discussionは取得範囲に制限あり。
---

# Gemma 4 公開Notebook・Discussionの強化学習調査

2026-10-17追記: [最新公開情報の追調査](gemma4-public-updates_20261017.md)で、Den Pugovkinの別NotebookにT4×2・1,024 tokenのQLoRA学習完走と損失低下を確認した。以下の10月14日時点の取得結果は履歴として維持する。公式推論への適用・課題解決率の改善、および8,192 tokenのBF16学習成立はこの新しい証拠でも未確認。

作成日: 2026-10-14（日本時間）

## 結論

本コンペの公開資料に強化学習（Reinforcement Learning、RL）の情報はある。成功した実行履歴による教師あり微調整（Supervised Fine-Tuning、SFT）の後にRLを行う参加者の計画、修正案と参照解の類似度を報酬にするSWE-RLの解説、学習環境の相談を確認した。

RL関連検索で得たNotebook7件をコード確認したが、Gemma 4の重みを報酬で更新する学習実装・実行記録と、その学習による本コンペのスコア改善を確認できなかった。検索に出ないNotebookや未取得Discussionまでは確認していないため、公開RL実装が存在しないとは結論しない。きっかけとなったX投稿は著者・URLが画像内にないため、同じ実装との対応も未確認。

## 対象と証拠範囲

- 対応する上位仮説: なし
- 対象実験: なし
- 対象: `gemma-4-developer-agent` の公開NotebookとDiscussion。別コンペのGemma教材は本コンペの実績に数えない。
- 検索語: `reinforcement`、`GRPO`、`PPO`、`RL`、`reward`、`SFT`、`LoRA`、`training`。
- 更新順のNotebook一覧182件と8検索の結果を取得。最初の5検索の重複を除く候補は7件。全182件のコードを読んだわけではない。
- Discussion一覧196件を取得。今回の本文・全ページのコメント取得は34件で成功し、残りはHTTP 429で取得できなかった。同日に保存済みの学習環境Discussionなども再読した。
- NotebookはRL関連検索の7件すべてと、同日に保存済みのSFT関連2件、計9件のソースを確認。ダウンロードしたセルは実行していない。
- 確認基準: 計画と実施済みの結果を区別し、報酬を用いた重み更新、実行記録、競技スコアを確認する。
- [取得範囲・ソースSHA](../../studies/gemma4_rl_public_survey_20261014/coverage.json)、[Notebook検索結果](../../studies/gemma4_rl_public_survey_20261014/notebook_search.json)、[Discussion検索結果・取得失敗](../../studies/gemma4_rl_public_survey_20261014/discussion_search.json)を保存。

## 最初に読む価値がある情報

| 情報源 | 確認できた内容 | 証拠の限界 |
| --- | --- | --- |
| [How are you generating high-quality training data](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748756) | 成功したGemmaの履歴と強い教師モデルの履歴でSFTを行い、そのcheckpointにRLを行うチームの計画 | 学習コード、報酬式、学習曲線、競技スコアは未掲載 |
| [Gemma-4 — The Complete Guide. Expanded full](https://www.kaggle.com/code/leoprovorov/gemma-4-the-complete-guide-expanded-full) | 12.14節でSWE-RLとGRPO、後半でパッチ類似度またはテスト実行結果を報酬にする方針を紹介 | 文献の解説。Gemma 4のRL学習Notebookではない |
| [GemmaForge Agent](https://www.kaggle.com/code/salvapiol/gemmaforge-agent) | 実行履歴の例にテスト合格・小さな修正・不要な変更の報酬欄を用意し、SFT用データを作成 | 報酬は例示データ。取得ソースに報酬から重みを更新する処理はない |
| [Suggestions on infra for post training, SFT, and RL?](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743186) | 31Bの学習に必要なメモリ、Kaggle L4×4、量子化したモデルの学習、Unslothを相談 | 環境の相談であり、RLが完走したという報告ではない |

### 参加者が明記したSFT後のRL

Shotoの2026-10-13の投稿は、正しい修正案だけでは、エージェントがどのファイルを調べ、どのツールを選ぶべきかは分からない、と問題提起している。強いモデルによる実行履歴、参照解・コードグラフ・テストからの教師信号、グラフ上の探索方針を報酬で学習する方法を候補に挙げている。

2026-10-14のhsiaosuanのコメント（ID `3538342`）は、Gemmaの成功履歴を選別し、強い教師モデルの履歴も混ぜてSFTを行った後、解決率を高めるためにRLを行うチームの計画を述べている。計画と明記されており、実施済みの結果には読み替えない。

別のコメントには提供環境でのonline RLへの疑問もあるが、参加者の見解であり、公式に不可能と確認されたものではない。[本文・全コメントの保存](../discussions/gemma-4-developer-agent/gemma-4-developer-agent-748756-how-are-you-generating-high-quality-training-data.md)。

### SWE-RLとGRPOの解説Notebook

AlekseiProvorovのNotebook（更新順一覧の日時: 2026-10-12）にはSWE-RLとGroup Relative Policy Optimization（GRPO、同じ入力への複数出力の報酬を比較して更新する強化学習手法）の説明がある。入力はissueとコード、出力は修正案、報酬は参照解との類似度という学習を紹介している。テスト実行結果を報酬にする方法も応用案として挙げている。

RL関連部分は説明用Markdownと先行研究の比較図であり、データ生成・報酬計算・重み更新を一続きで実行するGemma 4用trainerを提供していない。[保存ソース](../notebooks/gemma-4-developer-agent/leoprovorov__gemma-4-the-complete-guide-expanded-full/gemma-4-the-complete-guide-expanded-full.ipynb)。

根拠は[MetaのSWE-RL論文](https://arxiv.org/abs/2502.18449)と[著者の公式実装](https://github.com/facebookresearch/swe-rl)でも照合した。論文の41.0%はLlama3-SWE-RL-70BのSWE-bench Verifiedでの結果で、本コンペのGemma 4のスコアではない。公式実装には類似度報酬の関数とpromptが公開されているが、Gemma 4のRL学習を完走できる一式とは説明しない。

### 学習環境の相談

2026-09-25のTheFusionCubeの投稿は、31Bモデルの重みと学習時メモリ、KaggleのL4×4で追加学習できるかを尋ねている。2026-09-30の返信には[UnslothのGemma 4 QAT資料](https://unsloth.ai/docs/models/gemma-4/qat)へのリンクがある。本調査ではリンク先のRL動作確認まで行っていない。[Discussion保存](../discussions/gemma-4-developer-agent/gemma-4-developer-agent-743186-suggestions-on-infra-for-post-training-sft-and-rl.md)。

## RLの実績と区別すべき情報

| 情報源 | ソース・本文で確認したこと | 解釈 |
| --- | --- | --- |
| [Can Gemma 4 Fix an Unseen Repo? — 31B QLoRA Study](https://www.kaggle.com/code/denpugovkin/can-gemma-4-fix-an-unseen-repo-31b-qlora-study) | 公開課題の修正差分を教師にし、Richを学習から除き、`SFTTrainer`と次token予測の損失で学習するコード | SFTの実装例。報酬を使うRLではない。保存済み実行ログは依存解決エラーで学習前に停止 |
| [Gemma 4 (31B QAT) LoRA SFT Trainer](https://www.kaggle.com/code/keykavus/gemma-4-31b-qat-lora-sft-trainer) | 学習セルにsimulateと明記され、adapter設定JSONを作る。勾配計算と重み更新はない | タイトルから実学習の成功例と判断しない |
| [The top of the leaderboard is dominated by those who trained LoRA's.](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748051) | 投稿者は自分ではLoRA未学習と明記し、上位について推測。他の参加者は評価の変動を指摘 | 上位チームがLoRAやRLを使う直接の証拠ではない |

LoRA（Low-Rank Adaptation）は少数の追加パラメータでモデルを調整する方法であり、学習目的を指定しない。SFTとRLのどちらかは別途コードや記録で確認する。

SFTの保存ソースは[QLoRA Study](../notebooks/gemma-4-developer-agent/denpugovkin__can-gemma-4-fix-an-unseen-repo-31b-qlora-study/can-gemma-4-fix-an-unseen-repo-31b-qlora-study.ipynb)、[SFT Trainer](../notebooks/gemma-4-developer-agent/keykavus__gemma-4-31b-qat-lora-sft-trainer/gemma-4-31b-qat-lora-sft-trainer.ipynb)。先の[学習環境・公開実行ログの調査](gemma4-external-edit-sft-training-design_20261014.md)も参照。

## 手法を検討する際に残る問い

以下は公開資料から考えられる検討事項で、実験化や採用を意味しない。

| 方法 | 入力・出力・報酬・処理単位 | 残る確認 |
| --- | --- | --- |
| SFT後に課題全体の成否でRL | issueとリポジトリからツール操作を繰り返し、修正案を生成。課題全体の実行結果を評価する応用案 | 参加者は報酬を未提示。データ、実行環境、失敗の扱い、重み更新方法が必要。実装難度は高い |
| SWE-RLの類似度報酬 | issueと関連コードから修正案を生成し、参照解との類似度を評価。単位は1つの修正出力 | 著者の報酬実装は公開。Gemma 4の学習への接続と評価が必要。正しい別解が低評価になる可能性がある |
| グラフ探索方針のRL | コードグラフを入力に探索操作を選ぶ案 | 着想段階。行動、報酬、学習するモデルが未定で、公開記述だけから実装を再構成できない |

学習時間・必要GPU数は今回の資料から確定できない。生成・採点を反復する実行コスト、同じ課題・リポジトリを学習と評価に使う過適合、環境不備による誤報酬、学習した重みを提出環境で読み込めるかも確認が残る。

## RL関連検索のNotebook7件の確認結果

| Notebook | RL関連の記述・コード | 確認結果 |
| --- | --- | --- |
| [Complete Guide](https://www.kaggle.com/code/leoprovorov/gemma-4-the-complete-guide-expanded-full) | SWE-RL・GRPOの文献紹介 | 解説 |
| [GemmaForge Agent](https://www.kaggle.com/code/salvapiol/gemmaforge-agent) | 例示した実行履歴に`tests_pass: 1.0`、`minimal_patch: 1.0`、`unnecessary_changes: 0.0`。SFTデータ作成とLoRA設定の準備 | RLを将来用途に挙げるが、報酬計算を実行して重みを更新する処理はない |
| [Dual-Space Spectral Graph SWE Agent](https://www.kaggle.com/code/avikdas567/dual-space-spectral-graph-swe-agent-for-gemma-4) | 終了時のテスト合否とツール操作コストを報酬として数式で定義 | 問題の定式化。取得コードにRL更新処理はない |
| [Graph Reasoning and SWE Engine](https://www.kaggle.com/code/nursrijan/gemma-4-devagent-graph-reasoning-and-swe-engine) | テスト合否を報酬とする問題の定式化 | 取得コードにRL更新処理はない |
| [The Gemma 4 Developer Agent Complete EDA](https://www.kaggle.com/code/abelmatas/the-gemma-4-developer-agent-complete-eda) | 評価方法の説明でrewardという語を使用 | データ探索 |
| [Google — The Gemma 4 Developer -11](https://www.kaggle.com/code/chaitanyajamble/google-the-gemma-4-developer-11) | 改善案のrisk/rewardという表現 | 提出用の基本構成 |
| [Hidden Interfaces — audit and execution](https://www.kaggle.com/code/murtadhaabdabbas/hidden-interfaces-audit-and-execution) | ローカル検索のRL一致は埋め込みbase64文字列 | 評価環境の確認。RL教材としての一致ではない |

全refとソースSHAは[取得範囲](../../studies/gemma4_rl_public_survey_20261014/coverage.json)に記録。報酬をデータや数式として定義することと、報酬を使って学習することを区別した。

## 取得の限界

Discussion一覧の`Next Page Token`行を既存の一括保存スクリプトがtopic IDとして処理して停止したため、調査用スクリプトで数値IDだけを選択した。その後APIがHTTP 429を返した。十分な間隔を空けるとNotebookの取得が回復し、RL検索候補7件は取得できた。未取得Discussion162件の全件再取得は行っていない。共通スクリプトは変更していない。Webでも一部ページの本文を取得できず、推測で補完していない。

本調査の完成は確認できた情報と取得範囲の記録を意味し、全公開資料の網羅や未確認候補の棄却を意味しない。

## 関連ファイルと次の確認

- [調査コード](../../studies/gemma4_rl_public_survey_20261014/inspect_public_sources.py)
- [Discussion一覧196件](../../studies/gemma4_rl_public_survey_20261014/topic_listing.json)
- [取得範囲・ソースSHA](../../studies/gemma4_rl_public_survey_20261014/coverage.json)
- [公開Notebook索引](../notebooks/README.md)、[Discussion索引](../discussions/README.md)

再調査では未取得Discussionと新しいRL公開実装を確認する。X投稿との照合には著者名またはURLが必要。実装を再現する場合は、コード・報酬・入力課題・更新設定・実行結果が揃った段階で別途実験を設計する。
