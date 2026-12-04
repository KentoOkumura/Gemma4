# Is LoRA really helpful?

- archived_at: 2026-10-29T22:01:56Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/753793

- Author: Cygnify
- Posted: 2026-10-29T10:16:52.407Z
- Votes: 2

<p>Hi all, I'd like to hear about your experience with LoRA in this competition.</p>
<p>I've tried several LoRA setups on Gemma 4 E4B:</p>
<ul>
<li>SFT on public agent trajectories</li>
<li>SFT on trajectories from stronger teacher models (Gemma 4 31B and DeepSeek V4.1 Flash, both run under a time/tool-call budget)</li>
<li>Rejection-sampling fine-tuning on E4B's own successful runs</li>
</ul>
<p>I compared each adapter with the base agent over repeated runs, with token budgets matched to Kaggle. No adapter beat the baseline, and the small gains I saw looked like noise. The adapters seemed to learn style (shorter runs, fewer tool calls) rather than problem-solving skill, and LoRA decoding is also slower on Kaggle.</p>
<p>Questions:</p>
<ol>
<li>Has anyone gotten an adapter to clearly beat its base model here, over several runs rather than one submission?</li>
<li>What data or training method worked for you?</li>
</ol>
<p>Thanks!</p>

## Comment 3546728

- Author: DePie
- Posted: 2026-10-29T16:19:01.570Z
- Votes: 1

<p>Could you share some information about the dataset you used? If you cannot disclose too many details, simply providing the number of trajectories.</p>

## Comment 3546732

- Author: Cygnify
- Posted: 2026-10-29T16:28:40.943Z
- Votes: 0
- Reply to: 3546728

<p>Hold on a sec</p>

## Comment 3546734

- Author: Cygnify
- Posted: 2026-10-29T16:31:25.640Z
- Votes: 0
- Reply to: 3546728

<p>Public SWE-Zero trajectories, kept only where the final patch matched the gold fix: ~900 (about 645 issues from 291 repos), 1 epoch.</p>
<p>Teacher trajectories: only 13 per teacher model, 4 epochs, so that result is kinda weak. The adapters may overfit.</p>
<p>E4B’s own successful runs (rejection sampling): 40, then ~200, then ~470 in later rounds.</p>
<p>Tbh, it is really hard to find suitable datasets for E2B/E4B.</p>

## Comment 3546615

- Author: Dhruv Pai Dukle
- Posted: 2026-10-29T12:14:12.653Z
- Votes: 2

<p>The only thing that I saw helping was a better localization SFT. What I did was, for the explorer agent on the base model, it was very, very bad, so I used the trajectories from DeepSeek V4.1 Flash To make the explorer better. </p>

## Comment 3546714

- Author: Cygnify
- Posted: 2026-10-29T15:58:05.003Z
- Votes: 0
- Reply to: 3546615

<p>Thank you! I actually tried giving the model a localization skill before, but it didn’t help much. I’ll give localization-only SFT a try.</p>

## Comment 3546593

- Author: Dhruv Pai Dukle
- Posted: 2026-10-29T11:27:14.330Z
- Votes: 1

<p>Yeah, we are pretty limited with the capability of the E4B model, and we have had similar results, to be honest, with LoRA fine-tuning. I've generated teacher labels from Kimi K 3.1 Pro as well, DeepSeek 4.1 Flash, and Minimax H 3.1 Flash (or previously Space Bunny). However, all of those were not satisfactory.</p>

## Comment 3546731

- Author: 
- Posted: 2026-10-29T16:28:23.360Z
- Votes: 0
- Reply to: 3546593

[deleted or unavailable]

