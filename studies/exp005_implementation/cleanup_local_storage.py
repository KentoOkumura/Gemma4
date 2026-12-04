"""Remove obsolete exp005 local caches while retaining reproducibility evidence."""

import argparse
import fcntl
import hashlib
import json
import re
import shutil
import tarfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
REPORT = ART / "local_storage_cleanup_20261016.json"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def allocated(path):
    seen = set()
    total = 0
    for item in [path, *path.rglob("*")]:
        stat = item.lstat()
        key = stat.st_dev, stat.st_ino
        if key not in seen:
            total += stat.st_blocks * 512
            seen.add(key)
    return total


def main(apply):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    assert config["external_data"]["dependency_execution"] == "kaggle"
    with (ART / "execution.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for process in Path("/proc").glob("[0-9]*"):
            try:
                cmd = (process / "cmdline").read_bytes()
            except (FileNotFoundError, PermissionError, ProcessLookupError):
                continue
            assert not (str(EXP).encode() in cmd and any(
                name in cmd for name in (
                    b"prepare_external_inputs.py", b"prepare_external_dependencies.py",
                    b"prepare_training_wheels.py",
                )
            )), "Local preparation is still active"

        inputs = ART / "external_inputs"
        manifest = json.loads((inputs / "input_manifest.json").read_text())
        assert manifest["revision"] == config["external_data"]["revision"]
        source_files = {}
        for source in ("tasks.jsonl", "public_tasks.jsonl"):
            with (inputs / source).open() as stream:
                for line in stream:
                    row = json.loads(line)
                    if row.get("snapshot_file"):
                        assert re.fullmatch(r"[a-fA-F0-9]{40}", row["base_commit"])
                        source_files[row["snapshot_file"]] = {
                            "repo": row["repo"], "base_commit": row["base_commit"],
                            "sha256": row["snapshot_sha256"],
                        }
        snapshots = inputs / "snapshots"
        inventory = {}
        retained_unmapped = []
        for item in sorted(snapshots.glob("*")):
            assert item.is_file() and not item.is_symlink()
            name = str(item.relative_to(inputs))
            if name not in source_files or name not in manifest["files"]:
                retained_unmapped.append(name)
                continue
            assert manifest["files"][name] == source_files[name]["sha256"], name
            inventory[name] = dict(source_files[name], bytes=item.stat().st_size)
        print(json.dumps({"known_snapshots": len(inventory),
                          "retained_unmapped_snapshots": retained_unmapped}), flush=True)

        build = ART / "kaggle_outputs/build-v4/artifacts/training_wheels"
        build_manifest = json.loads((build / "input_manifest.json").read_text())
        assert sha(build / "input_manifest.json") == "a0494316bb9bb8463574b2c57280428ff57ed3d1fd6b10f5a91bbaef5168b482"
        for name, expected in build_manifest["files"].items():
            assert sha(build / name) == expected, name
        print(json.dumps({"retained_build_files_verified": len(build_manifest["files"])}), flush=True)

        paths = {
            ART / "git-cache": "Downloaded bare Git acquisition caches; fixed commits retained.",
            snapshots: "Local archives recreated on Kaggle from fixed commits with exact SHA checks.",
            ART / "training_wheels": "Unfinished local build, superseded by verified Kaggle build-v4.",
            ART / "cuda-toolchain": "Local build toolchain; build completed on Kaggle.",
            ART / "python-downloads": "Interpreter download cache; portable copies retained in external_inputs.",
            Path("/tmp/exp005-dependencies-jly97cuo"): "Abandoned temporary installation workspace.",
            Path("/tmp/tmp122v4i7b"): "Abandoned upload tar containing copies of source snapshots.",
        }
        archive = Path("/tmp/tmp122v4i7b/source_008.tar")
        if archive.exists():
            with tarfile.open(archive) as stream:
                for member in stream:
                    original = inputs / member.name
                    assert original.resolve().is_relative_to(inputs.resolve()), member.name
                    if member.isdir():
                        assert original.is_dir(), member.name
                    else:
                        assert member.isfile() and original.is_file(), member.name
                        assert member.size == original.stat().st_size, member.name
            assert list(archive.parent.iterdir()) == [archive]

        retained = [
            inputs / "input_manifest.json", inputs / "tasks.jsonl",
            inputs / "ancestry.json", inputs / "public_tasks.jsonl",
            ART / "dependency_seed/seed_index.json", build / "input_manifest.json",
        ]
        retained_hashes = {str(path.relative_to(EXP)): sha(path) for path in retained}
        report = {
            "at": datetime.now(UTC).isoformat(), "applied": False,
            "disk_free_before_bytes": shutil.disk_usage(ROOT).free,
            "retained_metadata_sha256": retained_hashes,
            "retained_build_files_verified": len(build_manifest["files"]),
            "snapshot_inventory": inventory,
            "retained_unmapped_snapshots": retained_unmapped,
            "targets": [{"path": str(path), "reason": reason,
                         "allocated_bytes": allocated(path)}
                        for path, reason in paths.items() if path.exists()],
            "local_external_inputs_complete": False if apply else True,
            "note": "Original input manifest is retained unchanged as historical evidence; local snapshot files are evicted. Kaggle execution reconstructs archives and checks the saved SHA.",
        }
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({"targets": report["targets"], "apply": apply}), flush=True)
        if not apply:
            return
        for item in report["targets"]:
            path = Path(item["path"])
            assert path in paths and not path.is_symlink()
            if path == snapshots:
                for name in inventory:
                    (inputs / name).unlink()
                if not any(snapshots.iterdir()):
                    snapshots.rmdir()
            else:
                shutil.rmtree(path)
            print(json.dumps({"removed": str(path)}), flush=True)
        for path in retained:
            assert sha(path) == retained_hashes[str(path.relative_to(EXP))]
        report["applied"] = True
        report["finished_at"] = datetime.now(UTC).isoformat()
        report["disk_free_after_bytes"] = shutil.disk_usage(ROOT).free
        report["disk_free_delta_bytes"] = report["disk_free_after_bytes"] - report["disk_free_before_bytes"]
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({key: value for key, value in report.items()
                          if key not in {"snapshot_inventory", "retained_metadata_sha256", "targets"}}), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    main(parser.parse_args().apply)
