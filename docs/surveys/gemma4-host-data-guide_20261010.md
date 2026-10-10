---
title: Gemma 4 ホスト提供データの内容と用途
date: '2026-10-10'
types:
- survey
hypotheses: []
experiments: []
topics:
- official-data
- data-structure
status: final
summary: 公開129課題と修正前コード、グラフ、埋め込み、実行環境、提出例の用途を実測図3点で解説。推論入力と参照解・検証テストを区別し、公式説明とAPI一覧のファイル数差も記録。
---

# Gemma 4 ホスト提供データの内容と用途

このコンペでは、Pythonの不具合報告や機能追加の依頼を読み、対応するコードを調べて修正するエージェントを作る。ホスト提供データには、**何を直すかを示す課題、修正前のコード、コードを探すための補助情報、正しく直せたかを確認する参照解とテスト、実行環境、提出設定の例**が含まれる。

公開されているのは開発用の129課題である。問題文と修正前コードを使ってパッチを生成し、参照解・検証テストを使って開発時の確認を行う。採点時には非公開課題へ差し替えられ、公開課題で見えている正解情報をそのまま利用できるわけではない。[公式データ説明][data]

確認日: **2026-10-10（日本時間）**。公式説明、Kaggle API（プログラムから利用する取得機能）で全ページを取得したファイル一覧、ローカルの実ファイルを照合した。

## 1. 提供ファイルと用途の一覧

ファイル数は2026-10-10のAPI一覧の実測。容量は一覧のbytes合計であり、snapshotを展開した後のディスク使用量ではない。MiBは1,048,576 bytes、GiBは1,073,741,824 bytes。[取得一覧](../official/archive/host-data-20261010/files.json)・[集計](../../studies/gemma4_host_data/summary.json)

| ファイル・ディレクトリ | 件数・容量の目安 | 入っているもの | 主な用途 |
| --- | ---: | --- | --- |
| `tasks.jsonl` | 1ファイル、129課題、1.89 MiB | 課題ID、問題文、修正前commit、参照解、検証テストなど | 問題の入力、公開課題の学習・分析・検証 |
| `snapshots/` | 129ファイル、20.02 GiB | 課題ごとの修正前Gitリポジトリ | コードの探索・編集・動作確認 |
| `graphs/` | 127ファイル、402.5 MiB | コード内の関数・クラスなどと、その関係を保存したJSON | 関係するコードの探索、周辺コードの確認 |
| `embeddings/` | 127ファイル、445.9 MiB | コードの各要素に対応する256次元ベクトル | ベクトルの類似度を使ったコード検索 |
| `wheels/` | 124ファイル、26.5 MiB | Pythonパッケージのインストール用ファイル | ネットワークなしで依存パッケージを用意 |
| `docker/` | 4ファイル | Dockerfileと古い標準ライブラリの互換用コード | 隔離した実行環境を構築 |
| `sandbox/setup.py` | 1ファイル | パッケージ導入やテスト環境の準備処理 | 課題を実行できる状態にする |
| `sample_submission/` | 10ファイル、0.42 MiB | エージェント設定、プロンプト、追加学習用adapterの例 | 提出物の形式と設定方法を確認 |
| `HARNESS_README.md` | 1ファイル | 評価器・ツール・提出仕様の技術説明 | 各データが実行時にどう使われるか確認 |

合計は**524ファイル、約20.88 GiB**。大部分はsnapshotである。基盤モデル本体の重みはこのファイル一覧に含まれていない。

公式説明はgraphs／embeddingsをそれぞれ「課題名129件＋commit名127件＝256ファイル」としており、課題名側を同じ実体を参照するハードリンクと説明している。一方、今回のAPI一覧に現れたのは**commit名の127件ずつ**だった。129課題すべてについて、`repo`の末尾名と`base_commit`から対応するgraph／embeddingの掲載ファイル名を解決できた。課題数の欠損とは扱わず、ダウンロード時には実際の一覧と照合する。Kaggle上のマウントや一括ZIPで課題名側のリンクがどう現れるかは、この一覧だけでは確定しない。[公式説明の保存本文](../official/archive/host-data-20261010/pages.json)・[対応確認コード](../../studies/gemma4_host_data/inspect_graph.py)

