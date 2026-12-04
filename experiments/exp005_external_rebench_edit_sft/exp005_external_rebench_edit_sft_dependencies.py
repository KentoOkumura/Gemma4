# %% [markdown]
# # exp005_external_rebench_edit_sft: external task dependency preparation
# Prepare the original task install commands on connected Kaggle CPU.
# Save completed task receipts and resume after the session limit.


# %% [markdown]
# ## Contents
# 1. Imports and immutable input helpers
# 2. Task installation and checkpoint helpers
# 3. CPU runtime setup
# 4. Prepare task dependencies
# 5. Saved progress and manifest


# %% [markdown]
# ## 1. Imports and immutable input helpers


# %%
from __future__ import annotations

import gzip
import hashlib
import json
import lzma
import math
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from collections import Counter, defaultdict
from email.parser import Parser
from functools import partial
from pathlib import Path

import yaml

# %%


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def file_sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def changed_tokens(patch):
    lines = [
        line
        for line in patch.splitlines()
        if line[:1] in {"+", "-"} and not line.startswith(("+++", "---"))
    ]
    return re.findall(r"\w+|[^\w\s]", "\n".join(lines))


def shingles(tokens, size):
    return {tuple(tokens[i : i + size]) for i in range(len(tokens) - size + 1)}


def identity_keys(row, canonical_repo=None):
    keys = {
        (name, str(row[name]).strip().lower())
        for name in ("issue_url", "pr_url", "commit_url", "merge_commit_sha", "commit_sha")
        if row.get(name)
    }
    # Dataset instance IDs preserve the original PR number. Scope it to repo.
    keys.add(("instance", row["instance_id"].lower()))
    issue = re.search(r"[-_](\d+)$", row["instance_id"])
    if issue and canonical_repo:
        keys.add(("source_issue", canonical_repo.lower(), issue.group(1)))
    metadata = row.get("meta") or {}
    for name in ("issue_url", "pr_url", "commit_url", "merge_commit_sha", "commit_sha"):
        if metadata.get(name):
            keys.add((name, str(metadata[name]).strip().lower()))
    for url in re.findall(
        r"https://github.com/[^\s)<>]+/(?:issues|pull|commit)/[\w-]+", row.get("origin_urls", "")
    ):
        keys.add(("url", url.lower().rstrip("/")))
    return keys


def split_tasks(rows, public_rows, ancestry, policy):
    """Group BEFORE filtering or teacher expansion; retain exclusion evidence."""
    all_rows = [(False, row) for row in rows] + [(True, row) for row in public_rows]
    parent = {}

    def find(repo):
        parent.setdefault(repo, repo)
        if parent[repo] != repo:
            parent[repo] = find(parent[repo])
        return parent[repo]

    def union(a, b):
        left, right = sorted((find(a), find(b)))
        parent[right] = left

    unavailable_repos = set()
    for _, row in all_rows:
        repo = row["repo"].lower()
        if repo not in ancestry or (
            not ancestry[repo].get("verified") and not ancestry[repo].get("unavailable_reason")
        ):
            raise ValueError(f"Fork ancestry not verified: {repo}")
        if not ancestry[repo].get("verified"):
            unavailable_repos.add(repo)
        union(repo, ancestry[repo]["source"].lower())
    # Exact source identities join fork/repo groups even if the row is later ineligible.
    identity_owner, token_sets, base_sets = {}, [], []
    duplicate_of = {}
    candidate_index = defaultdict(set)
    uncertain, long_rows = set(), set()
    for index, (_, row) in enumerate(all_rows):
        keys = identity_keys(row, ancestry[row["repo"].lower()]["source"])
        tokens = changed_tokens(row.get("patch", ""))
        paths = tuple(re.findall(r"^\+\+\+ (.+)$", row.get("patch", ""), re.MULTILINE))
        exact = (paths, tuple(tokens))
        if exact:
            scope = (
                ancestry[row["repo"].lower()]["source"].lower()
                if len(tokens) < policy["near_min_tokens"]
                else "all_repos"
            )
            if tokens:
                keys.add(("patch", scope, digest(exact)))
        for key in keys:
            if key in identity_owner:
                other = identity_owner[key]
                union(row["repo"].lower(), all_rows[other][1]["repo"].lower())
                duplicate_of.setdefault(index, other)
            else:
                identity_owner[key] = index
        is_long = len(tokens) >= policy["near_min_tokens"]
        token_set = shingles(tokens, policy["ngram_size"]) if is_long else set()
        base = set(row.get("base_code_fingerprints", []))
        unavailable = row["repo"].lower() in unavailable_repos
        if is_long:
            possible = set().union(*(candidate_index[value] for value in base))
            possible |= long_rows if unavailable else uncertain
            for other in sorted(possible):
                other_set = token_sets[other]
                score = len(token_set & other_set) / max(1, len(token_set | other_set))
                if score >= policy["near_jaccard"] and (
                    base & base_sets[other] or unavailable or other in uncertain
                ):
                    union(row["repo"].lower(), all_rows[other][1]["repo"].lower())
                    duplicate_of.setdefault(index, other)
            for value in base:
                candidate_index[value].add(index)
            long_rows.add(index)
            if unavailable:
                uncertain.add(index)
        token_sets.append(token_set)
        base_sets.append(base)
    public_groups = {find(row["repo"].lower()) for public, row in all_rows if public}
    unavailable_groups = {find(repo) for repo in unavailable_repos}
    members = defaultdict(set)
    for repo in parent:
        members[find(repo)].add(repo)
    groups = sorted(
        set(members) - public_groups - unavailable_groups,
        key=lambda group: hashlib.sha256(
            (policy["split_prefix"] + ":".join(sorted(members[group]))).encode()
        ).hexdigest(),
    )
    first, second = math.floor(len(groups) * 0.8), math.floor(len(groups) * 0.9)
    group_split = {
        group: "train" if i < first else "dev" if i < second else "confirm"
        for i, group in enumerate(groups)
    }
    accepted, rejected = [], []
    for index, row in enumerate(rows):
        group = find(row["repo"].lower())
        reason = None
        if group in public_groups:
            reason = "public_repository_or_connected_duplicate"
        elif group in unavailable_groups:
            reason = "unverified_repository_metadata_or_connected_duplicate"
        elif row.get("language") != "python":
            reason = "not_python"
        elif row.get("license") not in policy["licenses"]:
            reason = "unsupported_or_unknown_license"
        elif not all(
            row.get(key)
            for key in ("base_commit", "problem_statement", "patch", "test_patch", "install_config")
        ):
            reason = "missing_required_field"
        elif index in duplicate_of:
            reason = "duplicate_issue_or_patch"
        if reason:
            rejected.append(
                {
                    "instance_id": row["instance_id"],
                    "repo": row["repo"],
                    "reason": reason,
                    "duplicate_of": duplicate_of.get(index),
                }
            )
        else:
            accepted.append(
                {**row, "group_repos": sorted(members[group]), "split": group_split[group]}
            )
    return {
        "tasks": accepted,
        "excluded": rejected,
        "group_splits": [{"repos": sorted(members[g]), "split": group_split[g]} for g in groups],
        "counts": dict(Counter(row["split"] for row in accepted)),
    }


