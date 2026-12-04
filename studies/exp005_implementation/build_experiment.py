"""Build readable self-contained notebooks from the experiment's tested functions."""

from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = "exp005_external_rebench_edit_sft"
DIRECTORY = ROOT / "experiments" / EXP
PARENT = ROOT / "experiments/exp001_budget_fit_baseline"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract(path, names=None):
    source = path.read_text()
    tree = ast.parse(source)
    definitions = {node.name: node for node in tree.body
                   if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    selected = set(definitions) if names is None else set(names)
    while True:
        before = set(selected)
        for name in list(selected):
            selected |= {node.id for node in ast.walk(definitions[name])
                         if isinstance(node, ast.Name) and node.id in definitions}
        if selected == before:
            break
    nodes = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))
             and not (isinstance(node, ast.ImportFrom) and node.module in {
                 "__future__", "data_pipeline", "dependency_inputs", "environment", "training", "evaluation", "settings", "environment_repair", "corpus_recovery", "data_deadline"})]
    nodes += [node for node in tree.body if getattr(node, "name", None) in selected]
    return "\n\n".join(ast.get_source_segment(source, node) for node in nodes) + "\n"


def markdown(title, explanation=""):
    return "# %% [markdown]\n# " + title + "\n" + "".join(
        "# " + line + "\n" for line in explanation.splitlines()) + "\n"


def code(source):
    return "# %%\n" + source.strip() + "\n\n"


def write_notebook(kind, sections):
    source = "\n".join(sections)
    tree = ast.parse(source)
    lines = source.splitlines(keepends=True)
    imports, removed, seen = [], set(), set()
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            if not (isinstance(node, ast.ImportFrom) and node.module == "__future__"):
                imports.append(ast.get_source_segment(source, node))
                removed.update(range(node.lineno - 1, node.end_lineno))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in seen:
                removed.update(range(node.lineno - 1, node.end_lineno))
            seen.add(node.name)
    source = "".join(line for index, line in enumerate(lines) if index not in removed)
    source = source.replace("from __future__ import annotations", "from __future__ import annotations\n"
        + "\n".join(sorted(set(imports))), 1)
    path = DIRECTORY / f"{EXP}_{kind}.py"
    path.write_text(source)
    subprocess.run([str(ROOT / ".venv/bin/ruff"), "check", "--select", "I,F401", "--fix", str(path)], check=True)
    subprocess.run([str(ROOT / ".venv/bin/ruff"), "format", str(path)], check=True)


