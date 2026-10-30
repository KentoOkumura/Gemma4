# exp006_budget_aware_official_tools 要件と実装方法

## 実験化の入口・引き継ぎ・承認

- 2026-10-25の依頼原文: 「budget_aware_official_toolsを実装してください」
- 設計済み・未決事項なしの候補に対する実験化・実装の承認として扱う。
- 上位仮説は `HYP-20261009-01`、親は `exp001_budget_fit_baseline`。
- 以下の移行元全文の承認前の記述は履歴。実装とKaggle実行は承認済みで、実測の記録はmetrics.jsonとSESSION_NOTES.mdを正とする。実際のsubmission、実験の採否・完了判断は別途扱う。

## 2026-10-25: Kaggle実行の承認

- 依頼原文: 「実行してください」。固定候補1構成・公開129課題の初回生成と共通採点をKaggleで実行する。対照の再生成、反復、予算変更は追加しない。
- 既存の実装・比較条件を維持する。実際のsubmissionと実験の採用・完了判断は含まない。

## 2026-10-26: 公式提出の承認

- 依頼原文: 「提出してください」。公開129課題で検証済みのversion 1が生成した同一agent ZIPの公式提出を承認した。
- ZIP・prompt・予算・モデルは変更しない。提出番号を固定して採点状態とスコアを記録する。実験の採用・不採用・完了判断はこの提出承認とは区別する。

## 2026-10-26: 提出用Notebookでの出力作成

手動でもinference version 1の`submission.zip`未検出が発生したため、評価済みZIPをコピーするCPU・offlineのsubmission Notebookを追加する。提出内容は既存の「提出してください」の承認と同一とし、モデル・prompt・予算・ZIP内4ファイルを変更しない。入力は版指定で取得・SHA照合した固定ZIP、出力は`/kaggle/working/submission.zip`。GPU評価を再実行せず、正解patch・trace・仮想環境を提出用Notebookへ含めない。

受け入れ条件は、元ZIP・内包4ファイルの一致、Kaggle上のCPU実行完了、出力一覧へのルートZIP掲載と再取得SHA一致。提出処理が受理するまでは、出力取得だけで未検出問題の解消と判断しない。既存inference Notebookと実行証拠を保持する。提出用Notebookでも未検出が続けば、反復提出せず、その証拠を運営照合へ渡す。

## 2026-10-29: 同一ZIPの再提出の承認

- 依頼原文: 「ではもう一度提出してみてください」。同一agentでもスコアが変動するDiscussionを確認した後、前回採点済みのZIPを公式評価へもう1回提出する承認として扱う。
- CPU submission Notebookのversion 1・ルート`submission.zip`をそのまま使用する。ZIP全体と4ファイルのSHA、保存版のsource、完了状態を再確認する。モデル・prompt・sampling・予算の変更、新しいNotebook版の作成、公開129課題や対照の再生成は含めない。
- 前回と今回のsubmission refを区別し、全結果を残す。高い方だけで改善を判断せず、今回の再提出だけで平均性能や変動幅が十分に推定できたとも扱わない。実験の採否・完了判断は保留する。

## 手法契約

入力は問題文・許可されたヒント・修正前snapshot、出力は課題別patch、損失・追加学習はなし。同じGemmaと公式toolsで固定V10全文に従って生成する。1課題・1作業ツリー・初回attemptを単位とする。詳細と固定条件は下の移行元全文に保持した。`inference_task` / `new_context`が入力の非露出、`render_agent_files` / `package_agent`が参照構成、`make_candidate_evaluator`が公式runnerと生成・採点の境界、`begin_attempt`が処理単位を担当する。

## 実装方法

