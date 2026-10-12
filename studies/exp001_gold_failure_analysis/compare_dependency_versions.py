"""Compare saved test expectations with isolated dependency behavior, without GPU use."""

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "experiments/exp001_budget_fit_baseline/artifacts/remaining_failure_analysis_v5"
script = Path(__file__).with_name("probe_package_behavior.py")
results = []
profiles = [
    {"Pygments": v}
    for v in ("2.13.0", "2.14.0", "2.15.1", "2.16.1", "2.17.2", "2.18.0", "2.19.2", "2.20.0")
]
profiles += [{"httpx": "0.28.1"}, {"httpx": "0.28.1", "brotlicffi": "1.2.0.2"}]
for profile in profiles:
    command = ["uv", "run", "--isolated", "--no-project", "--python", "3.12"]
    for package, version in profile.items():
        command += ["--with", f"{package}=={version}"]
    command += ["python", str(script)]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
    value = json.loads(result.stdout)
    results.append(value)
    summary = {
        key: value[key]
        for key in ("python", "Pygments", "httpx", "accept_encoding", "guessed_language")
        if key in value
    }
    if "colors" in value:
        summary["namespace_color"] = value["colors"]["monokai"]["Token.Keyword.Namespace"]
        summary["python_tokenization"] = value["python_tokenization"]
    print(json.dumps(summary), flush=True)
(OUT / "dependency_version_probes.json").write_text(json.dumps(results, indent=2) + "\n")
