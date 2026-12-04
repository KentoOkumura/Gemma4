# %% [markdown]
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
