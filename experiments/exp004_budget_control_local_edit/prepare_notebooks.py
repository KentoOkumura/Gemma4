"""Pin skill inputs and regenerate the control derivative and Jupytext notebooks."""

from __future__ import annotations

import hashlib
from pathlib import Path

import jupytext
import yaml


def prepare(exp):
    exp = Path(exp)
    path = exp / "config.yaml"
    config = yaml.safe_load(path.read_text())
    paths = ["skill/SKILL.md", "skill/scripts/control.py", "skill/assets/editor.py"]
    config["implementation_file_sha256"] = {
        name: hashlib.sha256((exp / name).read_bytes()).hexdigest() for name in paths
    }
    path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
    source = exp / f"{exp.name}_inference.py"
    text = source.read_text()
    control = exp / f"{exp.name}_control.py"
    frozen_control = config["comparison"].get("baseline_source_sha256")
    if frozen_control:
        if hashlib.sha256(control.read_bytes()).hexdigest() != frozen_control:
            raise ValueError("Executed control source changed")
    else:
        control.write_text(
            text.replace(
                'NOTEBOOK_VARIANT = "budget_control_local_edit"', 'NOTEBOOK_VARIANT = "budget_fit"'
            )
        )
    for script in (source, control):
        notebook = jupytext.read(script)
        notebook.metadata["kernelspec"] = {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        }
        jupytext.write(notebook, script.with_suffix(".ipynb"))
    print("Pinned skill files and synchronized both notebooks")


if __name__ == "__main__":
    prepare(Path(__file__).resolve().parent)