## 2. tasks.jsonl は1行が1つの修正課題

JSONLは、1行に1つのJSONオブジェクトを置く形式である。表形式に読み替えると1行が1課題に相当するが、問題文・参照解・テストは可変長の文字列である。

### 8項目の意味

以下はすべて、実際の公開課題`requests_7205`を例にした説明である。この課題は、RequestsというPythonライブラリが、認証情報ファイル`.netrc`の空の設定を無視するよう修正するもの。長い文章・差分は抜粋または日本語での要約を示す。

| 項目 | 意味と使い方 | この課題の具体例 |
| --- | --- | --- |
| `instance_id` | どの修正課題かを識別する。修正結果やログをこのIDに対応付ける | `requests_7205`。修正前コードのファイル名は`snapshots/requests_7205.tgz` |
| `repo` | 修正するプロジェクトを指定する | `psf/requests`。GitHub上の所有者が`psf`、リポジトリ名が`requests` |
| `base_commit` | そのプロジェクトの、どの時点のコードから修正を始めるかを指定する | `1b40fdd004bfc8ba5301bcf8a6908264e9b6b877`。この値を名前に含むRequestsのgraph／embeddingを使う。ファイルの対応は第4節で説明 |
| `problem_statement` | エージェントに伝える不具合や期待する動作 | 冒頭は`Fix empty netrc entry usage`。本文の要約は「空の認証設定を使ってしまうため、それを無視するように直す」 |
| `hints_text` | 問題文とは別に提供する追加コメントやヒント | `""`、つまり空文字列。この課題には追加ヒントがない |
| `patch` | ホストが用意した修正例。どのファイルをどう書き換えると直るかを示す | `src/requests/utils.py`の条件を`if _netrc:`から`if _netrc and any(_netrc):`へ変更する差分 |
| `test_patch` | 修正の正しさを判定するテストを追加・変更するための差分 | `tests/test_utils.py`へ`test_empty_default_credentials_ignored`を追加。空の認証設定に対して認証情報を返さないことを`assert auth is None`で確認する |
| `created_at` | 元の不具合報告または修正提案が作成された日時。課題の時期を調べるために使う | `2026-02-13T02:07:05Z`。末尾の`Z`は協定世界時（UTC）を表し、日本時間では同日11時07分05秒 |

`patch`と`test_patch`はいずれも、変更前後の行を表す**unified diff**というテキスト形式である。前者は不具合を直す編集、後者はその修正を確かめるテストの編集を記述する。エージェントが出力するのは、自分で考えた修正の差分である。[公式データ説明][data]

全129件で8項目が揃い、`instance_id`の重複は0件。問題文・参照解・検証テストはすべて非空で、**`hints_text`は129件すべて空文字列**だった。`created_at`は2023-07-29から2026-06-20まで。`repo`と`base_commit`の組は127種類なので、課題が異なっても修正前コードの版が共通する場合がある。[実測集計](../../studies/gemma4_host_data/summary.json)

### 公開課題の構成

![公開129課題のリポジトリ別件数。FastAPI 67件、Rich 48件、Requests 13件、HTTPX 1件。](../images/gemma4-host-data/public-task-composition.png)

FastAPIが67件、Richが48件で、合わせて115件、**89.1%**を占める。このため、全体の解決率だけではRequestsやHTTPXでの挙動が見えにくい。特にHTTPXは1件なので、その1件の成否から同リポジトリ全体への得意・不得意は判断できない。

### 問題文と参照解の長さ

![問題文、参照解、検証テストの文字数を対数軸に配置した129課題の分布図。](../images/gemma4-host-data/text-lengths.png)