# %%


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


def dependency_part_root(config, value):
    root = Path(value)
    expected = config["external_data"].get("dependency_part_manifests", {}).get(str(value))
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


def external_input_view(config):
    """Expose uploaded directory shards as the original immutable input layout."""
    source = Path(config["external_data"]["input_dir"])
    index_path = source / "seed_index.json"
    if not index_path.is_file():
        if not (source / "input_manifest.json").is_file():
            output = Path(config["external_data"]["dependency_source_cache_dir"])
            for value in config["external_data"].get("dependency_dirs", []):
                part = dependency_part_root(config, value)
                archive = part / "source_metadata.tar.gz"
                if not archive.is_file():
                    continue
                manifest = json.loads((part / "input_manifest.json").read_text())
                if file_sha(archive) != manifest["files"][archive.name]:
                    raise ValueError("Source metadata archive changed")
                with tarfile.open(archive) as contents:
                    for member in contents.getmembers():
                        if (
                            not (output / member.name).resolve().is_relative_to(output.resolve())
                            or member.issym()
                            or member.islnk()
                        ):
                            raise ValueError("Unsafe source metadata archive")
                    contents.extractall(output, filter="data")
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


def verified_dependency_roots(config):
    roots = []
    for value in config["external_data"].get("dependency_dirs", []):
        root = dependency_part_root(config, value)
        manifest = json.loads((root / "input_manifest.json").read_text())
        if (
            manifest["revision"] != config["external_data"]["revision"]
            or manifest["preparation_source_sha256"]
            != config["external_data"]["dependency_preparation_source_sha256"]
        ):
            raise ValueError("Dependency output was produced by a different contract")
        for name, expected in manifest["files"].items():
            if file_sha(root / name) != expected:
                raise ValueError("Dependency output hash mismatch: " + name)
        view = Path(config["external_data"]["dependency_source_cache_dir"]) / (
            "dependency_views/" + hashlib.sha256(str(root).encode()).hexdigest()
        )
        view.mkdir(parents=True, exist_ok=True)
        for name in manifest["files"]:
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError("Unsafe dependency manifest path")
            place_dependency_input(root / name, view / name, name)
        save_json(view / "input_manifest.json", manifest)
        roots.append(view)
    config["external_data"]["dependency_dirs"] = [str(root) for root in roots]
    return roots


# %%


def run_checked(argv, **kwargs):
    return subprocess.run(argv, check=True, capture_output=True, text=True, **kwargs).stdout


