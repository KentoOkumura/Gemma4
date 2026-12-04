# %% [markdown]
# # exp005 immutable source metadata part 3
# Copy one verified transport part to a Kaggle output.

# %%
import hashlib
import json
import shutil
from pathlib import Path

import yaml

if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Metadata transport runs on Kaggle CPU")
    config = yaml.safe_load(Path("config.yaml").read_text())
    part = config["external_data"]["dependency_metadata_transport"]["parts"][2]
    source = Path("artifacts/dependency_metadata_transport") / part["name"]
    destination = Path("artifacts") / part["name"]
    assert hashlib.sha256(source.read_bytes()).hexdigest() == part["sha256"]
    shutil.copy2(source, destination)
    print(json.dumps({"metadata_transport_finished": True, "part": part}), flush=True)
