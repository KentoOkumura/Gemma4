# Submission with a skill scored 0.00 with no error: do skills still work on the scorer?

- archived_at: 2026-10-26T10:25:25Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750350

- Author: Oleksii Zhukov
- Posted: 2026-10-17T21:45:13.070Z
- Votes: 1

<p>Hi <a href="/ryanholbrook" target="_blank">@ryanholbrook</a> and team,</p>
<p>My submission 57285365 (Oct 16, 22:44 UTC) scored 0.00 with no error message.
It differs from my 0.15 submission (57052316) only by one skill on the root agent (a single standard-library Python script under skills/) and prompt lines that mention it.
Model, sampling and budgets are unchanged.</p>
<p>I suspect something failed on the scorer side rather than in the agent. It looks as if almost no task produced a patch. The same zip passes validate_directory and compile_submission on wheelhouse 31.</p>

## Comment 3540563

- Author: nusrati
- Posted: 2026-10-18T10:30:40.797Z
- Votes: 2

<p>One more data point, in case it helps narrow this down. My agent has used a skill (stdlib Python scripts under skills/, called with run_skill_script) since early October. The best of those runs scored 0.15. Every later submission that kept the same skill, with other changes, scored between 0.06 and 0.12, but none came back 0.00. So at least on my side, skills were not completely broken on the scorer.</p>
<p>To check for drift, I'm re-submitting my exact 0.15 zip, byte-identical. I'll post the score here.</p>
<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a>, could you confirm whether skill execution or the harness build changed on the scorer since about Oct 12?</p>

## Comment 3540590

- Author: Murugesan Narayanaswamy
- Posted: 2026-10-18T11:30:43.130Z
- Votes: 0
- Reply to: 3540563

<p>I have noticed that skills without scripts are useless, as unless otherwise forced, the model simply ignores using skills altogether! In general, the model assumes that skill based knowledge is already part of the pre-trained knowledge! </p>
<p>What is concerning is an additional overhead of much less than 1 minute from basic 0.22 scorer notebook (with just system.md) causes the scoreto nose-dive from 0.18 to 0.05!</p>

## Comment 3541468

- Author: nusrati
- Posted: 2026-10-20T06:08:00.857Z
- Votes: 2
- Reply to: 3540590

<p>Follow-up: I re-submitted my exact 0.15 zip, byte-identical, with a skill-based agent. It scored 0.10 this time. So skills still run on the scorer for me, and none of my skill-based submissions has scored 0.00. But the same bytes moved by 0.05 between Oct 6 and Oct 19. That fits the run-to-run noise others reported (one artifact got 0.22 / 0.17 / 0.15), though I can’t rule out a harness change in between.</p>

## Comment 3541539

- Author: Murugesan Narayanaswamy
- Posted: 2026-10-20T10:19:43.413Z
- Votes: 0
- Reply to: 3540590

<p>I tried a sequential agent with skills - </p>
<p>32 tool calls and 5 minutes - 0.03</p>
<p>28 tool calls and 8 minutes - timed out</p>
<p>28 tool calls and 5 minutes - 0.05 </p>
<p>32 tool calls and 5 minutes - 0.05 </p>
<p>32 tool calls  and 5 minutes - 0.08 (with some speed improvement)</p>
<p>28 tool calls and 7 minutes - timed out</p>

## Comment 3540731

- Author: Aaron Cattoir
- Posted: 2026-10-18T18:45:25.287Z
- Votes: 0

<p>There were changes to the agent runner between swegemma 2.7 and swegemma 2.11, it handles errors differently. This is the root cause of some similar behavior I was seeing.</p>

## Comment 3540447

- Author: Murugesan Narayanaswamy
- Posted: 2026-10-18T00:27:24.230Z
- Votes: 0

<p>I am facing same issue - I get 0.03 or 0.05 - on any thing other than plain main agent with system.md - results in score falling down from 0.18 to 0.05!! </p>
<p>May be I am doing something wrong in my agent configuration - else a prize money of $65000 won't make sense for a solution that involves just a main agent and system.md - two simple documents - we definitely should do something innovative!! 😀 That leaves LoRA as  the only expected solution!</p>
<p>I think if scorer allows task resolution without time cap, it might get higher score (which means solving smaller number of tasks without notebook timing out). Score metric can then include time taken to solve as a factor.</p>
<p><a href="/ryanholbrook" target="_blank">@ryanholbrook</a> - any comment will be helpful!</p>