def config_and_contract():
    config = yaml.safe_load((PARENT / "config.yaml").read_text())
    config["experiment"].update(name=EXP, description="外部実課題の編集操作だけを追加学習して親と比較",
                                route="external_edit_sft", created_at="2026-10-14",
                                notebooks=["data", "train", "inference"])
    config["lineage"] = {"parent": PARENT.name, "hypothesis_id": "HYP-20261014-01",
        "backlog_candidate": "external_rebench_edit_sft",
        "diff_summary": "SWE-rebench V2の編集操作だけでBF16 LoRAを学習。推論はadapter有無だけ変更"}
    config["parent_source"] = {name: sha(PARENT / name) for name in (
        "config.yaml", "requirements.md", "exp001_budget_fit_baseline_inference.py")}
    config["external_data"] = {
        "dataset": "nebius/SWE-rebench-V2", "revision": "10483de0f50fe5da545942705a76c6150171af7f",
        "dataset_license": "CC-BY-4.0", "licenses": ["MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause"],
        "public_tasks_path": "data/raw/tasks.jsonl", "near_min_tokens": 50,
        "ngram_size": 5, "near_jaccard": 0.9, "split_prefix": "20261014:",
        "input_dir": "/kaggle/input/exp005-external-inputs",
        "install_timeout_seconds": 1800, "test_timeout_seconds": 240,
    }
    config["teacher"] = {"max_tokens": 8192, "history": 2, "context_lines": [40, 20, 0]}
    config["training"] = {
        "checkpoint": "google/gemma-4-31B-it-qat-q4_0-unquantized",
        "kaggle_model": "google/gemma-4/transformers/gemma-4-31b-it-qat-q4_0-unquantized/2",
        "model_dir": "/kaggle/input/models/google/gemma-4/transformers/gemma-4-31b-it-qat-q4_0-unquantized/2",
        "tokenizer_dir": config["runtime"]["model_dir"],
        "wheelhouse_dir": "/kaggle/input/exp005-training-wheels",
        "corpus_dir": "/kaggle/input/exp005-edit-corpus",
        "profile": "kaggle", "profiles": {
            "kaggle": {"gpu_name": "L4", "world_size": 4, "minimum_memory_mib": 22000,
                       "accumulation": 4, "fsdp2": True, "cpu_parameter_offload": True},
            "colab": {"gpu_name": "A100", "world_size": 1, "minimum_memory_mib": 79000,
                      "accumulation": 16, "fsdp2": False, "cpu_parameter_offload": False}},
        "rank": 16, "alpha": 32, "dropout": 0.05,
        "target_modules": r"model.language_model.layers.\d+.(?:_checkpoint_wrapped_module.)?(?:self_attn.(?:q|o)_proj|mlp.down_proj)",
        "learning_rate": 0.00005, "betas": [0.9, 0.995], "epsilon": 1e-8,
        "weight_decay": 0, "epochs": 1, "max_tokens": 8192, "effective_batch": 16,
        "warmup_ratio": 0.1, "max_grad_norm": 0.1, "seed": 20261014,
        "save_steps": 100, "save_minutes": 30, "deadline_margin_minutes": 10,
        "job_deadline_unix": None, "resume_from": None,
        "versions": {"torch": "2.13.0", "transformers": "5.18.0", "peft": "0.21.1",
                     "accelerate": "1.15.0", "datasets": "5.0.1", "flash-attn": "2.8.3"},
        "git_revisions": {"axolotl": "65f3d3f4cce73ca782bc85c3b0662aee2b44ccc9",
            "cut-cross-entropy": "f2d026e6961cb4325a6e3d316461235aeeab0ac2"},
    }
    config["comparison"] = {"variants": ["base", "adapter"], "adapter_name": "edit_sft",
        "adapter_dir": "/kaggle/input/exp005-edit-adapter", "repeat_max_public_delta": 3,
        "maximum_repeats": 3, "probability_tolerance": 1e-7,
        "corpus_dir": "/kaggle/input/exp005-edit-corpus"}
    config["reproducibility"].update(seed=20261014, seed_policy="fixed_training_parent_inference",
        parallel_rng_policy="fixed_training_order_sequential_unseeded_parent_inference")
    config["validation"].update(seed=20261014, strategy="public_tasks_and_external_repo_confirm")
    config["overrides"] = {"project_defaults": ["validation.seed", "reproducibility.seed"]}
    config["runtime"].pop("saved_patch_rescoring", None)
    config["runtime"].pop("submission_packaging", None)
    inference = config["runtime"]["kaggle"]["inference"]
    config["runtime"]["kaggle"] = {"inference": inference,
        "data": {**inference, "enable_gpu": False, "enable_internet": False,
                 "machine_shape": None, "model_sources": [config["training"]["kaggle_model"],
                                                          *inference["model_sources"]]},
        "train": {**inference, "enable_gpu": True, "enable_internet": False,
                  "model_sources": [config["training"]["kaggle_model"], *inference["model_sources"]]}}
    config["notes"] = ["公開評価はCVではない。比較・学習結果とユーザー判断は未取得。",
        "外部入力・依存wheel・teacher corpus・adapterを用意してから各Notebookへ添付する。",
        "Colab実行を指定された場合は別途Drive永続化を行う。既定はKaggle。"]
    (DIRECTORY / "config.yaml").write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
    candidate = ROOT / "backlog/external_rebench_edit_sft.md"
    if candidate.exists():
        original = candidate.read_text()
        original = original.replace("../experiments/", "../../experiments/")
        original = original.replace("../docs/", "../../docs/").replace("../AGENTS.md", "../../AGENTS.md")
        original = re.sub(r"(?<=\()KAGGLE_DIRECTION.md", "../../backlog/KAGGLE_DIRECTION.md", original)
        original = original.replace("(public_fix_retrieval.md)", "(../../backlog/public_fix_retrieval.md)")
        contract = f'''# {EXP} 要件と実装方法

## 実験化の入口・引き継ぎ・承認

2026-10-14の依頼原文「external_rebench_edit_sftを実装してください」を、設計済み・未決事項なしの候補の実験化と実装の承認として扱う。上位仮説はHYP-20261014-01、親はexp001_budget_fit_baseline。元候補の全文・判断履歴・根拠を下に保存し、現行の設定はconfig.yamlを正とする。性能比較、実験の採否・完了、公式submissionは実施済みとしない。

## 判断履歴

- 元候補の履歴を下へ欠落なく移行した。
- 2026-10-14: 今回の実装依頼を受領。学習の既定はKaggle L4×4、未決事項なし。実行資源と生成物は実行時に確認する。

## 手法契約

外部の実課題の問題文・修正前コード・過去最大2編集を入力とし、現在のedit_file/write_file呼び出しを予測する。正解から作った読み取りは入力だけに使い、現在のtool_call境界を含む出力tokenだけへ交差エントロピーを掛ける。思考文・空thought境界・過去の編集・tool response・paddingを学習しない。推論は親の指示・全ツール・生成条件・上限を固定する。処理単位は元issueとし、展開前にrepo groupを分離する。

実装区分はstaged-faithful、変更classはmechanism（このリポジトリ内の管理用語）。編集段階の正解再実行を保持し、探索を含む全操作履歴の学習は扱わない。追加学習全般やhidden評価への一般化は、この比較だけでは判断できない。

## 実装方法

- prepare_external_inputs.py: 固定revisionのparquet、forkの元repo、base commitのsnapshot・コードSHA・ライセンスを取得。学習例へ展開する前のmanifestを作る。
- data_pipeline.py: 公開課題とfork・同一issue/PR/commit・同一/近似パッチのgroup統合、80/10/10の分割、後方hunkからの一意編集、公式templateのtoken化とloss mask。
- environment.py: 課題ごとの隔離venvへinstall_configを復元し、空パッチ・参照解・teacherを独立した採点用コピーで確認。依存wheelや指定Python、runnerを復元できない課題は理由を記録してモデル比較前に除く。pytest以外のrunnerは現在の復元処理では実行不成立として記録する。
- training.py / training_plugin.py: AxolotlのGemma4 hybrid attentionとCCE、全60層q/o/down LoRA、全microbatch・全GPUの教師token正規化、各microbatch同期、FP32 AdamW、1 epoch、期限と間隔による完全stepでの保存・再開。
- evaluation.pyとinference Notebook: 親の修復済み評価処理、adapterのpackaging、固定入力での適用確認、外部の確認用課題は同じ公式agent runnerの環境準備だけを課題固有のものへ置換。正解とtest_patchはagentへ渡さない。
- 正のNotebookはpercent形式のPythonから生成し、必要な定義をASTで抽出して自己完結させる。同じ実験のhelper importに依存しない。
- 学習wheelは固定commit・版から別途構築し、wheelのファイルSHAとビルド元revisionを保存する。推論側は親の固定wheelを使う。
- 長い処理はissue単位、評価はrepeat/variant/課題単位で保存する。入力・設定・source・modelのSHAを照合し、一致する完了単位だけ再利用する。分母に未完了やエラーを残す。
- 公開129課題と外部確認用全件を別に集計し、必要時は同じ両条件を合計3回まで比較する。学習条件やepochは追加しない。
- Code competitionのhidden入力処理は公式hostが担当する。本実験は開発評価Notebookであり、提出物作成とsubmissionは別の明示依頼で行う。

## 探索幅とpivot判定

学習1条件・adapter1本、対照の再学習なし。公開で改善3件以内または外部と方向不一致なら合計3回の全件比較。環境・teacher・adapterが不成立なら実装修正し、性能上の反証に数えない。方式・GPU・文脈上限・量子化方式を無断で変えない。

## 再現性・リスク

[再現性方針](../../docs/06_reproducibility.md)と下の元契約に従う。GPU非決定性、公開課題を既に開発に使っている制約、BF16学習と指定4-bit推論の差を区別する。configのparent_sourceで親source/configのSHAを固定し、再開時は入力・分割・教師・重み・設定・sourceの内容を照合する。大きいデータと重みはartifactsまたは外部inputへ保存しGitへ含めない。

## 受け入れ基準

- 対象のcheck-exp、test-exp、validate-exp、戦略索引検証、Jupytext往復確認を通す。
- 外部環境の復元と空パッチ失敗・参照解合格、全編集の再実行・最終差分・teacher合格を確認する。
- 8,192 tokenのbackward、混合長batch、softcap 30、有限loss・非ゼロ勾配・parameter更新、保存・再読込、指定servingでの出力確率差を確認する。未実測の項目は実行証拠に明示する。
- adapterなし/ありの同条件の全件新規生成・採点、欠落範囲と反復変動を報告する。実験の採否・完了はユーザーに判断を仰ぐ。

## 移行元候補の全文（承認前の履歴）

{original}
'''
        (DIRECTORY / "requirements.md").write_text(contract)
    return config


