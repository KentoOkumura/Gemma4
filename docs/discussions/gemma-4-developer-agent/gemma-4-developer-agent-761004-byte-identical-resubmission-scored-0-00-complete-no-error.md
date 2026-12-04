# Byte-identical resubmission scored 0.00 (COMPLETE, no error)

- archived_at: 2026-11-28T02:28:16Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/761004

- Author: Jiatian Zhang2
- Posted: 2026-11-22T07:22:58.352Z
- Votes: 4

<p>Hi <a href="/ashleyoldacre" target="_blank">@ashleyoldacre</a> and everyone,</p>
<p>Has anyone else recently seen a byte-identical resubmission finish with <code>SubmissionStatus.COMPLETE</code>, <strong>no error message</strong>, and score <strong><code>0.00</code></strong>?</p>
<p>We submitted the exact same single-agent 31B submission zip (no LoRA) three times to measure variance. I verified via the Kaggle submission download API that the uploaded archive stored on Kaggle for the <code>0.00</code> run is <strong>byte-for-byte identical</strong> (<code>3,908</code> bytes, identical SHA-256 <code>959e349b...</code>) to our earlier runs:</p>
<table>
<thead>
<tr>
<th>Submission ID</th>
<th>Date (UTC)</th>
<th>Status</th>
<th>Public Score</th>
<th><code>total_bytes</code> (API)</th>
<th>Error</th>
</tr>
</thead>
<tbody>
<tr>
<td><code>58372206</code></td>
<td>2026-11-15</td>
<td>COMPLETE</td>
<td><code>0.20</code></td>
<td><code>90,587</code></td>
<td>(none)</td>
</tr>
<tr>
<td><code>58451698</code></td>
<td>2026-11-17</td>
<td>COMPLETE</td>
<td><code>0.18</code></td>
<td><code>90,951</code></td>
<td>(none)</td>
</tr>
<tr>
<td><code>58656904</code></td>
<td>2026-11-21</td>
<td>COMPLETE</td>
<td><strong><code>0.00</code></strong></td>
<td><strong><code>3,230</code></strong></td>
<td>(none)</td>
</tr>
</tbody>
</table>
<p>The huge drop in <code>total_bytes</code> (from ~91 KB down to <code>3,230</code> bytes, while all other recent 31B runs are ~84–103 KB) strongly suggests that virtually every task produced an empty patch, yet the evaluation notebook exited cleanly with <code>0.00</code> instead of reporting <code>Kaggle Error</code> / <code>Notebook Threw Exception</code>.</p>
<p>Two questions:</p>
<ol>
<li><strong>@ashleyoldacre / Kaggle team</strong>: Could you check what happened on the backend for submission <code>58656904</code> (e.g., vLLM startup failure, mid-run server crash, or the <code>vLLM 0.19.1</code> <code>gemma4_tool_parser</code> infinite-loop stall reported in <a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760830" target="_blank">topic 760830</a>)?</li>
<li><strong>To other teams</strong>: Have you experienced similar silent <code>0.00</code> (<code>COMPLETE</code>) runs recently, and is checking <code>total_bytes</code> via the API reliable for spotting a partially/fully crashed scoring run?</li>
</ol>
<p>Thanks!</p>

## Comment 3558966

- Author: Ryan Holbrook
- Posted: 2026-11-24T14:19:18.533Z
- Votes: 2

<p>Hi everyone,</p>
<p>The failures were caused by a faulty GPU in our pool, going back to October 12. About 125 submissions were affected. We have quarantined the GPU, and we will rerun the affected submissions.</p>

## Comment 3558594

- Author: Ryan Holbrook
- Posted: 2026-11-23T17:53:50.693Z
- Votes: 3

<p>Hi <a href="/jiatianzhang2" target="_blank">@jiatianzhang2</a> </p>
<p>Thank you for the report. We are investigating now.</p>

## Comment 3558988

- Author: AddyLifeapp
- Posted: 2026-11-24T15:20:59.437Z
- Votes: -1

<p>This is a strong catch, Jiatian. Running the same byte-identical zip three times and getting 0.20, 0.18, then 0.00 with a COMPLETE status is exactly the kind of evidence that turns a mystery into a fix.</p>
<p>Ryan's update about the faulty GPU going back to Oct 12 and about 125 submissions affected explains a lot, and the rerun is the right call.</p>
<p>For the rest of us, your total_bytes signal is worth keeping an eye on. Did anyone else who saw that same 3,230-byte pattern get their rerun back yet?</p>

## Comment 3559109

- Author: AddyLifeapp
- Posted: 2026-11-24T19:36:44.453Z
- Votes: 0
- Reply to: 3558988

<p>noted. fastest way to get downvoted is to be the person who connects the dots. i posted the exact proof, named the 3,230-byte tell, and praised the guy who found the bad GPU first. staff confirmed it. same zip, three runs, scores 0.20 → 0.18 → 0.00, COMPLETE, no error. 
everyone else who just dumped their own submission ID and total_bytes got the ups. so yeah, it looks like the only way to get voted up is to be slightly wrong or just restate the obvious. it truly is a great feeling to see where the kaggle community stands before i invest more time</p>

## Comment 3560256

- Author: Alvaro Camacho De Pass
- Posted: 2026-11-27T14:23:08.253Z
- Votes: 0

<p>Same signature here: submission 58109421 (31B), submitted 2026-11-08 00:33 UTC, finished COMPLETE with no error and scored 0.00, with total_bytes from the API at exactly 3,230. Our other 31B runs from that period are roughly 57–123 KB. Adding the ID in case it isn't already on the rerun list. Thanks!</p>

## Comment 3559309

- Author: tonyflam
- Posted: 2026-11-25T06:54:15.470Z
- Votes: 0

<p>Possibly the same issue: submission 58797807 (E4B, single agent) finished COMPLETE with no error and scored 0.03, total_bytes 73,826. Our 31B run's total_bytes (111,700) matches its expected patch volume, but this E4B run is about a third smaller than the patch volume we measure for the same deck on the same harness, and it scored far below our test runs. Could you check whether it ran on the faulty GPU and include it in the rerun if so? Thanks!</p>

## Comment 3559257

- Author: jazivxt
- Posted: 2026-11-25T02:41:46.780Z
- Votes: 0

<p>Scary that in a single submission competition that many probably good submissions were derailed because of a faulty GPU along with the long response times and reruns this has been a challenge all along</p>

## Comment 3559003

- Author: Md Tanjil Islam
- Posted: 2026-11-24T15:51:48.577Z
- Votes: 0

<p>Same signature here. Submission 58766616 (31B, byte-identical to our earlier runs 58152338 = 0.17 and 58330404 = 0.18) finished COMPLETE with no error and scored 0.03. total_bytes from the API is 34,149, vs 79,641-109,602 on our other 31B runs. Please include it in the rerun. Thanks!</p>

## Comment 3558780

- Author: Yike Xu
- Posted: 2026-11-24T03:09:59.707Z
- Votes: 0

<p>Same here. Submission 58735226 finished COMPLETE with no error and scored 0.00, with total_bytes from the API at exactly 3,230.
<a href="/ashleyoldacre" target="_blank">@ashleyoldacre</a> adding our submission ID (58735226) to the investigation in case affected 3,230-byte runs can be checked/rescored. Thanks!</p>

## Comment 3558360

- Author: Mehmet Sait OĞUZ
- Posted: 2026-11-23T04:52:34.907Z
- Votes: 0

<p>Same here. Submission 58742555 (31B single agent, no LoRA, submitted 2026-11-22 21:08 UTC) finished COMPLETE with no error and scored 0.00. total_bytes from the API is exactly 3,230, the same as your 58656904. Our normal runs are 67–132 KB. The bundle differs from a public 0.22 config only in small change, so this looks like the same backend crash rather than a config issue.</p>
<p><a href="/ashleyoldacre" target="_blank">@ashleyoldacre</a> could the team check these 3,230-byte runs and rescore them, or restore the daily submission slot they used? Thanks!</p>

## Comment 3558259

- Author: Chan Kha Vu
- Posted: 2026-11-22T20:11:19.670Z
- Votes: 0

<p>We have the same on November 21st, score 0.00 and total bytes 3KB instead of larger number (our usual submission is 96+ kb)</p>

## Comment 3558178

- Author: William Wu Chengyuan
- Posted: 2026-11-22T15:22:02.903Z
- Votes: 0

<p>We saw a similar pattern. One of our runs scored abnormally low (0.03), its total_bytes was 30k, around 1/3 the size of the usual 90k.</p>

