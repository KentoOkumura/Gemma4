"""Record the first-update audit repair, retaining all training settings."""

import re

import run_training_20261030 as first

out = first.ART / "first_update_repair_20261030"
assert first.execution.config() == first.yaml.safe_load((out / "before_config.yaml").read_text())
checks = {}
for name, marker in (
    ("test-exp", " passed"),
    ("check-exp", "files already formatted"),
    ("validate-exp", "experiment validation passed (strict)"),
):
    path = first.ART / f"first_update_repair_{name}_20261030.log"
    text = path.read_text()
    assert marker in text and " failed" not in text and "ERROR" not in text
    checks[name] = dict(path=str(path), sha256=first.sha(path))
proof = dict(
    prepared_at_jst=first.now(),
    previous_version=8,
    next_version=9,
    repair=(
        "Audit the initial LR-zero warmup step separately "
        "and require the first positive-rate update"
    ),
    source_review=first.load(out / "source_review.json"),
    config_sha256=first.sha(first.EXP / "config.yaml"),
    source_sha256=first.sha(first.SOURCE),
    notebook_sha256=first.sha(first.SOURCE.with_suffix(".ipynb")),
    checks=checks,
    passed_tests=int(
        re.search(r"(\d+) passed", first.Path(checks["test-exp"]["path"]).read_text())[1]
    ),
    training_conditions_unchanged=True,
    gpu_training_after_repair_unverified=True,
)
first.execution.save(out / "prepared.json", proof)
first.execution.record({"execution.recovery_events.first_update_20261030": proof}, status="failed")
message = (
    f"{first.now()} 学習v8は全rankのCPU scalar通信とbuffer配置・初期評価を通過後、"
    "最初のparameter変化検査で終了。固定warmupの初回学習率0を通常更新と誤認した検査を修復。"
    "optimizer直前の学習率を保持し、先頭stepだけは有限非ゼロ勾配・parameter変化0を確認、"
    "次の正の学習率で有限非ゼロ勾配とparameter変化を必須検証する。"
    f"関連{proof['passed_tests']}件・check-exp・strict validation通過。"
    "学習率schedule・128 optimizer steps・1 epoch・教師/モデル/保存条件を維持。"
    " [修復証拠](artifacts/first_update_repair_20261030/prepared.json)"
)
for name, heading in (("SESSION_NOTES.md", "コマンドログ"), ("result.md", "実行証拠")):
    path = first.EXP / name
    path.write_text(
        path.read_text().replace(f"## {heading}\n\n", f"## {heading}\n\n- " + message + "\n\n", 1)
    )
print(message)
