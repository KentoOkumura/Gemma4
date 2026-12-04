"""Record checked v7 collective repair for the existing guarded retry controller."""

import json
import re

import run_training_20261030 as first

out = first.ART / "gradient_clip_repair_20261030"
before = first.yaml.safe_load((out / "before_config.yaml").read_text())
config = first.execution.config()
rule = config["training"]["dependency_repairs"]["axolotl_gradient_scalar"]
expected = json.loads(json.dumps(before))
expected["training"]["dependency_repairs"]["axolotl_gradient_scalar"] = rule
assert config == expected, "Only the pinned scalar transport repair may change"
checks = {}
for name, marker in (
    ("test-exp", " passed"),
    ("check-exp", "files already formatted"),
    ("validate-exp", "experiment validation passed (strict)"),
):
    path = first.ART / f"gradient_scalar_repair_{name}_20261030.log"
    text = path.read_text()
    assert marker in text and " failed" not in text and "ERROR" not in text
    checks[name] = dict(path=str(path), sha256=first.sha(path))
proof = dict(
    prepared_at_jst=first.now(),
    previous_version=7,
    next_version=8,
    repair="Select CPU scalar transport by the group's device backend configuration",
    dependency_repair=rule,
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
first.execution.record(
    {"execution.recovery_events.gradient_scalar_20261030": proof}, status="failed"
)
message = (
    f"{first.now()} 学習v7は全rankのlayer_scalar配置と初期評価を通過後、初回のgradient clippingで"
    "CPU scalarをCPU backendのない通信groupへ渡して終了。group名ではなくデバイス別backendを"
    "参照し、必要な場合だけscalarをCUDAへ移す。実際のshard groupでSUM/MAXを起動時検証する。"
    f"関連{proof['passed_tests']}件・check-exp・strict validation通過。1 epoch/128更新/教師/モデル/"
    "勾配normとclippingの計算・閾値・parameter CPU offloadは維持。"
    " [修復証拠](artifacts/gradient_clip_repair_20261030/prepared.json)"
)
for name, heading in (("SESSION_NOTES.md", "コマンドログ"), ("result.md", "実行証拠")):
    path = first.EXP / name
    path.write_text(
        path.read_text().replace(f"## {heading}\n\n", f"## {heading}\n\n- " + message + "\n\n", 1)
    )
print(message)
