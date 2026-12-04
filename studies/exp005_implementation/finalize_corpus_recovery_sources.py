from pathlib import Path
p = Path('studies/exp005_implementation/build_experiment.py')
s = p.read_text()
s = s.replace('                seal_issue(DIRECTORY, ISSUE_CONTRACT, AUDIT, ACCEPTED_EXAMPLES)\n', '')
s = s.replace('        AUDITS.append(AUDIT)\n        EXAMPLES.extend(ACCEPTED_EXAMPLES)', '        seal_issue(DIRECTORY, ISSUE_CONTRACT, AUDIT, ACCEPTED_EXAMPLES)\n        AUDITS.append(AUDIT)\n        EXAMPLES.extend(ACCEPTED_EXAMPLES)', 1)
p.write_text(s)
