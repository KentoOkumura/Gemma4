# 公式規約の確認

2026-10-09に認証済みKaggle APIの `competition_list_pages("gemma-4-developer-agent")` で本文を取得した。Web本文が取得できなかった初期状態から更新済み。

- [Kaggle Rules](https://www.kaggle.com/competitions/gemma-4-developer-agent/rules)
- [Competition-specific rules原文](archive/rules.md)
- [General rules原文](archive/foundational-rules.md)
- [全10ページの取得記録](archive/competition-pages.json): 取得時刻と未整形本文を保存。

## 参加・提出

| 項目 | 取得した規約の内容 | 原文の節 |
| --- | --- | --- |
| Sponsor | Google LLC | Competition-specific §1 |
| チーム | 最大5人。各人が個別に参加登録し、所属チームは1つ | Competition-specific §2.1、General §5 |
| 提出上限 | 1日1件 | Competition-specific §2.2 |
| 最終選択 | 最大2件 | Competition-specific §2.2 |
| チーム統合 | 締切内、人数・累積提出数の条件を満たすこと | Competition-specific §2.1、General §5 |
| アカウント | 提出に使えるKaggleアカウントは1人1つ | General §5 |
| 参加資格 | 原則18歳または居住地の成人年齢の高い方以上。居住地・制裁等の条件は原文参照 | General §1 |

アカウントの参加登録・規約同意状態はこの取得結果からは判定していない。規約同意や提出の操作は行っていない。

## データ・外部モデル・コード共有

- データ利用の見出しはCompetition Use and Commercial Apache 2.0。本文では商用・非商用利用を認める一方、参加者以外へのコンペデータの送信・複製・公開・再配布を禁止している。データはGitに含めない。
- 外部データは、参加者が無償で公開アクセスできるもの、または主催者のReasonableness基準を満たすものが対象。外部モデル・ツールも、主催者による禁止、アクセス可能性、費用、ライセンスの条件がある。「外部データを無条件に利用可能」とは扱わない。
- 実際に提出するエージェントの基盤モデルは指定Gemmaに限定される。外部モデル利用の一般条項と、提出時のモデル制限を区別する。[公式評価メモ](evaluation.md)
- チーム外へのコード・データの非公開共有は禁止。公開コード共有は当該コンペのDiscussionまたはNotebookで全参加者に提供し、商用利用を制限しないOSI承認ライセンスの条件に従う。

出典: Competition-specific §2.4、§2.6、General §5–6。GitHubリポジトリはprivateで、今回の作業では他者の招待を行っていない。

## 受賞時

Winner License Typeは**Apache 2.0**。受賞提出を再生成できる学習・推論コード、必要資源・計算環境の説明、関連文書の提供が必要。受賞提出について指定ライセンスを付与できる権利を持ち、受賞・資格・税務等の書類を返送する。第三者ソフトウェアには本文の例外・取得可能性の条件がある。

出典: Competition-specific §1.6、§2.5、§2.8。この要約は取得日の規約内容を整理したもので、規約変更時は原文と再照合する。