def run_task_command(argv, *, timeout, **kwargs):
    """A timed-out shell must not leave pip/compiler/pytest children running."""
    if kwargs.pop("capture_output", False):
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    with subprocess.Popen(argv, start_new_session=True, **kwargs) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
            raise subprocess.TimeoutExpired(argv, timeout, output=stdout, stderr=stderr) from None
    return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def restore_snapshot(task, snapshot, workspace):
    """Input is git archive of exactly base_commit, never a future Git history."""
    workspace = Path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    with tarfile.open(snapshot) as archive:
        for item in archive.getmembers():
            destination = (workspace / item.name).resolve()
            if not destination.is_relative_to(workspace.resolve()) or item.issym() or item.islnk():
                raise ValueError("unsafe_snapshot_member")
        archive.extractall(workspace, filter="data")
    run_checked(["git", "init", "-q"], cwd=workspace)
    run_checked(["git", "add", "."], cwd=workspace)
    run_checked(
        [
            "git",
            "-c",
            "user.name=teacher",
            "-c",
            "user.email=teacher@localhost",
            "commit",
            "-qm",
            task["base_commit"],
        ],
        cwd=workspace,
    )


def install_task_offline(task, venv, workspace, output, wheelhouse, settings, runner=None):
    """Replay original install commands in a fresh environment using saved wheels only."""
    runner = run_task_command if runner is None else runner
    venv, workspace, output, wheelhouse = map(Path, (venv, workspace, output, wheelhouse))
    output.mkdir(parents=True, exist_ok=True)
    env = dict(
        os.environ,
        PATH=str(venv / "bin") + os.pathsep + os.environ.get("PATH", ""),
        PIP_NO_INDEX="1",
        PIP_FIND_LINKS=str(wheelhouse.resolve()),
        PIP_NO_CACHE_DIR="1",
        PIP_CONFIG_FILE=os.devnull,
        UV_OFFLINE="1",
        UV_FIND_LINKS=str(wheelhouse.resolve()),
        UV_NO_CACHE="1",
        PYTHONDONTWRITEBYTECODE="1",
    )
    deadline = time.monotonic() + settings["install_timeout_seconds"]
    logs = []

    def execute(argv, stage):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("external_environment_install_deadline")
        started = time.monotonic()
        entry = {"stage": stage, "command": argv}
        print(json.dumps({"stage": stage, "instance_id": task["instance_id"]}), flush=True)
        try:
            result = runner(
                argv, cwd=workspace, env=env, capture_output=True, text=True, timeout=remaining
            )
            entry.update(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr)
            if result.returncode:
                raise RuntimeError("external_environment_install_failed: " + stage)
            return result.stdout
        except subprocess.TimeoutExpired as error:
            entry.update(
                error="timeout",
                stdout=error.stdout.decode(errors="replace")
                if isinstance(error.stdout, bytes)
                else error.stdout,
                stderr=error.stderr.decode(errors="replace")
                if isinstance(error.stderr, bytes)
                else error.stderr,
            )
            raise
        except Exception as error:
            entry["error"] = str(error)
            raise
        finally:
            entry["elapsed_seconds"] = time.monotonic() - started
            logs.append(entry)
            (output / "installation.json").write_text(json.dumps(logs, indent=2))

    version = execute(
        [
            str(venv / "bin/python"),
            "-c",
            "import sys; print(f'{sys.version_info.major}{sys.version_info.minor}')",
        ],
        "verify_python",
    )
    required = re.search(r"python_base_(\d+)", task["install_config"].get("base_image_name", ""))
    if required and version.strip() != required.group(1):
        raise RuntimeError("external_python_version_mismatch")
    execute(
        [
            sys.executable,
            "-m",
            "pip",
            "--python",
            str(venv / "bin/python"),
            "install",
            "--no-index",
            "--find-links",
            str(wheelhouse.resolve()),
            "pip",
        ],
        "bootstrap_pip",
    )
    for command in task["install_config"].get("install", []):
        execute(["bash", "-c", command], "task_install")
    freeze = execute([str(venv / "bin/python"), "-m", "pip", "freeze"], "freeze")
    (output / "dependencies.txt").write_text(freeze)
    return {"python_version": version.strip(), "installed": freeze}


# %% [markdown]
# ## 2. Task installation and checkpoint helpers


# %%


class DependencyWindowExpired(RuntimeError):
    pass


class DependencyCapacityReached(DependencyWindowExpired):
    pass


class SnapshotContentMismatch(RuntimeError):
    pass


