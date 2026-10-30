# exp006_budget_aware_official_tools セッションノート

## 目的

設計済みの`budget_aware_official_tools`を実験化し、固定V10・公式toolsの公開評価を実装する。

## 現在の作業

- 実装・固定入力の移行・対象検証・Kaggle packageの準備を終えた。検証結果の正は`metrics.json.evidence.implementation_validation`。
- 2026-10-26の実行終了の連絡を受け、全課題の最終集計を確認した。回収ファイルの照合は`metrics.json.evidence.execution_runs.v1`、比較結果と推奨判断は[result.md](result.md)を参照。
- 最初の2提出はシステムエラーで終了し、CPU提出用Notebook経由のref `57663950`は2026-10-27に採点正常終了を確認した。10月29日にユーザーの明示依頼で同一ZIPをもう1回提出し、ref `57768077`が受理された。10月30日に再提出の採点正常終了を確認し、前回と比較した。現行の提出状態は`metrics.json.submissions[57768077]`、解釈は[result.md](result.md#2026-10-30-再提出の採点結果と前回比較)。追加提出・継続監視は予約していない。
- 単回結果から不採用・終了を推奨した説明を撤回し、性能差は未確定とする解釈を保持した。2026-10-30にユーザーが実験完了を承認。判断の正は[result.md](result.md#ユーザー判断)、実験statusはmetrics.json。採否や上位仮説の結論は追加で確定していない。
- Discussion調査と、手動提出後の証拠・回避方法は[調査レポート](../../docs/surveys/gemma4-submission-system-errors_20261026.md)。元Notebookの内部原因は未特定。
- 次: [次のアクション](#次のアクション)

## コマンドログ

### 2026-10-30: ユーザー判断による実験完了

- 依頼原文: 「実験は完了とし、commitとpushしてください。」。`make record-exp EXP=exp006_budget_aware_official_tools STATUS=completed`で実験statusを更新した。採用・不採用や上位仮説の支持・棄却は指示されておらず、完了と区別する。
- 公開51/129、公式スコア0.15・0.12、同一ZIPの照合、各提出のエラー・正常終了の履歴を保持した。代表Public LBの選び直しやスコア平均への置き換えは行わない。
- 現行のREADME・次アクションを完了判断へ合わせ、追加実行予定を終了した。保存対象は実験source・固定入力・記録、当該候補の移行と提出履歴、直接関連する提出エラー調査。別の実験・調査・共通コードの変更は含めない。
- 完了時の`make check-exp`、`make test-exp`（30件合格）、`make validate-exp`、`make check-strategy-docs`、`make validate-surveys`が合格した。commit対象だけの一時コピーでも同じ検証を通し、未保存の他実験や生成物への依存がないことを確認した。構造化記録は`metrics.json.evidence.completion_validation`。

### 2026-10-30: 再提出の採点確認と比較

- 依頼: 「再提出のスコアリングが完了しました。結果を確認して、前回の0.15と比較してください。」。提出ref `57768077`を固定して単発監視し、12:06:33 UTC / 21:06:33 JSTに`COMPLETE`・Public LB 0.12・エラーなしを確認した。監視は終了コード0で終了。
- 12:07:53.415173 UTCのAPI照会で、再提出と前回ref `57663950`の両方を取得し、提出日時・messageを受理時の証拠と照合した。前回は0.15、再提出は0.12、Private LBはいずれも未取得。[確認結果](artifacts/submission_repeat_20261029/scoring_result_20261030.json)。
- 保存済みの2つのZIPがバイト単位で一致し、同じkernel version 1であることも再確認した。表示値の差は−0.03、平均0.135。構造化された比較は`metrics.json.evidence.official_submission_repeat_comparison`、解釈は[result.md](result.md#2026-10-30-再提出の採点結果と前回比較)へ記録した。
- 最初の監視開始2026-10-29 10:37:03 UTCから今回の終了観測まで1,529.5分（25時間29分30秒）。監視の間隔が空いており、採点完了までの経過時間の上限として記録した。実際の採点時間・hidden推論時間ではない。今回の単発監視の表示`scoring-elapsed: 0 min`は採点所要時間に使わない。
- `record-exp`で新refのPublic LBとcompleteを記録した後、`record-submission`で既存行v008を更新した。前回0.15の行v007、採点失敗の履歴、初回公開評価値、実験status、代表スコアは保持した。採否・実験完了は未判断であり、追加提出やcommit・pushは行っていない。
- 取得コマンドは`monitor_submission.py exp006_budget_aware_official_tools --submission-ref 57768077 --once`と`artifacts/submission_repeat_20261029/fetch_scoring_20261030.py`。一時ログは`artifacts/submission_repeat_20261029/monitor_scoring_20261030.log`。`record-exp EXP=exp006_budget_aware_official_tools SUBMISSION_REF=57768077 PUBLIC_LB=0.12 PRIVATE_LB=null EXTRA_ARGS='--submission-status complete'`、同refの`record-submission`の順で更新した。

### 2026-10-29: 同一ZIPを1回再提出

- 依頼原文: 「ではもう一度提出してみてください」。同一agentでもスコアが変動するDiscussionの確認後、前回と同じZIPの再提出1回を明示承認された。採否・実験完了の承認ではない。
- 10:35:23.331932 UTC / 19:35:23 JSTに、CPU submission Notebook version 1・id 140966555・完了・offlineを確認した。保存版sourceは前回と一致、ルートZIPを取得し、前回ref `57663950`のZIPとバイト単位で一致した。提出前一覧では前回が`COMPLETE`・Public LB 0.15・エラーなし。[事前照合](artifacts/submission_repeat_20261029/preflight.json)を参照。
- `make submit-check`はPASS、4ファイル・展開後6,850 bytes。静的検証に限定する一般的な注意は、同一ZIPの過去の公式compile・採点成功の証拠と区別した。新しいNotebook版のpushやGPUでの公開再評価は行っていない。
- 10:36:04.813 UTC / 19:36:04 JSTに同じkernel・version・`submission.zip`を提出。CLIは終了コード0、`0 submissions remaining today.`と表示。提出前後の一覧差分と一意のmessageにより、新規ref `57768077`を特定した。[提出番号の照合](artifacts/submission_repeat_20261029/submission_identity.json)は10:36:44.958378 UTC。
- 10:37:03 UTCに新ref固定の単発監視を開始し、10:37:04 UTCに`PENDING`・エラーなし・スコアなしを確認した。未完了を示す終了コード1で監視は終了。継続監視・追加提出は予約していない。一時ログは`artifacts/submission_repeat_20261029/monitor.log`で、Gitへ追加しない。
- `record-exp`へ新refのCV・LB未取得・pendingを先に保存し、`record-submission`で新しい行v008を記録した。CVは既存公開評価値の参照であり、今回再計測していない。初回のPublic LB、過去の失敗ref、実験status、代表スコアは保持した。
- 現行の結果解釈と次のアクションを更新し、10月27日の不採用・終了の推奨を撤回した経緯を[result.md](result.md#解釈)へ残した。2回の結果だけで平均性能差や変動幅を確定しない。

実行コマンド:

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python experiments/exp006_budget_aware_official_tools/artifacts/submission_repeat_20261029/audit.py before
make submit-check EXP=exp006_budget_aware_official_tools SUBMISSION=experiments/exp006_budget_aware_official_tools/artifacts/submission_repeat_20261029/submission.zip
make submit-code COMPETITION=gemma-4-developer-agent KERNEL=kentookumura/exp006-budget-aware-official-tools-submission KERNEL_VERSION=1 OUTPUT_FILE=submission.zip MESSAGE='exp006 identical ZIP repeat2 20261029 5bdead6f6419'
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python experiments/exp006_budget_aware_official_tools/artifacts/submission_repeat_20261029/audit.py after
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python .agents/skills/kaggle-submit-monitor/scripts/monitor_submission.py exp006_budget_aware_official_tools --submission-ref 57768077 --once --log-file experiments/exp006_budget_aware_official_tools/artifacts/submission_repeat_20261029/monitor.log
make record-exp EXP=exp006_budget_aware_official_tools SUBMISSION_REF=57768077 CV=0.3953488372093023 PUBLIC_LB=null PRIVATE_LB=null EXTRA_ARGS='--submission-status pending --submitted-at 2026-10-29T10:36:04.813000+00:00'
make record-submission EXP=exp006_budget_aware_official_tools SUBMISSION=experiments/exp006_budget_aware_official_tools/artifacts/submission_repeat_20261029/submission.zip SUBMISSION_REF=57768077 EXTRA_ARGS="--notes 'submission_status=pending; identical ZIP repeat of 57663950; CPU submission notebook v1; no agent changes; CV reused from initial public129 run'"
```

### 2026-10-27: 公式提出の採点結果確認

- ユーザーの「スコアリングが完了しました」を受け、既存ref `57663950`だけを指定して`monitor_submission.py --once`を実行した。2026-10-27 14:48:29 UTC / 23:48:29 JSTに`COMPLETE`、Public LB 0.15、Private LBなし、エラー本文なしを確認した。
- 14:49:24.424520 UTCにAPI結果を[scoring_result_20261027.json](artifacts/submission_cpu/scoring_result_20261027.json)へ保存し、ref・提出日時・messageを受理時の証拠と照合した。提出元はCPU submission Notebook version 1で、評価済みZIPのSHAは変わっていない。
- 初回監視開始は2026-10-26 11:07:31 UTC、その直後11:07:32 UTCは`PENDING`だった。今回の正常終了の初回観測まで1,660.97分（27時間40分58秒）。継続監視ではなく間が空いているため、これは監視開始から完了観測までの上限値であり、実際の採点時間ではない。APIの採点完了時刻とhidden推論時間は未取得。今回の単発監視が表示した`scoring-elapsed: 0 min`も実採点時間として使わない。
- `record-exp`へ当該ref・Public LB・`--submission-status complete`を渡し、その後`record-submission`で同じrefの既存行v007を更新した。過去の失敗ref、実験status、代表CV/LBは保持した。比較と推奨は[result.md](result.md#解釈)へ記録した。
- 今回は採点結果の記録であり、採用・不採用・実験完了のユーザー判断ではない。追加提出、Notebook実行、commit・pushは行っていない。
- 記録更新後に`make validate-exp`、`make validate-surveys`、変更文書のリンク検査、`git diff --check`が合格した。推論コード・設定は変更していないため、モデル実行や実験テストの再実行は行っていない。

実行コマンド:

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python .agents/skills/kaggle-submit-monitor/scripts/monitor_submission.py exp006_budget_aware_official_tools --submission-ref 57663950 --once --log-file experiments/exp006_budget_aware_official_tools/artifacts/submission_cpu/monitor_scoring_20261027.log
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python experiments/exp006_budget_aware_official_tools/artifacts/submission_cpu/fetch_scoring_20261027.py
make record-exp EXP=exp006_budget_aware_official_tools SUBMISSION_REF=57663950 PUBLIC_LB=0.15 PRIVATE_LB=null EXTRA_ARGS='--submission-status complete'
make record-submission EXP=exp006_budget_aware_official_tools SUBMISSION=experiments/exp006_budget_aware_official_tools/artifacts/submission_cpu/submission.zip SUBMISSION_REF=57663950 EXTRA_ARGS="--notes 'submission_status=complete; CPU submission notebook v1; exact inference-v1 ZIP; scoring_elapsed_minutes=1660.97; scoring_elapsed_basis=first_monitor_start_to_terminal_observation_upper_bound; monitoring_was_not_continuous'"
```

### 2026-10-25 実験化と実装

- 依頼: 「budget_aware_official_toolsを実装してください」。設計済み・未決事項なしの候補と、その直接参照資料、親契約・config・inferenceを確認した。
- `task`がないため同名の`make`を使用。`make new-exp EXP=exp006_budget_aware_official_tools SOURCE=experiments/exp001_budget_fit_baseline`で作成した。
- 親の不要なaudit/rescore/submission Notebookの新実験側コピーは除き、inferenceだけを実装した。親のtestsは自動コピーせず、新契約のテストを追加した。
- 参照4ファイル、親config、版照合記録、比較JSON/CSV、exp001再採点のpatch SHAとmanifestを`assets/`へ固定。SHAはconfigを正とする。
- 親の自己完結Notebookは10章・1,508行、compact別版なし。新Notebookは2,011行で同じ10の役割に、固定入力・履歴比較・時間集計の章を加えた。ローカルhelperのimportや兄弟実験への実行時依存はない。
- 監査のsource SHAに含まれる11関数は変更せず、生成後の採点timeoutと記録を外側で実装。既存環境監査・300秒再採点とのsource一致を検査した。
- 初回テストは26件合格、1件はテストが関数本文に文字列を要求したため失敗。振る舞いを検証しない不要なassertを除いた。計時・生成と採点の分離は独立した動作テストで検証する。

実行済みのローカル準備:

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run --extra notebook python experiments/exp006_budget_aware_official_tools/prepare.py
make test-exp EXP=exp006_budget_aware_official_tools
```

`prepare.py`は固定4ファイルのZIP、入力契約、Jupytext変換を検証し、`artifacts/local_validation/report.json`へ記録する。公式compileやモデル推論は実行しない。

### 2026-10-25 検証結果

- 対象テスト30件合格。固定4ファイル、環境修復source、非露出、生成・採点timeout、初回attempt、再開・採点回復、計時欠測、累積時間、固定分母、履歴比較、応答token集計を確認した。
- `make check-exp EXP=exp006_budget_aware_official_tools`と`make validate-exp EXP=exp006_budget_aware_official_tools`が合格。
- `jupytext --to ipynb --test`で編集元とNotebookの変換を確認。実際のKaggle画面での実行・表示確認ではない。
- `make check-strategy-docs`が合格。移行先の契約・系譜を確認後、候補詳細と未着手行を削除し、上位仮説の対応実験・既存リンクを更新した。他候補の設計・優先度は変更していない。
- 変更したMarkdown 9件を既存のリンク検査関数へ渡して確認し、欠損リンク・未取得リンクは0件。
- `make prepare-kaggle-notebooks EXP=exp006_budget_aware_official_tools EXTRA_ARGS='--notebook inference --no-src --run-on-push'`でpackage生成。`scripts/validate_kaggle_metadata.py --package-dir experiments/exp006_budget_aware_official_tools/kaggle/inference`が合格。固定assetsと実験sourceが同梱され、元Notebook・configとbootstrapが一致する。
- Kaggleへのpush・公式compile・全課題推論・submissionは実行していない。実装の検証値を記録し、全体summaryを更新した。実験の採用・完了判断は行っていない。

### 2026-10-25 起動前に確定した実行構成

候補1構成・初回129生成、対照再生成0、反復0。学習・fold・boosterなし。L4×4、offline、指定モデルを使用する。exp005の停止や変更は行わない。quota・実機・Notebook上限はpush直前と起動時に確認する。時間予測による試走や独自の課題開始締切は設けない。

## 次のアクション

1. 再提出ref `57768077`の採点結果確認と前回ref `57663950`との比較は終了した。両方の値を保存済みで、追加提出・監視は予約していない。
2. ユーザー判断により実験は完了。追加実行の予定はなく、将来の再検討は[result.md](result.md#解釈)の限界を引き継ぐ。

再開は`runtime.resume_dir`へ回収済みの同じ実験のartifactsを指定し、その入力DatasetをNotebookへ接続する。manifest・source・設定・入力SHAを照合し、未開始課題だけ生成する。保存されたpatchは同じpatchの採点だけを回復できる。回収不能なKaggle出力、未終了セッションの計時欠測は隠さず、成功判定を保留する。

### 2026-10-25T22:42:37.347903+09:00: Kaggle実行前の確認

- `uv run kaggle quota --format json`でGPU残42.32h、使用2.68h、合計45.00hを確認。refreshAtはAPI表示`2026-10-31T00:00:00`、timezoneはAPIから未取得。
- [公式Upgraded Accelerators](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators)と[Notebooks Technical Specifications](https://www.kaggle.com/docs/notebooks#technical-specifications)の検索結果を再確認し、L4×4のquota消費2倍とGPU Notebook上限12時間を確認。quota枯渇はなく、既定の構成で実行する。完走時間の予測や課題縮小は行わない。
- CLI認証とpackage validatorが合格。直前の検証済みsource/configのSHAが現在も一致することを確認。候補1構成・初回129生成、対照再生成0、反復0、学習なし。
- `kaggle-platform`の現行規約に従いActive Sessionsの確認gateは設けない。既存sessionを停止しない。同時session上限エラーが返った場合のみ対応する。

### 2026-10-25 Kaggle起動と送信内容の照合

- `make prepare-kaggle-notebooks EXP=exp006_budget_aware_official_tools EXTRA_ARGS='--notebook inference --no-src --run-on-push'`で再生成し、`make push-kaggle-infer EXP=exp006_budget_aware_official_tools`で起動した。Notebookとversionの正は`metrics.json.evidence.kaggle`。
- canonical kernel idを使った`uv run kaggle kernels pull ... -m`で送信内容を再取得。全24セルの種類・sourceが一致し、GPU・offline・モデル・Docker・入力Datasetのmetadataも一致した。Notebook JSONの生SHAはserializationの差で異なる。照合記録は`artifacts/kaggle_v1/deployment_check.json`と`metrics.json.evidence.execution_runs.v1`。
- `make kaggle-logs KERNEL=kentookumura/exp006-budget-aware-official-tools-inference`のlive SSEログで、指定した実機とPythonの起動・公式wheelの導入を確認した。依存パッケージの導入後、モデル起動と公式compileを確認する。
- `make record-exp ... STATUS=running`で実行状態と横断summaryを更新した。途中ログの数値は進捗の観測として記録し、全課題のCVや実験の採否とは扱わない。
- 22:52–22:53 JSTにlive SSEが`Log stream connection lost, reconnecting...`を表示した。取得側の接続切断をNotebookの失敗とは判定せず、同じkernelの再接続で確認を続けた。最終観測時点は`metrics.json.evidence.execution_runs.v1.progress.observed_at`を参照。

### 2026-10-26: 実行終了の確認と結果回収

- ユーザーの「完了しました」をKaggle実行終了の連絡として受け取り、同じcanonical kernelの`make kaggle-logs`で保存済みの終了ログを取得した。`artifacts/kaggle_v1/completed.log`では公式compile、全129課題の終了、最終集計とNotebook変換終了を確認できる。前日のlive.logは途中までの記録なので最終集計の正にはしない。
- セッションの開始は10月25日22:43:52 JST、公式compileは22:57:15 JST、セッション終了の記録は10月26日09:59:08 JST。Notebook内の計時とAPI側のNotebook実行時間は区別する。
- `make kaggle-output KERNEL=kentookumura/exp006-budget-aware-official-tools-inference OUT=experiments/exp006_budget_aware_official_tools/artifacts/kaggle_v1/output`で回収を開始した。多数のファイルを逐次取得するため、ローカルの取得プロセスだけを停止し、固定したCLIと同じKaggle SDKで回収を継続した。
- 出力一覧APIの429には待機を入れた。全出力ZIPは評価用の仮想環境も含み、通信が`Response ended prematurely`で切れた。結果の照合に必要なcheckpoint全ファイル、agent ZIP、集計、manifest、trace、JUnit、セッションの計時とログを個別取得する方式へ変更した。仮想環境のインストール済みパッケージは再取得の対象外とし、環境manifestと既存の固定wheelを証拠とする。
- 出力一覧APIの`version_label="1"`は404を返したため、CLIと同じ既定形式を使用し、取得前後のmetadataでcurrent versionが1であることを照合する。取得用コードは`artifacts/fetch_completed_output.py`、取得一覧とSHAは`artifacts/kaggle_v1/download_inventory.json`を参照する。Kaggleの再push・再生成は行っていない。
- `make submit-check EXP=exp006_budget_aware_official_tools SUBMISSION=experiments/exp006_budget_aware_official_tools/artifacts/kaggle_v1/output/artifacts/submission.zip`は静的PASS。公式compileの成功は別のKaggle実行証拠で確認する。公式submissionは行っていない。
- 一部ファイルの転送失敗は`artifacts/recover_download_gaps.py`のversion番号を固定した個別取得で回復した。19:10 JSTに必要な生成物の回収が揃い、Kaggle APIも`KernelWorkerStatus.COMPLETE`を返した。
- `artifacts/verify_completed_output.py`で回収SHA、checkpoint全ファイル、初回attempt、patch・trace・JUnit、固定ZIP、source・config・入力manifest、履歴対照、集計と計時を照合し、合格した。範囲と件数は`metrics.json.evidence.execution_runs.v1.verification`と`artifacts/kaggle_v1/verification.json`を参照。
- `artifacts/record_completed_output.py`で実行証拠を移し、`make record-exp`で公開課題の解決率と採否を含まない実行状態を記録した。横断summaryも更新した。推奨と判断に残る限界は[result.md](result.md)を正とする。
- 記録更新後の`make validate-exp`、`review_exp_docs.py ... --strict`、変更したMarkdown 3件のローカルリンク検査はいずれも合格した。推論実装・configは変更しておらず、モデル評価や実装テストの再実行は行っていない。

### 2026-10-26: 公式提出と再提出

- ユーザーの依頼原文: 「提出してください」。inference version 1の既存ZIPを対象とする明示承認として、requirementsへ追記した。実験の採否・完了とは区別する。
- `make submit-check`は静的PASS。`uv run kaggle kernels files ... --page-size 200`に加え、公式SDKの`DownloadKernelOutput`でversion 1のルート`submission.zip`を直接取得し、公開評価済みZIPの全体SHAと4ファイルが一致することを確認した。NotebookはCOMPLETE、モデル評価時と同じ固定参照で、再pushや構成変更はない。
- `make submit-code COMPETITION=gemma-4-developer-agent KERNEL=kentookumura/exp006-budget-aware-official-tools-inference KERNEL_VERSION=1 OUTPUT_FILE=submission.zip MESSAGE='exp006 Budget-Aware V10 official tools v1 public51of129 zip5bdead6f6419'`を実行。CLIはHTTP 400を返したが、提出前後の一覧から新規ref `57662733`を特定した。提出日時は19:16:25 JST、19:17:02 JSTの照合時点でERROR、スコアなし。
- 初回がterminalなシステムエラーであることを確認してから同じコマンドを1回再実行。ref `57662791`が19:18:50 JSTに作成され、19:19:00 JSTの照合時点で同じERROR、スコアなし。原文は両方とも`A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists.`。
- `audit_submission.py before/after`と`--attempt 2`で、提出前後のref集合、message、提出日時、file名、kernel/versionのコマンド記録を照合した。初回の証拠は`artifacts/submission_v1/`、再提出は同`retry1/`に保存した。
- 各refを固定して`monitor_submission.py ... --once`を実行し、エラー本文とスコア未取得を確認した。最初の監視時点ですでにERRORだったため、ログの`scoring-elapsed: 0 min`を実際の採点所要時間として記録しない。観測時刻と一時ログの正確なパスはmetricsの各提出別記録を参照。監視は終了し、バックグラウンド監視や追加提出は予約していない。
- 一時ログを確認するコマンドは`tail -f experiments/exp006_budget_aware_official_tools/artifacts/submission_v1/monitor.log`と、その`retry1/monitor.log`。終了済みなので追記はない。ログはGitへ追加しない。
- それぞれ`make record-exp SUBMISSION_REF=... CV=0.3953488372093023 PUBLIC_LB=null PRIVATE_LB=null --submission-status error`相当を先に実行し、同じrefの`make record-submission`で履歴を記録した。実験の代表CV・実行状態・採否は提出ERRORで置き換えない。

### 2026-10-26: 提出エラーのDiscussion調査

- 依頼: 「ディスカッションを参照し提出のエラーに関する情報を調査してください。」。`kaggle-survey-papers`、`kaggle-discussion-archive`、`kaggle-platform`を適用した。
- Discussion一覧3ページと関連7件の本文・全コメントページを取得した。APIが返したコメントレコードのうち本文を取得できないものは欠落として残し、747519の10月17日保存版を退避してから最新版へ更新した。
- 主催者の10月22日の採点側障害の回答を確認したが、今回のHTTP 400・即時ERRORとの対応は未特定。保存ZIPのCRC、ディレクトリエントリ0件、2026年の日時、再提出ZIPとの一致を追加確認した。
- 結論・出典・取得制約・運営への確認事項を[調査レポート](../../docs/surveys/gemma4-submission-system-errors_20261026.md)へ保存。調査用scriptと生の照合結果は`studies/gemma4_submission_errors_20261026/`へ保存した。
- `make update-survey-index`を実行。続く`make validate-surveys`は、別の調査`gemma4-next-step-after-exp006_20261026.md`がdraftのため全体完了検証に失敗した。この調査の状態は変更せず、本レポートのmetadataと変更対象文書のリンクを個別に検査する。
- 個別検査は本レポートのmetadata、変更した6文書のローカルリンクとも合格し、未確認リンクも0件。`update_survey_index.py --check --allow-draft`は索引の整合性を確認した。これは全レポートの完了確認とは区別する。結果は`studies/gemma4_submission_errors_20261026/document_validation.json`。
- 運営への投稿・問い合わせ送信、追加提出、構成変更は行っていない。実験statusと採否判断も変更していない。

### 2026-10-26: 手動提出のZIP未検出を受けた対応

- ユーザーから`Submit failed. Did not find output file 'submission.zip' in the submitted Notebook.`が報告され、対象がinference Version 1であることも確認した。公開評価の成功と出力のダウンロードだけでは、提出サービスによるファイル認識を保証できなかった。
- 19:53 JSTに版指定の取得を再確認。ルートと`artifacts/submission.zip`は元ZIPと一致し、不存在の確認用パスは404。保存先は`studies/gemma4_submission_errors_20261026/notebook_output_probe.json`。同じAPI一覧に空messageの新規ref `57663500`も観測したが、手動提出のrefとユーザーが指定したわけではないため、今回の自動提出履歴へ推測で紐付けていない。
- 出力一覧の`artifacts/submission.zip`を指定した同じinference version 1の`make submit-code`を1回実行。HTTP 400、前後差分で新規refなし。証拠は`artifacts/submission_v1/path_retry/`。同じパスでの反復は行っていない。
- 同一ZIPの提出承認に基づき、過去の実験と同じCPU提出用Notebookを追加した。`assets/submission_v1.zip`へ評価済みZIPを固定し、`config.yaml`の`runtime.submission_packaging`と`runtime.kaggle.submission`へコピー元とCPU・offline設定を記録。既存inference sourceと公開評価結果は保持した。候補1構成のまま、モデル生成0回、対照再生成0回、学習0回。
- Jupytextの初回変換は署名DBの書込制約で失敗したため、`JUPYTER_DATA_DIR=/tmp/gemma4-jupyter-data`で実行して解消。対象テストの旧Notebook一覧契約を、追加したsubmissionとCPU・入力制約へ更新し、`make check-exp`、`make test-exp`30件、`make validate-exp`が合格した。
- `make execute-notebook-local EXP=exp006_budget_aware_official_tools NOTEBOOK=submission EXTRA_ARGS=--allow-local`を実行。sandboxのソケット制約でJupyterが起動できなかったため、同じsmokeを許可付きで実行して成功した。出力証拠は`artifacts/submission_smoke/submission_manifest.json`。モデル実行ではない。
- `make submit-check`は静的PASS、Kaggle package metadataもPASS。最初のpushはローカルのstale package検証で停止し、Kaggleには送信されなかった。最新metricsを含めて`make prepare-kaggle-notebooks EXP=exp006_budget_aware_official_tools EXTRA_ARGS='--notebook submission --run-on-push --no-src'`を再実行後、`make push-kaggle-notebook EXP=exp006_budget_aware_official_tools NOTEBOOK=submission`がversion 1を作成した。
- `make kaggle-logs KERNEL=kentookumura/exp006-budget-aware-official-tools-submission`で実行ログを回収。CPU・offlineの実行が完了し、配備sourceセルがpackageと一致。20:05:49 JSTのpreflightで出力一覧全6ファイル、ルートZIPの掲載と再取得SHA一致を確認した。証拠は`artifacts/submission_cpu/preflight.json`、`deployed.ipynb`、`submission_manifest.json`。
- `make submit-code COMPETITION=gemma-4-developer-agent KERNEL=kentookumura/exp006-budget-aware-official-tools-submission KERNEL_VERSION=1 OUTPUT_FILE=submission.zip MESSAGE='exp006 evaluated ZIP CPU v1 5bdead6f6419'`を1回実行。20:06:26 JSTにref `57663950`が作成され、20:06:53 JSTの照合でPENDING、エラーなし。20:07:32 JSTのref固定`--once`でもpendingを確認した。
- `make record-exp`へrefとpending・LB未取得を先に記録し、同じrefの`make record-submission`で横断履歴へ反映した。正の構造化証拠は`metrics.json.evidence.official_submission_cpu_v1`と当該`submissions`。監視は終了しており、継続監視・追加提出を予約していない。一時ログは`tail -f experiments/exp006_budget_aware_official_tools/artifacts/submission_cpu/monitor.log`で読めるが、この1回の確認以降の追記はない。
- 調査レポートを手動提出後の証拠と受理結果へ更新。`make validate-surveys`、変更7文書のローカルリンク検査、`make validate-exp`が合格した。元Notebookの内部原因と公式採点結果は未確定で、採用・実験完了の判断は変更していない。
