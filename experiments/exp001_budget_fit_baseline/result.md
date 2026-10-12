# exp001_budget_fit_baseline 結果

## 仮説

参照構成を保持したBudget-Fitについて、公開課題すべてのパッチ生成・公式採点と課題別証拠を記録し、後続比較の基準として判断できる状態を作る。改善効果の比較ではない。

## 記録の参照先

- [契約](requirements.md)、[設定と系譜](config.yaml)
- 数値・status・証拠: [metrics.json](metrics.json)
- 時系列とコマンド: [SESSION_NOTES.md](SESSION_NOTES.md)
- 公開データと全課題の成功・失敗分析: [EDAと個別原因](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md)。テスト時間切れの具体的な処理と、問題文・採点文言の不一致を追記した。既存の採点結果は変更していない。

## 実行証拠

Kaggle version 2は全129課題の初回評価と、参照解・空パッチを各129件評価して終了した。公式ADK compileが成功し、129件すべてにモデル推論開始の記録がある。主指標は31/129件、resolution_rate 0.24031007751937986。これは公開開発課題の評価であり、交差検証やPublic LBではない。単一構成の初回測定で、親実験や自分の対照値はない。

正本は `metrics.json.evidence.development_evaluation` と `evidence.runs.2`。解決31、未解決76、時間切れ15、空パッチ7を分母129のまま集計した。repository別の分母と解決数も同じ正本に保存している。

- 取得した出力: `artifacts/kaggle_v2/`。課題ごとの生成パッチ、trace、JUnit、テスト出力、時間は `artifacts/kaggle_v2/artifacts/tasks/<IDのhash>/<agent・gold・empty>/attempt_001/`。
- 集計、課題結果、入力manifest、checkpoint、公式compile、予測Parquetは同じ出力の `artifacts/` 配下。2,315ファイルのSHA、387件の初回attempt、129行の予測と課題結果、集計の再計算を照合した。監査結果は `artifacts/result_audit_v2.json`、そのSHAと主要出力のSHAはmetricsに保存した。
- ソース・有効config・固定課題集合・モデルと入力tree・wheelhouseのmanifestを照合した。エージェントの4ファイルは参照のSHAと一致し、Kaggle生成ZIPはローカルZIPとも一致する。取得後の静的提出物検査もPASS。公式compile成功は静的検査とは別の証拠として `evidence.official_compile` に保存した。
- 実機はL4×4、Python 3.12.13。Notebook内部で測った実行時間は `evidence.kaggle.notebook_runtime_seconds` に保存した。約11時間で、設定した12時間のNotebook上限内に終了した。生成処理の合計時間と課題別時間は別に記録している。
- 4,096のthinking budgetはcompileで宣言され、固定ADK wheelは `enable_thinking` と `thinking_token_budget` に転送する。traceにはthinkingイベントの本文が保存されている。ただしサーバーが4,096 tokensを厳密に制限したことまでは測定していない。

version 1はPython 3.13とcp312 wheelの不一致で依存導入に失敗し、モデル評価は0件だった。失敗証拠は `evidence.runs.1` に保持している。version 2の出力metricsにはbootstrapから継承した `kernel_version: 1` と `worker_status: ERROR` が残っていた。元ファイルを改変せず、記録済みpush/pull、ソース・config SHA、Python 3.12の実機証拠、KaggleのCOMPLETE状態を照合して、ローカル正本にversion 2として記録した。この記録上の不備は `raw_metrics_metadata_note` に明示している。

## 参照解・空パッチの確認

参照解は74/129件が通り、55件が通らなかった。初回の分類は収集エラー35件、テスト終了コード非0が19件、必須nodeの不合格1件だった。2026-10-10に全55件のJUnit・テスト出力と固定した公式wheelを追調査し、失敗理由を課題別に整理した。[原因調査レポート](../../docs/surveys/budget-fit-gold-failures_20261010.md)を現在の解釈の正とする。構造化した原因と証拠は `metrics.json.evidence.development_evaluation.gold_failure_analysis` を参照する。

収集エラー35件の内訳は `inline_snapshot` 欠損27件、`dirty_equals` 欠損7件、HTTPXのAPI不整合1件。残る20件はRequestsのHTTP fixture不成立8件、Requestsのsrc修正が採点対象に反映されない4件、Richの色・lexer不整合5件、FastAPIの非同期pytest plugin無効化2件、Pythonの版による意図的skipを必須node不合格とする1件だった。RequestsとRichの依存動作は元実行と同じpackage版でCPU再現した。当時はPython版が異なる局所確認に留まり、その後の修復後CPU監査は以下に記録する。

