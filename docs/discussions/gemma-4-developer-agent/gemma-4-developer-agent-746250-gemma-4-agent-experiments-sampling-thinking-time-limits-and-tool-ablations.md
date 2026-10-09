# Gemma 4 agent experiments: sampling, thinking, time limits, and tool ablations

- archived_at: 2026-10-09T11:31:59Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/746250

- Author: Ayush Thakur
- Posted: 2026-10-06T16:00:14.547Z
- Votes: 18

<p>I evaluated <code>gemma-4-31b-it-qat-w4a16-ct</code> using 32 B40 GPUs by CoreWeave, with one independent inference replica per GPU and tasks sharded across replicas to shorten evaluation turnaround.</p>
<p>All results below use the same 129-task local evaluation set. Resolved percentages are <code>resolved / 129 × 100</code>, including errored or incomplete tasks in the denominator. These are single-run observations with known local scoring limitations; small differences need repeat evaluations.</p>
<p><strong>TL;DR</strong></p>
<ul>
<li><strong>Keep thinking and thought summaries enabled.</strong> Temperatures 0.4 and 1.0 tied; I retained temperature 1.0, top-p 0.95, and a 4,096-token thinking budget. If you are post training, these parameters are good baseline.</li>
<li><strong>15 minutes was the best local quality-sweep setting, not a Kaggle submission budget.</strong> It resolved 54/129 tasks with fewer task-hours and tokens than the 60-minute run which also resolved the same number of tasks. Shorter limits caused many timeouts but they anyway failed on the longer run. The Kaggle calibration at the end of this post supersedes this as the operational runtime guidance.</li>
<li><strong>Graph retrieval showed no observed benefit.</strong> Semantic searches returned empty results, and overall quality did not improve.</li>
<li><strong>The analyzer subagent showed no clear gain.</strong> It resolved one additional task with slightly higher median runtime; repeat runs are needed. This can be explored more especially to solve tasks with multi file gold patches.</li>
<li><strong>Halving the tool budget traded quality for speed.</strong> Moving from 50 to 25 calls reduced median runtime by 29%, but resolved 14 fewer tasks.</li>
</ul>
<p><strong>Which sampling and thinking settings worked best?</strong></p>
<p>The reference configuration, E9, used temperature 0.2, top-p 0.95, a 4,096-token thinking budget, and thought summaries enabled. This screen used a 60-minute active time cap, 50 tool calls, and 80 turns.</p>
<table>
<thead>
<tr>
<th>Run</th>
<th>Change</th>
<th>Base</th>
<th>Resolved / 129</th>
<th>Resolved %</th>
</tr>
</thead>
<tbody>
<tr>
<td>E9</td>
<td>Reference configuration</td>
<td>—</td>
<td>48</td>
<td>37.21%</td>
</tr>
<tr>
<td>E10</td>
<td>Temperature 0.0</td>
<td>E9</td>
<td>47</td>
<td>36.43%</td>
</tr>
<tr>
<td>E11</td>
<td>Temperature 0.4</td>
<td>E9</td>
<td>51</td>
<td>39.53%</td>
</tr>
<tr>
<td>E12</td>
<td>Temperature 1.0</td>
<td>E9</td>
<td>51</td>
<td>39.53%</td>
</tr>
<tr>
<td>E13</td>
<td>Top-p 0.80</td>
<td>E9</td>
<td>48</td>
<td>37.21%</td>
</tr>
<tr>
<td>E14</td>
<td>Top-p 1.00</td>
<td>E9</td>
<td>48</td>
<td>37.21%</td>
</tr>
<tr>
<td>E15</td>
<td>Thinking budget 2,048</td>
<td>E9</td>
<td>50</td>
<td>38.76%</td>
</tr>
<tr>
<td>E16</td>
<td>Thinking budget 6,144</td>
<td>E9</td>
<td>48</td>
<td>37.21%</td>
</tr>
<tr>
<td>E17</td>
<td>Thinking disabled</td>
<td>E9</td>
<td>23</td>
<td>17.83%</td>
</tr>
<tr>
<td>E18</td>
<td>Thought summaries disabled; thinking 4,096</td>
<td>E12</td>
<td>35</td>
<td>27.13%</td>
</tr>
<tr>
<td>E19</td>
<td>Thought summaries disabled; thinking 2,048</td>
<td>E18</td>
<td>34</td>
<td>26.36%</td>
</tr>
</tbody>
</table>
<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F2212893%2F07c7b67f48faf8dbc839bf7a23a8e921%2Fimage%20(3).png?generation=1791302375512529&amp;alt=media" alt=""></p>
<p><strong>E11 and E12 tied at 51 resolved tasks.</strong> I carried E12 forward: temperature 1.0, top-p 0.95, thinking 4,096, and summaries enabled. The clearest observed losses came from disabling thinking or hiding thought summaries. Increasing the thinking budget to 6,144 did not improve the resolved count in this screen.</p>
<p><strong>How much active time did the agent need?</strong></p>
<p>I varied the active time cap while retaining E12’s configuration. Active time excludes setup and verification; the runtime medians below measure per-task elapsed time.</p>
<table>
<thead>
<tr>
<th>Run</th>
<th>Active cap</th>
<th>Resolved / 129</th>
<th>Resolved %</th>
<th>Session timeouts</th>
</tr>
</thead>
<tbody>
<tr>
<td>E20</td>
<td>6 min</td>
<td>37</td>
<td>28.68%</td>
<td>61</td>
</tr>
<tr>
<td>E21</td>
<td>10 min</td>
<td>46</td>
<td>35.66%</td>
<td>26</td>
</tr>
<tr>
<td>E22</td>
<td>15 min</td>
<td>54</td>
<td>41.86%</td>
<td>3</td>
</tr>
<tr>
<td>E23</td>
<td>20 min</td>
<td>49</td>
<td>37.98%</td>
<td>4</td>
</tr>
<tr>
<td>E12</td>
<td>60 min</td>
<td>51</td>
<td>39.53%</td>
<td>0</td>
</tr>
</tbody>
</table>
<p><strong>I selected 15 minutes for the local quality sweep, not for a Kaggle submission.</strong> It produced the highest observed resolved count in this sweep, with 9.2% fewer task-hours and 10.2% fewer tokens than the 60-minute run. The three-task score difference needs repetition before attributing it to the shorter cap.</p>
<p><strong>Did graph retrieval tools help?</strong></p>
<p>E32 added semantic code search, code-neighbor retrieval, and subgraph retrieval to E30’s toolset.</p>
<p>E32 resolved <strong>50/129 (38.76%)</strong>, compared with historical E30’s <strong>55/129 (42.64%)</strong>. Median task runtime increased from <strong>6.57 to 7.33 minutes</strong>.</p>
<p>Tool usage was limited:</p>
<ul>
<li>Graph tools were used on 21 of 129 tasks.</li>
<li>All 21 semantic searches returned empty results.</li>
<li>Seven of ten neighbor calls returned nonempty results.</li>
<li>Subgraph retrieval was never used.</li>
<li>None of the 31 graph calls returned an exact gold-file path before the first successful edit.</li>
</ul>
<p><strong>This integration did not show an observed benefit.</strong> The findings apply to the tools and index we tested. E30 was a historical control, and these runs do not establish a general effect of graph retrieval.</p>
<p><strong>Did an analyzer subagent help? What happened with fewer tool calls?</strong></p>
<p>The follow-up study compared a manual system prompt, the same prompt with an analyzer subagent, and the manual prompt with a reduced tool budget. All used a 15-minute active cap.</p>
<table>
<thead>
<tr>
<th>Run</th>
<th>Configuration</th>
<th>Resolved / 129</th>
<th>Resolved %</th>
<th>Median elapsed min</th>
</tr>
</thead>
<tbody>
<tr>
<td>E30</td>
<td>Historical recurring 7-minute prompt gate; 50 calls</td>
<td>55</td>
<td>42.64%</td>
<td>6.57</td>
</tr>
<tr>
<td>E34</td>
<td>Repeat E30; 50 calls</td>
<td>48</td>
<td>37.21%</td>
<td>6.97</td>
</tr>
<tr>
<td>E35</td>
<td>Manual prompt; 50 calls</td>
<td>50</td>
<td>38.76%</td>
<td>6.77</td>
</tr>
<tr>
<td>E36</td>
<td>Manual prompt + analyzer; 50 calls</td>
<td>51</td>
<td>39.53%</td>
<td>6.97</td>
</tr>
<tr>
<td>E37</td>
<td>Manual prompt; 25 calls</td>
<td>36</td>
<td>27.91%</td>
<td>4.80</td>
</tr>
</tbody>
</table>
<p><img src="https://www.googleapis.com/download/storage/v1/b/kaggle-forum-message-attachments/o/inbox%2F2212893%2F9296eedccc447ed5a012c3bf97f7639a%2Fimage%20(4).png?generation=1791302400349373&amp;alt=media" alt=""></p>
<p><strong>Adding the analyzer changed the resolved count from 50 to 51</strong>, with slightly higher median runtime. That one-task difference needs repetition.</p>
<p><strong>Reducing the tool budget to 25 calls lowered median runtime by 29% versus E35, but resolved 14 fewer tasks.</strong> This was a substantial observed quality–runtime tradeoff.</p>
<p>E34’s repeat also matters: the same selected E30 configuration resolved 48 rather than 55 tasks. The table uses E34’s completed launch; an earlier launch failed before inference because a prompt file was missing.</p>
<p>The accompanying report contains the full experiment legend and figures, including median and P90 runtime comparisons. I would be interested in whether others see similar thinking-summary behavior, graph-tool adoption, or subagent gains on repeated evaluations.</p>
<hr>
<h2>Update: Kaggle 4×L4 runtime calibration</h2>
<p>I did a 12-task calibration twice on Modal 4×L4 and once directly on Kaggle 4×L4 (TP=4, sequential agent). The direct Kaggle run processed 5.55M reported model tokens in 5,002s of LLM time: <strong>900.8s/M tokens</strong>, <strong>1,110 total tok/s</strong>, and <strong>8.68s/model call with thinking enabled</strong>.</p>
<table>
<thead>
<tr>
<th>Serving setup</th>
<th>Seconds / 1M tokens</th>
<th>Effective tok/s</th>
<th>Time/token vs loaded B40</th>
</tr>
</thead>
<tbody>
<tr>
<td>Concurrently loaded B40 baseline</td>
<td>1,170.6</td>
<td>854</td>
<td>1.000×</td>
</tr>
<tr>
<td>Modal 4×L4, two runs pooled</td>
<td>927.6</td>
<td>1,078</td>
<td>0.792×</td>
</tr>
<tr>
<td>Kaggle 4×L4, sequential</td>
<td>900.8</td>
<td>1,110</td>
<td>0.770×</td>
</tr>
</tbody>
</table>
<p>The B40 baseline had multiple concurrent agents while Kaggle was sequential, so <strong>0.770× is an end-to-end serving factor for these workloads, not a pure hardware comparison</strong>.</p>
<p>The full-workload central estimate is <strong>11.03h for 120 tasks</strong> (11.23h if all observed fixed notebook/vLLM setup is counted), but run-to-run variance is large. Operationally I will use <strong>5.5 min/task on Kaggle</strong>: 120 × 5.5 = 11h, leaving about 1h for Phase-1 setup and overhead. For the same concurrently loaded B40 setup, the provisional equivalent is <strong>7.0 min/task</strong>. This conversion is workload-specific.</p>
<p>PS: I have access to compute for some more time, thus I will be sharing more such results and public datasets so that others can benefit from it. I hope it helps answer some questions. Please let me know if you all would like to get something interesting answered.</p>
<p>PSS: The gains will come from post training. Data curation and fine tuning should be center of research.</p>

