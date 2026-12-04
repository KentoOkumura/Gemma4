"""Transfer immutable external sources and join dependency outputs on Kaggle."""

from __future__ import annotations

import gzip
import hashlib
import json
import lzma
import os
import shutil
import tarfile
import time
import urllib.request
from pathlib import Path

from data_pipeline import file_sha, save_json


def dependency_contract(task, config):
    value = {
        "revision": config["external_data"]["revision"],
        "implementation": config["external_data"]["dependency_preparation_source_sha256"],
        "install_timeout_seconds": config["external_data"]["install_timeout_seconds"],
        "instance_id": task["instance_id"],
        "snapshot_sha256": task.get("snapshot_sha256"),
        "install_config": task["install_config"],
        "preparation_error": task.get("preparation_error"),
    }
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def saved_dependency(task, roots, config):
    expected = dependency_contract(task, config)
    for root in reversed(roots):
        root = Path(root)
        receipt = root / "dependency_receipts" / (task["instance_id"] + ".json")
        if not receipt.is_file():
            continue
        saved = json.loads(receipt.read_text())
        if saved.get("preparation_contract_sha256") != expected:
            raise ValueError("Dependency receipt belongs to a different input or implementation")
        origin_manifest = root / "input_manifest.json"
        if (
            not saved["ready"]
            and origin_manifest.is_file()
            and "preparation_source_sha256" not in json.loads(origin_manifest.read_text())
        ):
            # Local failures can depend on permissions or missing system tools.
            # Retry them on Kaggle; only outcomes from Kaggle parts are final here.
            continue
        if all(
            (root / name).is_file() and file_sha(root / name) == sha
            for name, sha in saved.get("files", {}).items()
        ):
            return saved
        raise ValueError("Saved dependency files are missing or changed")
    return None


def stage_dependency_seed(config, inputs, destination):
    """Hard-link immutable files into bounded directory archives for upload."""
    from data_pipeline import split_tasks

    inputs, destination = Path(inputs), Path(destination)
    original = json.loads((inputs / "input_manifest.json").read_text())
    if original["revision"] != config["external_data"]["revision"]:
        raise ValueError("Source revision changed before migration")
    destination.mkdir(parents=True, exist_ok=True)
    if (destination / "seed_index.json").is_file():
        return json.loads((destination / "seed_index.json").read_text())
    rows = [json.loads(line) for line in (inputs / "tasks.jsonl").read_text().splitlines()]
    public = [json.loads(line) for line in (inputs / "public_tasks.jsonl").read_text().splitlines()]
    selected = split_tasks(
        rows, public, json.loads((inputs / "ancestry.json").read_text()), config["external_data"]
    )["tasks"]
    files = {
        name: sha for name, sha in original["files"].items() if not name.startswith("snapshots/")
    }
    upgrades = destination / "receipt-upgrades"
    upgrades.mkdir(exist_ok=True)
    replacements = {}
    for task in selected:
        receipt = inputs / "dependency_receipts" / (task["instance_id"] + ".json")
        if not receipt.is_file():
            continue
        saved = json.loads(receipt.read_text())
        saved["preparation_contract_sha256"] = dependency_contract(task, config)
        target = upgrades / receipt.name
        save_json(target, saved)
        name = str(receipt.relative_to(inputs))
        replacements[name] = target
        files[name] = file_sha(target)
        files.update(saved.get("files", {}))
        if saved.get("ready") and task.get("snapshot_file"):
            files[task["snapshot_file"]] = task["snapshot_sha256"]
    for path in (inputs / "interpreters").rglob("*"):
        if path.is_file():
            files[str(path.relative_to(inputs))] = file_sha(path)
    mapping, group, group_bytes = {}, 0, 0
    maximum = config["external_data"]["dependency_upload_shard_bytes"]
    for name in sorted(files):
        source = replacements.get(name, inputs / name)
        size = source.stat().st_size
        if group_bytes and group_bytes + size > maximum:
            group += 1
            group_bytes = 0
        relative = f"source_{group:03d}/" + name
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            os.link(source, target)
        mapping[name] = relative
        group_bytes += size
    shutil.rmtree(upgrades)
    manifest = dict(original, files=files, dependency_preparation_finished=False)
    index = {
        "revision": original["revision"],
        "manifest": manifest,
        "mapping": mapping,
        "receipt_migration": "Same immutable tasks and install contract; file SHA retained.",
        "snapshot_acquisition": "Fetch fixed commits on Kaggle and require the saved archive SHA.",
    }
    save_json(destination / "seed_index.json", index)
    return index


def place_dependency_input(original, destination, name):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if name.startswith("interpreters/"):
        if destination.is_symlink():
            destination.unlink()
        if not destination.exists():
            shutil.copy2(original, destination)
        if "/bin/" in name:
            destination.chmod(destination.stat().st_mode | 0o111)
    elif not destination.exists():
        destination.symlink_to(original.resolve())


