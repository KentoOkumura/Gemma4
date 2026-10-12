# exp001_budget_fit_baseline 要件と実装方法

## 実験化の入口・引き継ぎ・承認

- 2026-10-09の依頼原文: 「budget_fit_baselineを実装してください」
- 移行元: `backlog/budget_fit_baseline.md`。状態は設計可能・実験化未承認、未決事項なしであり、今回の依頼を実験化承認として扱う。
- 上位仮説: HYP-20261009-01。親実験なし。比較基準の測定であり、改善比較ではない。
- 以下の移行元全文は承認前の判断を含む履歴である。現在の承認は実装・実験化と、2026-10-09の「実行してください」に基づく契約内のKaggle評価まで。実際のsubmissionと採否・完了の判断は含まない。
- 未決事項: なし。Notebook上限・quota・実機・入力の利用可否とパッケージ版は実行前に確認する事項。

## 判断履歴

- 候補の判断履歴を下の移行元全文に保存した。
- 2026-10-09: 今回の実装依頼を受領。固定構成と評価条件を変更しない。

- 2026-10-09: ユーザーの「実行してください」により、1構成・全129課題のKaggle評価実行を承認。

- 2026-10-09: version 1の環境失敗を修復するため、公式starterのcontainer imageを固定しPython 3.12と照合する。エージェント4ファイルと公式wheelは不変。実装差分の修正であり、仮説・評価条件を変更しない。

- 2026-10-10: ユーザーの「それで進めてください」により、評価環境の修復、CPUによる全129課題の参照解・空パッチ再評価、その後の同じエージェント構成によるGPU再生成と採点を承認。以下の修復後の契約を現行とし、元のversion 2の記録は保持する。提出と実験完了の判断は別。

- 2026-10-10: ユーザーの「GPU再生成に進む前に本当に必要か判断してください」により、GPUの開始前に必要性を判断する。既存パッチの評価にはモデル推論は不要であり、残る評価環境の修復とCPU再採点を先行する。生成中の環境不備を解消した条件での新たな生成性能を測る必要がある場合にGPU再生成を検討する。

- 2026-10-10: 残る12件の原因確認後、ユーザーが「CPUでの修復・再監査」へ「進めてください」と指示した。以下の追加修復と、同じ129課題のgold/empty再監査を実行する。GPU開始は含まない。

- 2026-10-10: CPU監査version 6の残る3件を確認後、ユーザーが「両環境で確認して再監査する（推奨）」を選択。`fastapi_14186` の同じテストをPydantic v1/v2の両環境で実行して全必須nodeの実際の合格を確認する判定へ改訂し、Richの2件のPygmentsを調整してCPU再監査を行う。以下の「version 6後の追加修復」を現行とする。

## 2026-10-10改訂: 評価環境の修復と再実行

- 参照4ファイル、モデル、tools、prompt、sampling、予算、課題129件と順序は維持する。修復は公開開発評価の生成・採点環境に適用し、提出ZIPには入れない。変更した公開環境の値からhidden LBを計算できるとは主張しない。
- CPUの `exp001_budget_fit_baseline_audit.py` / `.ipynb` を追加する。Notebookは自己完結とし、共通の検証関数は `studies/exp001_gold_failure_analysis/build_audit_notebook.py` でinferenceの定義から展開する。Kaggle上で参照解と空パッチを各129件、独立した新しいsandboxで検証する。
- sandboxはNotebookのsite-packagesを継承しない。固定wheelの別環境を用い、`workspace/src`、`workspace`、テスト依存の順に探索する。通常のpytest plugin自動読込を止め、configに指定したanyio・HTTP fixture・inline-snapshotなどのpluginを有効にする。pytest本体、Pygmentsと追加テスト依存はconfigに固定し、全wheelのSHAを照合する。
- 公式verifierと生成pytest.iniの `-p no:anyio` を取り除く。テスト関数・assertion・goldパッチは変更しない。JUnitの失敗・error・欠損・全skip・必須node欠損を引き続き不合格とする。
- `rich_3486` のPython条件によるskipは、固定したtest_patch SHA、node、skip理由、Python版をすべて照合し、残る必須nodeがすべてPASSするときだけ許容する。Pydanticの両環境での判定は以下の追加修復に従う。skipしたnodeをPASSへ書き換えない。その他のskipの扱いは公式のまま。この差分も公開評価条件として保存する。
- CPU監査は全課題のgold/empty合否、JUnit、import先、依存版、snapshot・wheel・修復sourceのSHAを保存する。新たな環境障害があれば同じ監査工程で修復する。テストがgoldでも通らない理由と、emptyでも通る課題を明示し、分母129は変更しない。
- CPU監査の証拠と生成環境が一致することを確認する。GPU再生成の必要性の判断では、先に保存済み129件のパッチをCPUで再採点する。旧生成条件と修復後の採点条件を併記し、修復後に生成した性能と混同しない。GPUを実行する場合は監査結果を再利用し、末尾ではgold/emptyを繰り返さない。環境・課題・テストが変わった場合は監査を取り直す。前回パッチの再採点を今回の初回生成へ混在させない。
- 実行証拠は旧version 2、修復後CPU監査、修復後GPU生成を区別してmetricsへ保存する。実装や実行の進捗はSESSION_NOTESを正とする。