| 文字列 | 最小 | 中央値 | 最大 |
| --- | ---: | ---: | ---: |
| 問題文 `problem_statement` | 42 | 418 | 10,095 |
| 参照解 `patch` | 176 | 1,159 | 308,489 |
| 検証テスト `test_patch` | 344 | 1,671 | 133,966 |

図の小さい点1つが1課題、菱形が中央値。横軸は10倍ごとの対数目盛で、長い課題も同時に見えるようにした。文字数はPythonの`len()`で数えた文字列長であり、モデルのトークン数や実行時間ではない。参照解・テストの長さは、扱うデータの幅を理解するための集計である。非公開課題の推論で同じ値が得られるとは考えない。[集計・描画コード](../../studies/gemma4_host_data/render_figures.py)

## 3. 具体例で見る問題文・参照解・検証テスト

`requests_7205`は、`.netrc`という認証情報ファイルに空の既定エントリがあると、Requestsが空の認証情報を使ってしまう問題である。問題文は、Pythonの版による空エントリの扱いの違いと、これを無視する意図を説明している。

- **問題文**は直したい挙動を伝える。
- **修正前コード**には、`.netrc`を読む`requests.utils.get_netrc_auth`がある。
- **参照解**は、取得した組が存在するだけでなく、空でない要素を含むかも確認するよう条件を変更する。
- **検証テスト**は空の既定エントリを持つ`.netrc`を用意し、認証情報を返さないことを確認する。

参照解の変更箇所を抜粋すると、次の1行の置換になる。

```diff
-            if _netrc:
+            if _netrc and any(_netrc):
```

`test_patch`は、この変更が必要になる状況を作って、期待どおりに動くかを調べる。実データで追加されるテストの本文は次のとおり。

```python
def test_empty_default_credentials_ignored(self, tmp_path, monkeypatch):
    """Empty default credentials should not be returned."""
    netrc_path = tmp_path / ".netrc"
    monkeypatch.setenv("NETRC", str(netrc_path))
    with open(netrc_path, "w") as f:
        f.write("machine example.com login user password pass\ndefault\n")

    auth = get_netrc_auth("http://httpbin.org/")
    assert auth is None
```

このテストは、一時ファイルに通常の認証設定と空の`default`設定を作り、`get_netrc_auth`が空の設定を無視するか確認する。`assert auth is None`は「認証情報が返ってこなければ合格」という判定である。この呼び出しはURLに対応する認証設定を読む処理であり、ここでHTTP通信を行うものではない。

ここで学ぶべき対応は、**問題文が要求を示し、snapshotが編集対象を提供し、patchが修正例を示し、test_patchが検証方法を示す**という関係である。エージェントの生成パッチが参照解と文字列として一致する必要はなく、採点では適用後のテストの成否を確認する。[公式評価説明][evaluation]・[実例の集計](../../studies/gemma4_host_data/graph_summary.json)

## 4. snapshots は修正前のコード全体

### base_commit は修正を始める時点を指定する

Gitの**commit**は、ある時点のファイルの状態と変更履歴を記録したもの。このデータでは各commitを40文字の識別値で指定し、公式説明ではその値をSHAと呼んでいる。**`base_commit`は「この課題は、この状態のコードから修正を始めてください」という指定**である。

`repo: psf/requests`だけでは、Requestsのいつのコードを使うかが決まらない。最新版では対象の不具合が直っていたり、関数名や配置が変わっていたりする場合がある。そこで`base_commit`まで指定し、全員が同じ修正前コードを対象にする。[公式データ説明][data]

`snapshots/<instance_id>.tgz`は、各課題の`base_commit`に対応するGitリポジトリを圧縮したもの。評価環境では`/workspace`へ展開され、エージェントはそこにあるファイルを読み、編集し、必要な動作確認を行う。

公式説明では、snapshotから`base_commit`より後のGit履歴を除去してあり、将来の修正commitを`git log`から読めない構成としている。[公式データ説明][data]・[Harness §4.2][harness]

