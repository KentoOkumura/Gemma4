# Current scorer contract: charged time limit, compaction settings, and repository split

- archived_at: 2026-10-29T22:03:15Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/752017

- Author: Arya Arun
- Posted: 2026-10-23T12:55:44.413Z
- Votes: 2

<p>Hi Ryan and team,</p>
<p>Could you confirm these three details for the current scoring environment, so local evaluations can use the same contract?</p>
<ol>
<li><p><strong>Time limit and timeout behavior.</strong> The documentation gives a 12-hour patch-generation budget, including sandbox setup and excluding patch validation. Our displayed scoring runs have taken about 8.9–11.9 hours. Is the enforced global budget exactly 43,200 seconds, and which phases count toward it (inference-server startup, sandbox setup, model calls, and tool execution)? What happens when a per-task limit or the global limit is reached: is an existing workspace diff recovered, are remaining tasks scored zero, or can the whole submission fail? I understand from the 10 October reply in <a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519" target="_blank">747519</a> that queue time is excluded and the run covers the full hidden test set.</p></li>
<li><p><strong>Compaction settings.</strong> Could you publish the current scorer's exact <code>EventsCompactionConfig</code> values: <code>compaction_interval</code>, <code>overlap_size</code>, <code>token_threshold</code>, and <code>event_retention_size</code>? <a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748584" target="_blank">748584</a> notes a 32,768-versus-14,336 threshold discrepancy between the README and Getting Started notebook. Does the same compaction configuration apply to 31B, 12B, E4B, and E2B?</p></li>
<li><p><strong>Repository split.</strong> The host reply on 9 October in <a href="https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747248" target="_blank">747248</a> says none of the published training repositories occur in the test set. Could you confirm that this remains true for both the public-leaderboard and private-leaderboard hidden tasks? We are asking about repository overlap, not hidden task identities.</p></li>
</ol>
<p>Thank you for clarifying these points.</p>

## Comment 3543520

- Author: Nir Aberman
- Posted: 2026-10-23T15:19:35.117Z
- Votes: 1

<p>One data point on the global-limit question. On 22 October we submitted a config whose only change from an agent that had scored twice was an extra verification step (re-running the whole touched test file on every check). It ended with Notebook Timeout after about 12 hours: no partial score, and the daily slot was used. So in practice, exceeding the global budget fails the whole submission rather than scoring the finished tasks and zeroing the rest.</p>
<p>The same step looked almost free in our local runs on the public repos (about +5% median time per task), so local timing seems to under-estimate the cost of test-running steps on the hidden repos. With your 8.9-11.9 h runs, the margin looks thin for everyone.</p>
<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> +1 on the per-task question: when a task hits its own time or tool-call limit, is the existing workspace diff still submitted and graded?</p>

## Comment 3544185

- Author: Murugesan Narayanaswamy
- Posted: 2026-10-24T23:55:03.230Z
- Votes: 0

<p>I think patch validation is a batch process that happens after phase 1 task resolution container finishes for all the test tasks. If the first container exceeds 12 hours, the notebook times out. However, if the notebook is running beyond 12 hours (if there is no queing time involved), it means it has crossed the 12 hour restriction, and only patch validation is running which has no time restriction and hence notebook has entered safe zone and will not timeout. </p>
<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a>  - is the above understanding right?</p>

