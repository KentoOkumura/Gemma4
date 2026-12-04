---
title: 採点済みBudget-Aware・SuperAgentと現行実装の比較
date: '2026-10-17'
types:
- analysis
- survey
hypotheses:
- HYP-20261009-01
- HYP-20261014-01
experiments:
- exp001_budget_fit_baseline
- exp002_issue_reproduction_verification
- exp004_budget_control_local_edit
- exp005_external_rebench_edit_sft
topics:
- public-notebooks
- agent-evaluation
status: final
summary: 採点版0.22・0.20と現行実装の差を確認し、10月25日に公式toolsとBudget-Aware全文の比較を設計、exp006へ移行した。10月26日の51/129と公開反復実行を受けた現在の推奨は後続のexp006後再調査を参照。実験完了は10月30日にユーザー承認。採否は未判断。
---

# 採点済みBudget-Aware・SuperAgentと現行実装の比較

作成日: 2026-10-17

2026-10-26の後続: exp006の全課題結果と、新たな公開反復実行・修正実験を確認した。[exp006後の再調査と次の実験方針](gemma4-next-step-after-exp006_20261026.md)を現在の推奨とする。以下の10月25日の設計判断は履歴として残す。

## 2026-10-25: exp004の結果を受けた設計の推奨

以前の「exp004 v3を先に確認する」という勧告は、実行済み候補の結果で次の設計を選ぶためのものだった。現在は呼び出し形式の改訂を経た全129課題の結果と公式提出の時間超過があるため、追加の原因調査を次の設計判断の前提にしない。以下は推奨であり、ユーザーによる実験の採用・不採用・完了判断や実装承認を記録したものではない。下の10月17日時点の比較は履歴として保持する。

**次の構成の土台には、exp001の公式toolsと、採点版Budget-Aware V10のpromptを推奨する。exp004の単一skill・探索の強制拒否を維持した時間短縮を、次の本命にはしない。**