### 残る12件に対する追加修復

以下はversion 6で実行した修復。後続の設定は次節を参照する。

- ujson 5.10.0とorjson 3.11.3を固定wheelで追加する。Python 3.12向けwheelの利用可否を確認し、元のJSONレスポンステストを実行する。
- 共通依存へHTTP fixture用packageを混在させず、Requestsだけにpytest-httpbin・httpbin・Brotliを導入する。FastAPIのAccept-Encodingをテストが期待する条件に揃える。
- config内の識別子 `default`、`requests`、`rich_modern`、`pydantic_v1` は4種類の隔離した依存セットを指定する。各セットのrequirements、plugins、wheelファイルとSHAを保存する。これらはこの実装の設定用識別子である。
- 共通のPygments 2.13.0を維持し、追加調査で新しい配色を必要としたRichの6課題だけ2.20.0へ切り替える。`fastapi_14186` ではPydantic 1.10.24を使用し、Pydantic v1を要求する必須テストを実行する。各課題への対応はconfigに固定し、他の課題への退行は全129課題の再監査で確認する。
- 契約で許容済みのRichのskipは、test_patch SHA・node・理由・Python版の照合を維持する。照合済みのskipを判定用のXMLコピーからだけ除き、名前の前方一致で別の合格nodeまで不合格にならないようにする。保存JUnitとテスト・assertionは変更しない。残るnodeの欠損・skip・失敗は不合格のままとする。
- `requests_6757` の有効であるべきクライアント証明書だけを、元の鍵・subject・issuer・用途・CAで再発行する。元証明書と置換証明書のSHA、有効期間をconfigへ固定する。秘密鍵はKaggle inputへ入れない。意図的に期限切れのサーバー証明書、gold/test patch、assertion、TLS検証は維持する。
- 修復の受け入れ条件は、依存・証明書・skipの回帰確認、CPU/GPUの共有修復source一致、エージェント4ファイル不変、同じ129課題のgold/empty再監査の証拠保存。local smokeだけで環境修復や課題合格を完了として扱わない。

### version 6後の追加修復

- `rich_3296` と `rich_3469` はPygments 2.18.0へ切り替える。新しいMonokai配色を保ち、Python lexerの空白tokenが変わった2.19以降を避ける。他の4課題は2.20.0、共通依存は2.13.0のまま。configの `rich_218` は追加する隔離依存セットの設定用識別子であり、合計5種類となる。
- `fastapi_14186` の公式採点用pytestコマンドだけを、Pydantic 1.10.24と2.12.3でそれぞれ実行する。同じ修正とテストを使い、test_patch SHAを照合する。エージェントが通常実行するテストコマンドはこの追加採点処理へ変更しない。
- 両環境の生JUnit・import先・依存版・終了コード・SHAを保持する。判定用JUnitは両環境の実際の合格を集め、許可した6つの条件付きskipだけを、別環境で同一classname・パラメータ付きnodeが合格した場合に除く。skipを合格へ書き換えず、原本は維持する。
- 一方の環境の不成立・終了コード非0・失敗・error・結果欠損・全skip・理由の不一致・別環境にも合格がないskipを不合格とする。残る必須nodeの判定には元の公式verifierを使う。この課題の判定方法は公式の単一環境と異なるため、修復後の公開評価条件へ明記し、LB相当と呼ばない。
- 同じ129課題のgold/emptyを再監査し、version 6からの新たな不合格を確認する。エージェント4ファイル、モデル・prompt・sampling・予算・課題分母は維持する。

