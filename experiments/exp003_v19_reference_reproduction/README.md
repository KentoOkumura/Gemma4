# exp003_v19_reference_reproduction

## 概要

- 仮説要約: 公開v19を再現し、Budget-Fitと同じ採点条件で構成全体の得失を調べる。
- 変更点要約: 解析担当・実行経路の追跡・専用editorと元の生成設定を11ファイルごと保持する。
- リスク: 生成条件・生成環境の差、単回生成、空パッチでも通る課題。詳細は要件と結果を参照。
- 次: 参照元の成功と今回の時間超過を分けた原因は未特定。取得できた証拠と不足を確認し、追試の方針を判断する。[SESSION_NOTES.mdの次のアクション](SESSION_NOTES.md#次のアクション)を参照。

## 正の記録

- 数値、実験status、構造化された実行証拠: [`metrics.json`](metrics.json)
- route、設定、系譜: [`config.yaml`](config.yaml)
- 実装前の要件、実装方法、受け入れ条件: [`requirements.md`](requirements.md)
- 証拠への参照、結果の解釈、ユーザー判断: [`result.md`](result.md)
- 実行中の作業ログ: [`SESSION_NOTES.md`](SESSION_NOTES.md)

## 実行入口

- 公式提出用の原ZIP保存（CPU）: [submission](exp003_v19_reference_reproduction_submission.ipynb)
- 共通300秒採点 notebook: [rescore](exp003_v19_reference_reproduction_rescore.ipynb)
- checkpoint配置確認（CPU）: [input_check](exp003_v19_reference_reproduction_input_check.ipynb)
- checkpointからの再開 notebook: [resume](exp003_v19_reference_reproduction_resume.ipynb)。元推論の本文は保持し、入力配置を先に検証する。
- 推論 notebook: [inference](exp003_v19_reference_reproduction_inference.ipynb)
- Kaggle 準備と実行: [`SESSION_NOTES.md`](SESSION_NOTES.md)の実行手順を参照し、`kaggle-review-exp`と`kaggle-platform`の手順に従う
- 比較入力作成: [prepare_comparison_inputs.py](prepare_comparison_inputs.py)。両構成の初回パッチ取得後に使用する。
- notebook 実行: Kaggle kernel run を正とする。ローカル実行は `--allow-local` を付けた smoke debug のみに限定する。

## 表記

用語は`AGENTS.md`の規則を正とし、公式資料、参加者の説明、論文、既存コードで実際に使われている専門用語を優先する。コンペ固有の略語とリポジトリ内の管理用語は`docs/glossary.md`で定義する。
