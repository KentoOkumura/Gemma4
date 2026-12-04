"""Check paginated publication of many small files on the actual Kaggle image."""

import json
import re
import subprocess
import sys
from pathlib import Path

import jupytext

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from run_execution import ARTIFACTS, ENV, config, make, record, save, write_config  # noqa: E402

value = config()
kind = "files_audit"
value["runtime"]["output_file_publication_audit_count"] = 600
value["runtime"]["kaggle"][kind] = {
    "enable_gpu": False, "enable_internet": False, "machine_shape": None,
    "dataset_sources": [], "model_sources": [], "kernel_sources": [],
    "docker_image": value["runtime"]["kaggle"]["dependencies"]["docker_image"],
    "docker_image_pinning_type": "original", "include_experiment_sources": False,
    "bootstrap_files": ["config.yaml"],
}
if kind not in value["experiment"]["notebooks"]:
    value["experiment"]["notebooks"].append(kind)
source = experiment / f"{experiment.name}_{kind}.py"
source.write_text('''# %% [markdown]
# # Verify publication of many small checkpoint files
# This checks the output API, without dependency installation or model execution.

# %%
import json
from pathlib import Path

import yaml

if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Output audit runs on Kaggle CPU")
    config = yaml.safe_load(Path("config.yaml").read_text())
    count = config["runtime"]["output_file_publication_audit_count"]
    output = Path.cwd() / "artifacts/file_audit"
    output.mkdir(parents=True, exist_ok=True)
    for index in range(count):
        (output / f"file_{index:04d}.txt").write_text("audit")
    print(json.dumps({"output_file_audit_finished": True, "file_count": count}), flush=True)
''')
jupytext.write(jupytext.read(source), source.with_suffix(".ipynb"))
write_config(value)
make("prepare-kaggle-notebooks", "EXTRA_ARGS=--notebook files_audit --no-src --run-on-push")
metadata = json.loads((experiment / "kaggle/files_audit/kernel-metadata.json").read_text())
assert metadata["is_private"] and not metadata["enable_gpu"] and not metadata["enable_internet"]
notes = experiment / "SESSION_NOTES.md"
entry = "\n- 出力ファイル数の実機確認をpush: private、CPU、GPU/TPU無効、internet無効、固定Docker、入力なし。GPU quota消費なし。\n"
notes.write_text(notes.read_text().replace("## 次のアクション", entry + "\n## 次のアクション", 1))
response = make("push-kaggle-notebook", "NOTEBOOK=files_audit")
version = int(re.search(r"Kernel version (\d+) successfully pushed", response.stdout).group(1))
log = ARTIFACTS / "kaggle_output_file_audit.log"
with log.open("w") as stream:
    subprocess.run(["uv", "run", "kaggle", "kernels", "logs", "-f", metadata["id"]],
                   cwd=root, env=ENV, stdout=stream, stderr=subprocess.STDOUT, check=True)
assert '"output_file_audit_finished": true' in log.read_text()
from kaggle.api.kaggle_api_extended import ApiListKernelSessionOutputRequest, KaggleApi  # noqa: E402

api = KaggleApi()
api.authenticate()
names, token, pages = [], None, 0
with api.build_kaggle_client() as client:
    while True:
        request = ApiListKernelSessionOutputRequest()
        request.user_name, request.kernel_slug = metadata["id"].split("/")
        api._set_paging(request, 200, token)
        response = client.kernels.kernels_api_client.list_kernel_session_output(request)
        names.extend(item.file_name for item in response.files or [])
        pages += 1
        token = response.next_page_token
        if not token:
            break
published = len([name for name in names if name.startswith("artifacts/file_audit/")])
evidence = {"kernel": metadata["id"], "version": version,
            "expected_files": 600, "published_files": published, "pages": pages}
save(ARTIFACTS / "kaggle_metadata/output_file_audit.json", evidence)
record({"execution.output_file_publication_audit": evidence})
print(json.dumps(evidence), flush=True)