### 保存済み129パッチのCPU再採点

- 承認済みの「修復と保存済み解答のCPU再採点」を、自己完結した `exp001_budget_fit_baseline_rescore.py` / `.ipynb` で行う。GPU・モデルinput・モデルサーバー・新しい解答生成を使わず、公式 `verify_task` へversion 2の各パッチをそのまま渡す。
- 元の全checkpointのSHAを照合し、公開課題の順序、129件の初回attemptの終了、各パッチ本文・SHAを固定する。Kaggle入力には生成済みパッチと元実行の参照だけを保存し、参照解・採点テスト・生成traceは含めない。空パッチや時間切れだった解答も除外しない。
- 全129件のgoldが通ったversion 7の監査を再利用する。監査再利用時には、課題とsnapshot・公式wheel・Python・verifier・共有11修復関数・全環境設定を照合する。監査の保存先とcache SHAだけを比較対象から除く。gold/emptyのテストは再実行せず、参照解を含まない合否だけをコピーする。
- 各パッチは独立した新しいsandboxで検証し、JUnit・テスト出力・import先・依存版・SHAを保持する。受け入れ条件は同じ129パッチの採点結果・元結果からの課題別変化・終了状態の保存と再計算。個別の失敗・errorは分母から除かず、集計を止めない。
- 元の31/129件と生成条件を保持し、修復後の採点値は別の実行証拠へ記録する。新たな生成性能、反復変動、CV、LBと同一視しない。代表値と採否・完了の更新はユーザーの判断後に行う。

## 2026-10-10改訂: 初回の公式提出

- ユーザーの「提出してください」により、説明済みのCPU提出Notebook準備・実行と、その出力ZIPの公式提出を承認。採点監視とsubmission refに対応するLB記録も行う。実験の採用・完了判断とは区別する。
- `exp001_budget_fit_baseline_submission.py` / `.ipynb` を追加し、固定configから元と同じ4ファイルのZIPだけを作る。全4ファイルとZIP全体のSHAが保存済みの提出物に一致することを実行時に確認する。CPU・internet無効・モデルinputなしで実行する。
- 提出Notebookは公開課題のID・順序・件数・SHA、snapshots、生成済みパッチ、監査cache、修復wheelを入力に要求しない。公式コンペ接続はmetadataに保持するが、ZIP生成処理はコンペinputを読み込まない。採点用inputへの差し替えでも同じZIPを出力する。
- 既存の129課題のGPU再生成、参照解・空パッチ評価、保存済みパッチの再採点は再実行しない。公開評価環境の修復は提出ZIPに含めず、公式採点はKaggle側の環境で行われる。
- Kaggle上でCPU Notebookの終了、実行source/configとmanifest、rootの `submission.zip` の存在・SHA一致と静的検証を確認してから提出する。kernel/version/出力名を固定し、提出前後の一覧と応答からsubmission refを一意に特定する。同じsubmitを不確かな応答だけで繰り返さない。
- 提出別CV欄には対応する保存解答のCPU再採点値を評価条件付きで記録する。元の実験代表CVは保持する。Public LBは実際の採点値のみ記録し、未採点を0や公開評価値で補わない。採点失敗・未完了も記録する。

## 手法契約

問題文・ヒント・修正前snapshotを入力し、指定Gemmaの単一エージェントが修正パッチを出力する。損失・追加学習なし。1課題に1作業ツリーと1会話を作る。参照の4ファイルをUTF-8本文のSHA-256で照合し、生成設定・tools・制限・プロンプトを保持する。実装区分はfaithful（このリポジトリ内の管理用ラベル）。省略機構なし。改善効果、hidden評価、反復変動は判断できない。

## 実装方法

