# Variation is the biggest differentiator for most public leaderboard rankings

- archived_at: 2026-11-28T02:29:23Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760924

- Author: Sahil Das
- Posted: 2026-11-21T19:00:40.090Z
- Votes: 7

<p>I have had the exact same submission score 0.15 and 0.20 in the past week. Nothing was changed. And yet the scores are dramatically different. I am willing to bet that the same submission could land a 0.22 if it was run enough times. With the top leaderboard score being a 0.24, I find it hard to understand the objective here. 
No amount of agent engineering, temperature tweaking or prompt crafting seems to improve anything. Even the behavior the model shows in local evals I have done is the same most of the time. 
So the score is mostly variation and randomness. 
This may very well be a stupid take. Hmm, maybe it is</p>

## Comment 3557967

- Author: Murugesan Narayanaswamy
- Posted: 2026-11-21T22:27:09.903Z
- Votes: 4

<p>Do you find the local score correlating with LB Score? In my experiements, there is correlation for a plaln system.md. </p>
<p>However, if I add an agent or agent_tool or elaborate skill instructions or anything above plain system.,md, then there is no correlation. I have wasted most of the two months submitting different possible agent decks only to find that though they efficiently solve in local GPU Gemma but score only around 0.06 to 0.08 in LB. </p>
<p>There are two possible issues: compaction and malfunctioned tool calls that times out the budget - Solved the compaction issue and to large extent malfunctioned tool calls but still the LB score does not improve, so I concluded that in the LB, the agent gets struck in some problems which I could not simulate in the local cv analysis. </p>
<p>The reason why LB scores vary between 0.15 to 0.22 might involve several raasons but it could also be due to problems  like malfuctioning edit tool calls that may or may not appear in your run! If you are lucky that the whole process goes through smoothly, you get 0.22, but might get 0.13 if problems occur in just few tasks that are in the list of solvable for 0.22 score. This is just an intuition. </p>
<p>It looks like a small QAT model may find it difficult to keep large set of instructions in its attention span, and it would prefer to go by its own pre-trained intelligence, rather than even well formatted precise instructions. This favors LoRA for small and edge models - though it goes against the very concept of utility of agentic orchestration meant for small models!! </p>
<p>The latest public scorer with lean context and 10 mins duration shows the model may not even require any system.md for 0.2 score! A previous experiement by a kaggler with a blank system.md seems to have scored better than my complex sequential orchestration (not sure but score was 0.1 to 0.15  with blank system.md in that kaggler's experiements).  </p>

## Comment 3557969

- Author: Murugesan Narayanaswamy
- Posted: 2026-11-21T22:50:58.200Z
- Votes: 1
- Reply to: 3557967

<p>Oh, I forgot to add: the issue of thinking and reasoning tokens.  The reasoning tokens are not 'printed' even if include_thoughts is True and thinking budget is non-zero. However, this does not mean the model is not using reasoning tokens or reasoning in conversation history as the amount of thinking budget seems to affect the token consumption, compaction and performance.  </p>

## Comment 3557936

- Author: Jason Krijgsman
- Posted: 2026-11-21T19:40:43.940Z
- Votes: 2

<p>It's variance. But it can still move the median result up, albeit a bit hard to measure due to the noise.</p>

