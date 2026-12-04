"""Inspect public Kaggle frontend definitions without executing downloaded code."""
from pathlib import Path
import re
import sys
import requests

out = Path(__file__).resolve().parent / 'public_scores'
path = out / 'kaggle_app.js'
if not path.exists():
    html = (out / 'flexonafft__gemma-4-budget-aware-coding-agent-v2.html').read_text()
    src = re.search(r'<script[^>]*src="([^"]*/app\.js[^\"]*)"', html).group(1)
    url = src if src.startswith('http') else 'https://www.kaggle.com' + src
    response = requests.get(url, timeout=45)
    response.raise_for_status()
    path.write_text(response.text)
source = path.read_text()
for term in (sys.argv[1:] or ['bestPublicScore', 'getKernelListDetails', 'getKernelVersion', '.listKernels(', 'tC=', 'tu=']):
    matches = list(re.finditer(re.escape(term), source))
    print('\nTERM', term, 'matches', len(matches))
    for m in matches[:6]:
        print(source[max(0, m.start()-100):m.end()+750])