### 同じ時点のコードと探索用データを選ぶ

`requests_7205`では、次のようにファイルを対応付ける。

```text
instance_id: requests_7205
repo:        psf/requests
base_commit: 1b40fdd004bfc8ba5301bcf8a6908264e9b6b877

snapshots/requests_7205.tgz
graphs/requests_1b40fdd004bfc8ba5301bcf8a6908264e9b6b877.json
embeddings/requests_1b40fdd004bfc8ba5301bcf8a6908264e9b6b877.npz
```

この対応を使うと、次の3つを同じ時点のコードに揃えられる。

| 選ぶファイル | この課題での意味 |
| --- | --- |
| `snapshots/requests_7205.tgz` | エージェントが実際に読む・編集する、指定commit時点のRequestsのコード |
| `graphs/requests_1b40fdd0….json` | 同じコードにある関数・クラスと、それらの関係を記録したデータ |
| `embeddings/requests_1b40fdd0….npz` | 同じコードにある関数・クラスを検索するための数値データ |

表のcommitは省略表記で、実際のファイル名は上のコードブロックのとおり。**「修正対象の版とgraph／embeddingを揃える」とは、編集するコードと、そのコードを探すための補助データを、同じ`base_commit`のものから選ぶこと**を意味する。

例えば古いコードを編集しているのに新しい版のgraphを使うと、検索結果に、手元にはまだ存在しない関数が出る可能性がある。snapshotは`instance_id`で選び、graph／embeddingは`repo`の末尾名と`base_commit`で選ぶことで、この取り違えを避ける。

## 5. graphs と embeddings はコード探索の補助情報

### graphs の中身と用途

公式説明では、抽象構文木（AST: Abstract Syntax Tree）などから生成したコードの呼び出し・依存関係を、NetworkX形式のJSONとして提供している。関数・クラスなどのコード要素を**ノード**、要素同士の関係を**辺**として表す。[公式データ説明][data]

| JSON内の項目 | 意味 |
| --- | --- |
| `directed` / `multigraph` | 辺の向きを持つか、同じノードの組に複数の辺を持てるか |
| `nodes[].id` / `name` | モジュール名・クラス名などを含むコード要素の名前 |
| `nodes[].text` | そのコード要素のソース本文 |
| `edges[].source` / `target` | 辺の始点・終点となるノードID |
| `edges[].type` / `key` | 関係の種類と、同じノードの組にある辺を区別する番号 |

例えば関数名が分かった後に、`get_code_neighbors`で関連ノードを探し、`get_code_subgraph`で選んだノード間の関係を調べられる。コード全体を順に読む代わりに、関連箇所を絞るための情報である。

### embeddings の中身と用途

embedding（埋め込み）は、コード要素を数値の並びで表したもの。`.npz`はNumPyの配列をまとめた圧縮ファイルで、ノードIDをキーとして256次元の`float32`配列を保持する。graphのノードIDと対応付けることで、ベクトルに近いコード要素を見つけ、その本文を読むことができる。[公式データ説明][data]

`search_similar_code`はこの情報を使う。ただし、確認した公式実装では任意の自然言語をその場で新しいベクトルへ変換する仕組みではなく、**保存済みのノード名などから既存のベクトルを取得**する。まず問題文や文字列検索から関数・クラス名を見つけ、例えば`get_netrc_auth`のような名前で検索する使い方が適合する。[Harness §6.3][harness]・[確認した公式wheelの版](../../studies/gemma4_host_data/source_evidence.json)

### 実ファイルを使った可視化

`requests_7205`に対応する1組を取得して確認したところ、graphは**732ノード・1,826辺**、embeddingは**732個すべてが256次元float32**だった。ノードIDとembeddingキーは一致し、欠損・非有限値・ゼロベクトルはなかった。この確認は1組についての結果であり、全127組の内容検査ではない。[実測集計](../../studies/gemma4_host_data/graph_summary.json)

