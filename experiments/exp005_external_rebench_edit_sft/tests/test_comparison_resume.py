"""Saved comparison results survive verification; changed contracts cannot resume."""

import copy
import importlib
import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture(params=["comparison_preservation", EXP.name + "_comparison_saved_v1"])
def preservation(request, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    return importlib.import_module(request.param)


@pytest.fixture(params=["comparison_resume", EXP.name + "_inference"])
def sample(request, tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    resume = importlib.import_module(request.param)
    root = tmp_path / "original"
    root.mkdir()
    contract = dict(
        source_sha256="old",
        public_ids=["public"],
        confirm_ids=["external"],
        config=dict(
            experiment=dict(notebooks=["inference"]),
            comparison=dict(variants=["base", "adapter"]),
            seed=1,
        ),
        model_files={"weights": "fixed"},
    )

    def write(name, value):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    write("comparison_manifest.json", contract)
    # Environment checks have the same filename but are not model evaluations.
    for mode in ("empty", "gold"):
        write(
            f"tasks/public/{mode}/attempt_001/result.json",
            dict(instance_id="public", mode=mode, state="finished"),
        )
    for name, mode in (("public", "agent"), ("external", "external")):
        folder = f"repeat_01/base/tasks/{name}/{mode}/attempt_001"
        write(folder + "/started.json", dict(instance_id=name))
        write(
            folder + "/result.json",
            dict(instance_id=name, repo=name, resolved=True, state="finished"),
        )
        write(folder + "/trace.json", dict(trace=name))
    sealed = {
        str(path.relative_to(root)): resume.comparison_file_digest(path)
        for path in root.rglob("*")
        if path.is_file()
    }
    write("comparison_sha256.json", sealed)
    write("paired_results.json", [dict(partial=True)])
    (root / "vllm.log").write_text("saved log")
    files = {
        str(path.relative_to(root)): dict(sha256=resume.comparison_file_digest(path))
        for path in root.rglob("*")
        if path.is_file()
    }
    plan = dict(
        files=files,
        sealed_files=len(sealed),
        checksum_sha256=files["comparison_sha256.json"]["sha256"],
        manifest_sha256=files["comparison_manifest.json"]["sha256"],
        source_sha256="old",
        source_kernel="owner/inference",
        source_version=1,
        expected_records={"base/public": 1, "base/external": 1},
        maximum_file_bytes=100000,
        download_workers=2,
    )
    catalog = {name: "https://storage.googleapis.com/" + name for name in files}

    class Response:
        status_code = 200

        def __init__(self, url):
            self.path = root / urlsplit(url).path.lstrip("/")

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def iter_content(self, size):
            yield self.path.read_bytes()

    monkeypatch.setattr("requests.get", lambda url, **kwargs: Response(url))
    return root, contract, plan, catalog, resume


@pytest.mark.parametrize("host", ["storage.googleapis.com", "www.kaggleusercontent.com"])
def test_all_files_preserved_and_completed_records_reused(preservation, sample, tmp_path, host):
    root, old, plan, catalog, resume = sample
    catalog = {name: f"https://{host}/{name}" for name in catalog}
    saved = tmp_path / "saved"
    proof = preservation.preserve_comparison(saved, plan, catalog)
    assert proof["source_files_verified"] == len(plan["files"])
    assert proof["sealed_files_verified"] == plan["sealed_files"]
    assert proof["records"] == {"base/public": ["public"], "base/external": ["external"]}
    assert len(proof["result_sha256"]) == 4
    assert (saved / "original_comparison_sha256.json").read_bytes() == (
        root / "comparison_sha256.json"
    ).read_bytes()
    assert "paired_results.json" in json.loads(
        (saved / "comparison/comparison_sha256.json").read_text()
    )
    current = copy.deepcopy(old)
    current["source_sha256"] = "new"
    current["config"]["experiment"]["notebooks"].append("comparison_saved_v1")
    current["config"]["comparison"]["resume_input"] = {"operational": True}
    policy = dict(
        input_dirs=[str(saved)],
        verification_sha256=resume.comparison_file_digest(saved / "verification.json"),
        source_kernel=plan["source_kernel"],
        source_version=1,
        previous_source_sha256="old",
        resumed_source_sha256="new",
        previous_manifest_sha256=plan["manifest_sha256"],
        preservation_kind="comparison_saved_v1",
        expected_records=plan["expected_records"],
        remaining_tasks=2,
    )

    notes = []

    class Verification:
        sha = staticmethod(resume.comparison_file_digest)

        def check(self, path, expected):
            if self.sha(path) != expected:
                raise ValueError("hash mismatch")

        def note(self, *args, **kwargs):
            notes.append((args, kwargs))

    output = tmp_path / "resumed"
    resumed = resume.initialize_preserved_comparison(output, current, policy, Verification())
    assert resumed == proof["records"]
    for name, expected in proof["result_sha256"].items():
        assert resume.comparison_file_digest(output / name) == expected
    assert not (output / "agent_base").exists()
    lineage = json.loads((output / "resume_lineage.json").read_text())
    inherited = lineage["inherited_result_sha256"]
    assert len(inherited) == 2 and all(name.startswith("repeat_") for name in inherited)
    assert notes[-1][0] == ("comparison_resumed",)
    assert notes[-1][1]["inherited_results"] == 2
    assert lineage["previous_contract"] == old
    assert json.loads((output / "comparison_manifest.json").read_text()) == current
    corrupt = next((saved / "comparison").glob("repeat_*/**/trace.json"))
    corrupt.write_text("corrupted")
    with pytest.raises(ValueError):
        resume.initialize_preserved_comparison(tmp_path / "bad", current, policy, Verification())


def test_original_hash_mismatch_blocks_preservation(preservation, sample, tmp_path):
    root, _, plan, catalog, _ = sample
    next(root.glob("repeat_*/**/result.json")).write_text("changed")
    with pytest.raises(ValueError, match="checksum mismatch"):
        preservation.preserve_comparison(tmp_path / "saved", plan, catalog)


def test_non_kaggle_host_is_rejected(preservation, sample, tmp_path):
    _, _, plan, catalog, _ = sample
    catalog = {name: "https://example.org/" + name for name in catalog}
    with pytest.raises(ValueError, match="unexpected_output_download_host"):
        preservation.preserve_comparison(tmp_path / "saved", plan, catalog)


@pytest.mark.parametrize("mutation", ["source", "seed", "model", "denominator", "variant"])
def test_source_migration_cannot_hide_comparison_changes(sample, mutation):
    _, old, _, _, resume = sample
    current = copy.deepcopy(old)
    current["source_sha256"] = "new"
    policy = dict(
        previous_source_sha256="old",
        resumed_source_sha256="new",
        preservation_kind="comparison_saved_v1",
    )
    if mutation == "source":
        current["source_sha256"] = "unknown"
    elif mutation == "seed":
        current["config"]["seed"] = 2
    elif mutation == "model":
        current["model_files"]["weights"] = "different"
    elif mutation == "denominator":
        current["public_ids"] = []
    else:
        current["config"]["comparison"]["variants"] = ["base"]
    with pytest.raises(ValueError):
        resume.comparison_contract_migration(old, current, policy)


def test_path_escape_and_interrupted_result_rejected(sample, tmp_path):
    root, contract, _, _, resume = sample
    with pytest.raises(ValueError):
        resume.comparison_safe_file(root, "../escape")
    next(root.glob("repeat_*/**/result.json")).unlink()
    with pytest.raises(ValueError, match="interrupted"):
        resume.comparison_saved_records(root, contract)
