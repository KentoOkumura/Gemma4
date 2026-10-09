# Stronger models barely beat Gemma 4 31B in this harness — teacher comparison on 124 public tasks

- archived_at: 2026-10-09T11:31:59Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747168

- Author: Ruijie Zhu
- Posted: 2026-10-08T08:34:09.033Z
- Votes: 12

<p>Hi all — sharing an experiment in case it saves someone time/money.</p>
<p><strong>Question:</strong> is our score limited by the model, or by the harness setup? If a much stronger
coding model (one that gets ~80% on SWE-bench Verified) runs through <em>exactly the same</em> agent
config, how much better does it do?</p>
<p><strong>Setup</strong> (identical for all models)</p>
<ul>
<li>Same submission YAML (sample prompt, <code>get_code_subgraph</code> removed), same harness (swegemma 0.2.7,
2026-09-30 build), events compaction enabled as in the official notebook, 32k context.</li>
<li>Budget: 25 min / 50 tool calls per task, one task per process.</li>
<li>124 of the 129 public tasks. We fixed local test environments so that, for every one of these
124, the gold patch passes and an empty patch fails (5 tasks could not be made scorable locally).</li>
<li>Gemma: <code>gemma-4-31b-it-qat-w4a16-ct</code> on vLLM 0.19.1, 2 independent passes.</li>
<li>Teachers via OpenRouter, routed through the same harness: DeepSeek V4 Pro, Qwen3.6-27B, 1 pass each.</li>
</ul>
<p><strong>Results</strong></p>
<table>
<thead>
<tr>
<th>model</th>
<th>resolved</th>
<th>median minutes/task</th>
</tr>
</thead>
<tbody>
<tr>
<td>Gemma 4 31B, pass 1</td>
<td>54/124</td>
<td>5.2</td>
</tr>
<tr>
<td>Gemma 4 31B, pass 2</td>
<td>53/123</td>
<td>5.2</td>
</tr>
<tr>
<td>DeepSeek V4 Pro</td>
<td>58/124</td>
<td>3.5</td>
</tr>
<tr>
<td>Qwen3.6-27B</td>
<td>59/123</td>
<td>3.9</td>
</tr>
</tbody>
</table>
<ul>
<li>The teachers are only +4–5 tasks ahead. For scale: between Gemma's two identical passes, 19 of
123 tasks (15%) flipped between solved and failed.</li>
<li>Of the 60 tasks Gemma failed in <em>both</em> passes, the two teachers combined solve only 10;
<strong>48 are solved by nobody</strong>. The teachers also fail 11–12 tasks that Gemma solved at least once.</li>
<li>Union of all 4 runs: 73/123.</li>
</ul>
<p><strong>Takeaways (our interpretation)</strong></p>
<ol>
<li>In this harness, the ceiling seems to come from the setup (32k context + compaction, call
budget, sparse task descriptions — many are just "Fixes #NNNN"), not from raw model strength.
Distilling a stronger teacher can't add much "new capability" here; the extra solves are few.</li>
<li>The teachers are noticeably <em>faster</em> (3.5–3.9 vs 5.2 min median). With ~5.5 min/task available
in the 12 h official run, speed may matter more than extra capability.</li>
<li>Single runs are very noisy — be careful comparing prompt variants on small task batches.</li>
</ol>
<p><strong>Two harness gotchas we hit along the way</strong></p>
<ul>
<li><code>run_command</code> is a synchronous tool, so it blocks the event loop. If you run several tasks
concurrently in <em>one</em> eval process, one slow command (e.g. an agent's script hitting the 300 s
timeout) freezes every task in that process, while their time budgets keep ticking. Run one task
per process if you care about timing.</li>
<li>Gemma 4 <code>edit_file</code> calls whose <code>old_string</code> contains a <code>"""</code> docstring sometimes get mangled by
vLLM's gemma4 tool-call parser (argument keys like <code>&lt;|"|&gt;,filepath</code>), so ADK rejects them with
"mandatory input parameters are not present". The model then tends to retry the identical call
many times (27× in one trace). Rejected calls don't count toward the tool-call cap, but they do
cost time.</li>
</ul>
<p>Happy to answer questions. Numbers are from a single pass per teacher, so treat ±5 tasks as noise.</p>

## Comment 3535086

- Author: Ayush Thakur
- Posted: 2026-10-08T09:45:28.610Z
- Votes: 1

<p>Thanks for sharing this. I had some results which I was thinking to compile and write up a discussion post but this is solid. </p>
<p>All I wanna add is that this is true. The model capability is restrained by the harness and compute capacity. I ran a similar setup with gpt4.1, gpt5, etc. They all kinda came around the same ballpark.</p>

## Comment 3535073

- Author: Whisper Last
- Posted: 2026-10-08T09:24:45.423Z
- Votes: 1

<p>Blur queries, less than 32k context and limited time make the competition difficult than actually in use, maybe that's why teachers seem like this</p>

## Comment 3535788

- Author: Varun Gandhi
- Posted: 2026-10-09T08:07:35.433Z
- Votes: 0

<p>How did you go about fixing local test environments for the 124?</p>

