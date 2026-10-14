# exp003_v19_reference_reproduction 要件と実装方法

## 実験化の入口・引き継ぎ・承認

- 2026-10-11の依頼原文: 「v19_reference_reproductionを実装してください」
- 移行元: `backlog/v19_reference_reproduction.md`。設計可能・実験化未承認、未決事項なしの候補を実験化する。上位仮説はHYP-20261009-02。
- 実験化・実装・ローカル検証と実行packageの準備に続き、2026-10-11の「実行してください」でKaggleでの推論・共通再採点が承認された。submission、採否・完了判断は別途ユーザー判断とする。
- 下の移行元全文は承認前の履歴。現在の設定はconfig、進捗はSESSION_NOTESを正とする。
- 未決事項: なし。比較入力の生成、実行時の資源・互換性・精度は測定待ちであり、比較Notebook実行前に入力内容SHAを固定する。

## 手法契約

### 2026-10-12 公式提出の承認と提出経路

- ユーザーの「提出に進んでください」により、実測済みの原ZIPの公式submissionを承認。採否・実験完了の判断とは区別する。
- CPU・internet無効のsubmission Notebookで原ZIPと全11ファイルのSHAを検証し、同じbyte列をKaggle working直下のsubmission.zipへ保存する。公開課題、評価cache、checkpoint、モデル入力は読まず、公式採点でZIPのagentを実行する。
- 正のconfigのruntimeだけに提出経路を追加し、手法・生成制限は変更しない。rescore実行時のconfigはartifacts/rescore_v1/execution_config_local.yamlへ保存する。
- 受け入れ条件: 公開入力なし・差し替え時の実Notebook入口による同一ZIP出力、改変ZIPの拒否、対象実験の検査、Kaggle出力ZIPのSHAと全member一致、kernel version・出力名・submission refを固定した記録。LBは今回のrefの実測値だけを記録する。

### 元構成の保持

公開v19の原ZIPをそのまま保存・検証する。入力は問題文・ヒント・修正前snapshot、目的は公式必須テストを通すソース修正、出力はパッチと公式trace、損失・追加学習なし。root→SequentialAgent→code_analyzerを同じセッションで動かし、analysis_plan、実行経路の追跡、g4editのSEARCH/REPLACEを保持する。1課題1snapshotで課題間の状態共有なし。実装区分はfaithful、変更classはmechanismとparameter（このリポジトリ内の管理用語）。省略機構はない。

| 契約項目 | 実装箇所・方法 | 承認済み差分 |
| --- | --- | --- |
| input | inference_task / new_contextでgold、test_patch、採点nodeを除外 | 親の入力隔離を維持 |
| target / output | 公式Evaluatorとsave_task_result、元ZIPのsubmit_patch | trace・JUnit・SHAの保存を追加 |
| loss | 学習処理なし | なし |
| decode | 原ZIPのagent.yaml、sub_agents、sampling、g4-editを無改変でcompile | 外側の評価・記録のみ追加 |
| context unit | 公式Runner内の共有セッション、課題ごとに新規context | 親の逐次129課題評価を利用 |

## 実装方法

