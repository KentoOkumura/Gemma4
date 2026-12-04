---
title: Gemma 4 Developer Agent 最終順位と上位チームの解法
date: '2026-12-04'
types:
- survey
hypotheses: []
experiments: []
topics:
- leaderboard
- writeups
status: final
summary: 首位0.34は採点の弱点を検証した提出。2〜4位は0.22で同点、最終構成は未確認。31Bで実際に修正を生成した111位と131位はPrivate 0.18で、同じ提出物の再採点にも差があった。
---

# Gemma 4 Developer Agent 最終順位と上位チームの解法

2026年12月4日（日本時間）に確認した本戦の Private Leaderboard（非公開テストによる順位表）を対象とする。課題は、GitHub の issue とリポジトリを受け取った Gemma 4 エージェントが修正パッチを生成すること。公式スコアは、提出したパッチが所定のテストを通った課題の割合である。首位チームが検証したのは、実際の不具合が残っていてもこの指標で得点できるかという問いだった。[公式の競技概要](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)・[公式順位表](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard)

## 上位43チームの成績

| Private順位 | チーム | Private | Public（開催中の順位表） | 本人の公開資料で確認できたこと |
| --- | --- | ---: | --- | --- |
| 1 | Yurnero（Yurnero、Alehandreus、conor） | **0.34** | 0.25・1位 | 採点の弱点を検証した経緯を3人が公開。賞の扱いについては下記参照 |
| 2 | zegggg | **0.22** | 0.17・2,781位 | 最終提出のモデル・コード・設定を特定できず |
| 3 | Frank G. | **0.22** | 0.15・4,381位 | 同上 |
| 4 | SkyeWalk | **0.22** | 0.18・2,152位 | 同上 |
| 5〜43 | Neo Juan など39チーム | **0.20** | 0.13〜0.24 | 11位と17位は本人の検証用コードを確認。最終提出との一致は未確認 |
| 44〜305 | 262チーム | **0.18** | — | 111位と131位は最終提出の構成と再提出結果を公表 |