def ensure_task_snapshot(task, inputs, roots, config, deadline):
    name = task.get("snapshot_file", "snapshots/" + task["instance_id"] + ".tar")
    for root in roots:
        saved = Path(root) / name
        if saved.is_file():
            if file_sha(saved) != task["snapshot_sha256"]:
                raise SnapshotContentMismatch("Saved source archive differs from the fixed input")
            return saved
    mirror = Path(config["external_data"]["dependency_git_cache_dir"]) / (
        task["repo"].replace("/", "__") + ".git"
    )
    mirror.parent.mkdir(parents=True, exist_ok=True)
    if not mirror.exists():
        dependency_run(deadline, ["git", "init", "--bare", "-q", str(mirror)], check=True)
    present = dependency_run(
        deadline,
        ["git", "--git-dir", str(mirror), "cat-file", "-e", task["base_commit"] + "^{commit}"],
        capture_output=True,
    )
    if present.returncode:
        dependency_run(
            deadline,
            [
                "git",
                "--git-dir",
                str(mirror),
                "fetch",
                "--depth=1",
                "--no-tags",
                "https://github.com/" + task["repo"],
                task["base_commit"] + ":refs/exp005/" + task["base_commit"],
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    output = Path(inputs) / name
    output.parent.mkdir(parents=True, exist_ok=True)
    dependency_run(
        deadline,
        [
            str(Path(config["external_data"]["dependency_archive_git_dir"]) / "source/git"),
            "--git-dir",
            str(mirror),
            "archive",
            "--format=tar.gz",
            "--output",
            str(output),
            task["base_commit"],
        ],
        check=True,
    )
    if file_sha(output) != task["snapshot_sha256"]:
        output.unlink()
        raise SnapshotContentMismatch("Fetched source archive differs from the fixed input")
    print(
        json.dumps(
            {"snapshot_sha256_verified": task["instance_id"], "sha256": task["snapshot_sha256"]}
        ),
        flush=True,
    )
    return output


def prepare_archive_git(config, deadline=None):
    settings = config["external_data"]
    source = Path(settings["dependency_archive_git_dir"]) / "source"
    source.parent.mkdir(parents=True, exist_ok=True)
    if not (source / ".git").is_dir():
        dependency_checked(deadline, ["git", "init", "-q", str(source)])
        dependency_checked(
            deadline,
            [
                "git",
                "-C",
                str(source),
                "fetch",
                "--depth=1",
                "--no-tags",
                "https://github.com/git/git",
                settings["dependency_archive_git_revision"],
            ],
        )
        dependency_checked(
            deadline, ["git", "-C", str(source), "checkout", "--detach", "-q", "FETCH_HEAD"]
        )
    actual = dependency_checked(deadline, ["git", "-C", str(source), "rev-parse", "HEAD"]).strip()
    if actual != settings["dependency_archive_git_revision"]:
        raise ValueError("Archive Git source revision changed")
    binary = source / "git"
    if not binary.is_file():
        print(json.dumps({"archive_git_build_started": actual}), flush=True)
        dependency_run(
            deadline,
            [
                "make",
                "-C",
                str(source),
                "-j" + str(settings["dependency_archive_git_build_workers"]),
                *settings["dependency_archive_git_make_options"],
                "git",
            ],
            check=True,
        )
    version = dependency_checked(deadline, [str(binary), "--version"]).strip()
    if not version.startswith("git version " + settings["dependency_archive_git_version"]):
        raise ValueError("Archive Git version changed")
    print(
        json.dumps(
            {"archive_git_verified": version, "revision": actual, "binary_sha256": file_sha(binary)}
        ),
        flush=True,
    )


def dependency_run(deadline, argv, **kwargs):
    timeout = kwargs.pop("timeout", None)
    deadline_limited = False
    if deadline is not None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise DependencyWindowExpired("Dependency preparation reached its save deadline")
        if timeout is None or remaining < timeout:
            timeout, deadline_limited = remaining, True
    check = kwargs.pop("check", False)
    if kwargs.pop("capture_output", False):
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    started = time.monotonic()
    minimum_free = int(os.environ.get("EXP005_DEPENDENCY_MIN_FREE_BYTES", "0"))
    disk_path = os.environ.get("EXP005_DEPENDENCY_DISK_PATH", "/tmp")
    poll_seconds = float(os.environ.get("EXP005_DEPENDENCY_CAPACITY_POLL_SECONDS", "2"))
    with subprocess.Popen(argv, start_new_session=True, **kwargs) as process:
        try:
            while True:
                if minimum_free and shutil.disk_usage(disk_path).free < minimum_free:
                    raise DependencyCapacityReached("Saved before exhausting Kaggle disk space")
                remaining = None if timeout is None else timeout - (time.monotonic() - started)
                if remaining is not None and remaining <= 0:
                    raise subprocess.TimeoutExpired(argv, timeout)
                wait = remaining
                if minimum_free:
                    wait = poll_seconds if remaining is None else min(poll_seconds, remaining)
                try:
                    stdout, stderr = process.communicate(timeout=wait)
                    break
                except subprocess.TimeoutExpired:
                    if not minimum_free:
                        raise
        except DependencyCapacityReached:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
            if deadline_limited:
                raise DependencyWindowExpired("Saved before the Kaggle session deadline") from None
            raise subprocess.TimeoutExpired(argv, timeout, output=stdout, stderr=stderr) from None
    if check and process.returncode:
        raise subprocess.CalledProcessError(process.returncode, argv, stdout, stderr)
    return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)


def clear_dependency_caches(config):
    settings = config["external_data"]
    for key in (
        "dependency_git_cache_dir",
        "dependency_command_cache_dir",
        "dependency_python_cache_dir",
    ):
        if settings.get(key):
            shutil.rmtree(settings[key], ignore_errors=True)


def dependency_checked(deadline, argv, **kwargs):
    return dependency_run(
        deadline, argv, check=True, capture_output=True, text=True, **kwargs
    ).stdout


def retained_build_requirements(directory):
    """Include static and hook-discovered build dependencies, at their actual versions."""
    requirements = set()
    # pip --no-clean retains isolated build environments, including both overlay
    # and normal prefixes. Do not include the project/dist-info in the source tree.
    for environment in Path(directory).glob("pip-build-env-*"):
        for metadata in environment.rglob("*.dist-info/METADATA"):
            value = Parser().parsestr(metadata.read_text())
            name, version = value.get("Name", ""), value.get("Version", "")
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", name) or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_.+!-]*", version
            ):
                raise ValueError("invalid_build_dependency_metadata")
            requirements.add(name + "==" + version)
    return sorted(requirements)


