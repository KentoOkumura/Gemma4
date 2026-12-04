"""Prepare bounded consolidation notebooks from verified, complete saved parts."""
import json
import sys
from pathlib import Path

exp = Path(__file__).resolve().parents[2] / 'experiments/exp005_external_rebench_edit_sft'
sys.path.insert(0, str(exp))
import run_execution as execution
from consolidate_dependencies import attach_consolidated, build_plan, configure_notebooks

with execution.execution_lock(execution.ARTIFACTS / 'execution.lock'):
    value = execution.config()
    value['runtime']['dependency_consolidation_max_bytes'] = 10 * 1024**3
    state = json.loads((execution.ARTIFACTS / 'dependency_parallel_state.json').read_text())
    plan = build_plan(value, execution.ARTIFACTS / 'kaggle_metadata', state)
    attach_consolidated(value, plan, {
        group['kind']: {'phase': 'verified', 'metadata': {'id': 'planned/' + group['kind']}}
        for group in plan['groups']
    })
    execution.save(execution.ARTIFACTS / 'dependency_consolidation_plan.json', plan)
    configure_notebooks(exp, value, plan)
    execution.write_config(value)
print(json.dumps({'source_parts': len(plan['source_parts']), 'groups': len(plan['groups']), 'processed_issues': plan['processed_issues'], 'plan_sha256': plan['plan_sha256'], 'group_bytes': [g['estimated_bytes'] for g in plan['groups']]}, indent=2))