def build_wheels():
    sections = [
        markdown(f"# {EXP}: offline training wheel build",
                 "Build the pinned Python 3.12/CUDA stack on a connected CPU runtime."),
        markdown("## Contents", "1. Imports and build helpers\n2. CPU runtime setup\n"
                 "3. Build immutable dependencies\n4. Verify the saved manifest"),
        markdown("## 1. Imports and build helpers"),
        code("from __future__ import annotations"),
        code(extract(DIRECTORY / "prepare_training_wheels.py", ["build"])),
        code(extract(DIRECTORY / "data_pipeline.py", ["file_sha", "save_json"])),
        markdown("## 2. CPU runtime setup"), code('''
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("This dependency-build notebook runs on Kaggle CPU")
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("The target training ABI requires Python 3.12")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    subprocess.run([sys.executable, "-m", "pip", "install", "uv==0.11.14",
                    "setuptools", "setuptools-scm", "wheel", "packaging", "ninja",
                    "torch==" + CONFIG["training"]["versions"]["torch"]], check=True)
'''),
        markdown("## 3. Build immutable dependencies"), code('''
if __name__ == "__main__":
    OUTPUT = Path.cwd() / "artifacts" / "training_wheels"
    build(CONFIG, OUTPUT)
'''),
        markdown("## 4. Verify the saved manifest"), code('''
if __name__ == "__main__":
    MANIFEST = json.loads((OUTPUT / "input_manifest.json").read_text())
    for NAME, EXPECTED in MANIFEST["files"].items():
        if file_sha(OUTPUT / NAME) != EXPECTED:
            raise ValueError("Built dependency hash mismatch: " + NAME)
    print(json.dumps({"training_wheel_count": len(list(OUTPUT.glob("*.whl"))),
                      "manifest_sha256": file_sha(OUTPUT / "input_manifest.json")}), flush=True)
''')]
    write_notebook("build", sections)


def build_dependencies(kind="dependencies"):
    sections = [
        markdown(f"# {EXP}: external task dependency preparation",
                 "Prepare the original task install commands on connected Kaggle CPU.\n"
                 "Save completed task receipts and resume after the session limit."),
        markdown("## Contents", "1. Imports and immutable input helpers\n"
                 "2. Task installation and checkpoint helpers\n3. CPU runtime setup\n"
                 "4. Prepare task dependencies\n5. Saved progress and manifest"),
        markdown("## 1. Imports and immutable input helpers"),
        code("from __future__ import annotations\nimport platform\nimport time\nimport sys\nimport shutil\nfrom pathlib import Path\nimport yaml"),
        code(extract(DIRECTORY / "data_pipeline.py", ["split_tasks", "file_sha", "save_json"])),
        code(extract(DIRECTORY / "dependency_inputs.py", ["external_input_view", "verified_dependency_roots",
                                                         "saved_dependency", "dependency_contract"])),
        code(extract(DIRECTORY / "environment.py", ["restore_snapshot", "run_checked",
                                                  "install_task_offline"])),
        markdown("## 2. Task installation and checkpoint helpers"),
        code(extract(DIRECTORY / "prepare_external_dependencies.py", ["materialize", "prepare_archive_git"])),
        code(extract(DIRECTORY / "worker_inputs.py", ["apply_worker_input_plan"])),
        markdown("## 3. CPU runtime setup"), code('''
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Task dependency preparation runs on Kaggle CPU")
    STARTED = time.monotonic()
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    apply_worker_input_plan(CONFIG, DEPENDENCY_KIND)
    PARTITION = CONFIG["external_data"].get("dependency_partitions", {}).get(DEPENDENCY_KIND)
    if PARTITION is not None:
        CONFIG["external_data"]["dependency_partition"] = PARTITION
    subprocess.run([sys.executable, "-m", "pip", "install", "uv==" +
                    CONFIG["external_data"]["dependency_uv_version"]], check=True)
    DEADLINE = STARTED + CONFIG["runtime"]["notebook_time_limit_hours"] * 3600 - CONFIG["external_data"]["dependency_deadline_margin_seconds"]
    prepare_archive_git(CONFIG, DEADLINE)
    SOURCE = external_input_view(CONFIG)
    RESUME = verified_dependency_roots(CONFIG)
    OUTPUT = Path.cwd() / "artifacts" / "task_dependencies"
    print(json.dumps({"dependency_cpu_runtime": {"python": sys.version, "platform": platform.platform(),
        "cpu_count": os.cpu_count(), "disk_free_bytes": shutil.disk_usage(Path.cwd()).free},
        "source": str(SOURCE), "resume_parts": len(RESUME)}), flush=True)
'''),
        markdown("## 4. Prepare task dependencies"), code('''
if __name__ == "__main__":
    MANIFEST = materialize(CONFIG, OUTPUT, source_inputs=SOURCE,
                           resume_inputs=RESUME, deadline=DEADLINE)
'''),
        markdown("## 5. Saved progress and manifest"), code('''
if __name__ == "__main__":
    print(json.dumps({"dependency_output": str(OUTPUT),
                      "dependency_execution_finished": MANIFEST["execution_finished"],
                      "processed_issues": MANIFEST["processed_issues"],
                      "manifest_sha256": file_sha(OUTPUT / "input_manifest.json")}), flush=True)
'''),
    ]
    sections = [section.replace("DEPENDENCY_KIND", repr(kind)) for section in sections]
    write_notebook(kind, sections)


