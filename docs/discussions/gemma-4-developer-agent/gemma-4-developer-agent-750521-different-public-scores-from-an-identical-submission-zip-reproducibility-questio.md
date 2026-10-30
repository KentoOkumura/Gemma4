# Different public scores from an identical submission ZIP - reproducibility question

- archived_at: 2026-10-26T10:23:59Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750521

- Author: ELhamdaoui AM
- Posted: 2026-10-18T17:28:24.746Z
- Votes: 5

<p>Hi everyone,</p>
<p>We resubmitted a byte-for-byte identical agent ZIP and obtained different public scores, despite making no changes to the prompts, model settings, tools, or budgets.</p>
<p>Our configuration uses temperature 0.2, with no explicit generation seed. We understand that fixing temperature does not guarantee identical generations, and that different agent trajectories or wall-clock execution times can affect the final patches.</p>
<p>This makes it difficult to compare versions. For example, we might conclude that a submission scoring 0.22 is better than one scoring 0.15, while part or potentially all of that difference could come from run-to-run variability rather than a genuinely better agent. These numbers are illustrative; we are not claiming that any particular leaderboard result is due to chance.</p>
<p>Could the organizers clarify:</p>
<p>Are generation seeds fixed during scoring, and are submission-provided seeds honored?</p>
<p>What reproducibility should we expect, including with temperature 0 and a fixed seed?</p>
<p>Have evaluation updates affected score comparability across dates?</p>
<p>Would evaluation across a fixed set of seeds, reporting the mean and spread, be feasible?</p>
<p>Could aggregate timeout and empty-patch counts be shared without exposing hidden tasks?</p>
<p>Have other participants observed different scores when resubmitting exactly the same ZIP?</p>
<p>We are not assuming a specific cause; we would appreciate guidance on reliably distinguishing agent improvements from execution variability.</p>
<p>Thanks!</p>

## Comment 3540713

- Author: Yurnero
- Posted: 2026-10-18T18:03:17.607Z
- Votes: 0

<p>It is not trivial to make LLM inference deterministic, fixing a seed won't help. Float arithmetic is not associative etc etc</p>

## Comment 3540767

- Author: ELhamdaoui AM
- Posted: 2026-10-18T21:06:02.643Z
- Votes: 0
- Reply to: 3540713

<p>Yes, I’m aware that a fixed seed doesn’t guarantee determinism, and that an LLM can take different reasoning paths when solving the same problem.</p>
<p>My point is about the competition: if the exact same submission produces noticeably different scores across runs, how can we reliably decide whether one agent is better than another? A higher score could reflect a better approach, a more favorable run, or both. That’s the comparison issue I’m raising</p>

## Comment 3540816

- Author: Murugesan Narayanaswamy
- Posted: 2026-10-19T00:18:24.513Z
- Votes: 1
- Reply to: 3540767

<p>yes, this is important - the question is whether we should be putting efforts to make the agent pipeline reliable and consistent for bug fixing or is it due to other environment variables including non-determinism that we dont have a control. If this is so, while in the real world, we can simply keep running the agent till it fixes the bug, in the competition scenario, evaluation becomes non-deterministic</p>

## Comment 3540843

- Author: Byron Galbraith
- Posted: 2026-10-19T03:20:40.837Z
- Votes: 1
- Reply to: 3540767

<p>You can't from the public leaderboard score. It's nondeterministic, so most of the leaderboard is chance on some tasks flipping correct on a lucky run. Same behavior is observed running locally -- multiple runs of the same exact agent on the dev set show a decent swing in either direction from run to run with a ceiling determined largely by task difficulty.</p>

## Comment 3540795

- Author: RISHAV KUMAR
- Posted: 2026-10-18T23:05:38.053Z
- Votes: -1
- Reply to: 3540713

<p><a href="/samson8" target="_blank">@samson8</a> were you able to achieve 0.24 on leaderboard after finetuning or just optmizing the prompts, skills and subagents. </p>
<p>I am new to ai agents, your input will really help me.</p>
<p>Thanks!</p>