## Comment 3534660

- Author: shanecandoit
- Posted: 2026-10-07T21:49:53.903Z
- Votes: 0

<p>Your notes on the thinking budget was very useful. I thought it would blow the time budget. Trying it next.</p>

## Comment 3533811

- Author: Mintu Kumar
- Posted: 2026-10-06T20:39:27.777Z
- Votes: 0

<p>The E30 repeat going from 55 to 48 resolved tasks caught my attention. Do you have the task-level overlap between those runs? It would be useful to see whether the analyzer consistently fixes a particular kind of failure, even if the total only moves by one task. Thanks for sharing the ablations and calling out the single-run limits.</p>

## Comment 3535249

- Author: Ayush Thakur
- Posted: 2026-10-08T14:36:00.323Z
- Votes: 0
- Reply to: 3533811

<p>yes there's noise for sure. I do have task level overlap results. I will share as a separate post. Just cleaning up.</p>

## Comment 3533704

- Author: Oleksii Zhukov
- Posted: 2026-10-06T16:52:49.497Z
- Votes: 0

<p>Thanks a lot for running and sharing this! This saves a lot of time and compute for us. I was running similar experiments but with limited compute and on fewer tasks, so it's amazing to see it scaled up.</p>
<p>You said you have access to compute for some more time. Could you run the time-cap sweep at Kaggle's speed, on 4xL4 with a single replica at tensor parallel 4? I assume for these runs you used your faster GPUs, and even there accuracy kept climbing from 6 to 10 to 15 minutes.</p>
<p>Kaggle allows about 5.5 minutes per task on submission (without tool cap) including setup, so even 6 min cap is out of reach there, on slower hardware. </p>
<p>It would help to know roughly how your seconds per model call compare with Kaggle's (I measured about 3.8s per call on 4x L4 with thinking off)</p>

