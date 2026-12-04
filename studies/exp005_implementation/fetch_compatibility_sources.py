"""Fetch only fixed-revision dependency files and package metadata for diagnosis."""

import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path("studies/exp005_implementation/compatibility_sources")
ROOT.mkdir(exist_ok=True)
SOURCES = {
    "sphinx_pyproject.toml": "https://raw.githubusercontent.com/tox-dev/sphinx-autodoc-typehints/c8be42f9036fd87219fbd56d00689cd372f2465a/pyproject.toml",
    "sphinx_conftest.py": "https://raw.githubusercontent.com/tox-dev/sphinx-autodoc-typehints/c8be42f9036fd87219fbd56d00689cd372f2465a/tests/conftest.py",
    "sphinx_test.py": "https://raw.githubusercontent.com/tox-dev/sphinx-autodoc-typehints/c8be42f9036fd87219fbd56d00689cd372f2465a/tests/test_sphinx_autodoc_typehints.py",
    "qiskit_requirements-dev.txt": "https://raw.githubusercontent.com/Qiskit/qiskit-terra/3accb1bbbd11d3af1e92893f68493fc9fb3c5717/requirements-dev.txt",
    "qiskit_setup.py": "https://raw.githubusercontent.com/Qiskit/qiskit-terra/3accb1bbbd11d3af1e92893f68493fc9fb3c5717/setup.py",
    "pytest_8.4.2.json": "https://pypi.org/pypi/pytest/8.4.2/json",
    "numpy_1.26.4.json": "https://pypi.org/pypi/numpy/1.26.4/json",
}
proof = {}
for name, url in SOURCES.items():
    if (ROOT / name).is_file():
        content = (ROOT / name).read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=30) as response:
            content = response.read(500_001)
    if len(content) > 500_000:
        raise ValueError("Unexpectedly large diagnostic source")
    (ROOT / name).write_bytes(content)
    proof[name] = {"url": url, "sha256": hashlib.sha256(content).hexdigest()}
    print(name, len(content), proof[name]["sha256"])
(ROOT / "sources.json").write_text(json.dumps(proof, indent=2) + "\n")
