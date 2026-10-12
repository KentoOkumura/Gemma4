"""Apply the approved fixes to the public CPU evaluation environment contract."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
path = EXP / "config.yaml"
config = yaml.safe_load(path.read_text())
repair = config["runtime"]["evaluation_environment"]
repair["revision"] = "repaired_v2"
http_requirements = [
    "pytest-httpbin==2.1.0",
    "httpbin==0.10.2",
    "trustme==1.2.1",
    "PySocks==1.7.1",
    "flask==2.2.5",
    "werkzeug==2.3.8",
    "flasgger==0.9.7.1",
]
repair["requirements"] = [r for r in repair["requirements"] if r not in http_requirements]
for requirement in ("ujson==5.10.0", "orjson==3.11.3"):
    if requirement not in repair["requirements"]:
        repair["requirements"].append(requirement)
repair["plugins"] = [p for p in repair["plugins"] if p != "pytest_httpbin.plugin"]
repair["dependency_profiles"] = {
    "default": {},
    "requests": {"add_requirements": http_requirements, "add_plugins": ["pytest_httpbin.plugin"]},
    "rich_modern": {"replace_requirements": {"pygments": "Pygments==2.20.0"}},
    "pydantic_v1": {
        "replace_requirements": {"pydantic": "pydantic==1.10.24"},
        "exclude_requirements": ["sqlmodel"],
    },
}
repair["repository_dependency_profiles"] = {"psf/requests": "requests"}
repair["task_dependency_profiles"] = {
    **{
        id: "rich_modern"
        for id in ("rich_4070", "rich_4079", "rich_3942", "rich_3782", "rich_3296", "rich_3469")
    },
    "fastapi_14186": "pydantic_v1",
}
repair["certificate_repair"] = {
    "task_ids": ["requests_6757"],
    "target": "tests/certs/mtls/client/client.pem",
    "source_file": "requests_client_certificate.pem",
    "original_sha256": "2e0bf05552ca5d2c1b5acaefa835ba5337cb1a2285f1cb232b423f8c4133ab7d",
    "replacement_sha256": None,
    "valid_from": "2026-10-09T00:00:00+00:00",
    "valid_until": "2028-10-10T00:00:00+00:00",
}
repair["audit_dir"] = repair["audit_sha256"] = None
path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
print("Configured four isolated test dependency sets and pinned client certificate repair")
