# exp001_budget_fit_baseline セッションノート

## 目的

固定したBudget-Fitを公開全課題で公式評価し、後続比較に使う基準の実行証拠を作る。契約は[requirements.md](requirements.md)、設定は[config.yaml](config.yaml)。

## 現在の作業

公開データEDAと保存パッチの失敗原因分析を実施した。分析の結論・課題別証拠は[分析レポート](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md)を参照。実験の採点値・status・採否判断は更新していない。

本実験はユーザーの明示判断により完了した。[完了判断](result.md#ユーザー判断)と[metrics.json](metrics.json)を正とする。初回公式提出の採点結果と関連検証まで確認済みで、公開129件のGPU再生成は行っていない。保存対象と検証結果は[コマンドログ](#コマンドログ)、後続比較時の案内は[次のアクション](#次のアクション)を参照。

## コマンドログ

### 2026-10-12: ユーザーによる実験完了の判断と保存

- ユーザーが「実験を完了としてください。commitとpushしてください。」と明示判断した。`make record-exp EXP=exp001_budget_fit_baseline STATUS=completed PUBLIC_LB=0.15` で実験statusと代表LBを更新し、元の代表CVと提出別CV/LB・実行証拠を維持した。
- 完了の範囲と残る検証は[result.md](result.md#ユーザー判断)へ記録。README・現在欄・次アクションを更新し、exp001の実装・修復・再採点・公式提出・関連調査だけをcommit対象とする。exp003とその共通validator変更は含めない。
- 対象実験のcheck-expと48件のtest-exp、strict validate-exp、関連調査コードのRuff、戦略索引・調査索引を確認した。stageした内容だけを一時ディレクトリへ取り出して再確認し、test-expは42件PASS・6件skip。skipはGitで保存しないKaggle実行証拠の検査だけで、契約・設定・追跡対象コードの検証は実行した。別実験の未保存変更に依存しないことを確認した。
- stage時の差分検査でCSVのCRLF行末が指摘されたため、関連CSVの行末をLFへ統一し、生成処理にもLFを指定した。保存ファイルの内容は変更していない。現在のブランチ `main` へ関連変更をcommitし、`origin/main` へpushする指示を受けて保存する。

### 2026-10-12: 初回公式提出の採点完了を確認

- ユーザーの「スコアリングが完了しました」を受け、日本時間14:33にKaggle SDKでref `57041439` を確認。状態は `complete`、失敗理由なし。Public LBを取得し、Private LBは未取得。数値の正本は `metrics.json.submissions.57041439`。
- 監視ログの最終pendingは日本時間10月11日20:21で、今回の確認時には監視プロセスが存在せず、完了を示す監視ログもない。停止原因は未確認。正確な採点終了時刻はAPIから取得できないため、初回のref固有の確認から今回の完了確認までを `scoring_elapsed_minutes` とし、待機時間と監視の空白を含む上限として `scoring_elapsed_basis` に明示した。実行時間として解釈しない。
- `read_budget_fit_submission.py --submission-ref 57041439` → `record_budget_fit_submission.py --submission-ref 57041439` の順で保存。record-expで当該refへ値と証拠を記録した後、record-submissionで同じ提出履歴行を更新した。今後の再確認では最初の完了観測時刻を保持し、経過時間を延長しない。
- 公式LBと修復後の公開再採点は課題集合・生成・採点条件が異なる。結果の解釈と基準採用の推奨は[result.md](result.md#初回の公式提出)へ記録。実験の代表CV・status・採否判断は維持した。再提出、GPU再生成、commit/pushは行っていない。

### 2026-10-12T05:33:19.051761+00:00: 提出ref 57041439 の採点状態

- 状態 `complete` を当該refで確認。元のAPI提出時刻は `2026-10-10T11:55:41.597000` （UTC）、timezone付き記録は `2026-10-10T11:55:41.597000+00:00`。
- 先にrecord-expへ当該refの公開再採点値・取得したLBと状態を渡し、同じrefでrecord-submissionを更新。元の代表CVと実験statusは変更しない。

### 2026-10-11: 提出から約18時間経過した時点の確認と監視再開

- 日本時間10月10日20:55の提出から、10月11日15:04のSDK確認まで約18時間9分。ref `57041439` は `pending`、Public/Private LBと失敗理由は未取得。APIのpendingだけでは待機中と採点実行中を区別できず、正常進行・停止のどちらも断定しない。
- ローカル監視の最終ログは日本時間10月11日01:48。今回の確認時にプロセスは存在せず、終了理由を示すログもない。720分の上限到達ログはなく、停止原因は未確認。ローカル監視の停止はKaggleの採点状態とは区別する。
- 日本時間15:09に `watch_budget_fit_submission.py --submission-ref 57041439 --timeout-minutes 2880` を再開し、同じrefのpendingログを確認した。5分間隔は維持。2880分はローカル監視の上限で、Kaggleの採点期限ではない。旧ログを保持し、新runnerログは `artifacts/submission_57041439_runner_resume_20261011.log` に保存する。
- [公式評価説明](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)の12時間は解答生成の予算で、パッチの検証時間は含まない。提出からスコア確定までの期限として扱わない。[主催者の告知](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743683)にはL4×4の待ち行列問題が報告されているが、このrefの遅延原因が同じかは未確認。現時点では同じ提出の状態確認を継続する。
- `read_budget_fit_submission.py` で当該refだけを読み直し、`record_budget_fit_submission.py` でmetricsと既存の提出履歴行を更新。待機と採点実行中を区別できない旨を反映し、独立したEDAの現在欄・次アクションを保持した。再提出・取消・GPU再生成は行っていない。

### 2026-10-11T06:04:24.729754+00:00: 提出ref 57041439 の採点状態

- 状態 `pending` を当該refで確認。元のAPI提出時刻は `2026-10-10T11:55:41.597000` （UTC）、timezone付き記録は `2026-10-10T11:55:41.597000+00:00`。
- 先にrecord-expへ当該refの公開再採点値・取得したLBと状態を渡し、同じrefでrecord-submissionを更新。元の代表CVと実験statusは変更しない。

### 2026-10-10: 公開データEDAと全失敗課題の原因分析

- 公開tasksと元生成・再採点・参照解/空パッチ監査をIDで結合。元実行と再採点の全checkpointのSHA、パッチ不変、全件被覆を確認した。
- `studies/exp001_public_error_analysis/` に再集計コード、課題別特徴量、レビューした原因と証拠パスを保存。問題文・参照修正・生成修正・JUnit・ツール操作を照合した。
- テスト時間切れの対象関数を保存trace・参照diffから取り出し、実行イベント数を制限したCPU確認を実施。append_textの自己追加と例外causeの自己参照が停止しないこと、および参照修正の該当処理を入れると停止することを確認した。全harnessの再実行ではない。
- 問題文で示す例外文言と採点側の文言が異なる課題を確認。評価結果を書き換えず、[分析レポート](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md)へ分離して記録した。モデル生成、Kaggle push、submissionは行っていない。

### 2026-10-10T11:56:46.149107+00:00: 提出ref 57041439 の採点状態

- 状態 `pending` を当該refで確認。元のAPI提出時刻は `2026-10-10T11:55:41.597000` （UTC）、timezone付き記録は `2026-10-10T11:55:41.597000+00:00`。
- 先にrecord-expへ当該refの公開再採点値・取得したLBと状態を渡し、同じrefでrecord-submissionを更新。元の代表CVと実験statusは変更しない。

### 2026-10-10: 初回公式提出の承認とCPU提出Notebook

- `kentookumura/exp001-budget-fit-baseline-submission` version 1がKaggleでCOMPLETE。実機Python 3.12.13でZIPを出力し、root/artifactsのZIP・元ZIP・全4ファイルのSHAと、実行source/configのpush時との一致を確認した。`record_submission_package.py` に実行証拠を保存した。
- 最初のpush前検証は、submit-checkが更新したmetricsとpackageが一致せず停止。再prepareしてからpushした。Kaggleで実行したversionは1だけで、ZIPやエージェント設定を変更したものではない。
- `make submit-code EXP=exp001_budget_fit_baseline KERNEL=kentookumura/exp001-budget-fit-baseline-submission KERNEL_VERSION=1 OUTPUT_FILE=submission.zip MESSAGE='budget-fit-baseline cpu-zip-v1 d17138de'` が成功。提出前は0件で、同じmessageの新規提出を一意に照合しrefを確定した。再提出は行っていない。
- 最初の短いshellからのnohup起動はプロセスが維持されなかったため、継続するexec session 1983で起動し直した。`watch_budget_fit_submission.py --submission-ref 57041439` が既存monitorを5分間隔・720分上限で呼び、終了後に同じrefをSDKで読み直してrecord-exp→record-submissionを実行する。実際のmonitorプロセスとpendingログを確認した。
- 監視ログは `artifacts/submission_57041439_monitor.log`、runnerログは `artifacts/submission_57041439_runner.log`。確認用コマンドは `tail -f experiments/exp001_budget_fit_baseline/artifacts/submission_57041439_monitor.log`。一時ログとPIDはGit対象にしない。所要時間の正は最初のref固有の状態確認時刻からの経過とし、daemon内部ログの起動からの時間と区別する。
- raw manifestの `notebook_runtime_seconds` はimports/bootstrap後からZIP作成終了までの測定だった。正本には `packaging_elapsed_seconds` として記録し、Notebook全体の実行時間は未測定のnullとした。元manifestは改変していない。submission scoringの所要時間とも区別する。
- ユーザーの「提出してください」により公式submissionを承認。元と同じ4ファイルのZIPだけを出力するCPU Notebookを同じ実験へ追加した。公開129課題の評価やGPU再生成は実行しない。
- `build_submission_notebook.py` で既存のZIP生成関数を自己完結したsourceへ展開し、JupytextでNotebookを同期。rootのZIPと実行manifestを出力し、全4ファイル・ZIP全体のSHA一致を必須とする。
- `make prepare-kaggle-notebooks EXP=exp001_budget_fit_baseline EXTRA_ARGS='--notebook submission --run-on-push --no-src'`。bootstrapはconfigと提出sourceだけ。metadataはCPU・TPU/internet無効・model/dataset/kernel inputなし、公式コンペ接続あり。モデル起動と公開課題処理の入口を含めない。
- `make execute-notebook-local ... NOTEBOOK=submission EXTRA_ARGS=--allow-local` による実際のNotebook入口のsmokeが成功。対象実験check-exp・48件のtest-exp・strict validate-exp、builderのRuffもPASS。local成功をKaggleの実行成功として扱わない。
- CLI認証を確認し、提出前一覧を `artifacts/submissions_before_budget_fit.csv` へ保存。現在のアカウントのこのコンペへの提出は0件だった。
- push前にCPU設定とinternet無効、コンペ接続を確認。CPU NotebookのためGPU quotaの確認は不要。Kaggle上でZIPと実行証拠を確認してから、kernel/version/出力名を固定して提出する。

### 2026-10-10: CPU再採点version 1終了とGPU再生成の判断

- ユーザーの「完了しました」後、`make kaggle-status KERNEL=kentookumura/exp001-budget-fit-baseline-rescore` でworker COMPLETEを確認。元の生成version 2の同じ129パッチを修復後の環境で再採点した。数値・実測時間は `metrics.json.evidence.evaluation_environment_repair.runs.rescore_v1` を正とする。
- CLIのfile-patternで集計・manifest・checkpoint・実行source/config・完了ログを取得し、`fetch_audit_checkpoint.py --kind rescore --version 1 --use-file-list` で全課題証拠を取得。全1,561 checkpointファイルと実行source/configに変更・欠損がないことを確認した。
- `inspect_completed_rescore.py --version 1` で入力・元結果・監査cache・課題順序・全環境設定・共有修復source・公式verifierを照合。全129パッチの元とのbyte一致、合格課題の必須JUnitとsnapshot内のimport先、集計と課題別変化を独立確認した。初回のimport検査は仮想的な `/workspace` を想定して失敗したため、公式SubprocessManagerが実際に使う `/tmp/swegemma_sandbox_*/workspace` と同じsandboxのinterpreterから検証するよう修正した。実行パッチや採点方法を変更したものではない。
- 合格へ変わった課題があり、元の合格から不合格への変化はない。元の解答と代表値は保持し、修復後の公開再採点をモデル改善やLBの向上と扱わない。検証JSONは `artifacts/rescoring_analysis_v1.json`。
- `inspect_rescoring_errors.py` で収集エラー・内部エラー・テスト時間切れの証拠を抽出。収集時のmissing name/API、構文・未定義名・引数不整合と、Richのproperty setter欠如を確認した。旧依存欠損とは区別する。時間切れ2件の根本原因までは確定していない。全採点処理の終了を、すべてのpytestが正常終了したことと同一視しない。
- 旧生成中に依存欠損が確認された2課題は、保存解答の再採点でも未解決だった。この結果から再生成で解決するとは判断できない。GPUは既存解答の評価には不要で、修復後の環境で新たに生成する性能を同条件で比較する段階に必要と判断。判断と証拠は `metrics.json.evidence.evaluation_environment_repair.regeneration_assessment`。
- `record_repair_evidence.py --kind rescore --version 1 --worker-status COMPLETE --output-dir artifacts/kaggle_rescore_v1` と `record_rescoring_analysis.py` で記録。実験statusは実行状態のdebug_completedで、採用・完了・submissionは未判断。
- 更新後の対象実験check-exp・test-exp（48件PASS）・strict validate-exp、追加調査コードのRuff、Markdownリンク83ファイル、survey索引、git diff --checkを確認した。

### 2026-10-10: CPU監査version 7終了と保存済み解答の再採点準備

- ユーザーの実行終了報告後、Kaggle worker COMPLETEと全129件×2のfinishedを確認。version 6で残った3件が合格し、新たな不合格は0件。数値と実測時間の正本は `metrics.json.evidence.evaluation_environment_repair.runs.audit_v7`。
- `make kaggle-output ... OUT=experiments/exp001_budget_fit_baseline/artifacts/kaggle_audit_v7` で出力を取得し、`inspect_completed_audit.py --version 7 --previous-version 6` で課題順序・modeのパッチ・tasks SHA・共有修復source・合否集計を照合。全checkpointの取得・照合を完了してから環境を再利用する。
- `prepare_saved_patch_input.py` で元version 2の全2,315 checkpointファイルと129パッチを照合。空パッチと旧時間切れを含む全129件のパッチ本文を維持し、元結果の31件の合格と由来を保存。参照解・採点テスト・traceを含まない非公開inputを作成した。
- 既存の承認に基づき、公式の採点関数だけを使う自己完結したCPU再採点Notebookを実装。監査再利用時の比較を全環境設定へ拡張し、課題ごとの依存・証明書・Pydanticの判定方針が変わった場合も拒否する。採点処理の11共有関数はversion 7から変更していない。
- CLIで出力を取得後、残るファイルをSDKでversion 7とSHAを指定して取得した。ファイルごとのAPI取得で429が返ったため、一覧からの直接ダウンロードへ切り替え、APIが示したRetry-Afterを守って取得を完了。全1,823 checkpointファイルと元packageのsource/configをSHA照合し、変更・欠損0件を確認した。APIの一時ログはartifacts配下に保持しGit対象にしない。
- `fastapi_14186` の実際のgoldの両環境raw JUnit・終了コード・集計結果を確認し、同じmerge処理で判定用JUnitが再現できた。参照解の不合格とversion 6からの退行は0件。環境確認の根拠とSHAをmetricsに記録し、参照解を含まないcacheを非公開inputへ保存。
- 対象実験の48件の回帰テスト、check-exp・strict validate-exp、追加コードのRuff、Markdownリンク83ファイル、survey索引を確認。再採点用の正本Notebookは監査の11共有関数を保持し、追加した入力チェック・公式verify呼び出し・課題別比較・集計を8章へ展開した。元監査の7章と比べ、モデル起動や外部helper importを加えていない。
- 監査cacheと保存済みパッチの2つの非公開inputがreadyになったことを確認。CPU・internet無効・model inputなしのpackageを生成して `make push-kaggle-notebook EXP=exp001_budget_fit_baseline NOTEBOOK=rescore` を実行し、`kentookumura/exp001-budget-fit-baseline-rescore` version 1を作成。生成パッチを変更せず、gold/emptyの評価は再実行しない。ログは `artifacts/rescore_v1_stream.log` に保存する。

### 2026-10-10: version 6終了と両環境でのテスト実行の承認

- ユーザーの実行終了報告後、Kaggle worker COMPLETEと全129件×2のfinishedを確認。全件のmodeパッチ・課題順序・tasks SHA・修復source・集計SHAを照合し、version 5からgoldが通った9件と、新たな不合格0件を確認した。数値の正本はmetricsの `evaluation_environment_repair.runs.audit_v6`。
- 残る `fastapi_14186`・`rich_3296`・`rich_3469` の全gold JUnit/import先を取得してSHA照合。Pydantic v1への切り替えは実際に反映されていたが、今度はv2専用テストがskipされることを確認。Richの2件は2.20の空白tokenによる描画差が残った。
- `inspect_completed_audit.py --version 6 --previous-version 5 --fetch` と `probe_pydantic_matrix.py` で証拠を保存。旧v2の生成パッチと31/129の値は保持し、version 5/6のgoldで必須nodeが両版を跨いですべて実際に合格したことを診断した。異なる監査版の結合を新しい監査結果として記録しない。
- 単一環境の公式判定から変更するためユーザーへ確認し、「両環境で確認して再監査する（推奨）」が選択された。同じ修正・テストを両版で実行し、失敗・欠損・全skip・不一致を許容しない判定を実装。生JUnitは別途保存し、判定用だけをまとめる。Richの2件に2.18を追加し、依存manifestを72 wheel・5種類へ更新。
- この時点でGPU再生成と保存済み129パッチの再採点は未実施。CPU監査の修復確認を先行する。
- version 6の全1,557 checkpointファイルと取得packageのsource/configをSHA照合。変更・欠損は0件で、実行監査の参照とSHAをmetricsへ記録した。
- 両環境のraw JUnit保存と合否、失敗・欠損・全skip・対応先の不合格・別理由の拒否を含む37件の回帰テストPASS。Python 3.12.13でKaggle用72 wheelから5種類の依存を導入し、各1件のplugin smoke、Pydantic版、HTTP header、2.18の空白tokenを確認した。保存済みの実際のJUnitにも新しいmerge処理を適用し、公式verifierで全必須nodeの合格を確認した。
- strict validate-exp、CPU/GPUの11修復関数の一致、エージェント4ファイル不変、Notebook同期、Markdownリンク83ファイル、survey索引を確認。追加wheelの非公開input更新が成功してreadyとなり、API一覧でPygments 2.18の存在を確認。既存のCPU Notebookもpullしてから同じslugへpushした。
- `make push-kaggle-notebook EXP=exp001_budget_fit_baseline NOTEBOOK=audit` でkernel version 7が作成され、worker RUNNINGを確認。GPU/TPU/internet無効・model inputなしで同じ129課題のgold/emptyを評価する。liveログは `artifacts/audit_v7_stream.log` に保存。新しい合格数はまだ不明。

### 2026-10-10: 追加修復とCPU再監査の実行承認

- 「CPUでの修復・再監査」へユーザーが「進めてください」と指示。同じ129課題・gold/empty・エージェント4ファイルを維持し、GPUを開始しない。
- JSON依存を追加し、RequestsのHTTP fixtureとBrotliを他repoから隔離。Richの6課題では描画に合うPygments、Pydantic v1の必須テストがある1課題ではv1へ切り替える。依存セットの対応と版をconfigへ固定した。
- Richのskip判定を修復。許容済みの1nodeだけを判定用コピーから除き、公式matcherの前方一致による誤判定を防ぐ。元のJUnitは保持する。回帰テストを実際の同じprefixの名前へ修正し、全skip・別node失敗・必須欠損を拒否することも確認した。
- 公開fixtureのクライアント証明書を、元の鍵・CA・subject・extensionsを保って再発行。元の秘密鍵はinputへ出さず、置換する公開証明書のSHAをconfigへ固定した。
- 4種類の依存を別々にresolveし、71 wheelのmanifestを作成した。wheel inventoryに両方のPygments/Pydanticがあるが、各sandboxには指定した1種類だけを導入する。
- 対象check-exp・test-expは26件PASS。Python 3.12.13で4依存セットを導入してplugins、JSON、Pydantic版、Accept-Encodingを確認し、各1件のsmokeがPASS。CPUとGPUの共有修復sourceのfingerprintも一致。
- strict validate-expとCPU packageのprepareを実行。metadataはGPU/TPU/internet無効、model inputなし、公式Python 3.12 image。非公開inputの新versionをupload中。Kaggle上の課題合格はまだ確認前。
- 非公開inputのversion作成成功とreadyを確認。APIのファイル一覧でJSON wheel、Pygmentsの両版、Pydantic v1 wheel、公開クライアント証明書、manifestが含まれることを確認した。
- `make push-kaggle-notebook EXP=exp001_budget_fit_baseline NOTEBOOK=audit` が成功し、kernel version 6を開始。workerはRUNNING。CPU metadataとエージェント4ファイルを維持し、同じ129課題のgold/emptyを独立したsandboxで評価する。モデルは起動しない。
- `make kaggle-logs KERNEL=kentookumura/exp001-budget-fit-baseline-audit` のliveログを `artifacts/audit_v6_stream.log` へ保存。実行結果は終了後に取得し、旧version 5と混在させない。
- Kaggle上で4依存セットの導入と課題評価の開始を確認。追加JSON依存が必要だった `fastapi_14962`・`fastapi_14964` はgoldがresolved、emptyはempty_patch。これは途中の観測であり、残る修復の成立と全129課題の回帰確認は終了後に判断する。

### 2026-10-10: 残る12件の不備を確認

- ユーザーの「残る不備を確認してください」により、version 5の12件を調査。Kaggle SDKのDownloadKernelOutputへversion_number 5とfile_pathを指定し、不足した18個のJUnit/importファイルを取得できた。各ファイルは保存済みcheckpoint SHAに一致。全12件のgold JUnitとimport先が揃った。
- `inspect_remaining_failures.py` で公開patchと元の評価出力、公式JUnit判定を対応づけ、失敗理由を整理。全12件でsnapshot内の対象packageを読み込むことを確認した。依存不足・描画/HTTP依存・条件付きskip・TLSの詳細は追加調査レポートを参照。
- Python 3.12.13の隔離環境で、Pygments 8版と、HTTPXのbrotlicffi有無を比較。namespace/operatorの色、空白token、Accept-Encodingの差を実測して保存した。評価のassertionやテストを変えず、局所的な依存動作を確認した。
- `probe_remaining_dependencies.py` で実際の保存JUnitを使い、Richのskip名の前方一致による誤判定を再現。FastAPIの必須testはPydantic v1を要求してskipしていた。公開snapshotから証明書の期限を確認し、期限切れのclientと意図的に期限切れのserverを区別した。
- 生成・採点Notebookとconfigの依存設定はこの調査では変更しない。修復後の再監査、既存パッチの再採点、GPU、submissionも未実施。元の31/129件は保持する。
- 調査コードのRuff、対象実験check-exp・test-exp（24件PASS）・strict validate-exp、survey索引、Markdownリンク（82ファイル）、git diff --checkを確認。OpenSSLでもクライアント証明書の検証が有効期限切れで失敗することを再現した。

### 2026-10-10: CPU監査version 5終了とGPU開始前の判断

- ユーザーの「完了しました」後、Kaggle workerのCOMPLETEを確認。gold/emptyは各129件がfinished。集計はmetricsを正とし、元のversion 2の生成パッチとスコアは保持する。
- 監査集計・課題結果・manifestのSHA、公開tasksのSHAと129件の順序、goldパッチの一致、emptyパッチの空文字、合格数を再計算して照合した。出力取得は途中でDNS失敗。不足ファイルのSDK取得はversion指定の404とAPI制限で成立せず、全JUnitファイルの取得は未完了。全129件のtest_outputを含むenvironment_resultsの内容は検証済みで、取得済みcheckpointファイルのSHAも照合する。不足数は解析JSONに保存する。
- 前回の生成trace全129件を読み、run_commandの実際のstdout/stderrを確認。`fastapi_14371` はdirty_equals欠損で2回、`fastapi_14583` はinline_snapshot欠損で1回テスト収集が停止していた。どちらも旧評価は未解決。環境が解答生成中の観測にも影響したことは確認できるが、修復すれば解決するとは断定できない。
- 参照解は旧不合格46件が合格へ、旧合格3件が不合格へ変わり、旧不合格9件が残った。追加依存欠損、Pygmentsの期待色、TLS、必須node判定が残り、GPU開始条件は未成立。既存パッチのCPU再採点自体にはGPU不要。
- 解析コードは `studies/exp001_gold_failure_analysis/assess_regeneration.py`、証拠は `artifacts/regeneration_assessment.json`。単なる文字列検索による候補抽出を、環境不備の確定件数として使用していない。
- 現在の判断はGPU再生成を必須の次工程にしないこと。CPUで残る不備を確認して再採点し、新たな生成性能が判断に必要かをその後に評価する。samplingによる変動と環境修復効果を、1回の全再生成による増減だけで区別できるとはしない。
- 解析コードのRuff、対象実験のcheck-exp・test-exp（24件PASS）、TODOを許容しないvalidate-exp、Markdownリンク（81ファイル）、survey索引、git diff --checkを確認。GPUのpush・再生成、旧パッチの修復後再採点、Kaggle submissionはこの判断作業では実施していない。

### 2026-10-10: 修復と再実行の承認

- 「それで進めてください」により、上記順序を承認。エージェント・sampling・129件の課題集合と分母を保持する。submissionは含まない。
- 公式snapshot 5件の依存定義を取得して確認。HTTPXには `src/httpx` と `src/ahttpx` があり、別名への置換は不要。Requestsは `src/requests`、RichはPygments ^2.13.0を宣言。FastAPIはdirty-equals・inline-snapshot・anyio[trio]をテスト依存に含む。
- PyPIからPython 3.12向けwheelを固定した設定で取得し、manifestのSHAとwheelごとのSHAを保存。Notebook側の依存から隔離し、IPython lexerのpluginが混入しない環境を作る。
- CPU NotebookはGPU無効・machine_shape null・internet無効・公式Python 3.12 image。モデルinputは接続しない。修復wheelは非公開Kaggle datasetへ保存する。
- CPU監査version 1をpush。課題実行前に、公式wheelhouseの同名ADK wheel SHAが前回と異なって停止した。元の出力を `artifacts/kaggle_audit_v1` に保存。
- 公式dataset履歴version 29のADK・swegemma wheelが元実行と一致。`dataset_sources`に `/29` を指定してversion 2をpushしたが、実機で最新版のwheelが接続され、再びSHA検査で停止。証拠は `artifacts/kaggle_audit_v2`。どちらもGPU未使用・課題評価0件。
- 旧版のADK・adk-eval-core・google-adk・swegemmaを非公開の修復inputへ保存する。元の公式41 wheelすべてのSHAをconfigに固定し、それ以外の最新版wheelは導入しない。更新されていないwheelは公式inputから読み、同名で更新されたものは固定した旧版へ切り替える。
- 隔離環境の参照解・空パッチ監査と、JUnitの欠損・全skip・別node失敗を許容しない条件付きskipのテスト22件がPASS。
- 非公開wheel input version 2がreadyになり、CPU監査version 3をpush。元の公式41 wheelの内容検査を通過し、依存導入を開始。CPUとGPUの修復関数が同一である検証を追加し、23件PASS。GPU再生成は監査完了後。
- CPU version 3は公式41 wheelの導入成功後、image内のensurepipが利用できず、隔離venvのpip準備で停止。課題評価0件。pipなしのvenvを作り、Notebook側のpipの `--python` で対象環境へ導入する方法に修正した。証拠は `artifacts/kaggle_audit_v3`、共通修復関数の一致を含む23件のテストはPASS。
- CPU version 4は公式・追加依存の導入を通過し課題評価を開始したが、参照解がすべて不合格。Python 3.12.13でKaggle用の67 wheelそのものを指定したCPU smokeから、pytest-httpbin→httpbin→flasgger 0.9.5が削除されたstdlib `imp` をimportして全課題のpytest起動に失敗することを再現した。
- Python 3.12に対応するflasgger 0.9.7.1を固定し、PyPIの同版sdistからwheelを構築。修復inputのmanifestを更新し、67 wheelを固定したpytest plugin smokeは1件PASS。元の失敗を隠さず、修復の版ごとに証拠を分ける。全課題の前にplugin起動を確認する処理を追加。
- 修復input version 3がreadyになり、CPU監査version 5をpush。エージェントの `pytest` コマンドも隔離したPythonで動かすlauncherを追加。launcherのテストで仮想環境の依存パス指定が不足し1件失敗していたが、実際と同じ探索パスへ修正し、24件PASS。runtime sourceはこのテスト修正で変更していない。
- CPU version 4のliveログでは129件×2の処理終了とgold 0 / empty 0を確認。flasgger起動失敗による無効な監査であり、性能値やGPU開始の根拠に使用しない。元outputの取得は別途確認中。

### 2026-10-09: 実装

- ユーザー依頼: 「budget_fit_baselineを実装してください」。未決事項なしの候補から実験化。親実験なし。4ファイルのSHA、入力集合、設定、判断履歴をrequirementsへ移行。
- `task` がPATHにないため、同名のMakeターゲットを使用した。
- `make new-exp EXP=exp001_budget_fit_baseline`。不要な学習雛形は削除した。
- 参照Budget-FitはZIPを作る1コードセル、公式starterはsetup・入力・サーバー・2課題評価・ZIPの構成。親実験と親compactは存在しない。新NotebookはImports、設定/ZIP、入力確認、checkpoint/集計、公式評価/保存、setup、compile、全課題推論、環境確認、metricsの10役割を展開し、実験helper importには依存しない。
- `UV_CACHE_DIR=/tmp/uv-cache PYTHONDONTWRITEBYTECODE=1 JUPYTER_DATA_DIR=/tmp/jupyter-data uv run --extra notebook jupytext --to ipynb experiments/exp001_budget_fit_baseline/exp001_budget_fit_baseline_inference.py`
- `make check-exp EXP=exp001_budget_fit_baseline`、`make validate-exp EXP=exp001_budget_fit_baseline` がPASS。`make test-exp EXP=exp001_budget_fit_baseline` は14件PASS、`uv run --extra dev pytest -q tests/test_validate_experiment.py` は22件PASS。
- `validate-exp` が学習なしでもtrainを要求したため、`experiment.notebooks` を明示する実験では宣言された種類だけを必須とする最小修正を追加。未指定時のtrain/inference必須は維持し、影響するルートテストを追加した。
- `uv run kaggle quota --format json` の読み取りを実施。GPU残量は45.00h、refreshAtは `2026-10-10T00:00:00`（API値のtimezoneは未明示）。実行可能時間の予測には使わない。pushする場合は直前に再確認する。
- [公式Notebook仕様](https://www.kaggle.com/docs/notebooks#technical-specifications)の検索結果でCPU/GPUセッション上限12時間を確認し、設定へ記録した。コンペの合計12時間生成予算とは別の仕様。L4実機は未確認。
- 実行構成はエージェント1、config1、公開129課題1巡、逐次処理。学習、fold、booster、control再学習は該当なし。

### 準備・実行の入口

```bash
make validate-exp EXP=exp001_budget_fit_baseline
make check-exp EXP=exp001_budget_fit_baseline
make test-exp EXP=exp001_budget_fit_baseline
make prepare-kaggle-notebooks EXP=exp001_budget_fit_baseline EXTRA_ARGS="--notebook inference --no-src --run-on-push"
make push-kaggle-infer EXP=exp001_budget_fit_baseline
make kaggle-logs KERNEL=kentookumura/exp001-budget-fit-baseline-inference
```

push前にはkaggle-platformのquota・metadata確認を行う。公式データ、モデルversion、wheelの一致とL4×4を起動時に検査し、不一致時はモデルへ進まない。成功した再試行だけへの置換と、未完了課題の分母除外は行わない。

### 2026-10-09: 最終検証

- `make submit-check EXP=exp001_budget_fit_baseline SUBMISSION=experiments/exp001_budget_fit_baseline/artifacts/submission.zip`: PASS。4ファイル、展開後5,210 bytes、1エージェント。検証範囲はstaticで、公式compileは含まない。
- `make check-strategy-docs` と `make update-summary` を実施。元候補の全文移行と系譜を照合し、kaggle-strategyの手順で候補詳細と未着手行を削除して対応実験を更新した。上位仮説は検証中のまま。
- `uv run python scripts/check_markdown_links.py`: 75ファイルPASS。実験記録reviewerのstrict検査もPASS。
- モデルサーバーログを終了時に保持し、個別課題のsetup・採点失敗を課題の結果として残す。共通compile・入力検査や推論サーバー停止は評価を止める。最初のmodel inference開始有無も課題別のtimingに記録する。
- `make prepare-kaggle-notebooks EXP=exp001_budget_fit_baseline EXTRA_ARGS="--notebook inference --no-src --run-on-push"` を実施。private、L4、internet無効、competition/model/wheelhouse sourceを確認。packageを正の設定・Notebookへ一致させる。
- 公式ページのMCP取得はAPI token未設定で取得できなかった。Kaggle CLIのquota取得は成功。代わりに[公式OverviewのUpgraded Accelerators](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)をweb検索で再確認し、L4×4・96GB・quota2倍・internet無効の案内を確認した。
- 今回は実装・package準備まで。Kaggle push、公式compile、モデル推論、採点、submissionは未実施。これらの成功値を記録していない。実験完了・採否・commit/pushはユーザー判断前のため実施していない。

### 2026-10-09T23:18:09.140763+09:00: Kaggle実行承認とpush前確認

- ユーザー依頼: 「実行してください」。全129課題1巡、設定1組、単一エージェント、追加学習なしの契約で実行する。
- `uv run kaggle quota --format json`: GPU残45.00h、refreshAt `2026-10-10T00:00:00`（APIのtimezone未明示）。
- 起動対象は `NvidiaL4`、GPU有効、TPU無効、internet無効、コンペ接続、公式wheelhouse、モデルversion2。公式Upgraded Acceleratorsのquota2倍の案内を再確認。完走時間の予測は開始条件にしていない。
- `make prepare-kaggle-notebooks ... --notebook inference --no-src --run-on-push` と `make push-kaggle-infer EXP=exp001_budget_fit_baseline` を実行する。

### 2026-10-09T23:19:13.727714+09:00: version 1起動

- `make push-kaggle-infer EXP=exp001_budget_fit_baseline`: Kernel version 1 successfully pushed。
- `uv run kaggle kernels pull kentookumura/exp001-budget-fit-baseline-inference -p /tmp/kaggle-pull/exp001-budget-fit-baseline-inference -m`: 成功。id_no 137885859、private、NvidiaL4、internet無効、competition/model/wheelhouseの接続が一致。
- `make kaggle-logs KERNEL=kentookumura/exp001-budget-fit-baseline-inference` でliveログ追跡を開始。実機・compile・課題採点はまだ確認前。
- kernel/versionとrunning状態を `record-exp` へ記録。Kaggle submissionは実行していない。

### 2026-10-09T23:21:42.070703+09:00: 開始待ちを確認

- liveログAPIを同じversion 1で2回試行したが、いずれも `/v1/kernels/logs/stream/...` が500を返した。Notebookの失敗とは判断せず、slug変更や再pushは行っていない。
- `uv run kaggle kernels files ... --page-size 200`: 出力ファイルはまだなし。
- 補助的に `uv run kaggle kernels status kentookumura/exp001-budget-fit-baseline-inference` を1回実行し、`KernelWorkerStatus.QUEUED` を確認した。
- 実行受付と開始待ちを記録した。公式compile・実機・生成パッチ・解決数はまだ未取得。

### 2026-10-09T23:26:17.753119+09:00: version 1失敗調査と修正

- ユーザー報告: 「失敗しました」。保存済みlogsと `make kaggle-output ... OUT=experiments/exp001_budget_fit_baseline/artifacts/kaggle_v1` を取得した。
- 最初の意味のあるエラーは `apache_tvm_ffi-...-cp312-cp312-...whl is not a supported wheel on this platform`。tracebackの実行Pythonは3.13。エージェントによる課題解決の失敗ではなく、共通環境の起動不成立。
- 私が公式starterのdocker imageをmetadataへ引き継がなかったことが原因。`config.yaml`に公式starterのdigestと `docker_image_pinning_type: original` を設定し、prepareとpush前validatorへimage反映・一致検証を追加する。
- Python 3.12の確認をpip実行前に追加し、不一致時は明確なエラーで停止する。GPU実機・Python版は依存導入前にmetricsへ保存する。
- `uv run kaggle kernels pull ... -p /tmp/kaggle-pull/exp001-budget-fit-baseline-inference-v1 -m` で既存kernelを確認した。同じslugへ再pushする。
- `uv run kaggle quota --format json`: GPU残44.99h。1構成・129課題1巡を維持し、sampling・prompt・tools・評価器wheelを変えない。

### 2026-10-09T23:27:38.515384+09:00: 修正検証

- `make check-exp`、`make validate-exp`: PASS。`make test-exp`: 16件PASS。
- `uv run --extra dev --extra notebook pytest -q tests/test_kaggle_notebooks.py tests/test_validate_kaggle_metadata.py tests/test_validate_experiment.py`: 79件PASS。
- 固定imageの設定継承、metadata生成、改変したimage/pinning拒否、Python不一致時にpipへ進まないことを回帰テストした。
- prepare後のmetadataに公式starterのdigestと `docker_image_pinning_type: original` を確認。GPU・internet・入力sourceは保持した。

### 2026-10-09T23:29:47.352151+09:00: version 2起動と修正の実機確認

- push直前quota: GPU残44.99h。`make push-kaggle-infer EXP=exp001_budget_fit_baseline` でversion 2のpush成功。
- `uv run kaggle kernels pull ... -p /tmp/kaggle-pull/exp001-budget-fit-baseline-inference-v2 -m`: 同じid_noで公式starterのimage digest反映を確認した。
- liveログで `Python 3.12.13`、NVIDIA L4 4台・各23,034 MiBを確認。cp312 wheelは処理され、依存導入が進んだ。version 1のPython不一致は解消した。
- `make kaggle-logs ...` で引き続き確認。課題採点結果と公式compile成功はまだ記録していない。

### 2026-10-09T23:35:44.114157+09:00: 依存導入成功と共通検証

- liveログの `Successfully installed ...` で公式wheel導入成功を確認した。adk-submission 0.2.13、swegemma 0.2.10を保持している。
- 補助的なstatus問い合わせは `KernelWorkerStatus.RUNNING`。compile・モデル推論・課題採点の成功はまだ未確認。
- 最初の `make test-common` は655件PASS、雛形専用の「experimentsはREADMEだけ」の前提が1件FAILだった。実コンペで承認済み実験を作成する規約に合わせ、実験ディレクトリとconfigの名称一致を検証するよう修正した。
- 修正後の `make test-common`: 656件PASS。experiment固有16件、runtime package関連79件もPASS。

### 2026-10-10: version 2の実行終了と結果照合

- ユーザー報告: 「完了しました」。Kaggle実行終了の報告として出力を確認した。`make kaggle-status KERNEL=kentookumura/exp001-budget-fit-baseline-inference` は `KernelWorkerStatus.COMPLETE`。保存済みfinished markerは `2026-10-10T01:28:41.867669+00:00`（JST 10:28:41）。
- `make kaggle-logs ...` で最終集計と正常なNotebook exportを確認し、`make kaggle-output ... OUT=experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2` で取得を開始した。小ファイルが多数のため同じ公式APIから8並列で取得した。途中の通信失敗は取得済みSHAを確認して再試行し、最終的に2,336出力ファイルとログを保存した。
- `artifacts/audit_completed_run.py` で2,315個のcheckpoint SHA、387件の初回attempt、全129件のモデル推論開始、source/config/入力manifest、4ファイルの参照SHA、ZIP、129行の予測と集計の再計算を照合した。監査結果は `artifacts/result_audit_v2.json`。元のKaggle出力は改変していない。
- 公式compileは `2026-10-09T14:44:13.393061+00:00` に成功。固定ADK wheelのthinking設定転送と、trace中のthinking本文を確認した。4,096 tokensの厳密な上限の実測は未確認として記録した。
- エージェント・参照解・空パッチの課題別結果を結合し、参照解不合格と空パッチ合格の影響を確認した。数値は `metrics.json.evidence.development_evaluation`、解釈は `result.md` に記録した。主指標の分母129を変更していない。
- `make submit-check EXP=exp001_budget_fit_baseline SUBMISSION=experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/submission.zip`: 静的PASS。実際のsubmissionは行っていない。
- 出力metricsにversion 1の古いkernel/version・worker状態が残っていた。push/pull履歴、source/config SHA、実機Python、Kaggle COMPLETEを照合し、元の出力を保存したままローカル正本をversion 2へ更新した。version 1の失敗履歴は保持した。
- `make record-exp EXP=exp001_budget_fit_baseline STATUS=debug_completed ...` に監査済みの数値と構造化証拠を渡し、summaryを更新した。このstatusは実行状態であり、基準採用や実験完了の判断を表さない。
- 記録更新後の `make check-exp`、`make test-exp`（16件）、`make validate-exp`、実験記録reviewerのstrict検査、Markdownリンク検査（80ファイル）はPASS。resultの見出しを所定の契約へ合わせた。採否判断前のためcommit/pushはまだ行っていない。

### 2026-10-10: 参照解不合格55件の原因調査

- ユーザーは「55件すべての原因を環境不備と断定してはいない」という説明に対し「これは原因を調べなくていいんですか？」と指摘した。初回の19件の非0終了と1件の必須node不合格は分類が不十分だったため、kaggle-reviewで保存済み証拠から調べた。
- `studies/exp001_gold_failure_analysis/inspect_gold_failures.py` で全129件の参照patch本文の一致を検査し、55件のJUnitのfailure/error/skipを抽出した。元のcheckpointや結果ファイルは変更していない。
- 公式wheelの `container_setup.py`、`verification.py`、`sandbox/subprocess.py` を読んだ。SubprocessManagerはsrcへの探索パスを追加せず、editable install・テスト依存導入を省略する。verifierとpytest.iniはanyio pluginを無効化している。
- Requestsのsite-packagesを指すtrace、HTTP fixtureの再帰エラー、TLS証明書の期限切れ、Richの色・lexer、Python条件のskipを確認した。課題単位の原因・証拠SHA・再確認事項は `artifacts/gold_failure_causes_v2.json` に保存した。分類数はmetricsを参照する。
- CPU確認は `uv run --isolated --no-project --with requests==2.32.4 --with Pygments==2.20.0 --with ipython==7.34.0 --with ipython-pygments-lexers==1.1.1 python studies/exp001_gold_failure_analysis/reproduce_dependency_behavior.py`。NETRC、Content-Type、二重スラッシュ、proxy境界、テーマ色、lexer選択の7項目で保存失敗と同じ動作を確認した。local Pythonは3.14.5なので、元のPython 3.12.13でのフル課題再評価とは区別した。
- `make new-survey-report` で原因調査レポートを作り、観測事実、根拠、課題ID、修復時の確認、未実施の再評価を記録した。元のスコアは保持し、71件を最終的な除外集合にしていない。Notebookの再push、モデル再生成、Kaggle submissionは行っていない。
- 調査コードのRuff check・format確認、survey索引と完了検証、対象実験のstrict構成検証、Markdownリンク検査（81ファイル）はPASS。追跡対象へ保存した調査コードでも55件の抽出を再確認した。

## 次のアクション

原因分析の参照先は[公開データEDAと個別原因](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md)。本調査による新規実験の追加は行っていない。

本実験内で追加生成や再提出を行う予定はない。後続比較を実施する場合は[result.md](result.md#ユーザー判断)に記録した公開評価と公式LBの条件差を確認する。
