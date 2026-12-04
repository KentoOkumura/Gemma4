"""Prepare worker003's fixed tokenizer transport; do not push any Notebook."""

# chain initializes the experiment module search path.
# ruff: noqa: I001
import argparse
import copy
import json
import shutil

import jupytext
import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_parallel_20261023 as chain
import build_experiment as build
from build_worker005_tokenizer_repair_20261023 import tokenizer_setup_once
from api_deadline import read_with_deadline
from corpus_parallel import parallel_config_digest
from data_pipeline import file_sha
from inspect_output_inventory import inspect

EXP, ART = chain.EXP, chain.ART
KIND = "data_worker_003"
REPORT = ART / "worker003_tokenizer_repair_20261023.json"
BACKUP = ART / "worker003_v3_before_tokenizer_repair_20261023"
FROZEN = EXP / "assets/corpus_worker003_config_20261023.yaml"


def other_files(config):
    result = {}
    for number in (1, 2, 4, 5):
        kind = f"data_worker_{number:03d}"
        for path in (
            EXP / f"{EXP.name}_{kind}.py",
            EXP / f"{EXP.name}_{kind}.ipynb",
            EXP / "kaggle" / kind / f"{EXP.name}_{kind}.ipynb",
            EXP / "kaggle" / kind / "kernel-metadata.json",
        ):
            result[str(path)] = file_sha(path)
        for item in config["runtime"]["kaggle"][kind].get("bootstrap_dependency_files", []):
            path = build.ROOT / item["source"]
            result[str(path)] = file_sha(path)
    return result