- `config.yaml`を設定の正、`exp006_budget_aware_official_tools_inference.py`をJupytext percent形式の編集元とし、同名Notebookへ変換する。親の自己完結Notebookの10章を継承する。学習は行わない。
- `assets/reference/`へ固定4ファイルを変更せず保存する。ZIP生成時には設定から再構成した4ファイルのSHAを照合し、ZIPへそれ以外を入れない。
- 親の公式runner・sandbox環境修復・監査照合を保持する。生成は240秒のコマンド上限、生成後の採点だけ300秒へ切り替える。公開課題とsnapshotの入力SHA・順序、モデル、wheel、GPU、sourceをmanifestへ記録する。
- 生成前に初回attemptの開始を保存し、再開は未開始課題だけ。保存済みpatchの採点が中断した場合は同じpatchの採点だけを回復でき、生成を繰り返さない。初回の中断と計時欠測を残す。
- sandbox準備からagent終了までを課題別に記録する。共通準備・再開準備・生成外の処理時間も保守的に加算し、採点時間とAPIのNotebook実行時間を区別する。計時欠測、基盤障害、未開始課題があれば成功判定を保留する。独自の開始締切は加えない。
- 保存済み比較表とexp001の300秒再採点manifest・patch SHAを固定入力へ保存する。全129課題のIDと結果を照合し、追加成功・失った成功・同時成功・repository別を集計する。生成環境差を伴う履歴比較として出力する。
- 入力・ZIP一致、非露出、初回attempt保持、採点timeout、再開時の不一致拒否、計時欠測、固定分母、比較・成功判定を対象テストで検証する。`check-exp`、`test-exp`、`validate-exp`とKaggle package validatorを通す。実測の受け入れ条件は下記候補全文を正とする。
- 追加のseed・独自parser・controller・専用editor・複数agentは導入しない。faithful / mechanismはこのリポジトリ内の管理用ラベルであり、中核の省略はない。

## 探索幅とpivot判定

候補1構成の初回比較を実装する。成功・精度不足・時間超過・判断不能の次の判断は下の「成功条件と停止条件」に従う。時間予測用試走、対照の新規生成、promptの自動調整は追加しない。

## 再現性・リスク

固定入力は`assets/`の実ファイルと`config.yaml`のSHAを照合する。環境監査と同じ11関数を保持し、source SHAも照合する。推論のseedは追加せず、反復間の一致を保証しない。履歴対照の生成環境差と公開評価の限界は移行元全文を参照。モデル・公式compile・GPU実機はKaggle実行時に検証する。

## 受け入れ基準

実装の検証では4ファイルの一致、非露出、固定分母、初回attempt、300秒採点、再開・計時・比較の契約、Notebook変換とpackage一致を要求する。実測では下記の55件以上と全生成時間43,200秒以内を適用する。Kaggleの実行証拠が揃うまでは採用・完了を判断しない。

## 移行元候補の全文（承認前の履歴）

# Budget-Aware採点版を公式ツールで比較する