def prepare_one(task, config, source_inputs, inputs, roots, downloads, uv_env, deadline):
    if task.get("preparation_error"):
        raise ValueError(task["preparation_error"])
    if "pytest" not in task["install_config"]["test_cmd"]:
        raise ValueError("external_test_runner_not_supported")
    match = re.search(r"python_base_(\d)(\d+)", task["install_config"]["base_image_name"])
    if not match:
        raise ValueError("unsupported_python_base_image")
    version = match.group(1) + "." + match.group(2)
    portable = next(
        (
            Path(root) / "interpreters" / version
            for root in roots
            if (Path(root) / "interpreters" / version / "bin/python3").is_file()
        ),
        inputs / "interpreters" / version,
    )
    if not portable.exists():
        dependency_run(
            deadline,
            [
                "uv",
                "python",
                "install",
                "--install-dir",
                str(downloads),
                "--no-bin",
                "--no-registry",
                version,
            ],
            env=uv_env,
            check=True,
        )
        binary = Path(
            dependency_checked(
                deadline,
                ["uv", "python", "find", "--no-project", "--managed-python", version],
                env=uv_env,
            ).strip()
        )
        if not binary.is_relative_to(downloads):
            raise ValueError("unexpected_interpreter_installation")
        shutil.copytree(binary.parents[1], portable, symlinks=False)
    with tempfile.TemporaryDirectory(prefix="exp005-dependencies-") as temporary:
        temporary = Path(temporary)
        workspace = temporary / "workspace"
        snapshot = ensure_task_snapshot(task, inputs, roots, config, deadline)
        restore_snapshot(task, snapshot, workspace)
        venv = temporary / "venv"
        build_temporary = temporary / "pip-build"
        build_temporary.mkdir()
        dependency_run(
            deadline, [str(portable / "bin/python3"), "-m", "venv", str(venv)], check=True
        )
        env = dict(
            os.environ,
            PATH=str(venv / "bin") + os.pathsep + os.environ.get("PATH", ""),
            PYTHONDONTWRITEBYTECODE="1",
            PIP_NO_CLEAN="1",
            TMPDIR=str(build_temporary),
        )
        for command in task["install_config"].get("install", []):
            dependency_run(
                deadline,
                ["bash", "-c", command],
                cwd=workspace,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                timeout=config["external_data"]["install_timeout_seconds"],
            )
        freeze = dependency_checked(
            deadline, [str(venv / "bin/python"), "-m", "pip", "freeze"], cwd=workspace
        )
        requirements = []
        for line in freeze.splitlines():
            if line.startswith(("-e ", "#")) or " @ file:" in line:
                continue
            requirements.append(line)
        requirement_file = temporary / "dependencies.txt"
        requirement_file.write_text("\n".join(requirements) + "\n")
        wheelhouse = inputs / "wheels" / task["instance_id"]
        wheelhouse.mkdir(parents=True, exist_ok=True)
        dependency_run(
            deadline,
            [
                str(venv / "bin/python"),
                "-m",
                "pip",
                "wheel",
                "--wheel-dir",
                str(wheelhouse),
                "-r",
                str(requirement_file),
                "pip",
                "setuptools",
                "wheel",
            ],
            cwd=workspace,
            env=env,
            check=True,
            capture_output=True,
            text=True,
            timeout=config["external_data"]["install_timeout_seconds"],
        )
        build_requirements = retained_build_requirements(build_temporary)
        for requirement in build_requirements:
            # Distinct isolated builds may require different versions of the same
            # backend. Save each wheel without resolving them into one environment.
            dependency_run(
                deadline,
                [
                    str(venv / "bin/python"),
                    "-m",
                    "pip",
                    "wheel",
                    "--no-deps",
                    "--wheel-dir",
                    str(wheelhouse),
                    requirement,
                ],
                cwd=workspace,
                env=env,
                check=True,
                capture_output=True,
                text=True,
                timeout=config["external_data"]["install_timeout_seconds"],
            )
        # An online install is insufficient evidence: replay from the untouched
        # archive and a pip-free venv, with indexes and caches disabled.
        offline_workspace, offline_venv = temporary / "offline-source", temporary / "offline-venv"
        restore_snapshot(task, snapshot, offline_workspace)
        dependency_run(
            deadline,
            [str(portable / "bin/python3"), "-m", "venv", "--without-pip", str(offline_venv)],
            check=True,
        )
        validation_output = inputs / "dependency_installation" / task["instance_id"]
        offline = install_task_offline(
            task,
            offline_venv,
            offline_workspace,
            validation_output,
            wheelhouse,
            config["external_data"],
            runner=partial(dependency_run, deadline),
        )
        result = {
            "instance_id": task["instance_id"],
            "ready": True,
            "python_version": dependency_checked(
                deadline, [str(portable / "bin/python3"), "--version"]
            ).strip(),
            "installed": freeze,
            "requirements": requirements,
            "build_requirements": build_requirements,
            "offline_install_verified": True,
            "offline_installation": offline,
            "files": {
                str(path.relative_to(inputs)): file_sha(path) for path in wheelhouse.glob("*.whl")
            },
        }
        result["files"].update(
            {
                str(path.relative_to(inputs)): file_sha(path)
                for path in validation_output.iterdir()
                if path.is_file()
            }
        )

    return result


