import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2] / "experiments/exp001_budget_fit_baseline/artifacts"
details = json.loads((root / "gold_failure_details_v2.json").read_text())
reproduction = json.loads((root / "gold_failure_dependency_reproduction.json").read_text())
manifest = json.loads((root / "kaggle_v2/artifacts/manifest.json").read_text())["contract"]
requests_import_ids = {"requests_7205", "requests_7309", "requests_7427", "requests_7315"}
rows = []
for item in details:
    id = item["id"]
    errors = item["junit_issues"]
    text = "\n".join(e["text"] for e in errors)
    if item["collection_error"]:
        saved = json.loads((root / "kaggle_v2/artifacts" / item["result_path"]).read_text())
        first_error = re.search(r"^E\s+(.+)", saved["test_output"], re.MULTILINE).group(1)
        if "No module named 'inline_snapshot'" in first_error:
            cause = "missing_inline_snapshot"
        elif "No module named 'dirty_equals'" in first_error:
            cause = "missing_dirty_equals"
        elif id == "httpx_3672" and "has no attribute 'Stream'" in text:
            cause = "httpx_api_mismatch"
        else:
            raise ValueError(id)
    elif id in requests_import_ids:
        cause = "requests_src_import_mismatch"
    elif id.startswith("requests_") and "recursive dependency involving fixture" in text:
        cause = "missing_httpbin_fixture_provider"
    elif id.startswith("fastapi_") and "async def functions are not natively supported" in text:
        cause = "async_pytest_plugin_disabled"
    elif id == "rich_3486":
        assert any(
            e["kind"] == "skipped" and e["name"] == "test_traceback_finely_grained_missing"
            for e in errors
        )
        cause = "required_test_skipped_for_python_version"
    elif id in {"rich_3130", "rich_3782", "rich_3296", "rich_3469", "rich_3064"}:
        cause = "pygments_style_or_lexer_mismatch"
    else:
        raise ValueError(id)
    secondary = []
    if "CERTIFICATE_EXPIRED" in text:
        secondary.append("expired_test_tls_certificate")
    rows.append(
        {
            "instance_id": id,
            "cause": cause,
            "result_path": "artifacts/kaggle_v2/artifacts/" + item["result_path"],
            "result_sha256": item["result_sha256"],
            "failed_test_names": [e["name"] for e in errors if e["kind"] in {"failure", "error"}],
            "direct_site_package_trace": "/usr/local/lib/python3.12/dist-packages/requests/"
            in text,
            "secondary_findings": secondary,
        }
    )
counts = dict(sorted(Counter(r["cause"] for r in rows).items()))
assert len(rows) == 55 and sum(counts.values()) == 55
assert all(
    reproduction[k]["matches_saved_failure"]
    for k in [
        "netrc_empty_default",
        "content_type_no_equals",
        "leading_slashes",
        "proxy_domain_boundary",
        "emacs_whitespace_color",
        "monokai_keyword_color",
        "python_lexer_guess",
    ]
)
report = {
    "checked_at": datetime.now(UTC).isoformat(),
    "kernel_version": 2,
    "scope": (
        "Saved results and pinned harness source, plus isolated dependency reproduction. "
        "No repaired task replay or changed performance score."
    ),
    "failure_count": 55,
    "all_gold_patch_contents_matched_public_tasks": True,
    "cause_counts": counts,
    "tasks": rows,
    "dependency_reproduction": reproduction,
    "evidence_sha256": {
        name: hashlib.sha256((root / name).read_bytes()).hexdigest()
        for name in ["gold_failure_details_v2.json", "gold_failure_dependency_reproduction.json"]
    },
    "harness_wheel_sha256": manifest["wheelhouse"]["files"]["swegemma-0.2.10-py3-none-any.whl"],
    "remaining_checks": [
        (
            "Replay each affected task after environment repair; "
            "resolving the first error may reveal additional errors."
        ),
        (
            "Verify runtime import paths for src-layout modules; site-package traces are "
            "explicit for requests_7309/7427/6757 and inferred for other tasks from "
            "harness source and unchanged behavior."
        ),
        "Verify historical httpx/ahttpx package names before applying a source path repair.",
        (
            "Re-evaluate gold/empty with repaired environment before replacing "
            "the fixed 71-task diagnostic set."
        ),
        (
            "Generation tools use the same environment; rescoring saved patches alone "
            "cannot measure effects of repaired generation."
        ),
    ],
}
(root / "gold_failure_causes_v2.json").write_text(
    json.dumps(report, indent=2, ensure_ascii=False) + "\n"
)
print(json.dumps({"failure_count": 55, "cause_counts": counts}, indent=2))
