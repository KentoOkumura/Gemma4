# exp003_v19_reference_reproduction 作業記録

## 現在

承認済みの全課題生成とCPU共通300秒再採点が終了し、保存パッチ・全課題の採点証拠・実行source/config・集計の監査を通過した。2026-10-12の「提出に進んでください」に従い、CPU submission version 1の原ZIPを公式提出した。ref 57107835は公式採点の許容実行時間超過で失敗し、LBは未取得。APIのCOMPLETEとエラー本文の併存を確認した。比較の解釈と推奨判断は[result.md](result.md)、数値と構造化証拠は[metrics.json](metrics.json)を正とする。実験完了・採否のユーザー判断とは区別する。

## 次のアクション

参照元との成否差は未特定。[比較調査](../../docs/surveys/v19-submission-timeout-comparison_20261014.md)の取得済み証拠と未取得の実行詳細を確認し、追試の方針を判断する。時間設定の短縮が必須という推奨は撤回した。agent設定の変更や再提出はまだ行っていない。今回の監視は終了した。採用・完了の判断は[result.mdのユーザー判断](result.md#ユーザー判断)を参照。

## 2026-10-14 exp001との時間・独自成功/失敗の比較

- ユーザーの2点の質問に対し、既存EDAを再利用し、129課題の計時・258件のtrace・得失21件の問題文/パッチ/失敗テストを確認した。全パッチの不変と共通再採点のラベル一致を再確認し、`make compare-evaluations`で比較成立を確認した。
- 調査コードと再集計可能な表を `studies/exp001_v19_comparison_20261014/` に保存。結論は[既存EDAの比較節](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md#exp001とv19の処理時間と得失の比較)、構造化証拠への参照はmetricsの `paired_generation_comparison` を正とする。
- 単純な時間短縮に加え、調査を切り上げて本体編集へ進める制御と、exp001の直接編集手順にv19の局所編集処理を移す案を提示した。保存パッチの合格集合の和を、実現済みの組み合わせ性能とは扱わない。実装・Kaggle実行・submission・採否変更は行っていない。

## 2026-10-14 参照元の提出成功との差の調査

- ユーザーの質問を受け、作者のソース公開Notebookを再取得し、公開ZIPと当方の提出ZIPの完全一致を再確認した。元の採点済みVersion 1のAPI取得は404。作者が明記するLBと、独立に確認できた出力を区別する。
- 関連Discussionを本文・全コメントまで取得。同じ申告時間・tool call上限で以前成功し後日時間超過した参加者報告、主催者による待ち行列時間の12時間制限からの除外、公開・非公開の依存wheel差の説明を確認した。
- これらは今回の原因特定ではない。公開課題の生成時間だけで作者と当方の公式提出の成否差を説明できず、時間設定の短縮を必須とした先の推奨を撤回した。結論と証拠の限界は[比較調査](../../docs/surveys/v19-submission-timeout-comparison_20261014.md)を正とする。
- 設定変更、追加の提出、作者・主催者への連絡は行っていない。実験statusとユーザーの採否判断は変更しない。

### 公開課題の実行時間分布の追加確認

- ユーザーの分布確認依頼に従い、保存済み全課題の時間をagent・環境準備・生成pipeline・検証・課題全体に分けて集計した。ID一意性・有限な非負の計時・既存合計との一致を検査し、全件を含むヒストグラムと累積分布を作成した。
- 数値はmetricsの `public_task_runtime_distribution`、説明と図・課題別CSVへの入口は[既存EDAの時間分布](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md#exp003の公開課題の実行時間)へ保存した。生成時の解決数と共通再採点の解決数は区別した。
- 保存記録の分析だけであり、時間設定・元ZIP・実験statusは変更していない。新たなKaggle実行・提出はしていない。


### 既存EDAへの統合と課題種類別の時間分析

- ユーザーの依頼で実行時間の本文・図・表を既存EDAへ統合し、提出タイムアウト調査は参照に置き換えた。内容別も追加する回答に従い、問題文から全129件の分類理由と曖昧さを記録した。
- 既存EDA特徴と今回の時間をIDで一対一に結合。各分類の件数・合否・時間合計、入力SHAを検証し、内容別・リポジトリ別・修正規模別・問題文別の分布、曖昧な分類を除く診断を保存した。
- 解釈と図表の正本は[既存EDA](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md#exp003の公開課題の実行時間)。元ZIP、設定、実験status、提出履歴は変更していない。

## 2026-10-12 公式提出の準備

- ユーザーの「提出に進んでください」を公式submissionの明示承認として受領。原ZIP・手法・生成制限を保持する。
- 親のCPU submission Notebookと同じ3章構成で、archive検証・出力・実行記録を自己完結で実装した。ZIP生成だけの工程であり、推論・採点の章は設けない。公開入力なし／未知IDへの置換時も実Notebookの全コードセルから同一ZIPを出す検証を追加した。
- rescore実行時のconfigを`artifacts/rescore_v1/execution_config_local.yaml`へ保存し、歴史的な出力監査はその設定と照合する。新しい設定はruntime内の提出経路だけで、生成・採点契約を保持する。

## 2026-10-12 version 2停止確認

- ユーザーの状況確認を受けて保存ログを再取得し、checkpoint/manifest.jsonのFileNotFoundErrorで停止したことを確認。依存profile準備後、モデル起動・残り課題の生成前に終了している。ログAPIの過去の500とは別のNotebook実行エラー。
- 再開Datasetの存在・readback内容は確認していたが、Kaggle runtime内での配置確認が不足していた。CPUのinput_checkで実際の配置、保存manifest/sealと全ファイルのSHAを照合する。GPU/model/インターネットは使わない。確認成功後にresume_dirだけを修正する。
- input_checkの設定はruntime.kaggleに限定し、生成契約のconfig SHAと正のinference sourceを保持する。これは契約の入力不備を修正する診断であり、手法や評価条件を追加・変更しない。

## 2026-10-11 実験化

- ユーザーの実装依頼から候補全文・根拠・親契約を確認。原ZIPと11ファイルのSHA一致を再照合した。
- `task`がないため`make new-exp EXP=exp003_v19_reference_reproduction SOURCE=experiments/exp001_budget_fit_baseline`で作成。
- 親の環境修復後source/configを参照し、240秒の既存監査cacheを使用しない。比較は300秒の再採点で行う。
- 今回の予定: v19生成1構成×129課題1巡、追加学習・fold・boosterなし、control再生成なし。比較再採点2構成×129課題、独立したgold/empty確認。Kaggle実行は未実施。

## 2026-10-11 実装・ローカル検証

- 正のJupytext sourceから自己完結したinferenceとrescoreを生成した。親にcompact別名版はなく、親inferenceの10章・約1500行に対し、新inferenceは同じ10章を保持して参照照合・compile構造・共有状態の記録を追加。rescoreは9章で入力、環境確認、両構成の採点、得失の保存を展開した。単にhelperを呼ぶNotebookではない。
- 親と同じ公式wheel内容を使うため、exp002で保存済みの元version 29のprivate wheelhouseを接続する。mount名の差だけを解決し、使用前に元wheel・評価wheel manifestのSHAを照合する。実環境の動作は未確認。
- 公式traceが省くstate_deltaのanalysis_planを記録する観測処理を追加した。更新内容を変更せず、例外時にも元の記録関数へ戻す。プロンプトの文言だけで解析の実行成立とは数えない。
- `make test-exp EXP=exp003_v19_reference_reproduction`、`make check-exp EXP=exp003_v19_reference_reproduction`、`make validate-exp EXP=exp003_v19_reference_reproduction`、`make check-strategy-docs`、Markdownリンク検査を実施。数値はmetricsのimplementationに記録。
- 最初の`make submit-check`はローカルvalidatorの不整合で失敗した。固定公式wheelのschema/context/pathsを照合し、schema注釈除去で欠落したagentのdescriptionプロパティを復元、ZIP内に収まる相対includeを許容した。description上限、ZIP外参照、循環・symlink・不正memberの拒否は保持。対象ルートテストを実行し、原11ファイルを変更せず静的ZIP検証が通った。公式compile成功とは区別する。
- 候補全文の移行一致とconfig系譜を確認後、kaggle-strategyとして元候補を削除し、HYP-20261009-02をexp003へ対応付けた。上位仮説は継続する。
- `make prepare-kaggle-notebooks EXP=exp003_v19_reference_reproduction EXTRA_ARGS='--notebook inference --no-src'`とrescore版でpackageを準備。GPUはL4×4、CPU再採点はGPU/model inputなし、どちらもinternet無効。固定ZIP・設定・metrics・当該sourceだけを明示同梱する。pushは行っていない。

## 実行・再開の手順

### 2026-10-11 実行承認・起動前確認

- ユーザーの「実行してください」により、inferenceと後続の共通再採点を実行する。submissionは行わない。
- 2026-10-11 01:06 UTC確認: CLI認証は利用可能。`uv run kaggle quota --format json`はGPU used 0.00h、remaining 45.00h、total 45.00h、refreshAt `2026-10-17T00:00:00`（APIのtimezone未明示）。
- 起動対象は`NvidiaL4`、GPU有効、TPU/internet無効、当該competition接続。公式[Overview / Upgraded Accelerators](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators)の検索取得本文でquota消費2倍を再確認。ページ本文の直接取得は空、MCP用API tokenは未設定のため、公式検索結果と保存済み公式本文を照合した。
- 残quotaの枯渇はない。完走時間の予測を開始条件にせず、承認済み1構成×129課題を起動する。同時session数の事前取得はCLI未対応のため行わない。
- `make prepare-kaggle-notebooks EXP=exp003_v19_reference_reproduction EXTRA_ARGS='--notebook inference --run-on-push --no-src'`で再生成した。
- 同日01:07 UTC、`make push-kaggle-notebook EXP=exp003_v19_reference_reproduction NOTEBOOK=inference`でcanonical kernelのversion 1作成に成功。metadataをpullし、`make kaggle-logs KERNEL=kentookumura/exp003-v19-reference-reproduction-inference`でlive SSEを確認する。ログ保存先は`artifacts/kaggle_v1/live.log`（Git対象外）。
- pullで`id_no=138101933`、`machine_shape=NvidiaL4`、GPU有効、TPU/internet無効、competition・Dataset・model・固定imageの一致を確認した。metadataの一致と実機確認は区別する。
- 01:09 UTCの補助的なworker status取得は`RUNNING`。最初のlive SSE接続と再接続はどちらもHTTP 500で終了し、実機/compileログはまだ未取得。これだけではNotebook失敗と判断せず、同じkernel/versionへの接続を再試行する。
- 01:11 UTCまでに同じlive SSEへ計3回接続したが、いずれもHTTP 500で終了。実行の重複pushやresource変更は行っていない。ログAPIの問題とNotebook実行失敗を区別し、公式compile・GPU実機・課題結果は未確認として保持する。共通再採点は生成パッチの取得後に実行する。
- 01:13–01:15 UTC、ユーザーの原因確認依頼を受けて切り分けた。worker statusは01:13 UTCにもRUNNING。通常の`logs -f`は再び500。同じ認証・CLIの`logs -f`で完了済みexp001の保存ログは取得できた（`artifacts/kaggle_v1/reference_log_api_check.log`）。認証やCLI全体の不成立より、実行中ログの配信経路またはexp003のsessionに限定される可能性が高い。
- 同じCLIの`kernels_logs_cli(..., follow=True)`へ応答診断だけを追加した読み取りは、60.3秒後にHTTP 500を返した。応答時刻01:15:06 UTC、Content-Typeはtext/html、Viaは1.1 google。取得した本文先頭はKaggleの汎用HTMLで、内部例外の詳細は含まれなかった。約60秒の経過から上流応答待ちのtimeoutを疑うが、根本原因は未特定。Notebookコードの例外だと断定する証拠はない。CLIの実装ではこのHTTPErrorは接続切断向けの自動retry対象外で、そのまま終了する。

### 2026-10-11 15:08 JST warning確認

- ユーザーのwarning確認依頼で`make kaggle-logs`へ再接続したところ、今回の接続ではliveログを取得できた。以前の500の根本原因は未特定のままだが、現在の取得障害は解消。実機・compile・途中件数・ログsnapshot SHAはmetricsのkaggle / live_progressへ保存した。公式compile成功は実行中の解析・skill使用の成立証明とは分ける。
- `Debugger warning: frozen modules`はブレークポイントに関する注意。`AGENT_CONFIG`、`SKILL_TOOLSET`、`EventsCompactionConfig`の`EXPERIMENTAL`はAPIが実験的機能である旨の注意であり、これらの行だけで課題失敗を示さない。
- `ensurepip unavailable` / `pip not available`は公式imageの既知の制約。公式sandboxはpipなしのvenvへfallbackする。現行実装は`prepare_test_environment`でNotebook側pipの`--python`を使って固定依存を別venvへ導入し、各agent/verifierコマンドへ`environment_prefix`で参照先を渡す。pytest plugin preflightが失敗するとcompile前に停止する設計で、今回はその後へ進んでいる。warningだけで依存導入全体が欠落したとは判断しない。ただし全課題のimport元とgold/empty確認は取得後に検証する。
- 依存環境準備中に`sitecustomize`の`wrapt`欠損も出力された。後続の固定wheel導入・preflight・compileは通過しており起動を停止していないが、全課題への影響なしとは未確認。
- `agent timed out`は7.5分の生成上限へ到達した課題で、実際の失敗として扱う。`no working tree modifications`も空パッチを示し、単なる表示上の注意とは扱わない。途中の`fastapi_11355`は3回の継続促進後もパッチなしで`environment_or_execution_error`に分類されているが、この集約名だけから依存不備とは断定しない。終了後に保存trace/resultを確認する。
- 現時点では全体停止・再pushを要する証拠は得ていないため、承認済み条件で実行を継続。警告を消すために設定や公式ZIPを変更しない。最終的な採点成立は全課題のgold/empty監査と共通再採点で確認する。

### 2026-10-11 22:44–22:55 JST version 1終了確認・再開準備

- ユーザーの「完了しました」はNotebook実行終了の連絡として受領した。workerはCOMPLETE。最終ログは`Session boundary: retain remaining tasks for an identical resume`で、Notebook時間上限に備えて課題境界で終了していた。実験全体の完了・採用とは扱わない。
- `make kaggle-logs`で最終ログを取得。通常の全出力downloadをローカルで終了し、`artifacts/download_inference_v1.py`で必要なcheckpoint証拠だけを取得した。APIが429を返したためRetry-After対応を加え、ページ間隔を空けて回収。Kaggle側の実行は停止・変更していない。
- `artifacts/audit_inference_v1.py`で全checkpoint、初回パッチ、source/config、tasks、原ZIP、compile、依存profile preflight、集計を照合。件数・SHA・課題別結果はmetricsのinference_runsと`artifacts/kaggle_v1/result_audit.json`を正とする。失敗と空パッチも保持した。
- その他のエラー5件はいずれも`Agent completed execution without calling submit_patch.`。集約ラベルだけで環境不備とは判断しない。解析担当・共有analysis_plan・専用skillの実行は一部課題で確認できたが、全課題で使用されたわけではない。詳細な動作集計はauditに保存した。
- 最初のprivate Dataset uploadと再開package準備は自動承認審査が拒否。具体的なpayload送信・GPU再実行への承認を確認できない旨だった。ローカルarchiveを準備したうえで確認し、ユーザーから「アップロードと再開を承認する」と明示承認を得た。
- `artifacts/resume_input_v1/checkpoint.zip`を`kentookumura/exp003-v19-inference-v1-checkpoint`へprivate Datasetとして保存。ready、checkpoint階層を確認。全ファイル一致の最初の検査はnested submission.zipの自動展開で失敗した。続く差分検査で他のファイル・全checkpointは一致し、展開された11ファイルも原ZIP内の各本文と一致することを確認した。再開コードが読むtasks・manifest・seal・sessionsへの変更はない。原ZIP自体はNotebookに同梱した固定assetsから再生成する。パッチ・trace・採点ログ・checkpointを保持し、モデル重みやcredentialを追加していない。
- configの変更は再開入力pathとinference Dataset接続だけ。再開pathを除外した元config SHAと正のinference source SHAはversion 1のmanifestに一致。対象check-expとtest-expは通過。元の生成設定、11ファイル、モデル、評価条件は変えない。
- 22:55 JST起動前確認: L4×4、GPU有効、TPU/internet無効、当該competition接続、固定image・モデルを保持。GPU quota remaining 21.49h、used 23.51h、refreshAt `2026-10-17T00:00:00`（APIのtimezone未明示）。公式[Upgraded Accelerators](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators)の消費2倍を再確認。残量を完走時間の予測には使わない。canonical kernelの存在はpullで再確認した。
- `make prepare-kaggle-notebooks ... --run-on-push --no-src`と`make push-kaggle-notebook ... NOTEBOOK=inference`で同じcanonical kernelのversion 2を作成。残り8件の生成後に全129件のgold/emptyを評価する。CPU共通再採点を準備する際は、inference用のruntime.resume_dirをnullへ戻して比較入力を固定する。途中結果と最終比較を混同しない。
- version 2のworker RUNNINGと、pullしたmetadataのL4・internet無効・3 Dataset・competition・model・固定image一致を確認した。起動直後のliveログはまだ空で、実機上のmanifest照合と残り課題の開始はログ確認待ち。push成功やRUNNINGだけで再開処理全体の成功とは判断しない。

初回のinference実行は上記の履歴を参照する。checkpointからの再開は、quota・L4利用条件を確認したうえで、以下のresume入口を使う。生成中のgold/test_patch非露出、各課題の初回attempt、原ZIP一致を保持する。

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python experiments/exp003_v19_reference_reproduction/prepare_resume_notebook.py
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache JUPYTER_DATA_DIR=/tmp/jupyter-data uv run --extra notebook jupytext --to ipynb experiments/exp003_v19_reference_reproduction/exp003_v19_reference_reproduction_resume.py
make prepare-kaggle-notebooks EXP=exp003_v19_reference_reproduction EXTRA_ARGS='--notebook resume --kernel-id kentookumura/exp003-v19-reference-reproduction-inference --title "exp003_v19_reference_reproduction inference" --run-on-push --no-src'
make push-kaggle-notebook EXP=exp003_v19_reference_reproduction NOTEBOOK=resume
```

接続checkpointを更新する場合は、取得・検証済み出力に基づきruntime.kaggle.resumeのmanifest/seal SHAも更新する。元のinference source SHAや生成条件が違うcheckpointを受け入れるために検査を緩めない。

課題境界でNotebook時間上限に対する保存余裕へ達した場合は、残りを未実施のまま正常終了する。これは完走時間の予測ではない。取得したartifactsを入力として接続し、`runtime.resume_dir`にそのディレクトリを設定して再prepareする。source・設定・内容manifestが違えば再開を拒否する。共通再採点の再開入力はartifacts/common_rescoreを指定する。課題途中の強制終了からのoutput回収は保証しない。

両構成のoutput取得後に、リポジトリルートから次を実行する。v19側は取得したinference出力のartifactsディレクトリを指定する。

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python experiments/exp003_v19_reference_reproduction/prepare_comparison_inputs.py \
  --budget-fit-output experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts \
  --v19-output /path/to/v19/artifacts
```

出力先のartifacts/comparison_inputをKaggleのprivate Datasetへ保存し、configのruntime.kaggle.rescore.dataset_sourcesへ接続先を追加する。同じスクリプトに`--kaggle-input-dir`でKaggle上の保存先を渡すと、comparisonの入力先とSHAを固定できる。rescoreを再prepareし、同じ300秒条件のgold/empty確認と2構成×129課題の採点を行う。比較inputが未設定・変化・欠落していれば実行は停止する。

実測値を得るまではCV/LBを記入しない。実際のsubmissionと実験の採否・完了は別途ユーザー判断に従う。

- 最終確認: `uv run python scripts/validate_kaggle_metadata.py --package-dir experiments/exp003_v19_reference_reproduction/kaggle/inference`とrescore版がともにpush-readyを返した。これはpackageの整合確認であり、比較入力の取得・接続やKaggle実行成功を意味しない。記録更新後のstrict validate-exp、strategy、Markdownリンク、git diff --checkも通過した。

### 2026-10-12 CPU input_check起動前確認

- 正のinput_check Notebookを作成し、ローカルreadbackの全sealed file検証成功。check-exp、test-exp、strict validate-expを通過した。生成sourceと正規化configのSHAは元のmanifestに一致する。
- push packageはCPU、GPU/TPU/internet無効、model sourceなし、checkpoint Datasetとcompetition接続、固定image一致を確認。CPUのためGPU quota確認は不要。既存推論kernelを再pushする前に、入力配置と内容だけを確認する。

### 2026-10-12 CPU確認成功・version 3起動前確認

- input_check version 1のログと出力で、設定どおりのresume_dirが存在し、manifest/sealと全sealed fileが一致した。CPU/GPU差やDataset配信の一時的な不整合は可能性にとどまり、version 2の根本原因は未特定。誤ったpathと断定せず、path/source/生成条件を変更せず1回再実行する。
- 2026-10-12T01:34:24.745036+00:00、GPU quota remaining 21.17h、used 23.83h、refreshAt `2026-10-17T00:00:00`（APIのtimezone未明示）。[公式Overview / Upgraded Accelerators](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)で消費2倍・internet無効・competition接続条件を再確認。L4×4、TPU/internet無効、同一modelと3 Dataset・固定imageを保持する。quota枯渇なし、完走時間の予測は行わない。
- canonical inference kernelはpullで存在・id_no・Dataset接続を再確認。Dataset一覧の順序はKaggle側で変わるため、集合として照合し一致した。入力読取りがGPUで成立するまでは再開成功と扱わない。

- 2026-10-12T01:35:45.056383+00:00、inference version 3 push成功。pullしたmetadataで同一kernel、L4、internet無効、3 Dataset、model、competition、固定imageを照合。worker RUNNING、liveログでL4×4（各23034 MiB）・Python 3.12.13・固定依存準備の開始を確認。checkpoint読取り・残り課題の開始はまだ未確認として記録する。

### 2026-10-12 version 3失敗・再開時の入力探索追加

- version 3の最終ログもinitialize_checkpointのFileNotFoundError。元の依存準備後に停止し、新規課題の生成なし。通常入力のresolve_runtime_inputsはmount差を吸収するがresume_dirには適用されていなかった。exp002でCPU/GPUの実際のmount差を記録済みだったが、前回はCPU成功だけで同条件を再実行した。今回のGPU上の実パスは新しい起動前チェックで記録する。
- 元のinference sourceと全10章をbyte単位で保持する自己完結resume Notebookを生成した。prepare_resume_notebook.pyがresume_startup.pyのブロックだけをsetup前へ挿入する。起動時にもこのブロックを除いた本文が固定元sourceと完全一致することを検証する。元のsource/config/model/package/runtime manifest照合は変更しない。
- manifest内容のSHAが固定値に一致するcheckpointをKaggle inputから一意に選び、sealと全ファイルのSHAを検証する。resume_dirだけを実パスへ解決し、元configと配置確認結果を別保存する。欠損・曖昧・破損・推論コード変更は依存導入前に停止する。
- ローカル配置差テストと欠損・破損・改変拒否を含む49テスト、check-exp、Notebook同期を通過。保存済みの全1312ファイル・121初回attemptを元のinitialize_checkpointで復元し、元manifestと内容不変を確認した。これはモデル推論や採点の実行ではない。証拠はartifacts/resume_startup_local_audit.json。
- resumeのpackageは新規kernelを作らず、既存inferenceのcanonical id/titleを明示してversionを追加する。元Notebookの固定source SHAを保つための実行入口追加であり、生成設定・評価条件・課題選択を変えない。

- 2026-10-12T01:57:34.956890+00:00 version 4起動前: L4×4、GPU有効、TPU/internet無効、competition・model・3 Dataset・固定image一致を確認。GPU quota remaining 20.87h、used 24.13h、refreshAt `2026-10-17T00:00:00`（timezone未明示）。[公式Overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)でquota消費2倍と利用条件を再確認。quota枯渇なし、完走時間予測による判断はしない。canonical kernelはpullで存在を確認した。

- 2026-10-12T01:58:44.473373+00:00、version 4 push成功、pull metadataで同一canonical kernelのid_no・L4・TPU/internet無効・3 Dataset・model・competition・固定image一致を確認した。実機の入力探索・checkpoint復元はログ確認中。

- 2026-10-12T02:06:39.315399+00:00、ログ再接続でversion 4の起動前検証PASS。GPUの実際のcheckpointは`/kaggle/input/exp003-v19-inference-v1-checkpoint/checkpoint`。CPUとのmount差を確認し、version 2/3の原因評価を確定。全1312ファイル、manifest/seal、元推論sourceと追加以外の本文が一致。L4×4（各23034 MiB）・Python 3.12.13も実測した。依存準備後の元manifest照合・復元はまだ未確認。起動待ちと起動直後のログAPIは一時的に500だったが、再接続でログを取得した。

### 2026-10-12T05:42:00.412967+00:00 version 4終了確認

- ユーザーの「完了しました」はNotebook終了連絡として受領し、worker COMPLETEと終了ログを確認した。実験全体の採否・完了判断とは扱わない。
- 終了集計・参照解と空パッチ確認はsummary_from_logとmetricsのinference_runsへ記録。全出力のSHAと初回パッチ不変は検証中。
- 出力APIの数値version_label指定は404だったため、CLIと同じ最新完了出力を取得し、元manifest、version 4のsource/起動前検証、最終ログ集計で実行を対応付ける。root補助ファイルは出力一覧に含まれないため必要なartifacts配下だけを取得し、署名付きURLは保存しない。
- CPU比較入力にも既存の入力ディレクトリ解決を適用し、配置差を吸収した後に元のSHA・schema・課題順・パッチ本文を照合する。生成/評価条件は変更なし。check-expと51テスト、Notebook同期を通過した。

### 2026-10-12T05:50:10.965652+00:00 version 4監査・CPU共通再採点の起動前確認

- 全出力監査が通過。元のmanifestと全checkpoint・121件の結果と初回パッチを保持し、残り8件だけが追加された。監査対象数・解決率・参照解/空パッチの集計はmetricsとartifacts/kaggle_v4/result_audit.jsonを正とする。生成時configはartifacts/kaggle_v4/generation_config_local.yamlへローカルsnapshotとして保存し、比較設定変更後も当時の契約照合を再現できるようにした。
- prepare_comparison_inputs.pyで両構成の初回パッチを固定し、モデル・元公式wheel・課題一覧・生成入力のprovenanceを照合。kentookumura/exp003-v19-common-rescore-inputへprivate Datasetとして保存し、ready、isPrivate=true、再取得ZIPのパッチ本文が元ファイルとbyte一致することを確認した。参照解・採点test・credentialは含まない。
- CPUの比較入力にも既存の配置差解決を適用した。sourceを同期し、configのruntime.resume_dirはnull、comparisonの入力先とSHA、rescoreの3 Datasetを固定した。GPU再開時の正規化configとは区別し、元inference source・生成条件は変更しない。
- rescore packageはGPU/TPU/internet無効、machine_shape指定なし、model sourceなし、competitionと3 Dataset、固定imageの一致を確認した。CPUのためGPU quota確認は不要。canonical rescoreの事前pullは403で既存有無を確定できなかったが、この実験では初回rescoreであり、予定したcanonical id/titleを維持する。

- 2026-10-12T05:52:20.402591+00:00、対象実験のstrict validation・check-exp・51テストを通過後、make push-kaggle-notebookのvalidator経由でcanonical rescore version 1を作成した。事前pullの403は新規作成を妨げず、push後pullでid_noを取得できた。metadataのCPU・GPU/TPU/internet無効・competition・3 Dataset・modelなし・固定imageの一致を確認し、workerはRUNNING。実機での比較入力検証と採点の開始はまだ確認していない。
- live SSEはartifacts/rescore_v1/live.logへ保存。source/config・生成物の監査と、推論時解決率はmetricsへ記録済み。共通比較は未確定、submissionと実験の採否・完了判断は実施していない。

- 2026-10-12T05:54:14.777084+00:00、liveログでCPU Notebookのbootstrap復元と固定依存導入を確認。実機で固定wheel・採点依存環境の準備が開始した。比較入力照合と最初の課題評価はまだ確認していない。 課題評価の終了と共通比較の成立は未確認。起動snapshotのSHAと確認範囲はmetricsのcommon_rescore_runsへ保存した。

### 2026-10-12T12:37:17.586744+00:00 CPU共通再採点version 1終了・監査

- ユーザーの「完了しました」は実行終了の連絡として受領。make kaggle-logsで最終集計と全課題終了を確認し、補助worker状態はCOMPLETE。実験の採否・完了判断とは分ける。
- 最終ログはartifacts/rescore_v1/completed.log、取得済み出力は同output/artifacts/common_rescore配下へ保存した。取得スクリプト作成時の自動承認処理は一度タイムアウトし、許可された再試行で成功した。取得は読み取りだけで、Kaggle実行や出力を変更していない。
- artifacts/audit_rescore_v1.pyで3 checkpoint、全初回採点、両構成の元パッチ本文、元ZIP、source/config、比較入力、CPU metadata、bootstrap本文、固定依存のpreflight、最終ログと保存集計を照合した。件数・SHA・課題別得失と実測時間はmetricsとresult_audit.jsonを正とする。モデル再生成や初回以外の選択はない。
- v19の生成時と再採点時で解決判定が変わったのはfastapi_14851だけ。生成時間切れで保存された空パッチを独立に採点すると通過した。空パッチ対照でも成功しており、新しい修正の成功とは解釈しない。全課題分母の契約は保持する。
- 共通採点は両構成の全件終了と参照解の全件成功を満たす。ただし生成条件・生成時の依存環境の差と単回生成という限界は残る。各課題の生成時間合計と比較結果は別に保存し、GPU Notebook全体の経過時間と混同しない。
- 推奨はresult.mdへ記録し、採否・実験完了は未確定のまま保持。代表CV欄は生成時の値を維持し、共通再採点の値は別証拠へ保存する。LB・submission・親の代表値は更新しない。

### 2026-10-12T12:45:02.164219+00:00 参照元Public LBの照合・推奨の修正

- ユーザーの質問を受け、固定参照元の冒頭、作者Discussion、公式の開発課題/非公開課題の説明、親実験の提出別LBを照合した。Webから元提出のスコア表示を直接取得できなかったため、APIで全ソースNotebookを再取得し、作者が記した元提出Version 1のPublic LBとscriptVersionIdを確認した。取得証拠はmetricsのreference_public_score。
- 公開課題での順位と作者v19/当方Budget-FitのPublic LBでの順位は逆だが、対象課題と生成実行が違うため論理的矛盾ではない。exp003自身は未提出。先の採用見送り推奨は範囲が広すぎたため撤回し、「公開課題では改善なし、LBでの採否は保留」へ修正した。過去の推奨は履歴として保持する。

### 2026-10-12 submission version 1 起動前確認

- check-exp、test-exp（55件）、strict validate-exp、実Notebook local smoke、正のsubmit-checkを通過。static validatorのWARNは公式compile/実行/採点をそのvalidator自身では検証しないという範囲の表示。同じ原ZIPの公式compile・モデル実行は保存済みinferenceで確認済み。今回のhidden採点成功はまだ未確認。
- packageを正のconfigから生成し、CPU・GPU/TPU/internet無効・Dataset/model/kernel sourceなし・対象competition・固定image・private設定を確認。CPU処理のためGPU quota確認は不要。同じ3章構成の親submission Notebookを参照した。
- canonical `kentookumura/exp003-v19-reference-reproduction-submission`への事前pullはGetKernel 403。存在は確認できなかったが、新規提出経路として同じcanonical IDでpushする。別slugへの変更は行わない。
- 提出前の一覧を`artifacts/submissions_before_exp003.csv`へ保存。既存refは57041439のみ。最初の一覧取得は無効な`-c`を使用してusageが保存されたため、positional competitionで取得し直し、CSV headerと既存refを確認した。


### 2026-10-12 submission version 1 実行・公式提出

- 12:56 UTC台にcanonical kernel version 1をpushし、pullでid_no 138331644、CPU・private・internet無効・competition・入力sourceなし・固定imageを照合。実行コードは12:57:14 UTCにZIP保存を終了し、後にworker COMPLETEを確認した。
- `artifacts/submission_v1/result_audit.json`で取得ZIPの全byte・11 member SHA・source・config・アップロードNotebook/bootstrap・実行log/manifest一致を確認。Kaggle出力に対するsubmit-checkもPASS。manifest内の時間はパッケージ保存部分だけなので、Notebook全体時間へ転記せずpackaging_elapsed_secondsで記録した。
- debugger frozen-moduleとnbconvert/mistuneのSyntaxWarningはNotebook保存時のもの。ZIP一致・実行終了・出力取得を確認済みで、この処理の失敗を示すものではない。
- `kernels files`の初回取得は空だったが、後続のJSON出力でsubmission.zipを確認。CLIのversion suffixはSDKがAPIへ渡していないため、version照合の根拠は唯一のpush（v1）・その後のpull内容・取得ZIPとする。statusのJSON形式指定は未対応で失敗し、通常のstatusを再取得してCOMPLETEを確認した。
- `make submit-code COMPETITION=gemma-4-developer-agent KERNEL=kentookumura/exp003-v19-reference-reproduction-submission KERNEL_VERSION=1 OUTPUT_FILE=submission.zip MESSAGE='exp003 v19 original 7.5m cpu-v1 7515f0d8'`で送信。応答は「0 submissions remaining today.」。提出前後の一覧差分・message・出力名・日時を照合し、新規ref 57107835だけが作成されたことを確認。再提出は行っていない。
- 提出日時は2026-10-12T13:00:04.143000+00:00（22:00:04 JST）。初回の状態はPENDING、Public/Private LBは未確定。2026-10-12T13:02:28.962537+00:00に記録した。作者の0.17は今回のLBへ転記しない。
- `record-exp`へrefを渡して提出別CVを共通再採点49/129として記録し、その後`record-submission`で履歴を追加。代表CVは生成時48/129のまま。提出別CVの評価条件を明記し、厳密な交差検証とは扱わない。
- 同refだけを監視するnohup processを開始。ログは`artifacts/submission-monitor-57107835.log`、PIDは同名.pidへ保存。監視ログは一時生成物であり、自動でmetricsや採否を変更せず、チャットへの自動通知も設定していない。採点が確定したら同refの値をrecord-exp→record-submissionの順で更新する。

```bash
tail -f experiments/exp003_v19_reference_reproduction/artifacts/submission-monitor-57107835.log
```

- 2026-10-12T13:02:57+00:00、通常のnohup起動は最初のログ作成前にprocessが消えたため、setsidで独立sessionとして起動し直した。PID 23327と子processの継続、ref 57107835のPENDING取得・ログ保存を別コマンドでも確認した。監視開始時刻はこの正常起動を起点とする。


## 2026-10-14 公式提出のタイムアウト確認

- ユーザーの「タイムアウトしました」を受け、ref 57107835のGetSubmissionとListSubmissionsを同じCLI認証のSDKで確認。2026-10-13T23:50:04.938442+00:00に両APIからraw status COMPLETEと「Your submission notebook exceeded the allowed runtime.」を取得した。Public/Private scoreは空。正の記録ではsubmission_status=error、failure_reason=runtime_limit_exceededとし、raw statusも保持する。詳細は`artifacts/submission_v1/terminal_api_20261014.json`。
- 元のCPU ZIP作成Notebookは別途worker COMPLETEを再確認し、ZIP内容の検証も保存済み。今回の失敗は公式submission側であり、ZIP作成Notebookやローカル監視の72時間上限ではない。エラー本文にhidden課題や内部stageの情報はなく、停止した具体的な処理は未特定。
- 旧監視は2026-10-13T15:57:08+00:00までPENDING、2026-10-13T18:18:32+00:00にCOMPLETE・スコア空を取得して終了した。監視開始から最初のterminal観測までは1755.58分。pollingには長い観測間隔があり、この経過時間はqueue等を含む上限で、hidden処理の実行時間ではない。エラー本文を確認できた時刻とは区別する。
- CLI 2.2.4のsubmissions標準出力はerrorDescriptionを含まず、field projectionで追加する試みもUnknown fieldとして拒否された。監視を同じ認証のPython APIへ切り替え、errorDescriptionを保持し、スコアなしCOMPLETEを成功扱いしないよう修正。APIエラーはログへ記録して再試行する。対象回帰テスト24件、check-skillsを通過し、実際のrefを--onceで確認してerror・exit code 3を得た。旧監視ログは履歴として書き換えない。
- 公式Overviewを再確認し、全課題生成の合計12時間にはsandbox準備を含み、パッチ検証を含まないことを確認。公開課題の保存済み生成pipeline合計は約11時間55分であり余裕が小さい。ただし公開評価とhidden採点の実行環境・対象課題は異なり、この値だけで停止箇所や正確な原因を断定しない。
- 同refへrecord-expでerrorとnull LBを保存後、record-submissionで履歴の既存行を更新。代表CV・実験status・採否は変更しない。固定ZIPの完全一致は提出内容の再現であり、作者のPublic LB 0.17を今回再現できたことにはならない。
