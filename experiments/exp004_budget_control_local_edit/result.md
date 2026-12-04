# exp004_budget_control_local_edit 結果

## 仮説

当初の問いは、探索制限・局所編集・修正済みの呼び出し形式をまとめた構成が、同じモデル・生成予算のexp001構成より公開開発課題の解決数を増やせるか。現在は課題時間だけを短縮した際の生成時間と解決数を検証しており、exp001とは時間予算が異なる。契約は[requirements.md](requirements.md)。

## 実行証拠

## 2026-11-02: 7分設定の公式採点も時間制限超過

提出ref `57825080`の詳細APIと一覧APIで、時間制限超過を確認した。APIの生statusはCOMPLETEだがエラー本文があり、Public/Private LBは空欄のため、採点成功ではなく`runtime_limit_exceeded`と記録する。提出ファイルを再取得し、評価済み7分ZIPとバイト単位・SHAの完全一致を確認した。コピー用CPU Notebookは提出前に正常終了済み。今回のversion指定status APIは404で、この404を採点失敗の原因とは扱わない。

公開終了128課題では7分上限が働き、agent実行時間の最大は420.096秒、421秒を超えた課題は0、7分のsession timeout記録は50件だった。生成処理合計は11時間36分54秒で、12時間との差は約23分6秒。この合計には各課題のsandbox準備を含むが、中断した1課題と共通session準備は含まない。別計測のパッチ採点31分25秒を、公式agent時間予算へ加算して原因と断定しない。

7分への変更が未反映だったという証拠はない。今回確認できたのは、評価済みの7分構成でも公式評価を時間内に完走できなかったこと。hidden課題数・各課題の所要時間・停止位置が得られず、総時間の積み上がりとparser等の停止を区別できない。公開実測からhiddenの原因や必要な次の分数を確定しない。

構造化された証拠は`metrics.json.evidence.official_submission_v3.terminal_observation`と同`public_timing_readout`、提出別状態は`metrics.json.submissions["57825080"]`。実験status・代表CV・公開43/129・過去提出を保持した。次はこの結果を踏まえて時間予算を再変更するかのユーザー判断。モデル・thinking・生成上限・7分設定の変更、再実行・再提出・定期監視は行っていない。

## 2026-10-31: 7分設定の評価済みZIPを公式提出