def rebuild_external_metadata(config):
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    settings = config["external_data"]
    bootstrap = Path(settings["dependency_bootstrap_dir"])
    if not (bootstrap / "source_specification.json").is_file():
        assemble_dependency_metadata(config)
    specification = json.loads((bootstrap / "source_specification.json").read_text())
    if specification["revision"] != settings["revision"]:
        raise ValueError("Bootstrap source revision mismatch")
    output = Path(settings["dependency_source_cache_dir"])
    output.mkdir(parents=True, exist_ok=True)
    additions_path = bootstrap / specification.get("additions_file", "task_additions.json.gz")
    compressed_open = lzma.open if additions_path.suffix == ".xz" else gzip.open
    with compressed_open(additions_path, "rt", encoding="utf-8") as stream:
        additions = json.load(stream)
    with (output / "tasks.jsonl").open("w") as tasks:
        for name, expected in specification["parquet_files"].items():
            raw = output / "raw" / name
            raw.parent.mkdir(parents=True, exist_ok=True)
            if not raw.is_file():
                url = (
                    "https://huggingface.co/datasets/"
                    + settings["dataset"]
                    + "/resolve/"
                    + settings["revision"]
                    + "/"
                    + name
                )
                urllib.request.urlretrieve(url, raw)
            if file_sha(raw) != expected:
                raise ValueError("Pinned parquet content mismatch")
            for batch in pq.ParquetFile(raw).iter_batches(
                batch_size=settings["parquet_batch_size"],
                columns=specification["columns"],
                use_threads=False,
            ):
                for row in batch.filter(pc.equal(batch.column("language"), "python")).to_pylist():
                    row.update(additions[row["instance_id"]])
                    tasks.write(json.dumps(row) + "\n")
    for name in ("ancestry.json", "public_tasks.jsonl"):
        shutil.copy2(bootstrap / name, output / name)
    for name, expected in specification["expected_files"].items():
        if file_sha(output / name) != expected:
            raise ValueError(
                "Reconstructed task metadata differs from the immutable input: " + name
            )
    save_json(
        output / "input_manifest.json",
        {
            "revision": settings["revision"],
            "dataset": settings["dataset"],
            "parquet_files": specification["parquet_files"],
            "files": specification["expected_files"],
            "dependency_preparation_finished": False,
        },
    )
    print(
        json.dumps(
            {
                "dependency_source_metadata_verified": True,
                "tasks_sha256": specification["expected_files"]["tasks.jsonl"],
            }
        ),
        flush=True,
    )
    return output


def assemble_dependency_metadata(config):
    settings = config["external_data"]
    transport = settings["dependency_metadata_transport"]
    bootstrap = Path(settings["dependency_bootstrap_dir"])
    bootstrap.mkdir(parents=True, exist_ok=True)
    archive = bootstrap / "metadata.tar.xz"
    with archive.open("wb") as stream:
        for part in transport["parts"]:
            matches = [
                path
                for path in Path(transport["input_root"]).rglob(part["name"])
                if path.is_file() and file_sha(path) == part["sha256"]
            ]
            if not matches:
                raise ValueError("Verified Kaggle metadata part missing: " + part["name"])
            stream.write(matches[0].read_bytes())
    if file_sha(archive) != transport["archive_sha256"]:
        raise ValueError("Kaggle metadata archive changed")
    with tarfile.open(archive) as contents:
        for member in contents.getmembers():
            if (
                not (bootstrap / member.name).resolve().is_relative_to(bootstrap.resolve())
                or member.issym()
                or member.islnk()
            ):
                raise ValueError("Unsafe Kaggle metadata archive")
        contents.extractall(bootstrap, filter="data")