- 正の編集対象はconfigとJupytext percent形式のinference / rescore .py。各Notebookに入力確認、原ZIP検証、公式処理、記録を展開する。親にはcompact別名版がなく、現行の自己完結inferenceを構成参照元とする。
- `assets/v19_reference.zip`は保存済み公開Notebookの定数のみをASTで読み取り、Notebookを実行せず取得する。原ZIP・metadata・Notebook・11ファイルのSHAを照合し、ZIP本文・パス・参照関係・sampling・制限を保持する。ハイパーパラメータはconfigに明示し、ZIP内の値と不一致なら停止する。
- 親は候補保存後に環境修復済み。使用時点のconfigをassetsへ固定し、採用する評価ソースのSHAをconfigへ記録する。修復内容は親requirementsの2026-10-10改訂節を参照。依存隔離、fixture、限定skip、Pydantic両環境の評価を同じ本文で継承し、エージェント方針は継承しない。
- 親の240秒監査cacheは再利用しない。inferenceは全生成後にサーバーを止め、300秒でgold/emptyを独立sandboxから評価する。rescoreも同じ環境・300秒でgold/emptyを記録し、全129件の両構成の初回パッチを各1回採点する。環境確認結果が成立しなければ比較成立としない。
- 原設定での生成結果と、共通採点による保存パッチ比較を別ディレクトリ・別evidenceに保存する。親の代表値・結果は変更しない。親の旧生成環境とv19の修復後生成環境には差が残るため、エージェント構成だけの因果効果とは説明しない。
- compile後のroot / analysis_stage / code_analyzerの構造・output_key・生成設定を記録・検証する。実行traceから解析担当、移行、analysis_plan、追跡、編集、skill実行を確認する。静的宣言や単独rootだけで再現成立とは数えない。
- `prepare_comparison_inputs.py`は取得済みの両実験のcheckpointから初回attemptだけを読み、seal・manifest・課題順・パッチSHAを照合する。129 IDを保持し、未実施・中断・空パッチも入力に残す。正解・採点テスト・traceは比較入力へ含めない。再採点はモデルを起動しない。
- GPUはL4×4、固定Python 3.12 image、internet無効、逐次1構成・129課題1巡。追加学習、fold、booster、control再生成なし。CPU再採点は2構成×129件とgold/empty×129件。資源・quotaを起動前に確認し、同時実行枠はkaggle-platformの手順に従う。
- 課題ごとに初回attempt、パッチ、trace、JUnit、import先、実測時間とcheckpointを保存する。再開時には設定・source・入力・版の一致を必須とし、成功した再試行へ置換しない。Notebook終了が近い場合は課題境界で正常終了してoutputを取得し、同条件で残りを続ける。未完了を分母から除かない。

### 再開時の入力配置確認

元のinference sourceとmanifest照合を保持するため、`prepare_resume_notebook.py`で`resume_startup.py`だけをsetup直前へ挿入した自己完結resume Notebookを生成する。元の10章の本文を完全保持し、起動時にも追加ブロック以外のbyte一致と固定source SHAを検証する。checkpointは固定manifest SHAで一意に選び、sealと全file SHAを確認する。解決したresume_dirだけを実行用configへ反映し、元configと追加sourceのSHAを証拠として保存する。元の厳密なsource/config/model/package/runtime照合、初回attempt保持を緩和しない。これは入力配置の不備修正であり手法・生成・評価条件は変更しない。

## 探索幅とpivot判定

元のv19一式だけを比較し、別thinking設定や部品別の探索はしない。共通条件での得失と中核処理の実行証拠により採否をユーザーへ提示する。互換性不成立は手法への反証とせず、意味を変える修復は契約改訂を確認する。僅差・環境差・未完了では優劣を確定しない。詳細な成功・停止条件と残る検証は移行元全文を参照。

## 再現性・リスク

原ZIP、各ファイル、source、設定、wheel、image、モデル、入力tree、パッチをSHAで固定する。samplingの確率性は残り、1巡から決定性は判断しない。親の保存結果は比較入力だけに使用し、v19の生成へ渡さない。スコアは公開開発評価であり、交差検証やhidden評価ではない。skill互換性・thinkingの実効動作はKaggle実行時に確認する。

## 受け入れ基準

- 11ファイルと原ZIPの完全一致、参照設定とconfigの一致、公式compileに必要なroot・解析担当・skillの保持。
- 対象check-exp / test-exp / validate-exp、Notebook同期、package整合、戦略索引・リンク検証を通す。
- 評価はKaggleで全129課題とgold/emptyを保存し、共通300秒比較の初回パッチ不変・課題別得失・未完了を追跡できる。
- 実装検証と実行証拠を分け、実験の採否・完了はユーザーへ判断を依頼する。

## 判断履歴

- 2026-10-11: 「実行してください」で上記NotebookのKaggle実行を承認。構成・評価条件は変更しない。
- 2026-10-11: version 1が121課題で保存終了したことを確認後、再開用checkpointのprivate Datasetへの保存と、既存121件を保持した残り8件・採点環境確認のL4×4再実行について「アップロードと再開を承認する」と明示承認。元の生成条件と初回パッチは保持する。
- 2026-10-11: 実装依頼を実験化承認として受領。候補の固定参照を照合し、親の評価環境修復を引き継ぐ。元構成の中核と11ファイルは保持する。
- 候補時点の観測、仮定、優先順位、禁止事項、判断履歴は以下へ全文移行する。