def build_data():
    imports = '''from __future__ import annotations
import copy
import glob
import importlib
import importlib.metadata
import os
import platform
import shutil
import subprocess
import sys
import traceback
import time
from pathlib import Path
import yaml

DATA_STARTED = time.monotonic()'''
    sections = [markdown(f"# {EXP}: external task preparation",
        "Replay gold-derived edits with the official tools. Split repositories before expansion."),
        markdown("## Contents", "1. Imports\n2. Input and split helpers\n3. External environment and tools\n"
            "4. Teacher generation helpers\n5. Setup and input checks\n6. Replay tasks\n7. Save corpus and diagnostics"),
        markdown("## 1. Imports"), code(imports), markdown("## 2. Input and split helpers"),
        code(extract(DIRECTORY / "data_pipeline.py", ["split_tasks", "file_sha", "save_json",
                                                     "resume_issue", "seal_issue"])),
        markdown("## 3. External environment and tools"),
        code(extract(DIRECTORY / "environment.py", ["ExternalEnvironment", "official_schemas"])),
        code(extract(DIRECTORY / "offline_wheels.py", ["prepare_official_wheel_input"])),
        code(extract(PARENT / f"{PARENT.name}_inference.py", ["install_offline_wheels"])),
        markdown("## 4. Teacher generation helpers"),
        code(extract(DIRECTORY / "data_pipeline.py", ["replay_teacher"])),
        code(extract(DIRECTORY / "training.py", ["verify_input_manifest", "verify_tokenizers"])),
        code(extract(DIRECTORY / "environment_repair.py", ["attach_verified_repair_inputs"])),
        code(extract(DIRECTORY / "dependency_inputs.py", ["external_input_view", "verified_dependency_roots"])),
        code(extract(DIRECTORY / "corpus_recovery.py", ["attach_corpus_recovery", "corpus_config_digest"])),
        code(extract(DIRECTORY / "data_deadline.py", ["CorpusDeadline", "CorpusTimeBudget"])),
        markdown("## 5. Setup and input checks"), code('''
if __name__ == "__main__":
    PACKAGE_DIR = Path.cwd()
    CONFIG = yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text())
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("First full preparation must run on Kaggle")
    CONSUMER_CONFIG_DIGEST = corpus_config_digest(CONFIG)
    DATA_DEADLINE = DATA_STARTED + CONFIG["runtime"]["notebook_time_limit_hours"] * 3600 - CONFIG["training"]["deadline_margin_minutes"] * 60
    prepare_official_wheel_input(CONFIG)
    install_offline_wheels(CONFIG)
    INPUT = external_input_view(CONFIG)
    verified_dependency_roots(CONFIG)
    attach_verified_repair_inputs(CONFIG)
    INPUT_MANIFEST = verify_input_manifest(INPUT, CONFIG["external_data"]["revision"])
    TOKENIZER = verify_tokenizers(CONFIG["training"]["model_dir"], CONFIG["runtime"]["model_dir"])
    OUTPUT = PACKAGE_DIR / "artifacts" / "corpus"
    RESUME = CONFIG["external_data"].get("resume_dir")
    if RESUME:
        verify_input_manifest(RESUME, CONFIG["external_data"]["revision"])
        if OUTPUT.exists() and any(OUTPUT.iterdir()):
            raise ValueError("corpus_resume_destination_not_empty")
        shutil.copytree(RESUME, OUTPUT, dirs_exist_ok=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    DATA_SESSION_SECONDS = CONFIG["runtime"]["notebook_time_limit_hours"] * 3600
    DATA_ISSUE_LIMIT = (4 * CONFIG["external_data"]["install_timeout_seconds"]
        + 3 * CONFIG["external_data"]["test_timeout_seconds"]
        + CONFIG["training"]["deadline_margin_minutes"] * 60)
    DATA_CONFIG_CONTRACT = copy.deepcopy(CONFIG)
    DATA_CONFIG_CONTRACT["runtime"].pop("kaggle", None)
    DATA_CONFIG_CONTRACT["external_data"].pop("resume_dir", None)
    ROWS = [json.loads(line) for line in (INPUT / "tasks.jsonl").read_text().splitlines()]
    PUBLIC = [json.loads(line) for line in (INPUT / "public_tasks.jsonl").read_text().splitlines()]
    SPLIT = split_tasks(ROWS, PUBLIC, json.loads((INPUT / "ancestry.json").read_text()), CONFIG["external_data"])
    INHERITED_CONTRACTS = attach_corpus_recovery(CONFIG, OUTPUT, SPLIT, INPUT_MANIFEST, PACKAGE_DIR, CONSUMER_CONFIG_DIGEST)
    save_json(OUTPUT / "split_manifest.json", SPLIT)
    print(json.dumps({"split_counts": SPLIT["counts"], "excluded": len(SPLIT["excluded"])}), flush=True)
'''), markdown("## 6. Replay tasks", "Test patches stay in independent grading workspaces."), code('''
if __name__ == "__main__":
    ELIGIBLE, EXAMPLES, AUDITS = [], [], []
    RECORDED = set()
    for TASK in SPLIT["tasks"]:
        DIRECTORY = OUTPUT / "task_audits" / TASK["instance_id"]
        ISSUE_CONTRACT = {"task": digest(TASK), "input": digest(INPUT_MANIFEST),
            "config": digest(DATA_CONFIG_CONTRACT), "source": file_sha(PACKAGE_DIR / "exp005_external_rebench_edit_sft_data.py")}
        CACHED = resume_issue(DIRECTORY, ISSUE_CONTRACT, INHERITED_CONTRACTS.get(TASK["instance_id"]))
        if CACHED is not None:
            AUDITS.append(CACHED[0])
            EXAMPLES.extend(CACHED[1])
            if CACHED[0].get("environment_verified"):
                ELIGIBLE.append(TASK)
            RECORDED.add(TASK["instance_id"])
    print(json.dumps({"stage": "corpus_resume_verified", "retained_issues": len(RECORDED), "teacher_examples": len(EXAMPLES)}), flush=True)
    for INDEX, TASK in enumerate(SPLIT["tasks"]):
        if TASK["instance_id"] in RECORDED:
            continue
        if time.monotonic() - DATA_STARTED >= DATA_SESSION_SECONDS - DATA_ISSUE_LIMIT:
            print("Save partial corpus and resume in the next CPU session", flush=True)
            break
        DIRECTORY = OUTPUT / "task_audits" / TASK["instance_id"]
        DIRECTORY.mkdir(parents=True, exist_ok=True)
        ISSUE_CONTRACT = {"task": digest(TASK), "input": digest(INPUT_MANIFEST),
            "config": digest(DATA_CONFIG_CONTRACT), "source": file_sha(PACKAGE_DIR / "exp005_external_rebench_edit_sft_data.py")}
        try:
            with CorpusTimeBudget(DATA_DEADLINE):
                ENVIRONMENT = None
                ACCEPTED_EXAMPLES = []
                AUDIT = {"instance_id": TASK["instance_id"], "split": TASK["split"],
                         "environment_verified": False}
                try:
                    if TASK.get("preparation_error"):
                        raise RuntimeError(TASK["preparation_error"])
                    ENVIRONMENT = ExternalEnvironment(TASK, INPUT, DIRECTORY, CONFIG["external_data"])
                    ENVIRONMENT.install()
                    EMPTY = ENVIRONMENT.verify("", "empty")
                    GOLD = ENVIRONMENT.verify(TASK["patch"], "gold")
                    AUDIT.update(empty=EMPTY, gold=GOLD)
                    if not EMPTY["fail_to_pass_all_failed"] or not GOLD["resolved"]:
                        raise RuntimeError("empty_or_gold_environment_check_failed")
                    AUDIT["environment_verified"] = True
                    if TASK["split"] in {"train", "dev"}:
                        try:
                            TOOLS = ENVIRONMENT.tools(CONFIG)
                            SCHEMAS = official_schemas(TOOLS, CONFIG["agent"]["tools"])
                            ISSUE_EXAMPLES, REPLAY = replay_teacher(TASK, ENVIRONMENT.workspace, TOOLS, SCHEMAS, TOKENIZER, CONFIG)
                            AUDIT["teacher"] = REPLAY
                            if ISSUE_EXAMPLES:
                                PATCH = subprocess.run(["git", "diff", "HEAD"], cwd=ENVIRONMENT.workspace,
                                    capture_output=True, text=True, check=True).stdout
                                VERIFIED = ENVIRONMENT.verify(PATCH, "teacher")
                                AUDIT["teacher_tests"] = VERIFIED
                                if not VERIFIED["resolved"]:
                                    raise RuntimeError("teacher_tests_failed")
                                ACCEPTED_EXAMPLES = ISSUE_EXAMPLES
                        except Exception as error:
                            AUDIT["teacher_error"] = str(error)
                except Exception as error:
                    AUDIT.update(reason=str(error), traceback=traceback.format_exc())
                finally:
                    if ENVIRONMENT is not None:
                        ENVIRONMENT.close()
        except CorpusDeadline:
            print(json.dumps({"stage": "corpus_deadline", "instance_id": TASK["instance_id"], "sealed": False}), flush=True)
            break
        seal_issue(DIRECTORY, ISSUE_CONTRACT, AUDIT, ACCEPTED_EXAMPLES)
        AUDITS.append(AUDIT)
        EXAMPLES.extend(ACCEPTED_EXAMPLES)
        if AUDIT["environment_verified"]:
            ELIGIBLE.append(TASK)
        print(json.dumps({"stage": "task_result", "completed": len(AUDITS), "task_index": INDEX + 1,
              "total": len(SPLIT["tasks"]), "instance_id": TASK["instance_id"],
              "environment_verified": AUDIT["environment_verified"],
              "reason": AUDIT.get("reason"), "teacher_error": AUDIT.get("teacher_error"),
              "teacher_rejection": AUDIT.get("teacher", {}).get("reason"),
              "teacher_examples": len(ACCEPTED_EXAMPLES)}), flush=True)
'''), markdown("## 7. Save corpus and diagnostics"), code('''
if __name__ == "__main__":
    for NAME in ("train", "dev"):
        ROWS = [row for row in EXAMPLES if row["split"] == NAME]
        (OUTPUT / f"{NAME}.jsonl").write_text("".join(json.dumps(row) + "\\n" for row in ROWS))
    save_json(OUTPUT / "eligible_tasks.json", ELIGIBLE)
    save_json(OUTPUT / "environment_audits.json", AUDITS)
    save_json(OUTPUT / "diagnostics.json", {"raw_counts": SPLIT["counts"],
        "eligible_counts": dict(Counter(row["split"] for row in ELIGIBLE)),
        "example_counts": dict(Counter(row["split"] for row in EXAMPLES)),
        "repositories": len({row["repo"] for row in ELIGIBLE}),
        "teacher_rejections": [row for row in AUDITS if row.get("teacher_error")
                               or row.get("teacher", {}).get("reason")]})
    save_json(OUTPUT / "input_manifest.json", {"revision": CONFIG["external_data"]["revision"],
        "execution_finished": len(AUDITS) == len(SPLIT["tasks"]),
        "processed_issues": len(AUDITS), "expected_issues": len(SPLIT["tasks"]),
        "source_manifest": INPUT_MANIFEST, "config_sha256": file_sha(PACKAGE_DIR / "config.yaml"),
        "files": {str(path.relative_to(OUTPUT)): file_sha(path) for path in OUTPUT.rglob("*")
                  if path.is_file() and path.name != "input_manifest.json"}})
    print((OUTPUT / "diagnostics.json").read_text(), flush=True)
''')]
    write_notebook("data", sections)


