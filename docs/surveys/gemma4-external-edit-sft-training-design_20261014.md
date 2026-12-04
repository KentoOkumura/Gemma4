---
title: Gemma 4 外部データ編集SFTの学習構成とGPU選定
date: '2026-10-14'
types:
- survey
hypotheses:
- HYP-20261014-01
experiments:
- exp001_budget_fit_baseline
topics:
- fine-tuning
- external-data
- gpu
status: final
summary: 利用環境をKaggleとColab Proに限定し、KaggleはL4×4、Colab ProはA100×1を選定。既定はKaggle。BF16・8,192 tokenを維持するColab案は80GB版の割当が条件。H100×2案とPro+の機能を前提から外した。
---

# Gemma 4 外部データ編集SFTの学習構成とGPU選定

2026-10-17追記: [最新公開情報の追調査](gemma4-public-updates_20261017.md)で、Den Pugovkinの別NotebookにT4×2・1,024 tokenのQLoRA学習完走と損失低下を確認した。以下の10月14日時点の取得結果は履歴として維持する。公式推論への適用・課題解決率の改善、および8,192 tokenのBF16学習成立はこの新しい証拠でも未確認。

作成日・GPU再選定日: 2026-10-14

## 結論

ユーザーが利用環境をKaggleとColab Pro（Pro+ではない）と指定したため、学習GPUをKaggleではL4 24GB×4台、Colab ProではA100×1台に選び直す。現在のBF16学習をColabで行う条件は、A100の80GB版を実際に割り当てられること。40GB版とは区別する。推論・公式評価はexp001と同じKaggle L4×4とする。

指定モデルと同じQAT（quantization-aware training、量子化を考慮した学習）系統の未量子化checkpointに、BF16（16-bitの浮動小数点形式）でLoRA（low-rank adaptation、少数の追加パラメータを学習する方式）を追加する。KaggleはFSDP2（Fully Sharded Data Parallel）で4 GPUへ分割し、CPUへ重みとactivationを退避する。Colabは80GBの1 GPUへ重みを置き、activationだけを退避する。計算途中の値を再計算するgradient checkpointingは共通で使う。