- 候補名: `budget_aware_official_tools`
- 状態: `設計可能・実験化未承認`
- 対応する上位仮説: `HYP-20261009-01`
- 関連する上位仮説: なし
- 作成日: 2026-10-25
- 最終更新日: 2026-10-25
- 依頼原文: 「原因の切り分けをしてほしいのではなく、exp004の結果を受けて採用すべき設計を考えてください。」「バックログを作成してください。設計も確定させてください。」
- 期待する成果: 公式ツールを直接使い、要求確認・独立した検索の一括実行・編集失敗からの復帰・最終diff確認を含むBudget-Aware V10の構成が、保存済みexp001を上回る解決数と全課題の時間予算を両立するか判断する。
- 親実験 / 比較対象: [exp001の契約](../../experiments/exp001_budget_fit_baseline/requirements.md)・[config](../../experiments/exp001_budget_fit_baseline/config.yaml)を親とする。主な参考対照はexp001 version 2生成パッチを共通環境・300秒上限で再採点した54/129。exp004の文字列形式v7の42/129は補助比較。新規生成は候補だけで、対照の再生成は初回に含めない。生成環境差を伴う履歴比較であり、同時に生成した対照実験とは扱わない。[現行の比較基準](../../backlog/KAGGLE_DIRECTION.md#現行の比較基準)を参照。
- 優先度: P1
- 優先度の理由: exp004の全課題結果と時間超過を受け、次に比較する推論構成として指定する。公開採点版の中核を保つ1候補で、解決数と時間内の成立を同時に判断できる。exp004の追加診断・時間短縮・再提出を前提にせず、既に進行中のexp005も停止・変更しない。
- `backlog/KAGGLE_DIRECTION.md` の対応箇所: [検証中の仮説・未着手バックログ](../../backlog/KAGGLE_DIRECTION.md#アイデアバックログ)の`HYP-20261009-01`。

## 観測事実と根拠

- 実測済みの事実: exp004の現行v7は42/129で、保存済みexp001の54/129を12件下回った。exp004のみ成功7件、exp001のみ成功19件。終了128課題の生成処理は約12時間22分で、公式提出ref 57599247も時間超過・LB未取得。単一skill・探索制限・専用editorの各寄与は分離できないが、構成全体を新しい比較基準へ採用する改善根拠は得られなかった。
- 根拠ファイル / 一次資料: [比較調査の10月25日追記](../../docs/surveys/gemma4-scored-public-agents-comparison_20261017.md#2026-10-25-exp004の結果を受けた設計の推奨)、[exp004全課題結果](../../experiments/exp004_budget_control_local_edit/result.md#2026-10-24-文字列形式の実行終了と全129課題比較)、[提出の時間超過](../../experiments/exp004_budget_control_local_edit/result.md#2026-10-25-公式採点のタイムアウト)、[Budget-Aware V10](https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2?scriptVersionId=357955943)。公開LB 0.22は10月17日に版ID・提出IDと照合した値で、最新順位や今回の再現スコアではない。
- 利用する保存済み生成物とSHA: 下記4ファイル、固定した親config、公開課題と比較表を使う。SHAは今回ローカルで再計算して確認した。実験化時に同じ入力を当該実験の固定資料へコピーし、再照合する。
- 調査・実行時に確認する事項: 入力・出力ZIP・各パッチ・JUnit・traceのSHA、実機とモデル版、公式compile、生成条件の一致、課題別解決、得失、課題・全体の生成時間、時間切れ、引数エラー、ソース編集到達、出力上限による途中切断。未実測値は設計の未決事項ではない。
- 先行条件 / 依存: 固定4ファイル、公開129課題の修正前snapshot、指定モデル、公式wheelhouse、親の修復済み評価環境、保存済みexp001のパッチと採点証拠。入力欠損時は復元するまで該当工程を開始しない。exp004の追加実行・採否・完了、exp005の学習結果は依存ではない。
- 仮定: Assumption: 独自のskill呼び出し形式を使わず、既知の独立した検索をまとめ、要求と呼び出し元を確認することで、操作の往復を抑えながら解決数を増やせる可能性がある。時間短縮・精度改善・LB再現は未確認。

### 固定する参照版とファイル

参照Notebookは`flexonafft/gemma-4-budget-aware-coding-agent-v2`、V10、版ID `357955943`、提出ID `57139437`。
[採点版照合記録](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/budget_aware_scored_version.json)と[静的比較](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/comparison.json)を根拠にする。
`latest`を取得して置き換えない。以下の保存文字列から4ファイルを組み立て、内容を変えずにZIPへ入れる。Notebookセル自体は実行しない。

| ZIP内のパス | 保存資料 | SHA-256 |
| --- | --- | --- |
| `agent.yaml` | [保存文字列](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/budget_aware__agent.yaml.txt) | `680799291cc7d156d06fb7bfb5577f683ccc0d555b00e8ddb662d577f9bfa5e4` |
| `configs/sampling.yaml` | [保存文字列](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/budget_aware__configs__sampling.yaml.txt) | `571a934e89911734927533f1d36cbcc7b8d493592febe63b217e911cf7ed4926` |
| `eval_config.yaml` | [保存文字列](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/budget_aware__eval_config.yaml.txt) | `916cf6cb34a6cc3de39837fa72cac681599b9ac2a3ee0b893adadfd36474c531` |
| `prompts/system.md` | [保存文字列](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/budget_aware__prompts__system.md.txt) | `7f8dde62578a247ffbfc1a519b712ae65849fcfae1ee70c49e0628cab74cbef6` |

この4ファイルのうち、親の参照4ファイルから変わるのは`prompts/system.md`だけ。
親configのSHAは`0cb321ad13fc5a48197ecd08785ae5ddfdc281064aa657860cc58840b7d86bef`。
公開`data/raw/tasks.jsonl`は`e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6`。
[既存比較JSON](../../experiments/exp004_budget_control_local_edit/artifacts/comparison_exp001_full129_v7/comparison.json)は`c720d00c5f2b6bc83b51a7adf9329394ab536ebb517b774809e26aca71c75d83`、[課題別比較CSV](../../experiments/exp004_budget_control_local_edit/artifacts/comparison_exp001_full129_v7/paired_results.csv)は`c5909910bc75f4b6b3acefe59b4bd0c53252b7b4c8c29ed784c2f209a027764c`。
比較JSONの`baseline.scoring_source`が指す`exp003/.../common_rescore/budget_fit`はexp001パッチの300秒再採点であり、exp003のagent結果ではない。

## この候補が直接検証する仮説と範囲

- 上位仮説のうちこの候補が検証する範囲: 追加学習なし・公式toolsの単一agentで、Budget-Aware V10のpromptを一式使う推論手順の実用性。検索・編集復帰・要求確認それぞれの寄与の分離はしない。
- この候補の具体的な仮説: 参照版のモデル・生成予算と4ファイルを保持した候補が、公開129課題で保存済みexp001の54件を上回り、sandbox準備を含む全課題の生成時間を12時間以内に収められるか。
- 仮説が正しい場合に期待する観測: 55件以上が解決し、exp001に対する追加成功が失った成功を上回り、生成時間の合計が43,200秒以内になる。これは初回の開発評価で次段階に進める条件であり、因果効果・統計的有意性・公式LB改善の証明ではない。
- 仮説を棄却する観測: 入力・実装・採点が成立した全129課題で54件以下、または生成時間が43,200秒超なら、今回の固定構成は精度と時間を両立する条件を満たさない。時間だけ超えた場合は精度向上の仮説まで棄却しない。生成環境差・反復変動のためprompt一般の効果を棄却したとはしない。
- この候補だけで上位仮説を判断できるか: いいえ
- 上位仮説の判断に残る検証: 同じ環境で対照も新規生成した場合の差と反復変動、個別指示の寄与、他の推論手順、公式hidden評価での完走と改善。

## 入力・予測対象・出力・推論方法

- input: 当該課題の問題文、公式runnerが許可するヒント、修正前repository。公開の正解patch・採点用test_patch・他の課題結果はagentに渡さない。
- target / objective: 問題文の要求を満たす最小限の実装変更を作り、共通の採点環境で課題の必須テストに合格する。
- output: 最終patch、解決判定、全操作trace、生成時間、予算終了・呼び出し失敗・中断の記録。採点結果を次課題へ渡さない。
- loss: なし。追加学習・adapterの適用・検索器学習は行わない。
- decode / 推論方法: 同じGemma 4 31Bの単一agentが公式toolsを直接使う。V10 promptの全文を使用し、要約・追記・独自の言い換えをしない。先に要求を整理し、既知の独立した検索と局所読解をまとめ、編集・対象検証・最終diff・submitへ進む。
- 処理単位: 1課題・1修正前snapshot・1作業ツリー・初回attempt。全129課題を元の順序で処理し、課題間で会話・修正・検索結果を共有しない。
- 実装区分: 参照版の4ファイルと操作方法を保持し、省略する中核処理はない。このリポジトリ内の管理ラベルでは[faithful](../../docs/glossary.md#参照手法の実装区分)。公開開発評価の環境修復と記録処理はローカルの既存実装を使い、公開Notebookと実行環境まで完全同一と主張しない。

### 確定した設定

| 項目 | 固定値・実装 |
| --- | --- |
| モデル | `gemma-4-31b-it-qat-w4a16-ct`。Kaggle source `google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2`。追加adapterなし |
| sampling | temperature 0.2、top_p 0.95、最大出力8,192 token、thinking 4,096 token、include_thoughts true。参照にないseedは新設しない |
| 課題別上限 | 28 tool calls、8分、80 turns。公式runnerの計数・打ち切りを使用 |
| コマンド | 設定上240秒。promptの対象pytestには`timeout 150`、検証は最大2 callsという原文の指示を保持 |
| 公式tools | `run_command`, `read_file`, `edit_file`, `write_file`, `get_status`, `submit_patch`, `get_code_neighbors`, `search_similar_code`, `get_code_subgraph` |
| graph系3 tools | 宣言を削除せず、参照promptの使用しないという指示をそのまま保持 |
| 探索の制御 | 12回までに編集・20回以降は新規探索をしないというpromptの指示。検索拒否controllerや追加読解2回制限は実装しない |
| 編集 | 公式`edit_file`、新規ソースだけ`write_file`。2回の一致失敗後の一意一致assertを伴うinline Pythonは原文どおり許容。専用editorなし |
| 検証後 | 原文どおり`git diff`、`submit_patch`。追加の経路検証skillやagentは導入しない |
| 公開課題の採点 | 修復済み`repaired_v3`、課題パッチ検証の上限300秒。agent内の240秒/150秒と区別 |
| 実行環境 | 親のPython 3.12、L4×4、tensor_parallel_size 4、max_model_len 32,768、bfloat16。公式wheelhouse v29、adk-submission 0.2.13、swegemma 0.2.10、vLLM 0.19.1と公式Gemma parser。独自parser修正なし |

設定の正は実験化後の`config.yaml`とする。親configの`runtime.evaluation_environment`、vLLM、context cache、events compaction、公式wheelのSHAを継承する。
Dockerは親と同じ`gcr.io/kaggle-private-byod/python@sha256:37c64f7dd9c54116ecd1bcc88817c5469b88387388fade02bfa8bf3fc647d461`に固定。
入力は既にexp004で成立したv29 wheelhouse、評価wheel Dataset version 5、環境監査Dataset version 1を使い、内容を親configのSHAと照合する。exp004の再開Dataset・skill・専用editor・生出力診断用分岐は接続しない。

## 親実験からの差分

- 変更するもの: agent ZIPのsystem promptだけを上記V10全文へ置換する。推論手順の変更であり、このリポジトリ内の変更分類では`mechanism`。ローカルの公開評価では、すでに修復済みの環境と下記300秒の採点条件を明示して使用する。
- 固定するもの: 残る3ファイル、モデル、公式tools、sampling、課題別予算、全129課題・順序、1課題1初回attempt、評価環境・テスト・採点判定、公式parser。
- 再利用するコード / config / 生成物: [親inference](../../experiments/exp001_budget_fit_baseline/exp001_budget_fit_baseline_inference.py)のZIP生成・公式compile・モデル起動・課題実行・保存・再開・修復済み公開評価を再利用。保存済みexp001の300秒再採点とexp004 v7の課題別比較を参照する。exp004から再利用する場合も記録・再開など評価用処理に限り、agentの操作処理は移植しない。
- 新しく作るもの: 実験化承認後に、固定入力を持つconfig、候補ZIP、公開129課題の自己完結Notebook、課題別保存・時間集計・履歴対照との比較記録を作る。今は実験番号・実験フォルダ・実装を作らない。

## 最小の反証可能な検証

- 検証方法: 候補1構成をKaggleで全129課題・各1回生成し、同じ`repaired_v3`と300秒上限で採点する。保存済みexp001の各patch・課題ID・採点条件を照合して得失を集計し、exp004 v7も補助的に並べる。最初から本比較へ進み、時間予測用の試走や小さいprompt変更の比較を先に挟まない。実装のcompile・入力契約確認は本比較の成立確認として行う。
- variant / config / fold / booster数: 新規候補1構成・初回129生成。学習、fold、boosterなし。反復0回。独立したSuperAgent条件、短縮予算条件、専用editor追加条件は作らない。
- control再学習: 学習なし。対照の再生成もなし。保存済みexp001が修復前に生成されたことを明示し、今回の差をprompt変更の因果効果とはしない。元patchが揃い採点条件だけ不一致なら、同じCPU評価で保存patchを再採点して揃える。対照の生成環境差を隠して`comparable`扱いにしない。
- 実行資源と依存関係: KaggleのL4×4・offline・指定モデルを使う。実行開始時の利用可能quotaとNotebook上限を確認し、確定した資源制約に従う。既存のexp005を停止しない。所要時間の事前予測を実行可否の根拠にしない。CPUの保存patch再採点は条件照合上必要な場合だけ行う。

### 評価・保存・時間の集計

1. 元の129課題のID・順序・入力SHA、生成設定、4ファイルのSHA、モデル・wheel・Docker・GPUをmanifestへ固定する。公開の参照解と採点用test_patchは生成sandboxから隔離し、生成後の独立した採点でだけ使う。
2. 各課題の開始を生成前に保存し、patch・結果・trace・時間を終了ごとに保存する。再開は未開始課題だけ。同じ開始済み課題を再生成して良い結果に置き換えない。課題の時間切れ・操作予算枯渇時に保存されたpatchも採点する。
3. 分母は129固定。最終的に採点できるpatchがない中断課題は未解決として残す。未開始課題が残る間は途中結果であり、完了した129課題比較とはしない。基盤障害・計時欠測があれば、その影響と解決数の下限を報告し、成功判定は保留する。
4. primaryは解決数と解決率。exp001比の追加成功・失った成功・同時成功、repository別件数を保存する。空patch数、初回編集到達、引数エラー、時間切れ、tool calls、応答token数は解釈用の補助値で、これだけで採否を決めない。課題別失敗を読んで実行中にpromptを調整しない。
5. 全課題のsandbox準備開始からagent終了までの時間を合算し、課題patchの採点時間を除く。共通準備、中断した試行、再開時の追加準備を別項目で記録し、公式予算から除外できる根拠がない時間は合計確認に加える。欠測を0秒にしない。NotebookのAPI上の実行時間、submissionの採点待ち時間とは分ける。
6. 分割実行しても生成時間を通算する。129課題すべての必要時間が確認でき、保守的に集計した合計が43,200秒以内で初めて公開課題の時間条件を満たす。全129課題が揃う前にこの合計を超えたら時間条件の不成立は確定するが、精度比較のため同じ設定・初回attemptを保持して未開始課題を継続できる。時間超過を避けるため課題を除外したり、その場で5分へ変更したりしない。
7. 課題別8分、Kaggle側の実行制限とquotaに従い、独自のNotebook早期打ち切り・課題開始締切は新設しない。実行中断後の記録を保持し、追加実行の承認範囲と残る資源を確認する。公開129課題の成立だけでhiddenの課題数・難度での完走を保証しない。

## 成功条件と停止条件

- primary指標: 公開129課題の解決数。主な参考対照は固定した保存済みexp001の54/129。
- 成功条件: 採点と比較が成立し、55/129以上、かつ上記の全課題生成時間が43,200秒以内。これを次の採用判断・公式評価検討へ進める初回条件とし、1件差でも統計的に確立した改善とは表現しない。対照再採点で54件から変化した場合は閾値を黙って変えず、評価の不一致として理由を照合する。
- 必須guard: 固定4ファイル一致、全129課題と初回attempt保持、正解非露出、公式parserと公式tool計数、同じ採点環境、課題間の状態非共有、生成時間の通算、欠測・失敗除外なし。形式エラー0件は要求しない。
- 成功時の次段階: 解決の得失と時間の余裕、履歴対照との条件差を提示し、採用・完了と公式評価の要否をユーザーが判断する。今回の依頼はバックログと設計確定までであり、実験化・Kaggle実行・submissionは行わない。実験化後も実際のsubmissionには明示承認が必要。
- 失敗時の停止範囲: 54件以下なら今回の固定候補を改善根拠として採用することは勧めず、追加の指示調整を自動反復しない。55件以上で時間だけ超えた場合は、得た精度と実測時間を根拠に別の予算設定を次候補として提案できるが、本候補へ混ぜない。精度と時間の両方が不成立ならexp001を基準に保つ提案をする。実験status・上位仮説の支持/棄却は自動確定しない。
- 判断不能時の次の確認: 入力破損・環境不成立・公式経路と異なる実装・計時欠測を具体的に示す。同じ保存patchの再採点や保存時間の照合で解消できる範囲を先に直し、原因調査を繰り返して本比較を先送りしない。対照の新規生成や反復が必要なら、その追加比較で判断する問いを示し別途扱う。

## 実行しないこと

- 禁止する代替実装、proxy、同一OOF上の救済探索: V10を要約したpromptへの置換、SuperAgentとの再混合、exp004 skill・controller・専用editorの移植、12/20回でのツール拒否、独自parser修正、5分・4,096出力・2,048 thinkingへの同時短縮、追加学習、外部事例検索、複数agent、特定課題向け分岐、失敗課題だけ再生成、正解patchの参照、評価課題の除外は禁止。本候補は学習しないためOOFは作らない。
- 壁打ちで採らなかった案と理由: exp004の時間だけ短縮する案は、精度が保存済みexp001を下回った構成を次の土台にする根拠が弱い。SuperAgent単独条件はV10と主要指示が共通するため初回には増やさない。専用editor単体の効果は未確定なので、独自editorを残す混成案も初回には加えない。小さな指示を1つずつ試す案は、ユーザーの「多少まとめる」方針と今回の構成比較に合わせて採らない。

## リスク

- leakage / validation: 公開129課題は繰り返し使った開発評価であり、独立したCVではない。保存済みexp001と新候補の生成環境・実行日・乱数は異なる。共通採点はこの差を消さない。[検証方針](../../docs/03_validation.md)と[評価比較](../../docs/evaluation_comparison.md)に従い、比較条件と主張範囲を保存する。
- hidden test: 公開LB 0.22は参照版の過去の結果で、再現を保証しない。公開データや修復処理を提出ZIPへ混ぜず、未知の課題ID・repositoryにも公式toolsで対応する。公開129課題が12時間以内でも公式hidden完走は別途確認する。
- runtime / memory: 8分の課題別上限は全課題12時間以内を保証しない。検索の一括実行は出力量を増やす可能性があり、call数の減少だけを時間短縮とみなさない。モデル・contextのメモリ条件は親を固定し、OOM時にモデルや精度を無断変更しない。
- 再現性: 参照版の強い指示には「空patchは常に0」「不確かでも編集する」など、既存分析で一般化できない表現もある。今回は全文再現を優先して保持し、事実として支持したとは扱わない。改善して見えても指示を事後に削除・追加して同じ条件の結果にしない。SHA不一致時は止めて参照版を復元する。

## 未決事項

- なし

## 判断履歴

- 2026-10-17: 採点版Budget-Aware V10とSuperAgent V1を照合し、exp001とモデル・tools・sampling・制限が一致しpromptだけ異なることを確認。当時は実行済みexp004候補の結果確認を優先した。
- 2026-10-25: exp004の42/129と公式提出の時間超過を受け、公式toolsとBudget-Aware V10を次の土台として推奨。exp004の追加原因調査を設計判断の前提にしないというユーザーの指摘を反映した。
- 2026-10-25: バックログ作成・設計確定の依頼により、親exp001、V10全文、候補1構成・129初回生成、保存済み対照、採点300秒、元の課題別生成予算、解決数と全課題12時間による判断を確定。P1・未決事項なしとし、既存3候補は再開条件付きのP4を維持。exp004の採否・完了やexp005の契約は変更しない。

## 次セッションへの引き継ぎ確認

- 固定するものを一意に説明できる: はい。採点版4ファイルのSHA、モデル版、生成設定、公式tools、実行環境、129課題・初回attemptを固定した。
- 変更するものを一意に説明できる: はい。親のagent ZIPではsystem promptだけをV10全文へ置換する。公開の採点上限300秒と修復済み環境は対照の既存比較へ合わせる。
- 最小検証と停止条件を一意に説明できる: はい。新規候補129生成、保存済みexp001との履歴比較、55件以上かつ全生成43,200秒以内を初回の成功条件とし、精度・時間・実行不成立を分ける。
- 実行しないことを一意に説明できる: はい。exp004固有処理、予算短縮、学習、検索追加、別候補・反復の自動追加を禁止した。
- 未決事項が明示されている: はい。なし。入力の取得とquotaは先行条件、精度・時間・生成物SHAは実行時の確認事項に分けた。
