# OOD-45: 45 post-release tasks to check if your agent's local score carries over

- archived_at: 2026-10-26T10:23:54Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750573

- Author: Rodrigo Stachlewski Palma
- Posted: 2026-10-18T23:45:17.154Z
- Votes: 3

<p>Tuning on the 129 public tasks tells you little about unseen repositories, so I built a held-out split: 45 bug fixes from 17 Python projects, merged after the Gemma 4 release, in the swegemma format.</p>
<p>Two things I found while validating it that may affect your local numbers:</p>
<ul>
<li>In a Kaggle notebook the harness installs no task dependencies: the gold patch resolves only 61 of the 104 public tasks there. The dataset ships a runner that fixes this (gold 44/45 on OOD-45).</li>
<li>43 of 45 mined statements carried part of the fix. Each task has the original text and a rewrite as a user report.</li>
</ul>
<p>Dataset: <a href="https://www.kaggle.com/datasets/rodrigospalma/ood45-bugfix-split" target="_blank">https://www.kaggle.com/datasets/rodrigospalma/ood45-bugfix-split</a></p>
<p>Notebook (set <code>USER_SUBMISSION_DIR</code> to your submission): <a href="https://www.kaggle.com/code/rodrigospalma/ood45-evaluate-your-agent" target="_blank">https://www.kaggle.com/code/rodrigospalma/ood45-evaluate-your-agent</a></p>
<p>Feedback and bug reports welcome.</p>