![requests_7205のget_netrc_auth周辺の実グラフの隣接行列と、同じ関数のベクトルに近い6ノードの類似度。](../images/gemma4-host-data/graph-and-embeddings.png)

左図は、`get_netrc_auth`とその周辺4ノードの**隣接行列**。行が`source`、列が`target`で、1は該当する辺が保存されていることを表す。ここでは`calls`という種類の辺が双方向に格納されている。名前が`calls`でも、各矢印をPython実行時の呼び出し方向と同一視せず、実際のコード本文も読む必要がある。

右図は、同じ関数のベクトルと他の731ノードとの**コサイン類似度**、すなわちベクトルの向きの近さを計算した上位6件。検索元自身は除いた。構造的に隣接するノードと、ベクトルが近いノードは同じとは限らず、どちらも修正すべき場所を保証する情報ではない。右図は保存配列から直接計算したもので、公式ツールを実行した応答の再現ではない。

図中のA〜Eに対応する完全なノード名は次のとおり。

| 記号 | ノードID |
| --- | --- |
| A | `requests.utils.get_netrc_auth` |
| B | `requests.sessions.Session.prepare_request` |
| C | `requests.sessions.SessionRedirectMixin.rebuild_auth` |
| D | `tests.test_utils.TestGetNetrcAuth.test_not_vulnerable_to_bad_url_parsing` |
| E | `tests.test_utils.TestGetNetrcAuth.test_works` |

graphの`nodes[].text`とembeddingは生成時のコードに対応する。エージェントが編集した後の内容へ自動更新されると仮定せず、変更後の確認には`/workspace`の実ファイルとテストを使う。

## 6. wheels・docker・sandbox は実行環境のためのデータ

### wheels

`.whl`はPythonパッケージのインストール用ファイル。公開一覧には124件あり、`pytest`や対象ライブラリの依存パッケージなどが含まれる。sandbox内では`/wheels/`として利用し、インターネットから取得せずにパッケージを導入するために使う。**学習用の課題やモデル重みではない。**[公式データ説明][data]

過去のコードが要求する依存パッケージと、実際に入った版の組み合わせは動作に影響する。検証テストが失敗した場合には、コード修正の誤りと、importエラーなどの実行環境の問題を区別する。

### docker と sandbox/setup.py

`docker/Dockerfile.sandbox`と`Dockerfile.public`はPython 3.13を使う環境の構築定義。後者には公開課題用wheelsのコピーがある。`imp.py`と`telnetlib.py`は、古いコードが使う標準ライブラリへの互換対応である。`sandbox/setup.py`は依存パッケージの確認・導入、編集したソースを直接使うインストール、テスト設定などの準備を担う。[取得したファイルの一覧とSHA-256](../../studies/gemma4_host_data/downloads.json)

公式Harnessでは、こうした準備と修正前コードの展開が終わってからエージェントが作業する。採点では別の新しい環境へ生成パッチと検証テストを適用する。エージェントが手元の環境で通したテストと、採点用テストの合格は区別する。[Harness §§4・8][harness]

## 7. sample_submission と HARNESS_README の読み方

`sample_submission/`は**エージェントの設定例**である。通常の表形式コンペの`sample_submission.csv`のような「予測値を埋める表」ではない。Google ADK（Agent Development Kit）に読み込ませるYAML設定と、その参照ファイルが入っている。

指定の基盤モデルは`gemma-4-31b-it-qat-w4a16-ct`。基盤モデル本体、任意で利用するLoRAの追加重み、`embeddings/`のコード検索用ベクトルは、それぞれ異なるものとして扱う。[Harness §3][harness]