class InputVerification:
    """One setup-scoped index; cache SHA only on read-only input filesystems."""

    def __init__(self, config):
        self.config = config
        runtime = config.get("runtime", {})
        self.interval_files = runtime.get("checkpoint_progress_interval_files", 50)
        self.interval_seconds = runtime.get("kaggle_log_retry_seconds", 30)
        if self.interval_files <= 0 or self.interval_seconds <= 0:
            raise ValueError("Input verification progress intervals must be positive")
        self.started = self.last_log = time.monotonic()
        self.files = self.bytes = self.cache_hits = 0
        self.hashes = {}
        self.manifests = None
        self.input_root = Path(
            config["external_data"]
            .get("dependency_metadata_transport", {})
            .get("input_root", "/kaggle/input")
        )
        self.note("input_verification_start", force=True)

    def note(self, stage, *, force=False, **fields):
        now = time.monotonic()
        if force or now - self.last_log >= self.interval_seconds:
            print(
                json.dumps(
                    {
                        "stage": stage,
                        "hashed_files": self.files,
                        "hashed_bytes": self.bytes,
                        "cache_hits": self.cache_hits,
                        "elapsed_seconds": round(now - self.started, 3),
                        **fields,
                    }
                ),
                flush=True,
            )
            self.last_log = now

    @staticmethod
    def identity(path):
        info = path.stat()
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)

    def immutable(self, path):
        # Timestamps alone are insufficient on filesystems with coarse time
        # resolution. Writable generated files must always be read again.
        return path.is_relative_to(self.input_root.resolve()) and bool(
            os.statvfs(path).f_flag & os.ST_RDONLY
        )

    def sha(self, path):
        path = Path(path).resolve(strict=True)
        before = self.identity(path)
        immutable = self.immutable(path)
        if immutable and before in self.hashes:
            self.cache_hits += 1
            return self.hashes[before]
        self.note("input_file_hash_start", file=str(path), file_size=before[2])
        digest = hashlib.sha256()
        read = 0
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
                read += len(chunk)
                self.bytes += len(chunk)
                self.note(
                    "input_file_hash_progress", file=str(path), file_bytes=read, file_size=before[2]
                )
        if self.identity(path) != before or read != before[2]:
            raise ValueError("Input changed during SHA verification: " + str(path))
        result = digest.hexdigest()
        if immutable:
            self.hashes[before] = result
        self.files += 1
        self.note(
            "input_files_verified", force=self.files % self.interval_files == 0, file=str(path)
        )
        return result

    def check(self, path, expected):
        if self.sha(path) != expected:
            raise ValueError("Dependency output hash mismatch: " + str(path))

    def planned_manifest(self, expected):
        # Consolidated outputs have a fixed, SHA-named layout. Try it before
        # walking any mounted repository snapshots or model directories.
        groups = self.config["external_data"].get("dependency_consolidation", {}).get("groups", [])
        settings = self.config.get("runtime", {}).get("kaggle", {})
        for group in groups:
            if not any(part["manifest_sha256"] == expected for part in group["parts"]):
                continue
            kernel = settings.get(group["kind"], {}).get("kernel_id", "")
            if not kernel or len(kernel.split("/")) != 2:
                continue
            owner, slug = kernel.split("/")
            for mount in (self.input_root / "notebooks" / owner / slug, self.input_root / slug):
                path = mount / "artifacts/checkpoint/parts" / expected / "input_manifest.json"
                if path.is_file():
                    self.check(path, expected)
                    return path
        for entry in self.config["external_data"].get("verified_environment_repairs", []):
            if entry["manifest_sha256"] != expected:
                continue
            kernel = entry.get("kernel", "")
            if len(kernel.split("/")) != 2:
                continue
            owner, slug = kernel.split("/")
            for mount in (self.input_root / "notebooks" / owner / slug, self.input_root / slug):
                path = mount / "artifacts/environment_repair/input_manifest.json"
                if path.is_file():
                    self.check(path, expected)
                    return path
        return None

    def manifest_root(self, value, expected):
        direct = Path(value) / "input_manifest.json" if value is not None else None
        if direct is not None and direct.is_file():
            self.check(direct, expected)
            return direct.parent
        planned = self.planned_manifest(expected)
        if planned is not None:
            return planned.parent
        if self.manifests is None:
            self.note("input_manifest_discovery_start", force=True, root=str(self.input_root))
            self.manifests = {}
            directories = 0
            for root, _, files in os.walk(self.input_root, followlinks=False):
                directories += 1
                self.note(
                    "input_manifest_discovery_progress", directory=root, directories=directories
                )
                if "input_manifest.json" in files:
                    path = Path(root) / "input_manifest.json"
                    self.manifests.setdefault(self.sha(path), []).append(path)
            self.note(
                "input_manifest_discovery_complete",
                force=True,
                directories=directories,
                manifests=sum(map(len, self.manifests.values())),
            )
        for path in self.manifests.get(expected, []):
            if path.is_file() and self.sha(path) == expected:
                return path.parent
        raise ValueError("Verified immutable dependency checkpoint is not attached")


def dependency_part_root(config, value, verification=None):
    root = Path(value)
    expected = config["external_data"].get("dependency_part_manifests", {}).get(str(value))
    if expected and verification is not None:
        return verification.manifest_root(value, expected)
    if expected and not (root / "input_manifest.json").is_file():
        input_root = (
            config["external_data"]
            .get("dependency_metadata_transport", {})
            .get("input_root", "/kaggle/input")
        )
        for candidate in Path(input_root).rglob("input_manifest.json"):
            if file_sha(candidate) == expected:
                return candidate.parent
        raise ValueError("Verified immutable dependency checkpoint is not attached")
    if expected and file_sha(root / "input_manifest.json") != expected:
        raise ValueError("Immutable dependency checkpoint manifest changed")
    return root