## Comment 3533709

- Author: Ayush Thakur
- Posted: 2026-10-06T17:01:39.637Z
- Votes: 1
- Reply to: 3533704

<p>Yes, I used the Blackwell RTX 6000 pro GPUs. Yes the reported time doesn't map to 4xL4 and for this reason, I am currently running a calibration test. I have been trying to use Kaggle's infra but stuck in queue for the last 2 days. </p>
<p>I just rented 4xL4 on modal for few hours to get the calibration numbers in. I can then do an approximate calculation. </p>
<p>Thanks for sharing that 5.5 minutes per task per submission is allowed -- I wasn't aware about it. Yes the caps I used doesn't translate to Kaggle runtime. I will come back with the results you have asked. </p>

## Comment 3533751

- Author: Oleksii Zhukov
- Posted: 2026-10-06T18:46:57.707Z
- Votes: 0
- Reply to: 3533709

<p>Thanks, looking forward to the calibration numbers.</p>
<p>Just to be clear about the 5.5 minutes: it is not a rule, it is 12 hours divided by about 120 tasks, minus setup.
It assumes every task runs into the time cap, which is the safe worst case.
In our scored runs, a 4.5-minute cap took about 10 hours, so each task adds roughly 0.5 minutes of setup and verification on top of the cap.</p>
<p>A bigger cap, say 6-7 minutes, can still fit if enough tasks end early, either because the agent submits or because it hits a tool-call cap before the time cap.
But that is much harder to control: it depends on how the agent behaves on the hidden tasks, which we can't observe, and going over 12 hours errors the whole submission.</p>