| サンプル内のファイル | 役割 |
| --- | --- |
| `agent.yaml` | ルートのエージェント。モデル、指示、使えるツール、補助エージェントなどを指定 |
| `prompts/system.md` / `analyzer.md` | エージェントへ渡す行動指示 |
| `configs/sampling.yaml` | 生成時の設定 |
| `sub_agents/code_analyzer.yaml` | コード調査を担当する補助エージェントの例 |
| `eval_config.yaml` | 課題ごとの時間・ツール呼び出し数などの予算 |
| `adapters/main_lora/` / `tool_lora/` | LoRA（Low-Rank Adaptation、少数の追加パラメータを学習する方式）の設定と重みの例 |

`agent.yaml`は別ファイルを参照するため、1ファイルだけをコピーしても例全体は揃わない。今回ローカルにはテキスト設定・プロンプト・adapter設定JSONを取得したが、adapterの重みは取得していない。**このローカルコピーを実行可能な提出物として検証したわけではない。**サンプルの予算・プロンプト・adapterは形式の例であり、最良の設定や精度を示すものではない。

`HARNESS_README.md`のHarnessは、エージェント起動、ツールの提供、実行制限、パッチ抽出、テスト評価をまとめて扱う評価器を指す。特にデータを使う際は、§4の環境準備、§5の入力の渡し方、§6.3のグラフ検索、§8のテスト検証が役立つ。[公式Harness説明書][harness]

## 8. 開発・学習・推論・評価で使う情報を分ける

| 目的 | 主に使うもの | 注意点 |
| --- | --- | --- |
| プロンプトやコード探索の改善 | 問題文、修正前snapshot、対応するgraph／embedding、提供されるヒント | その評価対象の参照解・追加検証テストを推論入力へ混ぜない |
| 追加学習の教師を作る | 公開課題の問題文・修正前コード・参照解 | 開発評価へ使った課題での結果と、未使用課題での結果を区別する |
| 評価環境の確認 | 修正前snapshot、`patch`、`test_patch`、実行環境 | 参照解を使った合格はエージェントの解決数ではない |
| エージェントの性能確認 | エージェントが生成したパッチ、`test_patch` | 差分の文字列一致ではなく、適用とテストの成否を確認 |
| 提出設定の作成 | `sample_submission/`、`HARNESS_README.md` | 参照ファイルを含むZIPの構造を揃える |

公開データには学習に使える参照解もあるが、現在このリポジトリでは129課題を開発評価に使っている。追加学習へ進む場合は、学習前に未使用の評価課題をどう確保するか決める。設定を繰り返し選ぶために使った公開課題のスコアは、未知の課題への性能推定としては楽観的になり得る。[現行の検証方針](../03_validation.md)

### patch と test_patch が見える範囲

ここでは、**エージェントが問題文とコードから修正を考える処理を「推論」**、その修正をテストして正しさを判定する処理を「採点」と呼ぶ。エージェントを開発する自分と、推論中のエージェントとでは、扱う情報を分ける。

公開課題の`tasks.jsonl`には`patch`と`test_patch`も入っているため、**開発者である自分は、修正例と採点用テストの両方を読める**。学習用のデータを作ったり、失敗した修正を分析したり、評価環境が動くかを確かめたりするために利用できる。[公式データ説明][data]

一方、このリポジトリで「エージェントが自分で修正できるか」を測る場合は、**いま解かせる課題の`patch`と`test_patch`を推論入力から外す**。`tasks.jsonl`の1行全体をそのままプロンプトへ貼ると、修正例や採点用テストもエージェントに見えてしまう。[現行の検証方針](../03_validation.md)

| 情報 | 自分が公開課題を調査・分析するとき | その課題を推論中のエージェント | 生成パッチを採点する処理 |
| --- | --- | --- | --- |
| 問題文、修正前コード、修正前からあるテスト | 読める | 読んで修正を考える | 修正前コードを再用意し、テストの実行に使う |
| `patch`：ホストの修正例 | 読める。学習・分析・環境確認に使える | 入力に含めない。エージェント自身に修正を考えさせる | 通常の性能評価ではエージェントの生成パッチを使う。参照解による環境確認は別に行う |
| `test_patch`：採点用テストの追加・変更 | 読める。検証方法の確認に使える | 入力に含めず、修正前コードにも事前適用しない | エージェントの修正を適用したコードへ追加・変更し、必須テストを実行する |