空パッチでも `fastapi_14851`、`fastapi_14077`、`requests_6644` の3件が合格した。エージェントもこの3件に合格しているため、31件すべてを修正による解決と解釈できない。参照解が通らない55件ではエージェントも全件未解決だった。

参照解が通り、空パッチが失敗する71件に限った補助集計は28/71件、0.39436619718309857。この集合は実行後の確認によるもので、主指標の分母129や実験契約を置き換えない。他の環境・分母によるスコアとも直接比較しない。

## 解釈

参照構成を保持した全課題評価と保存・照合は成立した。初回実行時の原因調査では、修正対象と異なるpackageを読み込む問題などを確認したため、全課題の修正能力の比較基準としての判断を保留した。71件は当時の合否による補助集合であり、55件を修復不能として除外したものではない。その後の環境修復・参照解と空パッチの再評価・保存パッチの再採点は以下に記録した。環境や採点の変更後の結果を、この値へのモデル性能の改善として直接扱わない。

保存済みパッチの再採点ではモデル推論を再実行する必要はない。一方、生成中にエージェントが実行するテストも同じ環境の影響を受けるため、環境修復後の生成性能は保存パッチの再採点だけでは判断できない。

公式runnerは15件を8分制限による時間切れとして記録した。一方、保存したagent処理の実測時間が480秒を超える課題は17件あり、最大は約787秒だった。宣言した8分を、待機・終了処理を含む厳密なwall-clock上限としては確認できていない。28回のtool制限へ到達した課題は41件だった。この1巡だけから時間・tool予算の変更効果は判断できない。

