# Local notebook evaluation imports the installed package instead of the snapshot for some repos

- archived_at: 2026-10-26T10:24:28Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752672

- Author: Florin Chiroaica
- Posted: 2026-10-25T21:14:17.433Z
- Votes: 0

<p>Observed behaviour (local Kaggle notebook evaluation, subprocess sandbox):
When a temporary diagnostic test that only prints the package <code>__file__</code> is run from inside a fresh copy of a repository snapshot, the test process resolves some packages to the host-installed copy instead of the snapshot copy, while another repo resolves to the snapshot copy.</p>
<p>Steps to reproduce (no model run, no submission, no protected file modified):</p>
<ol>
<li>Extract a repository snapshot to a fresh copy.</li>
<li>In that copy only, add a temporary diagnostic test that only prints the package <code>__file__</code> (it asserts nothing about any fix).</li>
<li>From inside the copy, with no PYTHONPATH set, run:
<code>PYTHONSAFEPATH=1 PYTHONNOUSERSITE=1 python3 -s -m pytest &lt;diagnostic test&gt; -s -p no:cacheprovider</code></li>
<li>Observe the <code>__file__</code> printed from inside the test process.</li>
</ol>
<p>Measured results with that command:</p>
<ul>
<li>For a requests snapshot: requests.<code>__file__</code> = /usr/local/lib/python3.12/dist-packages/requests/<code>__init__.py</code> (version 2.32.4) — the installed copy, not the snapshot copy.</li>
<li>For a rich snapshot: rich.<code>__file__</code> = /usr/local/lib/python3.12/dist-packages/rich/<code>__init__.py</code> — the installed copy, not the snapshot copy. This was confirmed both with the diagnostic test at the copy root and with it under tests/.</li>
<li>For a fastapi snapshot (control): fastapi.<code>__file__</code> = the snapshot copy fastapi/<code>__init__.py</code> — the snapshot copy, not an installed copy.</li>
</ul>
<p>Context from HARNESS_README.md:
The guide describes an editable install step (<code>pip install -e /workspace</code>) in a fresh verification container, separate from the agent-execution container, and Docker as the default sandbox backend. In the local notebook subprocess path I observed, the install steps did not take effect in that way and the test environment inherited the host site-packages.</p>
<p>Question for the organisers:
Does final Kaggle scoring use the Docker backend with the editable install described in HARNESS_README.md, or the same subprocess path used by the local notebook evaluation cell? Clarification would help interpret local results for repos that are also installed in the host environment.</p>
<p>No task solutions and no agent design details are included in this report by design; only the import behaviour, the reproduction steps above, and the backend question.</p>

