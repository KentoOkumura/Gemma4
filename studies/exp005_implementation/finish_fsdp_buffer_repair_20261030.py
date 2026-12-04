"""Record checked v6 failure repair for the existing guarded retry controller."""

import json
import re

import run_training_20261030 as first

out = first.ART / "fsdp_buffer_repair_20261030"
before = first.yaml.safe_load((out / "before_config.yaml").read_text())
config = first.execution.config()
rule = config["training"]["dependency_repairs"]["axolotl_fsdp2_buffers"]
expected = json.loads(json.dumps(before))
expected["training"]["dependency_repairs"]["axolotl_fsdp2_buffers"] = rule
assert config == expected, "Only the pinned buffer repair may change"
checks = {}
for name, marker in (("test-exp", " passed"), ("check-exp", "files already formatted"),
                     ("validate-exp", "experiment validation passed (strict)")):
    path = first.ART / f"fsdp_buffer_repair_{name}_20261030.log"
    text = path.read_text()
    assert marker in text and " failed" not in text and "ERROR" not in text
    checks[name] = dict(path=str(path), sha256=first.sha(path))
proof = dict(prepared_at_jst=first.now(), previous_version=6, next_version=7,
             repair="Keep persistent buffers on the broadcast GPU; retain CPU parameter offload",
             dependency_repair=rule, source_review=first.load(out / "source_review.json"),
             config_sha256=first.sha(first.EXP / "config.yaml"), source_sha256=first.sha(first.SOURCE),
             notebook_sha256=first.sha(first.SOURCE.with_suffix(".ipynb")), checks=checks,
             passed_tests=int(re.search(r"(\d+) passed", first.Path(checks["test-exp"]["path"]).read_text())[1]),
             training_conditions_unchanged=True, gpu_training_after_repair_unverified=True)
first.execution.save(out / "prepared.json", proof)
first.execution.record({"execution.recovery_events.fsdp_buffer_20261030": proof}, status="failed")
message = (f"{first.now()} 学習v6は最初のforwardでCPU上のlayer_scalarとGPU上のhidden_statesが混在し終了。"
           "固定Axolotlのstate復元後にbufferまでCPU退避する分岐を修正し、parameterだけをCPU退避する。"
           f"関連{proof['passed_tests']}件・check-exp・strict validation通過。1 epoch/教師/モデル/学習条件は維持。"
           " [修復証拠](artifacts/fsdp_buffer_repair_20261030/prepared.json)")
for name, heading in (("SESSION_NOTES.md", "コマンドログ"), ("result.md", "実行証拠")):
    path = first.EXP / name
    path.write_text(path.read_text().replace(f"## {heading}\n\n", f"## {heading}\n\n- " + message + "\n\n", 1))
print(message)