def prepare():
    assert not REPORT.exists() and not BACKUP.exists() and not FROZEN.exists()
    config = chain.repair.execution.config()
    current = json.loads(chain.STATE.read_text())
    old = current["jobs"][KIND]
    assert old["version"] == 3 and old["phase"] == "failed"
    source_path = EXP / f"{EXP.name}_{KIND}.py"
    sent = json.loads((ART / "input_verification_retries_20261023.json").read_text())
    assert file_sha(source_path) == sent["jobs"][KIND]["source_sha256"]
    original_source = source_path.read_text()
    remote = read_with_deadline(lambda: inspect(dict(old, kind=KIND)), 120)
    assert remote["matches_latest_version"] and remote["version_status"]["status"] == "ERROR"
    assert "ERRORED_MOUNTING_DATASET" in remote["version_status"]["failureMessage"]
    assert not remote["output_inventory"]["files"] and not remote["output_inventory"]["has_more"]
    registration_path = ART / "teacher_tokenizer_dataset_registration_20261023.json"
    registration = json.loads(registration_path.read_text())
    policy = config["runtime"]["kaggle"]["data_worker_005"]["tokenizer_input"]
    assert registration["dataset"] == policy["dataset"] and registration["version"] == 1
    assert registration["ready"] and registration["private"]
    assert registration["files"]["tokenizer_manifest.json"]["sha256"] == policy["manifest_sha256"]
    api = KaggleApi()
    api.authenticate()
    identifier = policy["dataset"]
    assert read_with_deadline(lambda: api.dataset_status(identifier), 120) == "ready"
    rows = read_with_deadline(
        lambda: api.dataset_list(mine=True, search=identifier.split("/")[1]), 120
    )
    dataset = next(row for row in rows if row and row.ref == identifier)
    assert dataset.is_private and dataset.current_version_number == 1
    listing = read_with_deadline(
        lambda: api.dataset_list_files(identifier + "/1", page_size=100), 120
    )
    assert not listing.next_page_token and not listing.error_message
    assert {row.name: row.total_bytes for row in listing.dataset_files if row} == {
        name: value["bytes"] for name, value in registration["files"].items()
    }
    manifest_path = ART / "tokenizer_input_20261023/tokenizer_manifest.json"
    assert file_sha(manifest_path) == policy["manifest_sha256"]
    manifest = json.loads(manifest_path.read_text())
    for relative, value in manifest["files"].items():
        path = manifest_path.parent / relative
        assert path.stat().st_size == value["bytes"] and file_sha(path) == value["sha256"]
    proof = {
        "at_jst": chain.now(),
        "authorization": "2026-10-23 user: 003を修正してください",
        "kind": KIND,
        "source_version": 3,
        "candidate_version": 4,
        "remote_before": remote,
        "dataset": identifier,
        "dataset_version": 1,
        "dataset_private": True,
        "dataset_ready": True,
        "manifest_sha256": policy["manifest_sha256"],
        "verified_tokenizer_files": len(manifest["files"]),
        "registration_evidence": str(registration_path),
        "source_sha256_before": file_sha(source_path),
        "config_sha256_before": file_sha(EXP / "config.yaml"),
        "consumer_config_sha256": parallel_config_digest(config),
        "other_worker_files": other_files(config),
        "remote_push_performed": False,
        "additional_retry_authorized": False,
        "recurring_automation": "PAUSED",
    }
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        assert json.loads(chain.STATE.read_text())["jobs"] == current["jobs"]
        BACKUP.mkdir()
        for path in (source_path, source_path.with_suffix(".ipynb"), EXP / "config.yaml"):
            shutil.copy2(path, BACKUP / path.name)
        for name in ("kernel-metadata.json", f"{EXP.name}_{KIND}.ipynb"):
            target = BACKUP / "kaggle" / name
            target.parent.mkdir(exist_ok=True)
            shutil.copy2(EXP / "kaggle" / KIND / name, target)
        updated = copy.deepcopy(config)
        entry = updated["runtime"]["kaggle"][KIND]
        entry.update(model_sources=[], tokenizer_input=copy.deepcopy(policy))
        entry["dataset_sources"].append(identifier)
        old_config_file = next(
            item["source"]
            for item in entry["bootstrap_dependency_files"]
            if item["destination"] == "config.yaml"
        )
        frozen = yaml.safe_load((build.ROOT / old_config_file).read_text())
        entry["bootstrap_dependency_files"] = [
            {"source": str(FROZEN.relative_to(build.ROOT)), "destination": "config.yaml"}
            if item["destination"] == "config.yaml"
            else item
            for item in entry["bootstrap_dependency_files"]
        ]
        frozen["runtime"]["kaggle"][KIND] = copy.deepcopy(entry)
        assert (
            parallel_config_digest(updated)
            == parallel_config_digest(frozen)
            == proof["consumer_config_sha256"]
        )
        assert (
            frozen["external_data"]["corpus_parallel"] == config["external_data"]["corpus_parallel"]
        )
        expected_config = copy.deepcopy(config)
        expected_config["runtime"]["kaggle"][KIND] = entry
        assert updated == expected_config
        FROZEN.write_text(yaml.safe_dump(frozen, allow_unicode=True, sort_keys=False))
        (EXP / "config.yaml").write_text(
            yaml.safe_dump(updated, allow_unicode=True, sort_keys=False)
        )
        marker = "# %% [markdown]\n# ## 5. Setup and input checks"
        assert original_source.count(marker) == 1
        source = original_source.replace(
            marker, build.code(build.extract(EXP / "tokenizer_input.py")) + marker
        )
        source = tokenizer_setup_once(source, kind=KIND)
        old_call = (
            'TOKENIZER = verify_tokenizers(CONFIG["training"]["model_dir"], '
            'CONFIG["runtime"]["model_dir"])'
        )
        assert source.count(old_call) == 1
        source = source.replace(
            old_call,
            "TOKENIZER = verify_tokenizers(TEACHER_TRAIN_TOKENIZER, TEACHER_SERVE_TOKENIZER)",
        )
        source = source.replace(
            "    OUTPUT.mkdir(parents=True, exist_ok=True)\n",
            "    OUTPUT.mkdir(parents=True, exist_ok=True)\n"
            '    save_json(OUTPUT / "tokenizer_input_verification.json", TOKENIZER_INPUT_PROOF)\n',
            1,
        )
        build.write_notebook(KIND, [source])
        notebook = jupytext.read(source_path)
        jupytext.write(notebook, source_path.with_suffix(".ipynb"))
        for cell in notebook.cells:
            if cell.cell_type == "code":
                compile(cell.source, str(source_path), "exec")
        assert (
            original_source.split("# ## 6. Replay tasks")[1]
            == source_path.read_text().split("# ## 6. Replay tasks")[1]
        )
        metadata = chain.prepare(KIND)
        assert metadata["model_sources"] == []
        assert metadata["dataset_sources"] == [*old["metadata"]["dataset_sources"], identifier]
        assert all(
            metadata[key] == old["metadata"][key]
            for key in metadata
            if key not in {"model_sources", "dataset_sources"}
        )
        assert other_files(updated) == proof["other_worker_files"]
        assert json.loads(chain.STATE.read_text())["jobs"] == current["jobs"]
        proof.update(
            phase="prepared_not_pushed",
            metadata=metadata,
            source_sha256=file_sha(source_path),
            notebook_sha256=file_sha(source_path.with_suffix(".ipynb")),
            package_sha256=file_sha(EXP / "kaggle" / KIND / metadata["code_file"]),
            bootstrap_config_sha256=file_sha(FROZEN),
            config_sha256=file_sha(EXP / "config.yaml"),
            other_worker_files_and_state_unchanged=True,
            replay_code_unchanged=True,
        )
        chain.repair.execution.save(REPORT, proof)
    print(
        json.dumps(
            {
                "report": str(REPORT),
                "phase": proof["phase"],
                "verified_files": 8,
                "other_workers_unchanged": True,
            },
            ensure_ascii=False,
        )
    )


