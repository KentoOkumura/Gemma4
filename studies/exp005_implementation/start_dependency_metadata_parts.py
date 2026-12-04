"""Run the bounded metadata transport notebooks and verify their saved outputs."""

import json
import re
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from run_execution import ARTIFACTS, ENV, config, make, record, save  # noqa: E402

settings = config()
jobs = []
for kind in settings["experiment"]["notebooks"]:
    if not kind.startswith("metadata_"):
        continue
    make("prepare-kaggle-notebooks", "EXTRA_ARGS=--notebook " + kind + " --no-src --run-on-push")
    package = experiment / "kaggle" / kind
    metadata = json.loads((package / "kernel-metadata.json").read_text())
    assert metadata["is_private"] and not metadata["enable_gpu"] and not metadata["enable_tpu"]
    assert not metadata["enable_internet"] and not metadata.get("machine_shape")
    assert not metadata["dataset_sources"] and not metadata["model_sources"]
    assert (package / metadata["code_file"]).stat().st_size < 1_000_000
    print(json.dumps({"metadata_pre_push_resource": metadata}), flush=True)
    notes = experiment / "SESSION_NOTES.md"
    entry = ("\n- メタデータ保存用 `" + kind + "` のpush前確認: private、CPU、GPU/TPU無効、internet無効、"
             "モデルとDatasetの接続なし、固定Docker、生成Notebookは1MB未満。GPU quota消費なし。\n")
    notes.write_text(notes.read_text().replace("## 次のアクション", entry + "\n## 次のアクション", 1))
    result = make("push-kaggle-notebook", "NOTEBOOK=" + kind)
    match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
    if not match:
        raise RuntimeError("Kaggle did not confirm metadata transport version")
    job = {"kind": kind, "kernel": metadata["id"], "version": int(match.group(1)), "metadata": metadata}
    jobs.append(job)
    save(ARTIFACTS / "kaggle_metadata" / "metadata_transport_jobs.json", jobs)
    record({"execution.dependency_metadata_transport.jobs": jobs})
for job in jobs:
    receipt = ARTIFACTS / "kaggle_metadata" / job["kind"]
    subprocess.run(["uv", "run", "kaggle", "kernels", "pull", job["kernel"], "-p", str(receipt), "-m"],
                   cwd=root, env=ENV, check=True)
    remote = json.loads((receipt / "kernel-metadata.json").read_text())
    for key in ("enable_gpu", "enable_internet", "docker_image", "dataset_sources", "kernel_sources"):
        assert remote[key] == job["metadata"][key], key
    log = ARTIFACTS / ("kaggle_" + job["kind"] + ".log")
    with log.open("w") as stream:
        subprocess.run(["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]],
                       cwd=root, env=ENV, stdout=stream, stderr=subprocess.STDOUT, check=True)
    text = log.read_text()
    if '"metadata_transport_finished": true' not in text or "PapermillExecutionError" in text:
        raise RuntimeError("Metadata transport failed: " + str(log))
    print(json.dumps({"metadata_transport_verified": job["kind"], "version": job["version"]}), flush=True)
record({"execution.dependency_metadata_transport.state": "outputs_verified"})
print(json.dumps({"metadata_transport_all_verified": True}), flush=True)
