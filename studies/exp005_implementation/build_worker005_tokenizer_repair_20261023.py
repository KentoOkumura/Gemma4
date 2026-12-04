"""Prepare only worker005; freeze other four bootstrap configs byte-for-byte."""
import ast
import copy
import hashlib
import json
from pathlib import Path

import jupytext
import yaml
import build_experiment as build
import run_corpus_parallel_20261023 as chain
from corpus_parallel import parallel_config_digest

EXP = build.DIRECTORY
ART = EXP / 'artifacts'
KIND = 'data_worker_005'
STAGED = ART / 'worker005_tokenizer_config_20261023.yaml'
FROZEN = EXP / 'assets/corpus_workers_001_004_config_20261023.yaml'
REPORT = ART / 'worker005_tokenizer_repair_build_20261023.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tokenizer_setup_once(source, kind=KIND):
    assignments = [node for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name) and node.value.func.id == 'verified_teacher_tokenizer_input']
    if assignments:
        removed = {line for node in assignments[1:] for line in range(node.lineno - 1, node.end_lineno)}
        return ''.join(line for i, line in enumerate(source.splitlines(keepends=True)) if i not in removed)
    return source.replace('    prepare_official_wheel_input(CONFIG)\n',
        '    TEACHER_TRAIN_TOKENIZER, TEACHER_SERVE_TOKENIZER, TOKENIZER_INPUT_PROOF = verified_teacher_tokenizer_input(\n'
        f'        CONFIG, "{kind}", PACKAGE_DIR / "teacher_tokenizers"\n'
        '    )\n    prepare_official_wheel_input(CONFIG)\n', 1)


def main():
    config = yaml.safe_load((EXP / 'config.yaml').read_text())
    others = {f'data_worker_{i:03d}': sha(EXP / f'{EXP.name}_data_worker_{i:03d}.py') for i in range(1, 5)}
    before_digest = parallel_config_digest(config)
    registration = json.loads((ART / 'teacher_tokenizer_dataset_registration_20261023.json').read_text())
    assert registration['ready'] and registration['private'] and registration['version'] == 1
    manifest = ART / 'tokenizer_input_20261023/tokenizer_manifest.json'
    manifest_data = json.loads(manifest.read_text())
    assert registration['files']['tokenizer_manifest.json']['sha256'] == sha(manifest)
    if not FROZEN.exists():
        assert 'tokenizer_input' not in config['runtime']['kaggle'][KIND]
        FROZEN.parent.mkdir(exist_ok=True)
        FROZEN.write_bytes((EXP / 'config.yaml').read_bytes())
    staged = copy.deepcopy(config)
    for other in others:
        entry = staged['runtime']['kaggle'][other]
        entry['bootstrap_files'] = [p for p in entry['bootstrap_files'] if p != 'config.yaml']
        mapping = {'source': str(FROZEN.relative_to(build.ROOT)), 'destination': 'config.yaml'}
        dependencies = [item for item in entry.get('bootstrap_dependency_files', []) if item['destination'] != 'config.yaml']
        entry['bootstrap_dependency_files'] = [*dependencies, mapping]
    entry = staged['runtime']['kaggle'][KIND]
    entry['model_sources'] = []
    identifier = registration['dataset']
    entry['dataset_sources'] = list(dict.fromkeys([*entry['dataset_sources'], identifier]))
    entry['tokenizer_input'] = {
        'dataset': identifier, 'dataset_version': 1,
        'serving_model': manifest_data['models']['serving'],
        'manifest_sha256': sha(manifest),
        'input_dirs': ['/kaggle/input/datasets/' + identifier, '/kaggle/input/' + identifier.split('/')[1]],
    }
    assert parallel_config_digest(staged) == before_digest
    STAGED.write_text(yaml.safe_dump(staged, allow_unicode=True, sort_keys=False))
    path = EXP / f'{EXP.name}_{KIND}.py'
    source = path.read_text()
    if 'def verified_teacher_tokenizer_input(' not in source:
        marker = '# %% [markdown]\n# ## 5. Setup and input checks'
        assert source.count(marker) == 1
        source = source.replace(marker, build.code(build.extract(EXP / 'tokenizer_input.py')) + marker)
    source = tokenizer_setup_once(source)
    source = source.replace('TOKENIZER = verify_tokenizers(CONFIG["training"]["model_dir"], CONFIG["runtime"]["model_dir"])',
                            'TOKENIZER = verify_tokenizers(TEACHER_TRAIN_TOKENIZER, TEACHER_SERVE_TOKENIZER)')
    if 'save_json(OUTPUT / "tokenizer_input_verification.json"' not in source:
        source = source.replace('    OUTPUT.mkdir(parents=True, exist_ok=True)\n',
            '    OUTPUT.mkdir(parents=True, exist_ok=True)\n    save_json(OUTPUT / "tokenizer_input_verification.json", TOKENIZER_INPUT_PROOF)\n', 1)
    build.write_notebook(KIND, [source])
    notebook = jupytext.read(path)
    jupytext.write(notebook, path.with_suffix('.ipynb'))
    assert all(sha(EXP / f'{EXP.name}_{kind}.py') == expected for kind, expected in others.items())
    report = {'at_jst': chain.now(),
        'kind': KIND, 'source_sha256': sha(path), 'staged_config_sha256': sha(STAGED),
        'original_config_sha256': sha(FROZEN), 'other_worker_source_sha256': others,
        'consumer_config_sha256': before_digest, 'condition_and_plan_unchanged': True,
        'tokenizer_manifest_sha256': sha(manifest), 'dataset_registration_evidence': str(registration['dataset']),
        'additional_retry_pushed': False}
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