2〜4位の表示スコアは同じで、規約では同点時は先に提出されたものが優先される。2位が公開コードをそのまま使ったという他の参加者の投稿はあるが、本人の説明や提出ファイルとの照合は得られなかった。5〜43位の39チームのうち、Public でも0.20だったのは8チーム。Public 順位は17位から5,136位にまたがる。各欄は各チームの順位表の値で、Public と Private が同じ提出ファイルに由来するかは、本人の記録がある場合にだけ分かる。[公式ルール](https://www.kaggle.com/competitions/gemma-4-developer-agent/rules)・[2位についての Discussion](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764632)・[チーム別の順位・スコア照合表](../../studies/gemma4_top_solutions_20261204/leaderboard_comparison.csv)

## 1位 Yurnero の 0.34 が示すもの

チームの解説「[1st place solution] On the Robustness and Integrity of SWE Benchmarks」によると、最初の方法ではテスト実行の報告を信用する採点系の弱点を示した。11月18日に主催者が過大採点の原因を修正し、チームによればその方法は無効になった。締切時の方法では、提出パッチがテスト中の振る舞いを変え、issue の要求を実装できていなくても合格判定を得られたという。チームは通常のバグ修正と組み合わせた効果を調べていない。したがって **0.34 から、エージェントが実際に不具合を直せた割合は推定できない**。[Kaggle の本戦 Discussion（12月3日、Yurnero 投稿）](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion)・[11月の修正と再採点についての主催者回答](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760126)

チームは規約に沿った研究だと説明し、他の参加者は主催者に審査を求めている。12月4日の調査で確認できたのは Private 順位表の1位までで、主催者による賞の確定・失格・再採点の発表は確認できなかった。[公式順位表](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard)・[公式ルール](https://www.kaggle.com/competitions/gemma-4-developer-agent/rules)

## 最終提出を本人が特定した修正エージェント

| Private順位 | 入力から修正パッチを出すまで | 同じチーム内で比較できた結果 |
| --- | --- | --- |
| **111位 Yusuke Togashi**（0.18） | honghanhhh の公開「Gemma 4 Baseline」を基に31Bの構成を再作成。1課題7分、ツール呼び出し上限28回。35提出を比較し、最終2件に同じ ZIP を選んだ | 最終2件は Public **0.20 / 0.15**、Private **0.18 / 0.13**。8分に延ばした構成、上限を40回にした構成では合計12時間を超え、スコアを得られなかった。[本人の解説](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764419)・[17構成と35提出の記録](https://www.kaggle.com/datasets/yusuketogashi/gemma4-developer-agent-configs) |
| **131位 Yes, Your Harness.**（HiraNorm、0.18） | Idris v24 系の31B単一エージェント。課題文から要求を整理し、少数の読み取りで修正箇所を絞る。12回目のツール呼び出しまでに編集、確認を1回行って提出。E052では1課題8分、呼び出し上限を28回から36回に変更 | 最終2提出は Private **0.18 / 0.17**。同じ E052 を8回提出したときの Private は **0.12〜0.18**。呼び出し上限36回と28回の Public 平均は解決10.38件と10.0件で、著者は上限変更の効果を識別できなかった。[本人の振り返り・スライド3、9、11、13](https://speakerdeck.com/hiranorm/gemma4-retro) |

両チームに共通するのは、既存の31B構成を起点に、探索と編集を合計12時間に収めたこと。一方のチームで完走できなかった8分設定で、もう一方は得点した。1課題の時間上限だけでは成否は決まらず、同一 ZIP の Private スコアにも0.05以上の差がある。ここから「7分が最適」「ツールを増やすと有利」とは結論できない。[111位の比較](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/764419)・[131位の比較](https://speakerdeck.com/hiranorm/gemma4-retro)

## 0.20を記録したチームが公開した検証

- **11位 Shehab Anwer は、同じ issue を3つの31Bエージェントに並列で解かせた。** 各エージェントを別の作業コピーで動かし、生成のランダムさを決める temperature を0.2、0.6、1.0に分ける。最初に修正と確認の完了を報告したエージェントの差分を提出する。公開 Notebook の対象は選定した FastAPI と Rich の34課題で、出力の内訳は **26件解決、5件テスト不合格、3件パッチなし**。並列化の効果を測る同条件の単独実行との比較はこの集計にない。11位の順位表に載る提出日は10月14日、公開診断の完了日は10月20日で、この実行の26/34を非公開スコア0.20の根拠にはできない。[設定と診断用 Notebook](https://www.kaggle.com/code/habanwer/gemma4-deva-l3-s34-race52)・[実行出力の summary.json](https://www.kaggle.com/code/habanwer/gemma4-deva-l3-s34-race52/output)
- **17位 bsw0610 は、1回の応答に予約する出力トークン数を減らして、長い入力を受け取れるようにした。** 公開研究では旧版の実行環境で予約を16,384から8,192トークンに変更。120課題で入力と出力の合計長が上限を超えるエラーは **26件から0件** に減った。テストを実行できた80課題の解決数は **29件から34件**。解決率の差の95%信頼区間は −1.3〜+13.8ポイントで、実行エラーの解消ほど修正精度の効果は明確でない。残る40件は依存関係の問題で判定できなかった。公開コードは Paper Track の検証用で、本戦17位の提出設定との対応は不明。[本人の実装・課題別集計](https://github.com/bsw0610/gemma4-swe-harness-audit)・[再現用 Notebook](https://www.kaggle.com/code/bsw0610/what-limits-a-small-model-swe-agent-reproduction)

## 対象と証拠範囲

- 対応する上位仮説: なし
- 本戦を対象とし、別審査の Paper Track と小型モデル特別賞の受賞者は集計対象外。順位は12月4日に Kaggle API が返した Private 順位、Public の列は同日配布の Public 順位表をチーム ID で結合したもの。順位表の母数は7,238チーム。[公式順位表](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard)・[照合表](../../studies/gemma4_top_solutions_20261204/leaderboard_comparison.csv)
- 締切後の本戦 Discussion、上位43チームのメンバー名義で本戦に紐づく公開 Notebook、著者の外部解説を調査した。スコアと実装を結び付ける根拠は本人による最終提出の特定とした。同じ著者の診断用コードにはその評価集合を明記した。締切前の公開 Notebook で得られたスコアと当時の主催者発表は別の調査に記録している。[締切前の公開情報調査](gemma4-final-week-public-evidence_20261128.md)
