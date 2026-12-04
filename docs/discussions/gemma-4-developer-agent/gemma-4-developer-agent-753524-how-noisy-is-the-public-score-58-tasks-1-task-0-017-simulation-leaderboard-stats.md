# How noisy is the public score? 58 tasks, 1 task = 0.017 (simulation + leaderboard stats)

- archived_at: 2026-10-29T22:02:08Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753524

- Author: Harshit Kumar
- Posted: 2026-10-28T12:48:48.691Z
- Votes: 4

<p>Public scores here are the count of solved tasks out of 58, so one task is worth 0.017. The top is 0.24 (14 tasks, 6 teams); the 0.22 configs are 13 tasks (48 teams); 12 tasks has 218 teams.</p>
<p>I put the leaderboard and a simple noise simulation in a notebook: <a href="https://www.kaggle.com/code/harshitsama/gemma-4-agent-is-0-24-vs-0-22-real-noise-check" target="_blank">https://www.kaggle.com/code/harshitsama/gemma-4-agent-is-0-24-vs-0-22-real-noise-check</a></p>
<p>What it shows (the noise part is a model with stated assumptions, not a measurement):</p>
<ul>
<li>If every task were a coin flip with the same solve rate, two runs of the SAME agent differ by about 3 tasks (1 sd). If tasks are mostly all-or-nothing, about 2.5.</li>
<li>A truly equal config looks 2+ tasks better about a third of the time, and 4+ tasks better 15-20% of the time. So 1-4 task gaps between single runs are weak evidence.</li>
<li>The pure coin-flip model predicts the best of 400 equal teams at 17-21 tasks, but the real top of 4,018 teams is 14. So real run-to-run noise is smaller than a coin flip: treat 3 tasks as an upper bound.</li>
</ul>
<p>Practical use with 1 submission a day: repeat a promising run before believing it, spend submissions on changes with a clear mechanism (the budget limits are the one lever with a large reported effect), and pick the final one for robustness.</p>
<p>Corrections and your own numbers welcome; if you have repeated runs of one config I would like to see how far apart they land.</p>

## Comment 3546479

- Author: Adam Johnson
- Posted: 2026-10-29T05:51:09.960Z
- Votes: 0

<p>Your sim matches our data — three things from our side:</p>
<p>Confirmed: N=58 truncation is exact — only 14 distinct scores exist across all teams, and the "holes" (0.16, 0.19…) are structural, not sampling. So 1 task = 0.017 is right, and the sim should truncate rather than round. Your best-of-400 argument also checks out: our same-config repeats landed 0 tasks apart, twice — pairs scored (0.17, 0.17) and (0.18, 0.18). Treat 3 tasks as an upper bound: agreed.</p>
<p>From 200+ runs of one config: variance only lives in "flippy" tasks. Of 39 task×config cells with 6+ draws: ~67% flippy, ~23% never-solve, ~10% always-solve. Sticky tasks contribute zero variance. Measured σ = 1.0 task per 7-task rep (19 reps) — roughly ~2 tasks on a 58-task draw under the real p-mix, below your binomial 3.</p>
<p>Task-mix ceiling: 35 of 38 multi-file golds in the practice set have never been solved by any model or config. A quarter of the pool is structurally dead, which compresses the top independent of noise.</p>
<p>On "budget is the big lever": our 154-run replay of the cap raise was null (net −1), and our budget-raise submission returned no score (scorer error). If you've seen a measured effect somewhere, I'd like to see it.</p>
<p>Repeats: we have 133 runs of one config + 77 of its control — happy to share per-rep numbers. Headline: +9 points, p = 0.22 — your "small gaps are weak evidence" demonstrated live.</p>

## Comment 3546782

- Author: Harshit Kumar
- Posted: 2026-10-29T18:01:17.030Z
- Votes: 0
- Reply to: 3546479

<p>Thanks, this is very useful. Updating my view: the sigma of about 1 task per 7-task rep (about 2 on 58) and 0-task gaps in your repeat pairs fit my 'upper bound' reading, and the structural-dead-task point explains the compressed top. On the budget lever: I had no measurement of my own, I was going by the reported effect, and your 154-run null replay is better evidence, so I now treat it as unproven. Your +9 points at p = 0.22 is a good live example. If you can share the per-rep numbers (even just per-task solve counts), I will add them to the notebook with credit.</p>

