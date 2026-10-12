"""Reproduce dependency behavior and JUnit decisions using saved public evidence."""

import ast
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
OUT = EXP / "artifacts/remaining_failure_analysis_v5"
details = json.loads((OUT / "details.json").read_text())
source = (EXP / "artifacts/repair_inputs/verification.py").read_text()
tree = ast.parse(source)
functions = {
    "_extract_test_functions_from_patch",
    "_node_matches_requirement",
    "_validate_junit_xml",
}
ns = {"re": re}
exec(
    compile(
        ast.Module(
            body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in functions],
            type_ignores=[],
        ),
        "<official_verifier>",
        "exec",
    ),
    ns,
)
report = {"python": sys.version, "junit": {}, "certificates": []}
for entry in details:
    id = entry["instance_id"]
    junit = entry["junit"]
    report["junit"][id] = {
        "case_count": sum(len(j["cases"]) for j in junit),
        "failure_names": [
            c["name"] for j in junit for c in j["cases"] if c["status"] in {"failure", "error"}
        ],
        "skips": [
            {k: c[k] for k in ("name", "message", "text")}
            for j in junit
            for c in j["cases"]
            if c["status"] == "skipped"
        ],
    }
    if id == "rich_3486":
        data = (EXP / junit[0]["file"]).read_text()
        original = ns["_validate_junit_xml"]
        module = ast.parse((OUT / "audit_source_v5.py").read_text())
        conditional = next(
            n
            for n in module.body
            if isinstance(n, ast.FunctionDef) and n.name == "conditional_skip_validation"
        )
        local = {
            "hashlib": hashlib,
            "sys": sys,
            "ET": __import__("xml.etree.ElementTree", fromlist=["ElementTree"]),
        }
        exec(
            compile(ast.Module(body=[conditional], type_ignores=[]), "<repair_validator>", "exec"),
            local,
        )
        # Import the pure extraction function without importing evaluator dependencies.
        import types

        verification = types.ModuleType("swegemma.harness.verification")
        verification._extract_test_functions_from_patch = ns["_extract_test_functions_from_patch"]
        sys.modules["swegemma.harness.verification"] = verification
        import yaml

        policy = yaml.safe_load((EXP / "config.yaml").read_text())["runtime"][
            "evaluation_environment"
        ]["conditional_skip"]
        patch = (OUT / id / "test.patch").read_text()
        report["junit"][id]["current_repaired_validation"] = local["conditional_skip_validation"](
            original, data, (), (), patch, policy
        )
        root = local["ET"].fromstring(data)
        name = policy["node"].split("::")[-1]
        for suite in root.findall(".//testsuite"):
            for case in list(suite):
                if case.tag == "testcase" and case.get("name") == name:
                    suite.remove(case)
                    suite.set("tests", str(int(suite.get("tests")) - 1))
                    suite.set("skipped", str(int(suite.get("skipped")) - 1))
        required = [r for r in ns["_extract_test_functions_from_patch"](patch) if r != name]
        report["junit"][id]["validation_without_inapplicable_case"] = original(
            local["ET"].tostring(root, encoding="unicode"), tuple(required), (), ""
        )
        assert report["junit"][id]["current_repaired_validation"][0] is False
        assert report["junit"][id]["validation_without_inapplicable_case"][0] is True
for entry in details:
    if entry["instance_id"] == "fastapi_14186":
        for j in entry["junit"]:
            xml = EXP / j["file"]
            report["junit"][entry["instance_id"]]["validator_result"] = ns["_validate_junit_xml"](
                xml.read_text(), (), (), (OUT / entry["instance_id"] / "test.patch").read_text()
            )

with tarfile.open(EXP / "artifacts/repair_inputs/requests_6757.tgz") as archive:
    certificate_bytes = {}
    for member in archive:
        if member.isfile() and (
            member.name.endswith((".pem", ".crt"))
            or "cert" in member.name
            and member.name.endswith(".py")
        ):
            data = archive.extractfile(member).read()
            if b"BEGIN CERTIFICATE" in data:
                with tempfile.NamedTemporaryFile() as file:
                    file.write(data)
                    file.flush()
                    result = subprocess.run(
                        [
                            "openssl",
                            "x509",
                            "-in",
                            file.name,
                            "-noout",
                            "-dates",
                            "-subject",
                            "-issuer",
                        ],
                        capture_output=True,
                        text=True,
                    )
                if result.returncode == 0:
                    certificate_bytes[member.name.removeprefix("./")] = data
                    report["certificates"].append(
                        {
                            "path": member.name,
                            "sha256": hashlib.sha256(data).hexdigest(),
                            "metadata": result.stdout,
                        }
                    )
    with tempfile.TemporaryDirectory() as temporary:
        ca = Path(temporary) / "ca.crt"
        client = Path(temporary) / "client.pem"
        ca.write_bytes(certificate_bytes["tests/certs/expired/ca/ca.crt"])
        client.write_bytes(certificate_bytes["tests/certs/mtls/client/client.pem"])
        verified = subprocess.run(
            ["openssl", "verify", "-CAfile", str(ca), str(client)],
            capture_output=True,
            text=True,
        )
        report["client_certificate_verification"] = {
            "exit_code": verified.returncode,
            "output": (verified.stdout + verified.stderr).replace(temporary, "<temporary>"),
        }
        assert verified.returncode != 0 and "certificate has expired" in verified.stderr
report_path = OUT / "local_probes.json"
report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
for id in ("fastapi_14186", "rich_3486"):
    print(id, json.dumps(report["junit"][id], ensure_ascii=False))
print("CERTIFICATES", json.dumps(report["certificates"], ensure_ascii=False))
for entry in details:
    if entry["instance_id"] in {"rich_3782", "rich_3296", "rich_3469"}:
        issues = [c for j in entry["junit"] for c in j["cases"] if c["status"] == "failure"]
        for c in issues[:2]:
            lines = [
                line[:220]
                for line in c["text"].splitlines()
                if "Syntax(" in line
                or "Markdown(" in line
                or "lexer=" in line
                or "code =" in line
                or "theme=" in line
            ]
            print(
                "RICH_FAILURE",
                json.dumps(
                    {
                        "id": entry["instance_id"],
                        "test": c["name"],
                        "message": c["message"][:850],
                        "source_lines": lines,
                    },
                    ensure_ascii=False,
                ),
            )
