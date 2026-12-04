"""Read the single-use retry state and its process/lock, without dispatching."""
import json
import subprocess
from pathlib import Path

import run_partition_retries_20261023 as retries

state = json.loads(retries.STATE.read_text())
metrics = json.loads((retries.chain.EXP / 'metrics.json').read_text())
pid = state['process_id']
proc = Path('/proc') / str(pid)
locks = subprocess.run(['lslocks', '-o', 'PID,TYPE,MODE,PATH', '--noheadings'], capture_output=True, text=True, check=True).stdout
report = {
    'at_jst': retries.chain.now(), 'state_updated_at_jst': state['at_jst'], 'phase': state['phase'],
    'process_id': pid, 'process_exists': proc.exists(),
    'cmdline': (proc / 'cmdline').read_bytes().decode().replace('\0', ' ').strip() if proc.exists() else None,
    'children': (proc / 'task' / str(pid) / 'children').read_text().strip() if proc.exists() else None,
    'locks': [line.strip() for line in locks.splitlines() if str(retries.chain.LOCK) in line or '/execution.lock' in line],
    'runner': metrics.get('evidence', {}).get('execution', {}).get('runner'),
    'jobs': {kind: {key: job.get(key) for key in ('phase', 'source_version', 'target_version', 'version', 'push_attempted',
            'pushed_at_jst', 'metadata_verified', 'last_source_observation', 'observation', 'reason')}
            for kind, job in state['jobs'].items()},
}
retries.repair.execution.save(retries.chain.ART / 'partition_retries_observation_20261023.json', report)
print(json.dumps(report, ensure_ascii=False, indent=2))
