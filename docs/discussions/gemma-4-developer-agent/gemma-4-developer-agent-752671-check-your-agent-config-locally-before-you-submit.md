# Check your agent config locally before you submit

- archived_at: 2026-10-26T10:37:10Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752671

- Author: Zbigniew Kirchner
- Posted: 2026-10-25T20:53:07.504Z
- Votes: 1

<p>With one submission per day and noise of about ±2 tasks, it is hard to tell whether a config change helps. My notebook runs two versions of an agent on the same public tasks, with the same model, harness and budgets as a submission. It grades the patches in a scorer-like sandbox (gold patches pass on 127 of 129 tasks) and shows the results task by task.</p>
<p><strong>Example:</strong> in Budget-Fit (verracodeguacas, Apache 2.0) I set <code>thinking_budget</code> to 0 and compared both versions twice on 12 tasks:</p>
<table>
<thead>
<tr>
<th></th>
<th>thinking on</th>
<th>thinking off</th>
</tr>
</thead>
<tbody>
<tr>
<td>run 1</td>
<td>3/12, 309 s</td>
<td>3/12, 93 s</td>
</tr>
<tr>
<td>run 2</td>
<td>3/12, 276 s</td>
<td>4/12, 104 s</td>
</tr>
</tbody>
</table>
<p>Without thinking the agent is ~3 times faster, but there is no visible difference in the score. On all 129 tasks thinking wins 48 to 23 (Ayush Thakur's run), but on 12 tasks that is less than the noise. The notebook shows the effect on time right away; for the score, it is worth trusting only large differences.</p>
<p><strong>Usage:</strong> GPU L4 ×4, bundle A and bundle B with your change, run all. 12 tasks for two agents take about 1.5 to 2 hours.</p>
<p>Notebook: <a href="https://www.kaggle.com/code/zbigniewkirchner/gemma-4-agent-run-your-agent-locally" target="_blank">https://www.kaggle.com/code/zbigniewkirchner/gemma-4-agent-run-your-agent-locally</a></p>

