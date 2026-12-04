"""Inspect bounded preserved source archives without extracting or executing them."""

import hashlib
import io
import json
import tarfile
import time
import tomllib
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name, parse_wheel_filename

ART = Path("experiments/exp005_external_rebench_edit_sft/artifacts")
plan = json.loads((ART / "dependency_consolidation_plan.json").read_text())
receipts = json.loads((ART / "data_v3_failure_receipt_review_20261020.json").read_text())
issues = {
    row["instance_id"]: row for row in receipts["records"]
    if row["ready"] and row["current_outcome"] == "external_environment_install_failed"
}
api = KaggleApi()
api.authenticate()
records = []
with api.build_kaggle_client() as client:
    for issue, receipt in issues.items():
        part = next(part for part in plan["source_parts"] if part["kernel"] == receipt["kernel"])
        manifest_raw = Path(part["manifest_path"]).read_bytes()
        assert hashlib.sha256(manifest_raw).hexdigest() == part["manifest_sha256"]
        manifest = json.loads(manifest_raw)
        name = f"snapshots/{issue}.tar.gz"
        expected = manifest["files"][name]
        request = ApiDownloadKernelOutputRequest()
        request.owner_slug, request.kernel_slug = receipt["kernel"].split("/")
        request.version_number = receipt["version"]
        request.file_path = "artifacts/checkpoint/" + name
        response = client.kernels.kernels_api_client.download_kernel_output(request)
        chunks, size, oversized = [], 0, False
        try:
            for chunk in response.iter_content(chunk_size=65536):
                size += len(chunk)
                if size > 2_000_000:
                    oversized = True
                    break
                chunks.append(chunk)
        finally:
            response.close()
        row = {"instance_id": issue, "archive_bytes_read": size}
        if oversized:
            row["skipped"] = "source archive exceeds small diagnostic limit"
            records.append(row)
            continue
        raw = b"".join(chunks)
        assert hashlib.sha256(raw).hexdigest() == expected
        row["snapshot_sha256"] = expected
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            member = archive.getmember("pyproject.toml")
            assert member.isfile() and member.size < 1_000_000
            project_raw = archive.extractfile(member).read()
            project = tomllib.loads(project_raw.decode())
        target = ART / "data_v3_stopped_diagnostics_20261020" / issue / "pyproject.toml"
        target.write_bytes(project_raw)
        row["build_system"] = project.get("build-system")
        wheels = {}
        for name in receipt["wheel_names"]:
            package, version, _, _ = parse_wheel_filename(name)
            wheels.setdefault(package, []).append(str(version))
        row["requirements"] = []
        for value in project.get("build-system", {}).get("requires", []):
            req = Requirement(value)
            versions = wheels.get(canonicalize_name(req.name), [])
            row["requirements"].append({
                "requirement": value, "saved_versions": versions,
                "compatible_version_available": any(req.specifier.contains(v) for v in versions),
            })
        records.append(row)
        print(json.dumps(row), flush=True)
        time.sleep(0.4)
(ART / "data_v3_build_requirement_review_20261020.json").write_text(
    json.dumps({"at": datetime.now(UTC).isoformat(), "records": records}, indent=2) + "\n"
)
