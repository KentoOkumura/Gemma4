---
title: Gemma 4 公開データEDAとexp001・exp002・exp003の分析
date: '2026-10-10'
types:
- analysis
hypotheses:
- HYP-20261009-01
- HYP-20261009-02
experiments:
- exp001_budget_fit_baseline
- exp002_issue_reproduction_verification
- exp003_v19_reference_reproduction
topics:
- public-data
- error-analysis
- execution-time
status: final
summary: exp001・exp002の失敗分析とv19の得失を統合。編集予算の確保と局所編集を2条件で比較する候補、および経路整理と検証の後続候補の設計を確定。固定操作・本体差分・親の選択・確認方法をバックログへ記録し、実験化は未承認。
---

# Gemma 4 公開データEDAとexp001・exp002・exp003の分析

作成日: 2026-10-10 / 更新日: 2026-10-14

## 結論

公開129課題では、exp001の同じ生成パッチを修正済み評価環境で採点すると**54件合格、75件不合格**だった。元の31件から増えた23件は評価環境による変化であり、モデルの改善ではない。空パッチでも合格する2件を除く診断集計は52/127件。公開開発評価の値であり、未使用の検証データやPublic LBの性能ではない。

成功は具体的な問題文から局所的に直せる課題に集中した。参照修正20行以下では48/81件が合格した一方、100行超では1/16件だけで、その1件は空パッチでも合格する。Richでは短い表題とissueリンクだけから修正箇所を推測する課題が多く、別の機能を直してしまう失敗が目立つ。

