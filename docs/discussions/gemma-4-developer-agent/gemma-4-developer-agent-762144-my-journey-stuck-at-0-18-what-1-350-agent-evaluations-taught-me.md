# My journey - Stuck at 0.18: What 1,350 Agent Evaluations Taught Me

- archived_at: 2026-11-28T02:28:15Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/762144

- Author: Moran Zavdi
- Posted: 2026-11-26T20:50:55.497Z
- Votes: 7

<p>Hi everyone,</p>
<p>During the competition, I was seeing public scores around <strong>0.22 and 0.24</strong>, while my strongest main-track submission reached <strong>0.18</strong>. I also saw other competitors discussing inconsistent agent behavior and difficulties reproducing results.</p>
<p>That motivated me to investigate why promising local changes did not reliably improve my competition results—and whether improving an agent’s operational behavior actually helped it solve more tasks.</p>
<p><strong>I might be wrong !!!</strong> but I hope this will help someone somewhere. Links to full article and git repo below. </p>
<p>The study covered <strong>1,350 evaluation episodes on 150 calibration tasks</strong>, with repeated runs across configurations and interventions.</p>
<h2>1. The thinking-budget experiment</h2>
<p>I compared per-turn reasoning budgets of <strong>4,096 and 1,024 tokens</strong>, keeping the adapter, temperature, seed, and task set unchanged.</p>
<table>
<thead>
<tr>
<th>Measurement</th>
<th>4,096-token budget</th>
<th>1,024-token budget</th>
</tr>
</thead>
<tbody>
<tr>
<td>Correct final patches</td>
<td><strong>48/150 — 32.0%</strong></td>
<td><strong>48/150 — 32.0%</strong></td>
</tr>
<tr>
<td>Correct patches with explicit submission</td>
<td>22/150 — 14.7%</td>
<td>28/150 — 18.7%</td>
</tr>
<tr>
<td>Episodes ending at the time budget</td>
<td>85</td>
<td>77</td>
</tr>
<tr>
<td>Episodes ending with a submission</td>
<td>34</td>
<td>45</td>
</tr>
</tbody>
</table>
<p>The shorter budget reduced time-budget endings and increased submissions. However, <strong>nine newly solved tasks were offset by nine regressions</strong>.</p>
<p>Testing the intervention only on previous failures would have missed those regressions.</p>
<h2>2. Comparing behavior and repair accuracy</h2>
<p><img src="https://raw.githubusercontent.com/Aeterna-Data-AI-ML-Research/Kaggle-Gemma-4-Developer-Agent-Competition/main/docs/figures/fig1_wt_vs_strict.jpg" alt="Repair accuracy and strict pass rates across agent configurations"></p>
<p><em>Blue measures correct final patches. Orange measures correct patches that were also explicitly submitted. The green oracle combines three configurations × two seeds and retrospectively selects successful attempts; it is not deployed performance.</em></p>
<p>Submission guards increased strict pass, but the paired comparisons did not establish an improvement in overall repair accuracy.</p>
<p>The tested configurations also had different public leaderboard scores, yet their accuracy differences were not statistically significant on the calibration set. The experiment did not determine how much of that discrepancy came from sampling variability versus differences in evaluation distributions.</p>
<h2>3. What this changed about my evaluation approach</h2>
<p>The results reinforced three practices:</p>
<ul>
<li><strong>Measure correctness separately from execution behavior.</strong> More submissions and fewer timeouts do not automatically mean more correct patches.</li>
<li><strong>Compare configurations on the same tasks.</strong> Track which tasks improve and which regress, alongside the aggregate score.</li>
<li><strong>Treat an oracle as a diagnostic.</strong> Finding a successful attempt retrospectively does not establish that a practical selector can identify it.</li>
</ul>
<h3>Scope</h3>
<p>These findings describe my experiments and do not fully explain other competitors’ experiences. The reasoning-budget comparison used one seed and temperature, and the separate 150-task test split remained sealed.</p>
<p>I’m sharing the negative results and supporting evidence because others may be investigating similar problems.</p>
<p><strong><a href="https://medium.com/meetcyber/when-better-agent-behavior-does-not-improve-accuracy-94b673a05bc3" target="_blank">Full article: When Better Agent Behavior Does Not Improve Accuracy</a></strong></p>
<p><strong><a href="https://github.com/Aeterna-Data-AI-ML-Research/Kaggle-Gemma-4-Developer-Agent-Competition" target="_blank">GitHub: Evaluation evidence and table-reproduction scripts</a></strong></p>
<p>Have you observed similar differences between local evaluation and leaderboard results? Which experiments helped you distinguish reproducible improvements from run-to-run variation?</p>

## Comment 3560046

- Author: 
- Posted: 2026-11-27T00:29:29.000Z
- Votes: 0

[deleted or unavailable]

## Comment 3560052

- Author: 
- Posted: 2026-11-27T00:43:17.080Z
- Votes: 0
- Reply to: 3560046

[deleted or unavailable]

## Comment 3560058

- Author: 
- Posted: 2026-11-27T01:15:53.770Z
- Votes: 0
- Reply to: 3560052

[deleted or unavailable]

