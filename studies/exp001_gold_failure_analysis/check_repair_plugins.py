"""CPU smoke for the exact private pytest plugins, not a performance evaluation."""

import argparse
import json
import os
import runpy
import subprocess
import sys
import tempfile
from pathlib import Path

import httpx
import orjson
import pydantic
import ujson
import yaml
from pygments import lex
from pygments.lexers import PythonLexer
from pygments.token import Token

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("--profile", required=True)
args = parser.parse_args()
config = yaml.safe_load((ROOT / "experiments/exp001_budget_fit_baseline/config.yaml").read_text())
runtime = runpy.run_path(
    str(ROOT / "experiments/exp001_budget_fit_baseline/exp001_budget_fit_baseline_inference.py"),
    run_name="smoke",
)
settings = runtime["dependency_profile_settings"](config)[args.profile]
if args.profile == "rich_218":
    tokens = list(lex("import this", PythonLexer()))
    assert (Token.Text, " ") in tokens
assert orjson.loads(orjson.dumps({"item_id": "Foo"})) == ujson.loads(
    ujson.dumps({"item_id": "Foo"})
)
if args.profile != "requests":
    assert httpx.Client().headers["accept-encoding"] == "gzip, deflate"
if args.profile == "pydantic_v1":
    assert pydantic.__version__.startswith("1.")
else:
    assert pydantic.__version__.startswith("2.")
print(
    json.dumps(
        {
            "profile": args.profile,
            "pydantic": pydantic.__version__,
            "accept_encoding": httpx.Client().headers["accept-encoding"],
        }
    ),
    flush=True,
)
with tempfile.TemporaryDirectory() as directory:
    path = Path(directory)
    (path / "test_environment.py").write_text("def test_environment():\n    assert True\n")
    env = dict(os.environ, PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    plugins = [arg for plugin in settings["plugins"] for arg in ("-p", plugin)]
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "test_environment.py", *plugins, "-q"],
        cwd=path,
        env=env,
        text=True,
    )
    raise SystemExit(completed.returncode)
