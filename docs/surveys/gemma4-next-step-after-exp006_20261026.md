---
title: exp006後の公開情報再調査と次の実験方針
date: '2026-10-30'
types:
- analysis
- survey
hypotheses:
- HYP-20261009-01
- HYP-20261009-02
- HYP-20261014-01
experiments:
- exp001_budget_fit_baseline
- exp002_issue_reproduction_verification
- exp003_v19_reference_reproduction
- exp004_budget_control_local_edit
- exp005_external_rebench_edit_sft
- exp006_budget_aware_official_tools
topics:
- public-notebooks
- error-analysis
- fine-tuning
status: final
summary: 10月の公開31課題ではBudget-Fit/Budget-Awareとも9件。exp006の公開129課題は51件解決、同一ZIPの公式採点は0.15と0.12。当時優先したexp005の学習有無比較は終了し、11月28日に自前のv13重みを不採用とした。
---

# exp006後の公開情報再調査と次の実験方針

作成日: 2026-10-26。最終調査・更新: 2026-10-30 JST。これは調査と推奨の記録であり、実験の採用・不採用・完了判断や、新しい実験の実行承認ではない。10月30日の追加証拠と推奨は直下にまとめ、10月26日の調査範囲・当時の判断は後段に残す。

## 2026-10-30: 次に比較するもの

