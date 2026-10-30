"""Build the notebook and inspect its four-file ZIP without running inference."""

import json
import runpy
from pathlib import Path

import jupytext
import yaml


def main():
    experiment = Path(__file__).resolve().parent
    config = yaml.safe_load((experiment / "config.yaml").read_text())
    name = config["experiment"]["name"]
    source = experiment / f"{name}_inference.py"
    helpers = runpy.run_path(str(source), run_name="prepare_budget_aware")
    helpers["validate_fixed_inputs"](config, experiment)
    helpers["validate_baseline_contract"](config, experiment)
    notebook = jupytext.read(source)
    notebook.metadata.setdefault(
        "kernelspec",
        {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        },
    )
    jupytext.write(notebook, source.with_suffix(".ipynb"))
    output = experiment / "artifacts/local_validation"
    directory, archive = helpers["package_agent"](config, output)
    report = {
        "official_compile_executed": False,
        "model_inference_executed": False,
        "agent_file_sha256": {
            name: helpers["sha256_file"](directory / name)
            for name in config["reference"]["file_sha256"]
        },
        "submission_sha256": helpers["sha256_file"](archive),
        "repair_source_sha256": helpers["evaluation_source_sha"](),
        "source_sha256": helpers["sha256_file"](source),
        "config_sha256": helpers["sha256_file"](experiment / "config.yaml"),
    }
    helpers["atomic_json"](output / "report.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
