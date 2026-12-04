# %% [markdown]
# # exp005_external_rebench_edit_sft: offline training wheel build
# Build the pinned Python 3.12/CUDA stack on a connected CPU runtime.


# %% [markdown]
# ## Contents
# 1. Imports and build helpers
# 2. CPU runtime setup
# 3. Build immutable dependencies
# 4. Verify the saved manifest


# %% [markdown]
# ## 1. Imports and build helpers


# %%
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tomllib
import urllib.request
from pathlib import Path

import yaml

# %%


def link_cuda_runtime(cuda_home):
    """Expose the link name omitted by NVIDIA's versioned runtime wheel."""
    library_dir = Path(cuda_home) / "lib"
    link = library_dir / "libcudart.so"
    if not link.is_file():
        candidates = {
            path.resolve() for path in library_dir.glob("libcudart.so.*") if path.is_file()
        }
        if len(candidates) != 1:
            raise FileNotFoundError("Expected one CUDA runtime library before compiling extensions")
        target = candidates.pop()
        if target.parent != library_dir.resolve():
            raise ValueError("CUDA runtime library escapes the pinned toolkit")
        if link.is_symlink():
            link.unlink()
        link.symlink_to(target.name)
    target = link.resolve()
    if target.parent != library_dir.resolve():
        raise ValueError("CUDA runtime link escapes the pinned toolkit")
    return {
        "link": str(link.relative_to(cuda_home)),
        "target": target.name,
        "sha256": file_sha(target),
    }


def check_cuda_linker(cuda_home, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    executable = output / "cuda-runtime-link-check"
    source = (
        'extern "C" int cudaRuntimeGetVersion(int*);\n'
        "int main() { int version=0; return cudaRuntimeGetVersion(&version); }\n"
    )
    subprocess.run(
        [
            os.environ.get("CXX", "c++"),
            "-x",
            "c++",
            "-",
            "-L" + str(Path(cuda_home) / "lib"),
            "-lcudart",
            "-Wl,-rpath," + str(Path(cuda_home) / "lib"),
            "-o",
            str(executable),
        ],
        input=source,
        text=True,
        check=True,
    )
    subprocess.run([str(executable)], check=True)
    executable.unlink()


def build(config, output):
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError(
            "Build wheels in Python 3.12 with CUDA matching the target training runtime"
        )
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    settings = config["training"]["build"]
    # uv may place Torch's namespace packages in a different environment. Keep
    # compiler, CRT, runtime headers and CCCL together in one CUDA toolkit root.
    toolchain = output.parent / "cuda-toolchain"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-deps",
            "--upgrade",
            "--target",
            str(toolchain),
            *[name + "==" + version for name, version in settings["cuda_packages"].items()],
        ],
        check=True,
    )
    nvidia = toolchain / "nvidia"
    compiler = next(nvidia.rglob("nvcc"), None)
    if compiler is None:
        raise RuntimeError("CUDA compiler was not installed by the pinned wheel")
    cuda_home = compiler.parent.parent
    for header in ("cuda_runtime.h", "cuda_fp16.h", "cccl/cuda/std/cstddef"):
        if not (cuda_home / "include" / header).is_file():
            raise FileNotFoundError("Incomplete CUDA toolchain: " + header)
    runtime_link = link_cuda_runtime(cuda_home)
    check_cuda_linker(cuda_home, output.parent / "cuda-link-check")
    print(json.dumps({"cuda_runtime_link_verified": runtime_link}), flush=True)
    environment = dict(
        os.environ,
        CUDA_HOME=str(cuda_home),
        CPATH=str(cuda_home / "include/cccl") + os.pathsep + os.environ.get("CPATH", ""),
        MAX_JOBS=str(settings["max_jobs"]),
        NVCC_THREADS=str(settings["nvcc_threads"]),
        FLASH_ATTN_CUDA_ARCHS=settings["flash_attention_cuda_archs"],
    )
    revisions = config["training"]["git_revisions"]
    revision = revisions["axolotl"]
    url = (
        "https://raw.githubusercontent.com/axolotl-ai-cloud/axolotl/" + revision + "/pyproject.toml"
    )
    with urllib.request.urlopen(url, timeout=120) as response:
        pyproject = response.read()
    (output / "axolotl_pyproject.toml").write_bytes(pyproject)
    dependencies = tomllib.loads(pyproject.decode())["project"]["dependencies"]
    requirements = [
        *dependencies,
        *(name + "==" + version for name, version in config["training"]["versions"].items()),
        "axolotl @ git+https://github.com/axolotl-ai-cloud/axolotl.git@" + revision,
        "cut-cross-entropy[transformers] @ git+https://github.com/axolotl-ai-cloud/ml-cross-entropy.git@"
        + revisions["cut-cross-entropy"],
    ]
    source = output / "training.in"
    source.write_text("\n".join(requirements) + "\n")
    lock = output / "training.lock"
    subprocess.run(
        [
            "uv",
            "pip",
            "compile",
            str(source),
            "--python-version",
            "3.12",
            "--output-file",
            str(lock),
        ],
        env=environment,
        check=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--verbose",
            "--log",
            str(output / "pip-build.log"),
            "--no-build-isolation",
            "--wheel-dir",
            str(output),
            "-r",
            str(lock),
        ],
        env=environment,
        check=True,
    )
    save_json(
        output / "input_manifest.json",
        {
            "git_revisions": revisions,
            "python": sys.version,
            "platform": sys.platform,
            "cuda_build": settings,
            "cuda_runtime_link": runtime_link,
            "files": {
                path.name: file_sha(path)
                for path in sorted(output.iterdir())
                if path.is_file() and path.name != "input_manifest.json"
            },
        },
    )
    print(
        json.dumps(
            {
                "manifest": str(output / "input_manifest.json"),
                "wheel_count": len(list(output.glob("*.whl"))),
            }
        )
    )


# %%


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


# %% [markdown]
# ## 2. CPU runtime setup


# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("This dependency-build notebook runs on Kaggle CPU")
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("The target training ABI requires Python 3.12")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "uv==0.11.14",
            "setuptools",
            "setuptools-scm",
            "wheel",
            "packaging",
            "ninja",
            "torch==" + CONFIG["training"]["versions"]["torch"],
        ],
        check=True,
    )


# %% [markdown]
# ## 3. Build immutable dependencies


# %%
if __name__ == "__main__":
    OUTPUT = Path.cwd() / "artifacts" / "training_wheels"
    build(CONFIG, OUTPUT)


# %% [markdown]
# ## 4. Verify the saved manifest


# %%
if __name__ == "__main__":
    MANIFEST = json.loads((OUTPUT / "input_manifest.json").read_text())
    for NAME, EXPECTED in MANIFEST["files"].items():
        if file_sha(OUTPUT / NAME) != EXPECTED:
            raise ValueError("Built dependency hash mismatch: " + NAME)
    print(
        json.dumps(
            {
                "training_wheel_count": len(list(OUTPUT.glob("*.whl"))),
                "manifest_sha256": file_sha(OUTPUT / "input_manifest.json"),
            }
        ),
        flush=True,
    )
