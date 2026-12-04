# Why has nobody broken 0.24 yet?

- archived_at: 2026-11-28T02:28:23Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/762442

- Author: huytngo
- Posted: 2026-11-28T02:01:10.242Z
- Votes: 0

<p>With about 5 days left, ~19 teams are tied at 0.24 and a huge pack is right behind at 0.22, yet across all the different prompts, tool budgets, multi-agent setups, and LoRAs people have tried, nobody has cracked 15/58.</p>
<p>I know variance on 58 tasks gets brought up a lot, but pure randomness doesn't really explain a flat wall like this. If all 58 tasks had a uniform ~19% solve rate, you'd have ~12% odds of hitting 15/58+ on any given run, with dozens of teams submitting daily, someone would've easily spiked to 0.26 or 0.28 by luck already.</p>
<p>What makes way more sense to me is that the public split is super bimodal: maybe ~14–15 tasks that 31B has a real shot at solving under the 32k context / 12h L4 constraints, and ~43 harder multi-file/edge-case tasks where standard single-agent runs are basically at 0%. If that's true, tweaking prompts or rerolling seeds can get you up to that 14/58 ceiling, but you can't luck past it without actually unlocking the harder bucket.</p>
<p>From my local unseen-repo tests, the weird part is that the model usually finds and edits the right file even when it fails so it just misses edge cases, hits compaction/context limits, or runs out of time/calls before properly verifying. And naive multi-agent retries or 4-repo SFT LoRAs seem to hurt as often as they help.</p>
<p>Curious what everyone else is seeing locally, like is your unseen-repo evals also super bimodal, and has anything actually flipped those ~0% tasks for you without blowing the 12h budget?</p>

