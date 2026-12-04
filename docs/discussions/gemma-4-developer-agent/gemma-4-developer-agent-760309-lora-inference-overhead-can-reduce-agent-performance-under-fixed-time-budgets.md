# LoRA Inference Overhead Can Reduce Agent Performance Under Fixed Time Budgets

- archived_at: 2026-11-28T02:29:24Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760309

- Author: Fan Luo
- Posted: 2026-11-19T06:00:34.901Z
- Votes: 5

<p>I benchmarked inference speed with and without a LoRA adapter on an A100. In these tests, applying the adapter reduced token throughput by approximately <strong>22–25%</strong> and slightly increased time to first token (TTFT).</p>
<table>
<thead>
<tr>
<th>Input tokens</th>
<th>Base TPS</th>
<th>LoRA TPS</th>
<th>TPS reduction</th>
<th>Base TTFT (s)</th>
<th>LoRA TTFT (s)</th>
</tr>
</thead>
<tbody>
<tr>
<td>1,024</td>
<td>60.43</td>
<td>45.22</td>
<td>25.2%</td>
<td>0.382</td>
<td>0.426</td>
</tr>
<tr>
<td>8,192</td>
<td>52.96</td>
<td>40.87</td>
<td>22.8%</td>
<td>3.760</td>
<td>4.025</td>
</tr>
<tr>
<td>16,384</td>
<td>49.40</td>
<td>38.71</td>
<td>21.6%</td>
<td>8.835</td>
<td>9.369</td>
</tr>
</tbody>
</table>
<p>To examine how this overhead might affect task success, I evaluated two agents on the 129-task development set using the same agent configuration and per-task time budget.</p>
<p><strong>Base model:</strong> LoRA disabled.</p>
<p><strong>Zero LoRA:</strong> LoRA enabled, with the adapter's B matrices set to zero.</p>
<p>The zero adapter contributes no intended weight update, while still exercising the LoRA inference path.</p>
<table>
<thead>
<tr>
<th>Metric</th>
<th>Base model</th>
<th>Zero LoRA</th>
<th>Difference</th>
</tr>
</thead>
<tbody>
<tr>
<td>Tasks resolved</td>
<td>57/129</td>
<td>50/129</td>
<td>-7</td>
</tr>
<tr>
<td>Resolution rate</td>
<td>44.19%</td>
<td>38.76%</td>
<td>-5.43 pp</td>
</tr>
</tbody>
</table>
<p>Here, <strong>pp</strong> means percentage points.</p>
<p>In this run, the zero-LoRA configuration resolved <strong>seven fewer tasks</strong>. This suggests that inference overhead can meaningfully affect agent performance under a fixed time budget: slower generation leaves less time for investigation, editing, and testing.</p>
<p>As a rough break-even estimate for this configuration, a trained adapter would need to deliver around <strong>5.4 percentage points of improvement</strong> to offset the observed gap.</p>
<p>However, this is a single-run comparison. Numerical differences in the LoRA execution path and run-to-run variation may also contribute, so the entire gap cannot yet be attributed to inference speed.</p>

## Comment 3556888

- Author: Ankith Savio
- Posted: 2026-11-19T11:13:22.627Z
- Votes: 2

<p>In the 4xL4 setup I noticed a 10-15% reduction in TPS. A finetuned Gemma would have to gain a higher score while utilizing 1k-1.5k less output tokens.</p>

## Comment 3557140

- Author: AddyLifeapp
- Posted: 2026-11-19T21:38:36.160Z
- Votes: 0

<p>Really useful numbers — the reminder that speed matters as much as accuracy under a time limit is a great takeaway.</p>