2026-11-28の後続判断。当時推奨した exp005 の全167課題比較が終了し、自前 v13 重みの不採用が決まった。以下は10月時点の理由を残す。[exp005 の判断](../../experiments/exp005_external_rebench_edit_sft/result.md#ユーザー判断)・[現在の比較候補](../../backlog/KAGGLE_DIRECTION.md#未着手バックログ)

**最優先はexp005の学習あり／なしの初回比較である。ただし、編集SFTが公開例で成功したからではない。** 既存の31B・公式ツール・28回／8分を固定したまま、正しい編集呼び出しを出す能力が変わるかを判別する。新たな高LB promptのコピー、教師データの追加拡張、小型モデルへの変更を先に挟まない。exp005と同種の編集だけの学習も既に公開されているため、新規性や確立した改善法を理由にしない。

### 現在分かっている結果

- exp006は公開129課題中51件、比較対象exp001の保存パッチ再採点は54件。得失は8勝11敗。生成環境が同一ではない単回の履歴比較で、3件差をpromptの因果効果とは扱わない。
- exp006の公式ref `57663950`は**LB 0.15**で正常終了。同じZIP・同じNotebook versionの再提出 `57768077`は10月30日のAPI照会でも**pending**だった。[今回の照会](../../studies/gemma4_public_updates_20261030/submissions.csv)、[実験の正本](../../experiments/exp006_budget_aware_official_tools/result.md)。初期2件のsystem errorを現状の最終結果として説明しない。
- exp001も公式LB 0.15だが、採点日は異なる。この一致から同等性を証明できない一方、Budget-Awareが安定して0.22を出す構成とは確認できていない。
- exp005は、10月29日の最新保存記録で4,518課題の処理・教師1,865例が検証済み。これは学習用だけの件数ではなく、まだ学習後の解決率ではない。残る独立698課題を4本で処理し、Hydrusの3課題は別途未完了。今回、その実行の変更・再開・学習開始はしていない。[現在の記録](../../experiments/exp005_external_rebench_edit_sft/SESSION_NOTES.md)。

### 最新公開情報が変える判断

| 一次資料 | 確認したこと | 次の設計への含意 |
| --- | --- | --- |
| [Public Agent Ideas and Evidence](https://www.kaggle.com/code/dmitriigluzdov/gemma-4-public-agent-ideas-and-evidence) | 31Bで同じ31課題を比較し、Budget-Fit 9件、Budget-Aware 9件、各々に補助ツールを足すと8件。元CSVから再集計して一致した。 | promptの置換だけを次の本命にする根拠が弱い。編集fallbackは一度も使われておらず、この機能の効果を反証した実験ではない。 |
| [Score To](https://www.kaggle.com/code/leoprovorov/score-to-gemma-4) | 最新のスコア順一覧で上位だが、4ファイルの内容ハッシュは既存Budget-Fitの`c9829b6a…5003364`。新しい学習・構成ではない。 | 同じ構成を別の高スコアNotebookとして再実験しない。 |
| [Same Check Before and After](https://www.kaggle.com/code/denpugovkin/gemma-4-same-check-before-and-after) | 10月29日版は9ツールから禁止済みの3ツール宣言だけを削除する候補。作者の既存最高は0.15、この候補のCV/LBは未測定と明記。 | 6ツール化は独立した小変更の候補に留める。検証を加える既知の成功例とは呼ばない。 |
| [31BのSFT比較](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751596) | 98課題で基準38件、外部全履歴の学習は31件または37件。学習損失の低下は解決数の改善を保証しない。 | 全履歴を大量に追加する方向へexp005を拡張しない。今回の編集だけの学習とも同一条件ではない。 |
| [Is LoRA really helpful?](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753793) | 10月29日投稿。E4Bの公開履歴・強い教師・自己成功例の学習を反復比較したが基準超えなしと作者報告。公開履歴は約900例、教師ごとの13例は小規模。 | 追加学習への期待は控えめにする。E4Bの報告を31B・編集操作だけの学習の反証にはしない。 |
| [Copying Bug](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753277) | E4B QATの選択されたコピー入力18件で失敗15→1を作者報告。31Bの修正課題全体の改善ではない。 | 31Bへtensor修復を転用する根拠はない。コピー成功率を課題解決率に読み替えない。 |
| [スコア変動の議論](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753524) | 小差の解釈に注意する報告。本文の分散は仮定付きsimulationで、コメントの反復実測とは別。予算増加の効果もコメントを受け「未証明」へ訂正。 | 単発LB、模擬分散、作者の推定件数を改善の確証にしない。再提出待ちを次の品質比較の開始条件にしない。 |

31課題比較はpyairtable 7、django-axes 7、polyfactory 13、bandit 4。空パッチ0/31、参照解31/31。Budget-Awareは基準に2勝2敗。これは1 seedで選択にも使った開発集合で、A100・8並列clientの時間をL4直列の所要時間へ換算して実行可否を決めない。[取得したprotocol](../../studies/gemma4_public_updates_20261030/paired_screen/fresh_screen_protocol.json)、[課題別CSV](../../studies/gemma4_public_updates_20261030/paired_screen/fresh_screen_task_metrics.csv)、[再集計](../../studies/gemma4_public_updates_20261030/paired_screen_verified.json)。

**実測として使わない表示も確認した。** [Loop Breaker](https://www.kaggle.com/code/robinamirbahar/gemma-4-loop-breaker-adk-agent)の13.8%→24.1%という改善図は、確認したコードでは数値配列の直接代入であり、その改善を測った課題別評価に接続していない。[E2B LoRA Notebook](https://www.kaggle.com/code/boristown/gemma-4-e2b-lora-fine-tuning-swe-agent-baseline)には、学習用重みがない場合に指数式で損失を作り、乱数でadapterを作る分岐がある。実学習する分岐もあるが、これらの曲線や互換性確認だけを学習効果の証拠にしない。各Notebookの意図や作者を推測せず、確認できた実装と不足する実測を区別する。[静的抽出](../../studies/gemma4_public_updates_20261030/extracted/)。

### exp006の編集失敗に関する補正

前回、正常に読んだコード中の`ValidationError`を誤って数えていた点は修正した。しかし、その際の集計は別形式の`mandatory input parameters are not present`を見落としていた。旧JSONの`argument_error_tasks: 0`を「引数エラーはない」という根拠にしてはいけない。元traceのSHAを照合し、エラー応答だけを読み直した結果は以下。

| 失敗の種類 | 応答数 | 発生課題 | そのうち最終不正解 |
| --- | ---: | ---: | ---: |
| 必須引数の欠落 | 114 | 18 | 12 |
| `FileEditError` | 19 | 8 | 6 |
| どちらかが発生 | — | 23 | 16 |

必須引数欠落は`edit_file`107回、`write_file`7回。同一関数・同一引数で失敗した要求を3回以上繰り返す課題が11件あった。呼び出しIDを同一性の比較に含めていない。拒否された要求数と予算計上されるtool call数は異なるため、「114回の予算を使った」とは説明しない。[集計コード](../../studies/gemma4_public_updates_20261030/check_edit_errors.py)、[課題別結果](../../studies/gemma4_public_updates_20261030/edit_errors.json)。

一方、前回の「失敗78件中67件は参照解の変更ファイルを読めた」「39件は同じファイルへ変更しても不正解」という観測は維持する。ファイル一致は正しい箇所・意味の理解を保証しない。16件すべてを呼び出し修復で救えるわけでもなく、これらの群は重複する。**有効な編集を出す能力と、正しい内容へ直す能力の両方を最終解決数で評価する**のが次の比較になる。

### 最初に行う比較の設計

[exp005の既存契約](../../experiments/exp005_external_rebench_edit_sft/requirements.md)を維持する。初回比較の前に新しい教師方式・検証工程・promptを混ぜない。

| 項目 | 比較内容 |
| --- | --- |
| 対照 | exp001の未学習31Bを、新候補と同じ環境で新規生成。過去54件だけを対照にしない。 |
| 候補 | exp005で作る編集操作のLoRAを追加。モデル・prompt・公式tool・28回／8分は対照と同じ。 |
| 入力 | issue、親の指示とtool定義、実際の修正前コードの読み取り応答、直前最大2回の編集。 |
| 教師・損失 | 適用・テスト確認済みの次の`edit_file`/`write_file`呼び出し。現在の呼び出しの出力tokenだけを学習し、探索・思考全文は教師にしない。 |
| 評価 | 公開129課題と、学習に使わない外部リポジトリの確認用splitを別集計。最初のissueから自力で探索・編集させる。 |
| 主指標 | 課題別の追加成功と失った成功、課題全体の解決数、全件生成の実測時間。引数成功率や学習損失は補助指標。 |
| 結果の判断 | 両集合で改善方向が一致すれば次へ。公開差が絶対値3件以内、または方向不一致なら、既存契約どおり同じ条件を合計3回まで比較する。 |

adapterの読み込み成功だけで適用済みとはせず、既存契約の固定入力での出力確率差を確認する。一方、[主催者回答](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749528)は当該例でadapterが適用されていると説明しており、「LoRAは全般に無効」という前提で調査をやり直さない。

### その結果で次に変えるもの

1. **解決数が増え、外部でも同方向、実時間も制限内:** その固定構成の公式評価を次候補とする。実験の採用とsubmissionはユーザー判断。追加データや別promptを同時に入れない。
2. **編集形式は改善するが、正しいファイルの誤修正が残る:** 次の新規比較は、Gemma自身が到達した失敗途中のコード・観測を入力にする編集学習を推奨する。正解を知って読む箇所を揃えた教師と、実際の推論状態の差を変える。
3. **適用が成立しても解決数が増えない:** 同じ正解編集の教師を単純に増やすことは優先しない。失敗状態からの学習と、既存の他リポジトリ修正事例検索のどちらが、残った誤りに必要な情報を加えるかで次を選ぶ。追加学習全般の棄却はしない。
4. **学習・adapter適用・評価環境が不成立:** 品質上の反証とはせず、その不成立だけを修復する。新しい手法へ置き換えて比較を曖昧にしない。

失敗状態からの学習を行う場合は、外部の学習側repoだけでGemmaを動かし、変更された現在ファイルと実際のエラーを保存する。教師は、その現在状態へ適用して参照解と同じソース状態に到達でき、採点にも通る追加編集にする。モデルが読んでいない箇所を知っているかのような教師は作らず、必要な文脈がない例は追加の読み取りを含む設計にするか初回対象外とする。確認用repoと公開129課題の正解は教師に使わない。比較は教師token数・学習条件を揃えた元の編集学習対照を持ち、最終的にはissue開始からの解決率で判断する。これは**未実証の提案**であり、混合割合・採集停止位置等は実験化時に確定する。今回exp005の契約へは混ぜない。

### 今回優先しないものと理由

- **別の高LB prompt再現:** 最新上位にも既存構成の再包装がある。31課題の対照比較と自分たちの結果は優位性を示していない。
- **6ツール化、temperature、短い思考の細かな調整:** 次の問いとしては残るが、最新資料でも解決率の確かな改善は未確認。未完了の学習有無比較を先送りする理由にはしない。
- **全課題へのreviewer、全体テスト、2本生成して選択:** exp003/004で実行時間の問題を経験し、exp002も検証指示だけでは増えなかった。exp001/006の正解和集合62件は正解を知る上限で、推論時の選択法ではない。これは複数候補生成全般の反証ではない。
- **現在repoの検索順位改善を最優先:** 場所未発見の課題には意味があるが、exp006の多数の失敗はファイルを読んだ後。GemmaLocの検索改善も修正成功の安定した改善には直結していない。
- **31BからE4Bへ変更してコピー修復adapterを追加:** 18件のコピー入力に対するE4B固有の報告から、31Bの課題解決率を予測できない。
- **非公開採点環境の改変を前提にする案:** [tool callのparser報告](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753521)は作者の31B実行で約1%との記述で、[要約時samplingの報告](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753225)は解決率への影響未測定。ローカルだけを修正した優位性を公式スコアへ持ち込まない。

### 今回の取得範囲と限界

10月30日JSTに、最新実行順371 Notebook、スコア順200、vote順100、279 Discussionの一覧を取得し、選定した12 Notebookと18 Discussionを保存・精読した。一覧間は重複し、全公開コードの網羅監査ではない。Notebookセルは実行していない。公開スコア順では引き続きBudget-Aware V10が先頭で、以前確認した最高採点表示は0.22。最新全版のscore badgeを独立に取得したとは主張しない。

近い編集SFT Notebookの最新ソースも再取得したが、今回`qlora_result.json`は返らずログだけを取得した。10月17日の損失低下の結果を最新の解決率と呼ばない。Discussionでは全コメントページを取得し、削除・閲覧不可の本文は補完していない。[一覧](../../studies/gemma4_public_updates_20261030/listings.json)、[Notebook取得記録](../../studies/gemma4_public_updates_20261030/notebook_manifest.json)、[Discussion取得記録](../../studies/gemma4_public_updates_20261030/discussion_manifest.json)、[内容ハッシュ照合](../../studies/gemma4_public_updates_20261030/bundle_hashes.json)。

公式Timelineは12月2日UTCの最終提出を表示している。現段階では新しい環境・データの拡張より、既存方式の初回品質比較を終えて次の変更対象を決めることを優先する。実行所要時間の予想を候補選別の根拠にはせず、公式12時間制限と実測時間を使う。

## 2026-10-26時点の結論と調査記録

**次の本命は、exp001の31Bモデル・公式ツール・推論手順を固定し、exp005の編集操作だけを対象とした教師あり追加学習が、課題全体の解決数を増やすか比較すること。** 別の高LB Notebookのpromptを丸ごと再現する比較は優先しない。これは「学習なら必ず改善する」という判断ではなく、これまで変えてきた手順より、まだ本比較をしていない編集能力そのものを変える方が重要な問いになった、という優先順位である。

| 優先する比較・取り入れる点 | 判断と根拠 |
| --- | --- |
| exp005の編集だけの学習と、同じ環境で新規生成する未学習対照 | 最優先。発見したコードを正しい変更に変換する能力を直接変える。既存契約を維持し、教師増量・別モデル・別promptを同時に足さない。 |
| Gemma自身の失敗状態から、正しい追加編集を学習する | 新規案の第一候補。後述の設計案として保存。exp005の教師が正解位置と整った履歴を与えるのに対し、推論中の誤修正・不足情報への復帰を対象にする。未実証であり、exp005へ無断で混ぜない。 |
| 未学習リポジトリでの同条件比較 | exp005の既存外部確認用splitをまず使う。FreshSWE-Pyのissue由来splitは後続の独立評価候補。新しいデータ環境の構築をexp005開始の前提にしない。 |
| 他リポジトリの修正事例の参照 | 学習以外で修正知識を追加する代替案。既存の`public_fix_retrieval`と重複するため別候補を増やさない。現在のコード内の検索精度を上げる案とは区別する。 |

exp006の51件は、Budget-Awareのpromptがexp001を上回る証拠ではない。一方、履歴・生成環境・乱数が異なる1回ずつの54対51から、「3件分だけ確実に悪い」「手順変更はすべて無効」とも結論しない。追加のexp004切り分けやexp006再提出の結果を、この推奨の前提には置かない。

## 調査目的

ユーザーから「budget_aware_official_toolsでも公開データの正解数は51件だった」と報告を受け、10月17日の調査以降に増えた公開Notebook・Discussionを調べ、過去実験と合わせて次に変えるべき処理を選ぶ。過去の「LB 0.22構成の忠実再現」という推奨を、新しく得られた反復実行とexp006の証拠で見直す。

## 対象と証拠範囲

- 対応する上位仮説: `HYP-20261009-01`, `HYP-20261009-02`, `HYP-20261014-01`
- 対象実験: `exp001_budget_fit_baseline`、`exp002_issue_reproduction_verification`、`exp003_v19_reference_reproduction`、`exp004_budget_control_local_edit`、`exp005_external_rebench_edit_sft`、`exp006_budget_aware_official_tools`。
- 公開資料: 最新実行順334 Notebook、score順200件、vote順100件の一覧と263 topicを取得。これらは重複する一覧で、合計634件の別Notebookではない。21 Notebookを取得して静的抽出し、主要な比較を精読。23 Discussionの本文と取得可能な全コメントを保存した。全一覧の全コードを監査したわけではない。
- 保存先: [一覧](../../studies/gemma4_public_updates_20261026/listings.json)、[選定](../../studies/gemma4_public_updates_20261026/selection.json)、[Notebook取得記録・SHA](../../studies/gemma4_public_updates_20261026/notebook_manifest.json)、[Discussion取得記録](../../studies/gemma4_public_updates_20261026/discussion_manifest.json)。既存Notebookは原則`snapshots/20261026/`へ保存した。
- 実データ: [公開tasks.jsonl](../../data/raw/tasks.jsonl)、exp006の全129最終パッチ・trace、保存済みexp001/exp004との課題別比較。既存の[公開データEDA](gemma4-public-eda-exp001-errors_20261010.md)を再利用し、7件の得失課題の問題文・参照解・候補パッチを読んだ。
- 検証: 新たなモデル生成はしていない。公開の採点CSVと修正実験234回分は独立した集計コードで再計算し、提出ファイルのハッシュも照合した。NotebookのPythonセルは実行していない。
- 限界: 公開ページ用の`GetKernelViewModel` APIは今回404で、10月26日時点の全Notebookの最新採点版・best badgeを独立確認できなかった。タイトルの「0.24」やscore順を採点証拠に置き換えない。個別作者の履歴・原データと、その確認範囲を明記する。[取得失敗記録](../../studies/gemma4_public_updates_20261026/public_scores/summary.json)。
- 日程: 保存済み[公式日程](../01_competition.md#スケジュール)では最終締切は12月2日UTC。今回の公開Timelineページは本文を返さず、最新変更の有無は再確認できていない。この調査では日数や所要時間予測を候補の実行可否の根拠にしない。

## これまでの実験が示したこと

下表は公開129課題の保存パッチを修復済み環境で評価した比較値。古い環境の31件等が残る代表CVとは分ける。各実験の生成時点・設定は同一ではなく、因果効果の厳密な比較ではない。

| 実験 | 主に変えたもの | 解決数 | 今回の判断に使う点 |
| --- | --- | ---: | --- |
| [exp001](../../experiments/exp001_budget_fit_baseline/result.md) | Budget-Fit、単一31B、公式tools | 54/129 | 現在の比較基準。公式LBは0.15。 |
| [exp002](../../experiments/exp002_issue_reproduction_verification/result.md) | 問題の再現と検証を促す指示 | 53/129 | exp001から8勝9敗。検証を促す指示を足すだけでは改善を示せなかった。 |
| [exp003](../../experiments/exp003_v19_reference_reproduction/result.md) | 公開v19の解析・編集構成 | 49/129 | 共通再採点の値。複雑な構成をそのまま持ち込む利点を示せず、公式提出も時間超過。 |
| [exp004](../../experiments/exp004_budget_control_local_edit/result.md) | 予算制御・局所編集、文字列形式の現行版 | 42/129 | 128件完了・1件中断を含む129件。完了128件の生成約12時間22分、公式提出も時間超過。旧形式46件と混ぜない。 |
| [exp006](../../experiments/exp006_budget_aware_official_tools/result.md) | 公式tools＋Budget-Aware V10の4ファイル | 51/129 | exp001から8勝11敗、exp004から14勝5敗。全129件初回生成を完了。 |
| [exp005](../../experiments/exp005_external_rebench_edit_sft/requirements.md) | 外部修正課題から編集操作だけを学習 | 未比較 | 教師生成中。学習後の効果をまだ測っていない。 |

exp006の課題生成は38,412.95秒、共通準備を加える保守的集計は39,297.48秒（約10時間55分）。公開課題の生成が12時間内だった事実はあるが、hidden課題での完走保証ではない。採点時間を生成時間へ混ぜない。10月26日の初期提出ref 57662733と同じZIPの再提出ref 57662791はKaggle system errorだった。その後の同一ZIPによる正常採点・LB 0.15と最新再提出は冒頭の10月30日追記を参照する。[提出履歴](../../SUBMISSIONS.md)。

exp001とexp006の正解集合の和は62件だが、正解を知らずに選ぶ方法は未検証。これを「2本を実行すれば62件にできる」という見込みには使わない。

## 分析結果

### exp006は、見つけられないことだけで失敗しているのではない

[集計コード](../../studies/gemma4_public_updates_20261026/analyze_evidence.py)と[全129件の集計](../../studies/gemma4_public_updates_20261026/exp006_readout.json)を保存した。参照解は事後の分類だけに使用した。

| 最終パッチの分類 | 全件数 | 正解 | 不正解 |
| --- | ---: | ---: | ---: |
| 空パッチ | 28 | 1 | 27 |
| 参照解の変更するソースファイルと、少なくとも1つ同じファイルに変更あり | 88 | 49 | 39 |
| 非空だが上記のファイル重複なし | 13 | 1 | 12 |
| 合計 | 129 | 51 | 78 |

失敗78件のうち**67件は公式`read_file`の成功応答で参照解の変更ファイルを読んでおり、そのうち55件は6番目までのtool要求で読めていた**。空パッチ28件のうち24件も同様に読めていた。検索・閲覧がすべて十分だったという意味ではない。ファイルの発見、原因箇所の特定、必要な変更の理解は異なる。

最初の成功した`edit_file`/`write_file`が12番目の要求までだった50件は33件正解、その後だった50件は17件正解、成功した編集tool応答がなかった29件は1件正解。ただしこの位置は拒否された要求も含むtrace上の要求番号で、課金されるtool call数と同じではない。shellによる編集も含めていない。さらに、簡単な課題ほど早く編集できる交絡があるため、「早く編集させれば成功率66%になる」とは解釈しない。

空パッチの正解1件は評価の非識別性を示す。exp006の環境確認では参照解129/129、空パッチ2/129が合格しているため、空パッチは常に0点という説明も正確ではない。主比較の129件を事後に変更せず、この制約を併記する。

### 集計上の「引数エラー167回」は根拠にしない

保存済み比較処理はobservation全文から`ValidationError`等の単語を検索しており、正常に読んだPythonコードの例外名まで数えていた。167一致のうち165は`status: ok`、残り2件は実行済みコマンドの`CommandError`だった。**この167件から、公式toolの引数形式が大量に壊れているとは言えない。** この調査では実験コード・記録を変更せず、誤計数の根拠と補正した分析を保存した。

別に、実際の`FileEditError`は19回・8課題で確認できた。文字列置換の不一致と、ツール呼び出し前の引数検証失敗は分ける。`CommandError`321回にはgrepの非該当や期待した再現失敗も含まれ、すべてを実装不良とは数えない。

**10月30日補正:** 上記167一致が誤計数である点は変わらないが、別形式の必須引数欠落114回・18課題を前回の集計が見落としていた。旧JSONの引数エラー0件を使わず、冒頭の補正と[新しい課題別集計](../../studies/gemma4_public_updates_20261030/edit_errors.json)を参照する。

### 次の処理選択に関係する具体例

| 課題 | 保存パッチ・採点から確認したこと | 設計への含意 |
| --- | --- | --- |
| `fastapi_15589` | 対象の`dependencies/utils.py`は編集したが、余分なheaderを取り込む経路への対処ではなく別の値取得を変更して不正解 | ファイル検索の成功では足りず、入力から処理結果までの意味を保った修正が必要。 |
| `requests_7505` | 必要な複数ファイルを編集したが、文字列に不要なバックスラッシュが残り、検証は`SyntaxError`で失敗。traceにはpytest/compile系の実行なし | 正しいtool schemaだけでは編集内容を保証できない。編集出力そのものの学習と、短い構文確認がそれぞれ狙える失敗。 |
| `rich_3470` / `rich_3063` | 最終差分は`repro.py`だけで、ライブラリ本体への修正が残らなかった | 非空patch率だけを成功条件にすると見逃す。ソース修正と最終解決を測る必要がある。 |
| `rich_3278` | 正しい`ansi.py`を変更したが、別の正規表現にして失敗。調査用ファイルも残る | 「すぐ編集する」だけでなく、既存の構文・挙動を保つ編集が必要。 |
| `rich_3882` | issueが具体的に指定した`markup=True`を適切な呼び出しへ追加して正解 | 明確な要求を局所的な公式編集へ変換できる場合は、現行構成でも解ける。 |
| `fastapi_14485` | 参照解の変更ファイルを読んだ後も探索が続き、最終パッチが空 | 読み取り済み情報から編集を選ぶ能力と、残り予算の使い方が残る。 |

これらは選択した具体例で、全78失敗の原因を人手で確定した分類ではない。

## 最新の公開情報から取り入れること

### 1. Budget-Awareの0.22は同一ファイルの再実行で安定していない

[Dariush Afsharの反復実行分析](https://www.kaggle.com/code/dariushafshar/gemma-4-most-run-public-config-averages-10-58)は、10月22日時点の公開Notebook版履歴と自身の提出を、ZIPに入るファイル本文のSHAでまとめている。

作者の[公開CSV](https://www.kaggle.com/datasets/dariushafshar/gemma-4-agent-public-config-draws)を取得し、exp006の4ファイルを同じ方法でハッシュ化すると`56010e9e9d4c7f33856ce49d12ec3edae5c912261986e999a4aa989b3cd463cb`に一致した。その集合は初回0.22に対し、その後7回が**0.12、0.12、0.13、0.15、0.17、0.17、0.17**。58課題と仮定した作者の換算では13件に対し後続平均8.71件となる。

ここで58はスコア刻みと公式の「約120課題、public/private半分」からの作者の推定で、今回ホストから独立確認した固定件数ではない。7回中2回は作者の自己申告でsubmission refがなく、日時・scorer差もある。したがって全変動を乱数だけと断定しない。それでも、**同じファイルの高い1回を期待性能として採用する根拠が弱い**ことは変わらない。[再集計・ハッシュ照合](../../studies/gemma4_public_updates_20261026/verified_public_results.json)。

前回は採点版とソースの一致を確かめたが、「実装が同じ」であることと「高い解決率が再現する」ことは別だった。exp006を試したこと自体は未検証部分の比較になったが、今後も高LB promptのコピーを順番に試す優先順位にはしない。

### 2. GemmaLocは、検索の改善と修正の改善を分けて測っている

新しい[GemmaLoc Notebook](https://www.kaggle.com/code/giuseppecastelluccio/gemmaloc-edit-site-labels-and-a-gemma-4-rerank)は、修正されるコード箇所の候補をGemmaで並べ替える。公開118課題で先頭候補が参照解の変更箇所に当たる割合は約21.2%から44.9%へ改善と報告している。

しかし、選定した13課題を使う修正実験は次の結果だった。[作者のキャッシュ](https://www.kaggle.com/datasets/giuseppecastelluccio/gemmaloc-cached-answers-and-outside-set)の195＋39行を取得し、件数を再集計して一致を確認した。

| 条件 | 単語検索順 | Gemmaで並べ替え | 参照解の変更箇所を先頭にする診断 |
| --- | ---: | ---: | ---: |
| 13課題×各5回、Colab側 | 21/65 | 24/65 | 24/65 |
| 同じ13課題×各1回、Kaggle側 | 4/13 | 3/13 | 4/13 |

65は独立した65課題ではない。13課題は検索順が異なる課題から選んだ小規模集合で、全体の効果を否定できない。作者のtask単位bootstrapでも改善幅の区間は0を含む。**候補の先頭を大きく良くしても、正しい編集への変換が改善するとは限らない**という証拠として使う。参照解で順序を決める診断は推論方式として採用しない。

以前問題にしたBM25比較とは異なり、このNotebookには公式`swegemma 0.2.11`の実装を使う比較もある。issue titleを入力した118課題の上位10件への命中率は公式tool31.4%、単純BM25 28.8%、ライブラリソースに絞ったtitle検索BM25 50.0%と記録されている。旧報告の「0%から45%」を公式toolへの改善幅と扱う理由にはならない。検索指標、コード領域の絞り方、最終課題解決率を別々に扱う。

### 3. 新しい高LB表記の多くは、同じ系統のprompt・設定変更

| 公開Notebook | 今回取得した実装・記述 | 取り入れる価値と限界 |
| --- | --- | --- |
| [DavisのAgent Baseline](https://www.kaggle.com/code/davis0178/gemma-4-agent-baseline) | 作者は歴史的LB 0.22を記録。単一31B、6つの公式tool、28calls/8分。command timeoutは300秒。要求を抽出し、編集後に1回確認して終了 | 小さい構成・明確な終了手順は参考。ただし同条件の反復比較なし。exp001/006より強いと判断して丸ごと再現する根拠はない。 |
| [LB 0.24というタイトルのNotebook](https://www.kaggle.com/code/honghanhhh/gemma-4-baseline-lb-0-24) | 現ソースv6はBudget-Awareをベースに3つのprompt変更。設定3ファイルは親と同じ。v5の制限縮小は0.13と作者記載 | 0.24は今回独立確認できない。タイトルを成績として扱わない。 |
| [Single Agent Anytime Patch](https://www.kaggle.com/code/leoprovorov/single-agent-anytime-patch) | 8call目までの初回編集、80行以内の読み取り、探索時の短い思考を指示。作者自身が新方式の効果未測定と明記 | 空patchを減らす動機は一致。ただし早い誤修正を増やす可能性があり、exp004・exp006後の第一候補にはしない。 |
| [Same Check Before and After](https://www.kaggle.com/code/denpugovkin/gemma-4-same-check-before-and-after) | 固定した再現チェックを修正前後で使う。現版は提出の再構築修復で、品質未測定 | exp002と既存`change_path_verification`に近い。新しい解決率改善の証拠ではない。 |
| [State-Filtered Deliberation](https://www.kaggle.com/code/karandeepsinghsodhi/sfd-state-filtered-deliberation-agent-gemma-4) | E4Bの`SequentialAgent`、調査→編集→検証、後段は履歴を除いて要約を受ける。各段階3callsはprompt指示 | 段階間で必要情報だけ渡す案は実装されているが、取得ソースに比較結果なし。31Bでの改善証拠はなく、独立agent追加を優先しない。 |
| [Caveman Thinking](https://www.kaggle.com/code/averywright/gemma-4-caveman-thinking-0-20) | 作者は0.20を記載。Budget-Fitの設定は同じで、短い思考を促す指示を追加 | 文体指示の単発LBから効果を判断しない。 |

[cosmorinの0.24監査](https://www.kaggle.com/code/cosmorin/why-1-is-1-gemma-4-agent-gap-analysis)もタイトルと実際の成績の不一致を報告している。ただし同記事の「上位はすべて抽選の結果」「設定変更なら平均が上がる」といった推論は、その少数試行から確定できないので採用しない。

### 4. 追加学習は有望な問いだが、長い成功履歴を足すだけでは支持されていない

**10月26日の追加確認: exp005に近い、修正内容だけのSFTも公開されている。** 前の説明で全操作履歴SFTとの差を強調したが、「編集だけの学習が公開例では未着手」という意味ではない。

[Den Pugovkinの編集SFT Notebook](https://www.kaggle.com/code/denpugovkin/can-gemma-4-fix-an-unseen-repo-31b-qlora-study)と同系列の[offline学習版](https://www.kaggle.com/code/denpugovkin/gemma-4-offline-qlora-train-verify-submit)は、問題文と修正前コードを入力し、ソースのunified diffを出力として学習する。問題文・入力コードには損失を掛けず、Richを学習対象から外す。探索や長い操作履歴を学習しない点はexp005と近い。

確認済みの[実行結果JSON](../../studies/gemma4_public_updates_20261017/outputs/denpugovkin/qlora_result.json)では、学習56例・Rich確認用12例で、確認用の損失が0.8420から0.6128へ低下した。ただし`paired_draft_validation`はnull、公式vLLMでのadapter読み込みは未検証、課題単位の解決率はpendingと明記されている。**この結果は「解決数が増えた」でも「解決数が増えなかった」でもなく、解決率の効果未確認である。** 10月26日に前者の最新ソースを再取得したが、結果JSONの追加取得はできず、後者の最新取得は404だった。保存済みの10月17日の結果を最新の採点結果とは呼ばない。[最新ソース取得記録](../notebooks/gemma-4-developer-agent/denpugovkin__can-gemma-4-fix-an-unseen-repo-31b-qlora-study/snapshots/20261026/retrieval.json)。

| 比較点 | 公開の修正内容SFT | exp005 |
| --- | --- | --- |
| 入力の中心 | 問題文＋参照パッチから得た修正前コード | 問題文＋実際の読み取り応答＋直前最大2回の編集履歴 |
| 学習する出力 | unified diffの本文 | 公式`edit_file`/`write_file`の現在の呼び出し |
| 学習データ | 公開課題のFastAPI・Requests、Richを除外 | 公開4repoを除いた外部SWE-rebench課題 |
| 基盤重み | Unslothの4-bit基盤。公式QAT推論基盤との差を作者も明記 | 公式QATに対応した未量子化重みで学習し、指定QAT推論へ接続 |
| 確認済みの効果 | 学習完走・確認用loss低下。課題解決率は未確認 | 教師生成中で学習後比較は未実施 |

したがってexp005は、既に公開されている編集SFTと同じ方向の、データ・出力形式・学習基盤を変えた検証である。この差が改善を生むという公開証拠はない。「既知の成功法だから本命」とは説明できず、同系統の未確認点を検証する比較として位置付ける。

10月22日の[31BへのSFT・蒸留比較](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751596)は、同じ98課題で未学習38件、教師履歴による追加学習31件または37件を報告。lossが下がっても解決数は増えていない。別条件A3は時間上限が異なり、記載された勝敗数と総数の対応も明瞭でないため、厳密な比較数値として採用しない。

同投稿の失敗41件では、参照解位置の20行以内を編集して不正解18件、正しいファイルを読んだが編集せず11件、正しいファイル未発見2件など。exp006の分析と同じ方向だが、別agent・別評価集合の値を合算しない。LoRAによる15〜20%/callの時間増も作者の計測であり、こちらの将来実行時間へ倍率を掛けて予測しない。

[10月19日の31B全履歴学習](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750713)、[10月20日のE4B全履歴学習](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750961)にも、教師への適合と自律実行の不一致が報告されている。後者の開発8課題は小規模であり、追加学習全般の否定には使わない。

exp005は**問題文と修正直前のコードから、現在の`edit_file`/`write_file`を予測し、その出力tokenだけに交差エントロピー損失を掛ける**。探索・長い思考・全操作履歴を模倣しない。この違いを保った初回比較には価値が残る。ただし正解箇所から作る読み取りと整った編集履歴は、本番の失敗した状態と分布が異なる。その弱点を狙う案が後述の修正学習である。

### 5. 31Bを小型モデルへ交換する優先度は低い

[同じagentで31B/12B/E4Bを比較した投稿](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750974)では、別repoの31課題で31Bが9・11件、12Bが4件前後、E4Bが0件。小型モデルはtoken/秒が速くても出力が長く、編集に届かない例が多かった。12Bの複数agent構成も改善を示していない。条件差・少数回の限界はあるが、「小型化して2回試せば得」という前提は採れない。

### 6. 外部評価は、問題文と採点環境の両方を点検する

- [FreshSWE-Py](https://www.kaggle.com/datasets/moshegolderson/freshswe-py)は、Gemma公開後の33repo・663課題で、作者が修正前失敗・参照修正成功・再実行成功を記録。issue由来の問題文は167件、残りはPR/commit由来。[取得README](../../studies/gemma4_public_updates_20261026/freshswe_py/README.md)を確認した。全663件をすぐ学習へ混ぜず、後続の独立評価ではissue由来を優先し、exp005とのrepo/fork/commit/patch重複を除く。TF-IDF/SVDで作ったembeddingは公式embeddingの再現ではない。
- [OOD-45](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750573)は45課題17repo。作者は元の問題文43/45に修正内容の一部が含まれるとして、書き直した問題文も提供している。参照解は環境修復後44/45。元文を無条件に独立評価へ使わない。
- [局所評価とhidden結果を公開したリポジトリ](https://github.com/rodriguescarson/gemma-swe-agent)は、74課題のscreenがhidden結果の順位を再現しなかったと報告。公開129課題も4repoに偏った開発データであり、54→55の小差だけで未見repoの改善を確定しない。
- [10月25日のimport先の問題](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752672)は、ローカルsubprocess環境がsnapshot以外をimportする例。こちらでは修復済み共通環境とgold/empty確認を使っているため、投稿だけを理由に51件を無効扱いしない。新しい外部環境では同じ確認を再利用する。

## 次に比較する設計

### 本命: exp005の編集操作だけの学習を、既存契約のまま測る

| 項目 | 推奨する内容 |
| --- | --- |
| 入力 | 外部課題の問題文、修正直前コード、直前最大2回の編集とtool応答。現行契約どおり。 |
| 予測対象・出力 | 現在の公式`edit_file`または`write_file`の呼び出し。複数ファイルの課題は全編集を保持する。 |
| 学習 | 既存の1 epoch・1 adapter条件。現在の編集出力だけに損失を掛け、読み取り・思考・過去の操作には掛けない。 |
| 推論 | exp001の31B、system prompt、公式tools、sampling、28calls/8分を固定。最初から課題を解き、正解位置は与えない。 |
| 比較対象 | 同じ環境で新しく生成する未学習対照。exp001の保存済み54件は履歴参考で、adapterの直接対照にしない。 |
| 評価集合 | 公開129課題と、現行の外部repo group確認用split。checkpoint選択へ確認用結果を使わない。 |
| 主評価 | 課題全体の解決数の得失、全課題生成の実測時間。学習loss・正解編集の再現率・非空patch率だけで判定しない。 |
| 結果で変える判断 | 解決が増えればその方式の再現性・外部転用を確認。lossだけ改善して解決が不変なら、同種教師の単純増量を優先せず、実推論状態との不一致を変える。時間超過なら品質と実行成立を分ける。 |

この比較はすでに[requirements.md](../../experiments/exp005_external_rebench_edit_sft/requirements.md)にある。10月25日の保存済み再開記録では3,107課題処理・教師1,301例を引き継いでおり、学習済み比較ではない。12日間に環境構築・教師生成が進んだが、最初の品質比較はまだない。新しい教師集合、全履歴SFT、強化学習を足して、その初回比較をさらに後ろへずらすことは勧めない。一方、既存の全件利用契約を勝手に途中の教師集合へ縮小することもしない。現在の実行状態と個別再開承認は[SESSION_NOTES.md](../../experiments/exp005_external_rebench_edit_sft/SESSION_NOTES.md)を正とする。

### 新規案の第一候補: 実際に失敗したコード状態から正しい編集へ戻す学習

**Assumption:** 正解箇所が整った形で提示される学習だけでは、Gemmaが自分で読んだ不完全な文脈や、自分で壊したコードから復帰する力が十分に変わらない。公開投稿の成功例模倣の不振とexp006の誤修正は、この仮説を試す動機になるが、効果の証明ではない。

提案する中核は次の通り。新規バックログ化・実験化の前に具体的な対象件数・混合率等を確定するための設計案であり、exp005の契約変更ではない。

1. 学習側の外部repoだけで未学習Gemmaを動かし、最初の編集後のコード、読んだ情報、実際のtool応答を保存する。推論時に得られない参照解・追加採点テストはモデル入力へ入れない。
2. 不正解の途中状態から、正解へ近づく追加編集を教師として作る。元の正解パッチをそのまま貼らず、**既に変更されたコードに適用できる編集**へ直す。既存の編集再実行・検証環境を再利用し、最終パッチの実テストが通るものだけを教師にする。
3. 問題文、現在のコード、観測済みの失敗、直前の操作を入力に、次の公式編集だけを学習する。失敗した操作や長い思考全文は正例として模倣しない。最初は教師あり学習とし、DPOや強化学習を同時に足さない。
4. 同じrepo分割・元issue単位でまとめ、同じ課題の途中状態が学習と確認用へ跨がないようにする。公開129課題はこの教師生成にも使わない。
5. 比較するのは元の編集SFTと、この失敗状態を含む編集SFT。教師量、model、学習条件を揃え、最後は通常のissue開始から全課題を解かせる。失敗位置を教えた修正だけの成功率で置き換えない。

例えば、編集後のPythonコードに不要な`\"`が残って構文エラーになった外部学習課題なら、入力はその壊れた現在ファイルと観測済みエラー、教師は余分なescapeを除く公式編集になる。現在ファイルに無い修正前文字列への置換は教師として拒否する。これは入出力の整合性の例であり、`requests_7505`そのものを学習へ入れる提案ではない。

失敗状態の採集と教師修復には追加実行が必要で、現行教師を増やすだけより難しい。まず既存exp005を本比較へ進める理由は、既存方式でどこまで変わるか未測定であり、その答えで次に変える入力分布が決まるためである。実装しやすさや予想所要時間だけで順位を付けてはいない。

### 初回に同時採用しない案

| 案 | 優先しない理由・再検討する条件 |
| --- | --- |
| さらに早い編集締切、短い思考の指示 | exp004/006と公開のFound-not-fixed分析から、誤修正への置換だけで終わる可能性。正しい編集が増えた実測が必要。 |
| 全課題への追加reviewer・複数候補生成 | exp003と小型モデル比較で利益未確認。正解選択手段も未成立。候補の和集合は実現可能なスコアではない。 |
| 公式graph/BM25/再順位付けを主変更にする | exp006は失敗67件で対象ファイルを読めている。GemmaLocでも検索と修正の改善が一致していない。場所未発見の残りを狙う場合に限定して考える。 |
| 大量の成功trajectory SFT、即DPO/RL | 最新投稿で全履歴SFTの確実な利益なし。DPO/RLは計画の報告で、確認済みの成功レシピではない。 |
| 全体テストや確認指示の追加 | exp002で改善を示せず、exp006にも本体未編集が残る。確認が新たな探索へ膨らまない仕組みを含めるなら、既存`change_path_verification`として別比較する。 |
| 31B→12B/E4B | 速度だけからの置換は支持されない。小型モデル専用の学習を主題にする別目的なら検討する。 |

## 解釈

- 支持されたこと: 高LBの単発値だけで構成を選ぶ根拠は弱い。修正対象のファイル発見後にも、未編集と誤修正が大きく残る。公式toolsへ戻したexp006は公開生成を時間内に完了した。
- 支持されなかったこと: Budget-Awareへの置換でexp001より解決数を増やせるという今回の期待。検索指標を上げることだけで最終解決数が増えるという一般化。
- 未解決: 編集だけの学習、実際の失敗状態を使う学習、外部repoでの改善、同一構成の反復変動、hidden評価への転用。HYP-20261009-01・HYP-20261009-02・HYP-20261014-01の支持・棄却・完了を、この調査だけで確定しない。

## 関連ファイル

- [exp006の構造化結果](../../experiments/exp006_budget_aware_official_tools/metrics.json)、[課題別比較](../../experiments/exp006_budget_aware_official_tools/artifacts/kaggle_v1/output/artifacts/comparison.json)、[全結果・パッチ](../../experiments/exp006_budget_aware_official_tools/artifacts/kaggle_v1/output/artifacts/task_results.json)。
- [exp005の契約](../../experiments/exp005_external_rebench_edit_sft/requirements.md)、[現行設定](../../experiments/exp005_external_rebench_edit_sft/config.yaml)、[教師生成の保存済み再開記録](../../experiments/exp005_external_rebench_edit_sft/artifacts/corpus_four_run_20261025.json)。
- [取得コード](../../studies/gemma4_public_updates_20261026/collect_sources.py)、[静的抽出](../../studies/gemma4_public_updates_20261026/inspect_sources.py)、[exp006分析](../../studies/gemma4_public_updates_20261026/analyze_evidence.py)、[公開原データ再集計](../../studies/gemma4_public_updates_20261026/verify_public_evidence.py)。
- [公開結果の照合JSON](../../studies/gemma4_public_updates_20261026/verified_public_results.json)、[exp006分析JSON](../../studies/gemma4_public_updates_20261026/exp006_readout.json)、[ファイル本文の静的抽出記録](../../studies/gemma4_public_updates_20261026/literal_manifest.json)。
- [前回の採点版比較](gemma4-scored-public-agents-comparison_20261017.md)、[前回の最新動向調査](gemma4-public-updates_20261017.md)。前回時点の観測は保持し、現在の優先順位は本レポートを参照する。

## 次のアクション

既存exp005の編集SFTの初回比較を優先し、基準構成はexp001に置く。公開資料から新たに取り入れる中心は、単発最高値の扱い、検索と修正の評価分離、実推論に近い編集教師、未学習repoでの比較である。新規案は本レポートの提案として保持し、実験番号の採番・実装・提出・新しいバックログ作成は行っていない。
