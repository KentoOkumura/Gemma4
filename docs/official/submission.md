# ZIP提出物の検証と記録

本コンペは `submission.zip` を提出する。ZIP内にCSVは不要。評価器が生成する `submission.parquet` と区別する。設定は[`project.yml`](../../project.yml)の `submission.format: agent_zip`。

## 実行入口

```bash
make submit-check SUBMISSION=/path/to/submission.zip
make submit-check EXP=expXXX_name SUBMISSION=/path/to/submission.zip
```

`task` が利用できる環境は同名の `task submit-check` を使う。`EXP` 指定時は検証結果とZIPのSHA-256を当該実験の `metrics.json` へ保存する。ファイル指定を省略すると `project.yml` の `submission.output_file` を使う。存在しないファイルを検証成功にはしない。

正の入口は[`validate_submission.py`](../../scripts/validate_submission.py)、ZIP処理は[`validate_agent_submission.py`](../../scripts/validate_agent_submission.py)。提出チェックスキルも同じ処理へ委譲する。`submission.format: csv` の場合は従来のCSV検証を維持する。

## 検証内容

- ZIPの読み取り・CRC、重複パス、パストラバーサル、symlink、暗号化、ファイルとディレクトリの衝突。
- 展開後合計3 GiB以下、最大10,000ファイル、YAML最大1,000ファイル、許可拡張子 `.yaml .yml .md .txt .py .json .safetensors`。
- ルート設定、公式JSON Schemaに照らしたagent設定、`!include`、sub-agentとAgentToolの参照、skillsの参照、adapterの名前・存在。
- 指定Gemmaのみの宣言、hostが用意する9種類のtools、生成token数・thinking budget・loop数、YAMLの循環参照や展開量。
- 生成物のSHA、検証した公式パッケージ版、検証範囲。

`!include` は記載YAMLのディレクトリから解決する。`../`も解決後にZIP内へ収まる場合は許容し、ZIP外への参照は拒否する。sub-agentの `config_path` は同ディレクトリを優先し、存在しない場合はZIPルートを参照する。ZIP内のPythonコードは実行しない。

静的検査のPASSは公式ADK（Agent Development Kit）でのコンパイル、LoRA重みのtensor整合性、skillの実行、モデル推論、hidden評価の完走を保証しない。レポートには `validation_scope: static`、`official_compile_checked: false` を記録する。実提出物を作った段階で、公式Getting Startedのcompile/evaluate手順とKaggle実行による確認が必要。

## 仕様の出典と更新

[公式wheelhouse](https://www.kaggle.com/datasets/metric/gemma-4-developer-agent-wheelhouse)の2026-10-09取得版を参照。

| wheel | SHA-256 |
| --- | --- |
| `adk_submission-0.2.13-py3-none-any.whl` | `8a19afc752aa6cec4e98e25b09aa1fe4b020ad902af8f014d294c85d70247d5d` |
| `swegemma-0.2.10-py3-none-any.whl` | `13261f9d5581840f7600d0d66aea10d6a3e4b53661409e072e55f253436c1252` |

[`gemma4-agent.json`](../../scripts/schemas/gemma4-agent.json)は公式 `SandboxedAgentConfig.model_json_schema()` の出力からschema注釈のdescriptionとtitleだけを除去したもの。agentの実際のプロパティ名である`description`は保持する。出典・生成方法・wheel SHAも同ファイルに保存する。上限は `swegemma/config.py:build_submission_limits`、参照解決は `adk_submission/context.py`、adapter/skill名は `adk_submission/discovery.py` を照合した。

旧Harness説明書はサイズを「3 GiB未満」と表現するが、取得した実装は3 GiBを超えた場合に拒否する。境界は実装に合わせた。公式パッケージが更新された場合はこのvalidatorとの差分を確認する。

## 採点後の履歴

ユーザーが実際の提出を承認し、Kaggleのsubmission refが発行された後に記録する。

```bash
make record-exp EXP=expXXX_name SUBMISSION_REF=12345678 PUBLIC_LB=0.123 EXTRA_ARGS="--submission-status complete"
make record-submission EXP=expXXX_name SUBMISSION=/path/to/submission.zip SUBMISSION_REF=12345678
```

数値とrefは書式例。実測値へ置き換える。ZIPはCSVとして読み込まず、SHA-256を記録し、履歴の行数・列は `-` とする。同じrefは既存行を更新する。モデル評価を行っていない段階で架空の実験・提出行は作らない。
