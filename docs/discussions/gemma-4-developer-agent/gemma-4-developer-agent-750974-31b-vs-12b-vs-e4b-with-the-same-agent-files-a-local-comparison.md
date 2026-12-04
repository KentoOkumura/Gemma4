# 31B vs 12B vs E4B with the same agent files: a local comparison

- archived_at: 2026-10-26T10:23:45Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750974

- Author: Dmitrii Gluzdov
- Posted: 2026-10-20T11:01:52.730Z
- Votes: 17

<p>Since the 12B, E4B and E2B models were added, I wanted to know whether a smaller, faster model could do better within the time budget. I ran the same agent files (the public <a href="https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent" target="_blank">Budget-Fit configuration</a> by verracodeguacas) on the permitted models and changed only the model and the time limit per task.</p>
<p><strong>Setup:</strong> 31 tasks from four public repositories I had not used before, the official serving stack, one A100.</p>
<table>
<thead>
<tr>
<th>Model and setup</th>
<th>Tasks solved (of 31)</th>
<th>Average time per task</th>
<th>Runs that submitted a patch</th>
</tr>
</thead>
<tbody>
<tr>
<td>31B, 8-minute limit per task (as published)</td>
<td>9 and 11 (two runs)</td>
<td>5.4 min</td>
<td>81–84%</td>
</tr>
<tr>
<td>12B, 8-minute limit</td>
<td>4</td>
<td>6.2 min</td>
<td>42%</td>
</tr>
<tr>
<td>12B, 5-minute limit</td>
<td>4 and 4 (two runs)</td>
<td>4.5 min</td>
<td>26%</td>
</tr>
<tr>
<td>12B, 5-minute limit, more tool calls and thinking</td>
<td>4</td>
<td>4.8 min</td>
<td>16%</td>
</tr>
<tr>
<td>12B coder + 12B reviewer, 5-minute limit</td>
<td>3</td>
<td>5.0 min</td>
<td>3%</td>
</tr>
<tr>
<td>E4B, 5-minute limit</td>
<td>0</td>
<td>1.8 min</td>
<td>97%</td>
</tr>
</tbody>
</table>
<p><strong>What I take from it</strong></p>
<ul>
<li>The 12B solved less than half as many tasks as the 31B in every setting I tried.</li>
<li>The 12B was not faster in practice. It writes about twice as fast, but it writes about three times as much per task, so a task takes longer, not shorter. At the 5-minute limit most of its runs simply ran out of time. When I submitted the 12B with the 8-minute limit, the leaderboard run did not finish within 12 hours and got no score.</li>
<li>A second 12B as a reviewer did not help. E4B finished quickly but solved none of these tasks.</li>
</ul>
<p><strong>Limits:</strong> 31 tasks from four repositories, one or two runs per setting, timing on an A100 rather than the scorer's four L4 GPUs. Differences of one or two tasks would be noise here; the gap between 31B and 12B was the same in both runs.</p>
<p>Per-task results are in <a href="https://www.kaggle.com/datasets/dmitriigluzdov/gemma-4-task-soundness-and-local-results" target="_blank">Gemma 4 Task Soundness and Local Results</a>; speed measurements are in <a href="https://www.kaggle.com/datasets/dmitriigluzdov/gemma-4-serving-and-lora-verification-kit" target="_blank">Gemma 4 Serving and LoRA Verification Kit</a>. Happy to hear if anyone has seen the 12B do better with a different prompt or budget.</p>

## Comment 3542422

- Author: Oleksii Zhukov
- Posted: 2026-10-21T21:38:18.667Z
- Votes: 3

