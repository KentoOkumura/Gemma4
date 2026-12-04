# Experiments with 31B and E4B, and what held up (local evaluation results + LB draws)

- archived_at: 2026-11-28T02:29:19Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/761941

- Author: Deepak Thanam
- Posted: 2026-11-26T03:35:33.601Z
- Votes: 3

<p>Sharing my notes from about three weeks on this competition, in case they save someone GPU hours. All local numbers are from the official harness on Kaggle 4×L4, concurrency 1, on a fixed 40-task holdout drawn from the public tasks. Public LB numbers are in tasks out of 58 (0.017 per task).</p>
<p><strong>1. Noise dominates everything</strong></p>
<ul>
<li>The same zip (my 31B baseline) scored 0.15 and then 0.20: 9 and 12 tasks. That matches what the most popular and highest-ranked public notebooks report from re-submitting identical configs: a single draw moves by about ±3 tasks, and a config's best draw usually comes back down on re-runs.</li>
<li>On my 40-task holdout, two runs of the same E4B config gave 7 and 8.</li>
<li>Practical rule: I don't believe any difference under 2 tasks from one draw, local or LB.</li>
</ul>
<p><strong>2. 31B: prompt changes mostly tie</strong></p>
<ul>
<li>Baseline: a public single-agent config (T 1.0, 28 calls, 8 min). Holdout 18/40.</li>
<li>Adding edit-failure protocol, budget discipline and command hygiene: 18/40.</li>
<li>Adding a heredoc fallback for edits with quotes/backslashes: 18/40.</li>
<li>40 tool calls instead of 28 (with a shorter thinking budget): tie on the holdout, and many more tasks ran into the 8-minute cap.</li>
<li>Takeaway: on 31B, the public single-agent prompts are already near what prompt work alone gives.</li>
</ul>
<p><strong>3. E4B: architecture did not beat the model's ceiling</strong></p>
<ul>
<li>LB: baseline 0.05, fixer+reviewer pipeline 0.05, a shorter-cap variant 0.03, the same pipeline at T 0.0 0.03.</li>
<li>Holdout (40): fixer+reviewer 7 and 8; a "locate first" agent before the fixer 7; a "write a reproduction script first" agent 4; two attempts + judge: the judge never switched from its default choice.</li>
<li>Where E4B fails: it finds the right file in about 27–29 of 40 tasks, but about 40% of its edit_file calls fail because old_string is not in the file. Location is not the bottleneck; writing a correct edit is.</li>
<li>Best-of-2 is capped even with a perfect judge: on 58 tasks, pass@1 was 13% and oracle pass@2 16.7%, about +2 tasks.</li>
<li>T 0.0 did not help E4B; it seems to repeat the same failed edit.</li>
</ul>
<p><strong>4. Harness facts worth knowing (checked in the swegemma/adk_submission wheels)</strong></p>
<ul>
<li><code>submit_patch</code> can be called many times; the last one counts.</li>
<li>After <code>submit_patch</code>, any final text reply from any agent ends the whole run. In a SequentialAgent, a later agent never runs. So only the last agent should hold <code>submit_patch</code>.</li>
<li>If the run hits the time/call/turn limit without a submit, the working-tree diff is still graded. A run scores zero only if it errors AND has no diff.</li>
<li>The patch is <code>git add -N .</code> + <code>git diff</code> against a baseline commit, so new untracked files are included (test files are stripped). Put scratch files in /tmp.</li>
<li>/tmp persists across tool calls and sub-agents within one task; the shell working directory does not, so start commands with <code>cd /workspace &amp;&amp;</code>.</li>
<li>With <code>include_contents: none</code>, a sub-agent sees only the previous agent's last reply, not the task. Put <code>{problem_description}</code> in its instruction.</li>
<li>Use <code>{hints?}</code>, not <code>{hints}</code>: the bare form raises KeyError on tasks without hints.</li>
<li>If no agent submits, the harness sends up to 3 "continue" nudges, and each restarts a SequentialAgent from its first sub-agent.</li>
</ul>
<p><strong>5. What I'd do differently</strong></p>
<ul>
<li>Spend submissions on repeated draws of 1–2 configs rather than single draws of many, and choose finals by the mean.</li>
<li>Run a 40-task holdout twice before trusting any change.</li>
</ul>
<p>Good luck everyone.</p>

