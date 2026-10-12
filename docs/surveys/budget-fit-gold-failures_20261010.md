---
title: exp001 参照解不合格課題の原因調査
date: '2026-10-10'
types:
- analysis
hypotheses: []
experiments:
- exp001_budget_fit_baseline
topics:
- validation
- harness
status: final
summary: CPU監査version 7の全129参照解合格と保存パッチの再採点version 1を照合。解答を変えず31件から54件が合格、退行0件。既存解答の評価にGPU再生成は不要。
---

# exp001 参照解不合格課題の原因調査

作成日: 2026-10-10

生成パッチの成功・失敗まで含む後続の分析は[公開データEDAとexp001の成功失敗分析](gemma4-public-eda-exp001-errors_20261010.md)を参照する。当時未確定だったテスト時間切れ2件についても、未修正の無限ループが残る処理を特定し、保存関数を使う局所CPU確認を記録した。以下の監査時点の記録と採点値は保持する。

このレポートはversion 2の55件の原因調査と、修復後CPU監査version 5の12件の追加調査を保存する。現在の原因は[残る12件の確認](#修復後cpu監査version-5に残る12件)、GPU開始前の判断は実験の[result.md](../../experiments/exp001_budget_fit_baseline/result.md#gpu再生成の必要性)を参照する。以下の最初の調査はversion 2時点の記録であり、後続実行と区別する。

追加修復後のCPU監査version 7が終了し、全129参照解が合格した。同じ保存解答のCPU再採点version 1では54/129件が合格し、元の31件から23件が合格へ変わった。合格から不合格への変化はない。Pydanticの両環境での判定はユーザーの承認に基づく公開評価条件の変更で、公式の単一環境での値やLBと同じとは扱わない。最新の結果は[result.md](../../experiments/exp001_budget_fit_baseline/result.md#保存済みパッチのcpu再採点version-1)、再採点条件は[現在の契約](../../experiments/exp001_budget_fit_baseline/requirements.md#保存済み129パッチのcpu再採点)を参照する。

全1,561 checkpointファイルと実行source/config、全129パッチの元とのbyte一致、合格54件の実際の必須JUnitとsnapshot内のimport先を照合した。採点処理は全件終了したが、未合格には収集・内部エラーとテスト時間切れも含む。必要な実装名の欠落、構文・未定義名・引数不整合、Richのproperty setter欠如を確認した。テスト時間切れ2件の根本原因は未確定。全件finishedを、全テストの正常終了と扱わない。検証コードは [inspect_completed_rescore.py](../../studies/exp001_gold_failure_analysis/inspect_completed_rescore.py)、異常終了の抽出は [inspect_rescoring_errors.py](../../studies/exp001_gold_failure_analysis/inspect_rescoring_errors.py)。

既存解答の評価と環境修復の確認はCPUで達成したため、現在の目的にGPU再生成は不要と判断した。一方、修復後の環境で新たに生成する性能を後続候補と同条件で比較する場合には再生成が必要。解答を変えていない今回の増加をモデル改善として扱わない。GPUの判断は[result.md](../../experiments/exp001_budget_fit_baseline/result.md#gpu再生成の必要性)、実行案内は[SESSION_NOTES.md](../../experiments/exp001_budget_fit_baseline/SESSION_NOTES.md#現在の作業)を正とする。

## 結論

参照解が通らない55件について、単に失敗として除外せず、保存済みJUnit・テスト出力・公式wheelの実装・参照修正を照合した。課題別に観測された失敗理由をすべて整理できた。Requestsでは修正したリポジトリではなくNotebookの既存packageを読み込む問題があり、RichではPygmentsの色とIPythonのlexerプラグインが採点テストの期待と異なる。非同期plugin無効化と、Python条件でskipされたテストを必須として不合格にする問題もある。

既存の31/129件と28/71件は当時の環境での観測値として保持する。修復後の課題評価は未実施であり、71件を最終的な比較集合として確定しない。原因の記録と、環境を修復して参照解・空パッチを再評価する工程を区別する。

## 調査目的

ユーザーが「55件すべての原因を環境不備と断定してはいない」という説明に対し、原因を調べる必要があると指摘した。既存の大まかな分類では、モデルの修正能力と採点環境の不成立を十分に区別できない。後続比較の前に、55件の失敗を具体化する。

## 対象と証拠範囲

- 対応する上位仮説: なし
- 対象実験: `exp001_budget_fit_baseline`、Kaggle version 2。
- 入力データ・生成物: 公開 `tasks.jsonl`、全129件の参照解評価、55件の不合格JUnit・テスト出力、入力manifest、swegemma 0.2.10のwheel。参照解として保存したパッチは全129件で公開データの `patch` と一致する。
- 評価方法: 保存済み実行証拠の照合、公式実装の読解、Requests・Pygments・IPython関連packageを同じ版にそろえたCPUでの動作確認。モデル推論を追加していない。
- このレポートからは判断できないこと: 修復後に各課題が実際に合格するか、修復後のエージェント解決率、LB、非公開採点環境の同様の不備。CPU確認のPythonは3.14.5で、元実行の3.12.13を完全に再現したsandbox実行ではない。

## 実験構成・モデル説明

親実験なし。問題文と修正前snapshotを入力し、参照Budget-Fitの単一エージェントがソース修正を生成する。追加学習はなく、全129課題の初回評価を行った。今回の調査は生成済み結果の原因確認であり、モデル・prompt・tool・sampling・パッチ・採点結果を変更していない。構成の正本は[config.yaml](../../experiments/exp001_budget_fit_baseline/config.yaml)、契約は[requirements.md](../../experiments/exp001_budget_fit_baseline/requirements.md)。

## 分析結果

件数は課題単位で、重複する問題がある場合も主な失敗理由で1件として数える。34件の依存欠損は最初の収集エラーで分類したため、別の欠損が同じ課題に併存することがある。

| 観測された失敗理由 | 件数 | 根拠と修復時の確認 |
| --- | ---: | --- |
| `inline_snapshot` 欠損 | 27 | テストimportで `ModuleNotFoundError`。必要なテスト依存を導入して再確認する |
| `dirty_equals` 欠損 | 7 | 同上。1つのimportエラーを解消しても、後続の別エラーがないとは限らない |
| HTTPXのAPI不整合 | 1 | `httpx_3672` のテストは `httpx.Stream` を使うが実行中moduleには存在しない。参照修正は `src/ahttpx/` なので、歴史的なpackage名とimport先の対応も確認する |
| RequestsのHTTPテスト用fixtureが準備されない | 8 | `httpbin` fixtureが自分自身に依存して失敗。基になるfixtureを提供するpytest pluginが利用できていない |
| Requestsの修正先のコードを読まない | 4 | `src/requests/` の参照修正を適用しても旧動作。既存Requestsの関数で同じ失敗を再現し、tracebackにもsite-packagesのパスがある |
| Richの色・lexerの不一致 | 5 | Pygmentsのテーマ色と、PythonをIPythonとして選ぶpluginの動作がテストの期待と違う。元実行の版をそろえたCPU確認で再現 |
| 非同期pytest pluginの無効化 | 2 | FastAPIのasyncテストに「async def functions are not natively supported」。公式verifierとpytest.iniは `-p no:anyio` を指定 |
| Python条件によるskipを必須テスト不合格とする | 1 | `rich_3486` はPython 3.11以降で意図的にskipするテストがあり、採点器がそのnodeのPASSを要求 |

### Requestsの12件

- fixture失敗8件: `requests_7505`、`requests_7502`、`requests_7433`、`requests_7328`、`requests_6757`、`requests_6629`、`requests_6589`、`requests_6592`。`requests_6757` にはTLSテスト証明書の期限切れもある。
- import不整合4件: `requests_7205`、`requests_7309`、`requests_7427`、`requests_7315`。`requests_7309` と `requests_7427` の失敗tracebackは `/usr/local/lib/python3.12/dist-packages/requests/utils.py` を指し、`requests_6757` にも既存packageのtraceがある。すべての課題でimportパスを直接採取したわけではない。

公式 `swegemma/sandbox/subprocess.py` は `PYTHONPATH` にworkspaceのルートだけを指定する。`swegemma/harness/container_setup.py` はSubprocessManagerではeditable installとテスト依存導入を省略する。`src/requests/` がPythonの探索対象に入らず、既存Requestsへ流れる条件になっている。

Requests 2.32.4のCPU確認では、空のnetrc認証情報、Content-Typeの不正パラメータ、先頭の二重スラッシュ、proxyのドメイン境界について、保存済み失敗と同じ動作を再現した。対応する参照修正はそれらを修正する内容なので、「参照修正が間違っている」と結論付ける根拠にはならない。

### Richの6件

`rich_3064`、`rich_3130`、`rich_3296`、`rich_3469`、`rich_3782` は色またはlexerの違い。Pygments 2.20.0のemacsテーマは空白を `bbbbbb` にするが、テストは `000000` を期待する。monokaiのnamespace keywordは `ff4689` だが、テストは `f92672` を期待する。

Pygments・IPythonのみを導入した確認ではPythonのlexerが選ばれた。元実行manifestにある `ipython_pygments_lexers 1.1.1` を追加すると、`banana.py` の `import this` がIPythonのlexerとして選ばれ、保存済み失敗を再現した。色・lexerは参照修正とは別の依存環境の影響と判断できるが、修復後の課題全体の合格は未確認。

`rich_3486` は別の問題。`test_traceback_finely_grained_missing` はPython 3.11以降でskipするという公式test_patchの指定に従ってskipされた。通常のpytest結果は20 passed、1 skipped、終了コード0だったが、公式verifierは追加・変更したテストnodeすべてのPASSを要求して不合格にしている。テスト本体を変更して合格させる修復は行わない。

### FastAPIの2件

`fastapi_15763`、`fastapi_15785` の非同期テストが実行できていない。anyio自体は導入されているが、公式verifierのコマンドと生成pytest.iniがanyio pluginを無効化している。プラグインを有効にする方針と、公式採点条件への差分を記録してから再確認する。

## 解釈

- 支持されたこと: 公開評価には、テスト依存・moduleの探索先・lexer plugin・pytest plugin・skip判定の影響がある。55件の不合格を、そのままエージェントの修正能力不足として解釈できない。
- 否定されたこと: 「参照修正の選択を間違えたために55件が失敗した」という説明。保存した全参照修正が公開データと一致している。
- 未解決: 修復後の参照解・空パッチの課題別合否、修正したコードが実際にimportされること、歴史的HTTPXのpackage名、TLS証明書などの併存問題。依存版を変更して最初の失敗を消しても、全課題が合格する保証にはしない。

元の31/129件は実行結果として残すが、信頼できる全課題の修正能力の比較基準としては暫定とする。71件は当時の参照解と空パッチの合否による補助集合であり、修復できない55件として固定した集合ではない。また、同じ環境はエージェントが作業中に実行するテストにも影響する。保存済みパッチの再採点と、修復した環境での生成からの再実行は異なる問いを測る。

## 修復後CPU監査version 5に残る12件

全12件の参照解評価のJUnitとimport確認を取得し、保存済みchecksumに一致することを確認した。全件で修正対象のsnapshot内のpackageを読み込んでおり、前回のRequestsのimport先不整合はこの12件の失敗理由ではない。元のgold/test patch・JUnit・評価結果は変更していない。

| 確認した原因 | 件数 | 課題 | 修復時に必要な処理 |
| --- | ---: | --- | --- |
| JSON用の依存欠損 | 2 | `fastapi_14962`、`fastapi_14964` | 隔離環境へujsonとorjsonを追加し、依存版・wheelを固定する |
| Pygmentsの色とtoken分類の不一致 | 6 | `rich_4070`、`rich_4079`、`rich_3942`、`rich_3782`、`rich_3296`、`rich_3469` | 2.13への一律固定を見直し、snapshotが期待する描画結果と依存条件を照合する。IPythonのplugin混入は引き続き防ぐ |
| Brotli導入でHTTPヘッダーが変化 | 1 | `fastapi_14356` | HTTP fixtureのため導入したbrotlicffiをFastAPIのテスト環境から隔離する |
| Pydanticの版による必須テストskip | 1 | `fastapi_14186` | Pydantic v1を要求する対象テストの実行条件を準備する。v2でskipされた結果をPASSとはしない |
| 条件付きskipの修復に残る名前の前方一致 | 1 | `rich_3486` | 許容したskipが、合格した別nodeの判定へ再び混入しないよう修復する |
| クライアント証明書の有効期限切れ | 1 | `requests_6757` | 有効であるべきクライアント証明書を更新する。意図的に期限切れのサーバー証明書とテストのassertionは維持する |

### 依存関係の局所再現

Pygmentsの2.13.0〜2.20.0の8版を、IPythonを含まないPython 3.12.13の隔離環境で比較した。Monokaiのnamespace/operatorの色は2.13〜2.15が `f92672`、2.16以降が `ff4689`。この6件の保存JUnitは後者を期待するが、監査では前者が出力された。Pythonの `import this` の空白も、2.13では `Token.Text`、2.19以降では `Token.Text.Whitespace` に分類され、Emacsの背景上の描画色が変わる。古いsnapshotの別課題との整合は修復後に再確認する必要があり、すべての課題に同じ版を当てれば通るとは未確認である。

HTTPX 0.28.1はbrotlicffiなしでは `Accept-Encoding: gzip, deflate`、brotlicffi 1.2.0.2を入れると `gzip, deflate, br` を出力した。`fastapi_14356` の12件のassertion失敗と12件のsnapshotの後処理エラーは、この `br` の追加による差分を示す。モデルや参照解によるheader処理の変更が原因とは扱わない。

### 必須テストとskipの判定

`fastapi_14186` は49件PASS、3件skipで、assertion失敗はない。必須の `test_model_description_escaped_with_formfeed` の2パラメータは `requires Pydantic v1` でskipされる。環境はPydantic 2.12.3を固定しており、必要なテストの実行条件が揃っていない。skipを無条件で許容する解決ではなく、対象の依存条件を準備する必要がある。

`rich_3486` は20件PASS、1件skip。許容した `test_traceback_finely_grained_missing` を必須node一覧から除いても、公式 `_node_matches_requirement` がこの名前を合格済みの `test_traceback_finely_grained` と前方一致させるため、修復後のguardも不合格になる。実際のJUnitを使って現在の判定がFalseとなることを再現した。メモリ上の確認用XMLから、契約で許容済みのskipだけを除くと、残る必須nodeの判定はTrueとなる。元の保存JUnitや採点結果にはこの変更を適用していない。これは先に作成したskip修復の不足である。

### TLS証明書

`requests_6757` が使用する `tests/certs/mtls/client/client.pem` の有効期限は2026-03-13 18:35:04 UTC。実行日の2026-10-10には期限切れで、サーバーがクライアント証明書を検証する際に `SSLV3_ALERT_CERTIFICATE_EXPIRED` となっている。公開snapshot内の証明書をOpenSSLで読み、失敗traceの使用パスと照合した。

同じテストのサーバー証明書は意図的に期限切れで、クライアント側は `verify=False` を使う。CA証明書は2044年まで有効。有効なサーバー証明書も2043年まで有効である。したがって、すべての証明書を更新したりTLS検証を無効化したりせず、クライアント証明書だけを対象にする。

### この調査で確認していないこと

今回の失敗を説明する原因は全12件について確認できたが、修復後の全課題の合格は確認していない。依存を変えた後に別の失敗や既存課題の退行がないことは、CPUの参照解・空パッチ監査で確認する必要がある。旧エージェントパッチの再採点、新たなモデル推論、LBの評価も行っていない。数値・証拠SHAの正本は `metrics.json.evidence.evaluation_environment_repair.remaining_failure_analysis`。

調査コード: [残る12件の証拠取得と分類](../../studies/exp001_gold_failure_analysis/inspect_remaining_failures.py)、[保存JUnitと証明書の確認](../../studies/exp001_gold_failure_analysis/probe_remaining_dependencies.py)、[依存版の比較](../../studies/exp001_gold_failure_analysis/compare_dependency_versions.py)、[package動作の確認](../../studies/exp001_gold_failure_analysis/probe_package_behavior.py)。生の結果は `experiments/exp001_budget_fit_baseline/artifacts/remaining_failure_analysis_v5/` の `analysis.json`、`details.json`、`local_probes.json`、`dependency_version_probes.json`。

## 関連ファイル

### 2026-10-10の追加確認: GPUを開始する必要があるか

CPU監査version 5で全129件の参照解と空パッチの処理終了を確認した。合否の正本は実験metrics内の `evidence.evaluation_environment_repair.runs.audit_v5`。旧不合格から合格へ変わった課題がある一方、旧合格から不合格へ変わった課題もあり、環境修復は未完了である。集計・全課題結果・manifestのSHAと課題一致を照合した。この判断時点では個別JUnitの取得は途中で失敗していたが、その後の追加調査では残る12件の取得を完了した。時系列はSESSION_NOTESを参照する。

ユーザーの「GPU再生成に進む前に本当に必要か判断してください」への判断は、保存済みパッチのCPU再採点を先行し、全129件のGPU再生成を直ちに必須としないこと。公式 `verify_task` は既存パッチを受け取れるため、再採点にモデルサーバーは不要。生成時の環境と採点時の環境を併記すれば、旧解答の合否を新しい採点環境で確認できる。

生成中の影響には具体的な証拠もある。旧traceで `fastapi_14371` は `pytest tests/test_request_params/test_file/test_list.py` がdirty_equals欠損で終了コード2となり、`fastapi_14583` は `pytest tests/test_pydantic_v1_v2_01.py` がinline_snapshot欠損で終了コード2となった。採点だけの問題だったとはいえないが、再生成によって解決するとも断定できない。新しい環境で生成する性能を比較基準として必要とする段階で再生成を検討する。詳しい判断は実験[result.md](../../experiments/exp001_budget_fit_baseline/result.md#gpu再生成の必要性)、解析コードは[assess_regeneration.py](../../studies/exp001_gold_failure_analysis/assess_regeneration.py)を参照する。

### 証拠と再確認コード

- 実験の [result.md](../../experiments/exp001_budget_fit_baseline/result.md) / [metrics.json](../../experiments/exp001_budget_fit_baseline/metrics.json)
- 調査コード: [JUnit・参照修正照合](../../studies/exp001_gold_failure_analysis/inspect_gold_failures.py)、[依存動作のCPU確認](../../studies/exp001_gold_failure_analysis/reproduce_dependency_behavior.py)、[課題別原因の集計](../../studies/exp001_gold_failure_analysis/summarize_causes.py)
- 生の課題別証拠: [詳細JUnit抽出](../../experiments/exp001_budget_fit_baseline/artifacts/gold_failure_details_v2.json)、[依存動作の確認結果](../../experiments/exp001_budget_fit_baseline/artifacts/gold_failure_dependency_reproduction.json)、[原因・課題ID・証拠SHA](../../experiments/exp001_budget_fit_baseline/artifacts/gold_failure_causes_v2.json)。これらは生成物でGit保存対象ではない。
- 公式実装: `data/external/wheelhouse/swegemma-0.2.10-py3-none-any.whl` の `harness/container_setup.py`、`harness/verification.py`、`sandbox/subprocess.py`。固定wheelのSHAは実験configと分析JSONに保存。

再実行はリポジトリルートから行う。元のKaggle出力と公開tasksが必要で、モデル推論は含まない。

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python studies/exp001_gold_failure_analysis/inspect_gold_failures.py
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run --isolated --no-project --with requests==2.32.4 --with Pygments==2.20.0 --with ipython==7.34.0 --with ipython-pygments-lexers==1.1.1 python studies/exp001_gold_failure_analysis/reproduce_dependency_behavior.py
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python studies/exp001_gold_failure_analysis/summarize_causes.py
```

## 次のアクション

評価環境の修復、全参照解の確認、同じ保存パッチのCPU再採点と全証拠の照合は終了した。保存解答の再採点を比較基準に採用するか、修復後の環境で基準と候補の新たな解答生成を比較するかをユーザーが判断する。

2026-10-10にユーザーが環境修復、CPU監査、その後の同じ構成・同じ129課題のGPU再生成を承認し、その後GPU開始前に必要性を判断するよう指示した。判断の経緯は[requirements.md](../../experiments/exp001_budget_fit_baseline/requirements.md#2026-10-10改訂-評価環境の修復と再実行)、進捗は[SESSION_NOTES.md](../../experiments/exp001_budget_fit_baseline/SESSION_NOTES.md)を参照する。

保存済みパッチの再採点はモデル推論不要。生成中のテスト環境まで修復した場合の性能を測るには、同じ修復環境で基準・候補を比較する必要がある。今回の分析から基準の採用・実験完了・Kaggle提出は決定しない。