- 正の編集対象は `exp001_budget_fit_baseline_inference.py`（Jupytext percent形式）と `config.yaml`。生成した同名ipynbに設定、入力確認、ZIP、公式compile、推論、採点、環境確認、集計を展開する。学習Notebookは作らない。
- 設定から4ファイルを生成し、本文SHAを照合する。実行imageは公式starterのdigestを `runtime.kaggle.inference` で固定し、Python 3.12をpip前に確認する。公式wheelは保存済み版のSHA・installed versionを固定し、公式 `compile_submission` と `Evaluator.evaluate_task` を使用する。
- 公式runnerへ渡すTaskとcontextでは参照解・採点テストを空にする。採点には元Taskを使用する。公式のtwo-container pipelineを保持し、編集・decodeは独自実装しない。
- official subprocess sandboxの終了前にJUnitをコピーするだけの保存処理を追加し、テストのコマンド・結果・成功判定は変更しない。準備、モデル推論、検証の実測時間を分けて保存する。
- 全モデル推論を終えた後、goldと空パッチをそれぞれ独立したsandboxで公式 `verify_task` により確認する。参照解を推論会話・作業ツリーへ渡さない。
- 1構成・1巡・全129課題。課題ごとにstarted/resultを原子的に保存し、未完了と終了済みを区別する。初回attemptを主集計に固定し、中断した課題の再試行は別attemptへ残す。再開時は課題・設定・source・入力内容・モデル・パッケージ・GPUのmanifestを照合する。
- 再開入力は `runtime.resume_dir` に取得済みcheckpointまたは接続した過去Kaggle outputのartifactsディレクトリを指定する。入力内容の同一性を確認後にコピーする。課題途中の推論再開は行わず、初回中断を保持する。再試行の自動選択や成功したattemptへの置換は行わない。
- 共通のcompile・setup不備では中断してエラーを保存する。課題固有の失敗・時間切れ・空パッチは分母から除かない。GPUはL4×4、internet無効。モデル起動前に実機・wheel・snapshotsを確認する。
- Notebookセッション上限は実行前に確認し、`runtime.notebook_time_limit_hours` に記録する。公式の合計12時間予算を代入しない。未知のままモデル処理を始めない。確認した上限を全課題の完走予測に用いず、課題単位checkpointで中断に備える。
- 参照構成の保持、入力非露出、初回attempt、固定分母、再開の不一致拒否、公式APIへの引数を実験テストで検証する。モデル・公式採点のフル実行はKaggleだけで行う。
- 提出ZIPは4ファイルだけを含む。公開IDや課題集合のSHAは開発評価Notebookのみに使い、ZIPへ含めない。hidden推論の課題列挙はhostの公式評価器が担当する。少数の架空課題による検証は集計・記録のテストであり性能評価ではない。

## 探索幅とpivot判定

初回の基準値測定なのでparameter探索などの変更classは該当なし。追加の発想・調整は行わず、まず契約の全課題評価を成立させる。成功・反証・判断不能に応じた次の行動、残る上位仮説の検証は移行元の成功条件を参照する。

## 再現性・リスク

参照に存在しないsampling seedは追加しない。逐次実行でモデルsamplingのみ確率的であり、deterministic anchorにはしない。課題、4ファイル、公式wheel、モデル、入力tree、生成パッチ、ZIP、実装source、版、GPUをmanifestへ保存する。Kaggle packageを正のsourceから生成しbootstrapの一致を検証する。公開開発評価とLBは別のものとして扱う。予算超過、context上限、編集引数解析、公開環境の依存不備のリスクは移行元に保存した。

## 受け入れ基準

- 手法契約・系譜・移行元全文が保持され、参照4ファイルが一致する。
- `check-exp`、`test-exp`、`validate-exp`、ZIP静的検査とpackage検証が通る。
- Kaggleで公式compileを通り、全129課題の初回attemptのパッチ・採点証拠・環境確認が保存される。
- 欠落・未完了を含む129件の分母とrepository別集計を再生成できる。
- 実測結果・実行範囲・限界をresultとmetricsへ記録し、ユーザーへ採否・完了判断を渡す。静的検査だけで性能評価の完了とはしない。

## 移行元候補の全文（承認前の履歴）

# Budget-Fitを再現する最初のベースライン