`requests_7205`を解かせる場合は、次のようになる。

1. **推論**：エージェントに問題文と修正前のRequestsのコードを与える。エージェントはファイルを調べ、修正を生成する。
2. **採点**：評価器が元のコードを新しい環境に用意し、エージェントの修正を適用する。続いて`test_patch`で空の認証設定を確認するテストを追加して実行する。
3. **分析**：開発者は生成された修正、テスト結果、必要なら参照解を読み、何ができて何ができなかったかを調べる。

最初からエージェントへ`patch`を渡した場合、その1行を写せばこの修正はできてしまう。`test_patch`を先に渡した場合も、ホストが用意した具体的な入力と合格条件まで分かる。その結果は、同じ情報を与えない非公開課題での性能とは分けて扱う。ここで述べているのは**評価対象課題の正解情報を推論に混ぜないという評価方法**であり、公開データを学習・分析に使えないという意味ではない。

### 修正前からあるテストと test_patch で追加するテスト

Pythonのリポジトリには、通常、すでにテストコードがある。そのため、修正前のsnapshotやgraphにもテストのコードが含まれる。

| `requests_7205`の例 | いつからあるか | エージェントの推論での扱い |
| --- | --- | --- |
| `TestGetNetrcAuth.test_works` | 修正前からあるテスト。取得したgraphにも収録 | 読んで通常の認証処理を理解したり、実行して動作を確認したりできる |
| `TestGetNetrcAuth.test_not_vulnerable_to_bad_url_parsing` | 修正前からある別のテスト。取得したgraphにも収録 | 既存の動作やテストの書き方を調べるために使える |
| `TestGetNetrcAuth.test_empty_default_credentials_ignored` | この課題の`test_patch`が追加するテスト | 推論前には追加しない。エージェントの修正ができた後、評価器が採点に使う |

つまり、**修正前からあるテストは作業対象コードの一部として読めるが、ホストが採点のために追加するテストは推論入力から外す**、という区別である。エージェントが問題文から自分で再現コードや動作確認を作ることはできる。ホストの`test_patch`を見せることとは分けて考える。[実グラフの集計](../../studies/gemma4_host_data/graph_summary.json)・[Harness §§5・8][harness]

### 非公開採点時のファイル名が意味すること

非公開の本番課題では、ホストが最初から情報を分けて配置する。[公式データ説明][data]

| 公式説明にある配置 | 役割 |
| --- | --- |
| 公開データの`tasks.jsonl` | 自分が開発に使う課題データ。問題文に加え、修正例`patch`と検証用`test_patch`も入っている |
| 非公開推論用の`rerun/tasks.jsonl` | 本番でエージェントを動かすための課題データ。参照解`patch`を含めず、採点用`test_patch`はホスト側に分離される |
| ホスト側の`secret/solution.parquet` | 本番の採点に使う非公開データ。検証テストを保持し、生成された修正の正しさを評価器が調べる |

`rerun`や`secret`はホスト側の用途別の配置を示す名前であり、自分がローカルに同名のフォルダを作るという指示ではない。公開課題では自分から修正例とテストが見えるので、本番と同じ情報で修正能力を測るには、自分の評価処理で推論用と採点用を分ける。

### 環境確認とモデルの性能確認

ホストはデータの作成時に、修正前コードへ検証テストを適用すると失敗し、参照解も適用すると合格することを確認したと説明している。ただし、利用者側で異なるPython・依存パッケージの版を使えば同じ結果になるとは限らない。参照解が通るかという環境確認と、エージェントの生成パッチが通るかという性能確認を分けて記録する。[公式データ説明][data]