## Comment 3534191

- Author: Ayush Thakur
- Posted: 2026-10-07T14:46:03.833Z
- Votes: 2
- Reply to: 3533709

<p>Thanks — the calibration is complete now.</p>
<p>I ran a stratified 12-task panel twice on Modal 4×L4 and once directly on Kaggle 4×L4 (TP=4, sequential agent). Kaggle processed 5.55M reported model tokens in 5,002s of LLM time: <strong>900.8s per million tokens</strong>, or <strong>1,110 total tokens/s</strong>. The average was <strong>8.68s per model call with thinking enabled</strong>; seconds/call is very context-length dependent, so it is not directly comparable to the 3.8s thinking-off number.</p>
<p>The loaded CoreWeave B40 baseline measured 1,170.6s/M tokens (854 tok/s), giving an empirical Kaggle/B40 time factor of <strong>0.770×</strong>. Important caveat: the B40 servers were handling multiple concurrent agents, while Kaggle was sequential. This is therefore an end-to-end serving factor for my actual setups, not a pure hardware comparison.</p>
<p>Applied to the full E22 workload, the central projection is <strong>11.03h for 120 tasks</strong> (11.23h if I conservatively include the observed 12.6m fixed notebook/vLLM setup). Variance remains large, so I agree that 6–7 minutes on Kaggle is unsafe as a worst-case cap.</p>
<p>Operationally I will use:</p>
<ul>
<li><strong>Kaggle 4×L4: 5.5 min/task</strong> — 120 × 5.5 = 11h, leaving about 1h for Phase-1 setup and overhead.</li>
<li><strong>Current concurrently loaded B40 setup: 7.0 min/task</strong> — workload-calibrated from the measured 0.770× factor, not a universal B40 conversion.</li>
</ul>
<p>Thus my result on my setup with 6 minutes max time per task reaching pass rate of 28.68% is close to what I would consider a baseline for myself.</p>

## Comment 3533984

- Author: RISHAV KUMAR
- Posted: 2026-10-07T05:26:20.333Z
- Votes: 0

<p>thanks for sharing this.</p>

