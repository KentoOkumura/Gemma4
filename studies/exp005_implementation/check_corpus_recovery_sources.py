from pathlib import Path
p = Path('experiments/exp005_external_rebench_edit_sft/tests/test_corpus_recovery.py')
s = p.read_text().replace('    m, p = modules.corpus_recovery, modules.data_pipeline\n    source =', '    p = modules.data_pipeline\n    source =', 1)
p.write_text(s)
