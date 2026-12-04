"""Repair cell boundaries; preserve first-run evidence and never push retries."""
import ast
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import jupytext

exp = Path(__file__).resolve().parents[2] / 'experiments/exp005_external_rebench_edit_sft'
sys.path.insert(0, str(exp))
import run_execution as execution

with execution.execution_lock(execution.ARTIFACTS / 'execution.lock'):
    source = exp / 'consolidation_notebook.py'
    code = source.read_text().replace('    # %% [markdown]\n    # ## 3. Copy and verify every file', '    # Copy and verify every file.').replace('    # %% [markdown]\n    # ## 4. Save verification evidence', '    # Save verification evidence.')
    source.write_text(code)
    plan = json.loads((execution.ARTIFACTS / 'dependency_consolidation_plan.json').read_text())
    snapshot = execution.ARTIFACTS / 'consolidation_cell_repair'
    snapshot.mkdir(exist_ok=True)
    for group in plan['groups']:
        path = exp / f"{exp.name}_{group['kind']}.py"
        if group['kind'] in {'deps_merge_001', 'deps_merge_002'}:
            (snapshot / path.name).write_bytes(path.read_bytes())
            (snapshot / path.with_suffix('.ipynb').name).write_bytes(path.with_suffix('.ipynb').read_bytes())
        path.write_text(code.replace('GROUP_ID = "__GROUP__"', f'GROUP_ID = "{group["kind"]}"'))
        notebook = jupytext.read(path)
        combined = '\n\n'.join(c.source for c in notebook.cells if c.cell_type == 'code')
        assert ast.dump(ast.parse(path.read_text()), include_attributes=False) == ast.dump(ast.parse(combined), include_attributes=False)
        jupytext.write(notebook, path.with_suffix('.ipynb'))
    state_path = execution.ARTIFACTS / 'teacher_preparation_state.json'
    state = json.loads(state_path.read_text())
    for kind in ('deps_merge_001', 'deps_merge_002'):
        state['jobs'][kind].update(phase='blocked', block_reason='v1 completed source checks only: indented Jupytext Markdown markers removed copy and verification code; additional retry requires approval')
    # The validator rejected group 003 before the CLI push command was invoked.
    assert state['jobs']['deps_merge_003']['phase'] == 'dispatching'
    state['jobs']['deps_merge_003'] = {'phase': 'pending', 'previous_dispatch': 'package validator rejected before remote push'}
    execution.save(state_path, state)
    execution.save(snapshot / 'evidence.json', {'at': datetime.now(UTC).isoformat(), 'affected': {'deps_merge_001': 1, 'deps_merge_002': 1}, 'remote_status': 'COMPLETE', 'copy_executed': False, 'copied_manifest_proof': False, 'original_saved_parts_modified': False, 'repair': 'Remove indented Jupytext cell markers and require exact Python AST equality between percent source and Notebook code cells', 'validated_notebooks': len(plan['groups']), 'group003': 'local validator rejected before Kaggle CLI push', 'retry_pushed': False})
print('Repaired 31 notebook conversions; groups 001 and 002 blocked; group 003 not remotely pushed')