## 移行元候補の全文（承認前の履歴）

# v19_reference_reproduction

- 候補名: `v19_reference_reproduction`
- 状態: `設計可能・実験化未承認`
- 対応する上位仮説: `HYP-20261009-02`
- 関連する上位仮説: HYP-20261009-01。同じ課題・制限で手順を比較する既存仮説とは区別し、本候補では元の生成設定・実行制限を含む構成全体を比較する。
- 作成日: 2026-10-09
- 最終更新日: 2026-10-10
- 依頼原文: 「exp001が完了していなくても並行して進められる案はありますか？」「バックログに追加してください」
- 期待する成果: 公開v19の解析担当・実行経路の追跡・専用編集処理を保持した再現結果と、Budget-Fitとの構成全体の比較に使える課題別証拠。
- 親実験 / 比較対象: 評価・記録コードの親と比較対象は`experiments/exp001_budget_fit_baseline/`。エージェントの参照実装は保存済みの公開v19。exp001を採用済みの基準とは扱わない。
- 優先度: P2
- 優先度の理由: 問題文に基づく確認手順の比較を先に扱う優先順位だが、その完了やexp001の結果を依存条件にはしない。公開された異なる構成を一式で再現し、単一エージェント以外の方向に比較を広げる。処理を個別に省略した案では、この構成全体の有効性を判断できないため中核をまとめて比較する。
- `backlog/KAGGLE_DIRECTION.md` の対応箇所: [検証中の仮説・未着手バックログ](../../backlog/KAGGLE_DIRECTION.md#アイデアバックログ)

## 観測事実と根拠

- 実測済みの事実: 保存済みNotebook内のZIPを、Notebookコードを実行せずメモリ上で復号・静的確認した。ZIPのSHA-256と11ファイルのハッシュはNotebookの宣言値と一致した。rootから共有セッションの解析担当へ移り、実行経路を追跡し、専用スクリプトで編集する設定を確認した。自分の環境での公式compile・モデル推論・解決数は未確認。
- 根拠ファイル / 一次資料: [公開全ソースNotebook](https://www.kaggle.com/code/yiyu0716/g4-v19-complete-harness-source)、[保存済みNotebook](../../docs/notebooks/gemma-4-developer-agent/yiyu0716__g4-v19-complete-harness-source/g4-v19-complete-harness-source.ipynb)、[metadata](../../docs/notebooks/gemma-4-developer-agent/yiyu0716__g4-v19-complete-harness-source/kernel-metadata.json)、[作者のDiscussion保存版](../../docs/discussions/gemma-4-developer-agent/gemma-4-developer-agent-747696-time-budget-and-thinking-gemma-4-coding-agent-experiments.md)、[既存調査](../../docs/surveys/gemma4-public-evaluation-guide_20261009.md)、親の`experiments/exp001_budget_fit_baseline/requirements.md`、`experiments/exp001_budget_fit_baseline/config.yaml`、`experiments/exp001_budget_fit_baseline/result.md`、`experiments/exp001_budget_fit_baseline/metrics.json`。
- 利用する保存済み生成物とSHA: 下表のNotebookと埋め込みZIPを固定する。11ファイルの個別SHAは同Notebookの`EXPECTED_FILES`を正とし、実験化時にも再照合する。親の評価コードは[確認手順を比較する実験の固定参照](../../experiments/exp002_issue_reproduction_verification/requirements.md#観測事実と根拠)と同じ時点を参照する。
- 調査・実行時に確認する事項: 公式compilerとskill実行の互換性、解析担当への移行・復帰と共有された計画、追跡・編集スクリプトの実行、thinking設定の実際の扱い、解決数、失敗理由、実測時間・呼び出し回数、生成パッチと環境確認。ZIPの静的確認だけで動作を確認済みとはしない。
- 先行条件 / 依存: 保存済み参照ソース、公式入力・指定モデル・wheelhouse・実行資源。exp001とexp002の完了・採否・スコア・生成パッチは設計、実装、単独評価の条件ではない。Budget-Fitとの共通条件での比較時だけexp001の課題別生成パッチと実行証拠を受け取る。
- 仮定: Assumption: 解析担当・実行経路の追跡・専用編集を組み合わせた構成は、追加の処理を含めてもBudget-Fitが解けない課題を解ける可能性がある。公開比較だけでこの環境の改善や個別処理の効果は保証されない。

| 固定する参照 | SHA-256 |
| --- | --- |
| 保存済みv19全ソースNotebook | `384837a20a4e7d8f9742d5cbbeafd780a98f1215ddd80eabaec6eeb4033e697e` |
| 同Notebookのmetadata | `fae24c7125488dccf5cf7363cf1de13e6774187db5a6fef21335625cdc97e383` |
| Notebook内の元ZIP | `7515f0d89f26218f0f88caf336fbb5ecaf9db967b3e78ec74870cadd11c54040` |
| `data/raw/tasks.jsonl` | `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6` |

参照は2026-10-09取得版に固定する。全ソースNotebookの実行はZIP作成であり、モデル評価ではない。作者の元の採点版は[Version 1](https://www.kaggle.com/code/yiyu0716/g4-pack-yiyu-v19-fixed-trace-t7p5?scriptVersionId=356344238)。公開スコアや8分・15分の開発評価を、本候補の7.5分設定による実測値へ転記しない。

exp001の参照パスは、バックログ保存時点ではローカル作業ツリーの未commit変更を指す。別checkoutで評価コードを再利用する場合は、[親コードの共有と照合](../../experiments/exp002_issue_reproduction_verification/requirements.md#観測事実と根拠)に従う。公開v19の参照NotebookはすでにGitで追跡されており、exp001の評価結果なしで参照できる。

## この候補が直接検証する仮説と範囲

- 上位仮説のうちこの候補が検証する範囲: 公開v19を中核処理・生成設定・実行制限ごと保持した再現と、Budget-Fitとの構成全体の比較。個別処理の寄与は分離しない。
- この候補の具体的な仮説: v19の11ファイルを保持して公式評価器で動かし、公開129課題の追跡可能な結果を作れる。その生成パッチを共通条件で採点した場合、Budget-Fitより解決数を増やせる。
- 仮説が正しい場合に期待する観測: 解析・追跡・編集が実行ログ上でも成立し、同じ採点条件で新しく解ける課題が失う課題を上回る。元の構成による全課題の到達範囲と実測した生成時間も説明できる。
- 仮説を棄却する観測: 中核処理が成立し、環境と採点条件も揃っているが、同条件の比較で解決数が増えない、または構成に伴う未完了が増える。僅差は反復を要する。compiler不一致・skill不動作・参照の破損は再現不成立であり、手法全体への反証とはしない。
- この候補だけで上位仮説を判断できるか: いいえ
- 上位仮説の判断に残る検証: 必要な反復、個別処理の寄与、他の組合せ、公式の合計生成予算への適合とhidden評価。生成時の予算を揃えた構成比較は別の検証になる。

## 入力・予測対象・出力・推論方法

- input: 公式評価器が提示する問題文・ヒントと修正前のリポジトリ。公開の正解パッチ・採点テストは推論へ渡さない。
- target / objective: 課題のソース修正を生成し、公式採点の必須テストを通す。
- output: 課題ごとの最終パッチ、解析計画、実行経路・編集・検証のログ、公式採点結果。提出形式の確認用ZIPも保存する。
- loss: なし。指定Gemmaの追加学習・LoRA・教師データ生成は行わない。
- decode / 推論方法: rootの`swe_coder`がskillのeditorを用意し、`analysis_stage`の`SequentialAgent`を介して`code_analyzer`を同じセッションで実行する。解析担当は再現コード等の実行経路を調べ、`analysis_plan`に修正箇所・原因・計画を残す。rootは計画と実コードを確認し、`run_command`から`g4edit.py`を使ってSEARCH/REPLACE、Python構文確認、再現コード・対象テストの実行、差分確認、`submit_patch`を行う。解析担当のグラフツール宣言も保持する。
- 処理単位: 1課題・1snapshot内の共有セッション。課題間では状態を共有しない。別候補との予測融合やパッチ選択はしない。
- 実装区分: 公開v19の11ファイルを本文変更なしで保持する`faithful`（このリポジトリ内の管理用語）。公開NotebookはZIP生成のみのため、評価・環境確認・記録を親の基盤で追加する。エージェント内部の手順は簡略化しない。

| 項目 | 固定値 |
| --- | --- |
| 基盤モデル | `gemma-4-31b-it-qat-w4a16-ct`。モデルversionは親と揃える |
| root / analyzerの生成設定 | temperature 1.0、top-p 0.95、top-k 64、最大出力2048 |
| thinking設定 | thinking_budget 4096、include_thoughts false。キーの値から実際の思考動作を断定しない |
| agent実行制限 | 7.5分、100ツール呼び出し、120 turns |
| timeout_seconds | 300秒。コメントの8分ではなくYAMLの7.5分を採用 |
| rootのツール | run_command、read_file、get_status、submit_patchとg4-edit skill |
| analyzerのツール | run_command、search_similar_code、get_code_neighbors、get_code_subgraph |

## 親実験からの差分

- 変更するもの: Budget-Fitのagent一式を公開v19一式へ置き換える。prompt、agent構成、編集処理、sampling、実行制限をまとめて変更する構成比較であり、これらの単独効果とは説明しない。
- 固定するもの: 11ファイルの本文・参照関係、表の参照設定、公開129課題と主分母、指定モデルversion、公式wheel、実行image、モデルサーバーとcontext設定、課題順と逐次評価、環境確認と初回attempt保持。評価器や環境の修復は差分を記録し、比較する両構成へ同じ条件を適用する。
- 再利用するコード / config / 生成物: 親の入力検査、推論入力から正解を除く処理、公式compile・Evaluator・サーバー起動、checkpoint・課題別保存・集計。親のZIP生成が4ファイルを前提とする部分は、11ファイルとagent参照を保持できるよう実験側で適応する。
- 新しく作るもの: 実験化後に公開パッケージの読み込み・照合、参照設定を正として管理するconfig、評価Notebook、対象テスト、共通採点条件での比較記録を作る。公開NotebookのCPU用metadataは推論Notebookへコピーせず、親のL4設定を使う。

## 最小の反証可能な検証

- 検証方法: 11ファイルの一致・ZIP静的検査・公式compileを確認し、Kaggleで129課題を1巡する。解析・追跡・編集から最終採点まで通し、gold・空パッチの環境確認を別に行う。ZIP生成や数課題の起動確認を性能評価にしない。
- variant / config / fold / booster数: v19の元設定1構成、129課題1巡。foldとboosterは該当なし。7.5分・8分・15分の総当たりや別のthinking設定を追加しない。
- control再学習: なし。exp001の生成パッチを比較に使う。採点条件を揃える処理は下記のとおりで、モデル推論の再実行や成功attemptの選び直しは行わない。
- 実行資源と依存関係: 親と同じKaggle L4×4、internet無効、逐次処理。別Notebookとして並行実行できるが、起動時にquotaと同時実行枠を確認する。exp001・exp002の終了は待たない。公式compile・skill互換性の不成立時は、その箇所を修復する前に参照構成への影響を確認する。

### 採点条件を揃えた比較

親の`timeout_seconds`は240秒、元のv19は300秒であり、公式Evaluatorへ渡す設定の違いがパッチ検証にも影響し得る。元の構成による結果はそのまま保存し、条件の異なる数値だけから優劣を決めない。

双方の生成パッチが揃った時点で、モデル推論から切り離し、同じ公式評価器・入力・環境・300秒のコマンド上限で両構成の初回生成パッチを各1回再採点する。全129 IDを対象とし、空パッチ・未完了・失敗の扱いは共通の検証方針に従う。差が出た課題だけを有利な条件で再採点せず、元結果を上書きしない。参照解・空パッチによる環境確認も同条件で記録する。

この比較はv19実験側の生成物・記録として保持し、exp001の代表値や採否を書き換えない。exp001の生成パッチが未取得ならv19の単独評価を先に終了・保存し、比較だけを待つ。生成時の7.5分・100呼び出しと8分・28呼び出しの差は残るため、共通採点後も構成全体の比較である。

## 成功条件と停止条件

- primary指標: 解決数 / 129。元の構成による評価と、共通採点条件による比較を別の評価として記録する。失敗・未完了・環境エラーを分母から除かない。
- 成功条件: 元の11ファイル・設定を保持して全129課題の終了状態・生成パッチ・採点証拠を保存し、実際の解析・追跡・編集処理を確認できる。改善支持は共通採点条件の解決数増加に基づき、反復変動と生成時間を併記してユーザーへ判断を依頼する。参照作者のLB再現や任意のスコア閾値は要求しない。
- 必須guard: 正解非露出、参照ファイル一致、固定分母、初回attempt保持、構成固有の設定と共通採点条件の区別、実行証拠と集計の一致。rootだけの単体動作を構成再現と数えない。
- 成功時の次段階: 構成全体の採否と実験完了をユーザーへ提示する。寄与を分ける実験や予算を揃える比較は、結果によって必要なものだけ提案する。実際のKaggle submissionは別の明示承認を要する。
- 失敗時の停止範囲: 共通入力・compile・skill実行の不成立、参照改変、正解露出は評価を止めて記録する。中核の省略や別の公開版への置換で再現成功としない。個別の課題失敗は分母に含める。
- 判断不能時の次の確認: 親の結果未取得なら比較を待つ。参照構成が動かなければ互換性の問題を特定し、意味を変える修正が必要ならユーザーに契約改訂を確認する。僅差や評価環境の不一致が残れば優劣を確定しない。

## 実行しないこと

- 禁止する代替実装、proxy、同一OOF上の救済探索: analyzer・共有セッション・追跡・専用editorの省略、標準edit_fileへの置換、sampling・制限の独断変更、別版への追従、公開正解の推論利用、複数パッチの採点後選択、失敗課題の除外、追加学習は禁止する。
- 壁打ちで採らなかった案と理由: Budget-Fitへ追跡だけを足す案と複数修正候補を選ぶ案は、今回の公開構成の再現とは別の比較なので含めない。exp002の検証指示も混ぜない。v19の制限を先にBudget-Fitへ揃える案は、元の構成を再現する目的を変えるため別候補とする。

## リスク

- leakage / validation: [検証方針](../../docs/03_validation.md)を守る。生成後に公式採点結果をrootへ返して修正を続けさせない。開発評価の反復調整を独立した汎化性能と説明しない。
- hidden test: 既存のテストや短い再現コードで実行経路を作れない課題がある。公開課題のID・正解をパッケージへ埋め込まない。静的検査だけではhidden評価の成功は分からない。
- runtime / memory: 解析・追跡・編集を含む実測時間と課題未完了を記録する。7.5分の上限だけから公式の合計12時間に収まると判断しない。事前の所要時間予測を候補選別に使わない。
- 再現性: 原ZIP・11ファイルのSHA、公式wheel・モデル・image・実行設定を保存する。参照のthinking設定をキーの名称だけで解釈せず、実行時の扱いを確認する。小差は1巡だけで確定しない。

## 未決事項

- なし

## 判断履歴

- 2026-10-09: exp001と独立に進められる候補として、公開v19を元の7.5分設定ごと再現する案を提案した。ユーザーは直前の2案をバックログへ追加するよう依頼した。
- 2026-10-09: 既存仮説の同じ実行制限という条件を広げず、構成全体を比較するHYP-20261009-02をリポジトリ検索で未使用と確認して発行した。240秒と300秒の採点条件差は、生成済みパッチの共通条件での再採点で区別する。
- 2026-10-09: P2、設計可能・実験化未承認として記録。P1とexp001の完了は着手条件にせず、実験化・実行・提出は未承認。

## 次セッションへの引き継ぎ確認

- 固定するものを一意に説明できる: はい。参照ZIP、11ファイル、設定表、共通評価環境を参照。
- 変更するものを一意に説明できる: はい。agent一式を公開v19へ置き換え、評価記録を適応する。
- 最小検証と停止条件を一意に説明できる: はい。元設定1構成・全129課題、共通採点比較、互換性不成立時の停止。
- 実行しないことを一意に説明できる: はい。禁止事項節を参照。
- 未決事項が明示されている: はい。精度・資源・互換性の実測は実行時の確認事項であり、設計上の未決事項はなし。
