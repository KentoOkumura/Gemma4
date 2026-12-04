# Could the 12 h be one budget for the whole run, instead of a per-task cap?

- archived_at: 2026-10-17T09:07:00Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749597

- Author: Vaibhav Nakrani
- Posted: 2026-10-15T14:59:35.612Z
- Votes: 1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> ,</p>
<p>Quick idea on the time limit.</p>
<p>Right now the only safe way to stay under 12 h is to give every task about 6 minutes, because each task's clock is independent and going over errors the whole submission. But tasks are very uneven. In our local runs half of them finish in 2–3 minutes and the ones that take 8–15 are often the ones we end up solving. With a 6-minute cap we lose around 45% of our solves, while a lot of the 12 hours sits unused on the easy tasks.</p>
<p>What I'd love is for the 12 h to be the only limit: let the agent spend it however it needs, and if the run doesn't get to the last few tasks, score those as 0. You mentioned in #745805 that you were reconsidering the "unfinished tasks = 0" change. With that in place, teams could drop the per-task cap and just optimize total time, which is also much easier to measure offline (it's a sum of tokens and tool calls, same on any GPU).</p>
<p>Would that be doable?</p>
<p>Thanks for all the work on this.</p>

## Comment 3539198

- Author: Ryan Holbrook
- Posted: 2026-10-15T15:04:26.140Z
- Votes: 1

<p>Hi <a href="/vaibhavnakrani" target="_blank">@vaibhavnakrani</a>,</p>
<p>Thanks for bringing this up. Naively setting unfinished tasks to 0 could lead to inconsistent results on the public and private leaderboards. I will try to think of other ways we could allow teams to better utilize the 12 hours, though.</p>

## Comment 3539340

- Author: Yuankun Zou
- Posted: 2026-10-15T19:33:16.433Z
- Votes: 0
- Reply to: 3539198

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> </p>
<p>I think a good way might be adding a tool that will return the remaining time. Hope this helps!</p>

## Comment 3539626

- Author: Murugesan Narayanaswamy
- Posted: 2026-10-16T07:17:45.373Z
- Votes: 0
- Reply to: 3539198

<p>Why not change the metric to give also weightage to the time taken to fix an issue while also giving more overall time for the tasks?</p>

