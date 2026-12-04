from pathlib import Path
p = Path('studies/exp005_implementation/run_corpus_recovery_20261022.py')
s = p.read_text().replace("assert job['version'] == remote['latest_version'] == 1", "assert job['version'] == remote['latest_version']\n        assert job['version'] in {1, 2}")
s = s.replace("api, job['kernel'], 1, 'artifacts/corpus_recovery/", "api, job['kernel'], job['version'], 'artifacts/corpus_recovery/")
s = s.replace("ART / 'corpus_recovery_v1')", "ART / f'corpus_recovery_v{job[\"version\"]}')")
p.write_text(s)