失敗75件を、問題文・参照修正・実際の生成パッチ・ツール操作・JUnit（テスト結果XML）に対応付けて[個別に記録した](#失敗75件の個別原因)。9件は空パッチ、8件は再現・調査コードまたはdummyだけで本体が未変更だった。編集が予算超過で拒否された事実、必要なAPIの未実装、対象の取り違え、互換性の破壊を区別した。以前未確定だったテスト時間切れ2件には、未修正の無限ループがあることを局所的なCPU確認でも裏付けた。

**少なくとも1件は問題文と採点条件が食い違う。** `fastapi_14479` は問題文に指定された修正後の文言を実装したのに別の文言を要求されて失敗した。75件を一括してモデル能力不足と解釈しない。

2026-10-14追記: [exp003の公開課題の実行時間](#exp003の公開課題の実行時間)に、全体分布・内容別注釈・既存EDA分類別の時間分布を統合した。不具合修正86件は平均5分21秒、機能追加24件は5分49秒で、7.5分の上限付近に達する割合はいずれも約半数だった。exp001の合否・失敗原因は当時の分析として保持し、exp003の生成時評価とは区別する。

同日追加の[exp001とv19の比較](#exp001とv19の処理時間と得失の比較)では、共通再採点の独自成功8件・退行13件を全件確認した。v19独自成功の7件では解析担当が動いておらず、解析担当だけに改善を帰属できない。退行13件中7件は空パッチでの時間切れ。exp001の直接編集を基本にv19の局所編集処理を組み合わせる案はあるが、未実装・未評価である。

さらに、別セッションのexp001分析からユーザーが提示した5候補を[次の比較案](#別セッションの候補と統合した次の比較案)へ統合した。その後、資源制約を受け、最初は編集予算の確保と局所編集をまとめた2条件比較へ改訂した。[最新の方針とバックログ](#実験数を減らす改訂とバックログへの引き継ぎ)を参照。任意のhost callbackは保存済み公式実装では使えないため、提出可能なskill内で制御する方式の成立確認が必要。バックログ作成は依頼済みで、実験化・実行・採否の判断はまだ行っていない。

![公開課題の構成とexp001の成功失敗](../images/exp001-public-error-analysis/success-failure-overview.png)

## 対象と評価条件

- 対応する上位仮説: 当初のexp001 EDAには上位仮説を設定していなかった。追加した実験横断の次候補整理は `HYP-20261009-01`、exp003時間分析・構成比較は `HYP-20261009-02` に関係する。どちらも支持・棄却を確定しない。
- 対象実験: `exp001_budget_fit_baseline`。生成はKaggle version 2、同じ保存パッチの再採点はCPU version 1、参照解・空パッチの監査はCPU version 7。
- 時間分析の追加対象: `exp003_v19_reference_reproduction`。公開v19の解析担当・専用編集skill・元設定を保持し、version 1とversion 4の継続で生成した129課題。詳細は時間分析節と[実験契約](../../experiments/exp003_v19_reference_reproduction/requirements.md)を参照。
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

## exp001の成功と失敗の傾向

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

## exp001の失敗原因をどこまで確認できたか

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

## exp001とv19の処理時間と得失の比較

### 比較範囲と再現手順

2026-10-14、ユーザーの時間増加箇所・独自成功/失敗・組み合わせ可能性への質問を受けて追加した。評価はexp003のCPU共通再採点version 1の結果を使い、生成時の31件/48件と混同しない。保存された全129パッチの不変を再確認し、`make compare-evaluations`で両側129件・同一ID・共通採点条件・8件改善/13件悪化を照合した。[比較結果](../../studies/exp001_v19_comparison_20261014/comparison/comparison.json)を参照。

時間はexp001 version 2とv19 version 1/4の初回生成から取得した。モデルは同じだが、temperature、出力token上限、tool/turn上限、生成時の依存環境、実行日時が異なる。一式の実測比較であり、解析担当や編集器の因果効果を単独に測った比較ではない。全件が公開開発課題で、未使用の検証集合ではない。

[analyze.py](../../studies/exp001_v19_comparison_20261014/analyze.py)が入力SHA、全258件のtrace SHA、計時と要求回数を保存する。[課題別CSV](../../studies/exp001_v19_comparison_20261014/paired_timings.csv)、[集計](../../studies/exp001_v19_comparison_20261014/summary.json)、[課題別trace集計](../../studies/exp001_v19_comparison_20261014/task_details.json)、[共通採点入力の照合](../../studies/exp001_v19_comparison_20261014/prepare_comparison.py)、[パッチ・trace閲覧](../../studies/exp001_v19_comparison_20261014/inspect_cases.py)を保存した。元の生成物や提出設定は変更していない。

### 時間が増えた処理

| 計時・回数 | exp001 | v19 | 差 |
|---|---:|---:|---:|
| 全129課題の生成pipeline合計 | 9時間30分43秒 | 11時間55分25秒 | +2時間24分41秒（約25%） |
| うちagent時間 | 9時間23分23秒 | 11時間52分38秒 | +2時間29分15秒 |
| うちsandbox準備 | 7分11秒 | 2分36秒 | −4分35秒 |
| agent内で開始・終了を照合できたtool実行 | 7分08秒 | 43分24秒 | +36分16秒 |
| agent時間から上記tool実行を除いた時間 | 9時間16分14秒 | 11時間09分14秒 | +1時間53分00秒 |
| モデル呼び出し | 3,218 | 3,963 | +745 |
| trace上のtool要求 | 3,101 | 3,739 | +638 |
| run_command要求 | 1,233 | 2,813 | +1,580 |
| pytest/unittestを含むコマンド要求 | 31 | 119 | +88 |

tool実行時間は、同じtrace stepにあるcall時刻とobservation時刻の対応が確認できた区間の和集合をagent区間内へ制限して集計した。残りの時間はモデル生成・処理間の待機・制御・未完了で観測されない操作を含み、純粋なGPU計算時間ではない。pytest/unittestの件数もコマンド文字列による分類であり、全件のテストが実行成功したという意味ではない。課題別時間の合計はNotebook全体や非公開submissionの実測時間ではない。

**増加は環境準備ではなく、調査・再現・編集・検証のやり取りの増加に現れている。** v19では解析担当が57件で動き、1,036回のtool要求を記録した。「10回以内で回答」というpromptの指示を35件で超え、最大71回だった。設定上の100回はagent全体の上限で、解析担当の10回という指示と同じものではない。専用editorのinstall要求は146回、実行経路を調べる `--trace` を含む要求は88回。install自体の観測時間は短く、追加のモデル呼び出しや再現コード生成まで含めて読む必要がある。

具体例として `rich_3470` では解析担当が再現コード・読み取り・書式を誤ったsedの修正などを続け、約334秒時点の最終出力も不完全なtool呼び出し文字列だった。その後に編集担当へ戻ったが、450秒までに本体変更を残せなかった。`fastapi_12942` は解析担当を使わず、同じ検索を繰り返し、再現コードを書き換え続け、最後の確認コードの構文エラーで未編集のまま時間切れになった。したがって解析担当の削除だけで全ての長期化が解消するとはいえない。

時間増加のrepository別寄与はFastAPIが約108分、Richが25分、Requestsが13分、HTTPXが3分。両者不合格の67件で約86分、両者合格の41件でも約47分増えた。一方、v19独自成功8件の合計はexp001より約8分短い。単に長く考えたため独自成功を得たとは説明できない。

### 成否の全体像

| 共通300秒再採点の結果 | 件数 |
|---|---:|
| 両方成功 | 41 |
| v19のみ成功 | 8 |
| exp001のみ成功 | 13 |
| 両方失敗 | 67 |

exp001は54/129、v19は49/129。v19の得失はFastAPIが2件増・8件減、Richが4件増・3件減、Requestsが2件増・1件減、HTTPXが1件減。空パッチでも通る2件は両者成功群に含み、8件の独自成功には含まない。

### v19のみ成功した8課題

| 課題 | 問題の内容 | パッチと失敗テストから確認した差 |
|---|---|---|
| fastapi_14964 | ORJSONResponse/UJSONResponseの非推奨化 | v19は既存render内で専用警告を出す。exp001は汎用の `__init__(*args, **kwargs)` を追加して既存signatureを壊し、OpenAPI生成も失敗 |
| fastapi_14873 | startup/shutdown handlerが親constructorで上書きされる | v19はhandler保存をsuper呼出しの後へ移動。exp001は再現scriptだけで本体未変更 |
| requests_7427 | no_proxyのドメイン境界・port付きsubdomain | v19は元の判定を局所修正。exp001の分岐ではport付きsubdomainが対象から外れる |
| requests_6629 | JSONDecodeErrorをpickleで復元できない | v19は親JSON例外の `__reduce__` に委譲。exp001は調査scriptを10本残し、本体編集が予算超過で拒否された |
| rich_3882 | markup無効consoleで入力エラーのタグがそのまま表示される | v19は表示1か所へ `markup=True`。exp001は再現scriptだけで本体未変更 |
| rich_3777 | TTY_INTERACTIVEによる対話表示の制御 | v19は既存constructorの代入に条件を追加。exp001はsetterなしpropertyを追加し、既存代入がAttributeErrorになる |
| rich_2943 | metadata削除後にhash cacheが残る | v19は `_hash = None` の1行修正。exp001は時間切れで空パッチ |
| rich_3067 | URL内のtildeを認識する | v19はURL正規表現だけを修正。exp001は無関係な日時正規表現も変えて既存テストを壊す |

8件中7件ではtraceに解析担当の出力がない。例外は `rich_3777`。観測された利点は、対象の本体へ編集を到達させたこと、既存APIや無関係な処理を壊さない局所修正である。ただし専用editor、prompt、temperature、出力上限のどれが寄与したかは未分離。単回の偶然も否定できない。

### exp001のみ成功した13課題

| 課題 | 問題の内容 | v19側で確認した失敗 |
|---|---|---|
| fastapi_12942 | nested Annotated/識別子付きUnionをbodyとして扱う | 450秒まで調査・再現し、空パッチ |
| fastapi_14459 | OAuth2 scopesのOpenAPI cache | 450秒で空パッチ。exp001はcache keyを修正 |
| fastapi_9753 | functools.partialの依存関数・async対応 | 450秒で空パッチ。exp001はunwrap処理を関連箇所へ実装 |
| fastapi_14419 | scopesを使わない依存のcache | 450秒で空パッチ。exp001はcache判定を修正 |
| httpx_3672 | keep-alive、parser reset、server終了処理 | 450秒で空パッチ。exp001は関連4ファイルへ必要APIを実装 |
| rich_3470 | captureとrecordの二重記録 | 解析・再現が長期化し450秒で空パッチ。exp001はbuffer境界を条件に追加 |
| rich_3278 | private ANSI escape sequenceの除去 | 450秒で空パッチ。exp001は文字クラスを局所修正 |
| requests_7328 | redirect historyの自己参照 | historyの代入自体を除き、redirect上限も変更した状態で時間切れ。自己参照と過剰redirectのテストが失敗 |
| fastapi_14485 | TYPE_CHECKING下の文字列型注釈 | 後段の例外処理だけを変更し時間切れ。前段 `inspect.signature(eval_str=True)` のNameErrorが残る |
| fastapi_14356 | Query/Headerの追加パラメータの複数値 | 単一値もlistへ変換した状態で時間切れ。exp001は複数値だけlistにする |
| fastapi_14791 | ValidationError schemaへinput/ctxを追加 | `input` をrequiredにも追加し、既存schemaとの互換性を壊す |
| fastapi_14605 | 専用FastAPIDeprecationWarningの追加 | importのない `exceptions.FastAPIDeprecationWarning` を参照しNameError |
| rich_3043 | HTML exportのタグ順序 | 順序に加え `lang="en"` を追加し、既存出力の比較テストが失敗 |

内訳は空パッチで時間切れ7件、非空だが誤りが残った時間切れ3件、それ以外の誤修正3件。これは全13件の直接観測であり、「FastAPI全般に弱い」「大規模課題に弱い」といった一般論に置き換えない。

### 両者を組み合わせる余地

どちらかの保存パッチが成功する課題は62/129（48.06%）で、exp001より8件多い。これは**正解を知って選べる場合の今回の保存パッチ集合の上限**であり、組み合わせagentの実測性能ではない。非公開課題で使えない正解・追加採点テスト・既知IDによる選択はできない。

本命として検討するのは、exp001の「対象を読み、早く本体を編集し、対象テストで確認して提出する」流れを保ち、v19の狭い範囲のSEARCH/REPLACE編集と調査scriptを `/tmp` へ置く処理を移す構成である。解析担当や実行経路の追跡を全課題の必須工程にせず、まず本体変更まで到達する設計にする。専用editorは誤った修正内容まで防ぐものではない。

解析担当を残す案なら、曖昧な場所の調査だけに使い、10回というprompt上の指示に頼らず、終了して編集へ戻る制御と編集用の残り予算を実装する。ただし起動条件や個別上限の設定方法は未確定で、この時点で実装・実験化を承認されたとは扱わない。

二つを全課題で最後まで動かして選ぶ案は、保存実測の生成時間単純和が約21時間26分であり、同じ処理をそのまま12時間の1実行へ入れる根拠はない。これは過去の実測和で、将来の時間予測ではない。選択にも追加テストを見ずに判定できる仕組みが必要である。repositoryだけで選ぶ方法も、この結果を見て規則を作ると過適合する。

以上から、先に述べた6分への短縮は全体時間の対策候補として残るが、追加分析後の優先案は**調査を切り上げ、本体編集と確認へ進める制御の改善**とする。改善の有無は、共通の生成環境・時間/回数制限で単体と組み合わせを比較し、独自成功の維持・退行の回復・時間・空パッチ率を確認して判断する。保存パッチ再採点だけでは新しい生成の改善を証明できない。新しい実験や提出は実行していない。

## 別セッションの候補と統合した次の比較案

2026-10-14、ユーザーが提示したexp001分析の5候補を、上記のv19比較と[exp002の実行証拠](../../experiments/exp002_issue_reproduction_verification/result.md)へ照合した。以下の6案・3条件は最初に提示した履歴であり、その後の資源制約に合わせた[2候補・2条件への改訂](#実験数を減らす改訂とバックログへの引き継ぎ)を現行とする。実験化・実行の承認はまだない。

### 現在の証拠から変える点

- exp003は実装中ではなく、公開129課題の生成・共通再採点まで終了している。公式提出は時間超過でLB未取得。[現在の記録](../../experiments/exp003_v19_reference_reproduction/SESSION_NOTES.md)を参照。解析担当や経路追跡だけの効果は分離していない。
- exp001対v19の共通再採点は54対49件、v19の独自成功8件・退行13件。退行のうち7件は空パッチの時間切れ、独自成功8件のうち7件は解析担当の呼び出しなし。解析担当を全課題に加える根拠にはならない。
- exp002の修正前後の確認指示は、exp001との保存パッチ比較で54対53件、独自成功8件・退行9件だった。全課題へ確認指示を増やすだけの改善は観測していない。`rich_3535`では変更した関数を呼ばず、確認コード内の正規表現だけを調べていた。検証案は実装を呼ぶ条件まで具体化する。
- 専用editorがv19独自成功を生んだと断定できない。生成設定・操作上限・時間上限・構成も異なる。まず編集予算を確保し、その後に編集方法の寄与を分けて測る。

### 最初に提示した比較の順序（改訂前の履歴）

いずれも追加学習なしで、問題文と修正前コードからパッチを生成する。各行の主比較では、その行の変更以外を固定する。先行案の改善を確認できない場合まで、新しい基準として後続へ引き継がない。

| 順序 | 変える処理 | 統合した根拠と判定 |
| --- | --- | --- |
| 1 | 操作回数と本体差分を確認し、広い探索を終えて編集・検証に使う操作を残す | exp001の編集拒否とv19の未編集時間切れを同じ問題として扱う。28回・8分を固定し、指示だけの場合に対する制御の寄与を測る。本体未修正だけ減っても解決数が増えなければ支持しない。 |
| 2 | 呼び出し元・引数の保持/転送・利用・公開出力のうち、問題に必要な経路を短く列挙して編集する | `external_docs`・`scope`の伝播漏れと、v19の`fastapi_14485`の前段未修正が根拠。全課題の解析担当・動的trace・詳細レポートを必須化せず、経路整理あり/なしを比較する。 |
| 3 | 変更した実装を実際に呼ぶ修正前後の確認と、少数の境界条件を加える | exp002の確認コードだけが通る失敗、`rich_3480`・`rich_3772`の別経路の無限ループ、v19の単一値/複数値やimport漏れが根拠。確認対象・期待値の出典・実際の結果を保存する。確認追加による未編集終了も数える。 |
| 4 | exp001の直接編集に、v19の狭いSEARCH/REPLACE編集を組み込む | `rich_2943`・`rich_3067`など局所修正の成功と、過剰修正による退行が根拠。ただし編集方法の因果効果は未測定。解析担当・必須trace・temperature変更は同時に入れない。調査ファイルを`/tmp`へ置く条件は両側で揃える。 |
| 5 | 対象コードを読んだ後、他リポジトリの公開修正事例をBM25で1回検索する | 既存の[検索候補](../../backlog/public_fix_retrieval.md)を使う。同リポジトリと重複事例を除外し、参照なし/ありを比較する。実行制御やeditorと同時変更しない。1〜4の成功を実行の必須条件にはしない。 |
| 6 | 保存済みexp001・exp002・exp003のパッチから、生成時に利用できる情報だけで選ぶ | 生成を増やす前に選択そのものを検証する。課題ID・方式名・公式採点ラベル・追加採点テストを選択へ渡さない。課題ごとの選択を保存してからラベルと照合する。新たな複数生成を含む本比較は、その後に合計生成・選択予算を揃えて行う。 |

順序6の保存済み候補を使う評価は、新しい生成実験とは独立に実施できる。順位は新しい生成方式を増やす優先順であり、この診断が1〜5を待つ必要はない。ただし候補が良い方を選べると判明しても、非公開課題での生成・選択の合計予算への適合は別に確認する。

### 最初の制御を公式提出へ持ち込む条件

保存済みの公式wheel `swegemma 0.2.10` の `harness/agent_runner.py` は、`compile_submission`へtool/model registryとskill用のsandbox executorを渡すが、`callback_registry`は渡さない。`adk_submission 0.2.13` の `resolvers/callbacks.py` はregistryがなければcallbackを解決しない。したがって、YAML schemaにcallback欄があることだけを根拠に、任意のPython callbackを公式評価器へ追加できるとは扱えない。[出典の版とSHA](../official/submission.md#仕様の出典と更新)と[ローカル検証の拒否条件](../../scripts/validate_agent_submission.py)を参照。公式評価器自体の改変は比較案に含めない。

Assumption: 提出skillのスクリプトに探索・局所読解・編集・確認の操作を集め、課題sandbox内に操作数と本体差分を記録すれば、広い探索だけを途中で受け付けなくする制御を実装できる。これは既存のskill実行機構から考えた実装候補であり、この構成の公式compile・実行・制御成立を確認した証拠はまだない。

初回案は、既存指示の12回目を基準に本体差分がない場合は広い検索・長い再現調査を終了し、編集と必要箇所の短い読解、対象の確認へ操作を絞る。12回は既存指示に合わせる初期値で、最適化済みの閾値ではない。本体変更の判定に調査scriptやdummyの追加を数えず、必要な局所読解まで禁止しない。公式の予算対象操作と全tool要求を区別して記録し、制御用スクリプトの呼び出しも予算から除外しない。

この方式では操作の呼び出し方法自体が変わるため、当初は次の3条件を同じ生成・採点環境で比較する案を提示した。後続の改訂では中間条件を省いており、この表を現在の実行契約として扱わない。

| 条件 | 構成 | 比較する意味 |
| --- | --- | --- |
| A | exp001の既存ツールと既存指示 | 元の構成を維持できるかを測る対照 |
| B | 操作を共通skillへ集め、編集への移行は既存指示だけに任せる | A対Bで操作方法の変更自体の影響を測る |
| C | Bと同じ操作方法に、回数・本体差分による探索制限を加える | B対Cで実行側の制御の寄与、A対Cで全変更の実益を測る |

モデル・生成設定・課題129件・28回・8分・最大turn数・コマンド制限・依存環境を固定し、各条件を新しく生成する。旧exp001の保存パッチは参考に残すが、修復後の生成環境での対照の代用にはしない。専用editor・解析担当・新しい検証指示・検索を同時追加しない。

必要な事前確認は、公式compile、sandboxでのskill実行、状態の課題間分離、操作数の整合、制御外のツールや自由なコマンドによって同じ広い探索を継続できないことに絞る。これが成立しなければ実装方式の不成立であり、指示の追加だけに置き換えて「実行側で強制した」とは報告しない。性能を改善する仮説への反証とも区別する。

主指標は同じ採点条件での解決数と課題別の得失。本体未修正、最初の本体編集の操作番号、編集が予算で拒否された件数、agent時間、生成pipeline時間を併記する。Cで編集到達だけ改善し解決数が増えなければ、空パッチ率を理由に採用しない。CがBを上回ってもAを下回れば、制御の効果と操作方法の損失を分けて扱う。僅差ならその比較の反復変動を確認し、既に見た129課題での改善を非公開課題の改善と断定しない。

### 候補選択と採点条件の注意

exp001・exp002のどちらかが成功する62件と、exp001・v19のどちらかが成功する62件は、異なる2組の保存パッチの上限である。同じ課題集合の成功とは限らず、3構成の上限を加算して求めない。現時点のexp002再採点のコマンド制限は240秒、exp003の共通再採点は300秒なので、3構成の選択性能を比較するときは採点条件を統一する。追加採点は選択後の評価にだけ使い、選択器へ結果や採点用テストを渡さない。129課題は既に分析に使っており、新しい未使用評価集合ではない。

公開生成の時間短縮と公式提出の12時間以内の完走も別の確認事項である。今回の制御案で公式タイムアウトが解消すると断定しない。exp003の再提出、実験完了・採用・不採用の判断は、この提案では変更しない。

### 実験数を減らす改訂とバックログへの引き継ぎ

2026-10-14、ユーザーから「リソース・実行時間上あまり多くのことを細かく試せない」と伝えられ、まず編集予算の確保とv19由来の局所編集をまとめる案へ改訂した。その後の「バックログを作成してください」に従い、次の2候補を保存した。詳細・未決事項の正は各候補ファイルとし、ここでは履歴と改訂理由だけを残す。

| 扱い | 候補 | 比較の範囲 |
| --- | --- | --- |
| 次に扱う | [編集予算の確保と局所編集](../../backlog/budget_control_local_edit.md) | exp001対統合構成の2条件。操作方法を移すだけの中間条件、制御のみ/editorのみの条件を省く。 |
| 結果次第で再開 | [変更の伝播確認と実装を呼ぶ検証](../../backlog/change_path_verification.md) | 先行結果を踏まえて親を決め、経路整理とその経路の確認を一緒に追加する。自動で次の実験には進めない。 |

各処理の個別寄与は分からなくなるが、初回は組合せ全体が基準より有用かを判断する。最初の候補では本体未修正が減るだけでは支持せず、解決数と失った成功、実測時間を確認する。バックログ作成時には探索制限後の許可操作・本体差分の判定を未決として残したが、その後のユーザーの「未決事項を決めてください」に従い、固定操作・未編集時の追加読解上限・構文木による差分判定を確定した。後続候補の親の選択規則と、主症状1件・最大2境界条件の確認方法も確定し、両候補を設計可能・実験化未承認へ更新した。公式compile・制御成立・実行時の性能はまだ確認していない。

既存の[事例検索候補](../../backlog/public_fix_retrieval.md)は確定設計を保持して保留し、再開条件を記録した。保存済みパッチを選ぶ案も分析上の選択肢として残るが、今回の必須バックログへ追加しない。新しい上位仮説は作らず、2候補を`HYP-20261009-01`へ紐づけ、v19の`HYP-20261009-02`は関連仮説とする。バックログ作成を実験化・実行・提出の承認とは扱わない。

<!-- BEGIN EXP003 RUNTIME -->

## exp003の公開課題の実行時間

### 全体の分布

ユーザーの分布確認依頼を受け、version 1の121件とversion 4で継続した8件を含む最終 `task_results.json` を集計した。全129件のID一意性、時間の欠損・非有限値・負値がないこと、既存metricsとの時間合計・outcome件数の一致を確認した。新たな生成・採点はしていない。数値の正本は[metrics](../../experiments/exp003_v19_reference_reproduction/metrics.json)の `evidence.public_task_runtime_distribution` とする。

agent時間は公式contextの `start_agent_session()` から `stop_agent_session()` まで。生成pipelineはsandboxの準備からパッチ取得等の後処理まで。課題全体はそれにパッチ検証等を含む。Notebook全体のモデル読み込み・共通依存準備・再開操作は課題別計時に含まれない。

![公開129課題のagent時間分布と累積分布](../images/exp003_public_runtime_distribution_20261014.png)

図の成功・未解決は生成時評価の48件成功を用いる。別途の共通再採点の49件成功とは混ぜない。右の累積分布は各群内の比率であり、全体の成功率を示す曲線ではない。

| 計時範囲 | 最短 | 平均 | 25%点 | 中央値 | 75%点 | 95%点 | 最長 |
|---|---:|---:|---:|---:|---:|---:|---:|
| agent | 46.1秒 | 5分31.5秒 | 3分33.3秒 | 6分45.2秒 | 7分30.0秒 | 7分30.0秒 | 7分30.6秒 |
| 生成pipeline | 47.6秒 | 5分32.7秒 | 3分34.7秒 | 6分46.6秒 | 7分31.4秒 | 7分31.8秒 | 7分32.3秒 |
| 課題全体 | 50.3秒 | 5分39.9秒 | 3分40.7秒 | 6分51.3秒 | 7分31.6秒 | 7分35.2秒 | 9分16.3秒 |

分位点は線形補間で計算した。agent時間の区間別件数は次のとおり。区間は左端を含み右端を含まない。

| agent時間 | 全件 | 解決 | 未解決 |
|---|---:|---:|---:|
| 0〜1分 | 1 | 1 | 0 |
| 1〜2分 | 14 | 12 | 2 |
| 2〜3分 | 10 | 8 | 2 |
| 3〜4分 | 14 | 9 | 5 |
| 4〜5分 | 13 | 7 | 6 |
| 5〜6分 | 5 | 1 | 4 |
| 6〜7分 | 9 | 4 | 5 |
| 7〜8分 | 63 | 6 | 57 |
| 合計 | 129 | 48 | 81 |

7〜8分の63件はすべて450秒±1秒以内に集中し、全129件の48.8%に当たる。このうち未解決57件がtimeoutの記録を持ち、6件は解決している。上限付近で終了した全件を不合格とは扱わない。解決48件だけのagent時間は平均3分43.8秒、中央値3分31.4秒である。

6分を超えた課題は72件、そのうち解決した課題は10件だった。これは時間短縮が成功課題にも影響しうる証拠であり、6分設定で10件を失うという予測ではない。時間予算が変わると生成経路や途中パッチも変わりうるため、新設定の性能・実行時間はこの集計だけで決められない。

agent時間の合計は11時間52分38秒、生成pipeline合計は11時間55分25秒、課題全体の合計は12時間10分44秒。これらは分割実行した課題別時間の単純和であり、単一Notebookの実行時間や、失敗した非公開submissionの実測時間ではない。

再集計の入口は[analyze.py](../../studies/exp003_runtime_distribution_20261014/analyze.py)。[課題別CSV](../../studies/exp003_runtime_distribution_20261014/per_task_timings.csv)、[集計JSON](../../studies/exp003_runtime_distribution_20261014/summary.json)、[SVG図](../../studies/exp003_runtime_distribution_20261014/runtime_distribution.svg)を保存した。

### 課題内容別の分類方法

「不具合修正」「機能追加」などの区分は、問題文中の `Bug fix` / `New feature` の選択、`Fix` / `Add support` / `Refactor` / `perf` / 文書更新などの記述に基づく。公式データに独立した種類ラベルはないため、ここでは分析用の注釈であることを明示する。課題の実行時間・成否は分類の入力にせず、129件すべての表題・本文を確認して[課題別の分類理由](../../studies/exp003_runtime_distribution_20261014/task_type_annotations.tsv)を保存した。本文の長い課題では主目的が読み取れる記述を確認し、リンク先のissue内容は推測で補わない。

| 区分 | 分類基準 |
|---|---|
| 不具合修正 | 作者が既存動作の誤り・回帰・例外・不整合の修復として説明する課題 |
| 機能追加 | 新API・対応型・指定オプション・診断情報などを追加する課題。修正とも読める場合は作者のfeature表記を優先して曖昧さを記録 |
| リファクタリング | 作者がrefactor・再実装・♻️として説明する課題。動作変更も伴う場合は純粋な内部整理とは断定しない |
| 保守 | リリース自動化・テストmatrix・依存対応範囲・非推奨化の管理 |
| ドキュメント | 文書や文書例の修正・更新を主目的とする課題 |
| 性能改善 | 実行・importの高速化を主目的として明記する課題 |
| 判定保留 | 問題文だけでは主目的を一意に決められない課題 |

`rich_3942` はMarkdown stylingの更新としか書かれておらず、`httpx_3672` は機能追加・API名変更・終了処理が併記されるため判定保留とした。保留を除外せず全体129件を維持する。分類に曖昧さがある15件には保留2件を含み、残る13件もTSVに理由を明記した。

### 課題内容別の実行時間

以下の時間はすべてagent実行時間。上限付近は450秒±1秒、未解決timeoutは実行結果のoutcomeがtimeoutだった件数を表す。上限付近でも解決している課題があるため両者を分ける。

![課題内容別のagent実行時間](../images/exp003_runtime_by_task_type_20261014.png)

| 区分 | 件数 | 平均 | 25%点 | 中央値 | 75%点 | 上限付近 | 未解決timeout |
|---|---:|---:|---:|---:|---:|---:|---:|
| 不具合修正 | 86 | 5分21秒 | 3分19秒 | 6分16秒 | 7分30秒 | 42/86（48.8%） | 36 |
| 機能追加 | 24 | 5分49秒 | 4分05秒 | 7分08秒 | 7分30秒 | 12/24（50.0%） | 12 |
| リファクタリング | 6 | 6分27秒 | 6分13秒 | 6分58秒 | 7分30秒 | 3/6（50.0%） | 3 |
| 保守 | 7 | 5分33秒 | 3分56秒 | 6分45秒 | 7分30秒 | 3/7（42.9%） | 3 |
| ドキュメント | 3 | 5分44秒 | 4分51秒 | 6分12秒 | 6分51秒 | 1/3（33.3%） | 1 |
| 性能改善 | 1 | 3分12秒 | 3分12秒 | 3分12秒 | 3分12秒 | 0/1（0.0%） | 0 |
| 判定保留 | 2 | 7分30秒 | 7分30秒 | 7分30秒 | 7分30秒 | 2/2（100.0%） | 2 |

### 分類の曖昧さとリポジトリ構成の確認

分類が曖昧な15件を除いた場合の主要3区分を示す。除外はこの診断表だけで、全体の時間集計や公式評価の分母は変更しない。

| 区分 | 件数 | 平均 | 25%点 | 中央値 | 75%点 | 上限付近 | 未解決timeout |
|---|---:|---:|---:|---:|---:|---:|---:|
| 不具合修正 | 85 | 5分20秒 | 3分19秒 | 6分05秒 | 7分30秒 | 41/85（48.2%） | 35 |
| 機能追加 | 16 | 5分46秒 | 3分54秒 | 7分00秒 | 7分30秒 | 8/16（50.0%） | 8 |
| リファクタリング | 2 | 7分30秒 | 7分30秒 | 7分30秒 | 7分30秒 | 2/2（100.0%） | 2 |

内容とリポジトリの交絡を見るため、不具合修正・機能追加の両方が存在するリポジトリで集計した。少数群の比較を一般化しない。

| 区分 | 件数 | 平均 | 25%点 | 中央値 | 75%点 | 上限付近 | 未解決timeout |
|---|---:|---:|---:|---:|---:|---:|---:|
| fastapi / 不具合修正 | 35 | 5分37秒 | 3分41秒 | 7分30秒 | 7分30秒 | 18/35（51.4%） | 16 |
| fastapi / 機能追加 | 17 | 6分16秒 | 5分54秒 | 7分30秒 | 7分30秒 | 10/17（58.8%） | 10 |
| rich / 不具合修正 | 40 | 5分23秒 | 2分31秒 | 7分30秒 | 7分30秒 | 21/40（52.5%） | 19 |
| rich / 機能追加 | 6 | 5分19秒 | 3分29秒 | 5分14秒 | 7分13秒 | 2/6（33.3%） | 2 |
| requests / 不具合修正 | 11 | 4分23秒 | 2分45秒 | 4分20秒 | 6分12秒 | 3/11（27.3%） | 1 |
| requests / 機能追加 | 1 | 1分02秒 | 1分02秒 | 1分02秒 | 1分02秒 | 0/1（0.0%） | 0 |

### 既存EDAの分類別の実行時間

従来のtask_featuresとtrace_diagnosticsから課題そのものの特徴だけを取り出し、instance_idで一対一に結合した。exp001の時間・合否・失敗原因をexp003へ転記していない。入力tasksのSHA、129件のID集合・repo・問題文長を照合し、各分類軸で件数・時間合計・解決数・timeout数が全体へ戻ることを検査した。

![既存EDA分類別のagent実行時間](../images/exp003_runtime_by_eda_groups_20261014.png)

#### リポジトリ

| 区分 | 件数 | 平均 | 25%点 | 中央値 | 75%点 | 上限付近 | 未解決timeout |
|---|---:|---:|---:|---:|---:|---:|---:|
| fastapi/fastapi | 67 | 5分49秒 | 3分59秒 | 7分30秒 | 7分30秒 | 34/67（50.7%） | 32 |
| Textualize/rich | 48 | 5分23秒 | 3分11秒 | 6分58秒 | 7分30秒 | 24/48（50.0%） | 22 |
| psf/requests | 13 | 4分22秒 | 2分38秒 | 4分20秒 | 7分30秒 | 4/13（30.8%） | 2 |
| encode/httpx | 1 | 7分30秒 | 7分30秒 | 7分30秒 | 7分30秒 | 1/1（100.0%） | 1 |

#### 参照修正の追加・削除行数

| 区分 | 件数 | 平均 | 25%点 | 中央値 | 75%点 | 上限付近 | 未解決timeout |
|---|---:|---:|---:|---:|---:|---:|---:|
| 20行以下 | 81 | 4分56秒 | 2分33秒 | 4分44秒 | 7分30秒 | 31/81（38.3%） | 25 |
| 21〜100行 | 32 | 6分35秒 | 6分20秒 | 7分30秒 | 7分30秒 | 22/32（68.8%） | 22 |
| 101〜500行 | 11 | 6分02秒 | 5分11秒 | 7分30秒 | 7分30秒 | 6/11（54.5%） | 6 |
| 500行超 | 5 | 7分11秒 | 7分30秒 | 7分30秒 | 7分30秒 | 4/5（80.0%） | 4 |

#### 参照修正の本体ファイル数

| 区分 | 件数 | 平均 | 25%点 | 中央値 | 75%点 | 上限付近 | 未解決timeout |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1ファイル | 91 | 5分13秒 | 3分18秒 | 6分05秒 | 7分30秒 | 40/91（44.0%） | 34 |
| 2ファイル以上 | 38 | 6分16秒 | 5分39秒 | 7分30秒 | 7分30秒 | 23/38（60.5%） | 23 |

#### 問題文の文字数

| 区分 | 件数 | 平均 | 25%点 | 中央値 | 75%点 | 上限付近 | 未解決timeout |
|---|---:|---:|---:|---:|---:|---:|---:|
| 200文字以下 | 38 | 6分19秒 | 5分00秒 | 7分30秒 | 7分30秒 | 23/38（60.5%） | 22 |
| 201〜500文字 | 31 | 5分26秒 | 3分35秒 | 6分30秒 | 7分30秒 | 15/31（48.4%） | 15 |
| 501〜1500文字 | 43 | 5分18秒 | 3分18秒 | 6分05秒 | 7分30秒 | 19/43（44.2%） | 15 |
| 1500文字超 | 17 | 4分29秒 | 2分05秒 | 3分44秒 | 7分30秒 | 6/17（35.3%） | 5 |

#### 問題文の記述形式

| 区分 | 件数 | 平均 | 25%点 | 中央値 | 75%点 | 上限付近 | 未解決timeout |
|---|---:|---:|---:|---:|---:|---:|---:|
| 表題・参照先のみ | 19 | 6分38秒 | 5分59秒 | 7分30秒 | 7分30秒 | 13/19（68.4%） | 12 |
| 説明本文あり | 110 | 5分20秒 | 3分18秒 | 6分17秒 | 7分30秒 | 50/110（45.5%） | 45 |

#### コードブロックの有無

| 区分 | 件数 | 平均 | 25%点 | 中央値 | 75%点 | 上限付近 | 未解決timeout |
|---|---:|---:|---:|---:|---:|---:|---:|
| コードブロックあり | 18 | 4分46秒 | 2分23秒 | 5分04秒 | 7分30秒 | 7/18（38.9%） | 4 |
| コードブロックなし | 111 | 5分39秒 | 3分47秒 | 7分30秒 | 7分30秒 | 56/111（50.5%） | 53 |

参照修正行数は追加行と削除行の合計、本体ファイル数はtests・docs・.githubを除く既存EDAの定義を再利用する。これらは参照解を必要とする事後分析であり、非公開課題の推論中の予算配分には使わない。「表題・参照先のみ」は従来の機械的基準、コードブロック有無は問題文のフェンス記号の有無である。本文あり・コードありだから時間が短くなるという因果効果は検証していない。

### 時間分布の解釈と証拠

<!-- BEGIN RUNTIME INTERPRETATION -->
- 不具合修正と機能追加の平均差は約28秒、上限付近の割合は48.8%と50.0%で近い。課題数の多い不具合修正が全agent時間の64.6%、機能追加が19.6%を占める。「機能追加だけが時間を使う」とは言えない。
- 曖昧な分類を除いても、不具合修正85件は平均5分20秒、機能追加16件は5分46秒で、平均差が小さく上限到達率が近いという観測は残る。リファクタリングは6件中4件が曖昧な分類で、残る2件だけから一般化できない。
- FastAPIでは機能追加の平均が不具合修正より約39秒長いが、Richでは平均5分19秒と5分23秒でほぼ同じ。内容別の全体差にはリポジトリの構成も関係し、種類の因果効果とは判断しない。HTTPX・性能改善は各1件、ドキュメントは3件など、少数群の分位点はその少数の観測を記述するだけである。
- 参照修正20行以下は平均4分56秒、21〜100行は6分35秒。本体1ファイルは5分13秒、2ファイル以上は6分16秒で、修正規模の大きい群で時間が長い。ただし行数に対して単調に増えるわけではなく、大きな修正の群は少数である。参照解由来の条件を提出時の予算配分へ使わない。
- 表題と参照先だけの19件は平均6分38秒、上限付近68.4%。説明本文がある110件は5分20秒、45.5%だった。問題文200文字以下の群も長かったが、本文の情報量・内容・リポジトリが重なる観測であり、文を長くすることの効果を測ったものではない。
- 分布は7.5分で打ち切る条件の観測であり、無制限なら解決まで何分必要だったかを示さない。種類の平均や中央値だけで短縮対象・時間予算を決める根拠にはしない。公開課題での単回生成を記述した結果であり、今回の非公開提出の時間超過原因や、新設定の完走・LBを証明するものではない。
<!-- END RUNTIME INTERPRETATION -->

種類別の平均・分位点・1分刻み件数・上限到達数・合否・課題全体の時間は[group_summary.csv](../../studies/exp003_runtime_distribution_20261014/group_summary.csv)、入力SHA・ID照合・曖昧な分類を除く結果・repoとのクロス集計は[group_summary.json](../../studies/exp003_runtime_distribution_20261014/group_summary.json)へ保存した。[課題別CSV](../../studies/exp003_runtime_distribution_20261014/per_task_timings.csv)にも分類・理由・元問題文SHAを結合した。

実験数値の正本は[exp003 metrics](../../experiments/exp003_v19_reference_reproduction/metrics.json)の `evidence.public_task_runtime_distribution`。設定・ZIP・実験statusを変更せず、新たな生成・採点・提出はしていない。

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache MPLCONFIGDIR=/tmp/matplotlib-exp003 uv run --with matplotlib python studies/exp003_runtime_distribution_20261014/analyze.py
```

<!-- END EXP003 RUNTIME -->

## exp001の分析に基づく次の確認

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
