"""Static Gemma 4 ZIP checks. Never import or execute submitted Python files.

Schema/limits are pinned to the official wheels listed in schemas/gemma4-agent.json.
This is a preflight check, not an ADK compile or a model/harness execution.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import stat
import zipfile
import zlib
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import yaml
from jsonschema import Draft202012Validator

MAX_BYTES = 3 * 1024**3
MAX_TEXT_BYTES = 50 * 1024**2
ALLOWED_EXTENSIONS = {".yaml", ".yml", ".md", ".txt", ".py", ".json", ".safetensors"}
YAML_EXTENSIONS = {".yaml", ".yml"}
MODEL = "gemma-4-31b-it-qat-w4a16-ct"
TOOLS = {
    "run_command",
    "submit_patch",
    "get_status",
    "read_file",
    "edit_file",
    "write_file",
    "get_code_neighbors",
    "search_similar_code",
    "get_code_subgraph",
}
SCHEMA_PATH = Path(__file__).parent / "schemas" / "gemma4-agent.json"


@dataclass
class AgentSubmissionReport:
    passed: bool
    submission: str
    submission_sha256: str | None = None
    submission_format: str = "agent_zip"
    validation_scope: str = "static"
    official_compile_checked: bool = False
    file_count: int = 0
    unpacked_bytes: int = 0
    root_config: str | None = None
    agent_count: int = 0
    models: list[str] = field(default_factory=list)
    adapters: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(
        default_factory=lambda: [
            "Static checks only: official ADK compilation, adapter tensor compatibility, "
            "skill execution, model execution and scoring are not checked."
        ]
    )
    validator_versions: dict[str, str] = field(
        default_factory=lambda: {
            "adk_submission": "0.2.13",
            "swegemma": "0.2.10",
        }
    )

    def evidence(self) -> dict[str, Any]:
        return {**asdict(self), "checked_at": datetime.now(UTC).isoformat()}


def safe_path(name: str) -> str:
    if (
        not name
        or "\\" in name
        or "\x00" in name
        or name.startswith("/")
        or re.match(r"^[A-Za-z]:", name)
        or ".." in name.split("/")
    ):
        raise ValueError(f"unsafe archive/reference path: {name!r}")
    return PurePosixPath(name).as_posix()


def resolve_include_path(containing_yaml: str, reference: str) -> str:
    """Match official includes: parent segments are allowed only inside the ZIP."""
    if (
        not reference
        or "\\" in reference
        or "\x00" in reference
        or reference.startswith("/")
        or re.match(r"^[A-Za-z]:", reference)
    ):
        raise ValueError(f"unsafe !include path: {reference!r}")
    parts = list(PurePosixPath(containing_yaml).parent.parts)
    for part in PurePosixPath(reference).parts:
        if part == "..":
            if not parts:
                raise ValueError(f"!include path escapes submission directory: {reference}")
            parts.pop()
        else:
            parts.append(part)
    return safe_path("/".join(parts))


def check_expansion(value: Any) -> None:
    """Bound YAML alias expansion before schema traversal; reject cycles/nonfinite values."""
    nodes = chars = 0

    def visit(item: Any, ancestors: frozenset[int]) -> None:
        nonlocal nodes, chars
        nodes += 1
        if nodes > 50_000:
            raise ValueError("expanded YAML exceeds 50000 nodes")
        if isinstance(item, str):
            chars += len(item.encode("utf-8"))
        if chars > MAX_TEXT_BYTES:
            raise ValueError("expanded YAML exceeds text size limit")
        if isinstance(item, float) and not math.isfinite(item):
            raise ValueError("non-finite number in YAML")
        if isinstance(item, (dict, list)):
            if id(item) in ancestors:
                raise ValueError("cyclic YAML alias")
            children = list(item.keys()) + list(item.values()) if isinstance(item, dict) else item
            for child in children:
                visit(child, ancestors | {id(item)})

    visit(value, frozenset())


def adapter_names(files: dict[str, zipfile.ZipInfo]) -> list[str]:
    """Match official root, PEFT directory and standalone adapter naming."""
    roots: dict[str, str] = {}
    groups: dict[str, str] = {}
    entries: list[tuple[str, str]] = []
    for name in sorted(files):
        path = PurePosixPath(name)
        if not name.startswith("adapters/") or path.suffix.lower() != ".safetensors":
            continue
        if files[name].file_size == 0:
            raise ValueError(f"empty adapter: {name}")
        relative = path.relative_to("adapters")
        if path.parent == PurePosixPath("adapters"):
            roots[path.stem] = name
        elif (
            str(path.parent / "adapter_config.json") in files
            or path.stem == "adapter_model"
            or path.stem.startswith("adapter_model-")
        ):
            groups[str(path.parent)] = str(relative.parent).replace("/", "_")
        else:
            entries.append((path.stem, str(relative.with_suffix("")).replace("/", "_")))
    entries += [(name, name) for name in groups.values()]
    counts = Counter(name for name, _ in entries)
    names = set(roots)
    for name, full_name in entries:
        resolved = full_name if name in names or counts[name] > 1 else name
        if resolved in names:
            raise ValueError(f"adapter name collision: {resolved}")
        names.add(resolved)
    return sorted(names)


def check_archive(archive: zipfile.ZipFile, report: AgentSubmissionReport) -> None:
    files: dict[str, zipfile.ZipInfo] = {}
    seen: set[str] = set()
    for info in archive.infolist():
        name = safe_path(info.filename)
        if name in seen:
            raise ValueError(f"duplicate archive path: {name}")
        seen.add(name)
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)):
            raise ValueError(f"non-regular archive member: {name}")
        if info.flag_bits & 1:
            raise ValueError(f"encrypted archive member: {name}")
        if info.is_dir():
            continue
        if PurePosixPath(name).suffix.lower() not in ALLOWED_EXTENSIONS:
            raise ValueError(f"unsupported file extension: {name}")
        files[name] = info
    report.file_count = len(files)
    report.unpacked_bytes = sum(info.file_size for info in files.values())
    if not files or len(files) > 10_000:
        raise ValueError("ZIP must contain 1..10000 files")
    if report.unpacked_bytes > MAX_BYTES:
        raise ValueError("unpacked ZIP exceeds 3 GiB")
    for name in seen:
        if any(str(parent) in files for parent in PurePosixPath(name).parents):
            raise ValueError(f"file/directory conflict: {name}")
    yamls = [name for name in files if PurePosixPath(name).suffix.lower() in YAML_EXTENSIONS]
    if len(yamls) > 1000:
        raise ValueError("more than 1000 YAML files")
    for name, info in files.items():
        if (name in yamls or name.endswith("/SKILL.md")) and info.file_size > MAX_TEXT_BYTES:
            raise ValueError(f"YAML/skill manifest exceeds 50 MiB: {name}")
        # Stream every member for CRC/size errors without extracting submitted files.
        with archive.open(info) as stream:
            actual = 0
            for chunk in iter(lambda: stream.read(1024**2), b""):
                actual += len(chunk)
                if actual > info.file_size:
                    raise ValueError(f"incorrect uncompressed size: {name}")
        if actual != info.file_size:
            raise ValueError(f"incorrect uncompressed size: {name}")
    root_yamls = [name for name in yamls if "/" not in name]
    report.root_config = next(
        (name for name in ("agent.yaml", "root_agent.yaml") if name in files),
        root_yamls[0] if len(root_yamls) == 1 else None,
    )
    if report.root_config is None:
        raise ValueError("missing or ambiguous root agent YAML; put agent.yaml at ZIP root")
    report.adapters = adapter_names(files)

    def read_text(name: str) -> str:
        if name not in files:
            raise ValueError(f"missing referenced file: {name}")
        if files[name].file_size > MAX_TEXT_BYTES:
            raise ValueError(f"referenced text exceeds 50 MiB: {name}")
        return archive.read(files[name]).decode("utf-8")

    def load_yaml(name: str, stack: tuple[str, ...] = ()) -> Any:
        if name in stack or len(stack) > 10:
            raise ValueError(f"cyclic/deep !include: {name}")

        class Loader(yaml.SafeLoader):
            pass

        def include(loader: Loader, node: yaml.ScalarNode) -> Any:
            target = resolve_include_path(name, loader.construct_scalar(node))
            suffix = PurePosixPath(target).suffix.lower()
            if suffix in YAML_EXTENSIONS:
                return load_yaml(target, (*stack, name))
            if suffix in {".md", ".txt"}:
                return read_text(target)
            raise ValueError(f"unsupported !include extension: {target}")

        Loader.add_constructor("!include", include)
        value = yaml.load(read_text(name), Loader=Loader)
        check_expansion(value)
        return value

    schema = Draft202012Validator(json.loads(SCHEMA_PATH.read_text()))
    models: set[str] = set()
    instruction_chars = 0
    skill_dirs = [
        str(PurePosixPath(name).parent) for name in files if PurePosixPath(name).name == "SKILL.md"
    ]
    if len(skill_dirs) > 1000:
        raise ValueError("more than 1000 skills")
    counts = Counter(PurePosixPath(name).name.replace("_", "-") for name in skill_dirs)
    skills: dict[str, str] = {}
    for directory in skill_dirs:
        name = PurePosixPath(directory).name.replace("_", "-")
        if counts[name] > 1:
            name = directory.replace("/", "-").replace("_", "-")
        if name in skills:
            raise ValueError(f"skill name collision: {name}")
        skills[name] = directory
        size = sum(
            info.file_size
            for path, info in files.items()
            if directory == "." or path.startswith(directory + "/")
        )
        if size > MAX_TEXT_BYTES:
            raise ValueError(f"skill directory exceeds 50 MiB: {directory}")

    def normalize_model(model: str) -> str:
        normalized = model.strip().lower()
        for prefix in ("openai/", "google/", "hosted_vllm/", "custom/"):
            if normalized.startswith(prefix):
                normalized = normalized[len(prefix) :]
        return normalized

    def visit(name: str, ancestors: tuple[str, ...] = ()) -> None:
        nonlocal instruction_chars
        if name in ancestors or len(ancestors) > 50:
            raise ValueError(f"cyclic/deep agent reference: {name}")
        report.agent_count += 1
        if report.agent_count > 500:
            raise ValueError("more than 500 compiled agents")
        config = load_yaml(name)
        if isinstance(config, dict) and config.get("agent_class") is None:
            config["agent_class"] = "LlmAgent"
        error = next(schema.iter_errors(config), None)
        if error:
            detail = "; ".join(item.message for item in error.context) or error.message
            raise ValueError(f"invalid agent schema in {name}: {detail[:1500]}")
        model = config.get("model")
        if model:
            models.add(normalize_model(model))
        adapter = config.get("adapter")
        if adapter and (not model or adapter not in report.adapters):
            raise ValueError(f"missing adapter or explicit base model in {name}: {adapter}")
        if len(config.get("description", "")) > 1_000_000:
            raise ValueError(f"description character limit exceeded: {name}")
        instruction = config.get("instruction", "")
        instruction_chars += len(instruction)
        if len(instruction) > 1_000_000 or instruction_chars > 10_000_000:
            raise ValueError("instruction character limit exceeded")
        if (config.get("max_iterations") or 0) > 500:
            raise ValueError(f"max_iterations exceeds 500: {name}")
        generation = config.get("generate_content_config") or {}
        thinking = generation.get("thinking_config") or {}
        if (generation.get("max_output_tokens") or 0) > 32768:
            raise ValueError(f"max_output_tokens exceeds 32768: {name}")
        if (thinking.get("thinking_budget") or 0) > 32768:
            raise ValueError(f"thinking_budget exceeds 32768: {name}")
        for key, value in config.items():
            if key.endswith("_callbacks") and value:
                raise ValueError(f"no host callback registry configured: {name}: {key}")
        references = list(config.get("sub_agents") or [])
        for tool in config.get("tools") or []:
            if isinstance(tool, str):
                if tool not in TOOLS:
                    raise ValueError(f"unknown host tool: {tool}")
            else:
                references.append(tool["agent_tool"])
        for skill in config.get("skills") or []:
            skill = safe_path(skill)
            candidates = (
                skill,
                PurePosixPath(skill).name,
                PurePosixPath(skill).name.replace("_", "-"),
                skill.replace("/", "-").replace("_", "-"),
            )
            matched = next((skills[key] for key in candidates if key in skills), None)
            if matched is None:
                raise ValueError(f"missing skill manifest: {skill}")
            skill_text = read_text(str(PurePosixPath(matched) / "SKILL.md"))
            instruction_chars += len(skill_text)
            if len(skill_text) > 1_000_000 or instruction_chars > 10_000_000:
                raise ValueError("skill instruction character limit exceeded")
        for reference in references:
            target = safe_path(reference["config_path"])
            local = str(PurePosixPath(name).parent / target)
            # Official 0.2.13 prefers the containing directory, then the ZIP root.
            visit(local if local in files else target, (*ancestors, name))

    visit(report.root_config)
    # Model discovery also checks standalone agent YAMLs outside the reachable tree.
    for name in yamls:
        config = load_yaml(name)
        if (
            isinstance(config, dict)
            and config.get("model")
            and any(key in config for key in ("agent_class", "instruction", "tools", "sub_agents"))
        ):
            if not isinstance(config["model"], str):
                raise ValueError(f"invalid model identifier: {name}")
            models.add(normalize_model(config["model"]))
    report.models = sorted(models)
    if models != {MODEL}:
        raise ValueError(f"declare exactly the permitted base model {MODEL}; found {report.models}")


def validate_agent_zip(path: Path) -> AgentSubmissionReport:
    report = AgentSubmissionReport(passed=False, submission=str(path))
    try:
        if path.suffix.lower() != ".zip":
            raise ValueError("agent_zip submission must have a .zip extension")
        with path.open("rb") as stream:
            report.submission_sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
        with zipfile.ZipFile(path) as archive:
            check_archive(archive, report)
        report.passed = True
    except (
        OSError,
        ValueError,
        RuntimeError,
        RecursionError,
        NotImplementedError,
        zipfile.BadZipFile,
        zlib.error,
        EOFError,
        yaml.YAMLError,
    ) as exc:
        report.errors.append(str(exc))
    return report