def build_train():
    plugin = (DIRECTORY / "training_plugin.py").read_text()
    sections = [markdown(f"# {EXP}: one-epoch BF16 edit LoRA",
        "Fixed QAT checkpoint, q/o/down projections, masked tool-call labels. No control retraining."),
        markdown("## Contents", "1. Imports\n2. Runtime and configuration helpers\n3. Token and model checks\n"
            "4. Distributed training and checkpoint helpers\n5. Setup and input contract\n"
            "6. Prepare the fixed epoch\n7. Train and resume\n8. Adapter export and evidence"),
        markdown("## 1. Imports"), code('''from __future__ import annotations
import copy
import importlib
import json
import os
import sys
import time
from pathlib import Path
import yaml'''), markdown("## 2. Runtime and configuration helpers"),
        code(extract(DIRECTORY / "training.py")),
        code(extract(DIRECTORY / "data_pipeline.py", ["file_sha", "save_json", "validate_edit_supervision"])),
        markdown("## 3. Token and model checks", "Hash every base-model file; do not copy frozen weights into checkpoints."),
        markdown("## 4. Distributed training and checkpoint helpers",
                 "The source below is emitted for worker processes.\nNo sibling module import is required."),
        code("TRAINING_PLUGIN_SOURCE = (\n" + "\n".join("    " + repr(line) + "  # noqa: E501"
            for line in plugin.splitlines(keepends=True)) + "\n)"),
        markdown("## 5. Setup and input contract",
                 "Install verified wheels once, then execute this source in a fresh Python process.\n"
                 "The Notebook waits and relays its logs; the original deadline and all inputs stay fixed."), code('''
RUN_TRAINING = False
if __name__ == "__main__":
    PACKAGE_DIR = Path.cwd()
    CONFIG = yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text())
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Default full training runs on Kaggle; Colab requires an explicit execution destination")
    SOURCE = PACKAGE_DIR / "exp005_external_rebench_edit_sft_train.py"
    PROFILE = CONFIG["training"]["profiles"][CONFIG["training"]["profile"]]
    GPUS = check_training_hardware(PROFILE)
    print(json.dumps({"stage": "training_hardware_verified", "gpus": GPUS}), flush=True)
    if PROFILE["world_size"] * PROFILE["accumulation"] != CONFIG["training"]["effective_batch"]:
        raise ValueError("effective_batch_mismatch")
    RECEIPT = os.environ.get("EXP005_TRAINING_PROCESS_RECEIPT")
    if RECEIPT:
        WHEELS = load_training_process_receipt(CONFIG, SOURCE, RECEIPT)
        RUN_TRAINING = True
    else:
        STARTED = time.time()
        CONFIG["training"]["job_deadline_unix"] = (
            STARTED + CONFIG["runtime"]["notebook_time_limit_hours"] * 3600)
        print(json.dumps({"stage": "training_wheels_verify_start"}), flush=True)
        WHEELS = install_training_wheels(CONFIG)
        launch_fresh_training(CONFIG, SOURCE, WHEELS)

if __name__ == "__main__" and RUN_TRAINING:
    VERSIONS = verify_training_stack(CONFIG)
    print(json.dumps({"stage": "training_packages_verified", "versions": VERSIONS,
                      "pid": os.getpid(), "deadline": CONFIG["training"]["job_deadline_unix"]}), flush=True)
    REPAIRS = apply_training_dependency_repairs(CONFIG, verify_only=True)
    print(json.dumps({"stage": "training_dependency_repairs_verified", "repairs": REPAIRS}), flush=True)
    print(json.dumps({"stage": "training_dependency_supplement_import_start"}), flush=True)
    SUPPLEMENT = verify_training_supplement_imports(CONFIG)
    print(json.dumps({"stage": "training_dependency_supplement_verified", "supplement": SUPPLEMENT}), flush=True)
    print(json.dumps({"stage": "training_accelerate_import_start"}), flush=True)
    ACCELERATE_VERSION = verify_accelerate_imports()
    print(json.dumps({"stage": "training_accelerate_import_verified", "version": ACCELERATE_VERSION}), flush=True)
    print(json.dumps({"stage": "training_vision_runtime_start"}), flush=True)
    VISION = verify_training_vision_runtime(CONFIG)
    print(json.dumps({"stage": "training_vision_runtime_verified", "vision": VISION}), flush=True)
    print(json.dumps({"stage": "training_gemma_import_start"}), flush=True)
    GEMMA_IMPORTS = verify_training_gemma_imports()
    print(json.dumps({"stage": "training_gemma_import_verified", "classes": GEMMA_IMPORTS}), flush=True)
    TOKENIZER = verify_tokenizers(CONFIG["training"]["model_dir"], CONFIG["training"]["tokenizer_dir"])
    print(json.dumps({"stage": "training_tokenizer_verified", "numpy_version":
                      getattr(sys.modules.get("numpy"), "__version__", None)}), flush=True)
    CORPUS = resolve_training_corpus(CONFIG)
    CORPUS_MANIFEST = verify_input_manifest(CORPUS, CONFIG["external_data"]["revision"])
    if not CORPUS_MANIFEST.get("execution_finished"):
        raise RuntimeError("Finish all corpus preparation before training")
    print(json.dumps({"stage": "training_corpus_verified"}), flush=True)
    MODEL_DIR = Path(CONFIG["training"]["model_dir"])
    print(json.dumps({"stage": "training_model_hash_start"}), flush=True)
    MODEL_MANIFEST = {str(path.relative_to(MODEL_DIR)): file_sha(path)
                      for path in sorted(MODEL_DIR.rglob("*")) if path.is_file()}
    if not MODEL_MANIFEST or not any(name.endswith(".safetensors") for name in MODEL_MANIFEST):
        raise FileNotFoundError("Pinned unquantized QAT model weights are missing")
    OUTPUT = PACKAGE_DIR / "artifacts" / "training"
    OUTPUT.mkdir(parents=True, exist_ok=True)
    print(json.dumps({"profile": PROFILE, "gpus": GPUS, "versions": VERSIONS,
                      "training_conditions": 1, "control_retraining": False}), flush=True)
'''), markdown("## 6. Prepare the fixed epoch"), code('''
if __name__ == "__main__" and RUN_TRAINING:
    from datasets import Dataset
    ROWS = [json.loads(line) for line in (CORPUS / "train.jsonl").read_text().splitlines()]
    validate_rows(ROWS, CONFIG["training"]["max_tokens"])
    EDIT_SUPERVISION = validate_edit_supervision(ROWS, TOKENIZER)
    PADDED, REAL_COUNT = pad_epoch(ROWS, CONFIG["training"]["effective_batch"],
                                   TOKENIZER.pad_token_id, CONFIG["training"]["seed"])
    CONFIG["training"]["real_example_count"] = REAL_COUNT
    DATA_DIR = OUTPUT / "tokenized_epoch"
    Dataset.from_list(PADDED).save_to_disk(str(DATA_DIR))
    AXOLOTL = axolotl_config(CONFIG, CONFIG["training"]["profile"], MODEL_DIR,
                            CONFIG["training"]["tokenizer_dir"], DATA_DIR, OUTPUT)
    DEV_ROWS = [json.loads(line) for line in (CORPUS / "dev.jsonl").read_text().splitlines()]
    if DEV_ROWS:
        validate_rows(DEV_ROWS, CONFIG["training"]["max_tokens"])
        DEV_EDIT_SUPERVISION = validate_edit_supervision(DEV_ROWS, TOKENIZER)
        DEV_DIR = OUTPUT / "tokenized_dev"
        Dataset.from_list([{key: row[key] for key in ("input_ids", "attention_mask", "labels")}
                           for row in DEV_ROWS]).save_to_disk(str(DEV_DIR))
        AXOLOTL["test_datasets"] = [{"path": str(DEV_DIR), "type": None, "split": "train"}]
        AXOLOTL["eval_strategy"] = "epoch"
        AXOLOTL["load_best_model_at_end"] = False
    SUPERVISION_PROOF = {
        "stage": "training_edit_supervision_verified",
        "train": EDIT_SUPERVISION, "dev": DEV_EDIT_SUPERVISION,
        "corpus_manifest_sha256": file_sha(CORPUS / "input_manifest.json"),
        "resume_from": CONFIG["training"]["resume_from"],
    }
    save_json(OUTPUT / "edit_supervision_verification.json", SUPERVISION_PROOF)
    print(json.dumps(SUPERVISION_PROOF), flush=True)
    CONTRACT = checkpoint_contract(CONFIG, CORPUS_MANIFEST, MODEL_MANIFEST)
    CONTRACT["source_sha256"] = file_sha(PACKAGE_DIR / "exp005_external_rebench_edit_sft_train.py")
    CONTRACT["tokenizer_files"] = {name: file_sha(Path(CONFIG["training"]["tokenizer_dir"]) / name)
        for name in ("tokenizer.json", "tokenizer_config.json", "chat_template.jinja")}
    CONTRACT["wheel_manifest"] = WHEELS
    CONTRACT["dependency_repairs"] = REPAIRS
    save_json(OUTPUT / "runtime.json", {"gpus": GPUS, "versions": VERSIONS,
        "dependency_repairs": REPAIRS,
        "real_examples": REAL_COUNT, "padded_examples": len(PADDED) - REAL_COUNT,
        "optimizer_steps": training_steps(REAL_COUNT, CONFIG["training"]["effective_batch"]),
        "model_manifest": MODEL_MANIFEST, "wheel_manifest": WHEELS})
'''), markdown("## 7. Train and resume", "Save only at complete optimizer steps; a deadline stop does not produce a final adapter claim."),
        code('''
if __name__ == "__main__" and RUN_TRAINING:
    COMPLETION = launch_training(CONFIG, AXOLOTL, TRAINING_PLUGIN_SOURCE, CONTRACT, OUTPUT)
    print(json.dumps(COMPLETION), flush=True)
'''), markdown("## 8. Adapter export and evidence"), code('''
if __name__ == "__main__" and RUN_TRAINING and COMPLETION["epoch_complete"]:
    import torch
    from peft import LoraConfig
    from safetensors.torch import load_file, save_file
    ADAPTER = OUTPUT / "adapter_model.safetensors"
    ADAPTER_CONFIG = OUTPUT / "adapter_config.json"
    LoraConfig.from_pretrained(str(OUTPUT))
    STATE = load_file(str(ADAPTER), device="cpu")
    if not STATE or not all(torch.isfinite(value).all() for value in STATE.values()):
        raise RuntimeError("Exported adapter has missing or nonfinite weights")
    ROUNDTRIP = OUTPUT / "adapter_roundtrip.safetensors"
    save_file(STATE, str(ROUNDTRIP))
    RELOADED = load_file(str(ROUNDTRIP), device="cpu")
    if any(not torch.equal(value, RELOADED[name]) for name, value in STATE.items()):
        raise RuntimeError("Adapter tensor roundtrip failed")
    ROUNDTRIP.unlink()
    save_json(OUTPUT / "adapter_manifest.json", {"epoch_complete": True, "reload_verified": True,
        "serving_probability_check": "pending_inference", "training": COMPLETION,
        "files": {path.name: file_sha(path) for path in (ADAPTER, ADAPTER_CONFIG)},
        "contract_sha256": file_sha(OUTPUT / "exp005_contract.json")})
    print((OUTPUT / "adapter_manifest.json").read_text(), flush=True)
elif __name__ == "__main__" and RUN_TRAINING:
    save_json(OUTPUT / "resume_required.json", COMPLETION)
    print(json.dumps({"resume_required": COMPLETION}), flush=True)
''')]
    write_notebook("train", sections)


