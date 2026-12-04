# Found, not fixed: 38% of default-prompt tasks never edit a source file; an edit deadline turns most into wrong edits

- archived_at: 2026-10-26T10:25:14Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749198

- Author: kimdonggyu1255
- Posted: 2026-10-14T09:03:40.617Z
- Votes: 2

<p><strong>TL;DR.</strong> We read the traces of two practice runs. With the default prompt, 27 of 71 tasks (38%) never changed a source file and none of them was solved, although in 23 of the 27 the agent had already named a file that the reference patch changes. The public Budget-Fit configuration, whose prompt asks for a source edit by the 12th call, cut that share to 13 of 112 (11.6%). But on the 69 tasks both runs attempted, tasks with no source change fell from 25 to 7 while solved tasks rose only from 26 to 30: of N1's 65 unsolved tasks, 51 had an edit applied, 42 of them to a file the reference patch changes.</p>
<p><strong>Runs</strong> (one run each, Kaggle 4×L4, official evaluator)</p>
<ul>
<li>D4: the default prompt with a 4-minute, 40-call budget, 30 Sep build, on the 71 public tasks whose reference patch passes and empty patch fails in the notebook grading setup.</li>
<li>N1: verracodeguacas' Budget-Fit configuration unchanged (8 minutes, 28 calls), 9 Oct build, on the 112 tasks that discriminate in our rebuild of the scorer's install path.</li>
<li>The two runs differ in nine ways (prompt, call cap, minutes, command timeout, turns, output cap, sub-agent, tasks, build), so this compares footprints, not effects.</li>
</ul>
<p><strong>Definitions.</strong> A source file counts as changed when the edit tool reported the edit as applied or the file is in the final patch; tests and scripts at the repository root do not count. "Named" = a reference-patch path appears in some tool argument. Call positions are counted the way the harness counts its budget.</p>
<p><strong>Solved / tasks by the call at which the first source edit was applied</strong></p>
<table>
<thead>
<tr>
<th>Run</th>
<th>by the 12th call</th>
<th>13th–20th</th>
<th>later</th>
<th>none</th>
</tr>
</thead>
<tbody>
<tr>
<td>D4 (default prompt, 71 tasks)</td>
<td>12/21</td>
<td>9/14</td>
<td>5/9</td>
<td>0/27</td>
</tr>
<tr>
<td>N1 (Budget-Fit, 112 tasks)</td>
<td>31/47</td>
<td>11/33</td>
<td>4/17</td>
<td>1/15</td>
</tr>
</tbody>
</table>
<p>"none" = no edit applied through the edit tools (two N1 tasks changed source files through shell commands; one was solved). Earlier edits go with more solves, but this is an association: easier tasks may simply be edited earlier.</p>
<p><strong>Where the no-edit tasks went</strong></p>
<ul>
<li>D4: 4 of the 27 ended when vLLM refused a prompt that no longer fit beside the default 16,384-token output reservation (as dariushafshar showed); 23 ran out of time.</li>
<li>N1: 8 of the 13 had tried: six first at the 28th or 29th call, two in loops of rejected edit calls (17 and 13 rejections).</li>
<li>The harness's only budget warning ("Only N tool call(s) remaining … Finalize your edits") starts when 10 calls remain, for caps of 20 or more: at call 90 under the scorer's default 100, at call 30 in D4 (it reached 14 of 71 tasks), at call 18 under Budget-Fit's 28 (71 of 112). Nothing warns about time.</li>
</ul>
<p><strong>What we take from it.</strong> The default agent mostly loses tasks by not changing the code it has found, not by failing to find it. Forcing the change early mostly turns that hesitation into wrong edits in the right file, so the open problem is a correct edit, not just an early one.</p>
<p><strong>Related.</strong> woochangho's "Where Do Budgeted Local Coding Agents Lose?" classifies the losses of two runs on redacted traces; hitarthjain0's "Can Grep Find the Bug?" expected forced early edits to land in the wrong place where lexical search fails (we did not split tasks that way). This is part of the writeup we are preparing for the paper track; the trace helpers are in our kit notebook: <a href="https://www.kaggle.com/code/kimdonggyu1255/gemma-4-agent-instruments-kit" target="_blank">https://www.kaggle.com/code/kimdonggyu1255/gemma-4-agent-instruments-kit</a></p>

