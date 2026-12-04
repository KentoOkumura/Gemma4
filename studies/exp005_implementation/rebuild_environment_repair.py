"""Regenerate changed consumers and record the next installer SHA; never launch."""

import hashlib
import re

import jupytext
from build_experiment import DIRECTORY, build_data, build_dependencies, build_inference


if __name__ == "__main__":
    config = DIRECTORY / "config.yaml"
    before = config.read_text()
    fingerprint = hashlib.sha256(b"\n".join(
        (DIRECTORY / name).read_bytes()
        for name in ("prepare_external_dependencies.py", "environment.py")
    )).hexdigest()
    key = "  dependency_preparation_next_source_sha256: "
    if key in before:
        after = re.sub(r"^" + key + r".*$", key + fingerprint, before, flags=re.M)
    else:
        after = re.sub(
            r"^(  dependency_preparation_source_sha256: .*)$",
            lambda m: m[1] + "\n" + key + fingerprint, before, flags=re.M,
        )
    config.write_text(after)
    build_dependencies()
    build_data()
    build_inference()
    for kind in ("dependencies", "data", "inference"):
        source = DIRECTORY / f"{DIRECTORY.name}_{kind}.py"
        notebook = jupytext.read(source)
        jupytext.write(notebook, source.with_suffix(".ipynb"))
        assert jupytext.writes(jupytext.read(source.with_suffix(".ipynb")), fmt="py:percent") == (
            jupytext.writes(notebook, fmt="py:percent")
        )
        print(kind, hashlib.sha256(source.read_bytes()).hexdigest())
    assert config.read_text() == after
