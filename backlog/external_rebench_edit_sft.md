# external_rebench_edit_sft

- 候補名: `external_rebench_edit_sft`
- 状態: `設計可能・実験化未承認`
- 対応する上位仮説: `HYP-20261014-01`
- 関連する上位仮説: なし
- 作成日: 2026-10-14
- 最終更新日: 2026-10-14
- 依頼原文: 「exp001をベースにファインチューニングをする案を考えてください。公開ノートブックやディスカッションも参考にしてください。」「追加のデータセットは使用しないということですか？」「検討してください。公開ノートブックやディスカッションも参照してください。」「バックログを作成してください」「未決事項を決めてください」「L4にこだわらず、A100やH100も含めて学習用GPUを比較し、公開ノートブックやディスカッションの実績を踏まえて選定し直してください。」
- 期待する成果: 外部の実際のコード修正課題から編集操作を学習し、exp001と同じ探索・編集・検証手順、生成設定、実行制限で、追加学習なしより課題の解決数が増えるかを判別する。
- 親実験 / 比較対象: [現行の比較基準](KAGGLE_DIRECTION.md#現行の比較基準)にある[`exp001_budget_fit_baseline`](../experiments/exp001_budget_fit_baseline/)。対照は同じ評価環境で新しく生成する追加学習なしの予測とする。過去の保存パッチは誤差分析の根拠であり、新しいadapterの直接の対照にはしない。
- 優先度: P1
- 優先度の理由: 未着手候補の中では、外部データによる追加学習が、推論手順を変えずに編集の誤りを減らすかを先に検証したい。改善すれば操作履歴全体の学習へ進む根拠となり、改善しなければ編集操作だけを学習する方式の限界を調べる。既存の`public_fix_retrieval`は推論時の事例参照という別の問いを扱うためP2を維持し、本候補の成功を着手条件に加えない。既存実験の実施済み比較・承認済み作業を中止または完了扱いにする優先度変更ではない。所要時間の予測は優先度の根拠にしない。
- `backlog/KAGGLE_DIRECTION.md` の対応箇所: [検証中の仮説](KAGGLE_DIRECTION.md#検証中の仮説)、[未着手バックログ](KAGGLE_DIRECTION.md#未着手バックログ)

## 観測事実と根拠

- 実測済みの事実: exp001の環境修復後の保存パッチ再採点は54/129。以前の31/129との差は評価環境の修復によるもので、モデル改善ではない。参照修正が複数ファイルに及ぶ課題の合格は7/38で、失敗75件には空パッチ9件、再現・調査コードまたはdummyだけで本体が未変更の8件が含まれる。根拠は[公開データとexp001の誤差分析](../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md)、[exp001の結果](../experiments/exp001_budget_fit_baseline/result.md)、[metrics](../experiments/exp001_budget_fit_baseline/metrics.json)。これらは編集学習を試す動機であり、その効果の証明ではない。
- 根拠ファイル / 一次資料: 上記の誤差分析、[親実験の契約](../experiments/exp001_budget_fit_baseline/requirements.md)、[設定](../experiments/exp001_budget_fit_baseline/config.yaml)、[検証方針](../docs/03_validation.md)、下記のデータセット・公開Notebook・Discussion、[学習構成とGPU選定の調査](../docs/surveys/gemma4-external-edit-sft-training-design_20261014.md)。外部資料の件数・実装の確認日は2026-10-14。
- 利用する保存済み生成物とSHA: 公開課題snapshotと親実験の実行証拠は親の`config.yaml`・`metrics.json`を正とする。本候補の外部学習データ、分割manifest、adapterは未作成。実験化時に親source/configのSHAも固定する。exp001の成功した操作履歴を追加学習に流用しない。
- 調査・実行時に確認する事項: ライセンス・重複・品質条件を適用した後の件数、リポジトリ数、複数ファイル修正の割合、実行環境が復元できる割合、正解パッチと編集操作の再実行成功率、各splitの件数・ID・SHA、trainable parameter数、実際のメモリと進捗、評価結果。KaggleのL4×4利用枠、Colab Proで実際に割り当てられるA100のGPUメモリ容量とcompute units残高・消費率、host RAM・空きディスク、8,192 tokenでのbackwardと保存・再開、指定推論モデルへのadapter適用も確認する。方式は下記に固定し、割当や実測値の確認と区別する。
- 先行条件 / 依存: 外部課題の固定revision、修正前コードとテスト環境、下記のQAT学習checkpoint、学習と推論に使うKaggle L4×4の利用枠、重みのロード・CPU offload・保存に必要なhost RAMと永続ストレージ、adapterを読み込める指定推論モデル、共通の評価環境。Colab Proで学習する場合はA100 80GB×1の割当が条件であり、Pro加入やHigh RAM表示だけで80GBと見なさない。学習実行先の指定がなければKaggleを既定とする。データ取得・分割・教師生成と資源確保が済むまで学習できず、adapterと対照環境が揃うまで性能比較できない。exp002・exp003の完了や採否は着手条件にしない。
- 仮定: Assumption: 正解パッチを実際に適用できる編集操作へ変換して学習すると、文字列置換の失敗や不整合な複数箇所編集が減り、課題全体の解決数にも反映される。編集対象を与える教師だけでは探索能力が改善しない可能性がある。

### 外部データの選定

| データ | 確認した内容と適合性 | 今回の扱い |
| --- | --- | --- |
| [SWE-rebench V2](https://huggingface.co/datasets/nebius/SWE-rebench-V2) / [論文](https://arxiv.org/abs/2602.23866) | 全32,079課題、20言語、3,617リポジトリ。公開統計のPythonは7,243件。問題文、base commit、正解パッチ、テスト情報、実行環境、リポジトリのライセンス情報がある。データセットはCC BY 4.0で、元コードのライセンスは別に確認が必要。Python全行の品質・重複確認は未実施。 | 第一候補。Pythonの実課題から、親実験の編集ツールで実行できる教師を作る。7,243件すべてを使うと確定したものではない。 |
| [SWE-rebench OpenHands trajectories](https://huggingface.co/datasets/nebius/SWE-rebench-openhands-trajectories) | 著者集計は67,074履歴、成功32,161履歴、解決した課題3,792件。Qwen3-CoderとOpenHands由来で、親のツール名・会話形式とは異なる。 | 操作履歴全体を学習する後続案。成功フラグだけで採用せず、環境と編集の再実行を確認する。 |
| [Gemma 4 SWE Agent Trajectories](https://www.kaggle.com/datasets/adesolanke/gemma4-swe-agent-trajectories) / [変換実装](https://github.com/damsolanke/gemma4-swe-kit) | 上記履歴の変換版。著者の絞り込み後は1,427履歴・1,162課題・814リポジトリ。平均約43 tool callsでexp001の28回上限より長い。ツール応答には再構成した値があり、実際の再実行と同一ではない。httpx除外などの主張は全行で独立検証していない。 | 形式変換の参考。初回の教師にはそのまま投入しない。編集対象やテスト編集、履歴長の整合を確認した後の候補。 |
| [SWE-Hero](https://huggingface.co/datasets/nvidia/SWE-Hero-openhands-trajectories) / [論文](https://arxiv.org/abs/2604.01496) | 現行カードは34,269履歴・11,766課題。SWE-Gym、R2E-Gym、SWE-rebench由来の履歴を含み、混合すると出典をまたぐ重複に注意が必要。データセットはCC BY 4.0。 | 後続の比較対象。今回同時に混ぜず、追加するなら課題・リポジトリの重複除外後に効果を分けて比較する。 |
| [SWE-smith Python](https://huggingface.co/datasets/SWE-bench/SWE-smith-py) / [論文](https://arxiv.org/abs/2504.21798) | 現行カードは50,908課題・131リポジトリ。既存コードへ変更を加えて作った合成課題で、実際のissueから作るSWE-rebenchとは分布が異なる。データセットはMIT。 | データ拡張の後続案。初回は混ぜず、使用時は壊したコードと復元する正解の向き、実行テストを確認する。 |

### 公開Notebook・Discussionから採るものと限界

- [Gemma 4 — Validated Oracle Trajectories](https://www.kaggle.com/code/kevindiazcordova/gemma-4-validated-oracle-trajectories): 正解パッチをツール操作へ変換し、実行・採点で確認する方法を参考にする。正解を知って編集対象を選ぶ探索過程は模倣しない。このNotebookの正解パッチ再現率は、追加学習後の解決率の根拠にはならない。
- [Gemma 4 — Task Soundness, Serving and Evaluation](https://www.kaggle.com/code/dmitriigluzdov/gemma-4-task-soundness-serving-and-evaluation): LoRAの小規模な確認では、学習損失が下がってもRichの16課題・2回の生成でbase 4/32、adapter 2/32だった。短い時間制限と小さい評価集合の結果であり、LoRA一般の否定にも、本候補の改善予測にも使わない。学習損失とは別に課題全体を評価する根拠とする。
- [高品質な学習データに関するDiscussion](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748756): 成功したモデル出力の選別や強いteacherの利用案は参考になるが、計画・提案と実測の改善報告を区別する。
- [モデル利用条件に関する主催者のDiscussion](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/742807): 外部モデル・生成物の扱いはコンペ規約とライセンス条件に従う。これを、外部データの全行が無条件に利用可能だという根拠にはしない。[公式規約](../docs/official/rules.md)と各データの出典を併せて確認する。
- [Gemma 4 TFD Trajectories Starter](https://www.kaggle.com/code/rajrajak99/gemma-4-tfd-trajectories-starter-multi-turn-eda)はデータ探索と形式説明が中心で、記載された効果に対応する学習比較を確認できなかったため、改善の根拠として採用しない。
- 学習GPUの再選定では、[Unsloth公開Notebook](https://www.kaggle.com/code/danielhanchen/gemma4-31b-unsloth)の実行ログ、学習資源を扱うDiscussion、2台のH100による31B学習報告、A100/H100の公開ベンチマークを照合した。Unslothの取得時ログはT4×2・4-bit・60 stepsで44.47分であり、Notebook内のColab A100案内をA100の実測と取り違えない。資料ごとの条件・実績と限界は[GPU比較と公開実績](../docs/surveys/gemma4-external-edit-sft-training-design_20261014.md#公開notebookdiscussionと学習完了の証拠)を正とする。

## この候補が直接検証する仮説と範囲

- 上位仮説のうちこの候補が検証する範囲: 外部リポジトリの実課題から編集操作を教師として作り、Gemma 4 31Bへ追加学習する効果。探索から提出までの操作履歴全体の学習は含まない。
- この候補の具体的な仮説: 外部課題の正解パッチを再現できる編集操作をSFT（supervised fine-tuning、教師あり追加学習）し、LoRA（low-rank adaptation、少数の追加パラメータを学習する方式）として読み込むと、exp001の実行手順を変えずに、学習で使わないリポジトリの課題の解決数を増やせる。
- 仮説が正しい場合に期待する観測: 追加学習なしより解決数が増え、解決から失敗へ変わる課題数を、失敗から解決へ変わる課題数が上回る。編集ツールの失敗や不整合な編集の減少は補助的に確認する。
- 仮説を棄却する観測: 教師の再実行、学習、adapterの適用、同条件の評価が成立しても、確認用の課題で改善が再現されない場合、このデータ構成・編集操作の教師・学習条件による改善仮説を支持しない。編集単体の正確さや学習損失だけでは支持・棄却しない。
- この候補だけで上位仮説を判断できるか: いいえ
- 上位仮説の判断に残る検証: 操作履歴全体を学習する方式、別の外部データ・教師との比較、繰り返し生成による変動、公式hidden testへの転用。初回の編集学習が改善しなくても、外部データによる追加学習全般を棄却しない。

## 入力・予測対象・出力・推論方法

- input: 問題文全文、親のsystem instructionと全ツール定義、編集直前のコードを実際に読んだ応答、同じissueの直前最大2回の編集履歴。1例で次の1編集を予測し、コード範囲と長さの処理は「確定した設計」に従う。正解パッチ、評価用test patch、正解を参照して生成した仕様・説明を入力へ混ぜない。
- target / objective: 正解パッチから構成した`edit_file` / `write_file`の呼び出しと引数を予測する。修正前コードへ順に適用でき、必要な複数ファイル・複数箇所の編集が完了することを確認した教師を使う。正解を知って選んだ検索やファイル選択を、モデルが自力で探索した教師として扱わない。
- output: 学習時は編集操作のassistant出力。推論時はexp001と同じツール呼び出しを繰り返し、最終的なコード差分を提出する。正解diffを文章で生成する課題への置換はしない。
- loss: 現在の編集操作のassistant出力tokenだけに交差エントロピー損失を適用する。問題文、ツール定義・応答、以前の編集、正解から組み立てた探索操作、思考channelとその境界は損失から除外する。思考文は生成しない。親の推論tokenizer/templateに揃え、ツール呼び出しの開始から終了までを教師とする。具体的なmaskは「確定した設計」に記録する。
- decode / 推論方法: exp001のinstruction、ツール、sampling設定、thinking設定、生成token上限、28 tool calls・8分の制限を固定し、adapterの有無だけを比較する。設定の正本は親の`config.yaml`。学習時だけ正解を使って提示したファイルを、評価時に与えることはしない。
- 処理単位: 元のissueを保持した複数ターンの編集例。分割・重複除外は元課題とリポジトリ単位で先に行い、その後で学習用の例へ展開する。同一課題から作る複数例を別splitへ分けない。
- 実装区分: 正解パッチから編集ツールの操作を作り、実行とテストで確認する中核を保持する。参照Notebookの探索・提出までの全操作再現から編集段階へ範囲を限るため、予定区分は`staged-faithful`（[このリポジトリ内の管理用語](../docs/glossary.md)）。探索能力の学習や参照Notebook全体の再現を主張しない。

## 親実験からの差分

- 変更するもの: QATの未量子化checkpointへ、外部データの編集操作だけを使うBF16 LoRAを学習し、親の指定量子化モデルへadapterを追加する。checkpointと学習条件は「確定した設計」に固定する。
- 固定するもの: 評価課題、修正前snapshot、採点環境、失敗の扱い、指定Gemma 4 31B推論モデル、agent instruction、ツール、生成設定・制限。評価では両条件とも正解や教師を与えず、課題開始からパッチ生成・採点まで実行する。
- 再利用するコード / config / 生成物: [exp001の推論source](../experiments/exp001_budget_fit_baseline/exp001_budget_fit_baseline_inference.py)、親の設定・修復済み採点処理。過去の操作履歴は誤差分析だけに使う。
- 新しく作るもの: 出典・ライセンス・重複判定・分割を記録するmanifest、外部環境での教師作成と再実行処理、学習Notebook、adapter、同条件の比較結果。実験化の承認後に実験ディレクトリへ作る。

## 最小の反証可能な検証

- 検証方法: 下記のデータ準備後、外部データによる1つの学習条件と追加学習なしを、同じ評価課題・環境で比較する。公開129課題は両条件とも新たに生成して全件採点し、外部の確認用splitも比較する。課題全体の解決を測る本比較を、教師のパッチ再現率や学習損失の確認で代替しない。
- variant / config / fold / booster数: 初回は追加学習なし1条件と、1 epoch終了時のadapter 1条件。公開課題は各129件、外部確認用splitは採点環境を確認できた全件。外部のrepo groupを80％／10％／10％へ固定分割し、調整用は編集損失と実装の診断に使う。最終確認用はcheckpoint・設定選択に使わない。rankや学習率の探索、最良checkpointの事後選択はしない。
- control再学習: なし。比較対象は親の未追加学習モデルを使う。ただし対照の推論・採点は新たに実行する。
- 実行資源と依存関係: KaggleではL4 24GB×4台、4 processのFSDP2（Fully Sharded Data Parallel、重みをGPU間で分割する方式）、CPU parameter offloadとactivation offloadを使う。Colab ProではA100×1を選び、今回のBF16学習は80GB版を割り当てられた場合に限る。Colabは1 process、FSDP2なし、CPU parameter offloadなし、activation offloadあり。どちらもgradient checkpointingを使う。両方を実行する比較実験ではなく、指定した環境で1本のadapterを学習するための実行構成。指定がなければKaggleを使い、Colabを指定された場合だけ初回フル学習をColabで行う。推論・公開課題評価・公式評価は親と同じKaggle L4×4、tensor parallel size 4。H100×2を外部クラウドで借りる案は今回の対象外。所要時間予測だけの予備実行は設けない。

## 確定した設計

### データと評価分割

対象はSWE-rebench V2のPython課題。許可する元コードのライセンスはMIT、Apache-2.0、BSD-2-Clause、BSD-3-Clauseとし、CC BY 4.0のデータ出典・表示も記録する。公開129課題とその4リポジトリ・forkを除外する。基盤モデルやGPUを変更してデータ量を増やす案は初回には入れない。

- 課題展開前に、同一の元issue・PR・commit、正規化した同一パッチを照合して重複を除く。近似パッチは追加・削除コードのtoken 5-gram Jaccard係数0.9以上、両方50 token以上を照合対象とし、修正前コードの一致も確認する。一般的な短い1行修正だけで無関係なrepoを同一扱いにしない。正規化で改行・空白・diffの行番号を除き、識別子・リテラルを保持する。
- GitHubの元repoとforkを同じgroupとし、repoをまたぐ同一課題・近似修正があれば同じgroupへ統合する。このgroupは分割のための単位で、モデルの入力には使わない。公開課題とつながるgroupはすべて除外する。
- 各group内の正規repo名を辞書順に連結し、`20261014:`を前置したUTF-8文字列のSHA-256でgroupを並べる。先頭からgroup数の80％をtrain、次の10％を調整用、残りを確認用に割り当てる。境界はそれぞれ全group数×0.8、×0.9の切り捨て。比率はリポジトリgroup数に対するもので、課題件数の比率は別に報告する。
- 分割後の品質確認で件数が減っても再配分・seed変更をしない。いずれかのsplitが空ならデータ条件の不成立として止める。採用可能なtrain課題は全件を1 epoch使い、1 repoあたりの上限や短い修正だけへの選別は追加しない。
- 公開129課題は追加学習・checkpoint選択に使わない。外部の確認用課題は、正解を入力せず課題開始から実行する。正解パッチ・空パッチの採点環境確認はモデル比較前に済ませ、比較開始後に都合の悪い課題を除外しない。
- 外部環境は`install_config`と元repoのbase commitを用いてKaggleの課題ごとの隔離環境へ再構成する。コンペの公開課題用環境を他repoへそのまま流用しない。必要な依存や元データのテスト結果を再現できない課題は、学習・確認用ともモデル比較前に理由付きで除外する。復元率とrepo・修正規模の分布変化を報告する。

### 編集例の作り方と長い入力

1. 正解のソース変更を相対pathの辞書順、同一ファイルでは後方のdiff hunkから順に再実行する。既存ファイルは一意に一致する文字列を指定する`edit_file`、新規ファイルは`write_file`に変換する。置換文字列には必要な既存の文脈を足し、一致が1か所であることを確認する。バイナリ、rename、ファイル削除、テスト変更が不可欠な課題は初回の編集教師の対象外とし、理由を保存する。
2. 各編集の直前状態から、置換範囲とその前後40行を`read_file`で実際に読む。新規ファイルでは、同じissueの既存変更ファイルの読み取り結果があれば併記する。現在のコード位置をgoldから選んだ読み取り要求と応答は入力だけに使い、読み取り要求へ損失を掛けない。将来の編集結果・ファイル内容は入力しない。
3. 1つの編集例には、問題文全文、system instruction、ツール定義、直前最大2回の完了した読み取り・編集・実応答、今回の読み取り応答、今回の編集出力を含める。全ソース変更を順に再実行し、最終パッチとテストを確認する。複数ファイルの変更を1ファイルの教師へ置き換えない。
4. 入力と教師の合計上限は8,192 token。超える場合は古い完了済み履歴を1回分ずつ外し、次に読み取りの前後行を40→20→0行と縮める。その範囲を再度実際に読み、応答を更新する。問題文、system instruction、ツール定義、置換対象、出力引数は途中で切らない。それでも超過する編集があれば、そのissue全体を学習例から除き、長さと変更ファイル数を記録する。
5. この長さ制約は学習用の教師化に適用する。公開129課題と外部確認用課題を学習windowの長さで除外しない。長い課題への効果は全体の解決率で確認する。

### checkpoint・学習条件

| 項目 | 決定値 |
| --- | --- |
| 学習checkpoint | `google/gemma-4-31B-it-qat-q4_0-unquantized`。Kaggleの`google/gemma-4/transformers/gemma-4-31b-it-qat-q4_0-unquantized/2`を固定入力にする。Colabへ配置する場合もファイル一覧と内容SHAで一致を確認。別の通常版checkpointへ置換しない |
| 学習GPU | Kaggle: L4 24GB×4台（既定）。Colab Pro: A100×1、BF16学習の実行条件は80GB版の割当。H100とPro+は採用条件に含めない |
| 推論checkpoint | exp001と同じ`google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2` |
| 基盤重み | QAT（quantization-aware training、量子化を考慮した学習）後の未量子化BF16重みを凍結。追加の4-bit再量子化は行わない |
| 実装 | AxolotlのGemma 4 LoRA構成、Transformers、PEFT。KaggleのみFSDP2を使う。学習用のtoken列と損失maskは事前生成して渡す。版とwheelを実験化時に固定 |
| LoRA対象 | text decoder全60層の`q_proj`、`o_proj`、`down_proj`。`k_proj`・`v_proj`、embedding、lm head、vision部分は対象外 |
| LoRA設定 | rank 16、alpha 32、dropout 0.05、biasなし、通常のLoRA scaling。全基盤重みを凍結 |
| 学習率・optimizer | `5e-5`、AdamW、betas `(0.9, 0.995)`、epsilon `1e-8`、weight decay 0。optimizer stateはFP32 |
| schedule | 1 epoch、cosine、warmup ratio 0.1、max grad norm 0.1。early stoppingや最良checkpoint選択は行わずepoch終了時を評価 |
| batch | KaggleはGPUごとに1例・4 GPU・gradient accumulation 4回。Colabは1 GPU・1例・accumulation 16回。どちらも通常16例／更新。末尾の不足分も使い、重複padding例には損失を掛けない |
| 長さ・packing | 最大8,192 token、別issueを連結するpackingなし。上限内では動的padding |
| 乱数 | trainとデータ順のseedは20261014。推論は親と同じseed policyを維持し、新たなsampling seedは加えない |
| メモリ対策 | 共通でBF16計算、non-reentrant gradient checkpointing、activation offload、`use_cache=false`。KaggleはFSDP2のreshard after forwardとCPU parameter offloadを使い、4 processにモデル全体を重複ロードしない。Colabは80GBの1 GPUへ基盤重みを置き、CPU parameter offloadは無効 |
| attention・損失実装 | AxolotlのGemma 4 hybrid attention：local層はFlashAttention 2、global層はSDPA。Cut Cross Entropyで巨大な全token×語彙logitsの保持を避け、元のlogit softcap 30を維持 |
| accumulationの同期 | KaggleはCPU offloadと併用するため各microbatchで勾配同期し、`no_sync`を使わない。Colabは単一processでGPU間同期なし。どちらも各更新に含まれる全例・全microbatchの教師token数で損失を正規化 |

これらは初回比較の固定値であり、最適値という主張ではない。BF16学習と指定4-bit推論には量子化差が残るため、学習環境だけの評価で成功とせず、指定推論環境へadapterを読み込んだ結果を比較する。公開実装のK/V共有に関する注意を受け、初回はK/Vを学習しない。根拠と他GPUを選ばなかった理由は[調査レポート](../docs/surveys/gemma4-external-edit-sft-training-design_20261014.md)を参照する。

### 会話形式・損失mask・保存

- tokenizerとchat templateは親の推論checkpointに同梱された版を正とし、学習checkpointとvocabulary・特殊token ID・ツール出力形式が対応することを確認する。最新templateへの無断差し替えや独自のツールJSON形式を作らない。
- `enable_thinking=true`を保持し、教師に思考文は付けない。現在の編集直前に置く空のthought channelの開始・終了は入力側の文脈としてすべてmaskし、空の思考を出力すること自体は学習させない。教師は`<|tool_call>`から`<tool_call|>`までの編集呼び出しだけ。前の編集呼び出し、tool response、turn境界、paddingもlabelsを`-100`にする。空thoughtを条件にした編集学習が推論時の思考にどう影響するかは全課題評価で確認する。
- 学習の最初の通常stepでparameter更新・非ゼロ勾配・有限lossを確認する。8,192 tokenのbackward、混合長batch、softcapを含む損失計算、保存したadapterの再読込は実装の受け入れ確認とし、所要時間だけの予備実験にはしない。
- 100 optimizer stepsまたは前回保存から30分の早い方、epoch末尾、既知のジョブ期限の10分前にadapter、optimizer・scheduler state、乱数状態、samplerの位置、処理済み例数、設定・データSHAを保存する。保存と停止は完全なoptimizer stepの境界で行う。Kaggleはインターネット無効で事前添付した入力を使い、Notebookの保存対象出力へcheckpointを残す。Colabは大きい入力を`/content`へ置き、checkpointをGoogle Driveへ永続化する。Colab Proの最大12時間という公式説明を計画上の上限とし、それ以前の切断・compute units枯渇にも備える。Pro+の24時間継続やブラウザ切断後の継続を前提にしない。固定した基盤重みはcheckpointごとに複製せず、再開時もepoch数とscheduleを延ばさない。
- host RAMは指定したロード・offloadを実行できることが条件。実測のpeak RSS、GPUごとの容量・使用量、接続構成を保存する。ColabのA100が40GB版、または割当不可なら、このBF16設定では開始しない。High RAMはsystem RAMの選択であり、GPUが80GBになる保証として使わない。メモリ不足やkernel非対応なら実行不成立として止め、context短縮・NF4への再量子化・ColabでのCPU parameter offload追加・別GPUへの切替を無断で行わない。40GB版に合わせたQLoRA（量子化した基盤重みにLoRAを学習する方式）は今回の確定条件に混ぜず、必要なら別の設計変更として扱う。

データ準備では、次の条件を候補の設計として引き継ぐ。

1. SWE-rebench V2のPython課題を対象に、公開129課題の4リポジトリ（FastAPI、Rich、Requests、HTTPX）とそのforkを外部学習・調整・確認用データから除外する。課題IDだけでなく、元issue・PR、commit、近似したパッチを照合する。後で他のデータを足す場合も混合前に出典横断で重複を除く。
2. 「確定した設計」のライセンス条件を満たす課題を選び、データセットの表示義務と元コードの条件を記録する。不明なライセンスを推測で補わない。問題文や修正前状態が欠ける課題、評価テストと修正内容が対応しない課題は理由を記録して学習候補から外す。
3. 外部データはリポジトリ単位で分割した後に教師を作る。空パッチで必要なテストが失敗し、正解パッチで通ることを確認する。環境不備で確認できない学習候補は区別して記録する。評価用test patchは採点環境へ隔離し、学習入力やagentの作業領域へ入れない。
4. 教師の編集ツールを修正前状態から実際に再実行し、期待するソース変更とテスト結果を確認する。ツール応答を都合のよい成功文字列で埋めない。正解がテスト変更だけの課題や、親の制約では実行できない課題を混ぜない。複数ファイル修正を、小さい単一編集だけへ一律に切り捨てない。
5. 学習・読込の確認では、損失だけでなく、学習対象parameterの更新、adapter有無による固定入力の出力確率の差、指定推論環境でのツール形式の整合を確認する。ここで不成立なら実装を直し、性能の反証には数えない。成立すれば本比較へ進み、診断だけを反復しない。

## 成功条件と停止条件

- primary指標: 同じ課題集合における解決率・解決数と、課題ごとの成功／失敗の変化。公開129課題と外部確認用splitを別々に報告する。
- 成功条件: 公開129課題で失敗から成功へ変わる件数が逆方向の件数を上回り、条件選択に使っていない外部確認用splitでも改善の方向が一致することを、次段階へ進む根拠とする。小差だけで採用を確定せず、繰り返し生成での変動を区別する。最終的な採否はユーザーが判断する。
- 必須guard: 学習・評価のリポジトリ分離と重複除外、実際に再実行できる教師、正解情報の入力混入防止、同一の推論・採点条件、adapterの適用確認。公開129課題の環境エラーを都合よく分母から外さず、両条件の実行不備とモデル失敗を分けて記録する。
- 成功時の次段階: 改善と回帰した課題を確認し、採用可否、操作履歴全体の学習、外部データ追加のうち次に判別すべき問いを提案する。今回のバックログ作成は実験実行・公式submissionの承認を含まない。
- 失敗時の停止範囲: 編集操作を学習する今回の条件について結論を整理する。公開129課題の正解を追加して救済したり、複数データ・instruction変更を同時に足して比較の意味を変えたりしない。探索・検証・提出までの操作履歴を学習する方式は未検証として残す。
- 判断不能時の次の確認: 教師の再現、checkpointの対応、adapterの有効性、会話template、採点環境のどこが不成立かを切り分ける。実行成立後、公開129課題の解決数差が絶対値3件以内、または公開と外部確認用で改善方向が食い違う場合は、同じ両条件・全課題を追加2回実行して合計3回の変動を報告する。途中で学習し直したり評価集合を入れ替えたりしない。3回でも方向が安定しなければ判断不能としてユーザーへ結果を示す。

## 実行しないこと

- 禁止する代替実装、proxy、同一OOF上の救済探索: 公開129課題の正解・exp001の成功履歴を初回学習へ混ぜること、正解のファイル位置を評価時に渡すこと、外部の古いツール応答を未確認で流用すること、パッチ再現率や学習損失だけで改善と判定すること、推論モデル・instruction・制限を同時に変えること。ここでOOFはout-of-fold（学習に使わない分割への予測）であり、公開129課題で何度も選択した結果を未使用データ上の評価とは呼ばない。
- 壁打ちで採らなかった案と理由: 公開129課題だけで学習する初案は、元から小さく既に開発へ使っている集合をさらに分けるため、外部データを主とする案へ改めた。変換済みSWE-rebench履歴は長さ・ツール形式・テスト編集の整合が未確認であり後続案。SWE-Heroは出典重複、SWE-smithは合成課題との分布差があるため、初回に一括混合しない。推論時の事例検索は[別候補](public_fix_retrieval.md)として効果を分ける。

## リスク

共通の規約は[検証方針](../docs/03_validation.md)、[公式規約](../docs/official/rules.md)、[AGENTS.md](../AGENTS.md)を参照する。

- leakage / validation: 公開129課題は既に分析・開発に使っており、今回学習から除外しても未使用の評価集合には戻らない。外部課題のfork・同じPR・近似パッチ、後続データ間の重複にも注意する。基盤モデルの事前学習への混入は本候補だけでは確認できず、追加学習からの分離と区別する。
- hidden test: 公開4リポジトリを除いた外部学習で得た改善が、非公開課題や別言語にも移るとは限らない。公式hidden testとの完全な重複確認はできない。
- runtime / memory: Kaggle L4×4のFSDP2＋CPU offload、Colab A100 80GB×1のBF16＋activation offloadとも、本候補の8,192 tokenでの成立は未実測。H100×2の報告やT4×2の4-bit学習ログを今回の成功保証にしない。BF16の基盤重み、global attention、host RAM、保存領域、元データの環境復元を実行時に確認する。量子化した指定推論checkpointとの差も全課題で評価する。メモリ不足は実装・資源上の不成立として扱い、小さいモデルへの変更で置き換えない。
- 再現性: データrevision・採否理由・分割ID・ライセンス、コードと設定、teacher生成手順、損失mask、checkpoint・adapter、推論servingの版を記録する。元モデルの量子化方式や会話templateが変わった状態でadapterだけを比較しない。

## 未決事項

- なし

## 判断履歴

- 2026-10-14: ユーザーから外部データの検討不足を指摘され、公開129課題だけで学習する初案を見直した。外部データの適合性、公開Notebookの実装、Discussionの提案と実測を区別して確認した。
- 2026-10-14: SWE-rebench V2のPython課題から編集操作を作る案を第一候補として提案し、操作履歴全体や他データの利用を後続案として残した。ユーザーの「バックログを作成してください」に基づき本候補を保存した。バックログ作成の依頼を、未決の設計選択や実験実行の承認には読み替えない。
- 2026-10-14: 本候補をP1、推論時の事例参照を扱う既存候補をP2として整理した。実験の完了・採否、上位仮説の支持・棄却は確定していない。
- 2026-10-14: ユーザーの「未決事項を決めてください」に基づき、分割、教師の入力とmask、QAT checkpoint、学習条件、L4×4、再開と再比較の規則を本書の「確定した設計」へ固定した。以前の未決・暫定値の記述はこの決定で置き換える。状態を`設計可能・実験化未承認`へ変更し、実測メモリ・利用枠・生成物SHAは実行時の確認として区別した。実験の作成・実行はまだ行っていない。
- 2026-10-14（GPU再選定）: ユーザーからA100/H100を含む再比較を依頼された。公開Notebookのソース・実行ログ、Discussion全文、31BのH100×2学習報告とA100/H100ベンチマークを確認し、学習をH100 SXM 80GB×2・NVLinkへ変更した。L4×4の初期選定は推論環境との共通化を重視しすぎており、学習側の優位性を示す証拠がなかった。CPU offloadを外し、2 GPU・accumulation 8で16例／更新を維持する。推論のL4×4、外部データ・教師・評価分割・BF16・8,192 token・rank 16・1 epochは維持。上のL4学習の決定は履歴であり、現在の設計は本項で改訂した。環境の起動・学習・実験化は行っていない。

- 2026-10-14（Kaggle・Colab Proの指定）: ユーザーの「KaggleとColab Pro(Pro+ではない)それぞれで採用するGPUを考えてください」に基づき、KaggleはL4×4、Colab ProはA100×1を選定。現在のBF16案のColab実行は80GB版の割当を条件とする。KaggleにH100の識別子があることと本コンペで利用できることは別で、ColabのGoogle側回答もH100をPro+向けとしているため、外部H100×2の案を現在の採用構成から外した。Kaggleを既定、Colabは指定時の実行先とし、同じ実効batch・教師・データ・評価を保つ。GPUの取得可能性と学習成立は未実測。実験化・起動はしていない。

## 次セッションへの引き継ぎ確認

- 固定するものを一意に説明できる: はい。親の推論構成・課題・採点条件を固定し、adapter有無を比較する。
- 変更するものを一意に説明できる: はい。外部課題の編集操作を固定した条件で1 epoch学習し、指定推論モデルへLoRAを追加する。
- 最小検証と停止条件を一意に説明できる: はい。リポジトリgroupの固定分割、公開129課題と外部確認用での新規生成比較、必要時の合計3回比較、実行不成立と精度の反証の区別を記録した。
- 実行しないことを一意に説明できる: はい。公開課題を学習へ混ぜず、探索への正解混入や複数変更の同時導入をしない。
- 未決事項が明示されている: はい。未決事項はなし。次セッションの実装依頼では本候補と直接参照する根拠を読み、実験契約へ引き継ぐ。決定済みの方式を再度選び直すための確認は求めない。