def partition_indices(total, partition):
    """Return disjoint indices after excluding verified, already processed ranges."""
    index, count = partition["index"], partition["count"]
    if not 0 <= index < count or total != partition["total_issues"]:
        raise ValueError("Dependency partition does not match the fixed task selection")
    excluded, previous_stop = set(), 0
    for start, stop in partition.get("completed_ranges", []):
        if not 0 <= previous_stop <= start < stop <= total:
            raise ValueError("Completed dependency ranges overlap or are invalid")
        excluded.update(range(start, stop))
        previous_stop = stop
    remaining = [position for position in range(total) if position not in excluded]
    start, stop = len(remaining) * index // count, len(remaining) * (index + 1) // count
    return remaining[start:stop], start, stop, len(remaining)


def partition_tasks(tasks, partition):
    """Partition execution only, after the original global leakage/split checks."""
    if partition is None:
        return tasks, None
    positions, start, stop, remaining = partition_indices(len(tasks), partition)
    identifiers = [task["instance_id"] for task in tasks]
    if len(set(identifiers)) != len(identifiers):
        raise ValueError("Duplicate task identities in dependency selection")
    order = hashlib.sha256(json.dumps(identifiers, ensure_ascii=False).encode()).hexdigest()
    if partition.get("ordered_task_ids_sha256", order) != order:
        raise ValueError("Ordered dependency task identities changed")
    selected = [tasks[position] for position in positions]
    proof = {
        **partition,
        "start": start,
        "stop": stop,
        "ordered_task_ids_sha256": order,
    }
    if "completed_ranges" in partition:
        proof["remaining_issues"] = remaining
    return selected, proof


