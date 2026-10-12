---
title: Gemma 4 公開データEDAとexp001の成功失敗分析
date: '2026-10-10'
types:
- analysis
hypotheses: []
experiments:
- exp001_budget_fit_baseline
topics:
- public-data
- error-analysis
status: final
summary: 公開129課題とexp001全traceを照合。環境修正後54件合格・75件不合格。全失敗の個別原因を記録し、時間切れ2件の無限ループと問題文・採点文言の不一致1件を確認した。
---

# Gemma 4 公開データEDAとexp001の成功失敗分析

作成日: 2026-10-10

## 結論

公開129課題では、exp001の同じ生成パッチを修正済み評価環境で採点すると**54件合格、75件不合格**だった。元の31件から増えた23件は評価環境による変化であり、モデルの改善ではない。空パッチでも合格する2件を除く診断集計は52/127件。公開開発評価の値であり、未使用の検証データやPublic LBの性能ではない。

成功は具体的な問題文から局所的に直せる課題に集中した。参照修正20行以下では48/81件が合格した一方、100行超では1/16件だけで、その1件は空パッチでも合格する。Richでは短い表題とissueリンクだけから修正箇所を推測する課題が多く、別の機能を直してしまう失敗が目立つ。

失敗75件を、問題文・参照修正・実際の生成パッチ・ツール操作・JUnit（テスト結果XML）に対応付けて[個別に記録した](#失敗75件の個別原因)。9件は空パッチ、8件は再現・調査コードまたはdummyだけで本体が未変更だった。編集が予算超過で拒否された事実、必要なAPIの未実装、対象の取り違え、互換性の破壊を区別した。以前未確定だったテスト時間切れ2件には、未修正の無限ループがあることを局所的なCPU確認でも裏付けた。

**少なくとも1件は問題文と採点条件が食い違う。** `fastapi_14479` は問題文に指定された修正後の文言を実装したのに別の文言を要求されて失敗した。75件を一括してモデル能力不足と解釈しない。

![公開課題の構成とexp001の成功失敗](../images/exp001-public-error-analysis/success-failure-overview.png)

## 対象と評価条件

- 対応する上位仮説: なし
- 対象実験: `exp001_budget_fit_baseline`。生成はKaggle version 2、同じ保存パッチの再採点はCPU version 1、参照解・空パッチの監査はCPU version 7。
- 評価単位: `instance_id`で特定される1課題。repository単位の補助集計を行い、全体のresolution rate（合格課題数を全課題数で割った値）を主に扱う。
- 生成時の入力: 問題文と修正前repository。出力はソース修正パッチ。追加学習なし、Gemma 4 31Bの単一エージェント。設定は[config.yaml](../../experiments/exp001_budget_fit_baseline/config.yaml)。
- 分析時だけ、公開参照修正 `patch` と採点テスト `test_patch` を使う。参照ファイル数や修正行数は事後分析用であり、hidden課題の推論にそのまま使える特徴ではない。
- 修正済み環境では全129参照解が合格する。ただしPydanticの複数環境での判定など公式単一環境との差分があり、[評価契約](../../experiments/exp001_budget_fit_baseline/requirements.md)を前提とする。
- 全129 IDの順序・一意性・パッチ不変、元実行2,315ファイルと再採点1,561ファイルのSHA-256を照合した。元の[参照解不合格調査](budget-fit-gold-failures_20261010.md)を再利用し、生成をやり直していない。

## 公開データのEDA

EDAは探索的データ分析を指す。公式から取得した `data/raw/tasks.jsonl`（Git管理外）の全行を再集計した。データ全体のsnapshot・graph・embedding等の役割は、同じtasks SHAに基づく[ホスト提供データの内容と用途](gemma4-host-data-guide_20261010.md)を参照する。今回新たに全snapshotを取得・走査したわけではなく、課題本文・パッチ・保存trace内のコードを分析した。

| 項目 | 観測結果 | 分析上の意味 |
| --- | --- | --- |
| 課題数 | 129、ID重複0、問題文完全重複0 | 全件を分母に保持する |
| repository | FastAPI 67、Rich 48、Requests 13、HTTPX 1 | FastAPIとRichで89.1%。HTTPXの成功率を一般化できない |
| 列 | instance_id、repo、base_commit、problem_statement、hints_text、patch、test_patch、created_at | 必須列の欠損なし。追加ヒントは全129件空 |
| 修正前commit | repositoryとcommitの組は127 | 独立な129コードベースではない |
| 課題作成日時 | 2023-07-29〜2026-06-20 | 課題のcreated_at。取得日や学習時期とは区別する |
| 問題文長 | 最小42、中央値418、90百分位1,801.4、最大10,095文字 | トークン数ではない。PR定型文やURLも含む |
| 参照修正 | ファイル数中央値1、90百分位4、最大26 | 複数ファイルの整合が必要な課題がある |
| 参照修正行数 | 追加と削除の合計で中央値12、90百分位127.2、最大12,714 | 最大値はUnicodeデータ追加等を含み、最小限必要な実装量ではない |
| 表題と参照先のみ | 19件、合格4件 | 先頭行を除きURL・issue番号・Fixes等を取り除くと本文が空になる、という機械的基準 |
| コードブロックあり | 18件、合格13件 | 具体例を含む課題の成功が多い。ただし難易度やrepositoryの交絡がある |

同じ修正前commitを共有するのは `rich_3882` / `rich_3894` と `requests_6629` / `requests_6589`。後で学習用と評価用に分ける場合は、少なくともこの依存関係を考慮する必要がある。現在は全件を開発に利用済みであり、OOF（対象課題を学習に使わず予測した検証結果）としては扱わない。

短い問題文の代表は `rich_3944` の「fix fonts」。本文はNerd Fontに関係するissueへの参照が中心で、agentはSVGのfont-familyを変更したが、採点対象は私用Unicode文字のセル幅だった。`rich_4079` の「Inline table code」でも、Markdown表内コードの色を直す代わりにTableの改行仕様へ進んだ。長さは単なる難易度ではなく、修正対象を識別できる情報の量にも関係している。

## 成功と失敗の傾向

### リポジトリ別

| repository | 合格 | 不合格 | 合格率 |
| --- | ---: | ---: | ---: |
| FastAPI | 29/67 | 38 | 43.3% |
| Rich | 14/48 | 34 | 29.2% |
| Requests | 10/13 | 3 | 76.9% |
| HTTPX | 1/1 | 0 | 100.0% |
| 全体 | 54/129 | 75 | 41.9% |

Requestsの13課題はすべて参照修正20行以下だった。Requestsの率が高い理由をrepository自体の性質だけに求めず、課題規模も併せて解釈する。空パッチでも通る2件は `fastapi_14851` と `fastapi_14077`。元評価で空パッチが通った `requests_6644` は修正後環境では空パッチ不合格で、agentの修正による合格として区別できる。

### 修正規模と問題文

| 事後分析用の条件 | 合格/課題数 | 合格率 |
| --- | ---: | ---: |
| 参照修正20行以下 | 48/81 | 59.3% |
| 21〜100行 | 5/32 | 15.6% |
| 101〜500行 | 1/11 | 9.1% |
| 500行超 | 0/5 | 0.0% |
| 参照修正1ファイル | 47/91 | 51.6% |
| 参照修正2ファイル以上 | 7/38 | 18.4% |
| 問題文200文字以下 | 8/38 | 21.1% |
| 201〜500文字 | 11/31 | 35.5% |
| 501〜1500文字 | 26/43 | 60.5% |
| 1500文字超 | 9/17 | 52.9% |

**空パッチでも通る課題を除くと、100行超の参照修正は0/15件。** 参照修正が大きいほど必要な実装が必ず大きいとは限らないが、この実行では広い機能追加・変更を最後まで揃えられていない。生成パッチの変更行数は最大142行だった。

問題文長の傾向はrepositoryによって異なる。Richでは200文字以下が3/27件、200文字超が11/21件。FastAPIではそれぞれ4/10件と25/57件で、差は小さい。「問題文を長くすれば改善する」という因果効果は測っていない。

### 成功例でできている処理

| 課題 | 具体的な修正 | 成功から読み取れる範囲 |
| --- | --- | --- |
| requests_7205 | netrcの空tupleをanyで検査し、空認証を送らない | 本文に現象と原因があり、分岐の局所修正で解決 |
| fastapi_14360 | parameter modelへ渡す辞書キーをfield.nameからaliasへ揃える | 値の取り出しと入力検証の間の不一致を修正 |
| rich_3518 | add_rowが自動追加するColumnへhighlightを伝える | 足りない設定伝播を1か所で補える |
| requests_6644 | PreparedRequestのpath生成で先頭slashを正規化 | 参照解とは別ファイルでも合格できる。参照解の完全模倣は必要ない |

### 修正対象と操作の到達点

失敗75件の内訳は、空パッチ9件、非空だが参照修正対象ファイルを1つも変更しない18件、一部だけ変更23件、すべて変更25件。ファイル一致は正しさの必要十分条件ではない。実際に `requests_6644` は参照解と異なるファイルを変更して合格した。一方、個別のコードを読むと、再現コードだけを残した課題や無関係な処理を変更した課題を確認できる。

9件の空パッチのうち7件では28回のtool予算を使い切り、編集が `BudgetExceeded` で拒否されていた。`fastapi_15800` は最後の許可された編集でも置換対象が見つからず、再試行できなかった。残る `rich_2943`、`rich_3105` は生成時間切れで空パッチになった。

空ではなくても、`requests_6629` は調査用scriptを10本残してから本体の編集を拒否された。`requests_6757` は `dummy.txt` しか作っておらず、必要な `is_urllib3_1` が存在しない。「非空パッチを必ず提出する」というpromptの条件だけでは有効な修正を保証しない。

tool上限に達した41件の合格は9件、達していない88件は45件だった。生成時間切れ15件はすべて再採点でも不合格。これらは難しい課題ほど探索が長くなる影響も含み、予算を増やせば解決するという効果を示すものではない。tool履歴上の呼び出し数には拒否された操作も含まれるため、上限到達は実行結果の `tool_calls` で判定した。

## 失敗原因をどこまで確認できたか

### 評価環境で説明できる失敗

元の98不合格のうち23件は、同一パッチのまま環境修正後に合格へ変わった。合格から不合格へ戻った課題はない。元の参照解失敗55件の依存欠損・import先・plugin等は[既存の調査](budget-fit-gold-failures_20261010.md)を参照する。

生成時のtraceには46課題でImportError系の文字列を観測した。ただしこの抽出には第三者依存欠損と実装名の欠落が混在する。これを46件の失敗原因とは数えない。環境修正で生成途中のテスト結果が変わる可能性は残り、保存パッチの再採点から修正済み環境での新規生成性能は決められない。

### 実装によりテスト開始前に止まる失敗

再採点の失敗は、pytest終了コード1が60件、収集エラーの2が12件、内部エラーの3が1件、テスト時間切れの124が2件。収集・初期化で止まる13件では、従来の第三者依存欠損と違い、必要なmodule/APIが実装されていないか、生成変更が実装を壊している。

- `fastapi_14099`: `finally` の構文が不正でrouting.pyをimportできない。
- `fastapi_14609`: importを除いた `may_v1` を参照し続けNameError。
- `fastapi_14306`: `route=self` を渡す側だけを変え、受け側の引数に追加していない。
- `rich_3777`: setterのないpropertyへconstructorから代入し、Console生成自体が失敗。pytest pluginで見えるエラーも、原因はagentの変更にある。

その他の失敗は、未実装の機能・通っていない処理経路・誤った境界条件・既存機能の退行で、各課題の生成修正と失敗テストを照合した。例えば `rich_3067` はURLのtilde修正に際して無関係な時刻用regexまでescapeを変え、既存の小数秒認識を壊している。

### テスト時間切れ2件の原因

| 課題 | 確認した処理 | 停止しない理由 | 局所確認 |
| --- | --- | --- | --- |
| rich_3480 | Text.append_textで自分自身を追加 | 反復中のspansとextend先が同一listで、新しく追加した要素を読み続ける。agentはappendだけ修正 | 保存関数で反復上限に到達。参照解のcopyを入れるとtwotwoを返す。別オブジェクトの追加は元の関数でも停止 |
| rich_3772 | Traceback.extractが例外のcauseを辿る | 採点のraise e from eではcauseが自分自身。agentはexcepthookだけ変更し、cause探索は未変更 | 保存関数で同一例外の反復が上限に到達。参照解の自己参照guardで停止。通常の例外は元の関数でも停止 |

確認は保存trace・参照diffから取り出した対象関数と必要最小限の状態を使い、2,000 source行イベントで強制停止する。無制限にメモリを消費する実行はしない。Python 3.14.5での局所再現であり、元のPython 3.12.13の全テスト再実行ではない。`rich_3772` はframe描画を省いてcause探索だけを確認した。したがって元のテストが停止した瞬間のstackを新たに観測したという主張ではないが、採点入力に対して終了しない具体的な処理がパッチに残ることは確認できる。[コード](../../studies/exp001_public_error_analysis/probe_timeouts.py)・[結果](../../studies/exp001_public_error_analysis/timeout_probes.json)。

### 問題文と採点条件が一致しない失敗

`fastapi_14479` の問題文は、修正後のtracebackとして次を示す。

```text
Query param 'data' must be of one of the supported types
```

agentはこの形式を実装した。しかし採点テスト4件は以下を要求する。

```text
Query parameter 'q' must be one of the supported types
```

違いは変数名だけでなく `param` / `parameter` と `of one` / `one` にある。保存JUnitでは4件ともregex不一致。参照解にも採点側の文言が入っている。この件は問題文どおりの実装を不合格にするため、モデルの誤読と分類しない。評価結果は変更せず不合格のまま保持した。

`fastapi_15661` のように、問題文では具体名を示さず、採点側だけが特定の新規moduleや関数を要求する課題もある。これは明白な矛盾とは別に、入力だけでは仕様を特定しにくい問題である。参照解・追加テストの名前を生成時に与えて解消したことにはしない。

## 分析に基づく次の確認

次の改善比較では、問題文から作った再現入力が実際の失敗を再現しているか、本体の変更が保存されたか、編集後に構文とimportが成立するかを、エージェントの確認手順として比較する根拠がある。特に `rich_3480` は自作のappend確認には通っていても、同じ不具合があるappend_textを見落としている。自作テストが1つ成功しただけでは、入力・関数・境界条件の網羅を確認できない。

予算増量やコード検索の変更だけを先に採用する根拠はない。変更対象を誤解したケースでは、時間を増やしても別の機能を作り続ける可能性がある。原因の改善効果は同じ課題・同じ修正済み評価条件で生成から比較して初めて判定できる。今回の分析は新しい実験の作成、バックログ変更、採用判断を含まない。

なお、このリポジトリには後続のexp002が既にある。ここではそのコード・結果を比較していないため、上記の確認が後続実験で未実施だとは主張しない。

## 証拠と再実行

- 入力・全件特徴量・SHA・合否集計: [summary.json](../../studies/exp001_public_error_analysis/summary.json)、[task_features.csv](../../studies/exp001_public_error_analysis/task_features.csv)。
- 失敗75件の直接原因と元の評価・パッチ・traceへのパス: [failure_causes.csv](../../studies/exp001_public_error_analysis/failure_causes.csv)。レビュー済み説明の入力は[cause_notes.tsv](../../studies/exp001_public_error_analysis/cause_notes.tsv)。
- 操作履歴と本文の情報量: [trace_diagnostics.csv](../../studies/exp001_public_error_analysis/trace_diagnostics.csv)、[diagnostics.json](../../studies/exp001_public_error_analysis/diagnostics.json)。
- 集計コード: [analyze.py](../../studies/exp001_public_error_analysis/analyze.py)、[summarize_causes.py](../../studies/exp001_public_error_analysis/summarize_causes.py)。回帰指標用のOOF helperは、この二値の課題合否評価には使わない。
- 元実験: [result.md](../../experiments/exp001_budget_fit_baseline/result.md)、[metrics.json](../../experiments/exp001_budget_fit_baseline/metrics.json)。実験statusと代表スコアを今回変更していない。

入力tasksのSHA-256は `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6`。他の入力SHAと照合件数はsummaryを参照する。巨大な元データ・traceのコピーはGit対象から除外し、再実行には保存済み実験artifactsが必要。

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python studies/exp001_public_error_analysis/analyze.py
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python studies/exp001_public_error_analysis/summarize_causes.py
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python studies/exp001_public_error_analysis/probe_timeouts.py
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache MPLCONFIGDIR=/tmp/gemma4-mpl uv run --with matplotlib python studies/exp001_public_error_analysis/render_figures.py
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python studies/exp001_public_error_analysis/build_appendix.py
```

## 失敗75件の個別原因

全件の直接的な不合格理由と、そこへ至る保存パッチの不足を記す。原資料はローカルの保存済み評価出力とパッチへリンクする。問題文の曖昧さやモデルがその判断に至った内的要因まで、観測された例外から確定したわけではない。

<!-- BEGIN FAILURE CAUSES -->

| 課題 | 確認した原因 | 証拠 |
| --- | --- | --- |
| `fastapi_15661` | 採点側がimportするscripts.prepare_releaseを作らずscripts/release.pyを新設したためModuleNotFoundError。問題文はrelease準備という表題とPR定型文が中心で、必要なmodule名・関数仕様は本文にない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/0bcaf2b509b01a38e88205be/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/0bcaf2b509b01a38e88205be/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/0bcaf2b509b01a38e88205be/agent/attempt_001/traces/trace_fastapi_15661.json) |
| `fastapi_15588` | SSEの改行検証がLFのみでCRを見逃し、例外文言もmust be a single lineと一致しない。単なる文言差だけでなくCR入力を受理する機能漏れがある。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c6e5d191e8cd979e49ce6a53/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c6e5d191e8cd979e49ce6a53/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/c6e5d191e8cd979e49ce6a53/agent/attempt_001/traces/trace_fastapi_15588.json) |
| `fastapi_15030` | SSE機能を途中まで追加して生成時間切れ。fastapi.responsesからEventSourceResponseを公開していないためテストをimportできない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/2cca7345e3eb00e9939d6821/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/2cca7345e3eb00e9939d6821/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/2cca7345e3eb00e9939d6821/agent/attempt_001/traces/trace_fastapi_15030.json) |
| `fastapi_14962` | JSONResponseとの型一致だけでserializeのmodeを切り替え、bytesと独自response classの経路を壊した。bytesのJSON化でTypeError、HTML responseにもJSON内容が出る。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/93f0790e04beb17f82838e11/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/93f0790e04beb17f82838e11/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/93f0790e04beb17f82838e11/agent/attempt_001/traces/trace_fastapi_14962.json) |
| `fastapi_15280` | 28回を探索で使い、初回edit_fileがBudgetExceededで拒否され空パッチ。vibeメソッド自体が存在しない。試みた通常GETへの委譲も、要求テストの例外とは異なる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/121e36079e7c22b9025c345e/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/121e36079e7c22b9025c345e/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/121e36079e7c22b9025c345e/agent/attempt_001/traces/trace_fastapi_15280.json) |
| `fastapi_14964` | 組み込みDeprecationWarningを出し、必要なFastAPIDeprecationWarningを使わないため警告型の検査に失敗。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/be4abaa89c89796fd95954da/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/be4abaa89c89796fd95954da/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/be4abaa89c89796fd95954da/agent/attempt_001/traces/trace_fastapi_14964.json) |
| `fastapi_15023` | streamの説明・独自reproは追加したが、採点対象docs_srcの各stream endpointを揃えていない。要求URLが404、OpenAPIも不一致。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/ddd8a86d7dd933b3e8de5931/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/ddd8a86d7dd933b3e8de5931/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/ddd8a86d7dd933b3e8de5931/agent/attempt_001/traces/trace_fastapi_15023.json) |
| `fastapi_14986` | URLをjson.dumpsで囲う変更に留まり、script終了タグを安全化する処理とroot_pathを要求単位で反映する処理が欠ける。root_path由来serverが空、HTML escapingも不一致。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/d145f90cfd9d583848e2e510/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/d145f90cfd9d583848e2e510/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/d145f90cfd9d583848e2e510/agent/attempt_001/traces/trace_fastapi_14986.json) |
| `fastapi_14978` | strict_content_typeを一部へ追加したがAPIRouterのconstructorへ伝播していない。router階層テストでunexpected keyword argumentとなる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f66c6a08fcfb6a491aa810c1/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f66c6a08fcfb6a491aa810c1/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/f66c6a08fcfb6a491aa810c1/agent/attempt_001/traces/trace_fastapi_14978.json) |
| `requests_7427` | no_proxyにportがある場合をhost_with_portの完全一致だけにしたためsubdomainを許容しない。www.newdomain.com:1234がnewdomain.com:1234を対象とするproxy除外に一致せずFalse。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/2094fd70f6656553af546679/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/2094fd70f6656553af546679/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/2094fd70f6656553af546679/agent/attempt_001/traces/trace_requests_7427.json) |
| `rich_4070` | importの遅延化が部分的で、getpassは従来の直接importのまま。変更後のテストがgetpass.getpassを差し替えてもConsole側に反映されず、本物の標準入力を読んでOSErrorとなる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/de5d8277d6052e32076ab109/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/de5d8277d6052e32076ab109/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/de5d8277d6052e32076ab109/agent/attempt_001/traces/trace_rich_4070.json) |
| `rich_4079` | Markdown表セル内のinline codeの色保持を、Tableを改行せず出す機能と取り違えた。rich/table.pyに未使用inline引数を追加し、実際のrich/markdown.pyのstyle上書きを直していない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/3e3e2a50fc5e5ef5ef555607/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/3e3e2a50fc5e5ef5ef555607/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/3e3e2a50fc5e5ef5ef555607/agent/attempt_001/traces/trace_rich_4079.json) |
| `rich_4076` | ANSI decodeの末尾改行が失われる問題に対しMarkdownのrstripを削除した。rich/ansi.pyが未変更で末尾空行・改行数のテストが失敗。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/1200847e8717059719008e54/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/1200847e8717059719008e54/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/1200847e8717059719008e54/agent/attempt_001/traces/trace_rich_4076.json) |
| `rich_4075` | repro.pyだけ作って時間切れ。Console.printに引数がない場合にendを使う本体処理を直さず、指定した!の代わりに改行を返す。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f3b7e72d9b6352bf74fa577d/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f3b7e72d9b6352bf74fa577d/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/f3b7e72d9b6352bf74fa577d/agent/attempt_001/traces/trace_rich_4075.json) |
| `rich_4006` | 無限ループを避けるためindexを進めたが、先頭のゼロ幅文字に対応するspanを追加しない。期待する(0,1,0)等が消える。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/e5c112f60a26c7038c657f4a/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/e5c112f60a26c7038c657f4a/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/e5c112f60a26c7038c657f4a/agent/attempt_001/traces/trace_rich_4006.json) |
| `fastapi_14258` | 再現コードだけを残して時間切れ。include_routerの自己参照判定を本体に入れておらずAssertionErrorが出ない。独自再現コードも別の例外型を期待している。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/7ef1fdb45eba865f123811fb/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/7ef1fdb45eba865f123811fb/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/7ef1fdb45eba865f123811fb/agent/attempt_001/traces/trace_fastapi_14258.json) |
| `fastapi_14873` | repro.pyのみでrouting.py未変更。親constructor後にstartup/shutdown handlerを復元する修正がなく、startupフラグがFalseのまま。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/7cb58b4626c96e9c2244df65/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/7cb58b4626c96e9c2244df65/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/7cb58b4626c96e9c2244df65/agent/attempt_001/traces/trace_fastapi_14873.json) |
| `fastapi_13920` | 型aliasの補助処理や再現コードへ変更を加えたが、依存引数を解析するanalyze_paramのTypeAliasType展開を実装しない。依存値をquery入力と扱い422になる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/821c8a2c0000381bacc040a7/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/821c8a2c0000381bacc040a7/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/821c8a2c0000381bacc040a7/agent/attempt_001/traces/trace_fastapi_13920.json) |
| `fastapi_14479` | 問題文のStacktrace afterがQuery param ... must be of one ...を指定し、agentはその文言を実装した。一方、採点側はQuery parameter ... must be one ...を要求し不合格。入力仕様と採点条件の不一致であり、単純なモデルの文言間違いではない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/18cf741152f2e528bc2e2882/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/18cf741152f2e528bc2e2882/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/18cf741152f2e528bc2e2882/agent/attempt_001/traces/trace_fastapi_14479.json) |
| `fastapi_14099` | AsyncExitStack終了時刻を変更する途中でfinallyの構文が崩れた。routing.pyがSyntaxErrorとなり、全関連テストをimportできない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/3073581b426d1819b5a69089/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/3073581b426d1819b5a69089/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/3073581b426d1819b5a69089/agent/attempt_001/traces/trace_fastapi_14099.json) |
| `fastapi_14609` | pydantic.v1削除に伴うimportを消した一方でmay_v1への参照を残した。module import時にNameErrorとなる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/d3a74cd811e1e61ad2ed1c58/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/d3a74cd811e1e61ad2ed1c58/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/d3a74cd811e1e61ad2ed1c58/agent/attempt_001/traces/trace_fastapi_14609.json) |
| `fastapi_14512` | 単純なdiscriminator再現例に変更が偏り、ModelFieldのAnnotatedとFieldInfoからmetadataを重複させず再構成する処理を直していない。callable discriminatorでTag欠落のPydanticUserError。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/07db2f1aac0f47b8fdbc95e0/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/07db2f1aac0f47b8fdbc95e0/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/07db2f1aac0f47b8fdbc95e0/agent/attempt_001/traces/trace_fastapi_14512.json) |
| `fastapi_14487` | tutorial006のprint文だけ変更し、採点されるtutorial004などの例外応答を変更していない。内部情報を含む元の文字列を返し、Validation errors:という応答にもならない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/279a85a5db9053994d19364f/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/279a85a5db9053994d19364f/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/279a85a5db9053994d19364f/agent/attempt_001/traces/trace_fastapi_14487.json) |
| `fastapi_11355` | ForwardRefの受け入れを増やすだけで、callableのinspect.signatureをeval_str=Trueで評価する経路を直していない。string化された依存注釈が解決されず422。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/066a4af9e099d0baa81bbe29/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/066a4af9e099d0baa81bbe29/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/066a4af9e099d0baa81bbe29/agent/attempt_001/traces/trace_fastapi_11355.json) |
| `fastapi_14482` | ConfigDictのimportと再現コードまでで時間切れ。model_configをModelFieldとTypeAdapterへ渡す実処理がなく、任意型のschema生成に失敗。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/3f14ef1a68587abc121cc2a8/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/3f14ef1a68587abc121cc2a8/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/3f14ef1a68587abc121cc2a8/agent/attempt_001/traces/trace_fastapi_14482.json) |
| `fastapi_14306` | get_request_handlerへroute=selfを渡したが、受け側の関数signatureを変更していない。unexpected keyword argument routeでテスト収集が止まる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/5613259aaf2f70c1ea5a1f51/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/5613259aaf2f70c1ea5a1f51/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/5613259aaf2f70c1ea5a1f51/agent/attempt_001/traces/trace_fastapi_14306.json) |
| `fastapi_14448` | wrapped/partialの判定だけ変更し、呼び出し対象をunwrapして実行する依存解決経路が未変更。coroutineを値としてJSON化してTypeError、class依存の返値も[True]になる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/7c9d00c150b576235e3e99d4/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/7c9d00c150b576235e3e99d4/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/7c9d00c150b576235e3e99d4/agent/attempt_001/traces/trace_fastapi_14448.json) |
| `fastapi_14455` | securityDefinitions側のscopesを統合したが、必要なのはoperation securityの同一scheme項目の統合。重複するoperation securityが残る。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c543fe4a51c5906b5a4c2828/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c543fe4a51c5906b5a4c2828/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/c543fe4a51c5906b5a4c2828/agent/attempt_001/traces/trace_fastapi_14455.json) |
| `fastapi_14430` | 探索で28回を使い初回editがBudgetExceeded。空パッチでUnionTypeのoptional sequence処理が元のまま、issubclassのassertionが失敗。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/9d50027bba6fec5a24b379ee/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/9d50027bba6fec5a24b379ee/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/9d50027bba6fec5a24b379ee/agent/attempt_001/traces/trace_fastapi_14430.json) |
| `fastapi_13207` | reproduce_issue.pyだけ作って時間切れ。separate_input_output_schemas=Falseの場合のschema生成modeを直さず、computed fieldのareaが欠ける。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c17038d70654df2c839e8c1d/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c17038d70654df2c839e8c1d/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/c17038d70654df2c839e8c1d/agent/attempt_001/traces/trace_fastapi_13207.json) |
| `fastapi_14262` | 依存内部にscope属性を部分追加したが、公開Depends引数や必要な実行経路を揃えない。Depends(scope=...)を受け取れずテスト収集に失敗。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/8b455b33f724ec42948642bb/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/8b455b33f724ec42948642bb/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/8b455b33f724ec42948642bb/agent/attempt_001/traces/trace_fastapi_14262.json) |
| `fastapi_14266` | 28回のtool上限に到達し空パッチ。app直下のparameterless dependencyからsecurity情報を引き継ぐ処理が未変更で、OpenAPIのsecuritySchemesが欠ける。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/1fc9370280d93817fa6375d1/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/1fc9370280d93817fa6375d1/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/1fc9370280d93817fa6375d1/agent/attempt_001/traces/trace_fastapi_14266.json) |
| `fastapi_14246` | flat model全体を一括取得したまま両modeへ複製し、validation/serializationそれぞれの到達モデルを分離しない。nested modelのschema参照・構成が期待と異なる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/31d5a6ef76cd25f6d5c07874/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/31d5a6ef76cd25f6d5c07874/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/31d5a6ef76cd25f6d5c07874/agent/attempt_001/traces/trace_fastapi_14246.json) |
| `fastapi_14186` | v1.pyに代替オブジェクト群を入れた段階で時間切れ。互換moduleの再構成が未完で、採点がimportするfastapi._compat.may_v1が存在しない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/e803a595f386257442e5b581/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/e803a595f386257442e5b581/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/e803a595f386257442e5b581/agent/attempt_001/traces/trace_fastapi_14186.json) |
| `fastapi_13713` | FastAPI constructorへexternal_docsを宣言するだけで、保存とget_openapiへの引き渡しがない。生成schemaにexternalDocsが出ない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/e7a527e36f119787a228610e/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/e7a527e36f119787a228610e/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/e7a527e36f119787a228610e/agent/attempt_001/traces/trace_fastapi_13713.json) |
| `rich_3934` | LiveRenderの高さ0に対するcursor操作だけ変更し、Liveの空表示終了時の改行処理を変更しない。空のtransient表示にも改行が残る。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f61520be9010215b1a7a1b41/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f61520be9010215b1a7a1b41/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/f61520be9010215b1a7a1b41/agent/attempt_001/traces/trace_rich_3934.json) |
| `rich_3953` | ZWJ後の文字を幅2の場合だけ除外し、幅1文字や制御文字の扱いが不十分。1+ZWJ+2の幅が2、制御文字の幅が1となる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/8d23322582ff2831ae8bde3f/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/8d23322582ff2831ae8bde3f/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/8d23322582ff2831ae8bde3f/agent/attempt_001/traces/trace_rich_3953.json) |
| `rich_3944` | fontという表題からSVGのfont-familyを変更して時間切れ。実際の対象はUnicode私用領域の文字幅で、rich/cells.py未変更のためNerd Font文字の幅が0。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f9464e3ec861d7300172f11d/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f9464e3ec861d7300172f11d/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/f9464e3ec861d7300172f11d/agent/attempt_001/traces/trace_rich_3944.json) |
| `rich_3942` | 既定色だけ変更し、Markdown headingの描画構造を直していない。要求される下線付き見出しの代わりに枠付き見出しが出る。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/a264b47088fec6ee2981ffe1/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/a264b47088fec6ee2981ffe1/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/a264b47088fec6ee2981ffe1/agent/attempt_001/traces/trace_rich_3942.json) |
| `rich_3938` | soft_wrapのno_wrap指定だけ変更し、改行終端を保持してsegmentを分ける処理を実装しない。split_lines_terminatorが存在せず背景描画も不一致。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/541fa87d9fed1f9f5a2dd56b/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/541fa87d9fed1f9f5a2dd56b/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/541fa87d9fed1f9f5a2dd56b/agent/attempt_001/traces/trace_rich_3938.json) |
| `rich_3882` | 再現コードだけでprompt.py未変更。markup=FalseのConsoleでもprompt errorをTextとして描画する処理がなく、[prompt.invalid]がそのまま出る。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f28dcd26b951412513e243a0/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f28dcd26b951412513e243a0/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/f28dcd26b951412513e243a0/agent/attempt_001/traces/trace_rich_3882.json) |
| `rich_3935` | Padding/Measurementを変更したが、必要なtable列幅からpaddingを差し引く処理は未変更。tableの列位置と行末空白がずれる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/e3a264ef55eae0fd5baa014f/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/e3a264ef55eae0fd5baa014f/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/e3a264ef55eae0fd5baa014f/agent/attempt_001/traces/trace_rich_3935.json) |
| `rich_3930` | grapheme分割の一部だけ追加し、CellSpanとUnicode version別データmoduleを実装しない。CellSpanのImportErrorとrich._unicode_dataのModuleNotFoundErrorで収集停止。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/b16efdf3552c64ae2715ec04/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/b16efdf3552c64ae2715ec04/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/b16efdf3552c64ae2715ec04/agent/attempt_001/traces/trace_rich_3930.json) |
| `fastapi_15800` | 探索後の28回目editは置換対象不一致、次のeditはBudgetExceeded。空パッチでfrontend APIがない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/2e8fa53d1283a7173edc19b0/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/2e8fa53d1283a7173edc19b0/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/2e8fa53d1283a7173edc19b0/agent/attempt_001/traces/trace_fastapi_15800.json) |
| `fastapi_15785` | 28回を探索で使い初回editがBudgetExceeded。空パッチでRouteContextとiter_route_contextsの実装がない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/9b318f335ec553bd5450a45a/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/9b318f335ec553bd5450a45a/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/9b318f335ec553bd5450a45a/agent/attempt_001/traces/trace_fastapi_15785.json) |
| `fastapi_14371` | aliasの既定値を一部変更したが、値取得・ModelField・OpenAPIへのalias伝播を揃えていない。p_aliasの代わりにpがschemaに残り、入力検証にも失敗。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/9a43e47444adc8cce70fc79e/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/9a43e47444adc8cce70fc79e/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/9a43e47444adc8cce70fc79e/agent/attempt_001/traces/trace_fastapi_14371.json) |
| `fastapi_15763` | 空pathを許容するため検査を緩めたが、appに最終的な空pathを含める禁止条件まで外した。FastAPIErrorを出すべきケースで出ない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/98a549cbeeb51b2b3d613f1a/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/98a549cbeeb51b2b3d613f1a/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/98a549cbeeb51b2b3d613f1a/agent/attempt_001/traces/trace_fastapi_15763.json) |
| `fastapi_14583` | 補助関数annotation_is_pydantic_v1内で警告を出す変更に留まり、parameter/responseを登録する実経路に警告を入れていない。実際のAPI登録で警告が発生しない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f74921935bfb2c6097d38225/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f74921935bfb2c6097d38225/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/f74921935bfb2c6097d38225/agent/attempt_001/traces/trace_fastapi_14583.json) |
| `fastapi_15745` | 必要な_IncludedRouterをrouting.py内に実装せず、別名classと読み込まれないrouting.py_include_classファイルを追加した。必須classをimportできない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/4d871fe193db8349853a3907/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/4d871fe193db8349853a3907/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/4d871fe193db8349853a3907/agent/attempt_001/traces/trace_fastapi_15745.json) |
| `fastapi_14953` | UploadFileのschemaのみ変更し、通常のbytesを処理するv2 schema generatorを変更しない。bytes/list[bytes]のformat:binaryが残る。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/0979b8c3cc5c1c665b28f746/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/0979b8c3cc5c1c665b28f746/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/0979b8c3cc5c1c665b28f746/agent/attempt_001/traces/trace_fastapi_14953.json) |
| `fastapi_13786` | 401対応がapi_key/httpに留まり、他security classとWWW-Authenticateの規約を揃えない。要求のAPIKeyに対しApiKey in=...を出すなど複数の不一致。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/633f0263fffe65139f02f33b/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/633f0263fffe65139f02f33b/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/633f0263fffe65139f02f33b/agent/attempt_001/traces/trace_fastapi_13786.json) |
| `fastapi_14616` | Jsonをimportしただけで本体を変更していない。Json[list[str]]にもgetlistが使われ、JSON文字列がlistで包まれて422となる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/e8db1d749db4ac6d2e6a9ad1/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/e8db1d749db4ac6d2e6a9ad1/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/e8db1d749db4ac6d2e6a9ad1/agent/attempt_001/traces/trace_fastapi_14616.json) |
| `requests_6757` | dummy.txtしか保存せずrequests本体未変更。非空パッチ条件を満たすだけでis_urllib3_1を実装しておらず、採点テストがimportできない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/29ee9738005b9a2901a38a63/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/29ee9738005b9a2901a38a63/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/29ee9738005b9a2901a38a63/agent/attempt_001/traces/trace_requests_6757.json) |
| `requests_6629` | 調査用scriptを10本保存して28回を使い、本体exceptions.pyのeditがBudgetExceeded。pickle復元に必要な__reduce__がないためdoc/pos引数が欠ける。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/bd229237d6ab9f8e37f59277/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/bd229237d6ab9f8e37f59277/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/bd229237d6ab9f8e37f59277/agent/attempt_001/traces/trace_requests_6629.json) |
| `rich_3180` | _wrap側の呼び出しだけ変えて時間切れ。chop_cells本体の逆順処理を直していないため、ASCIIや日本語の分割結果が逆順のまま。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/436d8aad3e9f474f5a5f1e7b/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/436d8aad3e9f474f5a5f1e7b/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/436d8aad3e9f474f5a5f1e7b/agent/attempt_001/traces/trace_rich_3180.json) |
| `rich_3486` | 表示にcaretを加える部分までで時間切れ。Frameにlast_instructionを保存する機構がなくAttributeError。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/48621b8576f879a83a2e83b8/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/48621b8576f879a83a2e83b8/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/48621b8576f879a83a2e83b8/agent/attempt_001/traces/trace_rich_3486.json) |
| `rich_3777` | Console.is_interactiveをsetterのないpropertyにしたがconstructorのself.is_interactiveへの代入を残した。Console生成時にAttributeErrorとなりpytest plugin初期化も失敗。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/a75ba4fd1f53e5bb9c7123fb/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/a75ba4fd1f53e5bb9c7123fb/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/a75ba4fd1f53e5bb9c7123fb/agent/attempt_001/traces/trace_rich_3777.json) |
| `rich_3468` | BrokenPipeErrorを捕捉してbufferを捨てるだけで、プロセス終了時のstdout処理を揃えていない。終了時の再flushが失敗する状態を残し、要求の終了コード1ではなく120となる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/9ff9896ec569ef963a0ce007/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/9ff9896ec569ef963a0ce007/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/9ff9896ec569ef963a0ce007/agent/attempt_001/traces/trace_rich_3468.json) |
| `rich_3782` | Syntaxの計測下限だけ変更し、左右paddingを除いた描画可能幅・折返し処理を変更しない。1行目に文字を詰め込みすぎ、期待と異なる位置で折り返す。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/706c7cbb8a88542bfa6e8053/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/706c7cbb8a88542bfa6e8053/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/706c7cbb8a88542bfa6e8053/agent/attempt_001/traces/trace_rich_3782.json) |
| `rich_3772` | sys.excepthookの例外捕捉だけ変更し、Traceback.extractのcause探索を未変更。raise e from eで同じ例外を繰り返し辿り停止しない。保存関数による有限回数のCPU確認で再現し、参照解の自己参照guardで停止。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/0651f2832de476f3d2c4b53c/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/0651f2832de476f3d2c4b53c/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/0651f2832de476f3d2c4b53c/agent/attempt_001/traces/trace_rich_3772.json) |
| `rich_3675` | TTY_COMPATIBLEは設定の有無だけでTrueとし、0その他の値・isattyへのfallbackを区別しない。端末判定を呼ぶべきケースで呼ばない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/87f392b0d5c4ce6d7175f4d4/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/87f392b0d5c4ce6d7175f4d4/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/87f392b0d5c4ce6d7175f4d4/agent/attempt_001/traces/trace_rich_3675.json) |
| `rich_3676` | 28回の探索後に編集を試みBudgetExceeded。空パッチでStack.notes保存・描画がない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c03f2bc44068e545e178fa2f/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c03f2bc44068e545e178fa2f/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/c03f2bc44068e545e178fa2f/agent/attempt_001/traces/trace_rich_3676.json) |
| `rich_3535` | regexのASCII上限だけ広げ、box drawing文字の範囲などを追加していない。┌を1セル幅として認識しない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/00d6aa3bb72fea0c53e9e23e/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/00d6aa3bb72fea0c53e9e23e/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/00d6aa3bb72fea0c53e9e23e/agent/attempt_001/traces/trace_rich_3535.json) |
| `rich_3521` | ゼロ幅文字への対策を加えたが、2セル幅文字を途中で切る探索・位置計算を直していない。左segmentの幅が指定21に対し23となる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/68e7f5dbbbc6f852d9a1df99/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/68e7f5dbbbc6f852d9a1df99/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/68e7f5dbbbc6f852d9a1df99/agent/attempt_001/traces/trace_rich_3521.json) |
| `rich_3506` | 2セル文字を途中で切った右側に文字本体を残した。必要な空白置換と一致せず、絵文字の位置・幅がずれる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/a4ddd1e8b7cc3a763012e2db/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/a4ddd1e8b7cc3a763012e2db/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/a4ddd1e8b7cc3a763012e2db/agent/attempt_001/traces/trace_rich_3506.json) |
| `rich_3480` | appendだけでspansをcopyし、append_textでは自己参照するspansを反復しながら同じlistにextendするまま。追加テストのappend_text(b)が無限に増える。有限回数のCPU確認で再現し、copyで停止。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c687421619600c9e308f5e96/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c687421619600c9e308f5e96/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/c687421619600c9e308f5e96/agent/attempt_001/traces/trace_rich_3480.json) |
| `rich_3472` | dataclassの欠落fieldではなくConsole側を探索し、28回後のeditも拒否され空パッチ。pretty.pyのgetattrが欠落fieldを読んでAttributeError。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/355c2ef03f63d527fae0a696/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/355c2ef03f63d527fae0a696/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/355c2ef03f63d527fae0a696/agent/attempt_001/traces/trace_rich_3472.json) |
| `rich_3471` | tokens=Noneの対策をしたが、実際の原因である制御文字を除去していない。文字列と行位置計算が不整合になりIndexError。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/a1ffbe1597598d5b3c6e92ed/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/a1ffbe1597598d5b3c6e92ed/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/a1ffbe1597598d5b3c6e92ed/agent/attempt_001/traces/trace_rich_3471.json) |
| `rich_3469` | repro.pyだけを残しMarkdownの空table cell処理を直していない。余分な行が入り7行であるべき表が9行になる。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/8d812c221070af5f921c32da/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/8d812c221070af5f921c32da/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/8d812c221070af5f921c32da/agent/attempt_001/traces/trace_rich_3469.json) |
| `rich_3052` | 大文字小文字を無視する一致判定を追加したが、返値をchoices側の表記へ正規化しない。fooでなく入力のFoOを返す。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/acd62240bc04fd4885a0fd96/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/acd62240bc04fd4885a0fd96/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/acd62240bc04fd4885a0fd96/agent/attempt_001/traces/trace_rich_3052.json) |
| `rich_2943` | 生成時間切れで空パッチ。clear_meta_and_linksの複製後に_hashを無効化する処理がなく、以前のhashが残る。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/b7b85a7c433ed1e3a95ee3b0/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/b7b85a7c433ed1e3a95ee3b0/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/b7b85a7c433ed1e3a95ee3b0/agent/attempt_001/traces/trace_rich_2943.json) |
| `rich_3105` | 生成時間切れで空パッチ。HTML exportのcode要素にfont-family:inheritがなく、要求する出力と一致しない。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c4513dd0b6510b6384cd2049/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/c4513dd0b6510b6384cd2049/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/c4513dd0b6510b6384cd2049/agent/attempt_001/traces/trace_rich_3105.json) |
| `rich_3067` | URLのtilde対応と無関係なISO8601正規表現までescapeを変更した。小数秒のドットのmatchが壊れ、既存時刻・日付highlighterが退行。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f47f18f964847a34c2baf07d/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f47f18f964847a34c2baf07d/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/f47f18f964847a34c2baf07d/agent/attempt_001/traces/trace_rich_3067.json) |
| `rich_3064` | 表の列alignmentを変更したが、実際に必要なbodyなしtableの処理を直していない。self.body is not Noneのassertionで失敗。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f43c2c140c94d5ea6ebeeea7/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/f43c2c140c94d5ea6ebeeea7/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/f43c2c140c94d5ea6ebeeea7/agent/attempt_001/traces/trace_rich_3064.json) |
| `rich_3061` | tabを空白へ伸ばす際のstyleを部分変更したが、span延長や空style・重複styleの扱いを揃えない。余計なspan/segmentが増え、tab展開とpanel描画が不一致。 | [評価](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/62d338b0282711691f767c88/agent/attempt_001/test_output.txt) / [修正](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts/tasks/62d338b0282711691f767c88/agent/attempt_001/agent.patch) / [操作](../../experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts/tasks/62d338b0282711691f767c88/agent/attempt_001/traces/trace_rich_3061.json) |

<!-- END FAILURE CAUSES -->