def build_inference():
    parent_source = PARENT / f"{PARENT.name}_inference.py"
    helpers = extract(parent_source, ["check_gpus", "install_offline_wheels", "prepare_test_environment",
        "load_public_tasks", "reuse_environment_audit", "package_agent", "begin_attempt",
        "primary_record", "evaluate_one", "make_eval_config", "inference_task", "save_exception",
        "run_sync", "utc_now", "hash_tree", "atomic_json", "stop_server_preserving_log",
        "check_environment_one"])
    sections = [markdown(f"# {EXP}: paired task resolution evaluation",
        "Parent generation and repaired grading, fresh predictions in both conditions."),
        markdown("## Contents", "1. Imports\n2. Parent packaging and offline runtime\n"
            "3. Parent task, checkpoint, grading and trace helpers\n4. External environment and adapter helpers\n"
            "5. Setup and contract checks\n6. Start serving and verify adapter\n"
            "7. Generate and grade every public and confirmation task\n8. Paired readout and repeats"),
        markdown("## 1. Imports"), code("from __future__ import annotations"),
        markdown("## 2. Parent packaging and offline runtime"),
        code(extract(DIRECTORY / "offline_wheels.py", ["prepare_official_wheel_input"])),
        markdown("## 3. Parent task, checkpoint, grading and trace helpers",
                 "These definitions are extracted unchanged from the pinned parent source."), code(helpers),
        markdown("## 4. External environment and adapter helpers"),
        code(extract(DIRECTORY / "environment.py", ["ExternalEnvironment"])),
        code(extract(DIRECTORY / "evaluation.py")),
        code(extract(DIRECTORY / "data_pipeline.py", ["paired_readout", "file_sha", "save_json"])),
        code(extract(DIRECTORY / "training.py", ["verify_input_manifest"])),
        code(extract(DIRECTORY / "environment_repair.py", ["attach_verified_repair_inputs"])),
        code(extract(DIRECTORY / "dependency_inputs.py", ["external_input_view", "verified_dependency_roots"])),
        markdown("## 5. Setup and contract checks"), code('''
if __name__ == "__main__":
    PACKAGE_DIR = Path.cwd()
    CONFIG = yaml.safe_load((PACKAGE_DIR / "config.yaml").read_text())
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full paired evaluation must run on Kaggle")
    GPUS = check_gpus(CONFIG)
    EVALUATION_STARTED = time.monotonic()
    prepare_official_wheel_input(CONFIG)
    VERSIONS = install_offline_wheels(CONFIG)
    OUTPUT = PACKAGE_DIR / "artifacts" / "comparison"
    OUTPUT.mkdir(parents=True, exist_ok=True)
    METRICS_PATH = PACKAGE_DIR / "metrics.json"
    TASKS = load_public_tasks(CONFIG)
    CORPUS = Path(CONFIG["comparison"]["corpus_dir"])
    CORPUS_MANIFEST = verify_input_manifest(CORPUS, CONFIG["external_data"]["revision"])
    EXTERNAL_INPUT = external_input_view(CONFIG)
    verified_dependency_roots(CONFIG)
    attach_verified_repair_inputs(CONFIG)
    INPUT_MANIFEST = verify_input_manifest(EXTERNAL_INPUT, CONFIG["external_data"]["revision"])
    CONFIRM = [row for row in json.loads((CORPUS / "eligible_tasks.json").read_text())
               if row["split"] == "confirm"]
    if not CONFIRM:
        raise ValueError("No environment-verified external confirmation tasks")
    CONFIG_CONTRACT = copy.deepcopy(CONFIG)
    CONFIG_CONTRACT["runtime"].pop("kaggle", None)
    CONFIG_CONTRACT["runtime"].pop("gpu_session_limit_seconds", None)
    CONFIG_CONTRACT["runtime"]["resume_dir"] = None
    CONTRACT = {"config": CONFIG_CONTRACT, "corpus": CORPUS_MANIFEST,
        "external_inputs": INPUT_MANIFEST, "parent_source": CONFIG["parent_source"],
        "source_sha256": file_sha(PACKAGE_DIR / "exp005_external_rebench_edit_sft_inference.py"),
        "public_ids": [task.instance_id for task in TASKS],
        "confirm_ids": [row["instance_id"] for row in CONFIRM],
        "adapter_manifest": json.loads((Path(CONFIG["comparison"]["adapter_dir"]) / "adapter_manifest.json").read_text()),
        "model_files": hash_tree(CONFIG["runtime"]["model_dir"])}
    initialize_comparison(OUTPUT, CONTRACT, CONFIG["runtime"]["resume_dir"])
    prepare_test_environment(CONFIG, OUTPUT)
    reuse_environment_audit(CONFIG, OUTPUT, TASKS)
    SESSION = utc_now().replace(":", "-")
    print(json.dumps({"public": len(TASKS), "external_confirmation": len(CONFIRM),
                      "variants": CONFIG["comparison"]["variants"]}), flush=True)
'''), markdown("## 6. Start serving and verify adapter"), code('''
if __name__ == "__main__":
    import litellm
    from adk_submission import VllmConfig, VllmServer, discover_adapters
    from swegemma.config import ALLOWED_ADAPTER_EXTENSIONS
    litellm.drop_params = True
    AGENTS = {}
    for VARIANT in CONFIG["comparison"]["variants"]:
        AGENTS[VARIANT], _ = package_variant(CONFIG, OUTPUT / ("agent_" + VARIANT), VARIANT, package_agent)
    ADAPTERS = discover_adapters(str(AGENTS["adapter"]), adapter_extensions=ALLOWED_ADAPTER_EXTENSIONS)
    SERVER = VllmServer(VllmConfig(model=CONFIG["runtime"]["model_dir"], **CONFIG["runtime"]["vllm"]),
                        adapter_manifest=ADAPTERS)
    SERVER.log_path = str(OUTPUT / "vllm.log")
    SERVER.start()
    MODELS = SERVER.create_model_registry(aliases=[CONFIG["model"]["name"]], model_prefix="openai/", api_key="EMPTY")
    try:
        EFFECT = probability_check(f"http://127.0.0.1:{CONFIG['runtime']['vllm']['port']}/v1",
            CONFIG["runtime"]["model_dir"], CONFIG["comparison"]["adapter_name"],
            CONFIG["comparison"]["probability_tolerance"])
        save_json(OUTPUT / "adapter_probability_check.json", EFFECT)
    except BaseException:
        stop_server_preserving_log(SERVER, OUTPUT)
        raise
'''), markdown("## 7. Generate and grade every public and confirmation task"), code('''
if __name__ == "__main__":
    from swegemma.models import Task
    READOUTS = []
    try:
        for REPEAT in range(1, CONFIG["comparison"]["maximum_repeats"] + 1):
            RECORDS = {}
            for VARIANT in CONFIG["comparison"]["variants"]:
                RUN = OUTPUT / f"repeat_{REPEAT:02d}" / VARIANT
                RUN.mkdir(parents=True, exist_ok=True)
                RECORDS[VARIANT] = {"public": [], "confirm": []}
                for INDEX, TASK in enumerate(TASKS, 1):
                    check_evaluation_window(CONFIG, EVALUATION_STARTED)
                    SAVED = primary_record(RUN, TASK)
                    if SAVED["state"] == "unattempted":
                        DIRECTORY = begin_attempt(RUN, TASK, session=SESSION)
                        seal_comparison(OUTPUT)
                        try:
                            evaluate_one(CONFIG, TASK, MODELS, ADAPTERS, AGENTS[VARIANT], DIRECTORY, INDEX, len(TASKS))
                        except Exception as error:
                            save_exception(DIRECTORY, TASK, error)
                        seal_comparison(OUTPUT)
                    RECORD = primary_record(RUN, TASK)
                    RECORDS[VARIANT]["public"].append({"instance_id": TASK.instance_id,
                        "resolved": RECORD.get("resolved", False), "state": RECORD["state"]})
                for INDEX, ROW in enumerate(CONFIRM, 1):
                    check_evaluation_window(CONFIG, EVALUATION_STARTED, external=True)
                    TASK = Task(**{key: value for key, value in ROW.items()
                                   if key in Task.__dataclass_fields__})
                    SAVED = primary_record(RUN, TASK, mode="external")
                    if SAVED["state"] == "unattempted":
                        DIRECTORY = begin_attempt(RUN, TASK, mode="external", session=SESSION)
                        seal_comparison(OUTPUT)
                        ENVIRONMENT = None
                        try:
                            ENVIRONMENT = ExternalEnvironment(ROW, EXTERNAL_INPUT, DIRECTORY, CONFIG["external_data"])
                            ENVIRONMENT.install()
                            RUNNER, RUNNER_SHA = external_runner(ENVIRONMENT)
                            EVAL_CONFIG = make_eval_config(CONFIG, MODELS, ADAPTERS, AGENTS[VARIANT], DIRECTORY)
                            PATCH, ERROR, TRACE = run_sync(RUNNER, ENVIRONMENT.manager, EVAL_CONFIG,
                                inference_task(TASK), ENVIRONMENT.snapshot, task_index=INDEX, total_tasks=len(CONFIRM))
                            (DIRECTORY / "agent.patch").write_text(PATCH)
                            from swegemma.harness.verification import save_trace_artifact
                            save_trace_artifact(TRACE, DIRECTORY, TASK.instance_id)
                            VERIFICATION = ENVIRONMENT.verify(PATCH, "model")
                            atomic_json(DIRECTORY / "result.json", {"instance_id": TASK.instance_id,
                                "repo": TASK.repo, "resolved": bool(VERIFICATION["resolved"] and not ERROR),
                                "state": "completed", "error": ERROR, "tests": VERIFICATION,
                                "official_runner_sha256": RUNNER_SHA})
                        except Exception as error:
                            save_exception(DIRECTORY, TASK, error)
                        finally:
                            if ENVIRONMENT is not None:
                                ENVIRONMENT.close()
                        seal_comparison(OUTPUT)
                    RECORD = primary_record(RUN, TASK, mode="external")
                    RECORDS[VARIANT]["confirm"].append({"instance_id": TASK.instance_id,
                        "resolved": RECORD.get("resolved", False), "state": RECORD["state"]})
            PUBLIC_RESULT = paired_readout(RECORDS["base"]["public"], RECORDS["adapter"]["public"],
                                           [task.instance_id for task in TASKS])
            EXTERNAL_RESULT = paired_readout(RECORDS["base"]["confirm"], RECORDS["adapter"]["confirm"],
                                             [row["instance_id"] for row in CONFIRM])
            DECISION = comparison_decision(PUBLIC_RESULT, EXTERNAL_RESULT, REPEAT, CONFIG)
            READOUTS.append({"repeat": REPEAT, "public": PUBLIC_RESULT,
                             "external": EXTERNAL_RESULT, "decision": DECISION})
            save_json(OUTPUT / "paired_results.json", READOUTS)
            seal_comparison(OUTPUT)
            print(json.dumps(READOUTS[-1]), flush=True)
            if DECISION["action"] != "repeat_both_conditions_all_tasks":
                break
    except EvaluationWindowExpired as error:
        PARTIAL = {}
        for VARIANT in CONFIG["comparison"]["variants"]:
            RUN = OUTPUT / f"repeat_{REPEAT:02d}" / VARIANT
            PARTIAL[VARIANT] = {"public": [primary_record(RUN, task) for task in TASKS], "confirm": []}
            for ROW in CONFIRM:
                TASK = Task(**{key: value for key, value in ROW.items()
                               if key in Task.__dataclass_fields__})
                PARTIAL[VARIANT]["confirm"].append(primary_record(RUN, TASK, mode="external"))
        READOUTS.append({"repeat": REPEAT, "partial": True, "reason": str(error),
            "public": paired_readout(PARTIAL["base"]["public"], PARTIAL["adapter"]["public"],
                                     [task.instance_id for task in TASKS]),
            "external": paired_readout(PARTIAL["base"]["confirm"], PARTIAL["adapter"]["confirm"],
                                       [row["instance_id"] for row in CONFIRM])})
        save_json(OUTPUT / "paired_results.json", READOUTS)
        print(json.dumps(READOUTS[-1]), flush=True)
    finally:
        stop_server_preserving_log(SERVER, OUTPUT)
        seal_comparison(OUTPUT)
'''), markdown("## 8. Paired readout and repeats"), code('''
if __name__ == "__main__":
    METRICS = json.loads(METRICS_PATH.read_text())
    METRICS.setdefault("evidence", {})["paired_evaluation"] = {
        "readouts": READOUTS, "corpus_manifest_sha256": file_sha(CORPUS / "input_manifest.json"),
        "source_sha256": CONTRACT["source_sha256"], "gpus": GPUS}
    atomic_json(METRICS_PATH, METRICS)
    print(json.dumps({"evidence": str(OUTPUT / "paired_results.json"),
                      "user_judgment": "pending"}), flush=True)
''')]
    write_notebook("inference", sections)


if __name__ == "__main__":
    current = yaml.safe_load((DIRECTORY / "config.yaml").read_text())
    if (ROOT / "backlog/external_rebench_edit_sft.md").exists() or not current.get("external_data"):
        current = config_and_contract()
    for name, expected in current["parent_source"].items():
        if sha(PARENT / name) != expected:
            raise ValueError("Pinned parent source changed: " + name)
    build_wheels()
    current["external_data"].setdefault("dependency_uv_version", "0.11.14")
    (DIRECTORY / "config.yaml").write_text(yaml.safe_dump(current, allow_unicode=True, sort_keys=False))
    for kind in ("dependencies", *current["external_data"].get("dependency_partitions", {})):
        build_dependencies(kind)
    build_data()
    build_train()
    build_inference()