def record():
    proof = json.loads(REPORT.read_text())
    assert proof["phase"] == "prepared_not_pushed"
    tests = (ART / "worker003_tokenizer_tests_20261023.log").read_text()
    import re

    matched = re.search(r"(\d+) passed in ", tests)
    assert matched and int(matched[1]) >= 420 and "FAILED" not in tests
    assert "All checks passed!" in (ART / "worker003_tokenizer_check_20261023.log").read_text()
    assert "validation passed" in (ART / "worker003_tokenizer_validate_20261023.log").read_text()
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        assert file_sha(EXP / f"{EXP.name}_{KIND}.py") == proof["source_sha256"]
        assert other_files(chain.repair.execution.config()) == proof["other_worker_files"]
        proof.update(
            tests_passed=int(matched[1]),
            check_exp_passed=True,
            validate_exp_passed=True,
            phase="verified_ready_for_user_retry_decision",
            verified_at_jst=chain.now(),
        )
        chain.repair.execution.save(REPORT, proof)
        chain.repair.execution.record(
            {
                "execution.corpus_parallel.worker003_tokenizer_repair": {
                    "evidence": str(REPORT),
                    "phase": proof["phase"],
                    "source_version": 3,
                    "candidate_version": 4,
                    "tests_passed": proof["tests_passed"],
                    "manifest_sha256": proof["manifest_sha256"],
                    "kaggle_recovery_verified": False,
                    "additional_retry_authorized": False,
                    "remote_push_performed": False,
                }
            }
        )
        chain.documents(
            "003 v3のモデル入力接続失敗を、005と同じ固定tokenizer Dataset接続へ修正。"
            "全8ファイル照合・課題条件の不変・対象検査を確認。003 v4は追加実行の判断待ち。"
            "他4本の実行・送信パッケージを維持。定期監視PAUSED",
            "[003修復の証拠](artifacts/worker003_tokenizer_repair_20261023.json)を参照し、"
            "003 v4を1回追加実行するか確認する。他4本は続行する",
        )
        # Refresh staging after metrics changes; keep executable bytes identical.
        assert chain.prepare(KIND) == proof["metadata"]
        assert (
            file_sha(EXP / "kaggle" / KIND / proof["metadata"]["code_file"])
            == proof["package_sha256"]
        )
        chain.repair.execution.command(
            [
                "uv",
                "run",
                "python",
                "scripts/validate_kaggle_metadata.py",
                "--package-dir",
                str(EXP / "kaggle" / KIND),
            ]
        )
    print(
        json.dumps(
            {
                "evidence": str(REPORT),
                "tests_passed": proof["tests_passed"],
                "remote_push_performed": False,
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "record"])
    globals()[parser.parse_args().action]()