実際の採点では必須テストの合格を確認し、テスト自体や実行設定への改変は戻してから検証する。参照解そのものを出力したり、テストを削って通したりすることを、未知の課題の修正能力と扱わない。[Harness §8][harness]

## 9. 公開課題と非公開テスト、提出物の違い

公式データ説明では、非公開テストは**private repositoriesから作られた約120課題**で、公開リーダーボード用と最終順位用の非公開部分へおおむね半分ずつ分かれる。「公開129課題」と「公開リーダーボード用の非公開テスト」は異なる集合である。約120は概数であり、出力行数を固定する根拠にはしない。[公式データ説明][data]

公開課題と非公開テストは類似の作成手順、同じグラフ生成方法・検証基準で用意したと説明されているが、非公開側が公開4リポジトリと同じ内容・構成比であることは意味しない。

提出するのは、ルートに`agent.yaml`を含む**`submission.zip`**。そのエージェントを評価器が動かした結果として、内部で**`submission.parquet`**が生成される。

| ファイル | 誰が用意するか | 中身 |
| --- | --- | --- |
| `submission.zip` | 参加者 | エージェント設定、プロンプト、必要な参照ファイルなど |
| `submission.parquet` | 評価器の推論処理 | `id`と`prediction`。課題IDとエージェントが生成したパッチ |
| `secret/solution.parquet` | ホスト、非公開 | 採点に必要な検証テストなど |

`submission.parquet`は今回の524ファイル一覧に入っている学習データではなく、実行で生成される出力である。`prediction`が問題文への説明文ではなく、コードへ適用する差分になる点が、このコンペの出力仕様の要点である。[公式データ説明][data]・[公式評価説明][evaluation]

## 10. 確認範囲と再生成

- 対応する上位仮説: なし
- 対象実験: なし

今回内容を確認したのは、ローカルの`tasks.jsonl`全129件、公式データ説明・評価ページ、全524ファイルのAPI一覧、Requestsのgraph／embedding各1件、Docker・sandboxのテキスト、サンプルのテキスト設定、公式Harness説明書と既存取得済みの`swegemma 0.2.10`の該当ソースである。

全snapshotや全graph／embeddingの内容、非公開テスト、サンプルadapterの品質、実際の採点はこの解説では検証していない。snapshotの履歴除去や非公開データの配置はホストの説明に基づく。測定した公開データの特徴と区別して読む。

- [公式ページ保存本文](../official/archive/host-data-20261010/pages.json)、[全ファイル一覧](../official/archive/host-data-20261010/files.json)
- [入力のSHA-256・参照した公式実装](../../studies/gemma4_host_data/source_evidence.json)、[今回取得した小容量ファイル](../../studies/gemma4_host_data/downloads.json)
- [課題の集計](../../studies/gemma4_host_data/summary.json)、[graph／embeddingの集計](../../studies/gemma4_host_data/graph_summary.json)
- [取得スクリプト](../../studies/gemma4_host_data/fetch_sources.py)、[実例取得スクリプト](../../studies/gemma4_host_data/fetch_examples.py)、[課題集計コード](../../studies/gemma4_host_data/inspect_inputs.py)、[グラフ確認コード](../../studies/gemma4_host_data/inspect_graph.py)
- [図の生成スクリプト](../../studies/gemma4_host_data/render_figures.py)、[PNG・SVG](../images/gemma4-host-data/)

図は元データを配置した状態で、リポジトリルートから再生成できる。日本語フォントはWindowsのMeiryoまたはNoto Sans CJKを利用し、別の場所なら`--font`で指定する。

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache MPLCONFIGDIR=/tmp/gemma4-mpl \
  uv run --with matplotlib python studies/gemma4_host_data/render_figures.py
```

[data]: https://www.kaggle.com/competitions/gemma-4-developer-agent/data
[evaluation]: https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/evaluation
[harness]: https://www.kaggle.com/competitions/gemma-4-developer-agent/data?select=HARNESS_README.md