<p>Thanks for running this! Just to share more data, I did a similar experiment on Kaggle's 4x L4 GPU and it pretty much points the same way, but I think it could be complimentary to your A100 timing and useful for others:</p>
<p>I run a small benchmark of 24 tasks, 8 come from competition tasks and 16 from other repositories. Slice of a bigger benchmark I am creating locally. The way it was set up is I run same 24 tasks, two runs each on 12B model and four runs each for 31B model. One caveat worth pointing out, the configurations for agents were pretty much the same, except i made a mistake and 31B version had 7 minutes and 28 max tool calls cutoff while 12B version had 7 minutes and 22 max tool calls cutoff.</p>
<table>
<thead>
<tr>
<th>Model</th>
<th>Solves (of 48 runs)</th>
<th>Tasks solved at least once</th>
</tr>
</thead>
<tbody>
<tr>
<td>31B (range over the six pairs of runs)</td>
<td>15-21 (31-44%)</td>
<td>9-13</td>
</tr>
<tr>
<td>12B</td>
<td>8 (17%)</td>
<td>6</td>
</tr>
</tbody>
</table>
<p>Also 12B never solved a task that 31B version didn't. Even the 31B's worst pair of runs beat the 12B's two. </p>
<p>Which is expected but a little bit disappointing, moreover the main point was to measure efficiency gains.
Some speed numbers on 4x L4:</p>
<table>
<thead>
<tr>
<th>_</th>
<th>31B</th>
<th>12B</th>
</tr>
</thead>
<tbody>
<tr>
<td>Decode speed (vLLM)</td>
<td>33-35 tokens/s</td>
<td>62-64 tokens/s</td>
</tr>
<tr>
<td>Model-call latency (fitted)</td>
<td>1.4 s + 28.7 ms per output token</td>
<td>1.6 s + 16.3 ms per  output token</td>
</tr>
<tr>
<td>Output tokens per model call (median)</td>
<td>127</td>
<td>233</td>
</tr>
<tr>
<td>Output tokens per task (mean)</td>
<td>about 8,100</td>
<td>about 12,400</td>
</tr>
<tr>
<td>Seconds per model call (median)</td>
<td>10.3</td>
<td>11.5</td>
</tr>
<tr>
<td>Seconds per tool call (median)</td>
<td>12.2</td>
<td>13.1</td>
</tr>
<tr>
<td>Seconds per task (mean)</td>
<td>296</td>
<td>275</td>
</tr>
<tr>
<td>Runs that used every tool call</td>
<td>35% (of 28)</td>
<td>60% (of 22)</td>
</tr>
<tr>
<td>Runs that hit the 7-minute limit</td>
<td>25%</td>
<td>38%</td>
</tr>
<tr>
<td>Runs ending with a non-empty patch</td>
<td>78%</td>
<td>46%</td>
</tr>
</tbody>
</table>
<p>Therefore, we can see 12B decodes about 1.9 times faster, but it writes about 1.8 times as much per call, so each call ends up slightly slower. It then spends its tool calls and time without converging.</p>
<p>One idea I had, that I will probably not have enough resources to implement, so I will share it here, is to train 12B with 31B version as a teacher. This way we could eliminate many unnecessary tokens that 12B version produces and truly benefit from it's speed gains. Even a perfectly distilled 12B wouldn't beat the 31B, but if we can achieve consistent x1.9 faster decode speed that opens a door for cool trade-off solutions, like best-of-two runs, more time per tasks, more tool calls, etc. All within 12 hours.</p>

## Comment 3542686

- Author: Dmitrii Gluzdov
- Posted: 2026-10-22T09:02:14.443Z
- Votes: 1
- Reply to: 3542422

<p>Thanks for the L4 numbers!</p>
<p>I’m a bit sceptical about distillation. In ARC-AGI-2 I trained a LoRA on a 27B Qwen model with shorter reasoning written by stronger models, to make it faster. It got worse: 6 correct answers out of 48 samples against 14 for the base model. The model seems to need its own long reasoning. And if a faster model frees time for two attempts per task, the open question is how to choose between them. Identical files score anywhere from about 0.12 to 0.22 on the public LB, so the same agent often solves a task on one run and misses it on another. A second attempt would catch some of those, but only if the agent can tell which of its patches is right. The tests that decide the score are not visible to it.</p>
<p>Cost is the other problem. By my estimate, LoRA on 31B needs two A100s and about 9 A100-hours per epoch on about 200 trajectories, and more than one epoch is usually needed. 12B should be about 2.5 times cheaper and fits on one A100, but one experiment (two epochs on about 200 trajectories plus two evaluation runs on about 200 tasks) would still take around 12 A100-hours.</p>
<p>Small models look like a cheaper place to start. There is now a $10k bonus for E2B/E4B (<a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751104" target="_blank">announcement</a>), and the best small-model score was 0.06 on Oct 20 (<a href="https://www.kaggle.com/code/ryanholbrook/gemma-4-developer-agent-small-model-leaderboard" target="_blank">small model leaderboard</a>). I already placed teacher trajectories in the <a href="https://www.kaggle.com/datasets/dmitriigluzdov/gemma-4-serving-and-lora-verification-kit" target="_blank">kit dataset</a>: my 103 resolved 31B runs with their reasoning and token IDs, plus about 1,600 external ones. I plan to start with E4B; its training should fit on one 24 GB L4.</p>
<p>For E4B the goal is different. It is already fast and submits a patch on almost every task, but it edits the wrong file in 13 of 31 tasks and sometimes overwrites whole files, so the point would be better edits.</p>

