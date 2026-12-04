"""Prepare the authorized candidate-only v3 launch after the quota reset."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
assert "inference_v3" not in metrics["evidence"]["execution_runs"], "v3 already deployed"
for relative, expected in metrics["evidence"]["implementation"]["source_sha256"].items():
    assert hashlib.sha256((EXP / relative).read_bytes()).hexdigest() == expected, relative
quota_path = EXP / "artifacts/quota_before_v3_20261020.json"
quota = json.loads(quota_path.read_text())
gpu = next(item for item in quota if item["resource"] == "GPU")
remaining_hours = float(gpu["remaining"].removesuffix("h"))
assert remaining_hours > 0
config_path = EXP / "config.yaml"
config = yaml.safe_load(config_path.read_text())
assert config["comparison"]["revision"] == "v3"
assert config["comparison"]["active_variant"] == "budget_control_local_edit"
assert config["runtime"]["resume_dir"] is None
cap = min(int(remaining_hours * 3600 / 2), config["runtime"]["notebook_time_limit_hours"] * 3600)
assert cap > config["runtime"]["session_stop_margin_seconds"]
config["runtime"]["session_budget_seconds"] = cap
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
metrics["evidence"]["execution_resource_before_v3"] = {
    "observed_at": datetime.now(UTC).isoformat(),
    "quota_file": str(quota_path.relative_to(EXP)),
    "quota": quota,
    "quota_refresh_timezone": "not supplied by API",
    "resource": "NvidiaL4",
    "l4_quota_multiplier": 2,
    "accelerator_source": "https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
    "notebook_limit_source": "https://www.kaggle.com/docs/notebooks#technical-specifications",
    "authorized_candidate_sessions": 1,
    "additional_control_sessions": 0,
    "session_budget_seconds": cap,
    "session_stop_margin_seconds": config["runtime"]["session_stop_margin_seconds"],
    "generation_revision": "v3",
    "task_count": config["validation"]["denominator"],
    "resume_input": None,
    "run_on_push_prepared": False,
}
repair = metrics["evidence"]["call_interface_repair"]
if "gpu_blocker" in repair:
    repair["gpu_blocker_history_20261014"] = repair.pop("gpu_blocker")
repair["gpu_quota_available_observed_at"] = metrics["evidence"]["execution_resource_before_v3"]["observed_at"]
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
contract = EXP / "requirements.md"
text = contract.read_text()
marker = "## 2026-10-20: quotaリセット後の候補単独実行"
assert marker not in text
contract.write_text(text + f"\n{marker}\n\n"
    "- 依頼原文: 「quotaがリセットされたので実行してください」。承認済みの呼び出し修正版v3の候補だけを実行し、対照の再生成は行わない。旧v2の40課題とは結合せず、v3の129課題・初回attemptを新しく開始する。\n"
    "- GPU quota残量30.00時間、公式L4消費倍率2倍から単独sessionは15時間分に相当するが、Notebook上限12時間を適用する。`runtime.session_budget_seconds`を43200秒とし、既存の1800秒の保存余裕を保持する。課題ごとの生成・採点条件は変えない。残課題が生じた場合はv3のcheckpointから再開する。\n")
notes = EXP / "SESSION_NOTES.md"
text = notes.read_text()
text = text.replace(
    "- 次: [次のアクション](#次のアクション)。quotaを確認し、修正版をKaggleで検証する。公式submissionは未承認。",
    "- quotaリセット後の候補単独実行を準備。資源確認は`metrics.json.evidence.execution_resource_before_v3`を参照。配置・起動の確認を進める。公式submissionは未承認。")
text = text.replace(
    "1. GPU quotaが利用可能になってから、[v3の契約](requirements.md#呼び出し修正版v3の承認と契約)に従って修正版候補をKaggleで検証する。実行前にpackageとsource、資源上限を再確認する。",
    "1. [v3の契約](requirements.md#呼び出し修正版v3の承認と契約)に従い、候補単独のKaggle配置・起動を確認する。実行証拠はmetricsへ記録する。")
notes.write_text(text + "\n### 2026-10-20: quotaリセット後の候補単独実行準備\n\n"
    "- 依頼原文: 「quotaがリセットされたので実行してください」。呼び出し修正版v3の候補1構成・129課題・初回attempt1巡を起動する。対照の追加生成、v2との結果混合、公式submissionは行わない。\n"
    "- push前に`uv run kaggle quota --format json`を取得。GPU used 0.00h、remaining 30.00h、total 30.00h、refreshAtはAPI表示`2026-10-24T00:00:00`（timezone未取得）。取得時刻と原応答はmetricsを参照。\n"
    "- 公式Upgraded AcceleratorsとNotebooks Technical Specificationsをweb検索で再取得し、L4×4・internet無効・コンペ接続・quota消費2倍・GPU Notebook上限12時間を確認。単独sessionの上限43200秒、保存余裕1800秒とした。完走時間の予測による課題縮小は行っていない。\n"
    "- 既存canonical inference kernelのpullが成功。同じidへ修正版を追加する。対照sourceと全実装sourceのSHAが保存済みv3検証値に一致することを確認した。\n")
print(f"Prepared one v3 candidate session; cap={cap}s, baseline unchanged.")