- 候補名: `budget_fit_baseline`
- 状態: `設計可能・実験化未承認`
- 対応する上位仮説: `HYP-20261009-01`
- 関連する上位仮説: なし
- 作成日: 2026-10-09
- 最終更新日: 2026-10-09
- 依頼原文: 「ベースラインを作成するバックログを作成してください。」
- 期待する成果: 保存済みBudget-Fit Single Agentと同じエージェントを構築し、公開129課題の開発評価と課題別の実行証拠を得る。後続実験の比較基準として使えるかをユーザーが判断できる状態にする。
- 親実験 / 比較対象: 親実験なし。[現行の比較基準](../../backlog/KAGGLE_DIRECTION.md#現行の比較基準)も未成立。公開Budget-Fitを再現対象とし、初回は1構成の基準値測定を行う。他参加者のスコアを同条件の対照値にしない。
- 優先度: P1
- 優先度の理由: 自分の環境での解決数・失敗内容がなく、変更案の効果を比較できない。まず全課題の基準を測り、探索不足、編集失敗、時間切れ、評価環境の不備のどれに対処するかを決める。進行中の実験・既存候補はない。
- `backlog/KAGGLE_DIRECTION.md` の対応箇所: [検証中の仮説](../../backlog/KAGGLE_DIRECTION.md#検証中の仮説)、[未着手バックログ](../../backlog/KAGGLE_DIRECTION.md#未着手バックログ)。

## 観測事実と根拠

- 実測済みの事実: このリポジトリでは課題129件とID重複なしを確認済み。モデル推論・課題採点・Kaggle提出は未実施。保存済みNotebookを静的に読み、単一エージェント、追加学習・adapterなし、4ファイルの構成を確認した。以下の公開結果は参加者の報告であり、この環境の実測ではない。
- 根拠ファイル / 一次資料: [公開Budget-Fit](https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent)、[保存済みNotebook](../../docs/notebooks/gemma-4-developer-agent/verracodeguacas__gemma-4-agent-budget-fit-single-agent/gemma-4-agent-budget-fit-single-agent.ipynb)、[metadata](../../docs/notebooks/gemma-4-developer-agent/verracodeguacas__gemma-4-agent-budget-fit-single-agent/kernel-metadata.json)、[検証方針](../../docs/03_validation.md)、[データ仕様](../../docs/04_data.md)、[公式評価](../../docs/official/evaluation.md)、[初期調査](../../docs/surveys/gemma4-validation-submission_20261009.md)。
- 利用する保存済み生成物とSHA: 下表で固定する。SHA-256は2026-10-09に計算。学習済み重みや過去実験の予測はない。
- 調査・実行時に確認する事項: 公式評価器・wheelhouse・モデルの版とSHA、Kaggleの実際のGPU名・台数・メモリ・Notebookセッション上限、quota残量、設定が評価器へ渡ること、各課題の環境判定・解決可否・時間・呼び出し回数・エラー、生成ZIPと各成果物のSHA。資源の確認はpush前と起動時、設定の確認は公式compileと実行ログ、数値は課題別ログから行う。未実測を理由に別構成や少数課題の性能評価へ置き換えない。
- 先行条件 / 依存: Kaggle Notebookから公式コンペデータのtasks・snapshots・graphs・embeddings・sandbox・依存wheel、指定Gemmaモデル、公式wheelhouseを読めること。大規模データとモデルはローカルに揃っていないため、取得済みの小ファイルだけでローカルフル評価を始めない。資源・入力が利用できるまでモデル推論は実行できない。
- 仮定: Assumption: 公開Budget-Fitはこのリポジトリでも比較基準にできるが、動作と解決率は未確認。公開NotebookのZIP生成成功、作者の完走報告、タイトル中のスコアは、この候補の成功証拠にはならない。

| 固定する入力 | SHA-256 |
| --- | --- |
| 保存済みBudget-Fit Notebook | `9f17d9f4ecd6c267a37bf0321f62d5762f0b598d8205b0efc63eb1dda709deee` |
| 同Notebookのmetadata | `fa4692a21748508553f73d4a07cae4aa7427716bcfdcd97ed493954ba07c9ced` |
| `data/raw/tasks.jsonl` | `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6` |

公開Notebook内の`FILES`から静的に抽出したUTF-8本文のSHA-256は次のとおり。ZIPの圧縮後バイト列のSHAとは区別する。

| 再現するエージェント内のファイル | 本文のSHA-256 |
| --- | --- |
| `agent.yaml` | `680799291cc7d156d06fb7bfb5577f683ccc0d555b00e8ddb662d577f9bfa5e4` |
| `configs/sampling.yaml` | `571a934e89911734927533f1d36cbcc7b8d493592febe63b217e911cf7ed4926` |
| `eval_config.yaml` | `916cf6cb34a6cc3de39837fa72cac681599b9ac2a3ee0b893adadfd36474c531` |
| `prompts/system.md` | `475cc9b7fcc0dc295532f5cb5e1928f26a491f501837ad08b1c79bdbe1a3eaa4` |

関連する公開比較は、[Ayush Thakurの129課題比較と反復変動](../../docs/discussions/gemma-4-developer-agent/gemma-4-developer-agent-746250-gemma-4-agent-experiments-sampling-thinking-time-limits-and-tool-ablations.md)、[環境修復後の124課題比較](../../docs/discussions/gemma-4-developer-agent/gemma-4-developer-agent-747168-stronger-models-barely-beat-gemma-4-31b-in-this-harness-teacher-comparison-on-12.md)、[yiyu0716の31課題・129課題比較](../../docs/discussions/gemma-4-developer-agent/gemma-4-developer-agent-747696-time-budget-and-thinking-gemma-4-coding-agent-experiments.md)を参照する。分母・環境・制限が異なる数値は本候補と直接比較しない。

## この候補が直接検証する仮説と範囲

- 上位仮説のうちこの候補が検証する範囲: 後続の探索・編集・検証手順の変更と比較するため、Budget-Fitの基準となる課題別結果を作る。改善効果そのものの比較は含まない。
- この候補の具体的な仮説: 保存済みBudget-Fitを改変せずに公式評価器で動かし、公開129課題のパッチ生成と採点、環境エラーを含む結果を追跡可能な形で記録できる。
- 仮説が正しい場合に期待する観測: 公式compileを通り、実際のモデル推論から生成したパッチが評価される。全129件の終了状態と証拠が揃い、課題別結果から主指標と内訳を再集計できる。
- 仮説を棄却する観測: 入力・環境が正常でも参照構成の互換性や実行上の不備によりパッチ生成・評価が成立せず、同じ構成の基準結果を作れない。環境不足による実行不能は仮説への反証と区別する。解決数の低さだけで追加学習なしの方式全体を棄却しない。
- この候補だけで上位仮説を判断できるか: いいえ
- 上位仮説の判断に残る検証: 基準結果に基づき選ぶ変更案との同条件比較、僅差の再評価、公式hidden課題への転用。今回の候補で反復変動や手法間の優劣まで検証済みにしない。

## 入力・予測対象・出力・推論方法

- input: 公開129課題の問題文・利用可能なヒントと、base commit時点のリポジトリ。推論時に参照解`patch`・採点用`test_patch`を露出させない。実際の課題提示方法は公式評価器に従う。
- target / objective: 課題ごとにソースコードを修正し、公式評価器によるテストに合格すること。
- output: 課題IDに紐づく生成パッチ、採点結果、実行ログ。提出形式の動作確認用に`agent.yaml`をルートに持つ`submission.zip`も作成する。ZIP作成自体を課題解決と数えない。
- loss: なし。追加学習・教師データ生成・LoRAは行わない。
- decode / 推論方法: 指定Gemmaモデルによる単一エージェント。固定プロンプトで検索・読解・編集・対象テスト・パッチ確定を進める。12回目までの編集はプロンプト上の指示であり、独自の強制制御を追加しない。下表の設定を維持する。
- 処理単位: 1課題・1リポジトリsnapshot・1エージェント実行。課題間で作業ツリーや会話を共有しない。
- 実装区分: 参照Notebookのエージェント4ファイルと推論設定を保持し、その周囲に評価・記録を実装する。`faithful`（参照手法の中核を保持する、このリポジトリ内の管理用ラベル）。

| 項目 | 固定値 |
| --- | --- |
| モデル | `gemma-4-31b-it-qat-w4a16-ct` |
| エージェント / adapter | 単一 / なし |
| `temperature` / `top_p` | `0.2` / `0.95` |
| `max_output_tokens` | `8192` |
| `thinking_budget` / `include_thoughts` | `4096` / `true` |
| `max_time_minutes` / `max_tool_calls` | `8` / `28` |
| `max_turns` / `timeout_seconds` | `80` / `240` |
| ツール宣言 | `run_command`、`read_file`、`edit_file`、`write_file`、`get_status`、`submit_patch`、`get_code_neighbors`、`search_similar_code`、`get_code_subgraph` |

グラフ3ツールは宣言に残したまま、公開プロンプトが利用を抑制する構成を保持する。宣言自体の削除は別の実験になる。`top_k`やモデルsamplingのseedなど、参照構成にない生成パラメータを追加しない。`thinking_budget`は宣言値であり、実際の評価器・推論サーバーでの対応状況を記録する。

## 親実験からの差分

- 変更するもの: 新規実験のため親との差分はない。公開構成をリポジトリの設定・Notebook・実行証拠の管理へ組み込み、評価対象を公式starterの少数課題例から固定129課題へ広げる。プロンプトや生成パラメータは変更しない。
- 固定するもの: 上記の参照Notebook・課題集合・エージェント4ファイル・モデル・制限。[検証方針](../../docs/03_validation.md)の分母、環境確認、課題別集計。実装時に固定した公式パッケージ版は評価途中で変更しない。
- 再利用するコード / config / 生成物: 保存済みBudget-Fitの`FILES`、[公式Getting Started](../../docs/notebooks/gemma-4-developer-agent/ryanholbrook__getting-started-gemma-4-developer-agent/getting-started-gemma-4-developer-agent.ipynb)のサーバー起動・Evaluator呼び出し、リポジトリのNotebook準備・ZIP静的検証・実験記録コマンド。
- 新しく作るもの: 実験化承認後に、契約・設定、ZIP生成と全課題評価を行うinference Notebook、環境確認と課題別結果の保存・集計処理、対象実験のテストを作る。設定値は`config.yaml`を正とし、生成する4ファイルが上記本文と一致することを検証する。学習Notebookは不要。

## 最小の反証可能な検証

- 検証方法: 4ファイルの一致、公式compile、正解を推論入力に渡さないことを確認し、最初のフル評価をKaggleで行う。全129課題でエージェントのパッチ生成と公式のパッチ適用・テストを実行する。正解パッチ・空パッチによる環境確認は独立した作業ツリーで行い、課題別に併記する。必要な動作確認は入力・起動・記録の不備を直すために限り、2件や31件の成功率で本評価を代用しない。
- variant / config / fold / booster数: エージェント1構成、固定config 1組、全129課題を1巡。foldとboosterは該当なし。初回は性能比較用の別構成や設定探索を追加しない。
- control再学習: なし。追加学習せずに基準を測る。僅差の後続比較で必要になった時点で基準の再実行を検討し、初回1巡から分散や統計的優位を主張しない。
- 実行資源と依存関係: [project.yml](../../project.yml)のKaggle L4×4・internet無効を使用し、課題は逐次実行する。push前のquota確認と実機確認は[kaggle-platform](../../.agents/skills/kaggle-platform/SKILL.md)に従う。入力・パッケージ・実際のNotebook上限を確認し、課題ごとに結果を永続保存する。完了済み課題と未着手課題を区別して再開し、途中まで推論した課題の中断も記録する。再試行は別attemptとして残し、成功した回だけを主集計へ混ぜない。

参照構成の8分は課題ごとの上限であり、全課題が上限まで実行しても公式の合計12時間に収まる保証ではない。公開129課題の開発評価と非公開課題の公式採点は別に扱う。初回は実測したセットアップ・パッチ生成・検証の時間を分けて保存し、時間予測だけの予備実行や、その予測を根拠とした構成縮小は行わない。Notebook制約で中断した場合も主分母は129件を維持する。

## 成功条件と停止条件

- primary指標: 解決数 / 129。repository別の解決数、時間切れ、空パッチ、編集・適用・採点エラー、実測時間とツール呼び出し回数を補助情報として記録する。
- 成功条件: 参照構成の一致と公式compileを確認し、モデル推論を実際に実行した全129件の終了状態・生成パッチ・採点証拠を記録する。課題別結果から主指標とrepository別集計が再現でき、環境由来の判定不能も明示される。既存の自分の対照がないため、任意のスコア閾値や他者のPublic LBの再現は成功条件にしない。環境エラーや解決数0も隠さず、比較基準に使える範囲をユーザーへ提示する。
- 必須guard: 参照解と採点テストの非露出、全129件の固定分母、原構成との一致、未完了・環境エラーの明記、採点証拠と集計の一致。実装後は対象実験の`check-exp`・`test-exp`、公式compile、ZIP静的検証を行う。一般的な運用規約は[AGENTS.md](../../AGENTS.md)に従う。
- 成功時の次段階: 結果・実行証拠・未解決事項をまとめ、基準としての採用と実験完了をユーザーに判断してもらう。失敗内容に応じた後続候補は別に提案する。現時点の承認はバックログ化だけであり、実験化・実行・提出は含まない。将来の実験化承認もKaggle submission承認とは区別する。
- 失敗時の停止範囲: 入力欠損、GPU不一致、公式compile不成立、参照構成の不一致、正解露出があれば性能評価へ進まない。個別の環境エラー・時間切れは課題の終了状態として残し、主分母を維持する。共通の起動・評価基盤の不具合で全課題を判定できない場合は実行を止めて原因を記録し、低精度と区別する。
- 判断不能時の次の確認: 実行不備は固定構成のまま原因を確認し、修復内容と影響課題を保存する。プロンプト・ツール・生成設定を変える必要があれば本候補の再現から外れるため、契約を改訂してユーザー確認を得る。全課題への試行が未完了、または評価不能の原因・対象が未整理の間は成功としない。既知の環境エラーを含む記録を比較基準に使うかは、影響範囲を示してユーザーに判断してもらう。

## 実行しないこと

- 禁止する代替実装、proxy、同一OOF上の救済探索: 別モデル、LoRA、解析エージェント追加、グラフツール削除、独自編集処理、時間制限・sampling変更、公開参照解を使う推論、失敗課題の除外、成功した再試行だけの採用を禁止する。OOF（学習に使わなかったfoldへの予測）は本候補では作らない。少数課題・パッチ形式だけの検査・ZIP生成成功を全課題評価の代わりにしない。
- 壁打ちで採らなかった案と理由: 公式starterは評価器実装の参照に留め、先頭2件だけの動作確認を基準値にしない。yiyu0716 v19やRomanの複数エージェント構成は有効性を否定せず、単一構成の基準がない初回には混ぜない。設定の総当たりと追加学習は、失敗内容がない段階で実験を広げるため今回の対象外とする。他参加者の124件集合は自分の環境での確認なしに継承しない。

## リスク

- leakage / validation: [検証方針](../../docs/03_validation.md)に従う。129課題は反復調整に使う開発評価であり、独立した汎化性能ではない。環境監査で使う正解を、推論用作業ツリー・会話・ログ経由でモデルへ渡さない。
- hidden test: 非公開リポジトリへの転用と公式スコアは未検証。採点用ZIPに公開課題のID・正解・開発用入力パスを埋め込まない。作成したZIPの静的検査だけでhidden実行成功と判断しない。
- runtime / memory: 課題上限と全課題予算は[公式評価](../../docs/official/evaluation.md)の区別に従う。8分・28呼び出しという組合せの完走性は自分の実測で確認する。長い会話のcontext超過、編集引数の解析失敗、公開課題の依存関係不備が結果に影響し得る。
- 再現性: 公開Notebookの最新更新へ自動追従せず、保存済みファイルのSHAを基準にする。推論・パッケージ・入力・実行環境の版を保存する。1巡から実行間変動を推定せず、後続比較で必要な反復を行う。成果物の保存先と記録責務は[AGENTS.md](../../AGENTS.md)に従う。

## 未決事項

- なし

## 判断履歴

- 2026-10-09: 公開Notebook・Discussionの調査で、単一エージェントのBudget-Fitを最初の比較対象として提案した。ユーザーは「学習方針」を「実験方針」へ訂正しており、追加学習を前提にしない。
- 2026-10-09: 公開129課題を開発評価に使う既存方針を確認した。実験・提出の実績はない。
- 2026-10-09: ユーザーのバックログ作成依頼に基づき、直前に提案したBudget-Fitの固定構成で本候補を作成した。承認範囲は候補の記録まで。仮説IDをリポジトリ全体で検索して未使用を確認し、HYP-20261009-01を発行した。実験番号の採番、実装、Kaggle実行、提出は行っていない。

## 次セッションへの引き継ぎ確認

- 固定するものを一意に説明できる: はい。参照Notebook・課題集合・4ファイルのSHAと設定表を参照する。
- 変更するものを一意に説明できる: はい。参照エージェントを変更せず、公式評価器による全課題評価と証拠保存を実装する。
- 最小検証と停止条件を一意に説明できる: はい。1構成・129課題の初回評価、公式compile、環境確認、課題別記録の一致を確認する。
- 実行しないことを一意に説明できる: はい。追加学習・別構成・設定探索・実際のsubmissionは対象外。
- 未決事項が明示されている: はい。設計上の未決事項はなし。資源の利用可否・版・精度・実測時間は調査・実行時の確認事項とする。
