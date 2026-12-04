"""Read exact-version counters and local process/lock evidence without mutating jobs."""
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

exp = Path('experiments/exp005_external_rebench_edit_sft')
a = exp / 'artifacts'
metrics = json.loads((exp / 'metrics.json').read_text())
runner = metrics['evidence']['execution'].get('runner', {})
pid = runner.get('process_id')
process = Path(f'/proc/{pid}')
state = json.loads((a / 'teacher_preparation_state.json').read_text()) if (a / 'teacher_preparation_state.json').exists() else {}
rows = []
for kind, job in state.get('jobs', {}).items():
    if job['phase'] == 'pending':
        continue
    log = a / f"kaggle_{kind}_v{job.get('version')}.log"
    text = log.read_text(errors='replace') if log.exists() else ''
    counts = [int(n) for n in re.findall(r'"verified_files":\s*(\d+)', text)]
    rows.append({'kind': kind, 'phase': job['phase'], 'version': job.get('version'), 'verified_files': max(counts, default=None), 'completion_log': '"artifact_copy_finished": true' in text, 'last_line': text.splitlines()[-1][-240:] if text else '', 'manifest_sha256': job.get('manifest_sha256')})
lock_inode = str((a / 'execution.lock').stat().st_ino)
locks = [line for line in Path('/proc/locks').read_text().splitlines() if line.split()[5].endswith(':' + lock_inode)]
children = (process / f'task/{pid}/children')
if '--summary' in sys.argv:
    rows = [row for row in rows if row['phase'] != 'verified']
print(json.dumps({'at': datetime.now(UTC).isoformat(), 'runner': runner, 'process_alive': process.exists(), 'cmdline': (process / 'cmdline').read_bytes().replace(b'\0', b' ').decode() if process.exists() else None, 'children': children.read_text() if children.exists() else None, 'locks': locks, 'phase': state.get('phase'), 'verified_groups': sum(j['phase']=='verified' for j in state.get('jobs', {}).values()), 'total_groups': len(state.get('jobs', {})), 'jobs': rows, 'data': state.get('data')}, indent=2))
