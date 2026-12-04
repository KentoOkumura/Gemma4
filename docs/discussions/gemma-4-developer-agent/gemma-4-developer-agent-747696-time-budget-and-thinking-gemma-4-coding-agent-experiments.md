# Time, Budget, and Thinking: Gemma 4 Coding-Agent Experiments

- archived_at: 2026-10-26T10:25:20Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747696

- Author: yiyu0716
- Posted: 2026-10-09T11:03:18.444Z
- Votes: 7

<p>My local setup uses four Alibaba PPU cards. I am sharing experiments on time limits, tool-call budgets, thinking, and coding-task resolution.</p>
<p>The frozen-version Gemma experiments use the competition base model without LoRA; older, unrecovered configurations are flagged separately. Resolved counts are raw local test passes; Public LB is reported separately. Historical runs used different card counts and concurrency. Time limits are configured/charged local minutes with simulated competition timing.</p>
<h2>Public v19 Code</h2>
<ul>
<li><a href="https://www.kaggle.com/code/yiyu0716/g4-pack-yiyu-v19-fixed-trace-t7p5?scriptVersionId=356344238" target="_blank">Original scored v19 Code - Public LB 0.17, Version 1</a></li>
<li><a href="https://www.kaggle.com/code/yiyu0716/g4-v19-complete-harness-source" target="_blank">Complete v19 source Notebook - all 11 harness files</a></li>
</ul>
<p>The 0.17 score belongs to the original 7.5-minute submission. The source Notebook displays the complete files and exports the unchanged ZIP; it is not a separately scored submission.</p>
<h2>Version Changes</h2>
<p>v6.2-v6.6 hard guards are local-only; v22's added clock correction is also local-only. v23 inherits its evaluation.</p>
<table>
<thead>
<tr>
<th>Version</th>
<th>Based On</th>
<th>One-Sentence Change</th>
<th>Public LB</th>
</tr>
</thead>
<tbody>
<tr>
<td>v2</td>
<td>Original baseline</td>
<td>Use native editing tools with an analyzer subagent.</td>
<td>0.13</td>
</tr>
<tr>
<td>v3</td>
<td>v2</td>
<td>Remove the analyzer's three graph tools.</td>
<td>0.08</td>
</tr>
<tr>
<td>v4</td>
<td>v2</td>
<td>Replace native editing with a two-stage safe-edit skill.</td>
<td>-</td>
</tr>
<tr>
<td>v4.1</td>
<td>v4</td>
<td>Clarify the skill's outer argument format.</td>
<td>-</td>
</tr>
<tr>
<td>v5</td>
<td>v2</td>
<td>Add a prompt-driven protected-file check before submission.</td>
<td>-</td>
</tr>
<tr>
<td>v6</td>
<td>v2</td>
<td>Put analysis and editing into a shared Runner workflow.</td>
<td>-</td>
</tr>
<tr>
<td>v6.1</td>
<td>v6</td>
<td>Make the editor the root agent so continuation retains editing tools.</td>
<td>0.13</td>
</tr>
<tr>
<td>v6.2</td>
<td>v6.1</td>
<td>Limit analysis calls and reserve call allowances for editing.</td>
<td>-</td>
</tr>
<tr>
<td>v6.3</td>
<td>v6.1</td>
<td>Reject unknown tool arguments before execution.</td>
<td>-</td>
</tr>
<tr>
<td>v6.4</td>
<td>v6.1</td>
<td>Enforce workflow transitions and termination after submission.</td>
<td>-</td>
</tr>
<tr>
<td>v6.5</td>
<td>v6.4</td>
<td>Fix synthetic transfer IDs in the workflow guard.</td>
<td>-</td>
</tr>
<tr>
<td>v6.4-fixed</td>
<td>v6.4</td>
<td>Repeat the same transfer-ID fix used in v6.5.</td>
<td>-</td>
</tr>
<tr>
<td>v6.6-a</td>
<td>v6.1 + v6.3 + fixed workflow</td>
<td>Combine argument validation with corrected workflow guards.</td>
<td>-</td>
</tr>
<tr>
<td>v6.6-b</td>
<td>v6.1 + v6.3 + fixed workflow</td>
<td>Repeat the same combined implementation as v6.6-a.</td>
<td>-</td>
</tr>
<tr>
<td>v6.4-fixed-lb</td>
<td>v6.1</td>
<td>Replace host workflow guards with skills and completion receipts.</td>
<td>-</td>
</tr>
<tr>
<td>v6.4-fixed-lb2</td>
<td>v6.4-fixed-lb</td>
<td>Fix path-glob matching.</td>
<td>-</td>
</tr>
<tr>
<td>v6.4-fixed-lb3</td>
<td>v6.4-fixed-lb2</td>
<td>Improve recovery when a written plan lacks its completion receipt.</td>
<td>-</td>
</tr>
<tr>
<td>v6.6-lb</td>
<td>v6.1</td>
<td>Rebuild the local combination through submission-supported skills.</td>
<td>-</td>
</tr>
<tr>
<td>v6.6-lb2</td>
<td>v6.6-lb</td>
<td>Fix path-glob matching.</td>
<td>-</td>
</tr>
<tr>
<td>v6.6-lb3</td>
<td>v6.6-lb2</td>
<td>Improve recovery when a written plan lacks its completion receipt.</td>
<td>-</td>
</tr>
<tr>
<td>v7</td>
<td>v2</td>
<td>Request checked Shell recovery after the first editing failure.</td>
<td>-</td>
</tr>
<tr>
<td>v8</td>
<td>v2</td>
<td>Replace native editing entirely with run_command.</td>
<td>-</td>
</tr>
<tr>
<td>v9</td>
<td>v2</td>
<td>Replace the analyzer's read_file with Shell-based reading.</td>
<td>-</td>
</tr>
<tr>
<td>v10</td>
<td>v6.1</td>
<td>Add native-command checks and recovery for protected-file changes.</td>
<td>-</td>
</tr>
<tr>
<td>v11</td>
<td>v6.1</td>
<td>Shorten the prompt while retaining native editing and Shell recovery.</td>
<td>0.13</td>
</tr>
<tr>
<td>v12</td>
<td>v6.1</td>
<td>Introduce single-string SEARCH/REPLACE editing through g4edit.</td>
<td>-</td>
</tr>
<tr>
<td>v13</td>
<td>v12</td>
<td>Increase temperature from 0.2 to 1.0 and top-k from 40 to 64.</td>
<td>-</td>
</tr>
<tr>
<td>v14</td>
<td>v12</td>
<td>Make the analyzer tool-free and responsible only for planning.</td>
<td>-</td>
</tr>
<tr>
<td>v15</td>
<td>v13</td>
<td>Strengthen installation, edit checks, and repeated-error feedback.</td>
<td>-</td>
</tr>
<tr>
<td>v16</td>
<td>v13</td>
<td>Use sed in analysis and reduce the root output cap to 2,048.</td>
<td>-</td>
</tr>
<tr>
<td>v17</td>
<td>v15</td>
<td>Apply the same reading and output-cap changes on the v15 base.</td>
<td>-</td>
</tr>
<tr>
<td>v18</td>
<td>v17</td>
<td>Restore explicit verification and add optional execution tracing.</td>
<td>0.10</td>
</tr>
<tr>
<td>v19</td>
<td>v18</td>
<td>Make tracing a prescribed localization step in both prompts.</td>
<td>0.17</td>
</tr>
<tr>
<td>v19th</td>
<td>v19</td>
<td>Enable 4,096-token thinking in both agents and raise output caps to 6,144.</td>
<td>-</td>
</tr>
<tr>
<td>v19ta</td>
<td>v19</td>
<td>Enable 512-token thinking only in the analyzer and raise its output cap to 2,560.</td>
<td>-</td>
</tr>
<tr>
<td>v20</td>
<td>v19</td>
<td>Remove the analyzer workflow and move localization to the root agent.</td>
<td>-</td>
</tr>
<tr>
<td>v20t</td>
<td>v20</td>
<td>Enable 4,096-token thinking and increase the root output cap to 6,144.</td>
<td>-</td>
</tr>
<tr>
<td>v21</td>
<td>v19</td>
<td>Add elapsed-time feedback and reminders to edit and finish.</td>
<td>-</td>
</tr>
<tr>
<td>v22</td>
<td>v21</td>
<td>Correct time feedback using locally recorded uncharged inference delays.</td>
<td>-</td>
</tr>
<tr>
<td>v23</td>
<td>Public Budget-Fit</td>
<td>Register the unchanged single-agent package and inherit its evaluation.</td>
<td>-</td>
</tr>
<tr>
<td>v24</td>
<td>v23</td>
<td>Increase temperature to 1.0 and explicitly set top-k to 64.</td>
<td>-</td>
</tr>
</tbody>
</table>
<h2>Results: 31-Task Validation Set</h2>
<p>Public LB checked with my Kaggle account on 2026-10-09 17:17:29 China Standard Time (UTC+8). A dash means no verified score, not zero. v19 is shown as one version with its best verified Public LB of 0.17, obtained from the 7.5-minute submission; local evaluation budgets remain listed separately.</p>
<p>Comma-separated values are separate attempts. P = partial; a dash means no separate result, not zero. The exact denominator is retained for interrupted runs.</p>
<table>
<thead>
<tr>
<th>Version</th>
<th>Minutes/Task</th>
<th>Resolved by Attempt</th>
<th>Session Timeouts</th>
<th>Empty Patches</th>
<th>Public LB</th>
</tr>
</thead>
<tbody>
<tr>
<td>v2</td>
<td>15</td>
<td>13/31, 11/31</td>
<td>2, 3</td>
<td>4, 5</td>
<td>0.13</td>
</tr>
<tr>
<td>v3</td>
<td>8</td>
<td>13/31, 11/31</td>
<td>9, 7</td>
<td>5, 5</td>
<td>0.08</td>
</tr>
<tr>
<td>v4</td>
<td>15</td>
<td>11/31</td>
<td>0</td>
<td>10</td>
<td>-</td>
</tr>
<tr>
<td>v4.1</td>
<td>15</td>
<td>10/31</td>
<td>1</td>
<td>10</td>
<td>-</td>
</tr>
<tr>
<td>v5</td>
<td>15</td>
<td>9/31, 13/31</td>
<td>1, 1</td>
<td>7, 6</td>
<td>-</td>
</tr>
<tr>
<td>v6</td>
<td>15</td>
<td>11/31, 15/31</td>
<td>3, 1</td>
<td>7, 1</td>
<td>-</td>
</tr>
<tr>
<td>v6.1</td>
<td>15</td>
<td>13/31</td>
<td>3</td>
<td>3</td>
<td>0.13</td>
</tr>
<tr>
<td>v6.2</td>
<td>15</td>
<td>13/31, 12/31</td>
<td>3, 3</td>
<td>4, 8</td>
<td>-</td>
</tr>
<tr>
<td>v6.3</td>
<td>15</td>
<td>15/31, 13/31</td>
<td>1, 0</td>
<td>3, 2</td>
<td>-</td>
</tr>
<tr>
<td>v6.4</td>
<td>15</td>
<td>4/31</td>
<td>0</td>
<td>21</td>
<td>-</td>
</tr>
<tr>
<td>v6.5</td>
<td>15</td>
<td>14/31, 12/31</td>
<td>4, 1</td>
<td>4, 2</td>
<td>-</td>
</tr>
<tr>
<td>v6.4-fixed</td>
<td>15</td>
<td>16/31</td>
<td>1</td>
<td>2</td>
<td>-</td>
</tr>
<tr>
<td>v6.6-a</td>
<td>15</td>
<td>14/31, 16/31</td>
<td>3, 1</td>
<td>1, 3</td>
<td>-</td>
</tr>
<tr>
<td>v6.6-b</td>
<td>15</td>
<td>14/31, 16/31</td>
<td>3, 0</td>
<td>2, 3</td>
<td>-</td>
</tr>
<tr>
<td>v6.4-fixed-lb</td>
<td>15</td>
<td>4/4 P</td>
<td>0</td>
<td>0</td>
<td>-</td>
</tr>
<tr>
<td>v6.4-fixed-lb2</td>
<td>15</td>
<td>7/30 P</td>
<td>0</td>
<td>18</td>
<td>-</td>
</tr>
<tr>
<td>v6.4-fixed-lb3</td>
<td>15</td>
<td>7/31, 8/31</td>
<td>5, 3</td>
<td>17, 15</td>
<td>-</td>
</tr>
<tr>
<td>v6.6-lb</td>
<td>-</td>
<td>-</td>
<td>-</td>
<td>-</td>
<td>-</td>
</tr>
<tr>
<td>v6.6-lb2</td>
<td>-</td>
<td>-</td>
<td>-</td>
<td>-</td>
<td>-</td>
</tr>
<tr>
<td>v6.6-lb3</td>
<td>15</td>
<td>7/31, 8/22 P</td>
<td>3, 3</td>
<td>19, 10</td>
<td>-</td>
</tr>
<tr>
<td>v7</td>
<td>15</td>
<td>13/31, 9/31</td>
<td>0, 3</td>
<td>7, 7</td>
<td>-</td>
</tr>
<tr>
<td>v8</td>
<td>15</td>
<td>9/31</td>
<td>4</td>
<td>8</td>
<td>-</td>
</tr>
<tr>
<td>v9</td>
<td>15</td>
<td>10/31, 14/31</td>
<td>1, 1</td>
<td>6, 2</td>
<td>-</td>
</tr>
<tr>
<td>v10</td>
<td>15</td>
<td>11/31, 15/30 P</td>
<td>4, 1</td>
<td>4, 2</td>
<td>-</td>
</tr>
<tr>
<td>v11</td>
<td>15</td>
<td>13/31, 12/31</td>
<td>1, 1</td>
<td>1, 7</td>
<td>0.13</td>
</tr>
<tr>
<td>v12</td>
<td>15</td>
<td>13/31, 13/31</td>
<td>1, 0</td>
<td>5, 5</td>
<td>-</td>
</tr>
<tr>
<td>v13</td>
<td>15</td>
<td>17/31, 17/31</td>
<td>1, 1</td>
<td>1, 2</td>
<td>-</td>
</tr>
<tr>
<td>v14</td>
<td>15</td>
<td>15/31, 12/31</td>
<td>0, 0</td>
<td>3, 2</td>
<td>-</td>
</tr>
<tr>
<td>v15</td>
<td>15</td>
<td>15/31, 14/31</td>
<td>1, 1</td>
<td>1, 2</td>
<td>-</td>
</tr>
<tr>
<td>v16</td>
<td>15</td>
<td>13/31, 16/31</td>
<td>3, 2</td>
<td>2, 0</td>
<td>-</td>
</tr>
<tr>
<td>v17</td>
<td>15</td>
<td>14/31, 13/31</td>
<td>0, 0</td>
<td>2, 1</td>
<td>-</td>
</tr>
<tr>
<td>v18</td>
<td>15</td>
<td>16/31, 16/31</td>
<td>0, 0</td>
<td>0, 2</td>
<td>0.10</td>
</tr>
<tr>
<td>v19</td>
<td>15</td>
<td>14/31, 18/31</td>
<td>1, 1</td>
<td>1, 1</td>
<td>0.17</td>
</tr>
<tr>
<td>v24</td>
<td>8</td>
<td>15/31</td>
<td>7</td>
<td>3</td>
<td>-</td>
</tr>
</tbody>
</table>
<p>v6.5 and v6.4-fixed are the same corrected workflow; v6.6-a and v6.6-b are also equivalent implementations. Do not interpret their labels as independent strategies.</p>
<p>v6.4 includes a protocol failure, not a clean strategy comparison. v6.1's initial 13/31 is a standalone run; v19's 31-task rows are phases of the 129-task runs, not extra rounds.</p>
<h2>Results: 129 Public Tasks</h2>
<p>The 31-task column is a subset of each 129-task run, not an additional evaluation. Budget-prefixed entries retain separate local conditions within one version row. Versions not listed have no complete 129-task Gemma result in the archived evidence.</p>
<table>
<thead>
<tr>
<th>Version</th>
<th>Minutes/Task</th>
<th>Tool-Call Cap</th>
<th>Thinking Budget</th>
<th>Resolved by Run</th>
<th>31-Task Subset</th>
<th>Session Timeouts</th>
<th>Empty Patches</th>
<th>Public LB</th>
</tr>
</thead>
<tbody>
<tr>
<td>v6.1</td>
<td>15</td>
<td>100</td>
<td>Off</td>
<td>41/129, 39/129</td>
<td>16/31, 13/31</td>
<td>5, 10</td>
<td>15, 16</td>
<td>0.13</td>
</tr>
<tr>
<td>v19</td>
<td>15; 8</td>
<td>100</td>
<td>Off</td>
<td>15m: 44/129, 49/129; 8m: 44/129</td>
<td>15m: 14/31, 18/31; 8m: 16/31</td>
<td>15m: 3, 7; 8m: 28</td>
<td>15m: 9, 15; 8m: 20</td>
<td>0.17</td>
</tr>
<tr>
<td>v19th</td>
<td>15</td>
<td>100</td>
<td>Both agents: 4,096</td>
<td>47/129</td>
<td>17/31</td>
<td>49</td>
<td>28</td>
<td>-</td>
</tr>
<tr>
<td>v19ta</td>
<td>15</td>
<td>100</td>
<td>Analyzer only: 512</td>
<td>47/129</td>
<td>18/31</td>
<td>40</td>
<td>28</td>
<td>-</td>
</tr>
<tr>
<td>v20</td>
<td>8</td>
<td>100</td>
<td>Off</td>
<td>37/129</td>
<td>13/31</td>
<td>32</td>
<td>34</td>
<td>-</td>
</tr>
<tr>
<td>v20t</td>
<td>8</td>
<td>100</td>
<td>Root: 4,096</td>
<td>37/129</td>
<td>15/31</td>
<td>75</td>
<td>57</td>
<td>-</td>
</tr>
<tr>
<td>v21</td>
<td>8</td>
<td>100</td>
<td>Off</td>
<td>45/129, 42/129</td>
<td>17/31, 15/31</td>
<td>10, 16</td>
<td>14, 20</td>
<td>-</td>
</tr>
<tr>
<td>v23 I</td>
<td>8</td>
<td>28</td>
<td>Root: 4,096</td>
<td>47/129</td>
<td>18/31</td>
<td>30</td>
<td>14</td>
<td>-</td>
</tr>
</tbody>
</table>
<p>v19's 15-minute totals combine a 31-task phase and a separate 98-task phase. v23 inherits one evaluation of the byte-identical <a href="https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent" target="_blank">Budget-Fit baseline</a>; it was not rerun as an independent v23 evaluation.</p>
<h2>Other Results</h2>
<p>v19 harness, the same 129 public tasks, and a configured 15-minute budget per task.</p>
<table>
<thead>
<tr>
<th>Model</th>
<th>Runs</th>
<th>Resolved by Run</th>
<th>Pass Rate by Run</th>
</tr>
</thead>
<tbody>
<tr>
<td>Gemma 4</td>
<td>2</td>
<td>44/129, 49/129</td>
<td>34.11%, 37.98%</td>
</tr>
<tr>
<td>DeepSeek API (requested model: deepseek-flash)</td>
<td>1</td>
<td>66/129</td>
<td>51.16%</td>
</tr>
</tbody>
</table>
<p>DeepSeek's result combines the two-task smoke test and the remaining 127 tasks once. API decoding and latency differ from local Gemma, so this is a backend reference comparison, not a controlled model-only ablation or an LB result.</p>
<h2>Discussion Questions</h2>
<p>The inference-time limit feels very tight to me. Competitive experimentation may require substantial compute, but generating teacher-model traces through paid APIs is also too expensive for my budget. I see this competition as a production-grade, end-to-end challenge spanning compute, inference, harness design, modeling, data construction, and training.</p>
<p>I would like to hear how others approach these questions:</p>
<ul>
<li>Inference time: how do you balance thinking, tool use, editing, and verification under the deadline?</li>
<li>Harness design: which workflows help agents produce correct repairs reliably within the budget?</li>
<li>Modeling and training: which solutions are practical with limited compute?</li>
<li>Data construction: how do you build useful, budget-aligned training trajectories affordably?</li>
<li>Teacher selection: which models offer the best trace quality per dollar, and when do local teachers make more sense?</li>
</ul>