def external_input_view(config, verification=None):
    """Expose uploaded directory shards as the original immutable input layout."""
    source = Path(config["external_data"]["input_dir"])
    index_path = source / "seed_index.json"
    if not index_path.is_file():
        if not (source / "input_manifest.json").is_file():
            output = Path(config["external_data"]["dependency_source_cache_dir"])
            for value in config["external_data"].get("dependency_dirs", []):
                part = dependency_part_root(config, value, verification)
                archive = part / "source_metadata.tar.gz"
                if not archive.is_file():
                    continue
                manifest = json.loads((part / "input_manifest.json").read_text())
                if (verification.sha(archive) if verification else file_sha(archive)) != manifest[
                    "files"
                ][archive.name]:
                    raise ValueError("Source metadata archive changed")
                if verification:
                    verification.note(
                        "source_metadata_extract_start", force=True, file=str(archive)
                    )
                with tarfile.open(archive) as contents:
                    for member in contents.getmembers():
                        if (
                            not (output / member.name).resolve().is_relative_to(output.resolve())
                            or member.issym()
                            or member.islnk()
                        ):
                            raise ValueError("Unsafe source metadata archive")
                    contents.extractall(output, filter="data")
                if verification:
                    verification.note(
                        "source_metadata_extract_complete", force=True, root=str(output)
                    )
                return output
            return rebuild_external_metadata(config)
        return source
    index = json.loads(index_path.read_text())
    if index["revision"] != config["external_data"]["revision"]:
        raise ValueError("Seed revision mismatch")
    output = Path(config["external_data"]["dependency_source_cache_dir"])
    output.mkdir(parents=True, exist_ok=True)
    extracted = set()
    for name, location in index["mapping"].items():
        if any(
            Path(value).is_absolute() or ".." in Path(value).parts for value in (name, location)
        ):
            raise ValueError("Unsafe source manifest path")
        original = source / name if (source / name).is_file() else source / location
        if not original.is_file():
            group = location.split("/", 1)[0]
            archive = source / (group + ".tar")
            cache = output / "archive_cache" / group
            if group not in extracted:
                with tarfile.open(archive) as contents:
                    for member in contents.getmembers():
                        if (
                            not (cache / member.name).resolve().is_relative_to(cache.resolve())
                            or member.issym()
                            or member.islnk()
                        ):
                            raise ValueError("Unsafe seed archive member")
                    contents.extractall(cache, filter="data")
                extracted.add(group)
            original = cache / location.split("/", 1)[1]
        destination = output / name
        if (
            not destination.resolve().is_relative_to(output.resolve())
            and not destination.is_symlink()
        ):
            raise ValueError("Unsafe source manifest path")
        place_dependency_input(original, destination, name)
    save_json(output / "input_manifest.json", index["manifest"])
    return output


def verified_dependency_roots(config, verification=None):
    verification = verification or InputVerification(config)
    roots = []
    values = config["external_data"].get("dependency_dirs", [])
    for number, value in enumerate(values, 1):
        verification.note(
            "dependency_root_start",
            force=True,
            root_index=number,
            total_roots=len(values),
            configured_root=str(value),
        )
        root = dependency_part_root(config, value, verification)
        manifest = json.loads((root / "input_manifest.json").read_text())
        if (
            manifest["revision"] != config["external_data"]["revision"]
            or manifest["preparation_source_sha256"]
            != config["external_data"]["dependency_preparation_source_sha256"]
        ):
            raise ValueError("Dependency output was produced by a different contract")
        for name, expected in manifest["files"].items():
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError("Unsafe dependency manifest path")
            verification.check(root / name, expected)
        view = Path(config["external_data"]["dependency_source_cache_dir"]) / (
            "dependency_views/" + hashlib.sha256(str(root).encode()).hexdigest()
        )
        view.mkdir(parents=True, exist_ok=True)
        verification.note("dependency_view_start", force=True, root_index=number, root=str(root))
        for placed, name in enumerate(manifest["files"], 1):
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError("Unsafe dependency manifest path")
            place_dependency_input(root / name, view / name, name)
            verification.note(
                "dependency_view_progress",
                root_index=number,
                placed_files=placed,
                total_files=len(manifest["files"]),
                file=name,
            )
        save_json(view / "input_manifest.json", manifest)
        roots.append(view)
        verification.note(
            "dependency_root_verified",
            force=True,
            root_index=number,
            total_roots=len(values),
            root=str(root),
            manifest_files=len(manifest["files"]),
        )
    config["external_data"]["dependency_dirs"] = [str(root) for root in roots]
    return roots