def materialize(config, inputs, *, source_inputs=None, resume_inputs=(), deadline=None):
    settings = config["external_data"]
    next_source = settings.get("dependency_preparation_next_source_sha256")
    if next_source and settings["dependency_preparation_source_sha256"] != next_source:
        raise ValueError(
            "dependency_repair_requires_new_contract: preserve existing outputs; "
            "prepare a separate repair plan before executing the changed installer"
        )
    inputs = Path(inputs).resolve()
    source_inputs = Path(source_inputs or inputs).resolve()
    inputs.mkdir(parents=True, exist_ok=True)
    manifest_path = inputs / "input_manifest.json"
    source_manifest = json.loads((source_inputs / "input_manifest.json").read_text())
    if source_manifest["revision"] != config["external_data"]["revision"]:
        raise ValueError("input_revision_mismatch")
    for name, expected in source_manifest["files"].items():
        if file_sha(source_inputs / name) != expected:
            raise ValueError("source_input_content_mismatch: " + name)
    rows = [json.loads(line) for line in (source_inputs / "tasks.jsonl").read_text().splitlines()]
    public = [
        json.loads(line) for line in (source_inputs / "public_tasks.jsonl").read_text().splitlines()
    ]
    selection = split_tasks(
        rows,
        public,
        json.loads((source_inputs / "ancestry.json").read_text()),
        config["external_data"],
    )
    tasks, partition = partition_tasks(
        selection["tasks"], config["external_data"].get("dependency_partition")
    )
    roots = [source_inputs, *map(Path, resume_inputs), inputs]
    downloads = Path(config["external_data"]["dependency_python_cache_dir"])
    downloads.mkdir(parents=True, exist_ok=True)
    cache = Path(config["external_data"]["dependency_command_cache_dir"])
    guard_environment = {
        "EXP005_DEPENDENCY_MIN_FREE_BYTES": str(
            config["external_data"]["dependency_min_disk_free_bytes"]
        ),
        "EXP005_DEPENDENCY_DISK_PATH": str(inputs),
        "EXP005_DEPENDENCY_CAPACITY_POLL_SECONDS": str(
            config["external_data"]["dependency_capacity_poll_seconds"]
        ),
        "PIP_CACHE_DIR": str(cache / "pip"),
        "PIP_NO_CACHE_DIR": "1",
        "UV_CACHE_DIR": str(cache / "uv"),
    }
    old_environment = {name: os.environ.get(name) for name in guard_environment}
    uv_env = dict(os.environ, **guard_environment, UV_PYTHON_INSTALL_DIR=str(downloads))
    results, files = [], {}
    metadata_archive = inputs / "source_metadata.tar.gz"
    if config["external_data"].get("dependency_bootstrap_dir"):
        with tarfile.open(metadata_archive, "w:gz", dereference=True) as archive:
            for name in (
                "tasks.jsonl",
                "ancestry.json",
                "public_tasks.jsonl",
                "input_manifest.json",
            ):
                archive.add(source_inputs / name, arcname=name)
        files[metadata_archive.name] = file_sha(metadata_archive)
    print(
        json.dumps(
            {
                "stage": "dependency_preparation_started",
                "total": len(tasks),
                "task_partition": partition,
                "source_manifest_sha256": file_sha(source_inputs / "input_manifest.json"),
            }
        ),
        flush=True,
    )
    finished, next_task, reason = False, None, None

    def checkpoint():
        for path in (inputs / "interpreters").rglob("*"):
            name = str(path.relative_to(inputs))
            if path.is_file() and name not in files:
                files[name] = file_sha(path)
        summary = inputs / "dependency_preparation.json"
        save_json(summary, results)
        files[summary.name] = file_sha(summary)
        manifest = {
            "revision": source_manifest["revision"],
            "preparation_source_sha256": config["external_data"][
                "dependency_preparation_source_sha256"
            ],
            "source_manifest_sha256": file_sha(source_inputs / "input_manifest.json"),
            "processed_issues": len(results),
            "total_issues": len(tasks),
            "task_partition": partition,
            "execution_finished": finished,
            "dependency_preparation_finished": finished,
            "next_task": next_task,
            "stop_reason": reason,
            "disk_free_bytes": shutil.disk_usage(inputs).free,
            "output_bytes": sum(
                path.stat().st_size for path in inputs.rglob("*") if path.is_file()
            ),
            "files": files,
        }
        save_json(manifest_path, manifest)
        print(
            json.dumps(
                {
                    "stage": "dependency_checkpoint",
                    "processed": len(results),
                    "total": len(tasks),
                    "execution_finished": finished,
                    "manifest_sha256": file_sha(manifest_path),
                }
            ),
            flush=True,
        )
        return manifest

    os.environ.update(guard_environment)
    try:
        for task in tasks:
            next_task = task["instance_id"]
            saved = saved_dependency(task, roots, config)
            if saved is not None:
                results.append(saved)
                continue
            if deadline is not None and time.monotonic() >= deadline:
                raise DependencyWindowExpired("Saved before starting the next task")
            output_bytes = sum(path.stat().st_size for path in inputs.rglob("*") if path.is_file())
            if output_bytes >= config["external_data"]["dependency_part_max_bytes"]:
                raise DependencyCapacityReached(
                    "Saved dependency output at the configured part size"
                )
            if (
                shutil.disk_usage(inputs).free
                < config["external_data"]["dependency_start_min_free_bytes"]
            ):
                raise DependencyCapacityReached(
                    "Saved before starting another task with insufficient free disk"
                )
            downloads.mkdir(parents=True, exist_ok=True)
            receipt = inputs / "dependency_receipts" / (task["instance_id"] + ".json")
            try:
                result = prepare_one(
                    task, config, source_inputs, inputs, roots, downloads, uv_env, deadline
                )
            except DependencyWindowExpired:
                shutil.rmtree(inputs / "wheels" / task["instance_id"], ignore_errors=True)
                raise
            except SnapshotContentMismatch:
                raise
            except Exception as error:
                if "No space left on device" in str(error) + str(getattr(error, "stderr", "")):
                    shutil.rmtree(inputs / "wheels" / task["instance_id"], ignore_errors=True)
                    raise DependencyCapacityReached(
                        "Task interrupted by disk pressure; not excluded"
                    ) from error
                result = {"instance_id": task["instance_id"], "ready": False, "reason": str(error)}
                if isinstance(error, subprocess.CalledProcessError):
                    result.update(
                        stdout=error.stdout, stderr=error.stderr, returncode=error.returncode
                    )
                shutil.rmtree(inputs / "wheels" / task["instance_id"], ignore_errors=True)
            finally:
                clear_dependency_caches(config)
            result["preparation_contract_sha256"] = dependency_contract(task, config)
            diagnostic_dir = inputs / "dependency_installation" / task["instance_id"]
            if diagnostic_dir.exists():
                result.setdefault("files", {}).update(
                    {
                        str(path.relative_to(inputs)): file_sha(path)
                        for path in diagnostic_dir.iterdir()
                        if path.is_file()
                    }
                )
            save_json(receipt, result)
            files[str(receipt.relative_to(inputs))] = file_sha(receipt)
            files.update(result.get("files", {}))
            snapshot_name = task.get("snapshot_file")
            if snapshot_name and (inputs / snapshot_name).is_file():
                files[snapshot_name] = file_sha(inputs / snapshot_name)
            results.append(result)
            print(
                json.dumps(
                    {
                        "stage": "task_dependencies",
                        "completed": len(results),
                        "total": len(tasks),
                        "instance_id": task["instance_id"],
                        "ready": result["ready"],
                    }
                ),
                flush=True,
            )
            checkpoint()
        finished, next_task = True, None
    except DependencyWindowExpired as error:
        reason = str(error)
        pending_snapshot = task.get("snapshot_file")
        if pending_snapshot and pending_snapshot not in files:
            (inputs / pending_snapshot).unlink(missing_ok=True)
    finally:
        try:
            manifest = checkpoint()
        finally:
            for name, previous in old_environment.items():
                if previous is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = previous
    return manifest


