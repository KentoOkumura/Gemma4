"""Apply the operational deadline/input fixes and regenerate only the active consumers."""
from pathlib import Path

EXP = Path('experiments/exp005_external_rebench_edit_sft')
p = EXP / 'environment_repair.py'
s = p.read_text().replace('        for issue in tasks:\n            receipt =', '        inventory_files = set()\n        for issue in tasks:\n            receipt =', 1)
needle = '                raise ValueError("Repair receipt identity or file contract mismatch")\n'
s = s.replace(needle, needle + '''            inventory = receipt.get("test_runtime", {}).get("inventory", {})
            for key in ("raw_file", "json_file"):
                if key in inventory:
                    name = inventory[key]
                    if name not in receipt["files"]:
                        raise ValueError("Repair inventory missing from receipt")
                    checked_repair_file(root, name, receipt["files"][name])
                    inventory_files.add(name)
''', 1)
s = s.replace('            place_dependency_input(root / name, view / name, name)', '''            if name in inventory_files:
                # Runtime checks deliberately require real files inside this view.
                target = (view / name).resolve()
                if not target.is_relative_to(view.resolve()):
                    raise ValueError("Repair inventory destination escapes")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(root / name, target)
                checked_repair_file(view, name, manifest["files"][name])
            else:
                place_dependency_input(root / name, view / name, name)''', 1)
p.write_text(s)
p = EXP / 'environment.py'
s = p.read_text().replace('    return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)', '''        except BaseException:
            # The corpus deadline also has to terminate shell descendants.
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise
    return subprocess.CompletedProcess(argv, process.returncode, stdout, stderr)''', 1)
p.write_text(s)
p = EXP / 'data_pipeline.py'
s = p.read_text().replace('def resume_issue(directory, contract):', 'def resume_issue(directory, contract, inherited_contract=None):', 1)
s = s.replace('    if checkpoint["contract"] != contract:', '''    expected = contract
    if inherited_contract is not None:
        if any(contract[key] != inherited_contract[key] for key in ("task", "input")):
            raise ValueError("issue_resume_inherited_identity_mismatch")
        expected = inherited_contract
    if checkpoint["contract"] != expected:''', 1)
p.write_text(s)
p = Path('studies/exp005_implementation/build_experiment.py')
s = p.read_text().replace('"settings", "environment_repair"}', '"settings", "environment_repair", "corpus_recovery", "data_deadline"}')
a = s.index('def build_data():'); b = s.index('\ndef build_train():', a)
build = s[a:b]
build = build.replace("import yaml'''", "import yaml\n\nDATA_STARTED = time.monotonic()'''")
build = build.replace('        markdown("## 5. Setup and input checks"),', '''        code(extract(DIRECTORY / "corpus_recovery.py", ["attach_corpus_recovery", "corpus_config_digest"])),
        code(extract(DIRECTORY / "data_deadline.py", ["CorpusDeadline", "CorpusTimeBudget"])),
        markdown("## 5. Setup and input checks"),''')
build = build.replace('    prepare_official_wheel_input(CONFIG)', '''    CONSUMER_CONFIG_DIGEST = corpus_config_digest(CONFIG)
    DATA_DEADLINE = DATA_STARTED + CONFIG["runtime"]["notebook_time_limit_hours"] * 3600 - CONFIG["training"]["deadline_margin_minutes"] * 60
    prepare_official_wheel_input(CONFIG)''', 1)
build = build.replace('    DATA_STARTED = time.monotonic()\n', '')
build = build.replace('    save_json(OUTPUT / "split_manifest.json", SPLIT)', '''    INHERITED_CONTRACTS = attach_corpus_recovery(CONFIG, OUTPUT, SPLIT, INPUT_MANIFEST, PACKAGE_DIR, CONSUMER_CONFIG_DIGEST)
    save_json(OUTPUT / "split_manifest.json", SPLIT)''', 1)
# Load every saved task before a deadline can skip new work (Sphinx creates a hole).
start = build.index('    ELIGIBLE, EXAMPLES, AUDITS = [], [], []')
end = build.index('        ENVIRONMENT = None', start)
old = build[start:end]
new = '''    ELIGIBLE, EXAMPLES, AUDITS = [], [], []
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
'''
build = build[:start] + new + build[end:]
# Do not append successful-looking records until a complete issue has been sealed.
build = build.replace('            ELIGIBLE.append(TASK)\n            AUDIT["environment_verified"]', '            AUDIT["environment_verified"]')
build = build.replace('                        EXAMPLES.extend(ISSUE_EXAMPLES)\n', '')
build = build.replace('            AUDITS.append(AUDIT)\n', '')
build = build.replace('seal_issue(DIRECTORY, ISSUE_CONTRACT, AUDITS[-1], ACCEPTED_EXAMPLES)', 'seal_issue(DIRECTORY, ISSUE_CONTRACT, AUDIT, ACCEPTED_EXAMPLES)')
start = build.index('        ENVIRONMENT = None')
end = build.index('        print(json.dumps({"stage": "task_result"', start)
body = build[start:end]
build = build[:start] + '''        try:
            with CorpusTimeBudget(DATA_DEADLINE):
''' + ''.join('        ' + line if line.strip() else line for line in body.splitlines(keepends=True)) + '''        except CorpusDeadline:
            print(json.dumps({"stage": "corpus_deadline", "instance_id": TASK["instance_id"], "sealed": False}), flush=True)
            break
        AUDITS.append(AUDIT)
        EXAMPLES.extend(ACCEPTED_EXAMPLES)
        if AUDIT["environment_verified"]:
            ELIGIBLE.append(TASK)
''' + build[end:]
build = build.replace('"completed": INDEX + 1,', '"completed": len(AUDITS), "task_index": INDEX + 1,')
s = s[:a] + build + s[b:]
p.write_text(s)
