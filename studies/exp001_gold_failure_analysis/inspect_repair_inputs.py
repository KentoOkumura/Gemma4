"""Read selected public snapshot dependency declarations without executing them."""

import json
import tarfile
import zipfile
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "experiments/exp001_budget_fit_baseline/artifacts/repair_inputs"
OUT.mkdir(parents=True, exist_ok=True)
api = KaggleApi()
api.authenticate()
for name in ("httpx_3672", "requests_7505", "requests_6757", "rich_3064", "fastapi_15763"):
    file = f"snapshots/{name}.tgz"
    api.competition_download_file("gemma-4-developer-agent", file, path=str(OUT), quiet=True)
    path = OUT / f"{name}.tgz"
    if not path.exists():
        path = OUT / file
    if not path.exists() and (OUT / f"{name}.tgz.zip").exists():
        with zipfile.ZipFile(OUT / f"{name}.tgz.zip") as archive:
            with archive.open(file if file in archive.namelist() else f"{name}.tgz") as source:
                path.write_bytes(source.read())
    with tarfile.open(path) as archive:
        content = {}
        for member in archive:
            relative = member.name.removeprefix("./")
            if (
                relative
                in (
                    "pyproject.toml",
                    "setup.cfg",
                    "setup.py",
                    "requirements-dev.txt",
                    "requirements.txt",
                    "tests/conftest.py",
                )
                or relative.endswith("/pyproject.toml")
                and relative.count("/") == 1
            ):
                if member.isfile():
                    content[relative] = archive.extractfile(member).read().decode()
        content["source_packages"] = [
            m.name
            for m in archive.getmembers()
            if m.isfile() and m.name.endswith("__init__.py") and m.name.count("/") <= 3
        ][:25]
    (OUT / f"{name}.json").write_text(json.dumps(content, indent=2))
    print(name, json.dumps(content, ensure_ascii=False)[:16000], flush=True)

with zipfile.ZipFile(ROOT / "data/external/wheelhouse/swegemma-0.2.10-py3-none-any.whl") as wheel:
    for file in (
        "swegemma/sandbox/subprocess.py",
        "swegemma/harness/container_setup.py",
        "swegemma/harness/verification.py",
        "swegemma/deduplication.py",
    ):
        (OUT / Path(file).name).write_bytes(wheel.read(file))