ユーザーの明示依頼に従い、inference version 15で評価済みの7分ZIPを、CPU・offlineの提出Notebook version 3から1回提出した。refは`57825080`、提出直後は`pending`だった。その後[時間制限超過](#2026-11-02-7分設定の公式採点も時間制限超過)を確認し、LBは未取得。今回の公開検証値は43/129で、提出別記録へ保存し、代表CV・旧提出・実験status・採否は保持した。

Kaggle出力は評価済みZIPとバイト単位で一致し、全8ファイル、Notebook全セル、metadata、source/configのSHAを照合した。169テスト、ZIP静的検証、ローカルNotebook実行が通過し、評価時の公式compile成功も確認済み。モデル生成や公開課題の再評価は行っていない。Notebookの処理はZIPの照合とコピーだけである。

7分設定の公開評価は128課題終了・初回中断1を含む。終了課題の生成時間からhidden評価が12時間以内に完走すると確定はできず、今回も[公式採点の時間制限超過](#2026-11-02-7分設定の公式採点も時間制限超過)となった。定期監視は設定していない。

実行・ZIP証拠は`metrics.json.evidence.submission_package_v3`、提出別値は`metrics.json.submissions["57825080"]`、提出前後の照合は[提出番号の特定](artifacts/submission_v3/submission_identity.json)を参照。公式結果は[時間制限超過](#2026-11-02-7分設定の公式採点も時間制限超過)を参照。採否・実験完了は未判断。

最新の[7分設定の再開終了と全体集計](#2026-10-31-7分設定の再開終了と全体集計)は43/129解決。version 15は正常終了し、128課題終了・初回中断1・未開始0となった。保存済み8分設定は42/129、既存exp001は54/129。生成時間と解決数の観測差、条件差、未測定の範囲を同節に記録した。実行状態の正は`metrics.json`、進捗は[現在の作業](SESSION_NOTES.md#現在の作業)を参照する。実験の採否・完了は未判断。

7分設定の親となる[文字列形式への修正とローカル検証](#2026-10-22-文字列形式への修正とローカル検証)は、4課題の独立診断とversion 12・13の全課題attemptで確認した。最新の提出は[7分設定の公式提出](#2026-10-31-7分設定の評価済みzipを公式提出)。8分設定の提出結果は[公式採点のタイムアウト](#2026-10-25-公式採点のタイムアウト)、旧構成の提出結果は[公式採点の失敗](#2026-10-22-公式採点の失敗)、旧構成の公開課題比較は[既存exp001との全129課題比較](#2026-10-22-既存exp001との全129課題比較)を参照。以下の箇条書きと過去versionの起動・途中確認は旧構成の履歴であり、7分設定の性能ではない。

- 比較対象: exp001構成の保存済み結果と、固定操作・局所編集・修正済み呼び出し形式を持つ現行構成。対照の条件・対象対応を照合し、追加生成は行わない。
- ローカル検証: `metrics.json.evidence.implementation`と[コマンドログ](SESSION_NOTES.md#コマンドログ)を参照。
- ZIP: `artifacts/packages/budget_fit/submission.zip`と`artifacts/packages/budget_control_local_edit/submission.zip`。ファイル別SHAは`artifacts/packages/manifests.json`、移植差分は`artifacts/packages/editor_port.diff`。
- Kaggle実行package: `kaggle/control/`と`kaggle/inference/`。正の設定とbootstrap・sourceの一致を検証する。
- 評価の実施範囲: ローカル検証に加え、Kaggleで両ZIPの公式compile、モデル生成、実際のskill実行、公開採点、保存・SHA照合を確認した。既存exp001との全129課題比較は完了し、採点設定を揃えた保存結果を使用した。生成環境とparserの条件差は残り、変更の因果的な効果は分離できない。公式hidden評価は未処理例外で採点失敗し、LBは未取得。
- Kaggle起動: 2条件のversion 1は元wheelの接続不備でモデル生成前に停止した。exp003と同じ保存済みv29 wheelhouseへ接続を修復し、version 2を起動した。pullしたNotebookの全セル本文はpushしたpackageと一致し、L4・internet無効・private・コンペ接続を確認した。詳細と観測時刻は`metrics.json.evidence.execution_runs`、経緯は[セッションノート](SESSION_NOTES.md#2026-10-14-version-1の起動失敗と接続修復)を参照する。起動失敗を性能の結果として扱わない。

## 2026-10-31: 7分設定の再開終了と全体集計

Kaggle version 15はCOMPLETE。再開した4課題のうち`rich_3006`と`rich_3063`が解決、`rich_3064`が時間切れ、`rich_3061`が未解決となった。version 14の終了済み124課題は結果が完全一致し、`rich_3067`の中断した初回attemptも保持された。全体は43解決・50時間切れ・28未解決・7空パッチ・1中断。未開始課題は0で、中断を分母に含め43/129（33.33%）とする。129課題すべてが正常終了したという意味ではない。

| 保存済み構成 | 解決数 | 解決率 | 終了128課題の生成時間 |
| --- | ---: | ---: | ---: |
| exp004・今回の7分設定 | 43/129 | 33.33% | 11時間36分54秒 |
| exp004・旧8分設定 | 42/129 | 32.56% | 12時間21分50秒 |
| exp001・8分設定 | 54/129 | 41.86% | 今回の時間比較対象外 |

生成処理合計は41,814.47秒で、sandbox準備を含みパッチ検証1,885.47秒（31分25秒）を除く。旧8分設定からの観測差は約44分56秒の短縮。両方で終了した同じ127課題に限定しても、44,326.44秒から41,610.67秒へ約45分16秒短縮した。ただし中断1課題の生成時間とセッション共通の起動準備は含まず、全129課題を通した単一実行・hidden採点での12時間内終了は確認できていない。version 15のセッション初期化から結果保存までは約39分26秒で、queue・Notebook exportを含むNotebook全体の実行時間ではない。

旧8分設定に対して9件が新たに解決し、8件が解決しなくなった。解決数は1件増えたが、各設定1回の生成であり、samplingの変動と中断課題の違いもあるため、精度改善の因果効果とは判断しない。exp001に対しては6件の獲得・17件の喪失で11件少ない。採点条件とparserは一致するが、生成時のテスト環境・記録・実行セッション・課題時間8分対7分が異なることを[全129課題の比較](artifacts/comparison_exp001_full129_v8/comparison.json)へ明記した。対照の追加生成は行っていない。

全1,840 checkpointファイルのSHA、128課題のtrace再集計、96 JUnit XMLを照合した。再開セッションは106要求・106応答、parser入力98・出力98で未対応要求とparser停止はなかった。課題時間7分、thinking・生成上限、agent全8ファイルはversion 14と同一。モデルが出す引数エラーは別の挙動で、再開4課題にも実行前引数エラー3件がある。これをゼロにする追加変更は行わず、既存契約どおり結果に含める。

評価済みZIPをversion 15指定で取得し、全8ファイルが実行manifestと一致した。公式compileとローカルのagent ZIP静的検証も通過。ただし現在の提出Notebookのconfigは旧8分ZIPを固定しており、今回の調査では切り替え・提出を行っていない。7分構成の公式時間内終了を確認する次の検証は公式採点となるが、提出・採否・実験完了はユーザー判断とする。公開での時間短縮は観測済み、exp001を上回る改善とhidden完走は未確認という結論である。

数値・実行証拠は`metrics.json.evidence.generation_revisions.v8`と`execution_runs.inference_v15_full_generation_v8_resume`。詳細は[最終集計](artifacts/v15_final_readout.json)、[全checkpoint照合](artifacts/kaggle_inference_v15/download_full_audit.json)、[評価済みZIPの照合](artifacts/kaggle_inference_v15/agent_zip_audit.json)。

## 2026-10-31: 未開始4課題をversion 15で再開

以下は起動時の履歴。現在は[再開終了と全体集計](#2026-10-31-7分設定の再開終了と全体集計)を確認済み。

ユーザーはversion 14の結果・ログ1,812ファイルを同じアカウントの非公開Datasetへ送信することを「アップロードして4課題を再開する」と明示承認した。`kentookumura/gemma4-exp004-resume-v14/1`のprivate、全1,812ファイルの名前・サイズ、manifestとchecksum一覧のSHAを照合した。ローカル復元でも全初回結果が一致し、終了124・中断1・未開始4となることを確認した。

version 14から変更したのは再開入力とその接続だけで、source・agent全8ファイル、7分設定・thinking・生成上限などは完全一致。169テスト、check-exp、validate-expが通過した。最初のpushコマンドは同梱metricsの古さをvalidatorが検出してAPI送信前に停止したため、最新記録でpackageを再生成した。その後のAPI送信1回でversion 15のpush成功を確認し、pullした全セルとGPU・offline・モデル等のmetadataを照合した。

今回の新規生成は`rich_3006`、`rich_3064`、`rich_3063`、`rich_3061`だけ。中断した`rich_3067`は初回のまま保持する。10:08 JST時点のAPI状態はQUEUED。初回ログAPIは500で、同じkernelへの再接続でも実行stdoutはまだなかった。課題生成の開始・終了と実機GPUは未確認で、進捗は[現在の作業](SESSION_NOTES.md#現在の作業)を参照。公式提出・対照生成・独自セッション上限・定期監視は追加していない。

構造化証拠は`metrics.json.evidence.execution_runs.inference_v15_full_generation_v8_resume`、[入力Datasetの照合](artifacts/deployment/full_generation_v8_resume_v14/dataset_verification.json)、[配置の照合](artifacts/deployment/full_generation_v8_resume_v14/launch.json)。

## 2026-10-31: 未開始4課題の再開準備とアップロード承認待ち

この節は承認待ちだった時点の履歴。ユーザーの明示承認後に[version 15を起動](#2026-10-31-未開始4課題をversion-15で再開)しており、承認待ちは解消している。

ユーザーは7分・他の設定を維持した未開始4課題のKaggle再開を明示依頼した。version 14から取得した1,812ファイルを圧縮したZIP（7,678,338 bytes）と全ファイルSHA一覧を作成し、復元後の終了124・中断1・未開始4を確認した。旧初回の結果はすべて一致し、実行sourceとagent全8ファイルもversion 14と一致する。configの差分は再開入力・入力接続のみ。169テスト、check-exp、validate-exp、準備済みNotebookの設定・資源照合が通過した。

同じアカウントの非公開Dataset `kentookumura/gemma4-exp004-resume-v14`への`datasets create`は実行前に自動承認審査で拒否された。理由は、4課題再開は承認されているが、実験結果・ログを含む今回のpayloadと新しい宛先への明示承認が確認できないこと。アップロード・新規GPU実行は未実施であり、既存の停止状態とスコアは保持する。承認後にDatasetのprivate・固定version・ファイル一覧・SHAを照合し、quota確認、push、実機での旧結果保持確認へ進む。別経路による送信で拒否を回避しない。

構造化証拠は`metrics.json.evidence.resume_preparation_v14`、[復元検証](artifacts/deployment/full_generation_v8_resume_v14/restore_preflight.json)、[Notebook準備](artifacts/deployment/full_generation_v8_resume_v14/package_preflight.json)。

## 2026-10-31: 7分設定のversion 14が途中停止

KaggleはCANCEL_ACKNOWLEDGED。ユーザーのタイムアウト報告と、125件目の開始がセッション初期化から11時間59分32秒だったことから、Notebook全体の12時間上限による停止と整合する。APIのfailure_messageは空で、platformが返す詳細理由と正確な終了時刻は未取得である。

終了124課題の内訳は解決41・時間切れ49・未解決27・空パッチ7。`rich_3067`は初回開始後に中断し、`rich_3006`、`rich_3064`、`rich_3063`、`rich_3061`の4課題は未開始。保存summaryのunattempted 5は125件目開始前のスナップショットであり、開始マーカーを含めた再構成で中断1・未開始4と判定した。全129課題の最終スコアとして確定せず、代表CVと過去提出は保持する。

| 実測範囲 | 時間 |
| --- | ---: |
| 終了124課題の生成処理（sandbox準備を含む） | 11時間12分36秒 |
| 同課題のパッチ検証 | 31分19秒 |
| セッション初期化から最初の課題開始まで | 14分16秒 |
| 課題間の保存など、上記との差分 | 1分21秒 |
| 125件目開始までの合計 | 11時間59分32秒 |

課題時間7分・thinking 4,096・生成上限8,192などの設定は配置時manifestと一致し、agentの実測最大は420.10秒だった。したがって7分への変更が反映されていなかった事象ではない。独自のセッション停止上限も無効のまま。モデルサーバーは10月31日09:42:27 JSTまで応答し、取得ログにparser停止・共有サーバー異常の記録はない。ただし中断課題の生の呼び出し記録全体は未監査である。

通常の開発Notebookではパッチ検証や起動準備も経過時間に含まれる。一方、[公式Overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)の12時間予算はsandbox準備を含む全課題のパッチ生成を対象とし、パッチ検証を除く。このNotebook停止だけで、7分設定が公式採点の生成予算を超えたとは判断しない。今回の生成時間も終了124課題だけの値であり、全129課題・hiddenでの時間内終了は未確認である。

version 14のsource・agent SHAと保存結果を照合し、checkpointをローカルへ保全した。次は終了済み124課題と中断した初回を保持し、未開始4課題だけを同じ7分・同じ生成条件で継続する。生成設定・コードの追加変更や全件の再生成は必要ない。再開用入力の配置と復元確認は未実施であり、今回の調査では再push・公式提出を行っていない。

正の証拠は`metrics.json.evidence.execution_runs.inference_v14_full_generation_v8_seven_minutes`、[停止時の集計](artifacts/kaggle_inference_v14/status_readout.json)、[checkpointの取得・照合](artifacts/kaggle_inference_v14/download_full_audit.json)。調査コードは[inspect_v14_timeout.py](../../studies/exp004_execution/inspect_v14_timeout.py)、[fetch_v14_checkpoint.py](../../studies/exp004_execution/fetch_v14_checkpoint.py)。

## 2026-10-25: 課題ごとの時間予算と生成量の見直し案

現在の決定は[2026-10-30承認の7分だけへの変更](requirements.md#2026-10-30承認-課題時間だけ7分へ変更して全129課題を実行)を正とする。以下はそれまでの検討履歴であり、5分・6分・生成量変更の案を今回の実行へ適用しない。

2026-10-30追加追記: ユーザーの「thinking上限や1回の生成上限も変更すると他の実験との比較が難しくならないか」を受け、時間上限と生成量を同時変更する推奨も撤回する。両方を変更すると、解決数・時間の差が打ち切りの早期化とモデルの生成挙動のどちらによるかを分離できない。次の検証候補は課題時間だけの変更とし、thinking 4,096 token、1応答8,192 token、コマンド240秒、その他の現行条件を固定する。6分は候補値であり未承認。保存済みexp004の8分結果に対する予算変更の影響と、公式時間内に生成できるかを確認する目的とする。時間だけを変えても8分設定のexp001とは同一予算ではなく、新結果を探索制御・局所編集だけの効果として解釈しない。元の同一予算での公開比較を保持し、新結果には時間条件差を明記する。thinking・生成上限の変更が必要になった場合は独立した比較として検討し、対照の再生成は自動で追加しない。以下は提案の履歴であり、設定・契約・実行承認は変更していない。

2026-10-30追記: ユーザーの「5分以内に設定するのはまずくないか」を受け、5分を第一候補として推奨した判断を撤回する。全129課題が上限まで動く最悪条件を重く見すぎていた。5分以内に終了したのは成功31・未解決18の49件で、5分超79件には成功11・未解決68が含まれる。多数が5分を超えたことだけで5分案が不適切とは断定できないが、現行成功42件のうち11件へ影響する可能性を許容してよい根拠はない。6分では成功36件を含む61件が終了し、保存時間を6分で切り詰めた参考合計は約10時間34分である。6分と生成量抑制を組み合わせる案を次の検証候補とするが、新設定の実測・途中パッチの再採点・hidden完走の保証はなく、採用は未決定。以下の5分案は当時の提案として残し、現行の確定方針にはしない。設定・契約・提出物は変更していない。

ユーザーの「exp004の構成を維持しつつ、12時間以内に収まるように課題ごとの時間予算・生成量をどう見直せばよいか」に対し、保存済み128結果・128traceと再開11課題の生ログを再集計した。推奨案は、課題上限8分を5分、1応答の最大生成8,192 tokenを4,096、thinking上限4,096 tokenを2,048、agentが実行する1コマンドの上限240秒を60秒とする。モデル、temperature、top_p、単一skill、探索制御、局所編集、単一文字列の呼び出し形式、28操作・80turn・探索終了12/20操作は維持する。これは未承認・未実装の案であり、設定や契約を変更したものではない。

公開129課題を全件上限まで動かした場合、5分ではagent処理が10時間45分となり、12時間から準備などへ75分を残せる。5分30秒では11時間49分30秒で余裕が10分30秒しかなく、6分では12時間54分となる。hidden課題数・sandbox準備時間は不明であり、この公開件数による計算だけで公式12時間内の終了を保証しない。

過去の128終了課題について、実測agent時間を各上限で切り詰めて準備などの実測142.21秒を足すと、5分で約9時間20分、6分で約10時間34分となる。これは計算上の参考値で、設定変更後の再生成時間の予測や実測ではない。中断課題・共通準備時間も含まない。成功42件のうち、5分以内に終了したのは31件、6分以内は36件だった。5分までに最初のソース変更があった成功例は39件だが、その時点のパッチが正しかったかは再採点していない。したがって「5分化で11件を失う」「39件を維持する」のどちらも断定しない。

token数が記録された応答3,063件の中央値は149、90%点は783 tokenだった。4,096超は49件、成功課題内では933応答中1件である。4,096を超えた部分は合計生成tokenの約1.4%にすぎず、最大生成量を半分にしても処理時間が半減するわけではない。thinkingの短縮は長い思考への抑制策で、成功率と実時間への効果は未測定。再開11課題の実要求で現在のthinking上限の伝達を確認しており、変更後も要求値・応答を照合する。tool callを含む出力全体を2,048以下へ急に縮める案は、編集内容の途中切断を増やすおそれから初回案にしない。

記録されたagent内の対象テスト32回は最大約1.67秒であり、60秒化による公開実測の短縮効果は見込んでいない。5分の大半を単一コマンドが消費することを防ぐ設定である。公式パッチ検証の300秒は変更しない。公式の12時間はsandbox準備を含む全課題の生成時間で、パッチ検証時間を除くためである（[公式Overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)）。

実装する場合はeval_config、sampling、controllerのコマンド上限、実際に使用するcandidate promptとskill内の時間説明を一致させる。公開全129課題を候補1構成で検証し、生成処理の合計、解決数、時間切れ、生成上限による途中切断、parserの停止を確認する。対照は保存済みexp001と現行exp004を使う。独自の開発セッション上限は追加しない。証拠は`metrics.json.evidence.budget_options_after_submission_v2`と[集計JSON](artifacts/submission_v2/public_budget_options_v7.json)、再集計コードは[analyze_time_budget_v7.py](../../studies/exp004_execution/analyze_time_budget_v7.py)。

## 2026-10-30: 7分設定の実装と全129課題実行準備

ユーザー指定に従い、候補の時間上限だけを7分へ変更した。基準agentの8分設定と固定SHAを保持し、`candidate.evaluation.max_time_minutes`の上書きを実行時EvalConfig・候補ZIP・計時記録へ共通に反映する。promptとskillの時間説明も揃えた。固定済みの評価環境関数は変更せず、環境監査のSHAを維持している。

旧ZIPとの全8ファイル比較で差分はeval_configと2つの時間説明だけだった。sampling、controller、editor、policyは完全一致し、その他の設定も新しいrevision・出力先と旧再開入力の除去を除いて一致する。169テスト、check-exp、validate-expが通過。証拠は`metrics.json.evidence.time_budget_revision_v8`と[差分監査](artifacts/deployment/full_generation_v8/time_only_audit.json)。

候補1構成・全129課題を新規の初回attemptとして実行する。保存済みexp004・exp001との比較では課題時間の差と推論の変動を明記する。実測生成時間と解決数は実行後に判定し、12時間内のhidden完走を事前に保証しない。配置・起動の状態は[現在の作業](SESSION_NOTES.md#現在の作業)を参照する。

Kaggle inference version 14のpush成功を本文で確認し、pullした全セルと資源metadataを照合した。Datasetはpullでversion番号が省略され並び順も変わるためowner/slugの集合を照合し、内容SHAは生成前の既存検査で確認する。起動ログで実機L4×4、課題7分・他の予算とsamplingの維持を確認。実行証拠は`metrics.json.evidence.execution_runs.inference_v14_full_generation_v8_seven_minutes`、[配置記録](artifacts/deployment/full_generation_v8/launch.json)、[起動記録](artifacts/deployment/full_generation_v8/progress.json)。公開結果・代表CV・旧提出は更新せず、今回の全課題終了と性能はまだ未確認である。

## 2026-10-25: 公式採点のタイムアウト

提出ref `57599247`は、APIの詳細取得・一覧の両方で`exceeded the allowed runtime`を確認した。APIの状態自体は`COMPLETE`だが、エラー本文がありPublic/Private LBとも空欄のため、提出別記録は`runtime_limit_exceeded`とする。前回ref `57503648`の未処理例外とは異なる失敗理由である。

提出ファイルを再取得し、評価済みZIPとSHAが一致した。提出前のCPU Notebookは正常終了し、ZIP保存処理は約0.065秒だった（Notebook全体の実行時間ではない）。今回の失敗メッセージは公式再実行の時間制限超過を示すが、hidden課題数・最終処理・parserの進行状態・実行時間はAPIにない。固定versionのsession状態の再取得は404で、通常実行の成功は提出前の保存証拠を参照する。parser停止が再発したとは断定しない。

保存済み公開128課題の時間を再集計したところ、agent実行が44,368.16秒、sandbox準備などを含む生成処理が44,510.37秒（約12時間22分）だった。課題パッチの検証1,274.11秒はこの生成時間に含まない。初回中断1課題とセッション共通の準備時間も集計外である。8分の課題別タイムアウトは42件あった。[公式Overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)の全課題の生成予算は、sandbox準備を含みパッチ検証を除く12時間であり、終了した公開128課題だけでも上回る。

したがって、分割実行で結果を揃えたことは公式の合計予算内での成立を確認したことにはならない。提出前にこの合計を照合していなかった点は検証の不足だった。hiddenでの直接の停止箇所は不明だが、時間予算の見直しには公開実測に基づく根拠がある。次は課題ごとの時間予算・生成量を見直す方針を検討する。独自の開発セッション上限を追加する話とは区別し、設定変更・再生成・再提出は行っていない。

証拠は[失敗詳細](artifacts/submission_v2/scoring_timeout_57599247.json)、[公開時間の再集計](artifacts/submission_v2/public_timing_for_timeout.json)、`metrics.json.evidence.official_submission_v2`。最初の状態確認から失敗確認までの約1,193分は待ち時間と未監視期間を含む上限値であり、hidden実行時間ではない。実験status・代表CV・旧提出は保持し、採否・実験完了は未判断である。

## 2026-10-24: 提出準備とCPU同時実行上限

「提出してください」の承認に従い、version 13の評価済みZIPを取得して全8ファイルと公式compile成功を照合した。165テスト、静的検証、ローカルNotebook実行は通過し、提出用packageも検証済み。推論sourceとagentは変更していない。

CPU提出Notebookのpushは`Maximum batch CPU session count of 5 reached.`で拒否された。この時点でexp005のteacher worker 001〜005はすべてRUNNINGで、公式submissionは未実行だった。既存セッションを停止せず、GPU枠を使うかCPUの空きを待つかをユーザーへ確認した。正の証拠は`metrics.json.evidence.submission_v2_preparation`、[APIの状態](artifacts/submission_v2/cpu_capacity.json)、[push応答](artifacts/submission_v2/push.log)。

ユーザーは「CPU枠が空くまで待つ」を選択したため、当初は10分ごとの自動確認を設定した。その後「定期監視はしなくていいです」と指示され、2026-10-24 14:03 JSTに自動確認を削除した。10月25日の「枠が空きました」で再開し、[公式提出](#2026-10-25-文字列形式agentの公式提出)へ進んだ。GPUへの変更・他実験の停止・定期監視の再設定は行っていない。

## 2026-10-25: 文字列形式agentの公式提出

ユーザーの「提出してください」と、CPU枠回復後の「枠が空きました」に基づき、inference version 13で評価済みのagent ZIPを、CPU提出Notebook version 2から1回提出した。提出refは`57599247`、提出直後の採点状態は`pending`だった。その後[時間制限超過](#2026-10-25-公式採点のタイムアウト)を確認し、LBは未取得。定期監視はユーザーの指示に従い停止したままとする。

全8ファイルが評価manifestと一致し、保存済みの公式compile成功を確認した。公開入力なし・未知IDの入力差し替えを含む165テスト、Notebookのローカル実行、ZIP静的検証が通過。KaggleのCPU・offline実行も終了し、pullした全セルとmetadata、出力ZIPの完全一致、source/configのSHAを照合した。モデル生成・公開課題の再評価は行っていない。

この提出に対応する公開検証値は42/129。代表CVの旧値と前回の失敗提出refは保持し、今回の値は`metrics.json.submissions["57599247"]`へ記録した。ZIP、kernel version、実行証拠は`metrics.json.evidence.submission_package_v2`、提出の特定は[提出前後の照合記録](artifacts/submission_v2/submission_identity.json)を参照。採否・実験完了は未判断である。

## 2026-10-24: 文字列形式の実行終了と全129課題比較

version 13はKaggleで`COMPLETE`。再開した11課題は6解決・未解決3・時間切れ2で、全11課題に結果が保存された。前回の117結果は完全一致し、`rich_3052`は初回中断のまま保持された。未開始は0件である。全体は42解決・未解決42・時間切れ42・空パッチ1・操作予算枯渇1・中断1。中断を除外せず、分母129で32.56%と集計した。

| 公開129課題の比較 | 解決数 | 解決率 |
| --- | ---: | ---: |
| 保存済みexp001 | 54/129 | 41.86% |
| 現在の文字列形式のexp004 | 42/129 | 32.56% |
| 差 | -12 | -9.30ポイント |

exp004だけが解決した課題は7件、exp001だけが解決した課題は19件。内訳はFastAPIが29→18、Richが14→13、Requestsが10→10、HTTPXが1→1である。今回の公開評価では改善せず、12件下回った。この結果を性能改善の根拠として採用することは推奨しない。ただし、以下の生成環境差と推論の変動があり、個々の探索制御・編集・呼び出し形式の効果を分離した結論ではない。

- 比較対象は元のexp001の保存パッチを共通環境で採点した129件で、対照の再生成は行っていない。採点の依存パッケージ・修復処理・300秒上限、課題・モデル・sampling・生成予算・GPU・公式package版の一致を確認した。今回は両者とも公式parserを使用し、exp004の停止対策パッチは無効だった。
- exp001の生成時は依存関係・証明書の修復前、exp004は修復後の環境である。保存パッチの再採点では生成時のテスト応答は揃わない。生ログ記録、複数session、実行日、CPUでの再採点とGPU Notebook内採点の資源差も残る。
- 再開11課題の生ログではAPI要求286件に応答286件、parser入力261件に出力261件が対応し、parser処理の最大は0.000673秒。parser停止と共有サーバーの異常は観測しなかった。全体の終了128課題では実行前引数エラー61件（今回6件）が残り、ソース編集へ到達した課題は93件（今回9件）。形式エラーを実装不備と混同して再生成しない。
- 全1,826件のcheckpoint対象ファイルと今回の生ログ4ファイルのSHAを検証し、128結果の操作記録再集計・94件のJUnit XMLを照合した。全129課題の初回開始記録と、再開前manifest・117結果・中断記録の保持を確認した。session開始から終了までは約76分24秒で、独自セッション上限は未設定。Notebook全体のAPI上の実行時間は未取得である。

正の数値は`metrics.json.evidence.generation_revisions.v7`、実行証拠は`metrics.json.evidence.execution_runs.inference_v13_full_generation_v7_resume`。詳細は[最終監査](artifacts/v13_final_readout.json)、[比較結果](artifacts/comparison_exp001_full129_v7/comparison.json)、[課題別比較](artifacts/comparison_exp001_full129_v7/paired_results.csv)。代表CV欄の旧構成46/129、過去診断、提出失敗の記録は保持し、新結果と混同しない。新形式の公式採点・実験の採否・完了は未判断である。

## 2026-10-24: version 13で未開始課題を継続

ユーザーの「アップロードして11課題を再開する」の承認に従い、再開用の非公開Dataset version 1を作成し、version 13を同じKaggle kernelへ送信した。全ファイルの名前・サイズと個別取得したmanifest・SHA一覧が一致し、配置後の全セルとmetadataも一致。Kaggle側の一括downloadは404だったため、全ファイルのSHAは既存Notebookの生成前検査で照合した。送信時はQUEUEDで生成未確認だったが、その後の[終了結果](#2026-10-24-文字列形式の実行終了と全129課題比較)で復元と継続を確認した。

新しい生成対象は未開始11課題だけで、最初は`rich_3278`。version 12の117結果と`rich_3052`の中断記録を保持し、分母は129とする。source・agent・生成条件・採点条件は同一で、独自セッション上限は未設定。証拠は`metrics.json.evidence.execution_runs.inference_v13_full_generation_v7_resume`と[起動記録](artifacts/deployment/full_generation_v7_resume_v12/launch.json)。旧CV・診断・提出結果は変更せず、実験の採否・完了は未判断。

## 2026-10-24: quota回復後の再開準備

保存された1,724ファイルを取得し、全1,711件のcheckpoint対象ファイルのSHAと、終了済み117課題の結果の一致を確認した。`rich_3052`には結果がなく、初回中断として保持する。[復元検証](artifacts/deployment/full_generation_v7_resume_v12/restore_preflight.json)でも117終了・1中断・11未開始と全初回記録が一致した。実行sourceとagentはversion 12と同一で、変更は再開入力への接続設定だけ。次の課題は`rich_3278`、独自セッション上限は未設定である。

再開用ZIPは約7.6MBで、専用の非公開Dataset`kentookumura/gemma4-exp004-resume-v12`へ配置する予定。ファイル別SHA一覧を実行packageへ含め、Kaggleでもモデル生成前に全ファイルを検査する。再開設定での165テスト、静的検査、厳格設定検査、package・metadata検証は通過した。

この準備時点ではアップロードを自動承認審査が実行前に拒否した。理由は、具体的な実験ログ・生成物と保存先への明示承認がないこと。ユーザーへ内容・容量・宛先を提示した後、明示承認を受けて[version 13の起動](#2026-10-24-version-13で未開始課題を継続)へ進んだ。元の部分結果・旧CV・診断・提出記録は変更していない。

## 2026-10-23: version 12の途中停止

Kaggleの状態は`CANCEL_ACKNOWLEDGED`。最新ログとversion 12を指定して取得した集計結果は一致し、117課題が終了、36課題が解決した。終了済み課題の残りは時間切れ40件、未解決39件、空パッチ1件、操作予算枯渇1件。118課題目の`rich_3052`には開始記録があり、結果は保存されていない。その後の11課題は未開始である。集計ファイルでは中断前の更新のため12件とも`unattempted`だが、開始記録を踏まえた実際の状態は「1件中断・11件未開始」と区別する。

開始時のsession名は10月22日15:37:47 JST、最後の課題開始は10月23日03:35:34 JSTで、約11時間58分が経過していた。GPU使用量は起動前37.90hから61.90hへ24h分増え、L4の消費倍率2倍とNotebookの12時間上限に整合する。時間上限による停止が有力だが、APIの`failure_message`は空であり、停止理由と正確な終了時刻は未確定。独自のセッション上限と課題開始締切は保存runtimeでも未設定だった。現在のquotaは0.00h、APIのrefreshAtは`2026-10-24T00:00:00`でtimezoneは返されていない。

取得したログに共有モデルサーバー無応答・Tracebackの記録はない。正常終了・生成例外・サーバー障害・生ログの最終SHA一覧の各ファイルは404だったため、最終入力を使ったparser検証は未実施。今回の停止をparser再発と断定しない。終了117課題では84課題がソース本文編集へ到達し、実行前引数エラー55件を観測した。

実行manifestのsource・agent全ファイル・129課題の選択を起動記録と照合した。証拠は[状態の取得・照合結果](artifacts/kaggle_inference_v12/status_readout.json)、正の数値は`metrics.json.evidence.execution_runs.inference_v12_full_generation_v7_text_request`。今回取得したのはmanifest・集計結果・一部の開始記録・session記録であり、再開前にはcheckpoint全体の取得とSHA検証が必要。中断課題を未開始として自動再試行しない。部分結果を全129課題の確定成績や代表CVへ反映せず、旧結果・診断・提出記録を保持した。再実行・モデル修正・提出は行っていない。

## 2026-10-22: 過去のparser停止4課題での診断

- ユーザーの限定検証依頼に基づき、`requests_7309`、`fastapi_14349`、`fastapi_13713`、`requests_6589`だけを選んだ。前者はversion 9で停止を確認した課題。後の3課題はversion 10で停止対策が作動した4イベントに対応し、最後の課題で2回作動していた。[選択根拠](assets/parser_failure_tasks_v1.json)は生ログと課題開始・終了時刻、SHAの照合から作成した。
- 新形式のagent全8ファイルは前回ローカル検証時と同一。変更は診断用の課題選択と出力先のみで、parserの停止対策は無効にして公式parserのまま実行する。候補各1attempt、対照生成なし、旧結果の再利用なし、公式submissionなし。独自のセッション上限も設けない。
- 準備時のローカル165テスト、静的検査、strict実験検査が通過。課題選択の欠落・重複・順序違い・resumeの拒否、agent bytesと旧結果の保持を確認した。Kaggleの状態と結果は`metrics.json.evidence.diagnostics.parser_failure_tasks_text_request_v1`と対応する`execution_runs`に保存した。
- version 11は実機L4×4で4課題の初回attemptを終了し、KaggleのCOMPLETEと公式compile成功を確認した。新形式のagent全8ファイルはローカル検証時のものと一致した。

| 課題 | 初回attemptの結果 | 最初のソース本文編集の操作番号 |
|---|---|---:|
| requests_7309 | 解決 | 7 |
| fastapi_14349 | 解決 | 6 |
| fastapi_13713 | 課題ごとの8分上限で時間切れ | 27 |
| requests_6589 | 未解決 | 21 |

全4課題で制御処理とソース本文の編集へ到達した。parser入力112件に対して出力112件、モデルへのHTTP要求122件に対して応答122件があり、応答のない要求はなかった。保存した未改変の公式vLLM 0.19.1 parserで112入力を再生し、全解析結果が実行時の結果と一致した。再生時の配列解析関数への進入は0回。HTTPのtool callと公式traceも109件すべて一致し、98件のskill呼び出しはすべて`args.request`の単一文字列だった。実行時のparser処理時間の最大値は0.405 msで、`fastapi_13713`の時間切れをparserの無応答とする証拠はない。

外側の必須引数`skill_name`の欠落による実行前エラー2件と、文字列内の未知キー・不完全な編集blockなどによるrequestの拒否9件は残った。これらはGemmaが生成した形式違反を既存の検査が拒否したもので、今回確認したparser停止や正しいrequestの受け渡し不備ではない。形式違反0件はこの診断の完了条件にせず、別のモデル挙動として記録する。

`fastapi_13713`と`requests_6589`の要求数と内部操作数の差は、それぞれ「要求30件 = 制御処理28件 + 実行前引数エラー1件 + 公式BudgetExceeded拒否1件」と生traceから説明できた。内部操作数と公式の消費回数は28件で一致する。元の`control_established: false`と計数差の記録は保持し、原因の照合結果を追加した。

取得した課題証拠44ファイルと生ログ関連4ファイルをSHA照合した。[取得監査](artifacts/kaggle_inference_v11/download_audit.json)、[再解析と課題別集計](artifacts/parser_failure_text_v1_readout.json)、[解析コード](../../studies/exp004_execution/readout_parser_failure_diagnostic.py)を参照する。独自のセッション上限は設定していない。計測した約41.76分は主処理部分の時間で、Notebook全体の実行時間ではない。

[契約](requirements.md#2026-10-22承認-過去のparser停止課題だけでの検証)に定めた限定診断は実施できた。この4attemptでは公式parserのまま停止を回避し、編集へ到達した。同じ課題での新しい生成であり、過去の不正出力を同じ形で生成した検証ではない。2/4を代表CVへ反映せず、全129課題の改善・hiddenでの停止回避・以前の公式提出エラーの解消は未確認とする。

この診断終了後、「全課題に進んでください」により[同じ構成での全129課題評価](requirements.md#2026-10-22承認-文字列形式での全129課題評価)が承認された。診断結果と旧129課題の結果・提出結果を保持し、実験の採否・完了は未判断。

## 2026-10-22: 文字列形式への修正とローカル検証

- [承認された契約](requirements.md#2026-10-22承認-配列を使わない文字列形式への修正)に沿い、モデル向けの全操作例を`args.request`の単一文字列へ変更した。操作名と固定の`key=value`を既存の内部引数へ変換し、edit本文はSEARCH/REPLACEとして渡す。欠落・重複・未知の引数、本文外の追加操作、不完全なblockは拒否する。旧形式の互換処理は残す。
- 探索制御・予算・editor・モデル設定は保持した。前後の関数ASTと設定、editorと対照sourceのbytes、以前の提出ZIPのSHAを照合した。新候補だけを別ディレクトリにZIP化し、対照の再生成はしていない。構造化された証拠は`metrics.json.evidence.text_request_revision`、詳細は`artifacts/text_request_v1/local_acceptance.json`。
- ローカルの実験テスト、静的検査、strict設定検査、新候補ZIPの静的検証が通過。保存した公式parserの処理と公式wrapperを使い、全操作例の復元、括弧・引用符・複数行を含む編集、引数の途中までの解析、実スクリプトへの受渡しを確認した。正常な新形式が配列解析関数へ入らないことも検査した。無効な入力の操作計数・非破壊性、従来の探索制限・編集保護も確認済み。
- 新しい生成revisionと出力先へ分離し、過去checkpointの再利用と公式parserへの停止対策パッチを無効にした。今後の生成結果も旧結果とは別のmetrics欄へ記録する。停止時の記録機能とセッション上限なしの設定は保持する。
- Kaggle push・実行・モデル生成・再提出は行っていない。ローカルではvLLMの周辺依存を代替したparser再生とwrapperのsubprocess実行までであり、実モデル・公式採点での停止回避は未確認。モデルが形式を破った場合まで保証する変更ではない。公式採点失敗の原因も依然として未特定。
- このローカル修正後に承認されたKaggle実行の結果は[4課題の限定診断](#2026-10-22-過去のparser停止4課題での診断)を参照する。旧submission Notebookは提出済みの旧ZIP保存用として保持しており、新形式の提出に流用しない。採否・実験完了の判断は変更しない。

## 2026-10-22: 既存exp001との全129課題比較

ユーザーの指定に従い、元のexp001で生成済みの129課題と、exp004の最終129課題を課題IDで対応付けた。**exp004の解決数はexp001より8件少ない。** 「全129課題の対照が揃っていない」という説明は不正確だった。49課題しかなかったのはexp004内で追加生成した対照であり、元のexp001には全129課題の保存結果がある。

| 全129課題の初回結果 | 解決数 | 解決率 |
|---|---:|---:|
| 既存exp001 | 54 | 41.86% |
| exp004現構成 | 46 | 35.66% |
| exp004 − exp001 | −8 | −6.20ポイント |

両方で解決した課題は41件、exp004だけが解決した課題は5件、exp001だけが解決した課題は13件、両方で未解決だった課題は70件。課題別の合否・得失・パッチSHA・exp004の実行セッションは[対応表](artifacts/comparison_exp001_full129/paired_results.csv)、条件照合と元ファイルのSHAは[比較証拠](artifacts/comparison_exp001_full129/comparison.json)、機械処理用の正本は`metrics.json.evidence.saved_exp001_full129_comparison`を参照する。

| 対象リポジトリ | 課題数 | exp001解決 | exp004解決 | exp004のみ | exp001のみ |
|---|---:|---:|---:|---:|---:|
| FastAPI | 67 | 29 | 22 | 1 | 8 |
| requests | 13 | 10 | 9 | 2 | 3 |
| Rich | 48 | 14 | 14 | 2 | 2 |
| HTTPX | 1 | 1 | 1 | 0 | 0 |

比較元はexp001 generation version 2の初回パッチである。採点には、exp003の比較時に保存された[同じexp001パッチの300秒再採点結果](../exp003_v19_reference_reproduction/artifacts/rescore_v1/output/artifacts/common_rescore/budget_fit/rescoring_task_results.json)を再利用した。保存先がexp003であってもv19 agentの結果ではない。exp001自身の[240秒再採点結果](../exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/rescoring_task_results.json)とも、全129課題のパッチbytesと合否が一致した。環境修復前の初回採点31件を比較値には使っていない。今回、新しい生成・再採点は行っていない。

元の生成結果、240秒再採点、300秒再採点、exp004最終結果の4組について、全checkpointのSHA、129件のID・順序・重複なし・初回attempt・終了記録・保存パッチを照合した。モデルと重み、課題入力、L4×4、Python 3.12.13、公式wheelと導入package、sampling、vLLM設定、28操作・8分・80turns・生成command timeout 240秒は一致した。

| 環境条件 | 既存exp001 | exp004 | 比較への影響 |
|---|---|---|---|
| 生成中にテストを実行する環境 | 依存関係・証明書などの修復前 | `repaired_v3`を適用済み | 保存パッチの再採点では、生成時にモデルが受け取ったテスト結果までは揃わない |
| Gemma出力のparser | 公式vLLM 0.19.1、停止対策なし | 最初の17課題は対策なし、残り112課題は停止対策あり | 異常な出力で停止せず応答が返るため、後続生成に影響し得る。4回の発動を確認したが解決数への寄与は分離していない |
| 記録とセッション | 元の実行記録 | 生の呼び出し・サーバー状態の記録を追加し、3セッションで生成 | 記録負荷やセッション間の変動は別途測定していない |
| 保存パッチの採点設定 | `repaired_v3`、300秒の既存再採点 | `repaired_v3`、300秒 | 修復source、依存profile、導入package、証明書対応、条件付きskip、Pydanticの採点条件は一致 |
| 採点の実行先 | 保存パッチをCPU Notebookで採点 | GPU Notebookで生成後に採点 | 実行日とworker資源は同一ではない。設定の一致を実行環境全体の一致とは扱わない |

exp001の元の生成traceには、`fastapi_14371`の`dirty_equals`と`fastapi_14583`の`inline_snapshot`が不足していた事例が残る。この2件だけで環境差の全影響を定量化はできないが、再採点によって生成時の条件差まで解消されたとは言えない。

参照解は保存済み監査で129件とも合格した。一方、空パッチでも合格する既知の2課題（`fastapi_14851`、`fastapi_14077`）がある。主指標の分母129を保持し、この2件を除く値は補助集計としてexp001が52/127、exp004が45/127、追加解決5件・失った解決12件と記録した。公開課題は呼び出し形式の診断にも使ったため、独立した未使用の検証集合ではない。

現在の結論は「保存済み全129課題ではexp004が8件少なく、改善は見られなかった」である。生成環境とparserの条件差があるため、差を探索制御・局所編集・呼び出し形式だけに帰属させず、手法全体の棄却やhidden評価の優劣へ広げない。同一条件を要求する`compare_runs.py`の検査は保持したまま、[保存済み結果の比較コード](../../studies/exp004_execution/compare_saved_exp001.py)で条件差を明示して集計した。その後に確認した[公式採点の失敗](#2026-10-22-公式採点の失敗)は別に記録し、採否・実験完了は未判断とする。

## 2026-10-22: 公式提出

「提出に進んでください」により現構成の公式提出が承認された。inference version 10から取得したZIPが実行manifestの全8ファイルと一致し、同じZIPの公式compile成功を確認した。CPUのsubmission Notebookは評価済みZIPの保存だけを行う。提出時のZIP・実行証拠・submission ref・採点値はmetrics、操作時刻はSESSION_NOTESを正とする。

CPU submission version 1はKaggleで正常終了し、取得したZIP・全member・実行source/config・配置した全セル本文が一致した。正のZIP検証後に1回だけ提出し、前後の一覧差分・description・日時・出力名からref `57503648`を確定した。初回確認はPENDING、LBは未取得。証拠は`metrics.json.evidence.submission_package_v1`と`evidence.official_submission_v1`、採点状態と値は`metrics.json.submissions.57503648`。

公開評価のparser停止対策、記録plugin、評価環境修復は公式提出ZIPに含まれない。公開評価46/129と同一環境とは扱わない。この時点では採点結果待ちだったが、その後の失敗確認は次節を参照する。提出承認を、現構成の優位性・採用・実験完了の判断へ読み替えない。

## 2026-10-22: 公式採点の失敗

ユーザーの失敗連絡を受けて、提出ref `57503648`のGetSubmissionとListSubmissionsを照合した。両APIのraw statusは`COMPLETE`だが、エラー本文がありPublic/Private scoreは空だった。ユーザーの画面にも`Notebook Threw Exception`が表示され、本文はAPIと一致した。これは採点処理の失敗であり、0点や採点成功ではない。正の提出状態を`error`、失敗分類を`notebook_unhandled_error`として記録した。

取得した本文は「Notebookの再実行中に未処理エラーが発生し、hiddenデータはpublicと異なる可能性がある」という一般的な案内だけで、例外の型・stack・課題ID・失敗した処理は含まれなかった。元のZIP作成Notebookの正常終了ログは取得できたが、これをhidden採点のログとして扱わない。根本原因は未特定である。

提出refを指定してKaggleからファイルそのものを再取得し、全bytesとSHAが公開評価済みZIPおよび提出時の保存ZIPに一致した。静的validatorは8ファイルの構造・参照・設定を検証してPASS。公開入力なし／未知ID・順序変更を含む提出Notebookの既存4テストも通過した。この確認はZIPの取り違えや静的形式不備を示さないが、hiddenでのagent実行・公式parser・採点基盤の動作を保証するものではない。

parser停止対策が公式ZIPに含まれないという条件差は残る。ただし今回のエラーにはparserを原因と示す証拠がなく、以前の停止の再発とは断定できない。データ差し替えが原因とも、Gemmaの挙動・実装不備・Kaggle側の問題のいずれかとも、この情報だけでは分類できない。原因に応じた最小修正を決めるには、採点側の具体的な例外ログが必要である。

証拠は[提出失敗のAPI取得結果](artifacts/submission_v1/scoring_failure_57503648.json)、構造化された状態と時間は`metrics.json.submissions.57503648`と`evidence.official_submission_v1.terminal_observation`。提出履歴も同じrefの行を更新した。公開129課題の比較結果・代表CV・実験statusは保持し、agentコード変更、新しいモデル実行、再提出は行っていない。採否・実験完了は未判断。

## 2026-10-22: 全129課題の実行終了

version 10は10月22日03:00 JSTに全課題の結果を書き出し、KaggleでもCOMPLETEを確認した。公開開発129課題の初回結果は46件解決、解決率35.66%。旧17課題をそのまま保持し、今回の112課題では41件解決した。独自のセッション上限と課題開始の締切は保存されたruntimeでも未設定だった。機械処理する最終数値は`metrics.json.evidence.execution_runs.inference_v10_full_generation_v6_parser_guard`を正とする。代表CV欄もこの公開開発評価を表し、公式submissionのスコアではない。

未解決83課題の内訳は、未解決52件、時間切れ26件、空パッチ4件、予算枯渇1件。リポジトリ別ではFastAPIが22/67、requestsが9/13、Richが14/48、HTTPXが1/1だった。実行前の引数エラーは35課題で118回あり、性能上の失敗として評価に含めた。これをゼロにするための同一課題の再試行は行っていない。

全1,899個のcheckpointファイルをSHA照合し、129課題の初回result・patch・traceと114個のJUnit XMLを検証した。保存済み操作記録の再計算は129課題すべて一致し、旧17課題のresult行と旧manifestも一致する。参照解・空パッチの環境監査は保存済みの監査結果を再利用した証拠を確認したもので、今回再生成・再採点したものではない。検証内容は[最終監査](artifacts/v10_final_readout.json)、取得証拠は[SHA照合記録](artifacts/kaggle_inference_v10/download_full_audit.json)を参照する。

parser停止対策は今回の実機で4回発動した。4要求ともtool callなしで応答し、それぞれの後続要求も処理を続けた。開始前health確認112回はすべて成功し、サーバー再起動を挟まず完走した。この証拠は今回の非進行入力への対策が働いたことを示す。Gemmaの形式違反自体を直したことや、公式submission環境に同じ修正が入ったことは意味しない。

操作計数には2課題の差が残る。`fastapi_14851`は21回目の編集要求が8分期限に達し、公式側は消費済みだがcontroller応答は20回分までだった。最後の内部実行状態までは検証できない。`fastapi_15800`は28回の消費後の29回目を公式側が`BudgetExceeded`で拒否し、集計がその拒否を区別していなかった。差の原記録を保持し、[個別確認](artifacts/v10_count_differences.json)へ根拠を分離した。これだけで予算を超えた実行や制御の迂回があったとは判断しない。

この時点では、exp004 control version 2で追加生成した対照との共通49課題を比較し、対照21件・現構成17件の解決、現構成だけ2件・対照だけ6件だった。追加対照は当時設定したセッション上限により49課題で終了し、80課題が未開始だった。元のexp001の129課題とは別の結果である。モデル・入力・生成予算・評価環境などのmanifestは一致する一方、parser条件が異なり、比較コードは同一条件の比較を拒否した。この49課題集計は履歴・補助情報として保持し、現在の比較には[既存exp001との全129課題比較](#2026-10-22-既存exp001との全129課題比較)を使う。

この時点で現構成の全課題実行と停止対策の実機検証が成立し、「改善未確認」として区切ることを推奨した。その後、ユーザーの指示で公式提出と全129課題の既存結果比較を実施したため、この推奨は当時の履歴とする。現在の解釈は上記の全129課題比較、採否・実験完了は[ユーザー判断](#ユーザー判断)を参照する。

## セッション上限なしでの再実行

「Kaggleで再実行してください」「セッション上限は設定しないでください」に従い、parser停止対策を含むversion 10を起動した。Notebook独自の時間上限と、上限前に新しい課題の開始を止める処理を無効にした。各課題の生成予算は保持する。Kaggleサービス側の制限を変更する設定ではない。

終了済みの初回結果を保存した非公開Datasetのversionを固定し、全ファイルのSHA照合後に復元する。ローカルで全ファイルと復元結果を照合し、Kaggleから取得したmanifestも元の保存結果と一致した。時間停止の無効化と復元処理の検証は通過している。最初のpushはHTTP 400で実行されず、再開データをNotebookの埋込みからDatasetへ移した後のpushが成功した。400の詳細理由は未確定。

再取得した全セル本文・metadataは配置元と一致し、RUNNINGと実機L4×4を確認した。再開Datasetの全ファイル検証を通過し、依存パッケージの導入も完了した。16:28 JSTのログで、記録pluginとparser停止対策の導入、旧課題の保持、`requests_7205`からの生成処理開始を確認した。続いて同課題の解決成功と`rich_4070`への移行を確認できた。最初の課題の公式操作数と内部計数は一致し、実行前引数エラーも性能結果として残している。各パッチや採点ファイルの取得・個別監査は未実施で、ここでは実行ログによる途中確認である。

初期化中にローカルのログ受信が再接続失敗で終了したため、同じ実行へ再接続した。再接続直後も導入完了後の新しい出力はなかったが、その後に生成開始を確認できた。初期化のどの処理が長かったかは、現在のstdoutでは特定できない。実行中の生成物APIはversion 10に対して404を返し、画面確認ツールも実行環境のエラーで利用できなかったため、CPU/GPUの現在負荷は未取得。最新の観測・設定・検証数・SHAは`metrics.json.evidence.execution_runs.inference_v10_full_generation_v6_parser_guard`、配置と復元の証拠は`artifacts/deployment/inference_v10/`、時系列は[セッションノート](SESSION_NOTES.md#2026-10-21-version-10のログ無出力確認)を正とする。

終了済み課題を再試行せず、対照の追加生成も行わない。parser条件の変更があるため、旧結果との比較の制約は[停止対策の解釈](#公式parserの停止対策)を適用する。実験の採否・完了は未判断。

## 公式parserの停止対策

「parser停止の対処をしてください」を受け、[配列解析の停止判定](parser_progress_guard.py)を追加した。固定SHAの公式関数へ、bare valueの走査が進まない場合だけ`ValueError`を出す処理を組み込む。通常終了する解析は元の処理を保持し、Gemmaが出した引数を補完しない。非streamingでは公式の既存例外処理が元の本文と空のtool callsを返し、streamingでは既存の例外処理へ戻る。request IDに対応した`parser_nonprogress`ログへ配列入力と位置を残す。

version 9の最後の実入力を小さな[回帰テスト用データ](assets/parser_nonprogress_v9.json)として保存した。固定parserをローカルで読み込み、停止入力の終了、正常入力・部分入力の結果一致、異常後の次の正常呼び出し、記録・導入確認を検証した。保存済み出力の再生でも、以前応答できていた結果はすべて一致した。vLLMのprotocol型はテスト用に置き換えており、Kaggle上のモデルサーバーでの確認とは区別する。検証の数値と証拠は`metrics.json.evidence.parser_stop_remedy`を正とする。

version 9の全checkpointを照合して、終了済み17課題を保持する再開archiveを用意した。復元後の全課題の初回記録が一致し、未開始112課題の先頭は`requests_7205`である。以前のversion 8からの再開設定は更新した。agentと生成・採点関数は維持し、新しいparser条件と元manifestを再開履歴へ記録する。この実装時点では新規実行を行わず、その後の依頼で[version 10を起動した](#セッション上限なしでの再実行)。

この対策は、壊れた生成を正しい呼び出しへ変更するものではない。一方、無応答だった入力が返ることで終了時刻や後続の生成は変わり得る。旧17課題と今後の結果はparser条件が異なり、保存済み対照との同一条件の比較とは扱わない。比較コードもmanifestと再開履歴に差があれば拒否する。既存結果を再試行で置き換えず、公式submission環境への適用も主張しない。

## 2026-10-21: 現行構成の129課題実行

ユーザーの実行指示を受け、修正済みの現行構成で129課題・初回1attemptの本実行を起動した。旧版と単独診断の結果から再開せず、出力先を分離している。agentと生成条件は前回確認した構成と一致し、本実行用の対象選択・記録分離を含む92テストとstrict検証が通過した。

配置したNotebookの全セル・metadataの一致と、実機L4×4を確認した。起動報告時点は依存環境の初期化中だった。その後の課題生成と停止は次節を参照。構造化された証拠と観測時刻は`metrics.json.evidence.execution_runs.inference_v8_full_generation_v6`、時系列は[SESSION_NOTES.md](SESSION_NOTES.md#2026-10-21-1008-jst-本実行version-8の起動確認)を参照する。

対照の追加生成は行わず、保存済み対照との条件・課題対応を出力取得後に照合する。モデルの呼び出しエラーや未解決も評価へ含める。結果の採否・実験完了は未判断である。

## version 9の記録機能と再開

「次に進んでください」を受けて、version 8の2課題を保持し、未開始127課題を同じ生成revisionで継続する準備を行った。全535個のcheckpointファイルを取得・SHA照合し、ローカルの実際の復元処理で2課題の保持と次の対象`fastapi_15589`を確認した。元のmanifestを履歴に残し、許可した記録用source/configの変更以外は実機でも完全一致を要求する。

追加した記録はモデルの生出力・parser入出力・HTTP応答と、health確認の失敗理由・process/GPU状態・登録済みsignalによるPython stackである。公式parser、agent、sampling、生成予算、採点処理を保持した。記録I/Oの実行時間への影響は未測定であり、追加観測の差として残す。記録の単体検証はローカルで通過しているが、実機での取得成立とは区別する。

version 9のpushとRUNNINGを確認し、再取得した全セル本文・metadataも配置元と一致した。実機L4×4と評価用パッケージの導入完了を確認した。当初11:59 JSTの起動観測では記録pluginの読み込み・旧課題のskip・3課題目の開始は未確認だったが、その後の実行中レビューで確認できた。続く停止と原因は次節を参照。配置・起動・実機確認の証拠は`metrics.json.evidence.execution_runs.inference_v9_full_generation_v6_resume`、ローカルの照合証拠は`artifacts/deployment/inference_v9/`へ保存する。モデルの呼び出しエラーをゼロにする条件は設けず、失敗も評価へ含める。採否・実験完了は未判断。

## version 9の公式parser停止

実行中の確認では、記録pluginの起動、旧2課題の保持、3課題目からの生成開始を確認した。新しく15課題を終え、既存分を含む17課題のうち5課題が解決した。その後、18課題目を始める前のhealth確認が2秒でtimeoutとなり、Notebookは停止した。未開始は112課題。Kaggle側のERRORと保存済みsummaryを確認した。新しい15課題の公式操作数と内部操作数はともに301で、計数差分・制御不成立・制御迂回を示す記録はない。実行前引数エラーは7件で、実験の失敗結果として残す。

停止したのは公式vLLMの`_parse_gemma4_array`である。最後の実入力ではGemmaが`--start`の文字列終端を欠落させ、parserが配列終端の`]`に達した位置でindexを進めず反復していた。生出力にはparser入力までが残り、対応するparser出力とHTTP応答がない。停止時stackは同関数の278行目を指し、同じ固定sourceへ保存した実入力を渡すローカル再現でも同じindexで反復した。確認は5000行イベントで打ち切り、parser自体は変更していない。モデルの形式崩れがきっかけであり、それを受けた公式parserが終了しないことがサーバー無応答の直接原因である。

今回追加した記録・再開処理の成立は確認できた。health失敗時もprocessは生存し、GPU利用率は4台とも0%、メモリ使用は各20609/23034 MiBだった。取得した記録関連4ファイルのSHAと実行sourceを照合し、旧2課題のresult行と旧manifest履歴も一致した。保存済み対照と同じ17課題では対照7件・変更版5件の解決だが、全129課題は未完了で、変更版の全パッチ・JUnitの個別照合も未実施のため暫定比較に留める。

構造化された証拠は`metrics.json.evidence.execution_runs.inference_v9_full_generation_v6_resume`、停止時stack・最後の入力・再現結果は`artifacts/v9_failure_readout.json`、取得監査は`artifacts/kaggle_inference_v9/download_failure_audit.json`。生成条件・公式parserの修正、再実行、対照追加生成はこのレビュー時点では行っていない。当時は停止への対処方針が未確定だったが、その後の依頼による対応は[公式parserの停止対策](#公式parserの停止対策)を参照する。形式を改善する変更は従来どおり別候補とし、採否・実験完了は未判断。

## version 8のモデルサーバー無応答

本実行は2課題を終えた後、3課題目を始める前のhealth確認で`Shared model server is unavailable`となり停止した。`fastapi_15661`は未解決、`fastapi_15588`は8分の時間切れで、127課題は未開始。これを全129課題の性能結果とは扱わない。取得したmanifestのsourceと生成済み2課題の19ファイルのSHAを照合した。

直接の停止原因は共有モデルサーバーの無応答である。2課題目には実行前引数エラー9件があるが、それ自体をNotebook停止の原因とは断定しない。固定health確認は2秒で失敗理由を失う。サーバーログは課題途中の生成進捗で途絶え、OOM・Python tracebackは記録されていない。停止時のstackと最後の生出力がないため、内部原因は未確定である。

固定公式parserに対し、合成した入れ子配列入力でindexが進まない反復をローカルで再現した。モデルサーバーが応答しなくなる経路の候補にはなるが、今回の最後の入力を再現した証拠ではない。生成条件や公式parserを推測で修正しない。再現証拠は`artifacts/v8_parser_probe.json`、停止の数値と取得ログは`metrics.json.evidence.execution_runs.inference_v8_full_generation_v6`、時系列は[停止調査](SESSION_NOTES.md#2026-10-21-version-8の停止調査)を参照する。

次の継続では停止時のhealth理由・process状態・stackと直前の生出力を記録し、保存済み2課題を保持して未開始127課題から進める。原因が分からないまま引数エラーをゼロにする調整や、同じ2課題のやり直しへ戻らない。今回の調査ではagent・実行コード・設定を変更せず、GPUで再実行していない。採否・実験完了は未判断。

## 2026-10-21: 現行構成を固定する設計変更

ユーザーは修正済みの構成を維持し、それに合わせて設計を変更することを指定した。エージェントが提案した旧v3への復元は採らず、version 7で確認した現行構成を本比較に使う。[改訂契約](requirements.md#2026-10-21改訂-修正済みの現行構成を本比較へ固定)に、配列引数・短いscript名・編集引数の互換処理を含む組合せ全体の評価と、その個別寄与は分からない限界を記録した。

現行構成の129課題は新しい本比較として実行し、旧版の途中結果や単独診断は混ぜない。呼び出し失敗も評価に含める。既存対照の不足・条件差を隠さず、全129課題の同一条件比較が揃わなければ未完了として報告する。今後の呼び出し改善だけを別候補へ残す。この設計変更でモデルの生成挙動や過去の測定値は変えていない。設計変更時点では本実行は未開始だった。その後の実行指示による起動は上記を参照し、採否・完了は未判断である。

## 2026-10-21: 実装不備との区別と再開条件の訂正

現在残る文字列終端の破損と読解の`--end`欠落は、モデルが有効な呼び出しを生成できなかった事例である。固定parserの再実行・HTTP応答・公式traceの照合が一致し、正常な要求では編集と探索制御が動いている。これらの失敗から「設計どおりの処理を実装できていない」とは判断しない。ただし、全課題で実装不備がないという保証でもない。

エージェントが「エラー0件」を実装完了・本比較の再開条件へ追加し、同じ課題の指示や引数形式の調整を継続したのは、実装検証とモデルの性能改善を混同した判断だった。正常入力の扱いや計数の実装修正と、モデルが呼び出しやすい形式への設計変更を分ける。後者は[別候補](../../backlog/skill_call_reliability.md)として記録した。

この時点では[訂正節](requirements.md#2026-10-21訂正-実装不備とモデルの生成挙動の区別)で、呼び出し失敗を含めて比較し、失敗がゼロになることを再開条件にしないと整理した。当時残っていたrevisionの選択は上記の現行構成を使う設計変更で確定した。旧版と新しい版の結果を結合せず、過去診断の未達判定と全測定値は保持する。実験の採否・完了は未判断である。

## version 7の文字列終端と編集引数の再確認

**CLI解析エラーは0件となり、追加した編集形式で実際の変更が成功した。一方、実行前エラー1件と読解引数の不足2件が残り、当時の診断条件は未達だった。** 現在の再開条件は上記の訂正節を適用する。短い`control.py`指定、固定の外側項目を先に閉じるGemma形式の例、`--search`/`--replace`から既存blockへの変換を実装し、85テストとstrict検証後に変更版の`requests_7505`を1attempt実行した。

全28件のscript要求は文字列配列だった。trace step 19の読解要求で、Gemmaが`control.py`の文字列終端を再びバッククォートにして次の`skill_name`を値へ混入させた。生出力にも同じ破損があり、公式parserによる変換やログ表示の問題ではない。27件は例示した外側項目先行の順序に従わず`args`から生成された。script名の短縮と呼び出し例だけでは、この1attemptでも形式エラーをなくせなかった。

CLIへ届いた27操作では解析拒否が0件で、操作17の`--search`/`--replace`による編集が成功した。操作21・25は読解の`--end`がなく、CLIで解析された後の操作引数検査で拒否された。この2件をCLIエラー0件に隠さず、`operation_argument_errors`へ別に記録した。残りの拒否は行数上限3件、終了後の探索1件、追加読解上限1件。公式消費と内部計数は27で一致し、12操作後の探索終了、追加読解2回、最後のsubmitを確認した。生成中のsyntax/test操作はなかった。

生成は372.61秒で時間切れなし。パッチはversion 6と同一で、公開採点は337 passed、2 failed、1 skipped、1 xfailedとなり課題は未解決。失敗テストも前回と同じ。呼び出し経路の修正成功と課題解決を区別する。

34要求すべてのengine出力・HTTP応答を保存し、31回の固定parser再実行と30ツール呼び出しの公式trace照合が一致した。対象課題11ファイルと記録2ファイルのSHAを照合。モデル・入力・sampling・予算・評価条件・wheel・導入package・GPUを維持し、agent内の変更は指示文・skill説明・CLI入口の3ファイル。証拠は`metrics.json.evidence.execution_runs.inference_v7_diagnostic`と`evidence.diagnostics.requests_7505_call_repair_v1`、詳しくは[診断レポート](../../docs/surveys/exp004-raw-call-diagnostic_20261020.md#2026-10-21追記-文字列終端と編集引数のversion-7)を参照する。

固定外側引数の破損はscript実行前に発生する。現行の固定提出schemaには生成形式の強制設定がなく、host callbackの登録もないため、ローカルだけのparser補修を提出可能な修正とはしない。今回の単独診断で全課題のエラー率の改善や仮説の採否を判断しない。129課題・追加反復・対照生成・公式submissionは実行せず、実験の採否・完了は未判断。

## version 6の配列形式の再確認

指示文と全操作例を`args`文字列配列へ統一し、CLI・制御処理・editor・記録機能を前回配置版のまま保持した。70テスト通過後、変更版だけで`requests_7505`を1attempt実行。**今回、必須キーを`args`内へ置く誤りは観測されず、編集と`submit_patch`まで到達したが、形式エラー0件の受け入れ条件は未達だった。**

全29件のscript要求が文字列配列だった。うち2件は`file_path`の文字列を閉じる区切りがバッククォートになり、次の`skill_name`が値へ混入して公式の引数検査に失敗した。スクリプトへ届いた27件のうち1件は、モデルが未対応の`--search`・`--replace`を編集引数として生成したためCLI解析で拒否された。次の操作では正しい`--blocks`に戻り、操作17で実際のソース変更が成立した。公式消費と内部計数は27で一致し、操作12での探索終了、追加読解上限、探索の再開拒否も確認した。

生成は時間切れにならず、操作27の後に`submit_patch`を実行した。生成中のsyntax/test操作はなかった。出力パッチは`src/requests/models.py`の`or hasattr(fp, "read")`を削除する1行変更で、生成後の公開テストは337 passed、2 failed、1 skipped、1 xfailed。`test_post_named_tempfile`と`test_post_getattr_proxy_read_only`が失敗して課題は未解決だった。既存のensurepip/pip・wrapt警告は残るが、これだけを未解決の原因とはしない。

37要求すべてのengine出力・HTTP応答を保存し、34回の固定parser再実行と33ツール呼び出しの公式trace照合が一致した。対象課題11ファイルと記録2ファイルのSHAを照合。モデル・入力・sampling・予算・評価条件・wheel・導入package・GPUを維持し、agent内の変更は指示文とskill説明の2ファイルだけだった。証拠は`metrics.json.evidence.execution_runs.inference_v6_diagnostic`と`evidence.diagnostics.requests_7505_array_args_v1`、分析は[診断レポートの配列形式の追記](../../docs/surveys/exp004-raw-call-diagnostic_20261020.md#2026-10-21追記-配列形式のversion-6)を参照する。

配列形式で編集まで実行できることは確認できた。一方、文字列終端と編集オプションの生成ミスは残る。単独attemptで全課題の安定性やエラー率の改善を主張せず、129課題は再開していない。対照の追加生成・追加反復・公式submissionは行っておらず、実験の採否・完了は未判断。

## version 5の呼び出し形式修正の再確認

操作を`args.request`から`args`直下へ移し、指示例とCLIの解析を揃えた。公式wrapper・固定parserを通すローカル検証を含む69テストは通過したが、**実モデルの呼び出しは受け入れ条件を満たさなかった**。変更版だけで`requests_7505`の1attemptをKaggle実行した。

script要求28件のうち7件だけが実行され、21件は公式の引数検査で拒否された。1件は`file_path`の文字列終端の誤り、20件は必須の`skill_name`・`file_path`を`args`の内側へ置く誤りだった。20件はすべて編集要求であり、編集処理へ届いたものは0件。480秒の時間切れで空パッチとなり、課題は未解決だった。Notebook自体は出力保存まで正常終了した。

変換前の生出力に同じ誤りがあり、固定parserによる30回の再実行とHTTP応答・公式traceの30件の照合は一致した。実行された検索2回・読解5回ではCLI解析エラーはなく、公式消費回数と内部計数も7で一致した。ただし編集・検証・探索終了の条件には到達しておらず、実モデルで制御全体が成立した証拠にはしない。

モデル・入力・生成設定・wheel・導入packageを維持し、agent内の変更は指示文、skill説明、CLI入口の3ファイルに限定した。結果・取得SHA・実測時間は`metrics.json.evidence.execution_runs.inference_v5_diagnostic`と`evidence.diagnostics.requests_7505_flat_args_v1`、詳しい分析は[診断レポートの追記](../../docs/surveys/exp004-raw-call-diagnostic_20261020.md#2026-10-21追記-呼び出し形式修正後のversion-5)を参照する。

この単独診断からエラー率や精度の改善・悪化は判定しない。129課題の生成再開条件は未達で、追加の反復生成・対照生成・公式submissionは行っていない。実験の採否・完了は未判断。

## version 4の単独診断

`requests_7505`のみをv3と同じagent・モデル・生成条件で実行し、変換前の生成text、parser入出力、HTTP応答、公式traceを保存・照合した。再現した4件の実行前エラーでは、文字列終端の欠落、括弧付きskill名、キーの入れ子の崩れが生出力に存在した。35回の固定parserによる再実行と34件のtrace照合が一致しており、今回の失敗は生成段階にあると確認した。

課題は未解決。これは呼び出し不成立の原因を判別する1attemptの診断であり、v3へ追加して129課題の比較結果を作らない。詳細と次の判断は[調査レポート](../../docs/surveys/exp004-raw-call-diagnostic_20261020.md)、実行証拠は`metrics.json.evidence.execution_runs.inference_v4_diagnostic`と`evidence.diagnostics.requests_7505_raw_v1`を参照する。

## version 2の途中結果

両Notebookは資源上限に合わせて新しい課題の開始を止め、正常終了した。対照は49課題中21件、変更版は40課題中10件を解決した。未開始は対照80課題、変更版89課題。契約上の分母129を保持し、途中の値を全129課題の精度として比較しない。実測Notebook時間は`metrics.json.evidence.execution_runs`、終了と停止理由は各outputの`sessions/`を正とする。

両方で終了した共通40課題に限る診断は次の通り。課題別の対応は[途中比較](artifacts/partial_comparison_v2.json)、条件と保存証拠の照合は[実行監査](artifacts/result_audit_v2.json)を参照する。

| 共通40課題の解決数 | 件数 |
|---|---:|
| exp001構成の新しい対照 | 20 |
| budget_control_local_edit | 10 |
| 変更版だけの成功 | 0 |
| 対照だけの成功 | 10 |

モデル・sampling・課題順・入力・wheel・Python・導入package・修復実装・採点条件が一致した。元ZIPとgeneration sourceも固定したSHAへ一致し、対照1,050ファイル、変更版908ファイルのcheckpointと課題別パッチ・trace・JUnitを照合した。参照解と空パッチの確認は既存CPU監査を再利用し、その内容と各課題の参照を照合した。元の出力ファイルは変更していない。

## 呼び出しエラーと診断の訂正

- 変更版の40課題では時間切れ13件。実行前のskill要求エラーは364回で、引数不足などの`INVALID_ARGUMENTS`が320回、skill名不一致40回、script名不一致4回だった。traceでは`skill_name`や`file_path`の欠落、`file_path`の値へ次の引数名が混入する例がある。モデルの出力と引数を読み取る処理のどちらで崩れたかは未切り分け。[診断](artifacts/diagnostic_readout_v2.json)を参照する。
- 固定した公式swegemma 0.2.10では`submit_patch`は`count_tool_call=False`。Notebookの診断がsubmit要求を消費回数へ足したため、正常な操作を不一致と判定していた。また、実行前に拒否されたscript要求まで実行済みの内部操作と比較していた。公式の消費579回とcontrollerの579操作は一致し、script要求943回の残り364回は上の実行前エラーに一致する。
- 操作応答がある38課題では、連続した計数、12/20回での探索終了、探索の再開禁止、追加読解上限を保存traceから確認した。残る2課題は操作・submitがないまま終了し、制御を実行した証拠がない。これらは採点環境の依存欠損を確認した事例ではない。
- 元の`budget_rejected_edits`は`budget_control`というキー名と一般の`rejected`に反応するため、通常の編集拒否を予算拒否へ誤分類した。元の値を保持し、明示的な予算拒否を別の診断へ訂正した。生のパッチ、trace、採点結果、生成設定は保持し、Notebook sourceを事後変更していない。
- 変更版の27操作でsubmitを促す設定は今回そのまま実行された。submitの公式消費が0回であるため、1回を取り置く前提は不要だった。今後この制限や呼び出し指示を直す場合は契約改訂と別の生成条件として扱い、今回の初回パッチと混ぜて129課題の同一条件結果を作らない。

## 解釈

以下はversion 2時点の解釈である。現行構成の結果は[既存exp001との全129課題比較](#2026-10-22-既存exp001との全129課題比較)を参照する。

- ローカルでは、探索の切り替え、読解上限、拒否計数、ASTによる差分、テスト改変禁止、状態維持を確認した。公式ADKの展開処理を使った確認でも、毎回の一時展開先へ状態を置かない実装が動作した。
- 元の対照ZIP、samplingと28回・8分を維持し、生成時240秒と生成後の採点300秒を分けた。2条件を別Notebookで実行できる。
- 共通40課題では改善を示しておらず、現構成を採用する根拠は得られていない。全129課題の優劣、引数の問題を直した後の性能、制御とeditorの個別寄与、hidden評価の完走は未検証。今回だけで探索制限や局所編集という手法全体を棄却しない。
- 生成コードがテスト経由で探索・状態操作を行う場合は、制御不成立として確認する必要がある。通常の固定操作を制御する実装であり、任意生成コードに対するsecurity sandboxではない。

## ユーザー判断

2026-10-22、ユーザーは「では、既存のexp001と全129課題で比較し、環境条件の違いを明記して実験記録を修正してください」と指示した。既存結果を照合し、対照不足という説明と、比較できる範囲の解釈を訂正した。これは比較・記録修正の承認であり、採否・実験完了の判断ではない。

2026-10-22、ユーザーは「提出に進んでください」と指示した。現構成を公式提出して結果を確認する。以下の実験終了の推奨は提出指示前の履歴であり、現在の次アクションではない。採否・実験完了は引き続き未判断。

2026-10-22の「完了しました」は、直前まで実行中だったKaggle sessionの終了連絡として受け取り、最終結果を取得・検証した。採否・実験完了は未判断。現構成の優位性を確認できていないため採用を保留し、改善未確認として実験を区切ることを推奨する。既存の比較対象は据え置く。ユーザーが実験完了を判断した時点で、AGENTS.mdに従って関係する変更だけをcommit・pushする。

過去の判断: version 2終了時の「完了しました」もKaggle sessionの終了連絡として受け取った。その後ユーザーは「呼び出しを修正して継続する」を選択した。以降の契約改訂と各versionの検証履歴は本書の該当節を参照する。

## 呼び出し修正版v3

完全なtool引数例へ変更し、必須の`skill_name`・`file_path`・`args`を別々のキーとして示した。`args.request`へ操作オブジェクトを渡し、JSON文字列を二重に記述する必要を減らした。公式wrapperが引数をPythonのデータ表現へ変換するため、安全なデータ読み取りだけで復元し、同じ固定操作と制御へ渡す。旧文字列形式も保持した。

固定vLLMの引数処理、公式ADKの毎回の一時展開、両引数形式の状態維持、危険な式の拒否、submitの予算消費0回、実行前エラーと通常の編集拒否の分類をローカルで検証した。検証結果と修正版SHAは`metrics.json.evidence.implementation`、旧実行の検証は`evidence.implementation_history.v2`を参照する。対照sourceとZIPは維持している。

実モデルが必須キーを正しく生成するか、引数エラーが減るか、精度が改善するかは未確認。旧40課題の結果はv3へ結合しない。2026-10-20のquotaリセット後の実行依頼に従い、候補だけをKaggleで起動した。配置一致と実GPUを確認し、初期観測時点では依存関係の初期化中。実行証拠は`metrics.json.evidence.execution_runs.inference_v3`を参照する。

## 修正版v3の途中ログ確認

2026-10-20の途中確認では、初期化と公式compileを通過して課題処理が進んでいる。一方、完了済みの全15課題で実行前の呼び出しエラーを観測した。引数エラーとskill名不一致が繰り返され、時間切れや本体編集前の終了が生じている。ローカル検証の成功だけでは、実モデルが正しく呼び出せることを保証できていなかった。

課題ごとの結果、件数、観測時刻は`metrics.json.evidence.execution_runs.inference_v3.live_readout`の参照先を正とする。SSEの重複を除いた途中集計であり、全129課題の主指標や旧v2との完全比較ではない。公式消費回数と内部操作回数の不一致は観測していない。引数が崩れる具体的な原因はraw trace未確認のため未確定。

現構成の完走を待つより、一度停止してraw traceから原因を確認することを推奨する。ユーザーによる停止・継続の判断はまだなく、途中確認では実行を停止していない。

## ユーザー停止後のv3調査

ユーザーから「停止したので調査してください」と依頼があり、停止を確認した。完了した16課題の呼び出し履歴と結果を取得し、実行済みsourceとcheckpointのSHAを照合した。件数・観測時刻・取得監査・再実行の証拠は`metrics.json.evidence.execution_runs.inference_v3`を正とする。17件目は開始記録だけを保持し、終了済みや未開始として扱わない。

外側の`skill_name`・`file_path`の欠落、値やキーの混入、括弧付きskill名が確認でき、公式の引数検査で全247件の拒否を同じ応答として再現した。今回追加した`args.request`のdecoderより前で拒否されるため、decoderと指示例だけでは実モデルの呼び出し問題を解決できていなかった。制御処理へ到達した220操作は公式計数と一致し、探索制限にも不整合は見つかっていない。

原因と未解決の範囲、検証方法、次の確認は[調査レポート](../../docs/surveys/exp004-v3-skill-call-failures_20261020.md)を参照する。生のモデル出力が未保存のため、モデル自体の生成ミスとvLLMの変換処理のどちらか一方へ原因を限定しない。同じ構成の再実行は推奨しない。v3の修正成立や組合せの性能改善は確認できず、採否・実験完了は未判断のまま保持する。

## 次

[公式採点の失敗](#2026-10-22-公式採点の失敗)は原因未特定であり、採点側の具体的な例外ログを取得してから修正箇所を決める。現時点で同じZIPの再提出やagentの推測修正を追加しない。[全129課題の比較結果と条件差](#2026-10-22-既存exp001との全129課題比較)は保持し、採否・実験完了はユーザーが判断する。残る呼び出し改善は[別候補](../../backlog/skill_call_reliability.md)として検討する。
