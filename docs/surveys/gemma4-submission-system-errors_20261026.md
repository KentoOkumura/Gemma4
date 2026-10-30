---
title: Gemma 4 提出直後のシステムエラーに関するDiscussion調査
date: '2026-10-26'
types:
- survey
hypotheses: []
experiments:
- exp006_budget_aware_official_tools
topics:
- submission
- discussions
- error-analysis
status: final
summary: 手動提出でinference version 1のZIP未検出が判明。同一ZIPをCPU提出用Notebookから提出し、2026-10-27にref 57663950の採点正常終了・Public LB 0.15を確認。元Notebookの内部原因は未特定。
---

# Gemma 4 提出直後のシステムエラーに関するDiscussion調査

作成日: 2026-10-26。採点結果の追記: 2026-10-27。投稿日時と取得時刻は、特記しない限りUTC。

## 結論

**同一ZIPを提出用CPU Notebookから提出し、ref `57663950`の公式採点が正常終了した。** ユーザーが同じinference version 1を手動提出した際の`Did not find output file 'submission.zip' in the submitted Notebook.`により、まず提出処理の出力ファイル認識を確認すべきことが分かった。ルートZIPのダウンロード成功だけから、提出サービスでも認識されると判断することはできなかった。

ZIP・prompt・モデル・時間上限は変更せず、公開評価やGPU推論も再実行していない。提出直後は`PENDING`だったが、2026-10-27の確認では`COMPLETE`、エラーなし、Public LB 0.15だった。同一ZIPの採点成功により回避方法を確認できた。元Notebookの内部原因は未特定。スコアの証拠と解釈は[実験結果](../../experiments/exp006_budget_aware_official_tools/result.md#2026-10-27-公式提出の採点結果)を参照する。

10月22日の主催者の`Notebook Threw Exception`に関する回答は別の症状であり、今回と同じ障害とは確認されていない。[Discussion 751339](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751339)、comment 3542818。以下に、初回調査の出典と手動提出後の追加確認を残す。

## 手動提出の情報を受けた追加確認と回避

1. ユーザーは対象が`exp006-budget-aware-official-tools-inference`のVersion 1だと確認した。手動提出のエラー本文は上記のZIP未検出だった。
2. **10:53 UTC / 19:53 JST**の再確認でも、version 1の`submission.zip`と`artifacts/submission.zip`を各3,713 bytesで取得でき、元ZIPとSHAが一致した。不存在の確認用パスは404だった。単に全てのパスが同じZIPへ解決される挙動ではなかった。[API取得証拠](../../studies/gemma4_submission_errors_20261026/notebook_output_probe.json)。
3. 出力一覧1ページ目には`artifacts/submission.zip`があるため、そのパスで同じNotebook・versionを1回提出した。しかしHTTP 400となり、前後のref集合とmessageの照合では新しいrefは作成されなかった。[確認記録](../../experiments/exp006_budget_aware_official_tools/artifacts/submission_v1/path_retry/submission_identity.json)。パス指定の変更だけでは解消しなかった。
4. このリポジトリの過去の提出と同じ方式で、評価済みZIPをコピーする[CPU提出用Notebook](https://www.kaggle.com/code/kentookumura/exp006-budget-aware-official-tools-submission)を作成した。元ZIPの全体SHAと内包4ファイルのSHAを照合し、CPU・offlineでKaggle実行を完了。出力一覧は6ファイルで、ルート`submission.zip`の掲載・ダウンロード・SHA一致を確認した。[preflight](../../experiments/exp006_budget_aware_official_tools/artifacts/submission_cpu/preflight.json)。
5. 2026-10-26 11:06:26.557 UTC / 20:06:26 JSTに提出し、ref `57663950`が作成された。11:06:53 UTCの照合と、その後のref固定確認で`PENDING`、エラーなしだった。[提出照合](../../experiments/exp006_budget_aware_official_tools/artifacts/submission_cpu/submission_identity.json)。
6. 2026-10-27 14:48:29 UTC / 23:48:29 JSTに同じrefの採点正常終了を確認した。Public LBは0.15、Private LBは未公開、エラー本文なし。[API確認結果](../../experiments/exp006_budget_aware_official_tools/artifacts/submission_cpu/scoring_result_20261027.json)。実際の採点完了時刻はAPIから取得できず、観測時刻と区別する。

元のNotebookには多数の開発出力があるが、ファイル数の上限や特定の内部登録処理が原因だったという証拠はない。**「別の保存版から同一ZIPが受理された」ことと、内部原因の特定を区別する。** 追加の提出は予約していない。

## 調査目的

ユーザーの依頼に従い、exp006の公式提出2件のシステムエラーと、Kaggle Discussionで報告された提出失敗・修正・再採点方針を照合する。以前の[時間超過に関する比較](v19-submission-timeout-comparison_20261014.md)とは、対象提出、エラー表示、観測された時間が異なるため別レポートとした。

## 対象と証拠範囲

- 対応する上位仮説: なし
- 対象実験: [exp006_budget_aware_official_tools](../../experiments/exp006_budget_aware_official_tools/README.md)。agent性能の上位仮説ではなく、提出エラーの調査を扱う。
- 情報源: 同コンペのDiscussion一覧をrecent順で3ページ取得し、関連7件の本文・全コメントページをAPIから取得した。Web検索で過去の即時エラー事例も確認した。他コンペの類似事例は、本コンペの対処法を断定する根拠にしていない。
- 取得範囲: 7件のAPI応答にはコメントレコード230件があり、122件に本文がある。108件は本文・著者情報などが空で、現在のAPIでは取得不可。全件で末尾の`next_page_token`はnull。空本文を、削除されたと断定したり現在読める回答として扱ったりしない。
- 取得時刻: 2026-10-26 10:32–10:37 UTC。コメントID・取得不可ID・ファイル構成は[照合結果](../../studies/gemma4_submission_errors_20261026/evidence.json)を参照。
- 747519の一部回答は10月17日の保存版に本文がある。更新前の[Markdown](../../studies/gemma4_submission_errors_20261026/archive_20261017/gemma-4-developer-agent-747519-update-on-kaggle-error-submissions-queue-delays.md)と[JSON](../../studies/gemma4_submission_errors_20261026/archive_20261017/gemma-4-developer-agent-747519-update-on-kaggle-error-submissions-queue-delays.json)を保持し、現行APIの取得結果と区別した。
- 初回調査で判断できなかったこと: Kaggle内部の例外、採点開始時刻、推論サーバー起動の有無、障害対象ref、hidden評価の成績。後日CPU Notebookからの提出のPublic LBは確認できたが、元の失敗refの内部原因・採点段階は未特定。

## 今回の提出で確認できていること

初回の2提出は`kentookumura/exp006-budget-aware-official-tools-inference`の**version 1**、ルート出力`submission.zip`。31B QAT、LoRAなし、固定Budget-Aware V10のpromptと公式toolsを使う構成で、公開129課題の実行と公式compileを終了している。Discussionを読む初回調査では再提出しておらず、手動提出の情報を受けた後の対応は上の追加確認に記録した。

| ref | 提出日時UTC | ERRORを確認した日時UTC | 提出から確認まで |
| --- | --- | --- | ---: |
| `57662733` | 2026-10-26 10:16:25.807 | 10:17:02.150 | 36.34秒 |
| `57662791` | 2026-10-26 10:18:50.237 | 10:19:00.003 | 9.77秒 |

両方ともCLIのCreateCodeSubmission要求がHTTP 400を返し、refは作成された。APIの状態は`SubmissionStatus.ERROR`、スコアなし、本文は`A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists.`だった。表の秒数は**ERRORの観測までの時間であり、採点所要時間ではない**。実際のエラー発生時刻・段階は未取得。

- 送信前のKaggle側Notebook状態は`COMPLETE`。versionを指定してルートの`submission.zip`を取得できた。interactive sessionからの提出ではない。
- 2回とも取得ZIPは公開評価済みZIPと完全一致。SHA-256は`5bdead6f6419fe0366c74052b5c1e1da9657a175b03412b28e21d92564789b6d`。
- ZIP内は`agent.yaml`、`configs/sampling.yaml`、`eval_config.yaml`、`prompts/system.md`の4ファイルだけ。ディレクトリ自身を表すエントリは0件で、CRC検査も問題なし。ファイルパスに`configs/`や`prompts/`を含むことと、ディレクトリエントリが存在することは異なる。
- ZIP全4ファイルの日時は2026-10-09 00:00:00、モードは通常ファイル0644。1980年の日時ではない。

事前確認は[preflight.json](../../experiments/exp006_budget_aware_official_tools/artifacts/submission_v1/preflight.json)、refとの照合は[初回](../../experiments/exp006_budget_aware_official_tools/artifacts/submission_v1/submission_identity.json)と[再提出](../../experiments/exp006_budget_aware_official_tools/artifacts/submission_v1/retry1/submission_identity.json)、ZIP追加検査は[調査用evidence.json](../../studies/gemma4_submission_errors_20261026/evidence.json)を参照。

## Discussionの報告と今回への適用

### 1. 主催者が確認した採点側の障害: 10月22日

Ryan Holbrookは10月22日13:45、`Notebook Threw Exception`の報告に対し、運営側の失敗とみられるとし、調査と、その原因で失敗した提出の再実行を表明した。10月24日には参加者から修正済みか質問があるが、今回取得したスレッド内では、それへの主催者の回答や復旧完了の宣言は確認できなかった。[751339](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751339)、comments 3542818 / 3543956。

同スレッドには、同じNotebook・同一ZIPの再提出が採点成功したという参加者の報告もある。ただし参加者による個別事例であり、全提出に再提出を推奨する公式回答ではない。別の[751872](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751872)でも、公開Budget-Fit構成と同一のZIPで例外になったと報告されているが、取得時点ではコメント0件で原因は回答されていない。

**今回への解釈:** 運営側の障害を疑う根拠になる。一方、これらは主として採点中の`unhandled error`であり、今回のHTTP 400・即時`ERROR`を同一障害と結び付ける情報はない。今回の2refが再実行対象と確定したわけでもない。

### 2. 提出直後のシステムエラーと、出力ファイルの有無

9月26日の即時エラー報告に対し、Ryan Holbrookはログ上で提出Notebookの`submission.zip`を発見できていないと回答した。参加者は、Save Versionで実行終了してから提出すると採点されたと報告し、主催者も提出ファイルの生成が必要と説明している。[743683](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743683)、comments 3528757 / 3528777 / 3529487 / 3529541。

10月15日のDustinの回答には、interactive sessionからの提出に不具合があったこと、実行済み保存versionからの提出は動作していたこと、修正したはずなので再試行してほしいとの説明がある。翌日、報告者はScoringに進んだと返信している。これは**10月17日の保存版で確認した過去の回答**であり、10月26日のAPI応答では該当本文が空だった。[747519](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519)、comments 3539366 / 3539530、[保存本文](../../studies/gemma4_submission_errors_20261026/archive_20261017/gemma-4-developer-agent-747519-update-on-kaggle-error-submissions-queue-delays.md#comment-3539366)。

**今回への解釈:** 保存済みversion 1の完了とルートZIPの取得・内容一致は確認済みだが、ユーザーの手動提出により提出サービスでは同じ未検出メッセージが出ると判明した。初回調査の「未生成・未保存の典型例とは条件が違う」という説明では不十分だった。出力の取得と提出処理での認識は別に確認する必要がある。内部のファイル参照・取り込みのどこで食い違ったかは未確定。

### 3. 過去の待機時間超過への自動再採点

10月8日の主催者投稿は、L4の待機列が長くなり、以前の待機時間上限を超えた提出がKaggle Errorになったことと、その対象の再処理を説明している。10月13日のDustinの回答では、この回復処理は待機時間超過に限定した一度きりの対応と説明されていた。この回答も今回のAPIでは本文が空で、10月17日の保存版による歴史的な証拠として扱う。[747519](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519)、[comment 3538034の保存本文](../../studies/gemma4_submission_errors_20261026/archive_20261017/gemma-4-developer-agent-747519-update-on-kaggle-error-submissions-queue-delays.md#comment-3538034)。

**今回への解釈:** 数十秒以内にERRORを確認した2件を、15時間規模の待機時間超過と同じと判断する根拠はない。10月8日の案内だけを根拠に、待てば自動復旧すると案内するべきではない。10月22日の別障害に対する再実行表明とは区別する。

### 4. ZIP作成方法に関する参加者の報告

10月24日、Victor Paslayは、ディレクトリエントリを含むZIPで提出が失敗したと報告し、`zip -D -X -r ../submission.zip .`を紹介している。取得時点でコメント0件、主催者確認はない。[752282](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752282)。

また10月22日、別の参加者は、1980-01-01の日時と0644のモードを持つ決定的なZIPの作成方法が例外に関係するかを質問している。これは原因確定の報告ではない。[751339](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751339)、comment 3542651。

**今回への解釈:** ディレクトリエントリ0件、2026年の日時であり、投稿が挙げた条件とは一致しない。0644が同じというだけでZIPを作り直す根拠にはならない。公式compileの成功と合わせ、今回の調査で具体的なパッケージ修正箇所は見つかっていない。

### 5. 小さいモデルの形式エラーと、ローカル確認の限界

[752128](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752128)には、E4Bの4ファイル構成が`incorrect format`になり、同一構成での成功・失敗もあったという参加者の報告があるが、取得した4コメントに主催者の原因回答はない。今回の31B・`A system error`とはモデルと表示が異なる。

[752671](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752671)は公開課題で構成を比較するNotebookの紹介で、提出サービスの正常性を検証する手段ではない。exp006も公開129課題を終了しているが、これで採点サービス側の失敗を除外できるわけではない。

## 推奨する次の対応

1. ref `57663950`の採点結果は確認・記録済み。実験の採否・完了判断は[result.md](../../experiments/exp006_budget_aware_official_tools/result.md#解釈)の比較結果をもとに行う。現行の提出状態と実行証拠の正は実験の`metrics.json`、時系列は`SESSION_NOTES.md`。
2. 元の未検出問題の原因を確認する場合は、運営またはKaggle Supportに、失敗ref `57662733` / `57662791`と採点成功ref `57663950`を併記し、同一ZIPでもNotebookによって認識が異なる点のログ照合を依頼する。hidden課題の内容や非公開テストの開示は必要ない。
3. ZIP内容、prompt、時間制限を変更する根拠は得られていない。今回の提出受理をモデル性能の改善と扱わない。

運営への投稿・送信、継続監視の予約は行っていない。採点正常終了を確認したため追加の監視・提出は不要。元の未検出問題の内部原因は未特定のまま残す。

## 関連ファイル

- 実験の正の記録: [result.md](../../experiments/exp006_budget_aware_official_tools/result.md)、[metrics.json](../../experiments/exp006_budget_aware_official_tools/metrics.json)、[SESSION_NOTES.md](../../experiments/exp006_budget_aware_official_tools/SESSION_NOTES.md)。
- 調査コード・生の証拠: [inspect_saved_evidence.py](../../studies/gemma4_submission_errors_20261026/inspect_saved_evidence.py)、[evidence.json](../../studies/gemma4_submission_errors_20261026/evidence.json)、[一覧1](../../studies/gemma4_submission_errors_20261026/topics_recent_1.csv)、[一覧2](../../studies/gemma4_submission_errors_20261026/topics_recent_2.csv)、[一覧3](../../studies/gemma4_submission_errors_20261026/topics_recent_3.csv)。
- [Discussion保存索引](../discussions/README.md#提出エラーの調査--2026-10-26取得)。各Markdownと同名JSONに取得日時・本文・APIが返した全コメントページを保存している。

## 再現コマンド

```bash
make archive-kaggle-discussions EXTRA_ARGS='--topic-id 743683 --topic-id 747519 --topic-id 751339 --topic-id 751872 --topic-id 752128 --topic-id 752282 --topic-id 752671 --output-dir docs/discussions/gemma-4-developer-agent --force'
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run python studies/gemma4_submission_errors_20261026/inspect_saved_evidence.py
```

再取得時には現在読める本文が欠落することもあるため、比較が必要な取得済み版を先に保存する。元のSubmission証拠や公開評価結果は変更しない。
