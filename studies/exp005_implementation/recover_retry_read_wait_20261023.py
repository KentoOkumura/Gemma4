"""Replace the confirmed stuck local reader once; preserve every retry authorization."""

import ast
import copy
import hashlib
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

import run_partition_retries_20261023 as retries

chain = retries.chain
REPORT = chain.ART / 'input_verification_repair_20261023.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def lock_rows():
    output = subprocess.run(['lslocks', '-o', 'PID,TYPE,MODE,PATH', '--noheadings'],
                            capture_output=True, text=True, check=True).stdout
    return [line.strip() for line in output.splitlines()
            if str(chain.LOCK) in line or str(chain.ART / 'execution.lock') in line]


def main():
    assert not REPORT.exists(), 'One local recovery only; inspect the existing receipt instead'
    checks = Path('/tmp/exp005-input-verification-check.log')
    tests = Path('/tmp/exp005-input-verification-tests.log')
    assert 'All checks passed!' in checks.read_text() and 'already formatted' in checks.read_text()
    match = re.search(r'(\d+) passed in ', tests.read_text())
    assert match and int(match[1]) >= 388 and 'FAILED' not in tests.read_text()
    candidate = chain.ART / 'input_verification_candidates_20261023/build.json'
    assert json.loads(candidate.read_text())['existing_sources_configs_packages_unchanged']
    state_bytes = retries.STATE.read_bytes()
    state = json.loads(state_bytes)
    retries.validate_resume(state)
    pid = state['process_id']
    assert pid == 10334, 'Unexpected controller; do not stop it automatically'
    proc = Path('/proc') / str(pid)
    command = (proc / 'cmdline').read_bytes().decode().replace('\0', ' ').strip()
    assert str(Path(retries.__file__).resolve()) in command
    assert (proc / 'wchan').read_text().strip() == 'wait_woken'
    assert not (proc / 'task' / str(pid) / 'children').read_text().strip()
    assert len(list((proc / 'task').iterdir())) == 1
    locks = lock_rows()
    assert len(locks) == 2 and all(row.split()[0] == str(pid) for row in locks)
    socket_rows = subprocess.run(['ss', '-tinp'], capture_output=True, text=True, check=True).stdout.splitlines()
    sockets = [line + '\n' + socket_rows[i+1] for i, line in enumerate(socket_rows[:-1])
               if f'pid={pid},' in line]
    assert sockets, 'No evidence of the previously observed socket wait'
    sdk = chain.EXP.parents[1] / '.venv/lib/python3.14/site-packages/kagglesdk/kaggle_http_client.py'
    tree = ast.parse(sdk.read_text())
    call = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'call')
    sends = [n for n in ast.walk(call) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and n.func.attr == 'send']
    assert len(sends) == 1 and not any(k.arg == 'timeout' for k in sends[0].keywords)
    before_jobs = copy.deepcopy(json.loads(chain.STATE.read_text())['jobs'])
    report = {'at_jst': chain.now(), 'request': 'Reduce repeated input checks, add progress, investigate local response wait',
        'candidate_build': str(candidate), 'tests_passed': int(match[1]),
        'sdk': {'path': str(sdk), 'sha256': sha(sdk), 'send_line': sends[0].lineno,
                'socket_timeout_argument_absent': True},
        'diagnosis': 'Single local reader held both locks while waiting on HTTPS; SDK read has no deadline. Exact remote-side cause and Python stack were not observed.',
        'before': {'pid': pid, 'command': command, 'state_at_jst': state['at_jst'],
                   'wchan': 'wait_woken', 'children': [], 'locks': locks, 'socket_observation': sockets,
                   'retry_jobs': state['jobs'], 'current_jobs': before_jobs},
        'controller_recovery_attempted': False, 'remote_cancel_performed': False,
        'new_candidate_push_performed': False}
    for source, name in [(checks, 'input_verification_check_20261023.log'),
                         (tests, 'input_verification_tests_20261023.log')]:
        destination = chain.ART / name
        destination.write_bytes(source.read_bytes())
        report[name] = {'path': str(destination), 'sha256': sha(destination)}
    stopped = False
    try:
        os.kill(pid, signal.SIGSTOP)
        stopped = True
        for _ in range(100):
            if re.search(r'^State:\s+T', (proc / 'status').read_text(), re.M):
                break
            time.sleep(0.01)
        else:
            raise RuntimeError('Unable to quiesce local reader')
        assert retries.STATE.read_bytes() == state_bytes, 'Reader state changed; abort recovery'
        assert not (proc / 'task' / str(pid) / 'children').read_text().strip()
        retries.validate_resume(json.loads(retries.STATE.read_text()))
        report['controller_recovery_attempted'] = True
        retries.repair.execution.save(REPORT, report)
        os.kill(pid, signal.SIGTERM)
        os.kill(pid, signal.SIGCONT)
        stopped = False
        for _ in range(100):
            if not proc.exists() or re.search(r'^State:\s+Z', (proc / 'status').read_text(), re.M):
                break
            time.sleep(0.05)
        else:
            raise RuntimeError('Local reader did not exit; do not launch a duplicate')
        assert not lock_rows(), 'Existing lock owner remains; do not launch a duplicate'
        assert json.loads(chain.STATE.read_text())['jobs'] == before_jobs
        assert retries.STATE.read_bytes() == state_bytes
        result = subprocess.run(['uv', 'run', 'python', str(Path(retries.__file__).resolve()),
                                 '--detach', '--resume'], cwd=retries.repair.execution.ROOT,
                                env=retries.repair.execution.ENV, capture_output=True, text=True, check=True)
        report['restart_launcher'] = json.loads(result.stdout)
        report['restarted_at_jst'] = chain.now()
        retries.repair.execution.save(REPORT, report)
    finally:
        if stopped:
            os.kill(pid, signal.SIGCONT)
    print(json.dumps({'evidence': str(REPORT), 'previous_pid': pid,
                      'launcher': report['restart_launcher']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
