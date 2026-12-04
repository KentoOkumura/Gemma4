"""Check every repaired file is published, without downloading teacher bodies."""

import run_corpus_repair_20261102 as run
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

job = run.load(run.STATE)
assert job["phase"] == "verified" and job["version"] == 2
manifest = run.load(run.ART / "output/artifacts/training_corpus/input_manifest.json")
expected = {"artifacts/training_corpus/" + name for name in manifest["files"]}
expected.update(
    {"artifacts/training_corpus/input_manifest.json", "artifacts/corpus_repair_verification.json"}
)
api = run.KaggleApi()
api.authenticate()
names, token, pages = set(), None, 0
with api.build_kaggle_client() as client:
    while True:
        request = ApiListKernelSessionOutputRequest()
        request.user_name, request.kernel_slug = job["kernel"].split("/")
        request.version_label, request.page_size, request.page_token = "v2", 200, token
        result = run.read_with_deadline(
            lambda req=request: client.kernels.kernels_api_client.list_kernel_session_output(req),
            60,
        )
        names.update(item.file_name for item in result.files or [])
        pages += 1
        token = result.next_page_token
        if not token:
            break
        assert pages < 10, "Unexpected output pagination"
assert expected <= names, f"Missing published output: {sorted(expected - names)}"
proof = {
    "at_jst": run.now(),
    "kernel": job["kernel"],
    "version": 2,
    "manifest_sha256": job["proof"]["manifest_sha256"],
    "all_manifest_files_and_receipt_published": True,
    "manifest_content_files": len(manifest["files"]),
    "expected_published_files": sorted(expected),
    "pages": pages,
    "teacher_bodies_downloaded": False,
}
run.save_json(run.ART / "publication.json", proof)
assessment = run.load(run.ART / "assessment.json")
assessment["publication"] = proof
run.save_json(run.ART / "assessment.json", assessment)
run.execution.record({"repairs.corpus_rebuild_20261102": assessment}, status="debug_completed")
print(f"All {len(expected)} expected files published, including manifest and verification receipt")