# %%


def apply_worker_input_plan(value, kind):
    """Narrow only the in-memory worker config; retain the global archive catalog."""
    external = value["external_data"]
    plan = external.get("dependency_worker_input_plans", {}).get(kind)
    if plan is None:
        return
    if plan["partition"] != external["dependency_partitions"][kind]:
        raise ValueError("Packaged worker input partition changed")
    roots = plan["dependency_dirs"]
    expected = plan["dependency_part_manifests"]
    if len(set(roots)) != len(roots) or set(roots) != set(expected):
        raise ValueError("Invalid worker checkpoint selection")
    for root in roots:
        if (
            root not in external["dependency_dirs"]
            or external["dependency_part_manifests"].get(root) != expected[root]
        ):
            raise ValueError("Packaged worker checkpoint SHA changed")
    if value["runtime"]["kaggle"][kind]["kernel_sources"] != plan["kernel_sources"]:
        raise ValueError("Worker config and attached checkpoints disagree")
    external["dependency_dirs"] = list(roots)
    external["dependency_part_manifests"] = dict(expected)


# %% [markdown]
# ## 3. CPU runtime setup


# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Task dependency preparation runs on Kaggle CPU")
    STARTED = time.monotonic()
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    apply_worker_input_plan(CONFIG, "dependencies")
    PARTITION = CONFIG["external_data"].get("dependency_partitions", {}).get("dependencies")
    if PARTITION is not None:
        CONFIG["external_data"]["dependency_partition"] = PARTITION
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "uv==" + CONFIG["external_data"]["dependency_uv_version"],
        ],
        check=True,
    )
    DEADLINE = (
        STARTED
        + CONFIG["runtime"]["notebook_time_limit_hours"] * 3600
        - CONFIG["external_data"]["dependency_deadline_margin_seconds"]
    )
    prepare_archive_git(CONFIG, DEADLINE)
    SOURCE = external_input_view(CONFIG)
    RESUME = verified_dependency_roots(CONFIG)
    OUTPUT = Path.cwd() / "artifacts" / "task_dependencies"
    print(
        json.dumps(
            {
                "dependency_cpu_runtime": {
                    "python": sys.version,
                    "platform": platform.platform(),
                    "cpu_count": os.cpu_count(),
                    "disk_free_bytes": shutil.disk_usage(Path.cwd()).free,
                },
                "source": str(SOURCE),
                "resume_parts": len(RESUME),
            }
        ),
        flush=True,
    )


# %% [markdown]
# ## 4. Prepare task dependencies


# %%
if __name__ == "__main__":
    MANIFEST = materialize(
        CONFIG, OUTPUT, source_inputs=SOURCE, resume_inputs=RESUME, deadline=DEADLINE
    )


# %% [markdown]
# ## 5. Saved progress and manifest


# %%
if __name__ == "__main__":
    print(
        json.dumps(
            {
                "dependency_output": str(OUTPUT),
                "dependency_execution_finished": MANIFEST["execution_finished"],
                "processed_issues": MANIFEST["processed_issues"],
                "manifest_sha256": file_sha(OUTPUT / "input_manifest.json"),
            }
        ),
        flush=True,
    )
