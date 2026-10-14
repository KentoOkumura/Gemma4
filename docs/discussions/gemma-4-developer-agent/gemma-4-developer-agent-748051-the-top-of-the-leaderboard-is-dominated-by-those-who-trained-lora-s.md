# The top of the leaderboard is dominated by those who trained LoRA's.

- archived_at: 2026-10-14T03:07:08Z
- source: https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748051

- Author: Sahil Das
- Posted: 2026-10-10T11:43:33.268Z
- Votes: 9

<p>Hello all, 
It seems that the only way to really move past the 0.17-0.18 score range is to train a LoRAs for the quantized version of Gemma 4 we are told to work with. 
I really have experimented with a lot of agent frameworks so far, and at one point, more orchestration, skills, prompts, agents all become redundant. Simpler agents with good constraints work much better. 
But the only way to break the 0.18 wall seems to be to train LoRAs.</p>

## Comment 3538169

- Author: Avery Wright
- Posted: 2026-10-13T19:21:39.153Z
- Votes: 0

<p>Agreed. I wonder how much compute it takes to get to &gt;= .24, the current best. And I would be curious what they're training on. General SWE traces already on HF? Making traces with openrouter models on similar problems? Are they distilling off bigger Gemmas? 
Idk, I don't have too much dedicated compute so I am curious what is really moving the needle.</p>

## Comment 3538259

- Author: Byron Galbraith
- Posted: 2026-10-13T22:41:00.993Z
- Votes: 0
- Reply to: 3538169

<p>I ran an analysis on the leaderboard public score distribution, and, honestly, the scores are explainable entirely by two binomial distributions centered around a couple lower accuracy means. in other words, the entire leaderboard variance is explainable as random chance of some tasks flipping resolved. Local runs show a decent degree of variance on the dev set with this model checkpoint. While not certain as we can't see how consistent the higher scores have been across submissions, I'm mostly of the opinion no one has cracked anything yet and it's all noise.</p>

## Comment 3537918

- Author: Saltice
- Posted: 2026-10-13T10:11:55.720Z
- Votes: 0

<p>Any tips on trained lora, I tried few times but all of the submission failed with notebook threw exception error. </p>

## Comment 3538067

- Author: Sahil Das
- Posted: 2026-10-13T16:41:17.743Z
- Votes: 0
- Reply to: 3537918

<p>I haven't trained any LoRA's myself. It's because Kaggle's GPU free tier (especially for L4's) is extremely limited (you can get about 15 hours every week). And I tend to get through that budget on testing my agents locally in about 3 days. There isn't enough infrastructure to comfortably train an effective LoRA. The people on the top of the leaderboard almost certainly have access to GPU outside of the Kaggle free tier. I believe the ceiling for a submission without LoRA is 0.20, so I am trying to reach it. But this competition rewards post training more than it rewards harness engineering (as another user shared).</p>

## Comment 3537872

- Author: Ayush Thakur
- Posted: 2026-10-13T07:45:17.937Z
- Votes: 0

<p>yes this competition is about post training and not harness engineering. no matter the setup you try the competition model has a output distribution that cannot be changed much. the harness itself is limiting the expressiveness of the model on top of it.</p>
<p>some of the ablations that I had shared as discussion posts hint towards the same.</p>

## Comment 3537745

- Author: RISHAV KUMAR
- Posted: 2026-10-13T02:24:43.987Z
- Votes: 0

<p><a href="/normannweuifohpq9" target="_blank">@normannweuifohpq9</a> were skills and subagents useful for getting the score of 0.18?</p>

## Comment 3537812

- Author: Sahil Das
- Posted: 2026-10-13T05:06:43.193Z
- Votes: 0
- Reply to: 3537745

<p>Not really</p>

## Comment 3537028

- Author: Sukhendu Sain
- Posted: 2026-10-11T18:03:44.383Z
- Votes: 0

<p>really want to know… how far just the wrapper modification can take us…</p>

## Comment 3537187

- Author: Sahil Das
- Posted: 2026-10-12T04:48:14.663Z
- Votes: 1
- Reply to: 3537028

<p>I would guess maximum 0.18-0.19</p>

## Comment 3537864

- Author: Sukhendu Sain
- Posted: 2026-10-13T07:13:27.293Z
- Votes: 0
- Reply to: 3537187

<p>Hmm, it seems. I will try to do some tests soon</p>