外部データはSWE-rebench V2のPython課題を使い、リポジトリとfork・重複課題をまとめた単位で80％／10％／10％へ固定分割する。初回は編集操作だけの教師あり追加学習を1 epoch実行し、最終checkpointを評価する。具体的な教師生成、設定、停止・再開の正本は[実験契約](../../experiments/exp005_external_rebench_edit_sft/requirements.md#確定した設計)に置く。

実行先の指定がなければKaggleを既定とする。両環境で1本ずつ学習して優劣を選ぶ実験は追加しない。前のH100×2案は外部クラウドの確保を前提としており、今回の利用環境から外れたため現行案から除外する。どちらの環境でも今回のcheckpoint・8,192 tokenでの学習成立は未実測。資源確保・実験化・GPU起動は未実施。

## 調査目的

GPU、学習checkpoint、LoRAの対象、会話形式、分割と長い入力の扱いを決め、次の実装時に重要な方式選択を残さない。L4・A100・H100の性能だけでなく、指定されたKaggle・Colab Proでの利用資格と実際のメモリ容量を区別する。公開Notebookの設定例、実際のログ、作者による完了報告、Discussionの推測を分け、初回の学習条件を保持する。

## 対象と証拠範囲

- 対応する上位仮説: `HYP-20261014-01`
- 対象実験: [`exp001_budget_fit_baseline`](../../experiments/exp001_budget_fit_baseline/)。追加学習後の実験は未作成。
- 入力データ・OOF・生成物: 親の設定、公式モデルカード・config・chat template・重みindex、AxolotlのGemma 4学習構成、公開Notebook 3本と取得できた実行ログ2本、Discussion 3件の本文・全コメント、H100学習論文、A100/H100ベンチマーク。重みのダウンロードや学習は実施していない。
- 評価方法: 一次資料の実装と仕様を読み、親の指定モデル・生成条件・ツール形式と照合した。Kaggle資料はCLI/APIで取得し、Notebookのソースとログで条件を突き合わせた。公開129課題および外部確認用課題を使う性能比較は今後の実験範囲。
- このレポートからは判断できないこと: 採用できる外部課題の件数、ユーザーのColab ProでA100 80GBを現在割り当てられるか、compute units残高と消費率、Kaggleの現在の利用枠、選定した設定のpeakメモリ・実行時間・学習効果、指定推論環境でのadapterの実際の効果。Colabアカウントのランタイム選択画面や実際の割当は未確認。

## 実験構成・モデル説明

入力はissue全文、編集直前のコードを読んだ実応答、直前の編集履歴。出力は親と同じ`edit_file`または`write_file`の呼び出しと引数。現在の編集出力だけに交差エントロピー損失を掛ける。正解を使って選んだファイル位置は学習例の構築にだけ使い、探索の教師や評価時の入力には使わない。

学習・調整・確認用にリポジトリを分け、公開129課題とその4リポジトリは外部学習へ混ぜない。追加学習なしとありの両方を親と同じ指定推論モデル・ツール・制限で新規生成し、課題全体を採点する。入力の短縮と分割の規則、8,192 token・1 epoch・LoRA rank 16などの具体的な契約は候補詳細を参照する。

## 分析結果

### 学習GPUと分散方式

親の[設定](../../experiments/exp001_budget_fit_baseline/config.yaml)が要求するL4×4と12時間上限は、既存の推論Notebookの条件である。学習GPUは利用するサービスごとに選ぶ。GPU選定は利用枠や実行成立の保証ではない。

公式checkpointの[重みindex](https://huggingface.co/google/gemma-4-31B-it-qat-q4_0-unquantized/blob/main/model.safetensors.index.json)の`total_size`は62,546,177,752 bytes。重みだけで約62.5GBあり、LoRAでも凍結した基盤重み、activation、計算用bufferは必要になる。次の判断は今回のBF16・8,192 tokenに対する選定であり、GPU一般の学習可否ではない。

| 利用環境・比較構成 | メモリ・実装上の特徴 | 今回の判断 |
| --- | --- | --- |
| Kaggle L4 24GB×4 | 合計96GBだが1 GPUは24GB。4 processのFSDP2、CPU parameter offload、activation offloadが必要な設計 | 採用・既定の実行先。本コンペ向けの提供が公式に確認できる |
| Kaggle T4 16GB×2 | 合計32GB。公開Unslothの4-bit学習実績はあるが、今回のBF16基盤重みと条件が異なる | 今回のBF16学習には採用しない |
| Kaggle A100／H100 | CLIには識別子があるが、一部は特定コンペや管理者向け。H100を提供したAIMO3には用途制限がある | 本コンペでの利用を確認できず、選定しない |
| Colab Pro A100×1（80GB版を割り当てられる場合） | 基盤重みを1 GPUへ載せ、gradient checkpointing・activation offload・Cut Cross Entropyを使う。GPU間通信なし | Colabでの採用GPU。80GB版の割当と8,192 tokenのbackward成立をそれぞれ確認する |
| Colab Pro A100×1（40GB版） | 約62.5GBの基盤重みをGPU内へ全て置けない | A100という選択名だけで上の構成を開始しない。CPUへの重み退避やQLoRAへの変更は別の設計変更として扱う |
| Colab Pro L4 24GB×1／T4 16GB×1 | Kaggle L4×4とはGPU台数・容量が違う | 今回のBF16学習用A100の自動代替にはしない |
| H100 80GB×2・外部クラウド | 合計160GB。公開学習報告はある | 前の選定を撤回。今回指定されたKaggle・Colab Pro内の構成ではない |

GPU容量は[NVIDIA L4](https://www.nvidia.com/en-us/data-center/l4/)、[A100](https://www.nvidia.com/en-us/data-center/a100/)、[H100](https://www.nvidia.com/en-us/data-center/h100/)も参照。複数GPUのメモリが自動で1つの領域になるわけではない。A100の単体性能とL4×4の学習速度は、GPU台数・CPU offload・通信を含めた同条件の実測なしには順位を確定しない。

[FSDP2](https://docs.pytorch.org/tutorials/intermediate/FSDP_tutorial.html)は必要な層の重みを集めて計算し、再び分割する。Kaggleでは[AccelerateのFSDP2対応](https://huggingface.co/docs/accelerate/main/en/concept_guides/fsdp1_vs_fsdp2)とCPU offloadを使い、4 GPU・各1例・gradient accumulation 4回とする。ColabはFSDP2を使わず、1 GPU・1例・accumulation 16回。いずれも16例／更新を保持し、データ・損失・1 epoch・8,192 tokenを変えない。

Assumption: 上記の分割・退避・再計算で、指定checkpoint・8,192 tokenのBF16学習が成立する。どちらも未実測であり、通常の学習stepのbackwardと保存・再開で確認する。Colabの80GB割当と、80GBで学習できるかは別の確認事項。容量不足時にモデル・量子化・contextを自動変更しない。

### KaggleとColab Proの利用条件

- [Gemma 4コンペの公式概要](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)はL4×4・96GB、GPU quotaの消費が従来環境の2倍、インターネット無効を案内している。依存wheelと学習データ・重みは事前に入力へ添付する。[Kaggle CLI公式資料](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md)のGPU一覧にはH100/A100もあるが、コンペ・管理者による制限を明記している。[AIMO3のH100](https://www.kaggle.com/competitions/ai-mathematical-olympiad-progress-prize-3/overview/partnerships-and-additional-resources)は同コンペ用であり、本件に流用する前提にしない。
- [Google側の2026-08-10の回答](https://github.com/googlecolab/colabtools/issues/6076)は、H100とG4を当時Pro+限定に変更し、H100は継続する可能性、G4はProへの再提供を検討していると説明している。この回答以降のPro向けH100開放を確認できなかったため、今回はH100を選ばない。G4もProでの利用を確保済みとは扱わない。
- [Colab公式CLI](https://github.com/googlecolab/google-colab-cli)はA100を選択肢とし、対応するCPU/T4/A100のHigh RAMについてPro/Pro+の利用資格を説明している。ただし[実際の割当の報告](https://github.com/googlecolab/google-colab-cli/issues/47)では、`A100`指定で40GB、Web UIの大容量設定で80GBが観測されている。この報告者はPro+利用者であり、それだけでユーザーのProでも80GBを保証しない。
- [Colab公式FAQ](https://research.google.com/colaboratory/faq.html)では有料プランでもGPU・利用枠は変動し、High RAMはsystem RAMの説明である。GPUの80GBを確認するには割当後のGPU機種・メモリ表示を使う。Pro+の24時間継続実行をProへ適用せず、Proは一般の最大12時間という説明と途中切断を前提に保存・再開を設計する。

Colabでは80GB版を選択・割当できる場合に今回のBF16条件を使う。40GB版しか使えない場合は、現行のBF16案をそのまま実行可能とは案内しない。QLoRA（量子化した基盤重みにLoRAを学習する方式）は候補になり得るが、指定QAT重みからさらに量子化する差が入るため、今回は自動切替条件に加えない。

### 公開Notebook・Discussionと学習完了の証拠

以下は2026-10-14に確認した。公開Notebookの最新ソースと取得できた公開ログを照合しており、全versionを調べたという主張ではない。

| 一次資料 | 確認できた実績・条件 | 選定に使う範囲 |
| --- | --- | --- |
| [Gemma4-31B-Unsloth](https://www.kaggle.com/code/danielhanchen/gemma4-31b-unsloth) | ログはT4×2、通常版31Bの4-bit学習、60 steps、2,668.3194秒＝44.47分。ソースのmodel上限は8,192 token、FineTomeの先頭3,000例、実効batch 4。Colab向けの説明・metadataはA100だが取得時の実行GPUはT4 | 量子化した31Bを小容量GPUで学習できた実例。全例8,192 token、全3,000例の1 epoch、A100の実測、指定QAT版のBF16学習とは解釈しない |
| [Can Gemma 4 Fix an Unseen Repo? 31B QLoRA Study](https://www.kaggle.com/code/denpugovkin/can-gemma-4-fix-an-unseen-repo-31b-qlora-study) | ソースはT4×2・4-bit・1,024 token。取得時ログは依存package解決の`ResolutionTooDeep`で学習前に終了 | 設計例として参照。今回取得したrunを学習完了実績に数えない |
| [Gemma 4 31B QAT LoRA SFT Trainer](https://www.kaggle.com/code/keykavus/gemma-4-31b-qat-lora-sft-trainer) | ソースの学習部分はsimulateと明記され、mock adapterを作る処理 | 学習GPUの成功実績として使わない |
| [Suggestions on infra for post training, SFT, and RL?](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743186) / [Request to Organizers to provide GPU access](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/744256) | 約63GBの重みと資源不足、4 L4やUnslothの利用案を議論 | 学習資源の問題を裏付けるが、L4上で今回の学習を完了した証拠ではない |
| [The top of the leaderboard is dominated by those who trained LoRA's](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748051) | 投稿者はコメントで自分ではLoRA未学習と明記。他の参加者は評価変動を指摘 | タイトルを上位解法の学習GPUやLoRA効果の実証として使わない |
| [Fine-Tuning and Serving Gemma 4 31B on Google Cloud TPU: A Technical Comparison with GPU Baselines](https://arxiv.org/html/2605.25645v1)（2026-05-25） | 著者報告でH100 80GB×2・NVLink、通常版31BのBF16 LoRAとFSDP。結果節は4,096 token、rank 64、実効batch 8、CodeV-R1 10K例、1 epoch・1,244 steps、5.39時間、486 tokens/s | 31Bを2 H100で分散学習した直接の根拠。ただし今回のQAT版・8,192 token・編集教師とは異なる。データ処理節には3,072 tokenの記載もあり、今回の所要時間へ換算しない |
| [VESSL AIのA100/H100/B200学習ベンチマーク](https://vessl.ai/en/blog/lora-finetuning-cost-a100-h100-b200)（2026-06-04） | 通常版31BのLoRA、ShareGPT、2,048 tokenのpacking、各8 GPU。各GPUで調整した構成の表ではH100 9,559、A100 4,746 tokens/s。相対token単価はH100 1.04、A100 1.00 | H100の学習性能を選ぶ補助根拠。約2.0倍はこの表の比であり、同一設定のGPU単体比較や今回の2 GPU・8,192 tokenの倍率ではない。最安を示す資料でもない |

H100論文は著者による完了報告で、こちらでrunを再現した結果ではない。同論文のTPU/GPU比較には損失対象tokenの違いも記載されており、TPUの速度・lossの優位をそのまま公平な比較として採用しない。VESSL記事の本文には別の速度倍率もあるため、上では具体的な表の数値だけを採った。

競技に近い別の完了例として、[gemma4-swe-kitのTPU実装](https://github.com/damsolanke/gemma4-swe-kit/blob/main/examples/tpu/README.md)はKaggle TPU v5e-8、QAT未量子化version 2、8,192 token、後半30層のrank 32で、作者が学習約6.15時間・session約7.2時間を報告している。checkpointとadapter変換の参考になるが、GPU実績やLoRAによる競技スコア改善の証明には含めない。

### 所要時間と費用の扱い

公開ログの44.47分と著者報告の5.39時間は、上表の条件での実測・報告値である。今回の外部課題の採用数、編集例数、実際のtoken長が確定していないため、これらを比例計算して学習時間を断定しない。最初の通常学習から処理済みtoken、step時間、保存時間、GPU使用量を記録し、その実績で残りを判断する。時間予測だけの予備実行は設けない。

今回の資源上限はKaggleの残GPU quotaとColab Proのcompute units残高・実際の消費率で確認する。Pro+への変更、追加compute units購入、外部GPU契約は前提にしない。A100を何時間使えるかは過去の料金・消費率を固定値として使わず、実行時の表示で確認する。データ準備はGPUを使わずに進め、GPU枠は学習に使う。100 stepsまたは30分の早い方でcheckpointを保存し、ColabではGoogle Driveへ永続化する。ColabのPro+向けバックグラウンド継続を前提にしない。

### 対応するcheckpoint

[GoogleのQAT紹介](https://blog.google/innovation-and-ai/technology/developers-tools/quantization-aware-training-gemma-4/)は、未量子化checkpointとvLLM向けのcompressed-tensorsを公開し、Transformers等による追加学習を案内している。[未量子化モデルカード](https://huggingface.co/google/gemma-4-31B-it-qat-q4_0-unquantized)と[指定量子化モデルカード](https://huggingface.co/google/gemma-4-31B-it-qat-w4a16-ct)を照合した。

通常の`gemma-4-31B-it`へ変更せず、QAT後の未量子化checkpointを学習元にする。学習はBF16、推論は親と同じ4-bitなので数値差は残る。adapterのファイルを読み込めたことだけで互換性を確認したとせず、更新されたparameter、出力確率への影響、実際の課題解決を確認する。

### 公開実装から採った設定と採らなかった設定

| 一次資料（2026-10-14確認） | 確認した内容 | 本候補への反映と限界 |
| --- | --- | --- |
| [Axolotl Gemma 4ガイド](https://docs.axolotl.ai/docs/models/gemma4.html) | 31BのLoRA・FSDP2例がある。global attentionのhead dimension 512にはFA2だけで対応できず、local層のFA2とglobal層のSDPAを組み合わせる実装を説明。gradientの急増への対策として学習率5e-5・gradient clip 0.1を案内。 | 同じattention構成と学習率・clipを採用。選定GPU上の本候補のメモリ実測値だとは扱わない。 |
| [31B LoRA FSDP2設定](https://github.com/axolotl-ai-cloud/axolotl/blob/main/examples/gemma4/31b-lora-fsdp.yaml) | 1 epoch、BF16、gradient checkpointing、activation offload、Cut Cross Entropy、FSDP2を設定している。参照設定のrank 256は親のserving上限128を超える。 | 分散・メモリ対策を参考にし、rankは16へ固定。KaggleはCPU parameter offloadも使い、ColabはFSDP2を外す。データ、基盤checkpoint、全ハイパーパラメータをそのままコピーする再現実験ではない。 |
| [競技参加者のTPU LoRA実装](https://github.com/damsolanke/gemma4-swe-kit/blob/main/examples/tpu/README.md) | KaggleのQAT未量子化checkpoint version 2を使い、PEFT形式へexportしている。作者はTunixとvLLMのK/Vの扱いに注意し、q/o/downを学習対象にしている。 | checkpointの取得先とq/o/downの選択を参考にする。対象は全60層とし、TPUや層範囲を試す探索は採用しない。学習損失の改善は競技スコアの改善を意味しない。 |
| [公式config](https://huggingface.co/google/gemma-4-31B-it-qat-q4_0-unquantized/blob/main/config.json) / [chat template](https://huggingface.co/google/gemma-4-31B-it-qat-q4_0-unquantized/blob/main/chat_template.jinja) | text decoderは60層、`attention_k_eq_v=true`、global head dimensionは512、logit softcapは30。thinking channel、ツール呼び出しと応答に専用の境界がある。 | K/Vを初回の学習対象から外す。ツール境界に沿ってlossを限定し、思考文は生成せず、空thoughtの境界にもlossを掛けない。実装には親の推論checkpoint同梱版を使う。 |

既存の[公開Notebookの検討](../../experiments/exp005_external_rebench_edit_sft/requirements.md#公開notebookdiscussionから採るものと限界)も維持する。正解パッチの再実行や学習損失が良くても、追加学習後の課題解決を検証したことにはならない。

### 分割と入力範囲を固定した理由

[SWE-rebench V2](https://huggingface.co/datasets/nebius/SWE-rebench-V2)には環境復元用の`install_config`、正解パッチ、テスト情報がある。データカードは他のbenchmarkとの重複確認も求めている。公開課題の4リポジトリ・forkと重複を除外し、repo groupを80/10/10へ分ける。学習例へ展開してからランダム分割する方式は選ばない。

1例で1編集を学習し、複数ファイルの全編集を順に生成する。長い例は古い履歴と周辺行だけを規則に従って減らし、教師の途中切断を避ける。上限に収まらないissueを学習から除いた数と規模を報告し、評価からは長さを理由に除外しない。これらの比率や入力範囲は初回の設計上の選択であり、公開資料が最適性を示した値ではない。

## 解釈

- 支持されたこと: 指定モデルと同じQAT系統の学習元、Gemma 4のFSDP2学習実装、ツール出力を限定して学習するための形式が公開されている。通常版31BのH100×2学習完了報告と、T4×2による4-bit学習ログも確認できた。
- 否定されたこと: 本構成を1台のL4へBF16のまま全部載せる設計には重み容量だけでも不足する。公開のrank 256設定は親のserving上限へそのまま転用できない。
- 未解決: 実測のメモリ・処理速度、外部課題の環境復元率、学習後の解決率。これらは決定済み方式の確認事項であり、初回方式の選択を未定に戻す理由にはしない。

初期のL4選定は推論環境との共通化を重視しすぎ、続くH100×2選定は利用環境の条件を明確にせず外部クラウドを前提にした。現在はユーザーが指定したKaggleとColab Pro内で選定し、Kaggle L4×4とColab A100×1を採る。L4を再び選ぶ理由は学習性能がH100より高いからではなく、本コンペ向けの利用資格が確認でき、分割と退避で現行のBF16学習を検証する構成を組めるためである。Colabの80GB割当、両構成の学習成立は別に確認する。4-bit再量子化とTPUへの移行は今回の確定条件に含めない。

## 関連ファイル

- 候補と決定した設定: [external_rebench_edit_sft](../../experiments/exp005_external_rebench_edit_sft/requirements.md)
- 親の結果・設定: [result.md](../../experiments/exp001_budget_fit_baseline/result.md)、[metrics.json](../../experiments/exp001_budget_fit_baseline/metrics.json)、[config.yaml](../../experiments/exp001_budget_fit_baseline/config.yaml)
- 保存したNotebook・metadata・取得時SHA: [Unsloth](../notebooks/gemma-4-developer-agent/danielhanchen__gemma4-31b-unsloth/)、[QLoRA Study](../notebooks/gemma-4-developer-agent/denpugovkin__can-gemma-4-fix-an-unseen-repo-31b-qlora-study/)、[QAT LoRA SFT Trainer](../notebooks/gemma-4-developer-agent/keykavus__gemma-4-31b-qat-lora-sft-trainer/)。最初の2件には取得した公開実行ログも保存。`.log.json`はCLI取得ログの内容を変えず拡張子だけを明示したもの。
- 保存したDiscussion本文・全コメント: [学習資源](../discussions/gemma-4-developer-agent/gemma-4-developer-agent-743186-suggestions-on-infra-for-post-training-sft-and-rl.md)、[GPUアクセス](../discussions/gemma-4-developer-agent/gemma-4-developer-agent-744256-request-to-organizers-to-provide-gpu-access-to-fine-tune-model.md)、[上位LoRAという主張](../discussions/gemma-4-developer-agent/gemma-4-developer-agent-748051-the-top-of-the-leaderboard-is-dominated-by-those-who-trained-lora-s.md)。同名JSONに未整形responseを保持。
- 今回の学習生成物: なし。モデル重み・外部課題全件は未取得。

## 次のアクション

2026-10-14の実装依頼により、確定した設計を[exp005_external_rebench_edit_sft](../../experiments/exp005_external_rebench_edit_sft/)へ移した。以後の入力準備と実行の案内は同実験のSESSION_NOTES.mdを参照する。選んだcheckpointとデータのrevision・SHA、依存packageを固定し、教師の再実行と同じ設定での学習・推論比較へ進む。学習GPUや分割を再度選択するための確認は不要。実験の採否は実行証拠に基づいてユーザーが判断する。