同日の「バックログを作成してください。設計も確定させてください。」を受け、`budget_aware_official_tools`（候補全文は現在の[exp006 requirements](../../experiments/exp006_budget_aware_official_tools/requirements.md#移行元候補の全文承認前の履歴)へ保存）へ引き継いだ。P1・設計可能・実験化未承認、未決事項なし。当時は候補詳細を固定版・4ファイルのSHA、比較方法・閾値・時間集計・停止条件の正とし、実装や実験の採否を確定したものではなかった。

同日の実装依頼により、契約と判断履歴を[exp006](../../experiments/exp006_budget_aware_official_tools/)へ移行した。契約の正は同実験のrequirements.mdとconfig.yaml。当時は実測前だったが、現在の実測は同実験のmetrics.json・result.mdを参照する。実験完了は10月30日にユーザーが承認した。採否と主対照との性能差は未確定。

### 判断に使う結果

- [現行exp004の全129課題比較](../../experiments/exp004_budget_control_local_edit/result.md#2026-10-24-文字列形式の実行終了と全129課題比較)は42/129、保存済みexp001は54/129。exp004のみ解決7件に対してexp001のみ解決19件で、差は12件。初回中断1件も分母に含む。
- [公式提出ref 57599247](../../experiments/exp004_budget_control_local_edit/result.md#2026-10-25-公式採点のタイムアウト)は時間制限超過でLB未取得。終了した公開128課題だけでも、sandbox準備を含む生成処理は約12時間22分。課題パッチの検証時間を含まない。
- 現行構成でも課題別の時間切れ42件、実行前の引数エラー61件が残る。単一skillへの集約が、操作の確実さ・解決数・合計時間をまとめて改善したという証拠は得られていない。
- 対照は保存パッチの共通再採点であり、生成環境差と反復変動が残る。探索制限、editor、呼び出し形式それぞれの因果効果は分離できない。ただし、構成全体を次の基準に引き継ぐだけの改善根拠がない、という設計上の判断はできる。

### 取り入れる処理と引き継がない処理

| 処理 | 推奨 | 根拠・意味 |
| --- | --- | --- |
| ファイル操作 | exp001と公開2案と同じ公式toolsを直接使う | 独自の`run_skill_script`呼び出し形式を追加しない。新しい方式での信頼性は実測で確認する |
| 要求と変更範囲の確認 | Budget-Awareに含まれるSuperAgent由来の指示を使う | 期待する出力・発火条件・境界条件を確認し、対象コードと呼び出し元や既存testを読む。必要なimport・登録も確認する |
| 検索・読解 | Budget-Awareの、既知で独立した検索や局所読解を1回の`run_command`にまとめる指示を使う | exp004の1呼び出し1操作という制限を引き継がず、重複した検索を減らせるようにする |
| 探索終了 | 12回までに編集、20回以降は探索を増やさないというpromptの指示を維持 | controllerによる検索の恒久的拒否、未編集時の追加読解2回制限は引き継がない。実行全体の公式回数・時間上限は維持する |
| 編集失敗 | 現物を読み直し、一意の短い範囲へ変更し、同じ失敗を繰り返さない | Budget-Awareの指示を使う。exp004の専用editorの追加は初回比較から外す。editor単体が無効と証明されたという意味ではない |
| 検証・終了 | 対象を絞った検証と最終diff確認 | 関係ない変更、要求の漏れ、修正で新たに作った不整合を確認する。長い検証工程は追加しない |
| モデル・学習 | 同じ31Bモデル、追加学習なし | 推論手順の比較に絞り、exp005の追加学習の比較条件を変更しない |

SuperAgentとBudget-Awareを別々に継ぎ足す必要はない。確認済みのV10はSuperAgentと共通する要求確認・呼び出し元確認・最終diffを含み、検索の一括実行と編集失敗への対応を具体化している。0.22と0.20の差だけで優劣を確定したのではなく、既存の失敗に対応する処理を含み、exp001の公式toolsでそのまま比較できることを選定理由とする。

Assumption: 独自呼び出し形式と固定操作を外し、独立した検索をまとめれば、形式の修復や細かい操作への往復を減らせる可能性がある。合計時間短縮と精度向上は未確認であり、公開LBを再現済みとは扱わない。

### 次の比較と時間予算

最初は採点版Budget-Aware V10のpromptを一式使う候補1構成を、公開129課題で評価する案を推奨する。入力はissueと修正前repository、出力は修正patch、1課題1作業ツリーとする。モデル、sampling、公式tools、28 calls・8分・80 turns、出力8,192 token・thinking 4,096 tokenは、初回は確認済みの採点版と揃える。独自editorや追加の検証手順を同時に混ぜず、小さいprompt変更の比較を先に何本も挟まない。

8分は課題ごとの上限であって、公式の全課題12時間以内を保証しない。**解決数と併せて、sandbox準備を含みパッチ検証を除く全課題の生成時間を採用条件として確認する。** 分割実行で結果が揃っても生成時間を合算し、12時間を超えた構成を提出可能と判断しない。公開129課題が時間内でもhiddenの課題数・難度による違いがあるため、公式完走は別途確認する。

保存済みexp001とexp004は参考対照に使い、生成時の環境差を明記する。新構成が解決数を増やせず時間も成立しなければ基準はexp001のままとする。解決数が改善して時間だけが成立しない場合は、その時点で当該構成の時間・生成量を調整する。現行exp004で計算した5分化などの案を、別の操作方式である新構成へ効果確認なしで転用しない。新構成自体の本比較に進むために、exp004の追加診断や再提出を待つ必要はない。

根拠の正本は上記exp004のresult・metricsと、以下に保存した採点版の静的比較。2026-10-25の公開ページ再確認は閲覧ツールで本文を取得できなかったため、0.22・0.20は10月17日に版IDとsubmissionを照合した保存証拠の値として扱う。最新ランキングや新しい最高スコアを再確認したという意味ではない。

## 結論（2026-10-17時点）

1. **要求された挙動と呼び出し元を短く確認する指示には、取り入れる価値がある。** exp001には名前・例外・API（外部から使う関数など）の一致を守る指示はあるが、変更対象と呼び出し元・既存testを一緒に読む手順や、登録・importまで揃える確認は弱い。現在のexp004候補では元promptを短い別promptに置換しており、仕様を読み落とさないための具体的な指示がさらに少ない。
2. **編集文字列が一致しないときの復帰手順は、exp001への有力な追加候補。** Budget-Awareは現物を読み直し、短い一意の文字列へ変え、同じ失敗を繰り返さないと指示する。exp004は既に一意一致・空白やindent調整・近傍表示を実装しており、editorを重複追加する必要性は低い。任意Pythonによる代替編集はexp004の固定操作契約と両立しない。
3. **提出前に実際の差分を読む指示は、両系統で試す価値がある。** exp001はtest通過後にすぐsubmitする指示が中心。exp004には読み取り専用の`status`でdiffを返す実装があるが、提出前の実行は必須化していない。予算内で一度だけ、要求の漏れと無関係な変更を確認する案になる。
4. **既知の検索・局所読解をまとめる方法はexp001で比較しやすいが、exp004では設計変更が必要。** Budget-Awareは独立した検索を1回の`run_command`にまとめる。exp004は任意shell・操作配列を許さず、1回1操作と内部回数を対応付ける。promptのコピーだけでは同じ処理にならない。

採点済み公開2構成とexp001は、追加学習のない同じ単一agentで、モデル・sampling・tool定義・評価制限も同じ。3つの設定ファイルのSHAまで一致した。**公開スコア差は構成全体の観測であり、特定の指示の改善量を示すものではない。** 現在承認されているexp004 v3の確認とexp005の追加学習比較を先送りするための追加調査・候補細分化には使わない。

## 調査目的

Public LB（Kaggleの公開Leaderboardスコア）0.22のBudget-Aware V10と0.20のSuperAgent Reproduction V1を、現行の比較基準exp001、実装済み候補exp004 v3、進行中の追加学習exp005と照合する。実装・指示の差、既存の失敗に対応する変更、重複する変更、現契約にそのまま加えられない変更を分ける。コード変更、実験化、Kaggle実行、submission、採否判断の依頼としては扱わない。

## 対象と証拠範囲

- 対応する上位仮説: `HYP-20261009-01`, `HYP-20261014-01`
- 対象実験: [exp001](../../experiments/exp001_budget_fit_baseline/config.yaml)、過去の検証指示追加[exp002](../../experiments/exp002_issue_reproduction_verification/result.md)、[exp004 v3](../../experiments/exp004_budget_control_local_edit/config.yaml)、[exp005](../../experiments/exp005_external_rebench_edit_sft/config.yaml)。上位仮説はいずれも支持・棄却を確定しない。
- 入力データ・生成物: 保存済み公開Notebook、公開ページ用APIの採点版、ローカルconfig・生成処理・skill、既存の実験結果と誤差分析。生データの新しい探索やモデル生成は行わず、保存済み分析を利用した。
- 評価方法: 公開セルを実行せず、Pythonの構文木から`SYSTEM_PROMPT`と`FILES`の文字列・辞書だけを取り出して比較。2構成の`agent.yaml`、`configs/sampling.yaml`、`eval_config.yaml`はexp001の参照SHAと一致する。`prompts/system.md`は異なる。
- 採点版の確認: 公開ページ用`GetKernelViewModel`へ版IDを明示し、返った`kernelRun.id`、`submission.sourceScriptVersionId`、スコアを照合。Budget-Awareは357955943 / submission 57139437 / 0.22、SuperAgentは358224038 / submission 57170394 / 0.20。
- このレポートからは判断できないこと: 同じ時点・環境で再実行したときのLB、各指示の因果効果、exp004 v3の精度、exp005の学習後の効果。高LBを自分の環境で再現したとはしない。

## 比較対象と共通条件

| 項目 | exp001 | SuperAgent V1 | Budget-Aware V10 | exp004 v3 |
| --- | --- | --- | --- | --- |
| 基盤モデル | Gemma 4 31B、指定QAT版 | 同じ | 同じ | 同じ |
| agent・追加学習 | 単一agent・なし | 同じ | 同じ | 同じ |
| temperature / top-p | 0.2 / 0.95 | 同じ | 同じ | 同じ |
| 出力上限 / thinking budget | 8,192 / 4,096 token | 同じ | 同じ | 同じ |
| 回数 / 時間 / turn上限 | 28 calls / 8分 / 80 | 同じ | 同じ | 同じ |
| コマンドのtimeout | 240秒 | 同じ設定。test指示には別途150秒 | 同じ設定。test指示には別途150秒 | 固定test操作240秒 |
| 操作方法 | 公式の9 tools | 同じ9 tools | 同じ9 tools | 宣言は`submit_patch`と単一skill。ファイル操作は固定したskill操作へ集約 |
| 探索の終了 | 12回までに編集、20回以後は探索しないという指示 | 同じ閾値を段階別に記載 | SuperAgentと同じ | 未編集12操作後・編集済みでも20操作後に検索を拒否。未編集時の追加読解は2回 |
| 確認済みの成績 | 公式LB 0.15。修復後の保存patch再採点54/129 | 公式LB 0.20 | 公式LB 0.22 | v3未実行。旧v2の共通40課題は新しい対照20件、変更版10件 |

公式9 toolsにはgraph系3 toolsも含まれるが、exp001・SuperAgent・Budget-Awareはpromptで利用しないよう指示している。これは実装差ではない。また「graphは常に無益」という一般的な結論が確認できたわけではない。

入力はissueと修正前repository、出力はコードの修正patch、処理単位は1課題1作業ツリー。公開2構成とexp001・exp004には学習損失や学習処理がない。exp005だけが外部の編集操作を対象とする教師あり微調整（SFT）を行う計画で、推論時のprompt・tool・sampling・制限はexp001と同じままadapterの有無を比べる。現在はCPUで外部課題の依存準備中で、学習後の性能は未確認。

公開の0.22 / 0.20、exp001のLB 0.15、ローカルの54/129を一列の精度ランキングにしない。公開開発課題とhidden課題、生成時点、採点環境が異なる。同じ数値設定でも、生成のばらつきや採点環境の変化は消えない。

## exp001からSuperAgentへ何が変わったか

SuperAgentの主要な違いは、基本方針の追加よりも、守る内容の具体化である。

| 処理 | exp001にある指示 | SuperAgentで具体化された内容 | 判断 |
| --- | --- | --- | --- |
| 要求の読み取り | 対象名を抽出し、例外・文言・HTTP status・APIを守る | 最初に期待する返り値、発火条件、issueに書かれた境界条件を列挙 | 読み落とし対策として追加候補。ただし例示中の全文字列を機械的にコードへ入れる解釈は避ける |
| 変更範囲の把握 | 対象ファイルと行を読む | 不具合の発生箇所と呼び出し元、新機能なら類似実装の登録・importも確認 | 複数箇所の不整合という既存症状に対応する |
| 読解の範囲 | 関係する行だけ | 約40行という目安を示す | 強制上限にはしない。signature・既定値・条件分岐を途中で切らない |
| 編集期限 | 12回までに編集、20回以後の探索禁止 | 1–8回読解、9–12回編集、13–20回確認と段階を明示 | 基本的に既存と重複。これだけを新規手法と数えない |
| 検証 | 対象testまたはcompileを1回、必要なら修正 | 最大2回の検証、`timeout 150`、`-x -q -k` | 上限・停止条件の具体化。150秒への変更を自動採用する根拠にはしない |
| 終了 | test通過後にsubmit、非空patchを確認 | submit前に`git diff`を読み、要求・無関係な変更・残骸を確認 | 既存toolで取り入れやすい。追加1操作と読む量は必要 |

「不明なら推測で必ず編集」「空patchは常に0」「ImportErrorはすべて元環境の問題」という強い表現は、そのまま移す根拠が弱い。公開データには空patchでも通る2課題があり、既存分析にはdummyだけを提出した例、agentの変更がNameErrorやimport失敗を作った例もある。これらは[既存の誤差分析](gemma4-public-eda-exp001-errors_20261010.md#修正対象と操作の到達点)を優先して解釈する。

## SuperAgentからBudget-Awareへ何が変わったか

静的なprompt差分は[保存したdiff](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/superagent_vs_budget_aware.diff)。要求の列挙、12/20回の指示、検証、最終diffの節は同じで、主な変更は検索・読解と編集復帰である。

### 既知の検索と読解をまとめる

- issueから既に分かる識別子、呼び出し元、test pathへの独立した検索を1回の`run_command`にまとめる。
- 先の検索結果を見ないと決められない次の検索はまとめない。
- 文字列の検索には固定文字列一致、追跡済みpathには`git ls-files`を使い、pathと行番号を付ける。
- 検索は各約20行、読解は1範囲約40行・1 command最大3範囲を目安とする。
- 発見済みのpath・test名を再利用し、同じ検索を繰り返さない。

Assumption: この方法は、agentとモデルの往復やtool回数を減らし、編集に回せる操作を残す可能性がある。ただし1回の呼び出しが複数の検索を含むため、call数の低下だけで計算量・所要時間が減ったとは言えない。結果の多さや不要な検索によって逆に読解負担が増える可能性もある。

### 現物に合わせて置換失敗から復帰する

- 置換前文字列を実コードから正確にコピーし、短く一意の範囲を選ぶ。
- 一致なし・複数一致なら該当箇所を読み直して条件を変え、同じ失敗を繰り返さない。
- 2回一致に失敗したら、`run_command`のinline Pythonで一致が1件だけであることをassertしてから置換する。
- ファイル全体を記憶から書き直さない。

Assumption: これは、exp001の`fastapi_15800`で最後の編集が一致せず再試行できなかった事例などに対応する。ただしinline Pythonも同じ誤った文字列なら失敗するため、別の実行手段へ切り替えるだけで改善するとは限らない。重要なのは現物の読み直しと一意の範囲への変更である。

0.22と0.20の差は、この2つのpromptの対照実験ではない。別Notebook・別submissionであり、複数の文が同時に変わる。過去の[同じ31課題での比較](gemma4-public-updates_20261017.md#同じ31課題の比較はpromptや補助toolの優位をまだ示していない)もBudget-FitとBudget-Awareが各9件で、公開LB差を一貫して再現した証拠にはなっていない。

## exp004には何が既にあり、何が足りないか

**exp004の候補promptはexp001への追記ではなく、`candidate.instruction`への置換である。** [生成処理](../../experiments/exp004_budget_control_local_edit/exp004_budget_control_local_edit_inference.py)の`render_variant_files`を確認した。操作形式を明確にする短いpromptになった一方、名前・例外・返り値・境界条件・caller・登録/importの確認などは具体的に書かれていない。これは「12回で止める制御を既に実装したから、公開promptの内容もすべて含む」という意味ではない。

| 公開側の処理 | exp004の現状 | 取り入れるなら |
| --- | --- | --- |
| 12/20回で探索を終える | controllerで実装。v2で実際の制御を確認した | 同じ指示の追加を独立候補にしない。修正版で呼び出しが成立するかを先に確認 |
| 検索を1 commandへまとめる | 1回1操作。shell、操作配列、任意Pythonは不可 | そのまま移せない。複数検索の扱いと回数計数を変える契約改訂になる |
| 実装とcaller/testを短く読む | 固定readがある。1操作1ファイルで最大200行・12,000字 | 既存readで可能。未編集12回以後の追加読解2回へ収める必要がある |
| 一意の局所編集 | SEARCH/REPLACE editorに一意一致、末尾空白・indent対応、近傍表示、書込前のPython構文確認がある | 復帰の指示は検討できるが、別editorや任意Pythonによる迂回を追加しない |
| 仕様と互換性の確認 | candidate promptは一般的な最小修正の指示が中心 | 操作回数を増やさない短い要求整理、必要なcaller・登録の確認が追加候補 |
| 最終diff確認 | `status`は実差分を返すが、最終実行の指示はない | 既存statusを一度使い、要求の漏れと余計な変更を確認。27操作のsubmit案内に間に合わせる |
| 短い再現コードの実行 | 任意Python・再現scriptは契約で提供しない | 公開promptを全文コピーすると実行不能な指示になる。既存test/compileの範囲を守る |

現状の性能解釈は[exp004 result](../../experiments/exp004_budget_control_local_edit/result.md)を正とする。旧v2は共通40課題で対照20件・変更版10件、変更版だけの成功0件。実行前のskill要求エラー364回のうち320回は引数不足などだった。一方、公式消費579回とcontrollerの操作579回は一致し、応答のある38課題で探索終了の制御を確認している。

したがって、旧結果は改善を支持していないが、「検索制限が働かなかった」とも「編集方法の仮説が棄却された」とも言えない。呼び出しインターフェースの不成立と手法の効果を分ける。v3は必須引数と`args.request`の渡し方を直し、ローカル検証済みだがKaggleでは未実行。修正版の結果へ旧40課題を混ぜない。

## 取り入れる価値と比較の順序

| 検討事項 | 価値と根拠 | 比較で確認するもの | 現時点の扱い |
| --- | --- | --- | --- |
| 要求の列挙＋caller・登録/importの確認 | 高い。参照修正が複数ファイルの課題は7/38件で、引数を渡す側と受ける側の不一致、必要なimportの欠落などがある | 解決数と課題別の得失。読解を増やして未編集が増えていないか | 既存の変更経路確認案と重なる。新しい重複候補は発行しない |
| 現物を使う編集失敗の復帰 | exp001では高い。exp004では既存editorとの重複が大きい | 一致失敗の後に編集まで進めたか、同じ失敗の反復、最終解決数 | exp001への指示追加候補。exp004ではeditorを再追加しない |
| 最終diffの確認 | 取り入れやすい。無関係なregexまで変更して退行した例などに対応 | 無関係な変更や要求漏れの減少、提出前に予算切れが増えないか | 既存の`git diff`または`status`で比較可能 |
| 既知の独立検索・局所読解の一括実行 | exp001では有用性を比較しやすい。exp004では操作設計に影響 | call数だけでなく解決数、実測時間、結果量、未編集率 | exp004へ直ちに混ぜず、公式toolsを使う構成で評価する |
| 検証指示の全面追加 | 効果は未確定。exp002は同じ保存patch再採点で親54件・変更版53件 | 実装を呼ぶ検証になっているか、失った成功、未編集の増加 | 毎回の大きな再現・test追加は優先しない |

推奨順は、まず承認済みのexp004 v3で呼び出し改善と実際の修正結果を確認する。その比較条件に公開promptを混ぜない。exp005もexp001のpromptを固定してadapterの有無を比べる契約を保持する。今回の公開情報は、新しい設計が必須で既存比較を中断しなければならない証拠ではない。

その後、公開構成を追加比較するなら、**最初はBudget-Aware V10のpromptをそのまま使う1条件を、公式toolsを持つexp001対照と比べる**案が最も問いを絞りやすい。3設定ファイルを変えず、採点済みの組合せ全体がローカルでも有効かを確認できる。SuperAgentと個別4機能をすべて別条件にする案は、初回には不要。既存の修復済み環境・同一課題・同一生成制限・同じ採点条件で比べ、過去の保存patch再採点だけを新規生成の対照にしない。これは追加実験の提案であり、今回実験化・実行はしていない。

改善した場合は構成全体が有力で、各機能の効果は未分離。改善しない場合は0.22の転用効果が未成立とし、個別の手法すべてを棄却しない。将来exp004へ取り込む判断になった場合も、利用できる固定操作に合わせた短い指示へ変換し、新しい生成条件として扱う。

## 証拠と保存先

- [Budget-Aware V10](https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2?scriptVersionId=357955943)、[保存Notebook](../notebooks/gemma-4-developer-agent/flexonafft__gemma-4-budget-aware-coding-agent-v2/gemma-4-budget-aware-coding-agent-v2.ipynb)。2026-10-13更新、ZIP生成のCPU Notebook、追加学習なし。
- [SuperAgent Reproduction V1](https://www.kaggle.com/code/jvnhonglei/gemma-4-superagent-reproduction?scriptVersionId=358224038)、[保存Notebook](../notebooks/gemma-4-developer-agent/jvnhonglei__gemma-4-superagent-reproduction/gemma-4-superagent-reproduction.ipynb)。2026-10-14作成、ZIP生成のCPU Notebook、追加学習なし。
- [比較JSON・source SHA](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/comparison.json)、[Budget-Aware採点版](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/budget_aware_scored_version.json)、[SuperAgent採点版](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/superagent_scored_version.json)。
- [静的抽出・比較スクリプト](../../studies/gemma4_public_updates_20261017/compare_current_agents.py)、[exp001対SuperAgentのprompt差分](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/exp001_budget_fit_baseline_vs_superagent.diff)、[SuperAgent対Budget-Awareのprompt差分](../../studies/gemma4_public_updates_20261017/current_implementation_comparison/superagent_vs_budget_aware.diff)。
- [exp001 metrics](../../experiments/exp001_budget_fit_baseline/metrics.json)、[exp002 result](../../experiments/exp002_issue_reproduction_verification/result.md)、[exp004 result](../../experiments/exp004_budget_control_local_edit/result.md)、[exp004 metrics](../../experiments/exp004_budget_control_local_edit/metrics.json)、[exp005契約](../../experiments/exp005_external_rebench_edit_sft/requirements.md)、[exp005現在の作業](../../experiments/exp005_external_rebench_edit_sft/SESSION_NOTES.md#現在の作業)。

比較と判断材料の整理までを完了範囲とし、実験の採否・完了判断、実装・backlog・実行条件は変更していない。