モデルsamplingは確率的であり、参照にないseedを追加していない。反復変動、改善構成との優劣は未検証。version 2の結果確認時点では公式submissionを行っていなかった。その後の承認済み提出と採点状態は[初回の公式提出](#初回の公式提出)を参照する。

## ユーザー判断

2026-10-12、ユーザーが「実験を完了としてください。commitとpushしてください。」と判断した。公開課題の生成、評価環境の修復・CPU監査、保存パッチの再採点、初回公式提出のPublic LB取得をもって本実験を完了とした。実験statusの正本は[metrics.json](metrics.json)。取得済みの公式LBを代表値へ記録し、元の公開開発評価のCVと提出別の再採点値を保持する。改善比較、反復変動、CV/LBの乖離原因、修復後の環境で新たに生成する性能は未検証であり、本実験の完了によって検証済みとはしない。

初回実行時は評価環境の不備を確認したため、基準採用と完了を保留してCPU修復・再採点を先行した。この判断履歴は[SESSION_NOTES.md](SESSION_NOTES.md)を参照する。今後の候補や上位仮説の採否は本実験の完了とは別に判断する。

## CPU監査に残る不備の確認

version 5の不合格12件について、全件のJUnitとimport先を取得・checksum照合し、今回の失敗を説明する原因を特定した。JSON依存欠損、Pygmentsの一律固定、Brotliによるheader差、Pydantic v1用テストのskip、条件付きskipの名前の前方一致、クライアント証明書の期限切れが残る。[追加調査レポート](../../docs/surveys/budget-fit-gold-failures_20261010.md#修復後cpu監査version-5に残る12件)を原因と修復時の条件の正とする。構造化した証拠は `metrics.json.evidence.evaluation_environment_repair.remaining_failure_analysis`。

Richのskipを許容する先の修復は、公式判定の前方一致を考慮できていなかった。修復した後も、合格したnodeの判定に別のskipが混入している。依存の追加や変更も別課題へ影響しており、修復後の合格数だけで環境成立を判断できない。これらを参照解やモデルの修正能力の失敗として扱わない。調査時点では生成・採点の実装や依存設定を変更せず、修復後の再監査・旧パッチの再採点は未実施。

## CPU監査version 6の結果と追加修復

全129課題のgold/emptyが終了し、全checkpointのSHA、課題順序とパッチ、共有修復source、合否集計を照合した。version 5から参照解が合格した課題は9件で、合格から不合格へ戻った課題はない。参照解の不合格は3件残る。数値と実測時間の正本は `metrics.json.evidence.evaluation_environment_repair.runs.audit_v6`、検証と残るJUnit/import先は `artifacts/remaining_failure_analysis_v6/analysis.json`。

`rich_3296`・`rich_3469` はPygments 2.20の空白tokenによる描画差。`fastapi_14186` では実際にPydantic 1.10.24が読み込まれ、v1専用テストは合格したが、v2専用テストがskipされた。この課題には両版の必須テストが含まれ、一方の版を指定するだけでは成立しない。版を跨ぐ保存済みJUnitを照合すると、全必須テストの実際の合格を確認できた。これは診断であり、異なる監査版の結果を結合して新しい合格数にしていない。

ユーザーは両環境で確認して再監査する方式を承認した。[契約](requirements.md#version-6後の追加修復)に従い、同じ修正・テストを両版で実行し、実際の合格が確認できた条件付きskipのみ判定用の集計から除く。生JUnitは維持し、失敗・欠損・両方でのskipを許容しない。この課題の採点方法は公式の単一環境と異なり、修復後の公開評価値をLB相当とは呼ばない。Richの2件はPygments 2.18へ切り替えた。後続の監査と保存パッチの再採点を確認し、その結果を以下に記録した。

## 保存済みパッチのCPU再採点version 1

Kaggle worker COMPLETEと全129件の採点処理終了を確認した。元のGPU生成version 2とパッチ本文を変えず、CPU監査version 7で成立を確認した環境で再採点した。正本は `metrics.json.evidence.evaluation_environment_repair.runs.rescore_v1`。元の31/129件から54/129件、resolution_rate 0.4186046511627907となった。23件が不合格から合格に変わり、合格から不合格への変化は0件。参照解が合格し、空パッチが不合格の127件に限る補助集計は52/127件。

全1,561 checkpointファイルと実行source/configのSHA、全129パッチの元とのbyte一致、課題順序・入力・監査cache・修復実装・公式verifierを照合した。合格54件について、実際の必須JUnitの合格とsnapshot内の対象packageのimport先を独立確認した。解析コードは [inspect_completed_rescore.py](../../studies/exp001_gold_failure_analysis/inspect_completed_rescore.py)、証拠は `artifacts/rescoring_analysis_v1.json`。この差は採点環境・判定条件を修復した結果で、モデルの解答を改善したものではない。元の代表値を維持し、Public LBや交差検証のスコアと扱わない。

採点処理がfinishedでも、pytestが正常終了したとは限らない。未合格には収集エラー12件、内部エラー1件、採点テストの時間切れ2件が含まれる。収集エラーは必要な実装名・moduleの欠落、構文エラー、未定義名、引数不整合で、旧 `inline_snapshot`・`dirty_equals` 欠損とは異なる。`rich_3777` は修正後のConsoleにsetterのないpropertyへの代入があり、pytest pluginの初期化も失敗した。時間切れの `rich_3772`・`rich_3480` は再採点直後には原因未確定だった。その後、自己追加・自己参照で停止しない処理が未修正のまま残ることを保存コードの局所CPU確認で裏付けた。[個別原因と確認の限界](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md)を参照する。再採点時の異常終了の証拠は `artifacts/rescoring_abnormal_exits_v1.json`。これらも分母129に保持する。

## GPU再生成の必要性

CPU監査version 7と再採点version 1を照合した現在の判断は、**既存解答の評価と評価環境の修復確認にはGPU再生成は不要**ということ。両方の目的をCPUで達成しており、全129件の再生成を自動的な次工程にしない。判断とSHAの正本は `metrics.json.evidence.evaluation_environment_repair.regeneration_assessment`、詳細は `artifacts/regeneration_assessment_after_rescore_v1.json`。

一方、**修復後の環境で新たに解答を生成する性能を測り、後続候補と同じ生成条件で比較するには再生成が必要**。旧生成中に依存欠損が確認された `fastapi_14371`・`fastapi_14583` は、保存パッチの再採点でも未解決だった。再生成すれば解決するとは判断できず、54件という値も修復後の生成性能を表さない。ユーザーは本実験の完了を判断した。新たな生成比較を実施する場合は別途判断し、本実験ではGPU再生成を行っていない。

### CPU監査version 5時点の判断

2026-10-10のCPU監査version 5はgold/emptyを各129件評価して終了した。正本は `metrics.json.evidence.evaluation_environment_repair.runs.audit_v5`。参照解は117件合格、12件不合格、空パッチは2件合格。旧不合格46件が合格へ変わった一方、旧合格3件は不合格となった。合格数の増加だけで修復完了と判断できない。追加のJSON依存欠損、Richの色の不一致、TLS、必須node判定の不備を確認する必要がある。

ユーザーはGPU開始前に必要性を判断するよう指示した。version 5時点では、全129件のGPU再生成を直ちに行う必要はなく、修復と保存パッチのCPU再採点を先行すると判断した。生成済みパッチ129件が保存されており、公式 `verify_task` はパッチを受け取ってテストを実行する処理なので、モデルサーバーは不要。旧生成条件と修復後の採点条件を明示すれば、既存解答の合否を確認できる。この時点では新たなエージェントスコアを計算していなかった。

一方、前回の生成traceには `fastapi_14371` のdirty_equals欠損と `fastapi_14583` のinline_snapshot欠損があり、モデルが実行したテストが収集段階で停止していた。生成中の情報にも環境不備が影響していた事実はある。その解答を再採点しても会話中の観測や修正判断をやり直したことにはならない。修復後の環境で生成する性能を後続モデル・エージェントとの比較基準にする段階では、再生成を検討する理由がある。これらの事実から全129件の即時再生成や、修復後の精度改善を必然とはしない。

version 5時点の判断に用いたコードは [assess_regeneration.py](../../studies/exp001_gold_failure_analysis/assess_regeneration.py)、証拠は `artifacts/regeneration_assessment.json` とそのmetrics内のSHA。当時はGPU未開始で、基準採用、実験完了、提出は未判断だった。

## 次

本実験は[ユーザー判断](#ユーザー判断)により完了した。公開評価と公式LBの条件差を保ったまま結果を保存する。後続比較を実施する場合は、それぞれの実験の課題集合・生成・採点条件を確認する。[現在の案内](SESSION_NOTES.md#次のアクション)を参照。以下は提出前に確認済みのCPU監査・再採点の根拠。

CPU監査version 7は終了し、全129件の参照解が合格した。新たな不合格はなく、空パッチは引き続き2件が合格。全1,823 checkpointファイルとsource/configのSHA、実際のPydantic両環境のJUnitを照合した。実行の正本は `metrics.json.evidence.evaluation_environment_repair.runs.audit_v7`。これは修復後の公開評価環境での成立を確認した結果で、変更した判定条件を公式の単一環境やLBと同じには扱わない。

完了した監査を再利用し、[契約](requirements.md#保存済み129パッチのcpu再採点)に従うCPU再採点version 1の終了と全証拠を確認した。元の全129パッチを維持し、モデルによる解答生成を行わず、同じパッチを修復後の環境でテストした。[再採点結果](#保存済みパッチのcpu再採点version-1)と[GPU再生成の判断](#gpu再生成の必要性)を参照。元の公開開発評価値は保持し、公式LBは提出ref付きの記録と代表値の両方へ記録した。

## 初回の公式提出

submission ref `57041439`。提出元はCPU Notebook `kentookumura/exp001-budget-fit-baseline-submission` version 1の `submission.zip`。Kaggle実機で元と同じZIPを出力し、source/configと全4ファイルのSHAを照合して提出した。採点終了とPublic LBを確認した。結果の数値と証拠はmetricsの当該submission refを参照する。 正本は `metrics.json.submissions.57041439` と `evidence.competition_submissions.57041439`。

提出別CV欄は保存解答のCPU再採点値で、元の代表CVは保持する。公開課題と非公開課題の集合・評価環境・生成条件が異なるため、1回の提出だけでCV/LBの相関やモデル改善を判断しない。本実験の完了判断は[ユーザー判断](#ユーザー判断)を参照する。

2026-10-12に同じrefの `complete` とPublic LBをAPIで確認した。失敗理由はなく、Private LBは未取得。公式Public LBと修復後の公開再採点値には差がある。公開再採点では既存のパッチをテストした一方、公式提出では同じエージェントの4ファイルを用いて非公開課題の解答を新たに生成する。公開評価Notebook側の環境修復は提出ZIPに含まれない。この条件差だけから乖離の原因を特定することはできない。

同じ提出で採点完了と公式LBを得られたため、今後の提出と比較する初回の結果として保持する。修復後の公開再採点値は保存パッチの合否確認として保持し、非公開課題への性能を予測する値としての妥当性は未検証。実験はユーザーの明示判断により完了とした。
