# What happened to 0.29 score?

- archived_at: 2026-11-28T02:29:21Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760126

- Author: Sinan Calisir
- Posted: 2026-11-18T16:47:59.446Z
- Votes: 26

<p>Yeah just got curious what happened there</p>

## Comment 3556508

- Author: Ryan Holbrook
- Posted: 2026-11-18T16:52:27.120Z
- Votes: 10

<p>We fixed a bug in the metric that was allowing some agents to achieve improperly high scores. We patched the metric to address this issue and rescored the involved submissions. </p>

## Comment 3556509

- Author: Vibhanshu Singh
- Posted: 2026-11-18T16:58:50.897Z
- Votes: 0
- Reply to: 3556508

<p>Could you please clarify how ties will be resolved during the final evaluation on the hidden test cases?</p>

## Comment 3556516

- Author: Ryan Holbrook
- Posted: 2026-11-18T17:04:18.110Z
- Votes: 0
- Reply to: 3556509

<p>As in all competitions, ties are resolved by submission date. Earlier submissions win.</p>

## Comment 3556524

- Author: Vibhanshu Singh
- Posted: 2026-11-18T17:10:05.617Z
- Votes: 0
- Reply to: 3556509

<p>Will the final evaluation use deterministic inference on hidden test cases? Otherwise, could randomness give an earlier submission an unfair advantage over a later, deterministic one?</p>

## Comment 3556551

- Author: Ryan Holbrook
- Posted: 2026-11-18T17:52:59.230Z
- Votes: 2
- Reply to: 3556509

<p>Deterministic inference doesn't solve the problem of submission variance. It equalizes scores of byte-identical submissions on the same system, not submissions with the same generalization capability or with the same expected score on a set of tasks. Even if we ran with deterministic inference, you would still have "effectively identical" submissions with varying scores on the private set.</p>

## Comment 3556511

- Author: Sinan Calisir
- Posted: 2026-11-18T16:59:21.050Z
- Votes: 2
- Reply to: 3556508

<p>Thanks for the update! Funny that the agents keep finding their ways :D</p>

## Comment 3556719

- Author: Murugesan Narayanaswamy
- Posted: 2026-11-19T01:34:57.587Z
- Votes: 0
- Reply to: 3556508

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> </p>
<p>I suspect a similar discrepancy between the local eval harness and the actual LB runtime harness—the local scores do not correlate with the LB scores. On the local 127-task dataset, my agent orchestration performs at least equally well on Kaggle GPU (Gemma 4 31B), yet when submitted to the LB, the agentless system.md baseline scores at least 0.15–0.18 while my agent orchestration scores at most 0.10. If the drop were caused by context compaction or similar runtime limits, it would manifest in local testing as well. What differs between the LB runtime evaluation environment and the local Gemma SWE eval setup?</p>

## Comment 3556848

- Author: Murugesan Narayanaswamy
- Posted: 2026-11-19T09:14:21.170Z
- Votes: 0
- Reply to: 3556719

<p>Note: local CV vs LB correlation is fine for agentless system.md but does not occur only when sequential agent / agent_tool is used - if the issue is with regard to sequential agent / agent_tool usage, then local GPU Gemma testing should also fail resolving  equivalent tasks. </p>

## Comment 3556512

- Author: xz
- Posted: 2026-11-18T17:02:15.380Z
- Votes: 7

<p>It is discouraging that no one seems to have beaten the variance. Are we sure LoRA is properly configured for evaluation?  </p>

## Comment 3556519

- Author: Sinan Calisir
- Posted: 2026-11-18T17:06:13.453Z
- Votes: 1
- Reply to: 3556512

<p>Yeah, I am a bit disappointed with that as well. I tried various data and modeling approaches but couldn't break the barier on my own.</p>

## Comment 3556588

- Author: xz
- Posted: 2026-11-18T19:22:33.730Z
- Votes: 3
- Reply to: 3556519

<p>The default unoptimized LoRA kernel might just be too much to overcome.</p>

## Comment 3556890

- Author: Vaibhav Nakrani
- Posted: 2026-11-19T11:18:00.063Z
- Votes: 0
- Reply to: 3556519

<p>oh i have tried so many things sft, opd , rl nothing seems to work on the lora path.</p>
<p>edit: opd = on policy distillation from 31b - e4b</p>
<p>i am targeting e4b right now.</p>

## Comment 3557920

- Author: 
- Posted: 2026-11-21T18:52:24.940Z
- Votes: 0
- Reply to: 3556519

[deleted or unavailable]

## Comment 3556520

- Author: 
- Posted: 2026-11-18T17:08:23.883Z
- Votes: 0
- Reply to: 3556512

[deleted or unavailable]

## Comment 3556530

- Author: Tushar
- Posted: 2026-11-18T17:17:21.950Z
- Votes: 0
- Reply to: 3556512

<p>yeah same idk why my lora submission are also throwing timed out error</p>

## Comment 3557408

- Author: Uncrowned0x0
- Posted: 2026-11-20T13:10:58.687Z
- Votes: 2

<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a>! Just a quick follow-up: we noticed the former 0.29 account's LB score kept shifting after the initial rescore (0.29 → 0.22 → 0.05 → 0.17). Is the retroactive rescoring still running asynchronously across older submissions from affected accounts?</p>
<p>Also, without going into exploit details, could you confirm whether the metric patch strictly targets improper scoring exploits, or if any standard agent behaviors (e.g. specific git diff / test handling patterns) might be affected as well?</p>

## Comment 3557428

- Author: Ryan Holbrook
- Posted: 2026-11-20T13:47:22.057Z
- Votes: 0
- Reply to: 3557408

<p>Rescoring is finished. This was just the database syncing. Should be complete now.</p>
<p>The metric patch only affected exploits. I confirmed that scores from a large sample of existing submissions weren't affected. Standard agent behaviors shouldn't be affected.</p>

## Comment 3556809

- Author: Sahil Das
- Posted: 2026-11-19T06:45:38.283Z
- Votes: 0

<p>I was wondering the same thing. I thought that submission was winning for sure and that it had had a breakthrough of some sort. Seems like the person has been wiped from the leaderboard altogether…</p>

## Comment 3557922

- Author: Unknown
- Posted: 2026-11-21T18:57:21.357Z
- Votes: 0

<p>I'm not gloating hahaha.</p>
<p>By the way, are all the competition on Kaggle this hard?</p>
<p>I just gonna try the Lora(not yet), but refining the skills looks like roll the dice.😴</p>

## Comment 3558345

- Author: DanielBay1703
- Posted: 2026-11-23T03:50:08.867Z
- Votes: 0
- Reply to: 3557922

<p>This task is too dependent on randomness..I've tried all the tricks (LoRA, prompts, skills, tools), but nothing seems to improve the performance. The only thing that works is resubmitting — my score went from 0.17 to 0.20</p>

## Comment 3557139

- Author: 
- Posted: 2026-11-19T21:38:22.190Z
- Votes: -4

[deleted or unavailable]

